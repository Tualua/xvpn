---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 05
subsystem: testing
tags: [ansible, xray, remnawave, spike, restart-semantics, molecule]
status: complete

requires:
  - phase: 06-spayk-i-fiksatsiya-dizayna-geyt
    provides: plan 03 build_profile.yml, plan 04 c3_apply.yml / fixtures_node.yml / client.yml
provides:
  - xvpn_spike_stream.py: stream server, SOCKS5 gap meter, port-ready with port-drop detection, bounded sweep, logscan (reused by plans 06 and 11)
  - tasks/c7.yml and tasks/c7_step.yml: restart detection, node-clock restart timing, tear meter, permutation
  - evidence/05-c7: c7.json of run 48213149861
affects: [06-06, 06-09, 06-10, 06-11, 07]

requirements-completed: []
requirements-partial: [DSGN-03]

actuals:
  tokens: 36000
  tasks: 3
  commits: 3
plan_head_before: a93efaaf035624dcb66b1ed4005f7314e0d5507d
plan_head_after: b4ec46e

key-files:
  created:
    - extensions/molecule/shared/files/xvpn_spike_stream.py
    - tests/unit/test_spike_stream.py
    - extensions/molecule/spike-v11/tasks/c7.yml
    - extensions/molecule/spike-v11/tasks/c7_step.yml
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/05-c7/
  modified:
    - extensions/molecule/spike-v11/tasks/fixtures_node.yml

key-decisions:
  - "Restart semantics measured on the node clock against an observed restart (log line plus port drop); results go to plan 09/10 as data, no threshold assert"

patterns-established:
  - "restart is timed from the node log line and the node-side port drop, never from Panel-VM times"
  - "helper results are written atomically (temp file and rename) so wait_for path never reads half a file"

coverage:
  - id: D1
    description: "identical PATCH logs 'no restart required'; user-list-only PATCH logs 'Detected changes in Xray Core base configuration'"
    requirement: DSGN-03
    verification:
      - kind: integration
        ref: "run 48213149861 (parts c1,c7), c7.json status passed, identical_patch_no_restart true, user_only_patch_restarts true, jq gate of task 3 exit 0"
        status: pass
  - id: D2
    description: "restart time on the node clock and tear of a live client stream"
    requirement: DSGN-03
    verification:
      - kind: integration
        ref: "c7.json measurements.restart and gap_ms, meter_output_present true"
        status: pass
---

# Phase 6 Plan 05: C7 restart semantics Summary

**A user-list-only profile PATCH restarts Xray on the node (listener gap about 100 ms, log line to ready 0.106 s), tears a live client stream for 1573 ms, an identical PATCH does not restart, and a permutation of the same user set does restart. All hard asserts green on the first live run (48213149861).**

## Result (run 48213149861, parts c1,c7, headSha 051875b)

- Identical PATCH (same file): node log `Xray Core configuration is up-to-date - no restart required`, no `Detected changes` line, no port drop (`identical_patch_no_restart` true).
- User-only PATCH (lan-b gets three users, lan-a rule unchanged): `Detected changes in Xray Core base configuration` logged, 127.0.0.1:443 on the node dropped and returned (`port_dropped` true equal to `restart_logged` true). Node clock: `restart_seconds_logged_to_ready` 0.106 s, `port_down_ms` 100.4 (one 100 ms probe step: the real listener gap is at most about 200 ms, below the probe resolution). `patch_body_bytes` 2544.
- Tear of a live stream through the member-A client path (Vision included): `torn` true, `still_down` false, `gap_ms` 1573.3, `reconnect_attempts` 1. This is far below the D-10 tolerance (about 10 s) for three users; the load half (plan 11) shows whether the number grows with the list size.
- Permutation of the lan-b set (same three users, other order, `permutation_order_differs` true): the node restarted (`permutation_restarts` true, 0.106 s log to ready). A permutation is therefore not free; Phase 7 must keep user lists sorted (RESEARCH A9 confirmed on 3.4.11 / node 3.4.6).
- `unparsed_lines` 0 in every c7-log file; `t_restart_logged` is a number for both restarting steps. The Panel-VM secondary probe (`t_port_ready_panel`) was null for all steps: the node-side drop is over in about 100 ms, so the probe that starts after the PATCH returns does not observe it. As planned, it is only a secondary number and the node clock is the evidence.

## Task Commits

1. Task 1: `d2eafd7` feat(06-05): stream helper (17 unit tests) and the stream fixture
2. Task 2: `051875b` feat(06-05): c7 part and c7_step.yml
3. Task 3: `b4ec46e` docs(06-05): spike evidence c7 run 48213149861 (evidence/05-c7/)

## Deviations from Plan

### Auto-fixed / additions

**1. [Rule 3 - Blocking] One helper task file beyond `files_modified`**
- **Issue:** the restart probe (build, node clock, transient node probe unit, PATCH, Panel-VM probe, log read, logscan, readback) runs three times and would be repeated verbatim.
- **Fix:** `tasks/c7_step.yml`, included by c7.yml with `xvpn_c7_st`. The c7.yml acceptance greps still hit because the fixed log lines, the permutation and the meter live there and the procedure is documented in its header.
- **Files:** extensions/molecule/spike-v11/tasks/c7_step.yml

**2. [Rule 1 - Bug avoided] Helper writes results atomically**
- **Issue:** the node probe result is awaited with `wait_for path`, which could see a half-written JSON.
- **Fix:** `write_json` writes a temp file and renames.

**3. Baseline and restore reuse `c3_apply.yml`** (plan 04) through the `xvpn_c3_*` facts instead of a second copy. The base config is the stored profile as is (not info level: c7 reads the NestJS log, not the Xray access log).

**4. Node probe timeout 90 s and Panel-VM probe 20 s** (plan text said 120 s for the node): the identical PATCH never drops the port, so a long timeout only lengthens the run; a restart was seen within about 100 ms of the PATCH in both restarting steps. The log read retries up to 60 s for either fixed line.

No auth gates. No stop-point reached.

## Items for plans 09/10 (data, not stop items)

- `restart-semantics`: identical PATCH no restart, user-only restarts, permutation restarts (all consistent with the plan's expectation; Phase 7 sorts lists).
- `tear`: 1573 ms at three users, below ~10 s; no `still_down`.

## Known Stubs

None.

## Threat Flags

None. Only the two fixed log lines and their timestamps are recorded (T-06-26); `grep` of `vlessUuid|accessToken|Bearer ` is 0 in `evidence/05-c7`. No packages installed (T-06-SC-05).

## Issues Encountered (out of scope, not fixed)

None new.

## Self-Check: PASSED

- Files FOUND: xvpn_spike_stream.py, test_spike_stream.py, c7.yml, c7_step.yml, fixtures_node.yml, evidence/05-c7/run.json.
- Commits d2eafd7, 051875b and b4ec46e are ancestors of HEAD; lint run 48213095240 success on 051875b; scripts/check.sh OK.
- jq gate of task 3 exit 0 on c7.json; unit tests 17/17.
