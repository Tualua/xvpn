---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 04
subsystem: testing
tags: [ansible, xray, remnawave, spike, dns-rebinding, selinux, molecule]
status: complete

requires:
  - phase: 06-spayk-i-fiksatsiya-dizayna-geyt
    provides: plan 01 client.yml/part.yml, plan 02 panel helper, plan 03 build_profile.yml and the rebinding DNS stub
provides:
  - tasks/c3.yml: 33-cell C3 matrix as data, dial-block probe, C9, mutation control, ruleTag round-trip, cache-on rebinding leg
  - tasks/fixtures_node.yml: sentinel subnet 10.79.0.0/24 and the spike DNS stub with TTL and cache-leg phases
  - xvpn_spike_blockclass.py: classifies a negative by the node log (routing BLOCK or freedom block line), never by curl rc
affects: [06-05, 06-09, 06-10, 07]

c3_outcome: passed
c3_decision: c3-flake-superseded-run (user 2026-12-09)
# history (plan 04, replaced by plan 10): c3_decision: none (c3 part passed, no stop-point reached). The authoritative 09-full run 48234518360 passed; the plan 10 predicate also reads the superseded run 48228992500, whose c3 flake (cell nonmember__rebind-pub-lan, rc 28, no marker or banner) fired c3-undecided; the user closed it as a harness flake with no design change.

actuals:
  tokens: 52000
  tasks: 2
  commits: 2
plan_head_before: ca9a88ea027269dbd0a0d575e721f0df84b64ebc
plan_head_after: 9fcf55f8109536d548a1a4c3dbc54916bab4d0d1

key-files:
  created:
    - extensions/molecule/spike-v11/tasks/c3.yml
    - extensions/molecule/spike-v11/tasks/c3_attempt.yml
    - extensions/molecule/spike-v11/tasks/c3_apply.yml
    - extensions/molecule/spike-v11/tasks/fixtures_node.yml
    - extensions/molecule/shared/files/xvpn_spike_blockclass.py
    - tests/unit/test_spike_blockclass.py
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/04-c3/
  modified: []

key-decisions:
  - "The per-squad shape (DIRECT-{squad} with finalRules block own then allow squad CIDRs, UseIP, user+ip rules) is confirmed: DSGN-02 proven on run 48204050141"
  - "c3 profiles log at info: user-written finalRules log the block message at Info, only the built-in private-range rule logs at Warning"

patterns-established:
  - "a negative counts only on an observed block in the node log; rc is recorded per cell, never classified"

requirements-completed: []

coverage:
  - id: D1
    description: "C3 matrix 33 cells, 7 positives, 26 negatives with observed block, three per-role ip-own-node cases"
    requirement: DSGN-02
    verification:
      - kind: integration
        ref: "run 48204050141 (parts c1,c3), c3.json status passed, asserts all true, jq gate of task 2 exit 0"
        status: pass
  - id: D2
    description: "rebinding negatives under the shipped DNS cache (TTL 30, forbidden answer proven served)"
    requirement: DSGN-02
    verification:
      - kind: integration
        ref: "c3.json cacheon_rebind_* true, stub_served_forbidden true for all three cells, cacheon_profile_matches_shipped true"
        status: pass
  - id: D3
    description: "DSGN-01 rule half: client key from c1 (id) fills the user arrays, the other form (username) does not match"
    requirement: DSGN-01
    verification:
      - kind: integration
        ref: "c3.json key_control_not_matched true, positives_logged_with_key true, client_key id"
        status: pass
---

# Phase 6 Plan 04: C3 per-squad matrix Summary

**Per-squad `DIRECT-{squad}` outbounds with finalRules and UseIP admit only squad members by IP and by name and hold under DNS rebinding, with the Xray DNS cache off and as shipped; the sentinel squad admits nobody. All hard asserts green on the first live run (48204050141).**

## Result (run 48204050141, parts c1,c3, headSha 647cb1e)

- Matrix: 33 cells, 7 positives true, 26 negatives true. Blocks observed in the node log: 21 `routing` (BLOCK outbound), 5 `dial` (member-a rebind-ab, rebind-pub-lan, rebind-own; member-b and nonmember rebind-pub-lan). curl rc of negatives was 28 or 52, recorded only.
- Rebinding: the stub answered each rebind name at least 4 times (`dns_a_queries`: ab 4, own 4, pub-lan 6), so the name was resolved at least twice; a dial-time block is real for the three cases where the first answer is allowed and the second is not.
- `ip-own-node` blocked for all three roles (routing BLOCK on 10.77.0.1:22, no SSH banner).
- Dial-block probe: `dial_block_probe_signal` true; the freedom line reads `[Warning] proxy/freedom: target blocked by a finalrule: tcp:10.77.0.2:18090, blackholing connection for 52s`; rc of a dial-time block through the client SOCKS inbound is 28 (timeout; the blackhole holds the connection 30-90 s).
- Cache-on leg (shipped dns block, TTL 30 s): `cacheon_profile_matches_shipped` true; the expired attempts of all three cells had `stub_served_forbidden` true and block `routing`; `cache_observed` true (the shipped cache engages: a warm attempt sent no A query). Verdicts true.
- C4 sentinel: lan-s (`["xvpn:noone"]`) admitted nobody to 10.79.0.0/24. Mutation control `user: []` on rule A let the non-member in (`empty_user_fails_open` true, PATCH answered 200): the matrix can see a fail-open, so the sentinel is required.
- C9: `c9_user_rule_not_matched` true (a rule with `user` and `inboundTag xvpn-dns` ahead of the DNS rule did not catch Xray's own DNS queries; DNS stays global).
- ruleTag round-trip `ruletag_roundtrip` true (tags, user arrays, sentinel unchanged by PATCH then GET); live order `rule_order_live` true (xvpn-dns, own BLOCK, key control, lan-a, lan-b, lan-s, blocked BLOCK).
- Key: c1 recorded `email_key: id`, so user arrays hold numeric ids as strings; the username-form key-control rule did not match member A (DSGN-01 rule half).
- Timings recorded, not interpreted: matrix 183 s, apply wait 13 s (includes a fixed 10 s pause).

## Task Commits

1. Task 1: `647cb1e` feat(06-04): c3 part, node fixtures and block classifier
2. Task 2: `9fcf55f` docs(06-04): spike evidence c3 run 48204050141 (evidence/04-c3/)

## Deviations from Plan

### Auto-fixed / additions

**1. [Rule 3 - Blocking] Two helper task files and a classifier script beyond `files_modified`**
- **Issue:** one include per attempt and per profile apply avoids repeating ~10 delegated tasks 40 times; classifying a block from the node log in pure Jinja is not testable offline.
- **Fix:** `tasks/c3_attempt.yml` (curl plus offset-bounded node and stub log windows), `tasks/c3_apply.yml` (build_profile.yml include, PATCH, wait), `shared/files/xvpn_spike_blockclass.py` with 6 unit tests. The helper is picked up by the existing `xvpn_spike_*.py` glob of prepare.yml.
- **Effect on the plan:** negatives are classified per cell inside its own log window (strictly tighter than one offset for the whole matrix); the matrix still runs one cell at a time in list order.

**2. [Rule 1 - Bug avoided] Log level**
- Xray v26.11.9 logs the user-rule block message at Info (`FinalRule.logLevel` nil), so the c3 profiles carry `log.loglevel: info`; the stored profile is restored afterwards.

No auth gates. No stop-point was reached (c3 part passed), so no `c3_decision` option applies.

## Known Stubs

None.

## Threat Flags

None. New surface is test-stand only (sentinel subnet on the existing veth pair, a DNS stub in the LAN namespace); no credentials in the evidence (`grep` of `vlessUuid|accessToken|Bearer ` is 0 in `evidence/04-c3`).

## Issues Encountered (out of scope, not fixed)

- `tests.unit.test_config_profile.test_override_keys_discarded_on_create` is flaky: it asserts the substring `ab12` is absent from a blob that contains a random hex key, so it fails by chance (seen once locally in `scripts/check.sh`, unrelated to this plan). Recorded in `deferred-items.md`.

## Self-Check: PASSED

- Files FOUND: c3.yml, c3_attempt.yml, c3_apply.yml, fixtures_node.yml, xvpn_spike_blockclass.py, test_spike_blockclass.py, evidence/04-c3/run.json.
- Commits 647cb1e and 9fcf55f are ancestors of HEAD; lint run 48203736406 success on 647cb1e.
- jq gate of task 2 exit 0 on c3.json; `matrix-ok` and all acceptance greps verified locally.
