# Project Research Summary: milestone v1.1

**Project:** xvpn.remnawave (Ansible collection `xvpn.remnawave`, v1.0 shipped)
**Milestone scope:** per-squad LAN subnets via Xray user-matched routing rules in the single 443 inbound (deny by default, union for multi-squad users, old `xvpn_node_lan_cidrs` mode kept); AD to Panel user sync as a rootless timer on the Panel host
**Domain:** group-based network ACL on a proxy/VPN node, plus directory (AD/LDAP) to VPN-panel user provisioning
**Researched:** 2026-12-06
**Confidence:** MEDIUM overall (HIGH on Panel/Xray source facts, MEDIUM on design; nothing spiked on a live VM yet)

## Executive Summary

v1.1 adds two things to a working v1.0 system. First, a node can grant a Panel user access to an internal LAN subnet, and access is decided per squad: a squad maps to a set of CIDRs, a user gets the union of the CIDRs of every squad they belong to, and anyone in no LAN squad gets no LAN. Second, Active Directory group membership is pulled into Remnawave users by a periodic job that creates, disables, re-enables and eventually deletes users. Experts build group-based VPN ACLs as an allow-list with implicit deny and union semantics, and directory sync as a level-triggered, one-way job with a dry-run, an ownership marker, and safety guards that stop an empty or partial directory result from disabling everyone.

The recommended approach rests on one hard constraint from the sources: Xray's routing `user` matcher can only select concrete client identifiers, so per-squad LAN access is a static list of user keys inside the config profile. Every change to a LAN squad's member list therefore becomes a profile change and an Xray restart on the nodes that carry that squad. The design keeps one inbound and one port, places the per-squad rules after the own-address BLOCK and before the private-range BLOCK, and uses an always-present sentinel so an empty squad can never fail open. Both the Ansible playbook and the sync compute user lists from the same pure function over Panel state, so they converge instead of fighting. The global squad-to-CIDR map is declared in group_vars, and each node opts in to the squads its physical LAN can reach. Each squad gets its own DIRECT outbound with its own finalRules, so a DNS-rebinding name cannot reach a LAN that the user does not own.

The main risks are fail-open routing (an empty `user` array, or a shared finalRules allow-union), restart storms from frequent profile PATCHes, and a sync that disables or deletes real users after an AD outage or a bad filter. Each has a concrete mitigation in the sections below. The biggest open question is what Xray actually sees as the client `email`: the Panel numeric `id` or the Remnawave `username`. The rule shape depends on it, so it is the first spike item and is listed under Reconciled Conflicts.

## Reconciled Conflicts (decisions the roadmapper must not re-open)

The four research files disagree on five points that matter for the design, plus several smaller ones. Each is resolved below with a recommendation. Items marked SPIKE are to be confirmed on a live Panel plus pinned node before the decision is locked.

### C1. What Xray sees as the client `email`: Panel `id` or `username` (SPIKE #1)

- **STACK.md and FEATURES.md** say the Xray identity is the Remnawave `username`. STACK cites `handler.service.ts` passing `item.username` to xtls-sdk. PITFALLS cites the same `removeUser(tag, username)` call and "forum/docs" for the value.
- **ARCHITECTURE.md (F1)** says the email is `String(users.id)`, read from backend 3.4.11: `xray-config.validator.ts` `addUsersToInbound` sets `email: user.id.toString()`, and `add-user-to-node.handler.ts` sends `username: id.toString()` to the node. The node parameter is named `username`, but the value the Panel sends is the id.
- **Assessment:** ARCHITECTURE's evidence is two source-level reads that name the actual value. The other files rely on the parameter name, plus docs and forum posts. Lean toward **id**, but do not lock it until the spike proves it.
- **Recommendation:** Implement a single function `xray_client_key(user) -> str` in `lan_rules.py`, with the default returning `str(user.id)`. Only this function changes if the spike shows username. The spike checks the node access log `email:` field for a freshly created user.
- **Design consequences if id (default):**
  - Rule lists contain numeric strings. A Panel username change does not break routing.
  - A deleted and recreated user gets a new id, so a name reuse cannot inherit LAN rights. This closes PITFALLS 14 and most of 6 without extra code.
  - Backup/restore keeps ids because it uses the same Postgres DB.
  - The sync maps AD users to Panel ids through the API (`users/stream` returns `id`). The username mapping then matters only for creating users in the Panel, not for routing.
- **Consequences if username:** rule lists hold the normalised lowercase username. Renames in AD or Panel break rules. The name-reuse guards in PITFALLS 14 and the GUID-suffix collision policy in PITFALLS 6 become mandatory.
- Spike verdict (Phase 6): confirmed `id`: `evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c1.json` (`email_key: id`, a re-created username gets a new id, rename via PATCH does not change the username).
- **Sentinel must work for both:** use `xvpn:noone`. It is non-numeric and contains a colon, which is outside the username charset `^[a-zA-Z0-9_-]+$`. The value `xvpn-noone`, which ARCHITECTURE proposed, is a valid username and must not be used.

### C2. Squad-to-CIDR declaration scope (user decision vs cross-site leak risk)

- The user decision is that the squad-to-CIDR map is declared globally in group_vars.
- PITFALLS 8 warns that overlapping RFC1918 ranges across sites leak between sites, and proposes a per-node opt-in selector.
- ARCHITECTURE section 5 proposes the same shape: global `xvpn_lan_squads` plus per-node `xvpn_node_lan_squads` (default `[]`).
- **Recommendation (reconciled shape):**
  ```yaml
  # group_vars/all (global meaning, user decision)
  xvpn_lan_squads:
    lan-hq:     { cidrs: ["10.1.0.0/16"] }
    lan-branch: { cidrs: ["10.2.0.0/24"] }

  # host_vars/<node> (opt-in, default [] = internet only)
  xvpn_node_lan_squads: [lan-hq]
  ```
  - The global map is validated for CIDR syntax and squad names only.
  - Node-local validation (own-CIDR overlap, blocked-range overlap, LAN-DNS inside the envelope) runs only over the squads the node opts in to.
  - Overlap between declared squads is an informational warning.
  - The cross-site leak is prevented by the opt-in, not by the global map. A node that is not opted in to a squad renders no rule for it.
  - The Panel-side membership is global. The sync must update the profiles of every node that carries the squad, not just one.
  - Limitation, deferred: the same squad with different CIDRs on different nodes (`xvpn_node_lan_squad_cidrs` override). Record it in requirements as a known limit.
  - Optional guard: `ip route get <first host of each enabled CIDR>` on the node, warn by default and fail only in strict mode, to catch subnets that are not on-link.

### C3. One DIRECT outbound with union finalRules, or one DIRECT per squad (DNS-rebinding IN-01)

- **ARCHITECTURE** keeps one `DIRECT` outbound whose finalRules allow the union of all enabled squad CIDRs.
- **PITFALLS 2** shows that this reopens the rebinding hole closed in v1.0 IN-01. A user with no squad matches no squad rule, falls through to the default DIRECT, and the union allow in its finalRules lets a name that flips to a LAN IP reach the LAN. Finalrules are per outbound, not per user.
- **Recommendation: adopt PITFALLS.**
  - One freedom outbound per squad: `DIRECT-<squad>` (outbound tag from a sanitised squad name), with `finalRules [block own, allow <that squad's CIDRs>]`, `domainStrategy: UseIP`.
  - The default `DIRECT` carries only `block own`. It has no LAN allow. The private-range BLOCK covers everything else.
  - Routing rule: `user:[keys] + ip:[squad CIDRs] -> DIRECT-<squad>`. ARCHITECTURE's `outboundTag: DIRECT` in the rule shape changes accordingly.
  - Membership stays in `user` arrays only. Outbound definitions contain no users, so a membership change does not change the outbounds. A change of the outbound set happens only when a squad is declared or removed.
  - A user in squads A and B gets the union. A rebinding hit from A's rule into B's CIDR is blocked by A's finalRules. This fails closed and is documented.
  - Needs the spike: per-squad outbounds plus `UseIP` plus finalRules plus `user`+`ip` on a domain destination, on pinned Xray 26.11.9.
  - Spike verdict (Phase 6): confirmed on Xray 26.11.9: 33 matrix cells true, rebinding blocked, cache-on legs true (`evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c3.json`); one cell flaked in the superseded run 48228992500 and was closed by the user as a harness flake (2026-12-09).

### C4. Empty `user` list fails open (both agree; mechanism chosen here)

- **Confirmed by both** (ARCHITECTURE F4, PITFALLS 1): Xray's `config.go` adds the user condition only when `len(UserEmail) > 0`, so `"user": []` matches everyone.
- **Difference:** ARCHITECTURE renders a sentinel; PITFALLS renders nothing for an empty squad.
- **Recommendation: sentinel, always.** The squad rule is always present, so the profile structure is stable and `enforce_declared` stays simple. Only the `user` array changes with membership. Omitting the rule changes the structure on every membership change and complicates both the diff and the enforcer.
- **Sentinel value:** `xvpn:noone`, see C1.
- Spike verdict (Phase 6): confirmed: `user: []` fails open (`asserts.empty_user_fails_open: true`), the sentinel squad admits nobody (`evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c3.json`).
- **Defence in depth:** `lan_rules.py` and `remnawave_config_profile` both refuse to emit, and refuse to accept, an empty `user` on any rule that points to a `DIRECT-*` outbound. Add mutation-checked unit tests (empty squad, squad with only filtered-out members).

### C5. CI AD fixture: Samba AD or OpenLDAP (STACK corrected)

- **STACK** suggests OpenLDAP with the memberOf overlay as an option, and says a full Samba AD is heavy.
- **PITFALLS 26** says OpenLDAP does not implement `LDAP_MATCHING_RULE_IN_CHAIN` (1.2.840.113556.1.4.1941) or the bitwise UAC match (1.2.840.113556.1.4.803), so an OpenLDAP-only green build proves nothing about the AD-specific filters.
- **Recommendation: adopt PITFALLS.**
  - Unit tests (container tier, fast): a fake LDAP source for paging, thresholds, username mapping, lifecycle, and the diff logic.
  - VM tier, nightly or on PR to main: **Samba AD DC** as the fixture for the AD-specific filters (nested groups, UAC bit, paged results, `objectGUID`).
  - An OpenLDAP LDAPS container is acceptable only for TLS-transport tests (CA trust, hostname, failure on bad cert). It must not be used to claim the AD filters work.
  - Verify on the spike that Samba AD accepts 1.2.840.113556.1.4.1941 and 1.2.840.113556.1.4.803 in the chosen version (MEDIUM, from practitioner knowledge).
  - Spike verdict (Phase 6): 803, LDAPS with CA validation and paging confirmed; 1941 unstable across identical runs (true once, false twice), so the user chose client-side expansion of nested groups (`samba-1941-client-side-expand`); the Samba fixture runs under root podman, fixture only (`evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/samba.json`).

### Additional conflicts (smaller, resolved here)

| # | Topic | Files in conflict | Recommendation |
|---|-------|-------------------|----------------|
| C6 | Profile write lock | ARCHITECTURE: no cross-container lock. PITFALLS 4: shared `flock` between sync and playbook module | No cross-writer lock. Rely on level-triggered convergence: re-read immediately before PATCH, read-back after, next timer tick heals a lost write. The sync's own overlap is prevented by `Type=oneshot` plus `flock -n` in the unit, so a timer tick during a manual run exits 0 with a log line. Residual race: a stale playbook write can briefly re-add a removed LAN member until the next tick. Document it. |
| C7 | What causes a restart | STACK: any membership change restarts every node that uses the profile. ARCHITECTURE F5/F6: membership churn is not a restart, only a routing change is | Refined: only a change to a LAN rule's `user` list restarts, because the list is part of the routing block (F5). Non-LAN squad changes never restart. Leavers do not PATCH (see Implications), so leaving causes no restart while joining does. **SPIKE:** confirm that a user-list-only PATCH restarts Xray, and measure client session impact. |
| C8 | Managed squad set for AD users | PITFALLS 7 and STACK: exact set (replace). FEATURES and ARCHITECTURE open decision 1: manage only the mapped squads, keep the rest | Managed set = squads referenced by the AD group map plus the baseline squad(s) that carry the node inbound. Other squads on the user are preserved by read-modify-write of `activeInternalSquads`. Assert at startup that the baseline carries the node inbound (a user with no inbound squad cannot connect). Requirements must record this. |
| C9 | Per-squad DNS | FEATURES section B: user-scoped DNS-DIRECT rules per squad, table stakes. PITFALLS 11 and ARCHITECTURE: single union `xvpn_node_lan_dns`, global DNS-DIRECT, residual existence oracle accepted | Adopt PITFALLS: no per-squad DNS in v1.1. Xray DNS queries are issued by the resolver and probably carry no user identity, so a user-scoped DNS rule is probably not matchable (**SPIKE**, MEDIUM). Document the residual: a no-LAN user can observe that an internal name exists, but cannot reach it. |
| C10 | Sync token scopes | STACK: `users:*` plus read on internal-squads. PITFALLS 19: adds config-profiles read/write. ARCHITECTURE: the sync PATCHes profiles | The sync needs config-profiles write as well. Token scopes: `users:*`, `internal-squads:read`, `config-profiles:read,write`. Exact strings from `GET /api/tokens/scopes` on 3.4.11. |
| C11 | Ownership marker and deletion deadline | STACK: tag `AD_SYNC` plus `description` `ad:guid=...;off=...`. FEATURES, ARCHITECTURE, PITFALLS: `tag=AD`, plus a "metadata API" in PITFALLS 6 | Tag `AD_SYNC` (within 16 chars, matches STACK). Store objectGUID and the disable timestamp in `description`, which is a verified field. Do not depend on a metadata API whose shape is unverified (LOW). |
| C12 | Stale IDs and name reuse | PITFALLS 6 and 14: GUID-suffix collision policy and name-reuse guards | Moot under the id-keyed design (C1). Keep these guards only if the spike proves username is the key. |

## Key Findings

### Recommended Stack

Only additions and changes for v1.1 are listed. The v1.0 stack (Podman 6, Quadlet, Traefik 3.7.x, Postgres 18.4, Valkey 9, backend 3.4.11, node 3.4.6, molecule and ansible-lint 26.11) is unchanged.

**Core additions:**
- **python-ldap 3.4.7** from the EL10 AppStream RPM `python3-ldap`: the LDAPS client. Supported by the distro, gets security updates through dnf-automatic, supports paged results and `OPT_X_TLS_CACERTFILE`. Rejected: `ldap3` (last release 2021, EPEL-only); the `ldapsearch` CLI (LDIF scraping for security-sensitive data).
- **A small local container image** built on the Panel host by a Quadlet `.build` unit, from a pinned Rocky minimal base plus `python3 python3-ldap`. A `Type=oneshot` `.container` and a `.timer` run it as the service user. Rejected: host Python or a host venv, pip at build time, a registry pipeline.
- **Plain stdlib `urllib` Panel client** inside the sync. The existing `module_utils/remnawave.py` imports `ansible.module_utils` and cannot be reused in the container. Share the contract knowledge, not the file.
- **`Network=host`** for the sync, consistent with Traefik on the same host, so `127.0.0.1:3000` is reachable and LDAPS egress uses the host resolver. No new listening port, firewall rule, or Traefik route.
- **Podman `Secret=` as a file mount** for the bind password (`type=mount`, `mode=0400`), created via `containers.podman.podman_secret` with `no_log`. The CA bundle is a read-only file mount (`:ro,Z`).
- **Scoped API token** for the sync, separate from the bootstrap `["*"]` token (see C10).

**Remnawave 3.4.11 contract facts that drive the design:**
- Users are listed with `GET /api/users/stream?tag=AD_SYNC&size=1000&cursor=...` (keyset). No username filter.
- `POST /api/users` requires `username` (3–36 chars, `^[a-zA-Z0-9_-]+$`) and `expireAt`. Set a far-future `expireAt` so the Panel never expires AD users itself.
- `PATCH /api/users` takes a `username` or `id` selector. Status accepts only `ACTIVE` or `DISABLED`. `activeInternalSquads` is a full replace. Username cannot be renamed.
- Enable and disable are available as `POST /api/users/{id}/actions/enable|disable`. Re-enable keeps `shortUuid`, so the subscription link survives.
- Bulk squad update takes up to 500 user ids. Per-user PATCH is fine at AD scale (hundreds).
- `email` is nullable and is not the Xray identity (C1). Leave it null in v1.1.

**Ansible-side additions:** one new role (`ad_sync`, or a task set in `panel`), no new collection. `containers.podman` >=1.21.2 is already required and provides `podman_secret`. Quadlet via `template`, `systemd_service scope: user`. `argument_specs` validates an `ldaps://` URL only, a non-empty group map, delete-days >= 1, and `dry_run` default false.

**Do not add:** `ldap3`, pip packages, `sssd`/`realmd`/Kerberos (a read-only LDAPS bind is enough), `community.general` LDAP modules (the sync must run without Ansible), a database or state file (Panel `tag`/`description` is rebuild-safe), `requests`/`httpx`, a second Xray inbound per squad (violates single-443), `podman-auto-update`.

### Expected Features

**Must have (table stakes):**
- Global squad-to-CIDR map validated at preflight (CIDR syntax, squads exist). Fail loudly on unknown squads.
- Implicit deny: a user in no LAN squad gets internet through the node and no LAN. Structural, from the existing private-range BLOCK.
- Per-squad allow rules (`user` + `ip` -> `DIRECT-<squad>`), placed after the own-address BLOCK and before the private-range BLOCK.
- Union for multi-squad users (one rule per squad, so the union falls out naturally).
- Mutual exclusion with `xvpn_node_lan_cidrs`, asserted per node. Existing inventories with neither variable keep `changed=0`.
- Rule updates on membership change without a full redeploy. The sync drives this.
- Idempotent convergence between playbook and sync (`changed=0` both ways).
- Sync: LDAPS with CA verification, nested groups via `LDAP_MATCHING_RULE_IN_CHAIN`, UAC disabled-account filter, paging, ownership tag, exact squads for the managed set (C8), disable immediately, delete after N days (0 = never), re-enable the same user on return (same id and subscription), dry-run, safety limits, journald summary, failure to the existing notify hook.
- Leaver policy: disable now, delete only after the deadline, and only for tagged users that are DISABLED with their own deadline stamp.

**Should have (differentiators, pick carefully):**
- Preflight "effective ACL" report (user to subnets), printed in check mode. Cheap once the rule builder exists.
- e2e matrix A/B/C/D (member of X, member of Y, both, neither) with negatives, including the rebinding case.
- Per-squad port and protocol restrictions (`{cidr, ports}`). Keep the schema extensible, ship CIDR-only first.
- Warning on overlapping CIDRs across declared squads.
- Per-run change summary to the webhook (`notify_on: [changes, guard, error]`).
- Username normalisation with deterministic collision reporting (only if the username key is chosen, C1).
- `--explain <user>` for support.

**Defer (v1.2+ or later):**
- Per-squad DNS (C9), per-node CIDR override, per-group traffic or expiry overrides, `accountExpires` mapping (gate behind an option), adoption of pre-existing untagged users, non-AD LDAP flavours (design the config so they are possible, test only AD), Prometheus metrics, restart-free rule edits via Xray `RoutingService` (not exposed by remnanode).

**Anti-features (do not build):** a second inbound per group; allow rules before the own-address BLOCK; per-user ACL editing in Ansible; deny-list model; silent ignore of an unknown squad name; squad inferred from name patterns; delivering subscription links; passwords or credentials from AD; touching untagged users; bidirectional sync; delete on leave; uncapped delete; real-time sync; running the sync as a daemon; `regexp:` in `user` or encoding authorisation in usernames.

### Architecture Approach

The shape is: a pure stdlib `plugins/module_utils/lan_rules.py` (`lan_user_rules`, `apply_user_lists`, `xray_client_key`, the sentinel, sorting, the `xvpn-lan:` ruleTag prefix) is imported by the `remnawave_config_profile` module on the controller and vendored into the sync image. Both writers compute the same deterministic function over Panel state, so they converge (C6). The node role gets a squad branch in the profile template next to the existing LAN branch. The byte output of the no-LAN and `lan_cidrs` branches must not change.

**Rule shape (first match wins, extends v1.0 Phase 4 D-04):**
```
[0] (only with LAN DNS) inboundTag xvpn-dns -> DNS-DIRECT        # unchanged
[1] ip: own CIDRs                              -> BLOCK           # unchanged, first client rule
[2..k] per declared and enabled squad, sorted by name:
      {"type":"field","ruleTag":"xvpn-lan:<squad>",
       "user":["<key>", ...],          # never empty; sentinel "xvpn:noone" if no members
       "ip":["<squad cidrs>"], "outboundTag":"DIRECT-<squad>"}
[k+1] ip: xvpn_node_blocked_cidrs              -> BLOCK           # unchanged
```
- Per-squad outbounds: `freedom`, `finalRules [block own, allow <squad CIDRs>]`, `domainStrategy: UseIP` (C3). Default DIRECT: `finalRules [block own]` only.
- Keep `domainStrategy: IPIfNonMatch` plus `routeOnly` (CR-01). The `user`+`ip` rule on a domain destination depends on the second, resolved-IP pass. Prove it in the spike.
- Deny by default is structural: a user absent from every list falls through to the private BLOCK and gets internet on the default DIRECT.

**Ownership:** Playbook owns the outbounds, own BLOCK, squad-to-CIDR map, DNS, and sentinel structure. Sync owns only the `user` arrays of `xvpn-lan:*` rules, computed from fresh Panel state, and only when the normalised arrays differ from the stored profile. The sync never writes the whole profile and never touches DNS, own BLOCK, finalRules, inbounds or keys.

**Components:**

| Component | Status | Responsibility |
|-----------|--------|----------------|
| `plugins/module_utils/lan_rules.py` | NEW | Pure functions: rule-key derivation, user lists, apply to config. Unit-tested without Ansible, vendored into the image. |
| `roles/ad_sync` | NEW | Rootless service user, `.build` plus `Type=oneshot` `.container` plus `.timer`, rendered config, Podman secrets (bind password, CA), scoped token, `OnFailure=` to `notify`. |
| `files/xvpn_ad_sync/` | NEW | AD read (nested groups, UAC, paging), lifecycle reconcile, LAN-rule refresh via `lan_rules.py`. Pure `reconcile(ad_state, panel_state, now) -> actions` core, I/O at the edges. Its own urllib client. |
| `node` filter `node_lan_squads_errors` | NEW | Validates the declaration: CIDR syntax, no overlap with own or blocked, envelope vs LAN-DNS, squad-name to outbound-tag sanitisation. |
| `roles/node` defaults and argument_specs | MODIFIED | `xvpn_lan_squads` (global), `xvpn_node_lan_squads` (per-node opt-in, default `[]`). |
| `roles/node/tasks/lan.yml` | MODIFIED | Mode selection, hard assert of mutual exclusion per node, envelope computation, unknown-squad failure. |
| `roles/node/templates/config-profile.json.j2` | MODIFIED | New squad branch. Existing branches byte-for-byte unchanged. |
| `roles/node/tasks/register.yml` | MODIFIED | Effective Panel squads for the node = `xvpn_node_squads` plus enabled LAN squads, so `prune_except` does not strip LAN members' node access. |
| `remnawave_config_profile` | MODIFIED | New `lan_squads` option, injects `user` arrays, new enforce branch for the per-squad shape. Mutually exclusive with `required_lan_cidrs`. |
| docs `lan-access` (en, ru), `variables.md` | MODIFIED | New mode, restart cost, migration order. |

**Unchanged:** `remnawave_internal_squad`, `remnawave_node`, `remnawave_host`, the pending-apply protocol, edge/Traefik, backup, hardening.

**Patterns:** level-triggered reconcile with no local state (departure timestamps live in Panel `description`); shared pure core with thin I/O shells; declaration beats override (the `enforce_*` family gets one more branch, and an override cannot delete or reorder squad rules); one scoped sync token, revocable independently of the module token.

**Anti-patterns:** encoding squad in username or email, or regex over ids; `"user": []`; sync as sole writer of rules; sync writing the whole profile from its own template; patching on every timer tick; AD as the live membership source for rules (Panel is the source, so manual UI edits are covered too); running the sync on node hosts.

### Critical Pitfalls

1. **Empty `user` renders a fail-open LAN rule** (PITFALLS 1). Prevention: sentinel always (C4), refuse empty `user` in both the renderer and the module, mutation-checked tests, e2e negative for a squad with no members.
2. **Shared finalRules allow-union reopens the rebinding hole** (PITFALLS 2). Prevention: per-squad `DIRECT-<squad>` outbounds, default DIRECT with `block own` only (C3), VM negatives for a rebinding name from a no-squad user and from squad A into squad B's CIDR.
3. **Every LAN-list change is a profile PATCH and an Xray restart** (PITFALLS 3, ARCHITECTURE F5). Prevention: PATCH only when the normalised diff is non-empty, one PATCH per profile per run, 15 min default interval, leavers do not PATCH, sequential node patching with `wait_applied`, document the few-second disconnect. Confirm the cost in the spike (C7).
4. **Empty or partial LDAP result triggers mass disable or delete** (PITFALLS 5). Prevention: any LDAP error, missing final paging cookie, size-limit error, or empty result for a mapped base group aborts the run before any write. Canary check (mapped groups exist, bind account readable). Thresholds on disables and deletes (`max(5, 20%)`), with an explicit one-shot override only. Deletion needs a prior disable, an elapsed deadline, a cap per run, and K consecutive successful runs. Dry-run by default on first install. Kill-switch file. Failure goes to `notify`.
5. **Identity keyed on name** (PITFALLS 6, 14). Under the id-keyed design this is largely moot (C1, C12). Under username keying it becomes mandatory: objectGUID stored in `description`, deterministic username mapping, collision handling, GUID-based re-enable only.
6. **Sync touches users it does not own** (PITFALLS 7). Prevention: `tag = AD_SYNC`, list only tagged users, never re-enable a user disabled by an admin, preserve unmapped squads (C8), assert the baseline squad carries the node inbound.
7. **Secret and TLS handling** (PITFALLS 18, 19). LDAPS with verification always on, no insecure option, DC FQDNs matching the certificate SAN, CA as a read-only file mount, bind password as a mount-type Podman secret with fingerprint idempotence, never in unit files or `command:` arguments, never logged.

Also relevant: DST and clock handling for the delete deadline (PITFALLS 21: store UTC, never delete when the clock moved backwards), and paging, `member` ranged retrieval, nesting and primary-group caveats (PITFALLS 16: query users with the matching-rule filter, do not read `member`, document that VPN groups must not be primary groups).

## Implications for Roadmap

Phase numbers continue from v1.0 (phases 1 to 5). The roadmapper finalises them. The order below extends ARCHITECTURE's P6 to P9 and splits its AD sync phase in two.

### Phase 6: Spike and design lock (gate)
**Rationale:** Every later phase depends on five unverified Xray and Panel behaviours. Nothing else should be planned until they are proven or the design is changed.
**Delivers:** Recorded decisions for C1 (id vs username), C3 (per-squad outbounds with `UseIP` and finalRules), C4 (sentinel), `ruleTag` round-trip through Panel PATCH/GET, cost and session impact of a user-list-only restart (C7), disable-drops-live-sessions on the Panel, profile size at 1k, 5k and 20k users (PATCH body limit, node restart time), sync token scope strings, Samba AD fixture feasibility (C5), and the C9 DNS matchability check.
**Addresses:** the gate for all table-stakes A features.
**Avoids:** PITFALLS 1, 2, 3, 10, 13.
**Research flag:** YES. This is a live spike on a VM with a real Panel and a pinned node.

### Phase 7: Shared rule core and config-profile module
**Rationale:** Both writers depend on it. Pure and testable without Ansible or AD, so it can proceed while the spike result is being confirmed, using the most likely key.
**Delivers:** `lan_rules.py` (`xray_client_key`, `lan_user_rules`, `apply_user_lists`, sentinel, sorting, ruleTag prefix); `remnawave_config_profile` `lan_squads` option (inject user arrays, enforce per-squad shape, refuse empty `user`, refuse non-declared outbounds); user API client in `module_utils` (list via stream, get, create, patch, enable, disable, squads); fake-Panel unit tests with mutation checks; golden profiles (no-LAN, two squads, empty squad, multi-membership).
**Uses:** the `remnawave_*` module pattern, stdlib only.
**Implements:** the shared pure function (ownership rule).
**Avoids:** PITFALLS 1, 2, 9, 10 (no regexp), 13 (size guard in the renderer).
**Research flag:** NO, once Phase 6 is closed.

### Phase 8: Node squad mode (Mode B) and end-to-end matrix
**Rationale:** Depends on Phase 7 and gives a usable feature without AD: operators can populate squads by hand and still get LAN rules.
**Delivers:** variables and argument_specs (`xvpn_lan_squads`, `xvpn_node_lan_squads`); `lan.yml` validation and per-node mutual exclusion; template squad branch; `register.yml` effective squads; migration path from `xvpn_node_lan_cidrs` (no outage, no leak window, C15 in PITFALLS); docs en and ru; node-VM e2e matrix A/B/C/D with negatives, the rebinding case, own address still blocked, and an old inventory still `changed=0`.
**Addresses:** table-stakes A (squad map, deny by default, union, exclusivity); deferred C9 stays out.
**Avoids:** PITFALLS 8, 9, 11 (accepted and documented), 15.
**Research flag:** NO. Standard patterns once the spike passes.

### Phase 9: AD sync core (Panel lifecycle, no deployment)
**Rationale:** The lifecycle and safety logic is the largest source of data-loss risk, so it should be built and tested in isolation before any timer runs against a real Panel. It can start after Phase 7; it does not need Phase 8.
**Delivers:** Pure `reconcile(ad_state, panel_state, now) -> actions` with I/O at the edges; LDAPS client behind a thin interface (python-ldap); nested-group query with `1.2.840.113556.1.4.1941`, UAC filter plus client-side re-check, paging to the final cookie; username mapping (or id-based path per C1); lifecycle (create, disable now, delete after N days with deadline in `description`, re-enable the same user); managed squad set (C8); safety guards (C6 and PITFALLS 5); dry-run; idempotence; one PATCH per run for profile refresh via `lan_rules.py`; structured logging; fake LDAP and fake Panel unit tests, including empty, partial, failing, and 1,200-user and 2,000-member fixtures.
**Addresses:** the sync table stakes and safety limits.
**Avoids:** PITFALLS 5, 6, 7, 12, 16, 17, 21, 22.
**Research flag:** YES for AD specifics (LDAPS CA under SELinux, Samba AD fixture, UAC and matching-rule behaviour on the chosen Samba version, `description` length, Panel throttler).

### Phase 10: AD sync deployment and integration
**Rationale:** Deployment and SELinux are the most likely failures on EL10 enforcing. They come last, after the logic is proven.
**Delivers:** `ad_sync` role (rootless `.build`, `Type=oneshot` `.container`, `.timer` with `Persistent=true`, `RandomizedDelaySec`, `Network=host`, file-mount secrets, CA mount, scoped token, `OnFailure=` to notify, `flock -n` in the unit); VM-tier test on enforcing AlmaLinux or Rocky with a Samba AD DC (`ausearch -m avc` clean, no booleans added by reflex); integration e2e (AD change to sync to rules to Xray restart to client behaviour); playbook run during sync stays `changed=0`; backup and restore keeps ids and rules consistent; migration guide (run sync first with no LAN rules, then flip nodes to squad mode).
**Addresses:** the deployment and integration half of the sync.
**Avoids:** PITFALLS 4 (residual, C6), 15, 19, 20, 23, 24, 26.
**Research flag:** YES. Rootless `.build` plus oneshot plus timer under SELinux enforcing is not verified.

### Phase Ordering Rationale

- The spike (6) gates the design. Every later phase assumes its result, and C1, C3 and C7 change the rule shape if they fail.
- The shared core (7) comes before both the node mode (8) and the sync (9) because both writers depend on the same function (ownership rule).
- Node mode (8) comes before the sync deployment (10) so the routing feature is proven with hand-populated squads first, and the sync is only added on top of a working path.
- The sync logic (9) and deployment (10) are split so that data-loss safety is tested with fakes before the timer ever touches a real Panel.
- Phases 8 and 9 both depend only on 7 and could run in parallel if wanted.

### Research Flags

Needs research or spike during planning:
- **Phase 6:** live Xray and Panel behaviour (all five unknowns above).
- **Phase 9:** AD specifics, Samba AD fixture and filter support, `description` and throttling limits.
- **Phase 10:** rootless `.build` plus oneshot plus timer under SELinux enforcing; LDAPS to AD and loopback to the Panel without AVCs; microdnf availability in the pinned Rocky minimal tag.

Standard patterns (skip research-phase):
- **Phase 7:** pure functions and fake-Panel tests, following the existing module conventions.
- **Phase 8:** variables, template branch and e2e matrix, following the v1.0 Phase 4 patterns.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | MEDIUM-HIGH | Panel 3.4.11 contract and python-ldap choice are HIGH (read from tagged sources, package listings). Container build under rootless and SELinux is MEDIUM (not run). `microdnf` in the pinned minimal tag is unverified. |
| Features | MEDIUM-HIGH | Remnawave user contract HIGH. AD and LDAP behaviour is well-established (HIGH for matching rules and UAC bits, MEDIUM for what users expect). Xray `user` semantics MEDIUM until the spike. |
| Architecture | HIGH on facts, MEDIUM on design | F1 to F8 read from upstream source. The design is unspiked; the rule shape depends on C1, C3, C7. |
| Pitfalls | MEDIUM-HIGH | Xray condition and config source reads HIGH. AD limits HIGH for the documented ones, MEDIUM for Samba coverage. Rootless and SELinux details LOW to MEDIUM. |

**Overall confidence:** MEDIUM. The Remnawave and Xray facts are well sourced. The design is credible but three of its foundations (C1, C3, C7) are not yet proven on a live node, and the AD test fixture is not yet chosen.

### Gaps to Address

- **C1, Xray client key (id or username).** Spike: create a user, check the node access-log `email:` field, and check that a `user` rule matches it. Until then, the design uses `xray_client_key()` with the id default.
- **C3, per-squad outbounds with `UseIP` and finalRules on a domain destination.** Spike on Xray 26.11.9 with a rebinding fixture. Until then, C3 is the recommendation, not a proven fact.
- **C7, restart cost of a user-list-only change and client session impact.** Spike: measure the disconnect with a long-lived TCP connection through the node.
- **Disable drops live sessions?** The Panel must drop connections on disable, or "disable immediately" is not true. Spike with a live connection and a VM assertion that it dies within seconds.
- **Profile size ceiling.** Spike at 1k, 5k and 20k users against the PATCH body limit (measured: the global JSON body limit is 100 MB, not 100 KB; a 20k-entry PATCH of 228 KB was accepted, no env setting needed) and node restart time. Document the supported ceiling.
- **Sync token scope strings.** `GET /api/tokens/scopes` on 3.4.11, then confirm that the C10 set can do every call. Spike verdict (Phase 6): the four-scope set works on 3.4.11 (`evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c10.json`); creating 1000 users saw no HTTP 429, so no throttler was observed on the user-create path.
- **Samba AD fixture.** Confirm the chosen Samba version supports 1.2.840.113556.1.4.1941 and 1.2.840.113556.1.4.803 and runs in CI within a reasonable time (C5).
- **`description` length limit and marker format.** Test a realistic `ad:guid=...;off=...` string. Fallback: encode the deadline in the tag and `expireAt`.
- **C9, whether a user-scoped DNS rule is matchable at all.** Spike. If it is not, DNS stays global (current recommendation).
- **Rootless `.build` plus `Type=oneshot` plus timer under SELinux enforcing**, and LDAPS and loopback egress without AVCs. Phase 10 AVC probe. Escalate via checkpoint rather than adding a boolean by reflex.
- **Requirements-level decisions not settled by research:** managed squad set (C8), disabled and leaver ids left in LAN lists until delete (recommended: yes, no restart on leave), username rename policy (only if username keying), route-reachability check default (warn), interval (15 min), and whether the first install is dry-run only.

## Sources

### Primary (HIGH confidence)
- `remnawave/backend` tag 3.4.11, `libs/contract/commands/users/*`, `libs/contract/models/users.schema.ts`, `libs/contract/api/controllers/{users,internal-squads,api-tokens}.ts`, `src/common/helpers/xray-config/xray-config.validator.ts` (email = `user.id.toString()`), `src/modules/nodes/events/add-user-to-node/add-user-to-node.handler.ts` (`username: id.toString()`), `src/modules/config-profiles/config-profile.service.ts`, `prisma/schema.prisma`.
- `remnawave/node` tag 3.4.6, `src/modules/handler/handler.service.ts` (`addVlessUser`/`removeUser` with the `username` parameter), `src/modules/xray-core/xray.service.ts`, `src/modules/internal/internal.service.ts` (`isNeedRestartCore`, emptyConfig hash).
- XTLS/Xray-core main (shipped 26.11.9): `app/router/condition.go` (`UserMatcher`: exact match, `regexp:` unanchored, invalid entries ignored), `app/router/config.go` (`if len(rr.UserEmail) > 0`), `infra/conf/router.go` (`ruleTag`), `app/router/command/command.proto` (`AddRule`/`RemoveRule`).
- Xray routing docs https://xtls.github.io/en/config/routing.html (first match, AND semantics).
- PyPI: python-ldap 3.4.8 (2026-09-16), ldap3 2.9.1 (2021-07-18). Rocky 10 mirror: `python3-ldap-3.4.7-1.el10`, `openldap-2.6.13-1.el10`. EPEL 10: `python3-ldap3-2.9.1`.
- Docker Hub tags `rockylinux/rockylinux` (`10.3.20261112.0-minimal`).
- Existing repo: `roles/node/{templates/config-profile.json.j2,tasks/lan.yml,tasks/register.yml,defaults/main.yml}`, `plugins/modules/remnawave_config_profile.py`, `roles/panel/tasks/bootstrap.yml`, `.planning/milestones/v1.0-phases/04-*/04-CONTEXT.md` (D-01, D-04), `04-SECURITY.md` (T-04-03, T-04-17, T-04-18, IN-01, AR-04-01).

### Secondary (MEDIUM confidence)
- Remnawave docs on squads and routing https://docs.rw/learn-en/server-routing (squads only select inbounds; no per-user routing).
- Podman Quadlet `.build` docs https://docs.podman.io/en/latest/markdown/podman-build.unit.5.html (rootless use implied, not stated).
- Microsoft AD documentation: `LDAP_MATCHING_RULE_IN_CHAIN` 1.2.840.113556.1.4.1941, bitwise AND 1.2.840.113556.1.4.803, `userAccountControl` ACCOUNTDISABLE 0x2, MaxPageSize 1000, MaxValRange 1500 (well-documented, not re-fetched this session).
- Practitioner patterns from Keycloak LDAP federation, Authentik LDAP source, Grafana and GitLab LDAP sync, Tailscale, OpenVPN Access Server and Pritunl group ACLs (disable-then-delete, dry-run, empty-result guard, ownership scoping).

### Tertiary (LOW confidence, needs validation)
- Samba AD support for the matching rules listed above in the chosen version (C5).
- Panel throttler values, `description` length, metadata API shape, drop-connections on disable.
- The claim that Xray DNS queries carry no user identity (C9).
- `microdnf` presence in `rockylinux/rockylinux:10.3.20261112.0-minimal`.

---
*Research completed: 2026-12-06*
*Ready for roadmap: yes, after Phase 6 spike items are scheduled. Phases 7 and 9 may be planned in parallel with the spike.*
