# API Coverage — Remnawave Panel API (backend 3.4.11) and AD over LDAPS, phase 8 surface

> Full coverage by default. Opt-outs are explicit, reasoned decisions.
> Scope: the capabilities the AD sync program (`files/xvpn_ad_sync/`) calls. The sync token carries exactly
> `users:*`, `internal-squads:read`, `config-profiles:read`, `config-profiles:write` (06-FINDINGS C10, 08-CONTEXT),
> so every capability outside these scopes is out of reach by design and listed as OPT-OUT with that reason.
> v1.0/Phase 7 modules keep their own integrations (see `.planning/phases/07-lan-dostup-po-squad-am-na-node/COVERAGE.md`).

## Remnawave Panel API

| capability | decision | reason |
|---|---|---|
| users.stream (GET /api/users/stream, keyset cursor) | INTEGRATE | |
| users.list (GET /api/users?start&size, offset) | OPT-OUT | not needed: users.stream covers the same full read and is immune to concurrent creates/deletes (same choice as Phase 7) |
| users.get-by-id / by-uuid / by-username / by-short-uuid | OPT-OUT | not needed: every decision is taken from one full users.stream read; per-user reads would be N requests |
| users.create (POST /api/users) | INTEGRATE | |
| users.update (PATCH /api/users: activeInternalSquads, expireAt, description) | INTEGRATE | |
| users.update status field (PATCH status) | OPT-OUT | not needed: disable goes through actions.disable because PATCH status DISABLED is a no-op for EXPIRED/LIMITED users (RESEARCH F1); enable goes through actions.enable for symmetry |
| users.delete (DELETE /api/users/{id}) | INTEGRATE | |
| users.actions.enable (POST /api/users/{id}/actions/enable) | INTEGRATE | |
| users.actions.disable (POST /api/users/{id}/actions/disable) | INTEGRATE | |
| users.actions.reset-traffic / revoke-subscription / activate-all-inbounds | OPT-OUT | explicitly out of scope: the sync never touches traffic or subscription links; ADS-05 requires the old subscription link to survive |
| users.bulk (bulk update/delete/extend/reset) | OPT-OUT | not needed: per-user calls keep per-action error reporting and the ownership check per record (SAFE-03); 1000 creates took 7.3 s with no 429 (06-FINDINGS) |
| users.tags (GET /api/users/tags) | OPT-OUT | not needed: ownership is the AD_SYNC tag plus a parseable description marker read from users.stream |
| users.usage / hwid / ip-control | OPT-OUT | not needed: unrelated to AD membership |
| internal-squads.list (GET /api/internal-squads, with inbounds) | INTEGRATE | |
| internal-squads.create / update / delete | OPT-OUT | explicitly out of scope: squads are created by the operator (Phase 7 locked decision); the token has internal-squads:read only |
| internal-squads.add-users / remove-users (bulk membership) | OPT-OUT | not needed: membership is set per user through users.update activeInternalSquads read-modify-write, which keeps manual squads (C8, ADS-03) |
| internal-squads.accessible-nodes | OPT-OUT | not needed: D-04 checks base squads for at least one inbound from the list response |
| config-profiles.list (GET /api/config-profiles) | INTEGRATE | |
| config-profiles.update (PATCH /api/config-profiles {uuid, config}) | INTEGRATE | only the `user` arrays of `xvpn-lan:*` rules change (ADS-08) |
| config-profiles.create / delete / inbounds | OPT-OUT | explicitly out of scope: profiles are owned by the node playbook; the sync only rewrites `user` arrays |
| system.metadata (version check) | OPT-OUT | explicitly out of scope by D-12: no version check, the token has no system:read; contract drift is caught by strict response parsing |
| nodes.* / hosts.* / keygen / api-tokens.* / subscriptions / external-squads / infra-billing / snippets | OPT-OUT | explicitly out of scope: outside the four sync scopes and unrelated to AD sync (nodes are restarted by the Panel on profile PATCH) |

## Active Directory / Samba AD over LDAPS (python3-ldap 3.4.7)

| capability | decision | reason |
|---|---|---|
| ldaps.connect with CA verification (OPT_X_TLS_CACERTFILE, REQUIRE_CERT=DEMAND, TLS >= 1.2) | INTEGRATE | |
| simple bind (bind DN + password from file) | INTEGRATE | |
| SASL / Kerberos / GSSAPI bind | OPT-OUT | explicitly out of scope: REQUIREMENTS Out of Scope (no sssd/Kerberos) |
| StartTLS on ldap:// | OPT-OUT | not needed: LDAPS only (ADS-01); a ldap:// URI is a config error |
| paged search (SimplePagedResultsControl, RFC 2696) of users | INTEGRATE | |
| base read of group objects with member attribute | INTEGRATE | |
| ranged retrieval of member (member;range=a-b) | INTEGRATE | |
| base read of member entries outside the user search base | INTEGRATE | |
| LDAP_MATCHING_RULE_IN_CHAIN (1.2.840.113556.1.4.1941) server-side nested groups | OPT-OUT | explicitly out of scope: unstable on Samba (06-FINDINGS C5); nesting is expanded on the client |
| LDAP_MATCHING_RULE_BIT_AND (803) disabled filter | OPT-OUT | not needed: the same bit is checked on the client from userAccountControl read in the bulk search (one rule for AD and Samba) |
| referral chasing / multi-domain forest | OPT-OUT | not needed yet: v1.1 supports one domain; referrals are off (OPT_REFERRALS=0), referral entries are counted and reported as a warning |
| primaryGroupID membership | OPT-OUT | not needed: VPN groups must be ordinary groups (documented limitation, PITFALLS 16; docs in Phase 9) |
| any LDAP write (add/modify/delete) | OPT-OUT | explicitly out of scope: one-way sync (REQUIREMENTS Out of Scope) |

## Requirement split recorded for this phase

| requirement | Phase 8 delivers | split to |
|---|---|---|
| SAFE-01 "шлют оповещение" (ROADMAP Phase 8 SC4) | alert channel = exit code 3 + one stderr line naming the stage and reason + `--json` object with `exit_class: "abort"` (08-06 runner raises SyncAbort before any write, 08-07 cli/report `render_abort`) | webhook delivery to the existing `notify` = ADOP-03, Phase 9 (D-10) |
