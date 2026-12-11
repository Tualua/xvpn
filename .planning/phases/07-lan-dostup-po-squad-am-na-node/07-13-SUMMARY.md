---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 13
subsystem: e2e-squads-vm
tags: [molecule, vagrant, selinux, squads, restart, membership, side-effect, ci]
requires: ["07-07", "07-11", "07-12"]
provides:
  - "squads-vm side_effect stage: a membership change made by hand in the Panel is applied by the next node run with exactly one Xray restart"
  - "disable/enable of a member changes neither the profile nor the Xray process (D-08)"
  - "idempotence_no_restart cell moved from verify to the start of side_effect"
  - "evidence/07-13 (green run 48773025819)"
affects: [07-09]
key-files:
  created:
    - extensions/molecule/squads-vm/side_effect.yml
    - extensions/molecule/squads-vm/tasks/restart_count.yml
    - extensions/molecule/squads-vm/tasks/se_user.yml
    - extensions/molecule/squads-vm/tasks/se_node_run.yml
  modified:
    - extensions/molecule/squads-vm/molecule.yml
    - extensions/molecule/squads-vm/verify.yml
decisions:
  - "side_effect writes side-effect.json (and results.json on a failure); verify.yml merges its cells and asserts them last"
  - "The status path is read from evidence/07-07 (contracts.user_disable_enable = true): POST /api/users/{id}/actions/disable|enable, recorded as details.status_path = actions"
  - "Panel user edits go through one helper task (se_user.yml) that reads the state first and edits only when it differs, so the normalization is a no-op on a clean stand"
status: complete
commits: 2
plan_head_before: 8f6ecffdb7cc5440ace0a19769e608c03b6a06df
plan_head_after: dac4792b15646b0ac9d10afc53d1052029bfaab1
actuals:
  tokens: 14000
  tasks: 2
  commits: 2
completed: 2026-12-11
---

# Phase 7 Plan 13: Membership change and status change on the squads stand Summary

**Status: COMPLETE.** squads-vm is green on enforcing AlmaLinux 10 in the first run: run 48773025819 at headSha f65df9f (no fix cycle). Evidence: `evidence/07-13/run.json` and `results.json`. One run covers both tasks (the side_effect stage is one file; the plan allows evidence per task, precedent 07-12).

## What was built

- `side_effect.yml` (stage added to `test_sequence` between idempotence and verify): normalizes the stand (u-none in Default-Squad only, u-a ACTIVE), records `idempotence_no_restart` (write-once baseline of the first converge against the count at the start of side_effect, plus the container start time), starts the client role of u-none, then adds u-none to lan-a in the Panel, runs the product node playbook nested, attempts `10.77.0.2:18090` through the client, runs the playbook again; restores u-none, runs twice more and attempts again (negative); finally disables and enables u-a with a node run after each.
- `tasks/restart_count.yml`: counts the Xray restart lines of the node container (optional retry until a minimum count), output `xvpn_squads_restarts` and the container start time. `tasks/se_node_run.yml`: one nested node run with the count before, a wait for the expected restart, a pause so that a second stray restart shows, and the count after. `tasks/se_user.yml`: the Panel edit of a fixture user (squads or status).
- `verify.yml`: the old idempotence comparison is replaced by a merge of `side-effect.json`; the final assert covers the seven new cells.

## Result

All eight cells are true: `idempotence_no_restart`, `membership_add_one_restart`, `membership_add_u-none__lan-a-18090`, `membership_add_then_idempotent`, `membership_restore`, `membership_restore_u-none__lan-a-18090`, `disable_no_restart`, `enable_no_restart`. Observed counts (details): baseline 0 and final 0 at the start of side_effect; add run 0 -> 1 with the profile task changed; the next run 1 -> 1 with changed=0; restore run 1 -> 2; the next run 2 -> 2 with changed=0; the disable and enable runs changed=0 and no restart. `status_path` = `actions`. The add run reports 2 changed tasks (the profile reconcile and its dependant), the idempotent runs 0. The 48 TCP, 6 UDP, rebinding, warning and round-trip cells of earlier plans stay true.

## CI runs

| Run | headSha | Result |
|-----|---------|--------|
| 48773025819 | f65df9f | GREEN |

## Deviations from Plan

**1. [Plan variance] `restart_count.yml` reuses the 07-11 pattern but is its own file.** `converge.yml` and `restart_probe.yml` (07-11) stay untouched; the new file adds the optional retry (`xvpn_se_min_count`) that the +1 cells need.
**2. [Plan variance] Results go to `side-effect.json`, merged by verify.** verify starts a fresh results object, so side_effect keeps its own file; on a failure it also writes `results.json` so the CI collects the failing step.
**3. [Rule 3 - Blocking] Local ansible-lint load failure.** A first version of `se_node_run.yml` included the nested run through `{{ playbook_dir }}/../shared/...`, which the linter resolved to a missing file; it is now the relative `../../shared/nested_playbook_run.yml` (fixed before the first push, `scripts/check.sh` green).
**4. [Plan variance] One CI run for both tasks.**

**Total deviations:** 1 blocking fix (before push), 3 plan variances.

## Notes for later plans

- side_effect leaves the stand as it found it (u-none in Default-Squad only, u-a ACTIVE, profile restored by the restore run), so verify and 07-09 need no changes for it. A later stage after verify must restore the stand in the same way.
- A client Xray with the role u-none (port 10812) is started by side_effect; verify starts its own client again (the unit is replaced).
- Only alma10 is evidenced here; rocky10/oracle10 run nightly.

## Known Stubs

None.

## Threat Flags

None. Evidence has booleans, counters and block classes only (secret grep: 0 hits).

## Self-Check: PASSED

Files exist (side_effect.yml, restart_count.yml, se_user.yml, se_node_run.yml, evidence/07-13/run.json and results.json); commits f65df9f and dac4792 are on origin/main or local main and pushed with the docs commit; run 48773025819 succeeded at headSha f65df9f.
