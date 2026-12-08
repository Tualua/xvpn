# Feature Landscape: milestone v1.1 (per-squad LAN + AD sync)

**Domain:** group-based network ACL on a proxy/VPN node + directory (AD/LDAP) to VPN-panel user provisioning
**Researched:** 2026-12-06
**Scope:** only NEW features of v1.1. v1.0 research is superseded (see git history).
**Overall confidence:** MEDIUM-HIGH. Remnawave user contract verified from upstream `libs/contract` (HIGH). AD/LDAP behaviour is well-established practitioner knowledge (HIGH for LDAP matching rule/UAC bits, MEDIUM for "what users expect"). Xray `user` routing-matcher semantics for Remnawave client emails need a spike (MEDIUM).

## How this domain normally works (mental model)

- **Group-based access in VPN/ZTNA products** (Tailscale ACL groups, OpenVPN Access Server groups, Pritunl orgs/routes, Cisco/Fortinet group policies): identity -> group(s) -> allowed destination CIDRs. Evaluation is **first-match / union of allows, implicit deny**. A user in N groups gets the **union** of their allowed networks; nobody expects intersection. Deny-by-default is the universal baseline.
- **Directory sync into a VPN/SSO panel** (Keycloak LDAP federation, Authentik/Authelia LDAP sources, Pritunl, Netbird, Zitadel and Tailscale SCIM, Grafana/GitLab LDAP sync): a periodic job reads a **scoped set of groups**, resolves members, creates missing users, updates group membership **exactly**, and **deactivates before deleting**. Mature tools always have: a dry-run, an ownership boundary, a "do not wipe on empty result" guard, and logging of every change. Immediate disable on leave + delayed delete is the standard offboarding pattern (soft delete / grace period).

## Existing v1.0 capabilities this milestone builds on (dependencies)

| Existing | Where | Used by |
|----------|-------|---------|
| `xvpn_node_squads` exact membership (`prune_except`) | node role, `remnawave_internal_squad` module | squad exists on Panel before rules/sync reference it |
| `xvpn_node_lan_cidrs`, `xvpn_node_lan_dns` single-set LAN + LAN DNS | node role defaults/argument_specs, `config-profile.json.j2` | Mode A kept; Mode B (squad) is mutually exclusive with it |
| Own-address BLOCK as first routing rule, `IPIfNonMatch` + `routeOnly` | config-profile template | per-user LAN rules must be inserted AFTER the BLOCK rule, never before |
| `remnawave_*` modules (stdlib, fake-Panel unit tests), `delegate_to` Panel host, token never leaves host | `plugins/modules`, `module_utils/remnawave.py` | new user module(s) / sync script reuse the client; need NEW: users create/update/enable/disable/delete/get/list |
| `notify` role webhook + `OnFailure` hook | roles/notify | sync failure + summary reporting |
| Rootless Podman/Quadlet + systemd user units + timers (backup) | roles/panel, roles/backup | sync service = rootless unit + timer on Panel host |
| Panel API on 127.0.0.1 | panel/edge | sync talks to loopback; AD over LDAPS outbound only |

## Remnawave user contract (verified, upstream `libs/contract/commands/users/create-user.command.ts`)

| Field | Constraint | Consequence for sync |
|-------|-----------|----------------------|
| `username` | required, 3-36 chars, `^[a-zA-Z0-9_-]+$` | sAMAccountName/UPN need normalisation; `.`, `@`, spaces, Cyrillic are illegal. Collisions and <3 char names must be detected, not silently mangled. |
| `expireAt` | **required** ISO datetime on create | AD has no natural expiry; must pick policy (far-future default, or map `accountExpires`). |
| `status` | enum ACTIVE / DISABLED / LIMITED / EXPIRED | Leaver = `DISABLED`. LIMITED/EXPIRED are Panel-computed; sync must not "fix" them blindly. |
| `tag` | optional, `^[A-Z0-9_]+$`, max 16 | **Natural ownership marker** (e.g. `AD_SYNC`). Filterable via users tags endpoint. |
| `description` | free text | Secondary marker + audit breadcrumb (AD DN / "disabled by sync at <date>, delete after <date>"). Deletion deadline must survive restarts: store it here or in sync state file. |
| `email` | optional email | Can carry AD `mail`; not required. Delivery of links stays out of scope. |
| `trafficLimitBytes` (0 = unlimited), `trafficLimitStrategy`, `hwidDeviceLimit` | optional | Defaults from sync config only; per-group overrides are differentiator. |
| `activeInternalSquads` (uuid[]), `externalSquadUuid` | optional | Exact squad membership set on update. |
| Actions | enable / disable / delete / bulk-delete / get-by-username | Needed API verbs. Prefer per-user calls over bulk (smaller blast radius, per-user audit). |

Open verification: whether the Xray client `email` that `routing.rules[].user` matches equals the Remnawave **username** (believed yes; confirm in a spike on a real node with `xray`'s access log, since the whole per-squad rule design depends on it).

---

## A. Group -> subnet ACL on the node (per-squad LAN)

### Table stakes

| Feature | Why expected | Complexity | Dependencies / notes |
|---------|--------------|------------|----------------------|
| Global map `squad -> [CIDR]` in group_vars, validated (CIDR syntax, squad exists in `xvpn_node_squads`/Panel) | Declarative ACL is the whole point; typo in CIDR must fail at preflight, not at runtime | Med | argument_specs; new var (e.g. `xvpn_lan_squads`). Reuse CIDR validation of `xvpn_node_lan_cidrs` |
| Implicit deny: user in no LAN squad gets internet via node, no LAN | Universal VPN-ACL baseline; explicit project requirement | Low (falls out of rules design) | Relies on existing BLOCK-private rule staying after allow rules; needs e2e negative test (user without squad -> LAN blocked) |
| One DIRECT rule per squad: `user: [members...]`, `ip: [squad CIDRs]` -> outbound DIRECT; placed after own-address BLOCK, before generic private BLOCK | Matches Xray first-match semantics; preserves "own address BLOCK first" invariant | High | Needs the member list of each squad rendered into the config profile -> **coupling to Panel state** (see below) |
| Union for multi-squad users | Expected everywhere; falls out naturally when one rule per squad lists user in each | Low | Document explicitly; test user in 2 squads reaches both subnets, user in 1 only its own |
| Mutual exclusion with `xvpn_node_lan_cidrs` (assert at preflight with clear message) | Required; prevents ambiguous double-config | Low | Existing inventories (Mode A) must produce byte-identical config profile and `changed=0` |
| Rules update when membership changes (without full redeploy) | AD sync moves people between squads daily; stale rules = wrong access | High | Core design problem: Xray `user` matching needs explicit user lists in the profile. Either (a) a reconciler (same component as sync, or a node/playbook task) re-renders the config profile from Panel's squad membership, or (b) rely on a matcher keyed to squad (Xray has none). See "key design risk" |
| Idempotent + no clobbering between playbook and sync | Explicit requirement ("do not overwrite each other") | High | Single writer for the user lists: playbook renders static part, a reconciler owns dynamic user lists; or playbook reads live state and re-renders identical output; need deterministic ordering (sort users) so repeat runs give `changed=0` |
| Per-squad LAN DNS (see C) | Internal names are useless without internal resolver | Med | Extends `xvpn_node_lan_dns` |

### Key design risk (flag for phase research)

Xray's `routing.rules[].user` matches by **client email string list**, so the config profile must contain concrete usernames. Consequences: (1) every membership change = config-profile update + node config push (Remnawave restarts/reloads Xray core on profile change; verify whether connected sessions drop); (2) profile size grows with users (hundreds fine; thousands, check Panel/Xray limits); (3) the playbook and sync both want to write the profile -> need one authoritative owner. Recommended: static rule skeleton rendered by Ansible; user lists produced by one function used by both the sync (after membership change, only if lists changed) and the playbook (re-read from Panel at render time) so they converge to the same bytes. Debounce: update the profile once per sync run, not once per user.

### Differentiators

| Feature | Value | Complexity | Notes |
|---------|-------|------------|-------|
| Per-squad port/protocol restrictions (e.g. `10.0.5.0/24:443,22`) | Real least-privilege (Tailscale/Pritunl-like) | Med | Xray rules support `port`/`network`; keep schema extensible: `{cidr, ports}`; ship CIDR-only first |
| Per-node override of the global map (e.g. different subnets per site) | Multi-site LAN | Med | v1.1 declares global only (decided); schema should not preclude later per-node override |
| Preflight "effective ACL" report (`user -> subnets`) printed in check mode | Auditors/admins can see who reaches what | Med | Cheap once the reconciler exists; doubles as dry-run for ACL |
| Warning on overlapping/duplicate CIDRs across squads | Catches mistakes | Low | Informational only |
| e2e matrix test: user A (squad X), B (squad Y), C (both), D (none) | Proves union + deny | Med | Reuse node-VM tier; extends Phase 4 negatives |

### Anti-features

| Anti-feature | Why avoid | Instead |
|--------------|-----------|---------|
| Second inbound / port per group | Violates D-01 (single 443); extra fingerprint | One inbound, rules by `user` |
| Allow rules placed before the own-address BLOCK | Re-opens node loopback / host services to LAN users | Keep BLOCK first, always |
| Per-user (not per-group) ACL editing in Ansible | Does not scale; AD is the source of truth | Group-based only |
| Deny-list model ("everything but X") | Fails open on new subnets | Allow-list + implicit deny |
| Silent fallback: if squad map references unknown squad, ignore it | Hides misconfiguration, may grant/deny wrongly | Fail preflight loudly |
| Inferring ACL from squad name patterns | Fragile | Explicit map only |

---

## B. LAN DNS per group

| Level | Feature | Complexity | Notes |
|-------|---------|-----------|-------|
| Table stakes | Per-squad (or per-subnet-set) DNS servers/domains: names under a declared domain resolve only via that squad's internal servers; DNS servers must lie inside that squad's CIDRs so DNS-DIRECT rule on `:53` is covered by the same user-scoped allow | Med | Xray `dns.servers[].domains` is **global to the process**, not per user. Honest limit: DNS routing cannot be per-user; resolution of an internal name by a user without LAN access will resolve (domain->IP) but then be BLOCKED at connect time. That is acceptable and safe (leak = internal hostnames only). Document. |
| Table stakes | DNS-DIRECT rules to the internal servers `:53` must also be user-scoped (otherwise a deny-by-default user can query internal DNS through the node) | Med | In Mode B, emit DNS rule per squad with the same `user` list; or accept the leak and document. Recommend user-scoped to keep deny-by-default honest |
| Differentiator | Merge DNS server lists from all squads into one Xray `dns` block (union), de-duplicated and stable-ordered | Low | Conflict case: same domain suffix claimed by two squads with different servers -> fail preflight (ambiguous) |
| Anti-feature | Promising per-user DNS views (split-horizon per user) | Xray cannot do it | State limitation; not a goal |

---

## C. Nested AD groups

| Level | Feature | Complexity | Notes |
|-------|---------|-----------|-------|
| Table stakes | Resolve membership server-side with `LDAP_MATCHING_RULE_IN_CHAIN` (`member:1.2.840.113556.1.4.1941:=<groupDN>`) in a single query | Low-Med | AD-specific, fast, handles cycles; **no recursion code in the sync**. Prefer over client-side walk |
| Table stakes | Configurable on/off (`ad_nested_groups: true` default) | Low | Some admins want direct members only; also fallback for non-AD LDAP (FreeIPA/OpenLDAP lack the OID) -> client-side bounded-depth walk is optional |
| Table stakes | Primary-group edge case documented (users whose primary group is Domain Users do not show in `member`) | Low | Matters only if "Domain Users" is used as a VPN group; warn |
| Table stakes | Large-group paging (>1500 default MaxPageSize; 1000-value `member` range retrieval) | Med | Use paged results control; do not read the `member` attribute of the group, query users by filter instead |
| Differentiator | Cross-domain / multiple DCs / failover list of LDAPS URIs | Med | List of URIs, try in order |
| Anti-feature | Client-side recursive group walk by default | Slow, cycle-prone, many queries | Use matching rule |
| Anti-feature | Referral chasing into other domains/forests | Surprising, security surface | Off; single domain/GC explicit |

---

## D. Disabled / expired AD accounts (`userAccountControl`)

| Level | Feature | Complexity | Notes |
|-------|---------|-----------|-------|
| Table stakes | Treat AD account with UAC bit `0x2` (ACCOUNTDISABLE) as "not a member" -> same as leaver: DISABLE in Panel at once | Low | Filter: `(!(userAccountControl:1.2.840.113556.1.4.803:=2))` for active set, or fetch UAC and decide in code (preferred, enables reporting reason) |
| Table stakes | Account removed from VPN group, account disabled, account deleted from AD, account moved out of search base: all converge to "absent from desired set" -> disable immediately | Low | One code path = fewer bugs |
| Table stakes | Return before deadline: re-enable the SAME Panel user (same short UUID/subscription link), re-apply squads, clear delete deadline | Med | Explicit requirement; requires lookup by username incl. DISABLED users and stored deadline |
| Table stakes | Lockout (`lockoutTime`) NOT treated as disabled | Low | Transient; would flap users |
| Differentiator | Honour `accountExpires` (not 0 / 0x7FFFFFFFFFFFFFFF) -> Panel `expireAt` | Med | Nice for contractors; also means expiry in AD auto-disables. Gate behind option |
| Differentiator | Treat expired password as still allowed (VPN uses Reality, not AD password) | Low | Explicit statement in docs to avoid confusion |
| Anti-feature | Using AD password / bind-as-user authentication in the VPN path | Remnawave auth is UUID-based; scope creep | Sync is identity/membership only |

---

## E. Sync behaviour: lifecycle, ownership, safety

### Table stakes

| Feature | Why expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Ownership marker: sync touches ONLY users carrying its marker (Panel `tag`, e.g. `AD_SYNC`, <=16, uppercase) | Manually created users (admins, test users) must never be disabled/deleted/re-squadded by sync | Low-Med | Tag is first-class, filterable. Mirror in `description`. If a user with the same username exists WITHOUT marker: **skip + report conflict**, never adopt silently; optional `adopt_existing: false` default |
| Exact squad membership for managed users (set equality incl. removal), for squads in the managed set only | Core requirement; mirrors v1.0 `prune_except` | Med | Decision needed: squads NOT mapped from AD (e.g. a manually-assigned "everyone-nodes" squad) -> either sync manages the full set or only the AD-mapped squads and leaves others. Recommend: sync owns only squads listed in its mapping; other squads on managed users are preserved |
| Group -> squad mapping in config (`ad_group_dn_or_name -> squad name`), many groups to one squad allowed, one group to many squads allowed | Real orgs have both | Low | Validate squads exist, fail run otherwise |
| "VPN access" base group(s): membership of any mapped group (or an explicit base group) creates the user; absent from all = leaver | Defines who is a VPN user | Low | A user in base group but no LAN group still gets internet-only squad(s) |
| Leaver: DISABLE immediately; delete after N days (`delete_after_days`, 0 = never delete) | Explicit requirement; standard offboarding | Med | Deadline persisted (description marker + state file); deletion only for tagged+DISABLED users whose deadline passed |
| Re-enable on return keeps old subscription (never delete+recreate) | Explicit requirement | Med | Covered above |
| Idempotent runs: second run with unchanged AD = zero API writes | Fits collection's `changed=0` ethos; avoids Panel churn and config pushes | Med | Compare desired vs actual before writing |
| Dry-run (`--dry-run` / `ad_sync_dry_run: true`): full plan printed (create/update/disable/enable/delete/squad changes), zero writes, non-zero risk exit semantics | Mature syncs (Keycloak, Authentik, Grafana) all have it; first run in production is scary | Med | Same code path as real run with a "writer" that only records; machine-readable (JSON) + human text; also usable as `ansible --check` for the deploy of the sync role |
| **Safety limits** (below) | The classic way a sync destroys a user base | Med | See next table |
| Structured logging to journald + per-run summary (counts of created/updated/disabled/enabled/deleted/skipped/conflicts/errors, duration) | Operators need to see what happened without opening Panel | Low | journald is free on systemd units |
| Failure -> notify via existing webhook (`OnFailure=` hook, reuse `notify`) | Consistency with backup/update units | Low | Dependency on notify role |
| Secrets handled like the rest: bind password in 0600 env/secret (Podman secret), LDAPS with CA verification, Panel token read from same place as modules | Project security stance | Med | LDAPS cert verify on by default; StartTLS option; `ldap://` plaintext refused unless explicit override |
| Per-user error isolation: one bad user (invalid name, API 4xx) does not abort the run; counted and reported | Expected robustness | Med | Run exit code non-zero if any errors |
| Locking: one run at a time (`flock`/systemd single instance), timer with `Persistent=true`, jitter | Timer overlap on slow AD would double-write | Low | |

### Safety limits (table stakes; this is what separates a toy from a usable sync)

| Guard | Behaviour | Complexity |
|-------|-----------|-----------|
| Empty/failed LDAP result | LDAP error, timeout, bind failure, or **zero members for a mapped base group** -> abort the run with no writes, alert. Never interpret "empty" as "everyone left" | Low |
| Partial result detection | Size-limit-exceeded / paging cut-off / referral errors are errors, not result sets | Low-Med |
| Max-change threshold | If planned disables+deletes > `max_removals_percent` (default e.g. 20%) or > `max_removals_absolute` (e.g. 10) of managed users -> abort with report; override requires explicit flag (`--force` / one-shot var) | Med |
| Minimum desired size sanity (`min_expected_users`) | Optional floor; catches silently wrong search base/filter | Low |
| Deletion needs prior disable + elapsed deadline; deletion batch capped per run | Prevents mass delete even if state is corrupted | Low |
| Delete only users with marker AND DISABLED status AND own deadline stamp | Triple condition | Low |
| Bind account is read-only AD user; documented minimum rights | Blast radius | Docs only |
| State loss tolerance: if state file is lost, derive deadlines from Panel (`description` stamp) rather than deleting/forgetting | Rebuild-safe | Med |

### Differentiators

| Feature | Value | Complexity | Notes |
|---------|-------|------------|-------|
| Report to webhook on every run with changes (summary: "+3 created, 2 disabled, 1 re-enabled, 0 deleted, 1 conflict") and louder alert when a guard trips | Operator awareness without log access | Low-Med | Existing webhook is failure-only today; add "info" level, make quiet-when-no-changes the default; optional `notify_on: [changes, guard, error]` |
| Changes to Panel audit via `description` stamp (`AD sync: disabled 2026-12-06, delete after 2027-01-05`) | Visible in the Panel UI without extra tooling | Low | |
| Per-group overrides of user attributes: traffic limit, `hwidDeviceLimit`, `expireAt` policy | Contractors vs employees | Med | Keep v1.1 to global defaults + simple per-group override map at most |
| Username normalisation rules (lowercase, strip domain, transliterate Cyrillic, replace illegal chars with `_`, min/max length handling) with deterministic collision handling and reporting | Real AD names (`i.ivanov`, `Иванов`) violate `^[a-zA-Z0-9_-]+$` | Med | Choice of source attr: `sAMAccountName` (default), `userPrincipalName` local part, `mail` local part. **Must be stable**: renaming in AD must not orphan/duplicate; store immutable key (`objectGUID`/`objectSid`) in `description` for identity matching so a rename = update not new user |
| Mapping `mail` -> Panel `email`, `displayName` -> description | Convenience, groundwork for link delivery later | Low | No delivery in v1.1 |
| Optional `sync --once --user <name>` and `--explain <user>` (why does/doesn't this user exist, which squads) | Support/debug | Low-Med | |
| Prometheus-textfile or exit-code metrics | Observability | Low | Defer |

### Anti-features

| Anti-feature | Why avoid | Instead |
|--------------|-----------|---------|
| Delivering subscription links (email/AD attribute/Telegram) | Explicitly out of scope; credential-delivery has own threat model | Documented as later milestone; sync may populate `email` only |
| Syncing passwords/credentials from AD | Remnawave has none; no reason | n/a |
| Adopting/modifying users without the marker | Destroys manual users, surprising | Report conflict; explicit opt-in adoption (`adopt_existing`) later |
| Bidirectional sync (Panel -> AD) | Scope creep, danger | One-way AD -> Panel |
| Deleting immediately on leave | Irreversible, loses subscription link, no grace for HR mistakes | Disable now, delete after N days |
| Auto-delete without any cap | One bad LDAP filter wipes everyone | Caps + prior-disable |
| Real-time (event/USN-change) sync, DirSync cookies | Complexity; timer every 5-15 min is enough for "leavers cut within minutes" | Timer, short interval; document latency = interval |
| Running the sync as a long-lived daemon | More failure modes than timer+oneshot | systemd timer + oneshot service |
| SCIM server or SAML/OIDC in Panel | Different product | Out of scope |
| Storing the bind password in Ansible vars in plain text in repo | Security | Vault/Podman secret, doc example uses `!vault` |
| Treating Panel `LIMITED`/`EXPIRED` as errors to "fix" | Those are Panel-computed states | Leave alone unless expiry policy is explicitly sync-owned |

---

## F. Interaction rules (decisions to bake in, with rationale)

| Situation | Expected behaviour | Rationale |
|-----------|--------------------|-----------|
| User in several AD groups mapped to different squads | Panel user gets all mapped squads; node rules = union of their subnets | Universal VPN-ACL convention |
| User in AD VPN base group only | Created, internet squads only, no LAN | Deny by default |
| User manually created in Panel, no marker | Ignored by sync completely; reported as conflict only if AD has same username | Ownership boundary |
| User manually edited in Panel after sync created it (e.g. admin changes traffic limit) | Sync owns only: status, squads in mapping, marker; does NOT re-write traffic/expiry on every run (only on create) unless configured | Prevents fighting admins; minimal managed surface |
| Admin manually adds a managed user to an unmapped squad | Preserved (sync owns only mapped squads) | Same |
| Admin manually adds a managed user to a mapped LAN squad | Reverted on next run (exact membership for mapped squads) | Squad = AD-derived for mapped squads; document |
| Admin manually re-enables a user that sync disabled as leaver | Sync disables again next run | AD is the source of truth |
| Playbook run during a sync | Lock/ordering: playbook reads squad membership at render time; sync owns user data; both converge | See key design risk |
| AD user renamed | Same user (objectGUID match), username change is flagged (not auto-applied, since Panel username is the subscription/log identity and the Xray email) | Avoids breaking per-user rules mid-flight; decision for phase |
| Two AD users normalise to the same username | Neither is created beyond the first deterministically; collision reported | Never merge identities |

---

## Feature dependencies

```
xvpn_node_squads / remnawave_internal_squad (exists)
   -> squad->CIDR global map (validation: squads exist)
        -> per-squad routing rules (user lists) in config profile  [needs Xray user-matcher spike]
             -> membership-driven rule refresh (reconciler)  <- shared with AD sync
                  -> AD sync service (needs new remnawave user API client/module)
                       -> dry-run, ownership tag, safety limits, delete deadline
                            -> notify summaries/alerts (reuse notify webhook)
Mode A (xvpn_node_lan_cidrs) <-mutually exclusive-> Mode B (squad map); both keep BLOCK-first invariant
Per-squad LAN DNS -> squad map + user-scoped DNS DIRECT rules
Nested groups -> LDAP_MATCHING_RULE_IN_CHAIN query (independent, inside sync)
Username normalisation -> stable identity key (objectGUID) -> rename handling
```

## MVP recommendation (v1.1)

Prioritise:
1. Spike: confirm Xray `user` matcher == Remnawave username; measure config-profile push behaviour (reload vs restart, session impact).
2. Squad->CIDR map + Mode B rules + mutual exclusion + deny default + union (table stakes A), with e2e matrix A/B/C/D.
3. Per-squad DNS (user-scoped DNS-DIRECT, merged dns block).
4. User API client (create/get/list/enable/disable/delete/update squads) in `module_utils` + stdlib tests.
5. AD sync core: LDAPS, matching-rule nested groups, UAC disabled filter, tag ownership, exact mapped-squad membership, disable-now/delete-after-N, re-enable, idempotence, dry-run, safety limits, journald logging, failure + summary webhook.
6. Rule refresh after membership change (one profile update per run), playbook/sync convergence test (`changed=0` both directions).

Defer: per-group port restrictions, per-group traffic/expiry overrides, `accountExpires` mapping, `--explain`, Prometheus metrics, per-node ACL override, adoption of pre-existing users, non-AD LDAP flavours (design the filter/attr config so they are possible, but only test AD).

## Complexity summary

| Area | Complexity | Main driver |
|------|-----------|-------------|
| Mode B rules + exclusion + deny | Medium | rendering rules, preserving rule order invariants, e2e negatives |
| Dynamic user lists / convergence of playbook and sync | **High** | single-writer problem, deterministic output, profile push side effects |
| Per-squad DNS | Medium | global-only Xray dns, user-scoped DNS rules |
| AD query (nested, UAC, paging, LDAPS) | Medium | correct filters, TLS, pagination |
| Sync lifecycle (disable/delete/re-enable, tag, state) | Medium-High | state durability, ownership edge cases |
| Safety limits + dry-run + reporting | Medium | design discipline more than code |
| Username normalisation + stable identity | Medium | collisions, renames |

## Sources

- Remnawave backend `libs/contract/commands/users/create-user.command.ts` and users command list (GitHub API, fetched 2026-12-06) - HIGH
- Existing repository: PROJECT.md, roles/node argument_specs/defaults, `plugins/modules` inventory - HIGH
- Microsoft LDAP matching rules (`LDAP_MATCHING_RULE_IN_CHAIN` 1.2.840.113556.1.4.1941, bitwise AND 1.2.840.113556.1.4.803), `userAccountControl` flags (ACCOUNTDISABLE 0x2), MaxPageSize 1000/1500 and range retrieval - well-documented AD behaviour, MEDIUM-HIGH (not re-fetched this session)
- Practitioner patterns from Keycloak LDAP federation, Authentik LDAP source, Grafana/GitLab LDAP sync, Tailscale/OpenVPN-AS/Pritunl group ACLs (disable-then-delete, dry-run, empty-result guard, ownership scoping) - MEDIUM
- Xray routing `user` matcher and global `dns.servers[].domains` semantics - MEDIUM; confirm in spike
