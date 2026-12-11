---
phase: "07"
slug: "lan-dostup-po-squad-am-na-node"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-11"
---

# Phase 07 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.
> Scope: LAN access per squad on the node (lan_rules library, remnawave_lan_squad_members / remnawave_config_profile modules, node role squads mode, membership report) and the squads-vm Molecule/CI tier with committed evidence.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| inventory → node role | operator-declared squads (names, CIDRs, ports) | squad declaration (untrusted until validated) |
| controller → Panel API (delegated) | squad membership read, config-profile PATCH | API token (high), usernames (medium) |
| Panel config-profile → node Xray | routing rules that gate LAN access per user | ruleTags, user lists, own-address BLOCK |
| client Xray → node Xray → LAN | the access-control boundary (TCP and UDP, DNS rebinding) | client traffic |
| node role → controller report file | per-node membership report | usernames (medium) |
| VMs → CI artifacts / git evidence | results leave ephemeral VMs and become public history | allowlisted cells and measurements |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-07-01 | Elevation of Privilege | `apply_user_lists` / empty squad | high | mitigate | sentinel `xvpn:noone` instead of `[]`; `invariant_problems` rejects empty/unsorted lists; MutationTest proves the forgotten-sentinel mutant is caught (plan 01) | closed |
| T-07-02 | Denial of Service | duplicate ruleTag for a squad with several port groups | medium | mitigate | tag scheme `#k`; `invariant_problems` rejects duplicate tags; TagsTest (plan 01) | closed |
| T-07-03 | Tampering | squad name -> outbound tag / ruleTag | medium | mitigate | `squad_tag` is the only sanitizer, collision raises ValueError; ports grammar rejects every non-digit token, so no free text reaches the profile (plan 01) | closed |
| T-07-04 | Elevation of Privilege | CIDR equal to an own address of the node | high | mitigate | `declaration_problems` own-only rule (D-07 clarified); own BLOCK stays first for own-containing subnets; DeclarationTest covers both sides (plan 01) | closed |
| T-07-05 | Information Disclosure | API token | medium | mitigate | `common_argument_spec()` reads `api_token_file` on the Panel host (no_log option of the shared spec); the module adds no token option (plan 02) | closed |
| T-07-06 | Information Disclosure | usernames in the default result | medium | mitigate | default result carries ids and counts only; `report` only with `return_report`; test_summary_has_no_usernames (plan 02) | closed |
| T-07-07 | Denial of Service | users/stream pagination | low | mitigate | repeated-cursor, missing-cursor and page-count guards; tests (plan 02) | closed |
| T-07-08 | Elevation of Privilege | squad declared but absent in Panel silently ignored | medium | mitigate | fail_json naming every missing squad; test_missing_squad_fails (plan 02) | closed |
| T-07-09 | Tampering | override removing or widening squad rules / own BLOCK | high | mitigate | `enforce_lan_squads` compares the final desired rules and outbounds with `build_squad_blocks`; refusal tests per mutation (plan 03) | closed |
| T-07-10 | Elevation of Privilege | plain DIRECT allowing LAN (IN-01 rebinding regression) | high | mitigate | check (5): plain DIRECT finalRules exactly `[block own]`; test (plan 03) | closed |
| T-07-37 | Elevation of Privilege | override weakening CR-01 in squads mode (domainStrategy AsIs or sniffing without routeOnly: a domain destination or sniffed domain bypasses the own and blocked rules) | high | mitigate | check (8) inside `enforce_lan_squads`; refusal tests `test_squads_cr01_domain_strategy`, `test_squads_cr01_route_only`; jq check on the squad goldens (07-04) (plan 03) | closed |
| T-07-11 | Denial of Service | unsorted or permuted user lists restarting Xray every run | medium | mitigate | `apply_user_lists` sorts before the normalized compare; tracer noop test asserts no PATCH (plan 03) | closed |
| T-07-12 | Tampering | old template branches drifting (LSQ-05) | medium | mitigate | raw-text goldens from 07-01 compared on every check.sh run; acceptance requires old goldens untouched (plan 04) | closed |
| T-07-13 | Elevation of Privilege | LAN-DNS server outside every squad subnet (resolver bypass) | medium | mitigate | DNS validation against the squad union (D-03); test (plan 04) | closed |
| T-07-14 | Tampering | squad JSON built in Jinja by hand drifting from enforce | medium | mitigate | template emits `build_squad_blocks` output via `to_json`; the module recomputes the same function — template calls node_lan_squads_blocks -> lan_rules.build_squad_blocks (same function the module recomputes) (plan 04) | closed |
| T-07-15 | Tampering | validation running after other roles changed hosts | medium | mitigate | new first play with `any_errors_fatal`, `tags: [always]`; smoke and e2e negatives (07-11) (plan 05) | closed |
| T-07-16 | Elevation of Privilege | both LAN modes on one node (shared DIRECT allow + squads) | high | mitigate | assert in the first play (this plan), in `main.yml` (07-10), plus module `fail_json` (07-03) (plan 05) | closed |
| T-07-31 | Information Disclosure | report directory default inside a git work tree | medium | mitigate | default `~/.cache/xvpn/lan-report` outside any checkout (D-12), documented in argument_specs (plan 05) | closed |
| T-07-19 | Information Disclosure | report in stdout / CI logs | high | mitigate | `no_log: true` on the report read and the copy; only summary and path printed; `check_no_log.py` SENSITIVE entries (no_log holds at every verbosity); e2e in 07-11: whole-token scan of the five fixture usernames over the stdout of all seven nested node runs (five negatives, the --check run, a normal run at -vvv with the default callback), cell `report_no_usernames_in_any_stdout`; the raw GitHub Actions log of the main converge is not grepped, the -vvv default-callback run of the same playbook stands in for it (plan 06) | closed |
| T-07-20 | Information Disclosure | report file on the controller | medium | mitigate | default directory `~/.cache/xvpn/lan-report` outside any git checkout (D-12), directory 0700, file 0600, `become: false` (owned by the operator) (plan 06) | closed |
| T-07-43 | Information Disclosure | report files with usernames persisting on the controller after a node is decommissioned (no rotation) | low | accept | one file per node overwritten each run (no history), 0600 in 0700 under the operator's home; lifecycle documented in argument_specs by 07-05 ("never deleted automatically", manual cleanup); a switch or TTL is a deferred idea of 07-CONTEXT.md (D-11) (plan 06) | closed |
| T-07-21 | Tampering | membership change in the Panel during a run (after the single read) | low | accept | profile and report both use the run's single read (D-11), so they never disagree; the edit is applied by the next run or the Phase 8 sync (plan 06) | closed |
| T-07-22 | Elevation of Privilege | SELinux relaxed on the test stand | high | mitigate | Enforcing asserted on both VMs in verify; acceptance grep forbids setenforce/permissive/SecurityLabelDisable (plan 07) | closed |
| T-07-23 | Information Disclosure | user files, tokens or the report in artifacts / evidence | high | mitigate | artifact uploads only `squads-results` (cells JSON); user files 0600 on the Panel VM, never fetched; `no_log` on tasks reading them; evidence holds only run metadata — squads-results artifact holds cells JSON only; failure-only diagnostics artifact reuses the redacted collect.yml pattern (T-fbp-01), 7-day retention (plan 07) | closed |
| T-07-40 | Tampering | an unproven external contract (users/stream cursor key, # in ruleTag, ip -j route shape, disable endpoint) discovered only in a late plan, after the code built on it | medium | mitigate | contract probes in this first VM run; cursor and # asserted, the others recorded with fallback branches owned by 07-12/07-13 (plan 07) | closed |
| T-07-41 | Repudiation | a cancelled or hung CI run masking a failure or standing in as evidence | medium | mitigate | `timeout-minutes: 120`; only push runs cancel (superseded by a newer push of a superset); evidence requires conclusion success at the exact headSha (verify jq) (plan 07) | closed |
| T-07-26 | Elevation of Privilege | negative cell passing on a timeout | high | mitigate | marker-based verdicts; block class from the node log; record-then-assert (plan 08) | closed |
| T-07-29 | Denial of Service | PATCH body limit after a backend minor bump | medium | mitigate | large-list cell on every run; push path filter on `roles/panel/defaults/main.yml` (plan 09) | closed |
| T-07-30 | Information Disclosure | evidence leaking credentials or usernames | high | mitigate | results hold cells/measurements only; pre-commit secret scan (verify) (plan 09) | closed |
| T-07-17 | Tampering | route probe argument | low | mitigate | argv form (no shell), addresses derived from CIDRs that already passed `ipaddress` validation (plan 10) | closed |
| T-07-18 | Information Disclosure | membership printed in the first play | medium | mitigate | only the username-free `summary` and warnings are printed; `return_report` absent from this plan (acceptance gate) (plan 10) | closed |
| T-07-36 | Tampering | membership facts set on the Panel host instead of the node host (delegated set_fact) | medium | mitigate | only the module task is delegated; set_fact tasks are non-delegated and an assert checks `xvpn_node_lan_squad_users` on the node host; acceptance counts the assert and forbids `delegate_facts` (plan 10) | closed |
| T-07-35 | Denial of Service | repeated full-keyset user reads (lan.yml included three times per run) | low | mitigate | the read block is guarded by `xvpn_node_lan_squad_users is not defined`: one read per node per run; acceptance counts the guard — guard is now the xvpn_node_lan_squads_read_done marker (07-11 fix), still one read per node per run (plan 10) | closed |
| T-07-32 | Spoofing | Panel delegation when registration is off (no token, wrong host) | low | mitigate | 07-05 register gate placed before the Panel read; acceptance checks the order (plan 10) | closed |
| T-07-24 | Tampering | negatives proving failure but not "before changes" | medium | mitigate | asserts: failing play is the first play, zero changed tasks, no rw-node user, no rw-edge home (plan 11) | closed |
| T-07-38 | Repudiation | restart check comparing against a baseline overwritten by the idempotence re-run of converge.yml (a restart during idempotence would go unseen) | medium | mitigate | write-once baseline (`copy` with `force: false`) after the first node run; verify compares the final count against it; acceptance greps `force: false` and checks baseline/final in the evidence (plan 11) | closed |
| T-07-33 | Information Disclosure | per-user report or nested stdout uploaded as an artifact | high | mitigate | artifact path stays `squads-results` only; report in `~/.cache/xvpn/lan-report` or a controller temp dir; nested stdout 0600 in the ephemeral dir; evidence secret grep — artifact path squads-results only (+ failure-only redacted diagnostics, T-fbp-01) (plan 11) | closed |
| T-07-44 | Information Disclosure | usernames leaking into the stdout of a negative run or of a high-verbosity normal run (only the --check stdout was scanned before) | high | mitigate | whole-token scan of the five fixture usernames over all seven nested stdouts (five negatives in negative.yml, the --check run and a -vvv default-callback run in verify.yml); cell `report_no_usernames_in_any_stdout` plus `details.report_no_usernames_in_any_stdout` counts (7/7) in the evidence (plan 11) | closed |
| T-07-25 | Elevation of Privilege | DNS rebinding into another squad / own address | high | mitigate | per-squad `DIRECT-{tag}` finalRules + UseIP verified by rebind and cache-on cells; pub-lan cell needs marker AND banner absent (plan 12) | closed |
| T-07-27 | Information Disclosure | profile read-back containing keys | medium | mitigate | `get-profile` output 0600 on the Panel VM, `no_log`; only tags/ports/lists are recorded (plan 12) | closed |
| T-07-28 | Denial of Service | restart storm on status changes or unchanged membership | medium | mitigate | D-08 lists independent of status; cells `disable_no_restart`, `enable_no_restart`, `membership_add_then_idempotent` (plan 13) | closed |
| T-07-34 | Elevation of Privilege | UDP leak to an undeclared port or a foreign subnet | high | mitigate | UDP cells with marker absent AND node-log block class; D-06 finalRules without `network` cover both protocols (plan 14) | closed |
| T-07-39 | Elevation of Privilege | UDP negative passing on a probe timeout | high | mitigate | udp-probe returns a verdict object; negatives additionally require the node-log block class; record-then-assert (plan 14) | closed |
| T-07-42 | Repudiation | UDP negatives unclassifiable because Xray writes no block line for UDP datagrams (the cell would either block the plan or tempt a timeout-only verdict) | medium | mitigate | tracer classification probe records block_line_seen; listener-silent fallback needs zero listener receipts (--rx-log) and a control positive in the same window; verify jq accepts the fallback only when block_line_seen is false (plan 14) | closed |
| T-07-SC | Tampering | npm/pip/cargo installs | high | mitigate | no new packages in any plan (14 plans; stdlib-only module_utils/helpers, CI uses pinned requirements-dev.txt) | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-07-01 | T-07-43 | one file per node overwritten each run (no history), 0600 in 0700 under the operator's home; lifecycle documented in argument_specs by 07-05 ("never deleted automatically", manual cleanup); a switch or TTL is a deferred idea of 07-CONTEXT.md (D-11) | plan 06 (planning decision) | 2026-12-11 |
| AR-07-02 | T-07-21 | profile and report both use the run's single read (D-11), so they never disagree; the edit is applied by the next run or the Phase 8 sync | plan 06 (planning decision) | 2026-12-11 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-11 | 45 | 45 | 0 | gsd-secure-phase (L1 grep verification, register authored at plan time; mitigations also exercised by green squads-vm runs on alma10/rocky10/oracle10) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-11
