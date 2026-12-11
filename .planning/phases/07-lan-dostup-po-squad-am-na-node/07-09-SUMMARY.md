---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 09
subsystem: e2e-squads-vm
tags: [molecule, vagrant, selinux, squads, large-list, restart, ci]
requires: ["07-13"]
provides:
  - "1000-member measurement in every squads-vm run: PATCH accepted, node connected, lan-a access kept, stream gap and compact profile size recorded"
  - "Final molecule-squads-vm run green on alma10, rocky10, oracle10 (SELinux Enforcing)"
  - "molecule-node-vm green on four platforms with this phase's code (LSQ-05 VM-level regression)"
affects: []
key-files:
  created:
    - extensions/molecule/squads-vm/tasks/large_list.yml
  modified:
    - extensions/molecule/squads-vm/verify.yml
    - extensions/molecule/shared/files/xvpn_spike_panel.py
    - tests/unit/test_spike_panel.py
decisions:
  - "The stream gap is measured through the u-b role to 10.80.0.2:18100 (lan-b, all ports): u-a is limited to port 18090 in lan-a, where the wildcard HTTP marker listener already sits. The PATCH restarts Xray for every client, so the gap is the same measurement; u-a access after the PATCH has its own cell."
  - "create-users of the spike helper accepts several squad uuids separated by commas, so the 1000 users are in Default-Squad and lan-b"
  - "A restart without a visible tear is recorded as gap_ms 0; a stream that never returns fails the cell"
status: complete
commits: 2
plan_head_before: 94b43eb
actuals:
  tokens: 12000
  tasks: 2
  commits: 2
completed: 2026-12-11
---

# Phase 7 Plan 09: Large list and final three-platform run Summary

**Status: COMPLETE.** One run, no fix cycle: squads-vm run 48781612563 (platforms=all) and node-vm run 48781620283, both at headSha 0b83167, all jobs green.

## What was built

- `tasks/large_list.yml`, included at the very end of `verify.yml`: creates 1000 users (`xvpn-ll-`, Default-Squad + lan-b, `--max-total-seconds 120`, reuse when the batch exists), starts a stream server in the LAN namespace and the meter through the u-b client, runs the node playbook nested (one PATCH, one restart), reads the compact profile size, attempts u-a to lan-a again. Cells: `large_list_users_created`, `large_list_patch_accepted`, `large_list_node_connected`, `large_list_u-a__lan-a-18090`, `large_list_gap_within_budget`; measurements under `measurements.large_list`. The final assert covers all five.
- Spike helper: `--squad-uuid` takes a comma-separated list (unit test added).

## Measurements (Phase 6 budget: gap 10 s)

| Platform | create_seconds | gap_ms | profile_bytes |
|----------|----------------|--------|---------------|
| alma10 | 9.0 | 1732 | 16056 |
| rocky10 | 7.4 | 1802 | 16063 |
| oracle10 | 6.5 | 1603 | 16070 |

The restart counter went 2 -> 3 (one restart), profile task changed, rc 0, 1000 of 1000 users created, no HTTP 429. These values are for ADOP-07.

## CI runs and cost

| Run | Workflow | headSha | Result | Job seconds |
|-----|----------|---------|--------|-------------|
| 48781612563 | molecule-squads-vm platforms=all | 0b83167 | GREEN | oracle10 2617, rocky10 2470, alma10 2526 |
| 48781620283 | molecule-node-vm | 0b83167 | GREEN | oracle10 3307, alma10-core222 2524, rocky10 2601, alma10 2592 |

Total CI of the phase-closing runs: about 311 job minutes (squads-vm 127, node-vm 184), parallel wall time about 55 min. Evidence: `evidence/07-09/` (run-squads.json, run-node-vm.json, results-{alma10,rocky10,oracle10}.json). Named-cell check of all e2e plans (45 required cells), 48 TCP matrix cells, SELinux Enforcing, contracts true on all three platforms; secret grep: 0 hits.

## Deviations from Plan

**1. [Plan variance] Stream through u-b, not u-a** (see decisions). **2. [Plan variance] Helper extension** to several squads. **3. [Plan variance] One CI run for both tasks.** No Rule 1-3 fixes; `scripts/check.sh` green before the push.

## Known Stubs

None.

## Threat Flags

None. Evidence has booleans, counters and sizes only.

## Self-Check: PASSED

large_list.yml and evidence files exist; commit 0b83167 is on origin/main; runs 48781612563 and 48781620283 succeeded at that headSha.
