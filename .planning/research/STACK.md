# Technology Stack: milestone v1.1 (per-squad LAN + AD sync)

**Project:** xvpn.remnawave
**Researched:** 2026-12-06
**Scope:** only additions and changes for v1.1. The v1.0 stack (Podman 6, Quadlet, Traefik 3.7.20, Postgres 18.4, Valkey 9, backend 3.4.11, node 3.4.6, molecule/ansible-lint 26.11) is validated and unchanged; v1.0 research is in git history.
**Overall confidence:** HIGH on the Panel API contract (read from `remnawave/backend` tag 3.4.11 and `remnawave/node` tag 3.4.6), MEDIUM on the container build and SELinux behaviour (not yet run on an enforcing VM).

## Headline answers

1. **LDAP library: `python-ldap` 3.4.7 from the EL10 AppStream RPM `python3-ldap`.** No pip, no EPEL.
2. **Packaging: a small local container image, built on the Panel host by a Quadlet `.build` unit** from the Rocky 10 minimal base plus `microdnf install python3 python3-ldap`. A one-shot `.container` unit runs it, and a `.timer` in the service user's systemd triggers it. Do not run Python on the host.
3. **Panel API client: plain stdlib `urllib` in the sync script.** The `plugins/module_utils/remnawave.py` code imports `ansible.module_utils` and cannot be reused inside the container. Share the contract knowledge, not the file.
4. **Remnawave 3.4.x has NO native per-squad or per-user routing.** An internal squad is only `{uuid, name, tags, inbounds[]}` (`libs/contract/models/internal-squad.schema.ts`), a set of inbounds that its members may use. Per-user LAN routing must be done with Xray `routing.rules[].user`, as planned.
5. **Xray routing `user` = Remnawave `username`.** The node's `handler.service.ts` passes `item.username` into `xtls-sdk` `addVlessUser({tag, username, ...})`, and that value becomes the inbound client email. Routing rules therefore match the Panel username, not the Panel `email` field. This ties the AD-to-username mapping to routing correctness.
6. **Changing routing rules means changing the config profile, and that restarts Xray on every node that uses it.** Group membership changes therefore have a connection cost. Section "Critical integration constraint" below.

## Recommended additions

### Sync service runtime (Panel host, service user)

| Technology | Version | Purpose | Why | Confidence |
|---|---|---|---|---|
| `python3` (container) | 3.12 (EL10 AppStream) | Sync script runtime | Same major as the host target Python. No venv, no pip, no compile step. | HIGH |
| `python-ldap` via RPM `python3-ldap` | **3.4.7-1.el10** (Rocky 10 AppStream; PyPI latest is 3.4.8, 2026-09-16, ignore) | LDAPS client | See comparison below. Supported by the distro (security updates through dnf-automatic), links libldap with OpenSSL, supports the paged-results control and `OPT_X_TLS_CACERTFILE`. | HIGH |
| `openldap` | 2.6.13-1.el10 (dependency, pulled in automatically) | libldap | Not added explicitly. `openldap-clients` (`ldapsearch`) is useful only inside a debug shell; do not install it in the image by default. | HIGH |
| Base image `docker.io/rockylinux/rockylinux` | **`10.3.20261112.0-minimal`** (pin the dated tag; `10-minimal` also exists, last updated 2026-11-16) | Image base for the sync container | The project already uses Rocky as the container-tier base. The minimal image has `microdnf`. Any host distro (Alma/Oracle) can run it, because the userland is the container's. Make image and tag role variables. | MEDIUM (microdnf presence in this tag not executed here; verify in the first build) |
| Quadlet `.build` unit | Podman >= 5.4 (project floor; `.build` units are in current Quadlet docs, keys `File=`, `SetWorkingDirectory=`, `ImageTag=`, `Pull=`) | Build `localhost/xvpn-ad-sync:<tag>` on the Panel host | Avoids a registry, a CI image pipeline and a new trust anchor. `Image=xvpn-ad-sync.build` in the `.container` creates the ordering dependency. | MEDIUM (verify on a rootless run; docs do not state rootless explicitly, but rootless Quadlet is the normal use) |
| `.container` with `[Service] Type=oneshot` + `.timer` | systemd user units, `OnCalendar=` role variable, `Persistent=true`, `RandomizedDelaySec` | Periodic sync | A timer-activated one-shot container needs no resident process. Keep `Network=host` (as Traefik does on this host) so `127.0.0.1:3000` is reachable and LDAPS egress uses the host resolver. `TimeoutStartSec` generous (first build). `AutoUpdate=` off. | HIGH |
| Podman `Secret=` | core | AD bind password | `Secret=xvpn-ad-bind,type=env,target=LDAP_BIND_PASSWORD`. Never put it in the unit or env file. Create the secret with `containers.podman.podman_secret` (`no_log`). | HIGH |

### LDAP library decision

| Criterion | python-ldap 3.4.7 (recommended) | ldap3 2.9.1 | `ldapsearch` CLI (stdlib + subprocess) |
|---|---|---|---|
| EL10 packaging | AppStream `python3-ldap` | EPEL 10 `python3-ldap3` only | AppStream `openldap-clients` |
| Upstream activity | Active (3.4.8 on 2026-09-16) | **Last release 2021-07-18**, unmaintained | Active (openldap 2.6.13) |
| TLS stack | libldap + OpenSSL (system trust bundle, `LDAPTLS_CACERT` or option) | Python `ssl` | libldap |
| Paging (AD MaxPageSize 1000) | `SimplePagedResultsControl` | built-in generator (nice) | `-E pr=1000/noprompt`, LDIF output to parse |
| Parsing / binary attrs (objectGUID) | Returns bytes, straightforward | Returns typed values | LDIF base64 parsing, easy to get wrong |
| Needs compile / pip | No (RPM) | No (RPM from EPEL) | No |
| Extra repo | No | **EPEL 10 required** | No |

Verdict: python-ldap. ldap3 is pleasant but dead upstream and needs EPEL; the CLI route turns a security-sensitive parsing job into LDIF scraping. The existing "stdlib only" rule applies to the Ansible modules that run on the controller or via `delegate_to`, not to a separate containerised service.

Also: **do not use `community.general.ldap_search`/`ldap_entry`** for the sync. They run through Ansible, need python-ldap on the target and make the timer depend on Ansible being run.

### LDAPS CA trust

| Concern | Approach |
|---|---|
| Source of the CA | Variable `xvpn_ad_sync_ca_file` (controller path) or `xvpn_ad_sync_ca_pem` (inline). Role copies it to `~/.config/xvpn-ad-sync/ad-ca.pem`, mode 0644, owner service user. |
| Mount | `Volume=<path>/ad-ca.pem:/etc/xvpn-ad-sync/ad-ca.pem:ro,Z`. Private label `Z` on a file only this container uses. Never `z` on a shared dir. |
| In the script | `ldap.set_option(ldap.OPT_X_TLS_CACERTFILE, path)`, `ldap.set_option(ldap.OPT_X_TLS_REQUIRE_CERT, ldap.OPT_X_TLS_DEMAND)`, then `ldap.set_option(ldap.OPT_X_TLS_NEWCTX, 0)` **last** (python-ldap applies TLS options only on a new context). `OPT_REFERRALS=0` for AD. |
| Default if no CA given | The image's system bundle (Rocky `ca-certificates`), which suits a public CA or an enterprise CA already in the base. |
| Forbidden | `OPT_X_TLS_NEVER`, `LDAPTLS_REQCERT=never`, plain `ldap://`, StartTLS downgrade paths. Make LDAPS verification non-optional in `argument_specs`. |
| Hostname | Connect by the DNS name that is in the AD certificate SAN. If the user supplies an IP, fail the variable validation. |

### AD query shape (for the roadmap, not new packages)

- Bind: dedicated read-only service account, simple bind over LDAPS 636, password via Podman secret.
- Members of a VPN group including nested groups, enabled accounts only:
  `(&(objectCategory=person)(objectClass=user)(!(userAccountControl:1.2.840.113556.1.4.803:=2))(memberOf:1.2.840.113556.1.4.1941:=<group DN>))`.
  `LDAP_MATCHING_RULE_IN_CHAIN` (1.2.840.113556.1.4.1941) avoids the AD 1500-value `member` range limit. Paged with size 1000.
- Stable identity key: `objectGUID` (survives renames), display key: `sAMAccountName`.
- One search per configured group is simpler than one big search plus client-side filtering and gives exact per-squad membership.

## Remnawave 3.4.11 API for the sync (verified against `libs/contract` at tag 3.4.11)

Base `/api`, header `Authorization: Bearer <token>`. Existing v1.0 requirements for loopback calls still apply (the bootstrap sends `X-Forwarded-For: 127.0.0.1`, `X-Forwarded-Proto: https`; reuse the same headers in the sync client).

| Operation | Endpoint | Notes |
|---|---|---|
| List all users (use this) | `GET /api/users/stream?cursor=<nextCursor>&size=1000&tag=AD_SYNC` | Cursor (keyset) pagination: response `{users[], nextCursor, hasMore}`. Filters: `status`, `email`, `tag`, `telegramId`, `externalSquadUuid`. **No username filter.** Max size 1000. |
| List users (avoid) | `GET /api/users?start=&size=` | Offset paging, `{users, total}`; docs warn the filters use LIKE and hurt the DB. Only as fallback. |
| Get one | `GET /api/users/by-username/{username}`; `GET /api/users/{id}`; `POST /api/users/resolve` (`id` or `shortUuid` or `username`, exactly one) | |
| Create | `POST /api/users` | Required: `username` (regex `^[a-zA-Z0-9_-]+$`, **3-36 chars**), `expireAt` (ISO datetime, **required**). Optional: `status`, `description`, `tag` (`^[A-Z0-9_]+$`, max 16, nullable), `email` (nullable), `activeInternalSquads` (uuid[]), `trafficLimitBytes`, `hwidDeviceLimit`, `externalSquadUuid`. |
| Update | `PATCH /api/users` | Selector in body: `username` **or** `id`. Updatable: `status` (**only `ACTIVE` or `DISABLED`**), `expireAt` (rejected if in the past), `description`, `tag`, `email`, `activeInternalSquads` (full list), others. **`username` is the selector, so a user cannot be renamed via PATCH.** |
| Disable / enable | `POST /api/users/{id}/actions/disable` and `/actions/enable` (numeric `id`) | Equivalent to PATCH `status`. Re-enable keeps `shortUuid`, so the old subscription link keeps working (matches the "returner gets the old link" requirement). |
| Delete | `DELETE /api/users/{id}` (numeric `id`, not uuid) | |
| Bulk | `POST /api/users/bulk/update-squads` `{userIds[1..500], activeInternalSquads[]}`; `POST /api/users/bulk/delete` `{userIds[1..500]}`; `POST /api/internal-squads/{uuid}/bulk-actions/add-many-users` (<=1000 ids); `DELETE .../remove-many-users` | Per-user PATCH is fine at AD scale (hundreds); use bulk only above ~500 changes. |
| Squads | `GET /api/internal-squads` (existing module `remnawave_internal_squad` already resolves by name) | Sync resolves squad name to uuid once per run. |

Data model facts that drive the design:

- User identity ids are **numeric** (`id: number`); `uuid` is not a user key in 3.4.x.
- `email` is `nullable email`, and is **not** the Xray identity. Leave it null in v1.1 (subscription delivery is out of scope).
- `status` can also become `LIMITED`/`EXPIRED` by the Panel itself. The sync must only ever set `ACTIVE`/`DISABLED` and must set a far-future `expireAt` at creation so the Panel does not expire AD users on its own.
- **State storage without a database:** use `tag` = `AD_SYNC` (marks sync-managed users, so hand-made admin accounts are never touched) and `description` = `ad:guid=<objectGUID>;off=<ISO8601 disable time>` (deferred-deletion clock). The sync is then stateless and survives container rebuilds.
- `activeInternalSquads` in PATCH is a **replace**, not an add. That matches "exact membership", but the sync must then own the user's whole squad set (including any base access squad), so the AD-group-to-squad map must include a base squad.

### API token for the sync

3.4.x API tokens have **scopes** (`POST /api/tokens` accepts `scopes: string[]`, default `["*"]`; `GET /api/tokens/scopes` returns the catalogue; token creation itself needs an admin JWT). Scope keys are `<resource>:<slug>`, `<resource>:*`, `<resource>:read|write` (`libs/contract/constants/scopes/scope.ts`). The v1.0 bootstrap creates a `["*"]` token. Recommendation: create a **second, least-privilege token** for the sync (`users:*` plus read on internal squads) with its own file under the service user and a role variable for the name and lifetime. Exact scope strings must be read from `GET /api/tokens/scopes` in the first plan (the resource names are inferred from controller names `users` / `internal-squads`, MEDIUM). If this proves awkward, fall back to the existing token and record the decision.

## Critical integration constraint (feeds the roadmap)

Per-squad LAN rules in Xray look like `{ "type": "field", "user": ["alice", "bob"], "ip": ["10.20.0.0/16"], "outboundTag": "DIRECT" }`, placed after the own BLOCK rule and before the private-range BLOCK. The `user` array is derived from live squad membership, which comes from AD. Consequences:

1. Rules live in the **config profile**, which the existing `remnawave_config_profile` module owns. A membership change means rewriting the profile, and a profile change makes the Panel restart Xray on every node using it (existing code has `mark_apply_pending/apply_pending` for this). **Users on those nodes are disconnected for a few seconds.** Reality clients reconnect automatically, but the design must (a) only write the profile when the computed user lists actually changed (hash/diff), (b) batch all changes into a single write per sync run, (c) keep the sync interval sane (default 15-60 min, not every minute), (d) produce byte-stable, sorted rule output so no-change runs are no-ops.
2. Two writers (playbook and sync) of one profile is the "do not wipe each other" requirement. Define ownership by **marker**: the playbook owns everything except rules carrying a managed marker (for example a dedicated `ruleTag` value, which Xray rules support, e.g. `xvpn-lan-<squad>`); the sync owns only the marker rules' `user` arrays; the playbook renders the CIDR side and preserves existing `user` arrays when a rule with the same marker is present. Needs a deliberate design/spike phase.
3. The user name in `user[]` must equal the Remnawave `username`. AD `sAMAccountName` allows dots and short names, Remnawave does not (3-36 chars, `[a-zA-Z0-9_-]`). Fix one deterministic mapping (lowercase, `.` to `_`, reject and report anything invalid or colliding) in the sync and expose it nowhere else.
4. Deny by default holds structurally: users not listed in any LAN rule fall through to the existing private-range BLOCK. No "default allow" rule is ever added.
5. Xray `user` rules require the user's email on the inbound client (true for Remnawave-added clients). The e2e must prove a user moved between squads changes reachability after the restart.

If a restart per membership change proves unacceptable in practice, the only alternative is Xray's `RoutingService` gRPC API, which the Remnawave node does not expose. Treat as out of reach for v1.1 (LOW confidence it can be added cleanly).

## Ansible-side additions

| Item | Version | Purpose | Note |
|---|---|---|---|
| New role `ad_sync` (or a task set in `panel`) | n/a | Renders Containerfile, script, Quadlet `.build`/`.container`/`.timer`, CA file, secret; creates sync token | Same conventions as `panel`: Quadlet via `template`, `systemd_service scope: user`, linger already set. |
| `containers.podman` | >=1.21.2 (already required) | `podman_secret` for the bind password | No new collection. |
| `ansible.builtin.template`, `systemd_service` | core | Units, timer | No new collection. |
| `argument_specs` for `xvpn_ad_sync_*` | n/a | URL/hostname, bind DN, base DN, group DN to squad name map, disable-delete days, schedule, CA, image/tag | Validate: ldaps scheme only, no empty map, delete days >= 1, dry-run boolean (`xvpn_ad_sync_dry_run`, default false). |
| Python unit tests (stdlib `unittest`, as existing modules) | n/a | Sync diff logic, username mapping, rule-ownership merge, against a fake Panel and a fake LDAP source | Keep the LDAP access behind a thin interface so tests need no AD. |
| Molecule AD test double | optional | `samba-ad-dc` or OpenLDAP with `memberOf` overlay is possible but heavy | MEDIUM/LOW: for CI prefer a fake LDAP layer in unit tests plus one VM-tier scenario with a small OpenLDAP LDAPS container; do not stand up a full Samba AD. Flag for phase research. |

Everything else (Podman, Traefik, SELinux handling, firewalld) is unchanged. The sync adds **no listening port, no firewall rule, no new Traefik route.**

## SELinux and runtime notes for the new container

| Concern | Approach | Confidence |
|---|---|---|
| Build in rootless | `.build` runs `podman build` as the service user; needs outbound HTTPS to the Rocky mirror at build time (document; allow mirror override variable) | MEDIUM |
| Outbound LDAPS 636 from `container_t` | Not expected to need a boolean; confirm with `ausearch -m avc` on the VM tier. If denied, escalate with the same `checkpoint:decision` rule as v1.0 instead of silently enabling `container_connect_any` | MEDIUM |
| Loopback to Panel `127.0.0.1:3000` | Works with `Network=host` as Traefik already does | HIGH |
| Secrets/CA files | `Secret=` for password, `:ro,Z` for CA | HIGH |
| Failure alerting | Reuse the v1.0 `notify` role OnFailure hook on the sync service | HIGH |

## What NOT to add

| Do not add | Why |
|---|---|
| `ldap3` or pip/PyPI packages at all | Unmaintained since 2021, EPEL-only, and pip-at-build adds supply-chain and mirror risk. |
| `sssd` / `realmd` / domain join / Kerberos | A read-only LDAPS bind is enough; joining the Panel host to AD widens the attack surface and the SELinux/PAM scope. |
| Host-level Python venv or host-installed `python3-ldap` | Pollutes the host, breaks the "everything rootless in Quadlet" model, no isolation. |
| `community.general` LDAP modules, `community.postgresql` | Wrong layer; sync must run without Ansible. |
| A database/state file for the sync | `tag` + `description` on the Panel user is enough and is rebuild-safe. |
| `requests`, `pydantic`, `httpx` in the image | stdlib `urllib` + `json` suffice; fewer RPMs, smaller CVE surface. |
| Remnawave `externalSquad`, Telegram/OAuth, subscription delivery | Out of scope for v1.1. |
| A second Xray inbound per squad | Violates the single-443-inbound decision (Phase 4 D-01). |
| Reusing the full-scope `["*"]` token | Prefer a scoped sync token; fall back only with a recorded decision. |
| `podman-auto-update` for the sync image | Image tag changes only by variable, same policy as v1.0. |

## Open items for phase-level research

1. Exact scope strings from `GET /api/tokens/scopes` on 3.4.11; confirm a `users:*` plus squad read token can do every call above.
2. Confirm on a live Panel that disabling a user removes them from Xray on nodes immediately (node `remove-user` handler exists), and that deleting after N days needs no extra node step.
3. Spike the Xray rule shape and the config-profile write path: marker/`ruleTag` ownership, restart cost, behaviour with 0 users in a squad (omit the rule or use an empty `user`; an empty `user` array must never match everyone; verify on Xray 26.11.9).
4. `.build` + `Type=oneshot` `.container` + `.timer` in rootless on Alma/Rocky/Oracle 10 under SELinux enforcing; microdnf availability in the pinned Rocky minimal tag.
5. AD test fixture for CI (OpenLDAP LDAPS with memberOf and nested groups vs fakes).
6. Whether `description` has any server-side length limit (none in contract; test with a realistic marker).

## Sources

- `remnawave/backend` tag 3.4.11 (released 2026-11-14), `libs/contract`: `commands/users/{create-user,update-user,delete-user,get-users,get-users-stream,resolve-user}.command.ts`, `commands/users/actions/{enable,disable}-user.command.ts`, `commands/users/bulk/*`, `commands/internal-squads/bulk-actions/*`, `commands/api-tokens/{create,get-scopes}.command.ts`, `api/controllers/{users,internal-squads}.ts`, `api/routes.ts`, `models/{users,extended-users,internal-squad,base-internal-squad,tanstack-query}.schema.ts`, `constants/{scopes,users/status,endpoint-details}` - HIGH
- `remnawave/node` tag 3.4.6: `libs/contract/commands/handler/add-user.command.ts`, `src/modules/handler/handler.service.ts` (username passed to xtls-sdk as the user identity) - HIGH for the call shape, MEDIUM that the SDK maps `username` to the Xray `email` field (verify with a routing e2e)
- PyPI JSON: python-ldap 3.4.8 (2026-09-16, requires Python >=3.6), ldap3 2.9.1 (2021-07-18) - HIGH
- Rocky 10 mirror package listings: `python3-ldap-3.4.7-1.el10`, `openldap-2.6.13-1.el10`, `openssl-libs-3.5.9`; EPEL 10: `python3-ldap3-2.9.1-10.el10_0` - HIGH
- Docker Hub tags for `rockylinux/rockylinux` (`10.3.20261112.0-minimal`, `10-minimal`) - HIGH
- Podman Quadlet `.build` unit docs https://docs.podman.io/en/latest/markdown/podman-build.unit.5.html - MEDIUM (rootless use implied, not stated)
- Xray routing `user` matcher (email list), Xray docs https://xtls.github.io/en/config/routing.html and the VLESS reverse example https://xtls.github.io/en/document/level-2/vless_reverse.html - MEDIUM
- Remnawave docs on squads/routing https://docs.rw/learn-en/server-routing (squads only select inbounds; no per-user routing) - MEDIUM
- Existing repo: `roles/panel/tasks/bootstrap.yml` (token creation with `scopes: ["*"]`), `plugins/module_utils/remnawave.py` (ansible-bound client) - HIGH
