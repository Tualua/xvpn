# Architecture: v1.1 per-squad LAN rules + Active Directory sync

**Domain:** Ansible collection `xvpn.remnawave`, milestone v1.1 (integration with the shipped v1.0 architecture)
**Researched:** 2026-12-06
**Overall confidence:** HIGH on Remnawave/Xray facts (read from source, see Sources); MEDIUM on the design (not yet spiked on a VM)

Scope: only what v1.1 adds or changes. v1.0 roles (preflight/common/podman_rootless/edge/panel/node/backup/notify/hardening) and modules (`remnawave_*`) stay as shipped.

---

## 1. Verified facts that drive the design

| # | Fact | Source (read this session) | Conf. |
|---|------|----------------------------|-------|
| F1 | The Xray `email` of a client is **`String(users.id)`**: the Panel's autoincrement `BigInt` primary key, the same `id` the Panel API returns (`users.schema.ts: id: z.number()`), not the username, not the uuid. Both paths agree: config-file clients (`xray-config.validator.ts addUsersToInbound`: `email: user.id.toString()`) and live gRPC adds (`add-user-to-node.handler.ts`: `username: id.toString()`, passed to node `handler.service.ts` -> `xtlsApi.handler.addVlessUser({username})`). | remnawave/backend 3.4.11, remnawave/node 3.4.6 | HIGH |
| F2 | The id is stable across: username/description/status/squad changes, disable/enable, backup restore to a new host (same DB). It is **not** stable across delete+recreate (new id). `username` is a selector in `PATCH /api/users` (`username` or `id`), not a renamable field, and must match `[A-Za-z0-9_-]{3,36}` (AD names with dots do not fit). | `update-user.command.ts`, `create-user.command.ts`, prisma schema | HIGH |
| F3 | Xray routing `user` is an exact-string match against the email, plus (since Sep 2024, xray-core 3a8c5f3/5164a82, present in pinned 26.11.9) `regexp:` entries (invalid regexp silently ignored). The email is a bare number, so regex cannot encode a squad. **There is no way to put a squad into the email**; Remnawave fixes email=id. A rule must enumerate ids. | `xray-core app/router/condition.go` (`UserMatcher`) | HIGH |
| F4 | **An empty `user` list does not mean "nobody"**: `config.go: if len(rr.UserEmail) > 0 { conds.Add(NewUserMatcher) }`, so a rule with `"user": []` silently loses the user condition and matches **everyone** (becomes an ip-only rule). Fail-open pitfall. Mitigation in section 4 (sentinel). | `app/router/config.go` | HIGH |
| F5 | `PATCH /api/config-profiles` with a `config` calls `startAllNodesByProfile`. The node compares `emptyConfig` hash (everything except the per-inbound user sets): a changed routing block => `isNeedRestartCore` true => **Xray process restart** (s6) => all client connections on that node drop for a few seconds and reconnect. Unchanged config => no restart. | `config-profile.service.ts updateConfigProfile`, `node xray.service.ts`, `internal.service.ts isNeedRestartCore` | HIGH |
| F6 | User add/remove/enable/disable/squad change is applied to running Xray over gRPC (`addVlessUser` / `removeUser`); `isNeedRestartCore` only looks at the per-inbound user-set hash on a (re)start. **Membership churn does not restart Xray**; only a change of the routing rules does. | `handler.service.ts`, `internal.service.ts` | HIGH |
| F7 | Profile `config` is `z.looseObject({})`; the Panel does not strip `ruleTag` or unknown routing keys; `ruleTag` is a native Xray field (`infra/conf/router.go RuleTag`). `enforce_own_and_lan` already tolerates `ruleTag` on the own-BLOCK rule. | `update-config-profile.command.ts`, `router.go` | HIGH (Panel round-trip of `ruleTag` still to be proven in the spike, MEDIUM) |
| F8 | Membership read path: `GET /api/users` (page size max 1000) returns `id`, `username`, `status`, `activeInternalSquads[]`, plus `tag` (<=16, `[A-Z0-9_]`) and `description` (free text). Squad writes: `PATCH /api/users` `activeInternalSquads: [uuid]` (full replace) or the bulk squad endpoints. `GET /api/internal-squads` only has `membersCount`, not members. Scoped API tokens exist (`/api/tokens`, `/api/tokens/scopes`). | `libs/contract` | HIGH |
| F9 | Xray also has runtime `RoutingService.AddRule/RemoveRule/ListRule` over gRPC, which would allow restart-free rule edits. Remnawave node does not expose it and the Xray API socket is node-internal. Not usable in v1.1; record as a future optimisation only. | `app/router/command/command.proto` | MEDIUM |

Consequence of F1+F3+F5: with "one inbound, one port" and `user`-based rules, **per-squad LAN access is necessarily a static rule list of numeric ids inside the config profile**, and **every change of a LAN squad's member list costs one Xray restart on each node that carries that squad's rule**. The design below minimises how often that happens and removes any writer conflict.

---

## 2. Recommended architecture

```
 group_vars/all                 host_vars of node            host_vars of Panel host
  xvpn_lan_squads:               xvpn_node_lan_squads: [..]   xvpn_ad_sync_* (AD, group->squad map)
   lan-hq:    [10.1.0.0/16]      (opt-in, default [])
   lan-branch:[10.2.0.0/24]      xvpn_node_lan_cidrs: []   <- mutually exclusive with the above
        |                              |                               |
        v                              v                               v
 +-------------------------------------------------+        +---------------------------+
 | role node (MODIFIED)                            |        | role ad_sync (NEW)        |
 |  lan.yml  : mode + envelope validation          |        |  Quadlet oneshot + timer  |
 |  template : skeleton + N tagged squad rules     |        |  (rootless, Panel host)   |
 |  register : remnawave_config_profile            |        |  LDAPS -> AD (read only)  |
 +--------------------|----------------------------+        |  http://127.0.0.1:3000    |
                      | delegate_to Panel host              +------------|--------------+
                      v                                                  |
        +---------------------------------------------------------------+-----+
        |  plugins/module_utils/lan_rules.py  (NEW, pure stdlib, no ansible)    |
        |   lan_user_rules(declared_squads, users) -> {squad: sorted ids}       |
        |   apply_user_lists(config, lists)        -> config'                   |
        |  imported by remnawave_config_profile AND vendored into ad_sync image |
        +---------------------------------+-------------------------------------+
                                          v
                           Remnawave Panel API (config profile = Xray config)
                                          |  PATCH only when normalized diff != empty
                                          v
                           node: Xray restart (F5) only on rule diff
```

### The ownership rule (answers "who writes, how to avoid fights")

**Both write, but both compute the same pure function of the same source of truth, so they cannot fight.**

- Source of truth for membership = the Panel (`activeInternalSquads` of every user, read from the Panel, never from AD directly and never from a stored copy of the previous rule).
- Source of truth for structure = the declaration (`xvpn_lan_squads` + per-node opt-in), rendered by the playbook into the profile skeleton.
- `lan_user_rules(...)` maps (declared squad names, Panel users) -> sorted list of id strings per squad. Deterministic, ordering-stable, no timestamps.
- **Playbook path:** `remnawave_config_profile` gets a new option `lan_squads` (list of `{name, cidrs}`). Before comparing with the stored profile it fetches users, runs `lan_user_rules`, and injects the `user` arrays into the declared rules (exactly like `inject_keys` injects Reality keys today). A converged profile therefore compares equal -> no PATCH -> `changed=0` (preserves the v1.0 idempotence guarantee and the pending-apply protocol).
- **Sync path:** after the AD phase the service scans every config profile for rules whose `ruleTag` starts with `xvpn-lan:`, recomputes the user arrays from fresh Panel state, and PATCHes a profile only when the normalized arrays differ. It never touches anything else in the profile (own BLOCK, finalRules, dns, inbounds, keys).
- Residual race: playbook read-modify-write vs sync PATCH within the same few hundred ms. Each writer re-reads immediately before PATCH and the sync does a read-back check; a lost write is healed by the next timer tick (<= interval) and always fails closed (see section 4). No cross-container file lock is introduced (SELinux/rootless cost is not worth it).
- No special "preserve stored lists" mode is needed: because the playbook recomputes membership itself, it never wipes the sync's work, and an AD-less operator can still populate lists by running the playbook after manual squad edits.

### Rule shape in the profile (squad mode)

Order (first match wins; extends Phase 4 D-04):

```
[0] (only with LAN-DNS) inboundTag xvpn-dns -> DNS-DIRECT        # unchanged from v1.0
[1] ip: own CIDRs                 -> BLOCK                       # unchanged, still first client rule
[2..k] per declared+enabled squad, one rule each:
      {"type":"field","ruleTag":"xvpn-lan:<squad>",
       "user":["<id>", ...],        # sentinel "xvpn-noone" when the squad has no members (F4)
       "ip":["<squad cidrs>"], "outboundTag":"DIRECT"}
[k+1] ip: xvpn_node_blocked_cidrs -> BLOCK                       # unchanged (deny by default for everyone else)
```

- DIRECT outbound `finalRules` = `[block own, allow <union of the node's enabled squad CIDRs>]` (envelope). Even a wrong `user` list can never reach beyond the envelope; this is the same second layer v1.0 uses.
- A user in several squads matches several allow rules; union semantics, order among squad rules is irrelevant (sort by squad name for stable diffs).
- Deny by default is structural: a user absent from every list falls through to the private-range BLOCK and still gets internet on the final DIRECT (v1.0 behaviour), no new rule is needed.
- `domainStrategy: IPIfNonMatch` + `routeOnly` (CR-01) stays mandatory; `user`+`ip` rules rely on the second (resolved-IP) matching pass for domain destinations. **Must be proven in the spike** against pinned Xray 26.11.9 (the Phase 4 spike only proved ip-only rules).

---

## 3. Component boundaries: new vs modified

### NEW

| Component | Responsibility | Talks to |
|-----------|----------------|----------|
| `plugins/module_utils/lan_rules.py` | Pure stdlib functions: `lan_user_rules`, `apply_user_lists`, `RULE_TAG_PREFIX="xvpn-lan:"`, sentinel constant, normalisation. No `ansible` imports so it is unit-testable and vendorable into the sync image. | imported by module; copied into ad_sync image |
| `roles/ad_sync` (Panel host) | Service user (via `podman_rootless`), Quadlet `.container` (`Type=oneshot`, `Network=host` to reach `127.0.0.1:3000`) + `.timer`, rendered config (AD URL, base DN, group->squad map, grace days), Podman secrets for LDAP bind password and AD CA bundle, scoped Panel API token, `OnFailure=` hook into role `notify`. | AD over LDAPS 636, Panel API on loopback |
| `files/xvpn_ad_sync/` (Python app) | AD read-only query (nested groups via `1.2.840.113556.1.4.1941`), user lifecycle, squad assignment, then the LAN-rules reconcile phase using `lan_rules.py`. Tiny urllib client of its own (cannot import `module_utils/remnawave.py`, which needs ansible). Pure `reconcile(ad_state, panel_state, now) -> actions` core, I/O at the edges. | AD, Panel |
| filter `node_lan_squads_errors` (next to `node_lan_errors`) | Validation of declaration: CIDR syntax, no overlap with own/blocked, envelope vs LAN-DNS servers, squad name rules, no regex chars issue in ruleTag. | role node |

### MODIFIED

| Component | Change |
|-----------|--------|
| `roles/node/defaults + meta/argument_specs` | `xvpn_lan_squads` (dict squad -> [CIDR], declared in group_vars, global) and per-node `xvpn_node_lan_squads` (list of squad names enabled on this node, default `[]`). `xvpn_node_lan_cidrs` unchanged. |
| `roles/node/tasks/lan.yml` | Mode selection + hard assert of mutual exclusion (`xvpn_node_lan_cidrs` non-empty AND `xvpn_node_lan_squads` non-empty => fail before any change); compute envelope = union of enabled squad CIDRs; run existing `node_lan_errors` on the envelope (LAN-DNS servers must be inside the envelope); unknown squad name => fail. |
| `roles/node/templates/config-profile.json.j2` | New `squad` branch next to the `lan` branch: N tagged rules with sentinel users, DIRECT finalRules from the envelope. The `lan`/no-LAN branches are byte-for-byte unchanged (existing inventories keep `changed=0`). |
| `roles/node/tasks/register.yml` | Pass `lan_squads` to `remnawave_config_profile`; effective Panel squads for the node = `xvpn_node_squads` U enabled LAN squads (otherwise users of a LAN squad would not see the node, and `prune_except` would strip them). |
| `plugins/modules/remnawave_config_profile.py` | New option `lan_squads`; injects user arrays (via `lan_rules`), new `enforce` branch: between own BLOCK and blocked BLOCK there must be exactly the declared tagged squad rules (replaces today's "exactly one LAN rule" check, which stays for `required_lan_cidrs` mode); user-arrays treated as non-drift only when equal to the computed ones. Mutually exclusive with `required_lan_cidrs`. |
| `playbooks/panel.yml` / `site.yml` | Include `ad_sync` when `xvpn_ad_sync_enabled`. |
| Molecule node-vm scenario | Needs Panel users + squads created through the API, expected `-> DIRECT` / `-> BLOCK` per user. |
| docs `lan-access.md` (en, ru), `variables.md` | New mode, restart cost, migration from `xvpn_node_lan_cidrs`. |

### UNCHANGED (verified to need nothing)

`remnawave_internal_squad` (already creates missing squads and prunes exactly), `remnawave_node` (already re-syncs when the profile changed), `remnawave_host`, pending-apply marker protocol, edge/Traefik, backup, hardening.

---

## 4. Data flow

**Playbook converge (node.yml):** group_vars squads + host_vars opt-in -> lan.yml validates -> template renders skeleton -> (on Panel host) module fetches users -> `lan_user_rules` -> injects ids -> normalized diff -> PATCH only if different -> node `wait_applied` if changed.

**Sync run (timer, every N minutes):**
1. Read AD groups -> desired `{ad_user: set(squads)}`. Abort without writing if AD is unreachable, the bind fails, or the result is implausible (empty, or drops by more than a configured percentage): protects from mass-disable on an AD outage.
2. Read Panel users where `tag == "AD"` (ownership marker; users without it are never touched).
3. Apply: create new users (username mapped to `[A-Za-z0-9_-]{3,36}`, keep AD objectGUID in `description`), set `activeInternalSquads` exactly for managed squads, disable leavers immediately (stamp departure date in `description`), delete after N days, re-enable a returner (same row => same id => same subscription link) after re-reconciling squads.
4. Re-read Panel users, compute user arrays, PATCH each affected profile once (grants and revokes in the same PATCH), read back, verify.
5. Exit non-zero on any failure so `OnFailure=` alerts fire; next tick is a safe retry (everything is level-triggered/idempotent, no local state needed; state lives in Panel fields so Postgres backups cover it).

**Fail-closed properties**
- Sentinel `"xvpn-noone"` (non-numeric, can never equal an id) instead of `[]` for empty squads (F4). The module and the sync must never emit an empty `user`; enforce in `lan_rules.py` and in the enforcer.
- Disable is the revoke that matters (F6: gRPC removeUser, no restart, immediate). Departed users keep their ids in LAN lists until deletion; this is harmless (not on Xray) and means **leavers cause no restart**. Rule restarts happen only when a user *joins or leaves a LAN squad while active* or is deleted/created into a LAN squad.
- A returning user: squads reconciled first, then enable.

**Restart-cost controls (answers "cost of frequent profile updates")**
- One PATCH per profile per run, only when the normalized diff is non-empty; unchanged runs send nothing (matches F5: same config => no restart).
- Default interval 15 min (variable); membership changes within an interval coalesce into one restart.
- Per node, only profiles that carry a rule for a changed squad are patched; nodes with no LAN squads are never restarted by sync.
- Document that LAN-squad joins/leaves bounce that node's connections for a few seconds; do not promise zero-downtime. Restart-free edits via Xray `AddRule` (F9) are a future idea, not v1.1.

---

## 5. Per-node vs global

- **Global declaration, per-node opt-in.** `xvpn_lan_squads` (group_vars/all) says what a squad means; `xvpn_node_lan_squads` (host_vars) says which of them this node's physical LAN can actually reach. Default `[]` means the node has no squad LAN (internet only) - the safe default.
- Why opt-in and not "all squads on all nodes": a node outside the subnet would send `10.1.x.x` traffic out its own default route, which can leak into an unrelated corporate network or hit provider-private ranges. The envelope in finalRules also stops this being broader than declared.
- Guard rail (recommended, optional variable): on the node run `ip route get <first host of each enabled CIDR>` and warn (or fail when strict) if the route leaves via the default gateway/public interface, i.e. the subnet is not on-link/routed from this node.
- Same squad on two nodes with different reachable LANs is not expressible (one CIDR set per squad). If needed later: per-node override dict `xvpn_node_lan_squad_cidrs`. Deferred; note it in requirements as a known limitation.
- Mutual exclusion is per node (not per inventory): node A may stay on `xvpn_node_lan_cidrs` while node B uses squads. Both modes feed the same template with disjoint branches.

---

## 6. Patterns to follow

1. **Level-triggered reconcile, no local state.** Same philosophy as `remnawave_*` modules. The sync keeps nothing but its config; departure timestamps live in Panel `description` (verify max length in the spike; fallback: encode in `tag`+`expireAt`).
2. **Shared pure core, thin I/O shells** (`lan_rules.py`, `reconcile`). Unit tests under `tests/unit` without Panel/AD, like the existing stdlib+fake-Panel tests.
3. **Declaration beats override** stays: the `enforce_*` family gets one more branch; an `xvpn_node_profile_override` cannot delete squad rules or reorder them before own BLOCK.
4. **Dedicated, scoped API token for the sync** created at deploy time on the Panel host (Panel keeps `/api/tokens` scopes); stored as a Podman secret, never on the controller. Revocable independently of the module token.

## 7. Anti-patterns to avoid

- **Encoding squad in username/email or using regex over ids.** Email is a number (F1/F3); regex cannot select a squad and an invalid regexp is silently ignored.
- **`"user": []` for empty squads** (F4, fail-open). Always sentinel.
- **Sync as sole writer of rules and playbook as "preserve what I find".** Leaves an AD-less operator with no way to populate lists and makes first converge produce fail-closed-but-empty lists; the shared-function design is simpler and idempotent.
- **Sync writing the whole profile from its own template.** It would duplicate node facts (own CIDRs) it cannot know. Sync edits only `xvpn-lan:*` rules' `user` arrays in the stored profile.
- **Patching on every timer tick** (restart storm) - always diff first.
- **Using AD as the live membership source for rules.** Rules follow Panel membership (also covers manual UI edits); AD only drives the Panel.
- **Coupling AD sync to the node role** or running it on node hosts: it needs the Panel token and loopback API (Panel host only).

---

## 8. Scalability

| Concern | 50 users | 1 000 users | 10 000 users |
|---------|----------|-------------|--------------|
| Rule size | trivial | ~10 KB of ids per squad rule, fine | ~100 KB per rule; Xray matches by linear scan of exact strings per connection (cheap for thousands, measure at 10k); consider splitting by squad only |
| Users API paging | 1 page | 1 page (max 1000) | 10 pages per run, fine |
| Restart frequency | rare | bound by interval and LAN-squad churn | batch window / longer interval recommended |
| AD query | single | paged LDAP (page size 500) | paged, nested-group matching rule still OK |

---

## 9. Suggested build order (dependency-driven)

1. **Spike (first, throwaway, on a VM with a real Panel + pinned node):** (a) create a user, confirm access-log `email:` equals Panel `id`; (b) `user`+`ip` rule with a domain destination under `IPIfNonMatch` + `routeOnly`; (c) empty `user: []` behaviour (confirm F4) and sentinel; (d) `ruleTag` survives a Panel PATCH/GET round-trip and the module's normalisation; (e) rule change restarts Xray, user add does not (F5/F6) and how long clients are disconnected; (f) 1 000-id rule load. Gate for everything else.
2. **`lan_rules.py` + unit tests**, then **`remnawave_config_profile` `lan_squads`** (injection + enforce) with fake-Panel unit tests. Everything downstream depends on these two.
3. **Node role squad mode**: variables, argument_specs, `lan.yml` validation and mutual exclusion, template branch, `register.yml`, squad union; node-vm e2e with API-created users: member reaches LAN, non-member gets internet only, member of squad A cannot reach squad B CIDR, own address still blocked, old `xvpn_node_lan_cidrs` inventory still `changed=0`. Docs (en/ru).
4. **`ad_sync` role + app**: needs step 2 for its rules phase. Sub-order: Panel-side lifecycle with an injected fake AD (unit), then real LDAP (CI: Samba AD DC or OpenLDAP container for LDAPS + memberOf/nested groups), then Quadlet timer + secrets + `notify` hook, then VM-tier test on the Panel host (SELinux enforcing, rootless, loopback API, LDAPS to a test AD).
5. **Integration e2e + hardening of the seams**: AD change -> sync -> rules -> Xray restart -> client behaviour; playbook run while sync populated lists stays `changed=0`; backup/restore keeps ids and rules consistent; docs and migration notes.

Phase mapping for the roadmap: P6 = spike + shared lib + module (steps 1-2); P7 = node squad mode (3); P8 = AD sync (4); P9 = integration/e2e/docs (5). P7 and P8 only share `lan_rules.py`, so P8 could start after P6 if parallelism is wanted.

**Research flags**
- P6: needs the live spike above (the only unverified Xray behaviours are `user`+`ip`+domain and the `ruleTag` round-trip).
- P8: needs phase research for AD specifics (LDAPS CA trust under SELinux, nested groups, paging, `userAccountControl` disabled flag, objectGUID handling, test AD container choice) and image build approach (`.build` Quadlet vs prebuilt image with pinned `ldap3`).
- P7: standard patterns, low risk once the spike passes.

## 10. Open decisions for requirements

1. Managed-squad semantics for AD users: exact set of all Panel squads (hard "exact") vs exact only within squads named in the AD mapping (leaves hand-added squads). Recommended: managed set only, documented.
2. Disabled/leaver ids stay in LAN lists until deletion (recommended: no restart on leave) vs prune immediately (restart per leaver).
3. Interval and optional "grant window" (batch grants to off-hours); default 15 min, no window in v1.1.
4. Route-reachability check: warn vs fail default.
5. AD username mapping (dots, case, length >36) and collision policy.

## Sources

- remnawave/backend tag 3.4.11: `src/common/helpers/xray-config/xray-config.validator.ts`, `src/modules/nodes/events/add-user-to-node/add-user-to-node.handler.ts`, `src/modules/config-profiles/config-profile.service.ts`, `libs/contract/commands/users/*`, `libs/contract/models/users.schema.ts`, `libs/contract/api/controllers/{internal-squads,api-tokens}.ts`, `prisma/schema.prisma` - HIGH
- remnawave/node tag 3.4.6: `src/modules/handler/handler.service.ts`, `src/modules/xray-core/xray.service.ts`, `src/modules/internal/internal.service.ts` - HIGH
- XTLS/Xray-core main (latest release v26.11.9): `app/router/condition.go` (UserMatcher + regexp), `app/router/config.go` (empty user list), `infra/conf/router.go` (ruleTag), `app/router/command/command.proto` (AddRule) - HIGH
- In-repo: `roles/node/{templates/config-profile.json.j2,tasks/lan.yml,tasks/register.yml,defaults/main.yml}`, `plugins/modules/remnawave_config_profile.py`, `.planning/milestones/v1.0-phases/04-*/04-CONTEXT.md` (D-01, D-04, deferred variant B) - HIGH
