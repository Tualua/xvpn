# Domain Pitfalls: v1.1 (per-squad LAN subnets + Active Directory sync)

**Domain:** Adding per-user Xray routing and an AD -> Remnawave user sync to the existing `xvpn.remnawave` collection (v1.0 shipped; EL10, SELinux enforcing, rootless Podman + Quadlet)
**Researched:** 2026-12-06
**Scope:** Only mistakes specific to ADDING these two features to the v1.0 system. v1.0 pitfalls (rootless ports, ACME, Quadlet ordering, SELinux basics) are archived with the v1.0 milestone and are not repeated.
**Overall confidence:** MEDIUM-HIGH. Xray matcher semantics and Remnawave API contract were read from upstream source (HIGH). AD/LDAP behaviour is well-known practitioner knowledge (HIGH for limits and matching rules, MEDIUM for rootless-container details). Anything not verified is tagged LOW and is a spike item.

Evidence legend: [SRC] read from upstream source this session; [DOC] official docs; [V1.0] proven in v1.0 artifacts (04-SECURITY.md, `roles/node/templates/config-profile.json.j2`); [KNOWLEDGE] practitioner knowledge, not re-verified; [LOW] unverified, spike first.

---

## Facts that drive everything below (verified)

| Fact | Source | Consequence |
|------|--------|-------------|
| Xray `user` matcher: plain entries are compared **exactly and case-sensitively** (`u == user`); an entry starting with `regexp:` (and longer than 7 chars) is compiled as Go RE2 and matched with `MatchString` (**unanchored**); an **invalid regexp is silently dropped**; no wildcard/prefix syntax | `XTLS/Xray-core app/router/condition.go` [SRC], routing docs [DOC] | Never emit `regexp:` unless anchored (`^...$`) and unit-tested. Case must be normalised by the sync. |
| The condition is added **only if the `user` list is non-empty** (`if len(rr.UserEmail) > 0`). A rule with `"user": []` silently loses its user condition and becomes an `ip`-only rule | `app/router/config.go` [SRC] | An empty squad renders a rule that grants the squad's CIDR to **everyone** (fail-open). Highest-severity new pitfall. |
| Several fields in one rule are ANDed; first matching rule wins, top to bottom; no match = first outbound | routing docs [DOC] | A user rule without `ip` is a catch-all for that user. A user rule must always carry `user` AND `ip`. |
| The Xray "email" of a Remnawave user is its **username** (node calls `xtlsApi.handler.removeUser(tag, username)`; Panel injects only `{id, email}` into `clients`, and empties `settings.clients` of the stored profile) | `remnawave/node handler.service.ts` [SRC]; forum/docs [DOC] | `user` matchers must contain Remnawave usernames. Users are added/removed over the gRPC handler API, **without** an Xray restart. The routing rules live in the profile, so changing them DOES restart (see Pitfall 3). |
| Remnawave username: `^[a-zA-Z0-9_-]+$`, **3-36 chars**; `tag`: `^[A-Z0-9_]+$`, max 16; `expireAt` is **required** on create; status enum `ACTIVE/DISABLED/LIMITED/EXPIRED`; update status only accepts `ACTIVE`/`DISABLED` | `libs/contract/commands/users/*` [SRC] | AD `sAMAccountName`/UPN (dots, `@`, spaces, 1-2 chars, >36) will be rejected by the API. Needs a deterministic mapping with collision handling. |
| `activeInternalSquads` on user update is the **full** set (replace semantics); bulk squad update takes max 500 `userIds`; `GET /users` is offset-based with LIKE filters (documented as expensive); `GET /users/stream` is keyset-paged (size <= 1000, filter by `tag`) | contract [SRC] | "Exact squad membership" is natural with replace semantics but also wipes squads set by hand; use `users/stream?tag=` for listing. |
| API tokens have **scopes** (`scopes: string[]`, default `['*']`); creating a token is forbidden via an API key (admin JWT only) | `api-tokens/create.command.ts` [SRC] | The sync should get a least-privilege token, created by the existing admin-bootstrap step. [LOW] which scope names exist: read `get-scopes` on the live Panel. |

---

## Critical Pitfalls

### Pitfall 1: Empty or missing `user` list renders a fail-open LAN rule
**What goes wrong:** Squad `eng` has CIDR `10.20.0.0/16` and zero members (new squad, sync not yet run, all members left). The template renders `{"type":"field","user":[],"ip":["10.20.0.0/16"],"outboundTag":"DIRECT-eng"}`. Xray drops the empty user condition, so every client on the node gets that LAN. The same applies if a Jinja loop yields `[]` or the value is `undefined`-coerced to `[]`.
**Why it happens:** Natural to render one rule per squad in `group_vars`. Empty list "looks" like "nobody" but Xray treats it as "no constraint".
**Consequences:** Silent LAN access for all users; deny-by-default (a v1.1 requirement) is violated while every normal test (member gets LAN) still passes.
**Prevention:**
- Render a squad rule only when its resolved user list is non-empty; otherwise emit nothing.
- Enforce it in `remnawave_config_profile.enforce_declared` (the module already guards own BLOCK / order): refuse any client rule whose `user` key is present but empty, and refuse any rule with `outboundTag` of a LAN outbound that lacks a non-empty `user`.
- Unit test (mutation-checked like `test_nodns_*`): empty squad, squad with only disabled users, squad whose members are all filtered out.
- E2E negative: user of a squad with no members' LAN gets blocked; a user with no LAN squad cannot reach any declared CIDR.
**Detection:** Golden-profile diff showing a rule with `"user": []`; e2e negative `client-no-lan-squad -> LAN` returning data.
**Phase:** Node/LAN routing phase (first). Must be in the tracer.

### Pitfall 2: `finalRules` allow-union silently becomes the weak second layer (regresses v1.0 IN-01 / rebinding defence)
**What goes wrong:** In v1.0, `DIRECT` has `finalRules [block own, allow <LAN>]` and routing is "the fast first layer, finalRules the authoritative second layer" [V1.0, 04-RESEARCH]. With per-squad rules, the single DIRECT outbound must allow the **union** of all squad CIDRs, because finalRules are per outbound, not per user. A DNS-rebinding name (public IP at routing time, LAN IP at dial time with `UseIP`) from a user **without** that squad passes the routing layer (no rule matched -> default DIRECT) and then passes finalRules because the union contains the LAN. Same for a user of squad A reaching squad B's CIDR.
**Why it happens:** Treating the v1.0 profile shape as reusable by just adding `user` to the LAN DIRECT rule.
**Consequences:** Deny-by-default holds for literal IPs and for names resolving consistently, but not for rebinding, i.e. exactly the class IN-01 closed. This is a security regression that CI from v1.0 would not catch.
**Prevention:**
- **One freedom outbound per squad** (`DIRECT-<squad>`), each with `finalRules [block own, allow <that squad's CIDRs>]`, `domainStrategy: UseIP`; routing rule `user:[...] + ip:[squad CIDRs] -> DIRECT-<squad>`.
- The default `DIRECT` (internet) outbound has **no allow-LAN entry** (only `block own`; built-in private-range fallback then blocks everything private), exactly the v1.0 no-LAN shape.
- A user in two squads: rule A then rule B; a rebinding hit from A's rule into B's CIDR is blocked by A's finalRules (fail closed, acceptable and documented).
- Extend `enforce_declared` and the DNS-DIRECT pin checks (T-04-03, T-04-17, T-04-18) so overrides cannot add an `allow` for a CIDR the squad does not own, cannot let a client rule target DNS-DIRECT, and cannot reorder own BLOCK.
- Add VM negatives: rebinding domain from a no-LAN user, rebinding from squad A into squad B CIDR (reuse the `lan-domain-own` / `lan-domain-undeclared` fixture style).
**Detection:** Gate case where a name flips between public and LAN IP returns data for a non-member.
**Phase:** Node/LAN routing phase. Needs a short spike on Xray 26.11.9 (per-squad outbounds + `UseIP` + finalRules) before plans are written (same spike-first discipline as Phase 4).

### Pitfall 3: Every membership change = profile PATCH = Xray restart for all clients on the node
**What goes wrong:** `user` lists live in the config profile, and the v1.0 PATCH-then-restart behaviour is already accepted for upgrades (AR-04-01). If the sync PATCHes the profile each time AD membership changes (daily joiners/leavers, nightly timer), all clients on every affected node are disconnected; long-lived TCP through the node (SSH, RDP, DB sessions into the LAN) breaks. Thousands of users make changes frequent.
**Why it happens:** User add/remove is cheap (gRPC, no restart), so it is easy to forget that rules are not.
**Consequences:** Daily disconnect storms; operators learn to disable the timer; users flap; Panel marks the node unhealthy during restart.
**Prevention:**
- Only PATCH when the **semantic rule set changes** (sorted, deduplicated user lists per squad compared to the stored profile); never on a no-op run (idempotence also protects the `changed=0` gate).
- **Do not touch the profile for leavers.** A DISABLED/deleted Remnawave user is removed from Xray by the Panel, so a stale name in a list is inert; prune stale names lazily when the profile is PATCHed for another reason or on a rare maintenance run (this keeps "disable immediately" without a restart).
- Only joiners to a LAN squad force a PATCH. Batch all joiners of one run into a single PATCH; add `xvpn_sync_min_rule_update_interval` (e.g. 15 min) and an optional "maintenance window" variable.
- Patch nodes sequentially and wait for `connected` (existing `remnawave_node` wait logic) rather than all at once.
- [LOW] Spike alternative: Xray runtime routing API (`RoutingService` add/remove rule) would avoid restarts but remnanode does not expose it and rules would not survive a restart; treat as unsupported unless the spike finds a supported path. Document the restart-on-join trade-off in the README instead.
**Detection:** `changed` on the sync job when AD data did not change; node uptime resets in Panel; restart count per day metric/log line.
**Phase:** Node/LAN routing phase (rendering and diff) and Sync phase (when to call it). Decide ownership in the design step (see Pitfall 4).

### Pitfall 4: Playbook and sync overwrite each other (profile has two writers; read-modify-write race)
**What goes wrong:** The profile is rendered by the playbook (structure, own BLOCK, CIDRs) and the user lists change from the sync. If the playbook renders `user` lists from inventory (empty) it wipes sync's lists (fail-closed outage plus restart). If the sync PATCHes from a stale copy while a playbook run PATCHes, the Panel has no ETag/version so the last writer wins (lost update). Both also fight over `xvpn_node_squads` prune, and over `activeInternalSquads` on users.
**Prevention:**
- Single code path: one shared Python module/function computes `rules = f(squad->CIDR map, Panel squad membership)`; the playbook and the sync both call it. The playbook never reads lists from inventory.
- The module that PATCHes the profile **preserves** unknown/derived parts exactly like it already preserves `privateKey`/`shortIds`, and compares semantically before writing.
- One lock on the Panel host: the sync takes `flock` on a lock file (e.g. `/run/user/<uid>/xvpn-sync.lock` or a path in the service user's state dir); the playbook-side module takes the same lock (non-blocking with retry) before any profile/user write. The Quadlet timer service must not start while the lock is held (`flock -n` and exit 0 with a log line, so a timer tick during a playbook run is skipped rather than failed).
- Playbook should also `systemctl --user stop xvpn-sync.timer` NOT be required; stopping a timer in a play makes `changed` noise and risks leaving it stopped after a failed run.
- Ownership table in docs: playbook owns {outbounds, own BLOCK, squad->CIDR, DNS}; sync owns {AD-tagged users, their squads, derived `user` lists}.
**Detection:** `changed` on consecutive playbook runs; user list in Panel shrinks after a deploy; two `PATCH` in the Panel log within seconds.
**Phase:** Architecture decision before both phases; enforced in the Sync integration phase with a concurrent-run test (run timer unit and playbook module simultaneously in the VM tier).

### Pitfall 5: Empty/partial LDAP response triggers mass disable and mass delete
**What goes wrong:** AD returns an empty or truncated user set and the sync treats absence as "left". Causes: wrong/changed base DN; service account lost read ACL on the OU (AD returns **zero entries without an error**); size limit hit without paging (`sizeLimitExceeded` with partial results); connection dropped mid-page; DC replication lag/RODC; group renamed; a transient LDAPS TLS failure handled as "no results" by an over-broad `except`.
**Consequences:** Every VPN user disabled in one run; if deletion is not independent, deleted after the retention interval; subscription links lost.
**Prevention (all of these, they compose):**
1. Treat any LDAP exception, incomplete paging (no final cookie), or `SIZELIMIT_EXCEEDED` as a **hard failure of the run before any write**.
2. **Canary checks before diffing:** the mapped group objects must exist (search for each group DN/object and fail if missing), the service account's own entry must be readable, and the user set must be non-empty.
3. **Safety threshold:** abort when disables in this run exceed `max(5, 20% of managed users)` (both variables; defaults conservative) or when the AD set shrank by more than that versus the last successful snapshot. Override only with an explicit one-shot flag, never a persistent default.
4. **Plan/apply split:** the same binary supports `--dry-run` that prints the full diff (create/enable/disable/delete/squad changes); first install defaults to dry-run until the operator flips a variable. The timer logs counts every run.
5. Delete phase is independent and stricter: delete only users disabled by sync for >= N days **and** still absent in K (>= 2) consecutive **successful, threshold-passing** runs; cap deletes per run; deletion never runs in a run that aborted.
6. Kill switch: a variable plus a file flag (`/…/state/paused`) that makes runs read-only.
7. Wire failure into the existing notify role (`OnFailure=` hook) so a threshold abort pages someone instead of silently skipping.
**Detection:** run summary showing disables >> typical; ACL change in AD; repeated aborts.
**Phase:** Sync core phase (design in from the first commit; do not retrofit). Unit test with a fake LDAP returning empty/partial/failed pages.

### Pitfall 6: Identity keyed on name instead of a stable AD identifier (rename, reuse, duplicates)
**What goes wrong:** Keying on `sAMAccountName`/mapped username: (a) AD rename -> sync creates a new Remnawave user with a new subscription link and disables the old; (b) a new hire gets a leaver's name -> the disabled old Remnawave user (pending delete) is "returned" and re-enabled with the **old link and old LAN rights** for a different person; (c) two AD accounts map to the same Remnawave username after sanitisation (`john.smith` and `john_smith`, truncation at 36).
**Prevention:**
- Key on `objectGUID` (or `objectSid`), store it on the Remnawave user (user metadata endpoint exists in the contract; `description` as a fallback; [LOW] confirm metadata API shape on 3.4.11) so the mapping survives a restore of the Panel DB and is covered by the existing Postgres backup. A local sqlite/json state file on the Panel host alone is lost on host rebuild and creates duplicates.
- Deterministic username mapping: lowercase, replace everything outside `[a-z0-9_-]` with `_`, enforce 3..36 (pad/reject below 3, truncate with a stable suffix such as 4 hex of the GUID above 36). On collision append a GUID suffix; **never** adopt an existing user by name alone unless GUID matches.
- Rename in AD (same GUID, new name): either keep the Remnawave username unchanged (recommended, stable links and stable `user` rule entries) or document it as unsupported. Remnawave username is the Xray email, and changing it also changes the rule key.
- Re-enable ("returned before the deadline, old link") only when GUID matches.
- Case: Xray compares case-sensitively; always emit the lowercased username in `user` lists and create users lowercased, otherwise a mixed-case Panel user is never matched (fail-closed but a confusing outage). Check how Panel treats duplicates differing in case [LOW].
**Detection:** two Remnawave users with the same GUID in metadata; a user whose GUID differs from AD but status ACTIVE.
**Phase:** Sync core phase (data model decision first).

### Pitfall 7: Sync touches users it does not own, or mixes administrative state
**What goes wrong:** Admin-created users (or users made via the UI/other tools) are disabled/deleted because they are "not in AD"; users disabled manually by an admin are re-enabled by the next run because AD says active; users get only the AD-mapped squads and **lose the baseline squad that holds the node inbound** (a user in no squad has no access to the node at all, which is worse than "internet without LAN").
**Prevention:**
- Marker: create AD users with `tag=AD` (tag allows `[A-Z0-9_]{..16}`) and list **only** `users/stream?tag=AD`; never touch untagged users. The tag is the ownership contract, documented.
- Record the reason when sync disables (metadata/description: `disabled-by-sync <ts>`); only re-enable users disabled by sync; leave admin-disabled alone and report.
- Squad calculation: `desired = baseline_squads ∪ squads(mapped AD groups)`; `baseline` default `[Default-Squad]` (or the squads that carry the node inbounds, tied to `xvpn_node_squads`). Assert at startup that every referenced squad exists in the Panel (`create: false`; do not auto-create squads from AD data) and that every LAN-capable squad also carries the node inbound (users need the inbound to connect).
- Replace semantics of `activeInternalSquads`: documented as "exact" for AD-tagged users; hand-added squads on AD users are removed on the next run (this is the requirement; surface it in docs).
- Unmanaged squad scope: squads not mentioned in the group->squad map must be preserved only if explicitly listed in `keep_squads`; default is exact.
**Phase:** Sync core + lifecycle phases.

### Pitfall 8: Squad -> CIDR is global but nodes sit in different LANs
**What goes wrong:** `squad -> CIDR` in group_vars is global. A node in site A receives rules for a squad whose CIDR belongs to site B; if both sites use overlapping RFC1918 ranges (very common: `10.0.0.0/8`, `192.168.x`) the node routes site-B-intended users into site A's LAN, a cross-site leak. Also the v1.0 assertions (CIDR must be in blocked ranges, not own, DNS server must be inside a LAN CIDR and not the node's) are evaluated per node and fail unexpectedly for squads that are not meant for this node.
**Prevention:** Per-node selector `xvpn_node_lan_squads` (subset of the global map; default empty = no LAN on that node, mirrors v1.0 "no LAN unless declared"); validation runs on the node host over only the selected squads; DNS servers per squad are validated against that squad's CIDR union; mutual exclusion with `xvpn_node_lan_cidrs` asserted with a clear message (`both set -> fail`, naming both variables; empty-vs-undefined handled so existing inventories with neither variable are unchanged).
**Phase:** Node/LAN routing phase (variable design).

### Pitfall 9: Rule order regressions relative to the proven v1.0 block
**What goes wrong:** New squad rules inserted before the own BLOCK, or after the blocked-CIDR BLOCK (never match), or interleaved between squads so that a broad squad CIDR shadows a narrower squad's rule for the same user (first match wins; both DIRECT-\<squad\> outbounds have different finalRules).
**Required order (extends v1.0 [V1.0]):** 0 dns-tag -> DNS-DIRECT (only with LAN DNS; documented deviation D-04), 1 own BLOCK, 2..n squad rules (`user` AND `ip` -> DIRECT-\<squad\>, deterministic order sorted by squad name), n+1 blocked-CIDR BLOCK. Everything else (IPIfNonMatch, `routeOnly: true`, sniffing) unchanged.
**Prevention:** extend `enforce_declared` to know the squad-rule shape and to fail on any other client rule; add golden profiles (no-LAN, squad-mode with two squads, squad-mode with an empty squad, squad-mode multi-membership) to `scripts/selfsteal/render.yml` comparisons; keep `test_*_before_own` style negatives for squad rules.
**Overlap semantics to document:** a user in squads A and B gets the union; destination in both CIDRs goes through the first rule's outbound (sorted order), which can differ in finalRules but both allow that CIDR, so behaviour is equivalent.
**Phase:** Node/LAN routing phase.

### Pitfall 10: `regexp:` shortcuts and username-convention routing
**What goes wrong:** Tempting to avoid the restart (Pitfall 3) by `regexp:^lan-.*` on username so squad membership is encoded in the name. This couples naming to authorization, makes "exact squad membership" meaningless, and unanchored/invalid regexes are silently wrong (unanchored match, invalid pattern silently ignored, `regexp:` of exactly 7 chars treated as a literal).
**Prevention:** Do not encode authorization in usernames. If regex is ever used, anchor it, validate it in the module with Go-compatible RE2 semantics (no lookahead/backreference), and test the "invalid is ignored" behaviour. Default: exact usernames only. Confirm the shipped Xray accepts `regexp:` for `user` (present in Xray `main`; the version in node 3.4.6 per v1.0 notes is 26.11.9; [LOW] verify by a rendered-rule probe, as Xray silently ignores unsupported/invalid entries).
**Phase:** Node/LAN routing phase.

---

## Moderate Pitfalls

### Pitfall 11: LAN DNS names leak/enumerable by users without a LAN squad
**What goes wrong:** The `dns` block is global in Xray. Any user connecting to `host.corp.local` makes the node query the declared LAN DNS servers (via DNS-DIRECT) to resolve the name for IPIfNonMatch, then BLOCK it; the client never sees the answer, but NXDOMAIN-vs-blocked timing/behaviour is an **existence oracle** for internal names. Also, per-squad DNS domains/servers cannot be separated per user (Xray DNS is not per user), and the Xray DNS cache is shared.
**Prevention / stance:** Accept as a documented residual (LOW severity; the name->IP mapping never reaches the client; the IP itself is blocked for non-members and enforced by per-squad finalRules, Pitfall 2). Keep the v1.0 DNS closure (no `localhost`, `skipFallback`, `disableFallbackIfMatch`, DNS-DIRECT pinned to :53 on the declared set). Do not add per-squad DNS server variables in v1.1 (single `xvpn_node_lan_dns`, union of all selected squads' domains), and say so in the docs. Add one e2e: no-LAN user to internal name gets the same observable result as to a non-existent name (blocked/refused, no data) - the existing `lan-local-down` pattern.
**Phase:** Node/LAN routing phase (docs + e2e).

### Pitfall 12: User in multiple squads / disabled user / expired user semantics
- Multiple squads: union (Pitfall 9). Do not render one rule per (user,squad) with different outbound for the same CIDR set; keep one rule per squad.
- A DISABLED/LIMITED/EXPIRED user is already removed by the Panel from the inbound; confirm live sessions are cut on disable (the node exposes drop-connections; verify the Panel calls it on disable [LOW]; add a VM test: connect, disable via API, assert the established connection dies within seconds). If not, the sync must call the Panel's drop-connections for disables to make "disable immediately" true.
- `LIMITED`/`EXPIRED` are set by the Panel from traffic/expiry. `expireAt` is required on create; choose a far-future date (config variable) and do not let "expired" users be re-enabled by sync with `status: ACTIVE` while they are expired (the API accepts only ACTIVE/DISABLED on update; re-activation of EXPIRED needs an expireAt update).
**Phase:** Sync lifecycle phase.

### Pitfall 13: Profile size and rendering cost with thousands of users
**What goes wrong:** 5,000 users x ~20 bytes ≈ 100-250 KB of JSON per node profile (times N nodes, since each node has its own profile). Risks: HTTP body limit on PATCH (NestJS/Express default JSON limit is 100 KB unless raised [LOW]); Panel-side config validation time; node restart reading a large config; Xray matches `user` by linear scan per rule per connection (`for _, u := range v.user`), fine at 5k but not at 100k.
**Prevention:** Spike with a generated 5k and 20k-user profile against a real Panel in the VM tier before committing to "lists in profile" as the design; document a supported ceiling (e.g. 5k LAN users per node); LAN lists contain only members of LAN squads (not all VPN users); sorted, deduplicated lists (determinism is also the idempotence guarantee, same lesson as T-04-05); fail fast with a clear error when the rendered profile exceeds `xvpn_node_profile_max_bytes`. If the ceiling is too low, revisit design (stop and decision checkpoint; do not silently fall back to regex/name conventions).
**Phase:** Node/LAN routing phase spike; Sync phase for the ceiling in docs.

### Pitfall 14: Stale entries in `user` lists (rename, delete, leaver)
**What goes wrong:** Deleted or renamed users remain in the profile lists, then (a) bloat the profile; (b) when the name is reused by a different Remnawave user it silently inherits LAN access (the squad-membership check is bypassed because the rule is name-based, not squad-based).
**Prevention:** Lists are always **derived** from the current Panel squad membership of **ACTIVE** users at render time (never appended to the existing list; never read back from the stored profile as the source). Names for stale entries are dropped on the next legitimate PATCH (Pitfall 3 explains why leavers do not force one). Reuse risk is closed by creating Remnawave users with a GUID suffix on collision (Pitfall 6) and by never deleting+recreating under the same name within N days (the delete delay already helps).
**Detection:** test that removes a user from a LAN squad, then recreates a user with the same name in no squad, expects no LAN (negative e2e).
**Phase:** Node/LAN routing + Sync integration.

### Pitfall 15: Mode migration `xvpn_node_lan_cidrs` -> squads causes an outage or a leak window
**What goes wrong:** Switching a node from shared-CIDR mode to squad mode before the sync has populated the squads removes LAN for everyone (outage); or leaves both rule sets in one profile for a run (leak for no-squad users).
**Prevention:** Assert exclusivity; document migration order: run AD sync (squads populated, still no LAN rules), then flip the node to squad mode; profile is replaced wholesale in one PATCH (the module already enforces declared shape). Provide a `--check` plan output "N users will have LAN" before the change; refuse squad mode when the resolved set of LAN members is empty unless `xvpn_node_lan_allow_empty: true`.
**Phase:** Integration/docs phase.

### Pitfall 16: LDAP paging, ranged attributes, nested groups, primary group
**What goes wrong and prevention:**
- **Paging:** AD `MaxPageSize` is 1000; without the Simple Paged Results control the search returns at most 1000 entries and an error/partial. Use paged search (page 500-1000) and consume to the final empty cookie; treat a missing final cookie as failure (Pitfall 5).
- **Ranged retrieval of `member`:** AD returns at most 1500 values (`MaxValRange`) as `member;range=0-1499`. Reading `member` of a large group silently truncates. Prefer querying **users** with a filter (`memberOf:1.2.840.113556.1.4.1941:=<groupDN>` for nested, or `memberOf=<groupDN>` for direct only), paged, instead of reading the group's `member`.
- **Nested groups:** `LDAP_MATCHING_RULE_IN_CHAIN` (1.2.840.113556.1.4.1941) expands nesting in AD only (not OpenLDAP/FreeIPA); it can be slow on very large directories and has loop/size limits; run it with a narrow search base and paging. Make nested expansion an option (`xvpn_sync_nested_groups: true`) and state "AD only".
- **Primary group:** users whose `primaryGroupID` points to the VPN group (e.g. Domain Users) do not appear in `memberOf`; document that VPN groups must be ordinary groups, not primary groups.
- **Cross-domain/forest:** members from other domains show as foreign security principals; referrals can hang a client: disable referral chasing (`OPT_REFERRALS=0`) and query the right base (or Global Catalog 3269) explicitly. Document single-domain as supported in v1.1.
- **Deterministic, case-insensitive handling:** AD DNs are case-insensitive; compare normalised.
**Phase:** Sync core phase; unit tests with a fake directory including 1,200 users and a group with 2,000 members.

### Pitfall 17: Disabled and unusable AD accounts
**What goes wrong:** Only checking group membership; a disabled account (`userAccountControl` bit `0x2`), locked-out (`lockoutTime` > 0, optional), or expired (`accountExpires` not `0`/`0x7FFFFFFFFFFFFFFF` and in the past) account stays active in Remnawave. Also `userAccountControl` returns as a string in some libraries.
**Prevention:** Server-side filter `(!(userAccountControl:1.2.840.113556.1.4.803:=2))` (bitwise AND matching rule) **plus** a client-side re-check of the returned attribute (defence in depth; also catches directories that ignore the rule). Treat "absent from the enabled set" as leaver (disable), regardless of whether the account was disabled, deleted, moved to a disabled OU, or removed from the group. Treat `accountExpires` as optional (config switch). Leavers moved to a "disabled users" OU outside the search base look the same as deleted; that is fine and intended.
**Phase:** Sync core phase.

### Pitfall 18: LDAPS trust and hostname
**What goes wrong:** `TLS_REQCERT never` / `validate=CERT_NONE` "just to make it work"; connecting by IP or by the domain name that round-robins across DCs whose certs lack the SAN; the CA of the internal PKI missing in the container's trust store; DC certificate lacking Server Authentication EKU; expiring DC certs breaking sync overnight.
**Prevention:** Require validation always; no "insecure" variable. Mount the operator-provided CA bundle read-only into the container (`Volume=...:ro,Z` on a file in the service user's config dir, mode 0644, not shared) and point the client to it explicitly (do not rely on the image trust store). Use DC FQDNs (list for failover, tried in order) matching the cert SAN; test with a preflight command `xvpn-sync check` (bind, base DN read, group lookup, TLS verification, cert expiry days) that the playbook can run as a post-task and the timer can reuse for the daily check; wire cert expiry into the existing notify role. Prefer LDAPS 636; StartTLS on 389 only as an option. Simple bind is enough (AD "LDAP channel binding" and signing requirements concern NTLM/Kerberos binds, not TLS simple binds) [KNOWLEDGE].
**Phase:** Sync core + integration phases; CI uses a throwaway test CA and an OpenLDAP/Samba-AD or `389ds` fixture container.

### Pitfall 19: Service-account password handling and idempotence of the secret
**What goes wrong:** Password in the unit file/env/process list (`podman inspect`, `/proc/<pid>/environ`), in an Ansible diff/`-vvv`, or in a world-readable file; or the opposite: `podman_secret` re-created on every run (changed forever, breaking the `changed=0` gate), or never updated after rotation (Podman cannot read a secret back for comparison).
**Prevention:**
- Mount as a file (`Secret=xvpn-ad-bind,type=mount,target=/run/secrets/ad_bind_password,mode=0400`), never `type=env`. The default rootless `file` secret driver stores secrets unencrypted under the service user's `~/.local/share/containers/storage/secrets` (0600 directory ownership only): say so honestly; it equals the existing `SECRET_KEY` env-file model for the node.
- Create via stdin with `no_log: true`; never in `command:` args.
- Idempotence: store a keyed fingerprint as a secret label (`fp=sha256(salt||password)` where `salt` is a random per-host value stored 0600) and recreate only when the fingerprint differs; this keeps `changed=0` and supports rotation. Alternative: render a 0600 file and bind-mount with `:Z`; changes detected by the `copy` module natively (simpler, equivalent security; choose one and justify).
- Use a dedicated read-only service account (no interactive logon, no write rights, "password never expires" documented or a rotation procedure), ideally a gMSA-less simple account; `bind DN` in a variable, password only from Vault/`ansible-vault`/lookup.
- Panel API token for the sync: separate from the admin token, with the narrowest scopes (users, internal-squads, config-profiles read/write), 0600, file mount, expiry tracked (`expiresInDays` is mandatory in the token API; an expired token makes every run fail: surface via the notify hook and document rotation).
- gitleaks gate: add allow rules for the test fixtures only, not blanket.
**Phase:** Sync deployment phase.

### Pitfall 20: Rootless container reaching AD and the Panel API
**What goes wrong / prevention:**
- Network: a rootless container on a user-defined bridge with pasta/netavark can reach AD over routed networks, but DNS inside the container uses aardvark-dns / forwarders and may not resolve the AD DC names (split-horizon AD DNS). Either run the sync container with `Network=host` (consistent with Traefik and node on this host; also makes `127.0.0.1:3000` Panel reachable, which the requirement mandates) or set `DNS=` to the AD DNS servers. `Network=host` is recommended: it keeps the Panel API on loopback only and avoids a firewall rule. Preflight: `getent hosts <dc>` and TCP 636 reachability from inside the container.
- SELinux: `container_connect_any` is needed only for non-standard ports; LDAPS 636 is `ldaps_port_t` (allowed for `container_t`? [LOW]) and Panel 3000 on loopback is not a policy-restricted port for connections from `container_t` in v1.0 (the Traefik container already reaches it). Probe with `ausearch -m avc` in the VM tier (reuse the node-vm A1 probe/zero-AVC window style, T-04-20); **never** add booleans/permissive reflexively; escalate via `checkpoint:decision` as in Phase 2.
- Egress firewalling: the Panel host's firewalld may restrict outbound; the v1.0 hardening does not (verify no outbound rule drops 636).
- Time: not needed for simple bind; if Kerberos is ever added it needs chrony and the container time (host time is shared, fine).
- The Panel API is `127.0.0.1` only: do not publish it to reach it from a bridge-networked container; use host networking or a pasta mapping `--map-gw` if bridge is chosen.
**Phase:** Sync deployment phase (spike the SELinux + DNS + network mode first; this is the likeliest "works on my box, AVC on EL10" item).

### Pitfall 21: Timer semantics, clock and timezone for delete-after-N-days
**What goes wrong:** Computing "N days" from naive local time or `date` strings; DST shifts create off-by-one-hour errors; a timer firing during a long DST change; `Persistent=true` firing a burst after downtime so a "disabled-since" timestamp is older than reality; host clock jump (VM restore) mass-deleting; two sources of truth (state file vs Panel).
**Prevention:** Store `disabled_at` as **UTC epoch/ISO-8601Z in Panel metadata** (survives restore/rebuild), compute in UTC with a monotonic comparison of "consecutive successful runs" (Pitfall 5) in addition to wall time, never deleting on a run where the clock moved backwards or `now` is earlier than the stored timestamp. Unit tests with fake clock around DST and leap day. Timer: `OnCalendar=*:0/15` or hourly with `RandomizedDelaySec`, `Persistent=true`, `AccuracySec=1min`; the service `Type=oneshot`, `TimeoutStartSec` large enough for 10k users, `SuccessExitStatus` clear. A "Restart on failure" retry storm is avoided with the lock + the min-interval rule. `container_t` time zone does not matter if everything is UTC.
**Phase:** Sync lifecycle phase.

### Pitfall 22: API rate limits, bulk sizes, and idempotent writes
**What goes wrong:** One request per user for thousands of users hammers the Panel (NestJS throttler, DB load; the offset `GET /users` with LIKE filters is documented expensive); partial failures mid-run leave inconsistent state; retries create duplicates because create is not idempotent by username (409/duplicate error).
**Prevention:** List with `users/stream` (keyset, size 1000, `tag=AD`); batch squad changes with the bulk endpoints (max 500 `userIds` per call; group users by identical desired squad set); create/update only the diff; per-call retry with jittered backoff on 429/5xx and a global request budget; treat "already exists" on create as a lookup (by GUID, Pitfall 6) rather than failure; every run is a pure function of (AD state, Panel state), so a half-finished run converges on the next one. Log counts and timings; no per-user log lines above `info` for unchanged users. [LOW] the actual throttle values of the Panel: measure on a live Panel (1k and 5k users) in a spike; do not hardcode.
**Phase:** Sync core phase (spike) and lifecycle phase.

---

## Minor Pitfalls

### Pitfall 23: Idempotence of the sync itself (CI `changed=0` and "no churn")
Sorting and normalising everywhere (usernames, squad UUID sets, list order); no timestamps written on unchanged users (metadata writes only when a field changes); the Ansible role's deploy tasks (Quadlet, timer, secret) must report `changed=0` on the second converge: use the file-diff-based modules, compare secrets by fingerprint, and keep the "run now" task out of the converge (a handler or an explicit `xvpn_sync_run_after_deploy: false` default). A dry-run job in Molecule asserts "no changes" on a second invocation against the fake Panel.

### Pitfall 24: Remnawave/Xray version coupling
Rule shape and user matching depend on Xray inside remnawave/node 3.4.6 (26.11.9 per the v1.0 spike) and on Panel contract 3.4.11 (`activeInternalSquads`, tag, metadata). Pin and re-run the VM e2e on image bumps (existing upgrade path); add the contract-fields check in module unit tests against a recorded Panel response; the module should fail with a clear message when the Panel lacks `users/stream` or bulk endpoints (older Panel).

### Pitfall 25: Observability and secrets in logs
Never log the bind password, the API token, or full DNs of users above `debug`; summary lines (counts) at `info` are enough. Journal retention for the user service; the OnFailure hook includes the last 20 lines (already a v1.0 pattern), but filter them with the existing redaction.

### Pitfall 26: Molecule/CI cost and realism
A real AD is unavailable in CI. Use Samba AD DC (or `389ds`/OpenLDAP with `memberOf` overlay) in the VM tier; mark matching-rule-in-chain and bitwise filters as "AD-only: tested on Samba AD" because OpenLDAP does not implement them (a green OpenLDAP test proves nothing about them) [KNOWLEDGE]. Keep unit tests with a fake LDAP for paging/threshold logic in the container tier; keep e2e squad-routing negatives in the existing two-VM node tier.

---

## Phase-Specific Warnings

| Phase topic | Likely pitfall | Mitigation |
|-------------|---------------|------------|
| Design/ownership (before phase 1) | Two writers of the profile and user lists (4); stale/derived lists (14) | One shared derive function; one lock; ownership table |
| Node/LAN routing: variables | Global map vs per-node LAN (8); mode exclusivity/migration (15) | `xvpn_node_lan_squads` selector; assert exclusivity |
| Node/LAN routing: template/module | Empty user list fail-open (1); finalRules union regression (2); rule order (9); regexp (10) | Per-squad outbounds; module refuses empty `user`; golden profiles; spike on Xray 26.11.9 first |
| Node/LAN routing: size/restart | Restart on every change (3); profile size (13) | Semantic diff; leavers don't PATCH; 5k/20k spike |
| Node/LAN routing: DNS | Name existence oracle (11) | Accept + document; keep v1.0 DNS closure |
| Sync core: directory | Paging, ranged `member`, nesting, primary group (16); disabled accounts (17); TLS (18) | User-centric filter; bitwise rule + client-side re-check; CA bundle, FQDN, no insecure option |
| Sync core: safety | Mass disable/delete on empty/partial result (5) | Canary, thresholds, dry-run, two-run confirmation, kill switch, notify |
| Sync core: identity | Name-keyed identity, collisions, case, constraints (6); ownership/baseline squad (7) | objectGUID in metadata, deterministic mapping, `tag=AD`, baseline squads |
| Sync lifecycle | Disable not cutting sessions (12); clock/DST (21); API limits (22) | Drop-connections check, UTC timestamps, bulk + stream endpoints |
| Sync deployment | Secret handling (19); container reaching AD/Panel + SELinux (20) | File-mounted secrets with fingerprint, `Network=host`, AVC probe, no booleans by reflex |
| Integration/docs/CI | Concurrent run vs timer (4); idempotence (23); AD-only filters on Samba (26); migration (15) | flock test, `changed=0` gate, Samba AD fixture, migration guide |

## Items flagged for phase-level research / spikes

1. Xray 26.11.9: per-squad freedom outbounds with `UseIP` + finalRules + user rules; rebinding negatives (Pitfall 2). Also confirm `regexp:` in `user` and absence of `user:[]` fail-open in this exact build (Pitfalls 1, 10).
2. Panel PATCH body limit, validation time and node restart time with 5k/20k users (Pitfall 13).
3. Remnawave user metadata API shape, drop-connections on disable, duplicate-case handling, API token scope names, throttler values (Pitfalls 6, 12, 19, 22).
4. SELinux + DNS + network mode for the rootless sync container reaching AD:636 and Panel 127.0.0.1:3000 on enforcing EL10 (Pitfall 20).
5. Samba AD (or equivalent) fixture supporting `memberOf` chain and bitwise filters in the VM tier (Pitfall 26).

## Sources

- Xray-core routing docs (`user` field, first-match, AND semantics): https://xtls.github.io/en/config/routing.html - HIGH [DOC]
- Xray-core source `app/router/condition.go` (`UserMatcher`: exact compare plus `regexp:` prefix, invalid regexp ignored) and `app/router/config.go` (`if len(rr.UserEmail) > 0`): https://github.com/XTLS/Xray-core - HIGH [SRC, main branch; shipped build 26.11.9 not byte-verified]
- Remnawave backend contract: `libs/contract/commands/users/{create-user,get-users,get-users-stream,update-user}.command.ts`, `users/bulk/bulk-update-users-squads.command.ts`, `constants/users/status/status.constant.ts`, `api-tokens/create.command.ts`: https://github.com/remnawave/backend - HIGH [SRC]
- Remnawave node `src/modules/handler/handler.service.ts` (username passed as the Xray user to `removeUser`/`addUser`): https://github.com/remnawave/node - HIGH [SRC]
- Remnawave docs (server routing; Panel clears `clients`): https://docs.rw/docs/learn/server-routing - MEDIUM [DOC]
- v1.0 artifacts: `.planning/milestones/v1.0-phases/04-*/04-SECURITY.md` (T-04-01..T-04-21, AR-04-01/02), `04-RESEARCH.md`, `roles/node/templates/config-profile.json.j2`, `plugins/modules/remnawave_internal_squad.py` - HIGH [V1.0]
- AD limits and filters (MaxPageSize 1000, MaxValRange 1500, `LDAP_MATCHING_RULE_IN_CHAIN` 1.2.840.113556.1.4.1941, bitwise AND 1.2.840.113556.1.4.803, `userAccountControl` bit 2, `primaryGroupID`, referrals): Microsoft AD documentation and long-standing practitioner knowledge - MEDIUM-HIGH [KNOWLEDGE]
- Podman secret file driver storage and Quadlet `Secret=` options: Podman docs - MEDIUM [KNOWLEDGE]
