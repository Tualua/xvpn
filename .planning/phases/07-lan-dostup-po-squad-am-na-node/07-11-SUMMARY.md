---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 11
subsystem: e2e-squads-vm
tags: [molecule, vagrant, selinux, squads, negatives, idempotence, report, ci]
requires: ["07-07"]
provides:
  - "squads-vm cells: negative__* (5), idempotence_no_restart, report_check_mode, report_no_usernames_in_stdout, report_no_usernames_in_any_stdout, report_default_dir"
  - "evidence/07-11 (green run 48732448920)"
affects: [07-08, 07-12, 07-13]
key-files:
  created:
    - extensions/molecule/squads-vm/tasks/negative.yml
    - extensions/molecule/squads-vm/tasks/scan_usernames.yml
    - extensions/molecule/squads-vm/tasks/restart_probe.yml
  modified:
    - extensions/molecule/squads-vm/converge.yml
    - extensions/molecule/squads-vm/verify.yml
    - extensions/molecule/squads-vm/load_vars.yml
    - extensions/molecule/squads-vm/vars/squads.yml
    - roles/node/tasks/lan_squads.yml
decisions:
  - "Restart evidence is read from the node container (count of the c7 restart line in podman logs plus StartedAt), stored write-once as JSON in restart-count-converge; the cell requires both to be equal"
  - "The nested --check run uses --tags always (first play only); load_vars plays carry the tag always"
  - "Fixture usernames are scanned as whole tokens; the squads vars load is no_log so the harness user list is not printed"
status: complete
commits: 4
plan_head_before: e76133e7fbfc147906b2ff7a99c32d0dc48e49ad
plan_head_after: 35186553c5ac0f7b870ee2af8cbec2d535be7a08
actuals:
  tokens: 30000
  tasks: 2
  commits: 4
completed: 2026-12-11
---

# Phase 7 Plan 11: Negatives, idempotence without restart, check-mode report Summary

**Status: COMPLETE.** squads-vm is green on enforcing AlmaLinux 10: run 48732448920 at headSha 9e564cfe7a62af978e952861682782942217edcd (attempt 1, success). Evidence: `evidence/07-11/run.json` and `results.json`. The SUMMARY commit follows the four counted commits.

All cells true in the evidence: `negative__both-modes`, `negative__register-off`, `negative__missing-squad`, `negative__own-only`, `negative__public`, `idempotence_no_restart`, `report_check_mode`, `report_no_usernames_in_stdout`, `report_no_usernames_in_any_stdout` (7 scanned, 7 clean), `report_default_dir`, plus the 07-07 cells `u-a__lan-a`, `u-none__lan-a`.

## What was built

- `tasks/negative.yml`: five nested runs of `node_run.yml` (one include per case, looped from `converge.yml` between the fixtures and the node plays). Per case: rc != 0, failure in play "Node LAN squads check (read-only)", expected message, zero changed tasks, no Panel read for register-off, rw-node user and /home/rw-edge absent on the first converge, whole-token username scan of the nested stdout. Booleans are written write-once to `neg-<id>.json` (stays ok in the idempotence stage); verify asserts last.
- `converge.yml`: write-once restart baseline after the first node run (`copy` with `force: false`).
- `verify.yml`: reads the baseline first (before any traffic), records the idempotence cell; nested `--check --tags always` run with a controller temp report dir; default report dir cell (`$HOME/.cache/xvpn/lan-report`, 0700 dir, 0600 file, `git rev-parse --show-toplevel` search finds no `xvpn-lan-report`); a `-vvv` default-callback normal run; the all-stdout cell with `details` counts 7/7.
- Helpers: `tasks/scan_usernames.yml`, `tasks/restart_probe.yml`, `xvpn_squads_user_token_regexes` in `vars/squads.yml`.

## CI runs

| Run | headSha | Result | Cause |
|-----|---------|--------|-------|
| 48725993736 | 520089e | red at verify (converge and idempotence green) | the negative cases were all skipped: the `when` of the enclosing dispatcher block was evaluated per loop item with the loop variable defined |
| 48729034613 | f3e52f6 | red at verify (converge and idempotence green) | product bug below (no report written); nested --check run had no vars (`--tags always` skipped load_vars); the vars-load task result printed the fixture user list |
| 48732448920 | 9e564cf | GREEN | fixes below |

## Deviations from Plan

**1. [Rule 1 - Bug] Squads membership block skipped after its first fact** (`roles/node/tasks/lan_squads.yml`, 07-06 file). The block condition `xvpn_node_lan_squad_users is not defined` is evaluated for every task of the block, so after "keep the users of the squads" set the fact, the summary, warnings output, report directory, report file and "LAN access report:" lines were all skipped on the real stack. A marker fact `xvpn_node_lan_squads_read_done` set by the last task now closes the block. Commit 9e564cf.

**2. [Rule 3 - Blocking] Harness**: loop of the cases moved to `converge.yml` (520089e/f3e52f6); `load_vars.yml` plays carry `tags: [always]`; the squads vars load is `no_log` because its result printed the fixture usernames at -vvv and with the JSON callback (9e564cf).

**3. Plan variance (documented)**: the nested check run uses `--tags always`, so only the first play (read-only squads check and report) runs in check mode; the later roles are not check-mode material. The restart evidence is the container log restart-line count plus the container StartedAt (the c7 spike pattern) instead of start lines of `/var/log/xray/current`. A helper file for the per-case run was avoided by looping the includes from converge. The code of Task 1 and Task 2 was pushed together (one CI run proves both; verify reads the records of converge).

## Notes for later plans

- The baseline restart count is 0 and unchanged (`details.idempotence_no_restart` baseline 0, final 0, `started_at_same` true), so the no-restart proof rests on the unchanged container StartedAt as much as on the line count.
- Only alma10 is evidenced; rocky10/oracle10 run nightly.
- Requirements LSQ-01, LSQ-05, LSQ-06, LSQ-08 are listed by this plan; sibling plans still without SUMMARY share them, so they are not marked complete here.

## Known Stubs

None.

## Threat Flags

None. The evidence contains booleans, counts and key names only (secret grep: 0 hits).

## Self-Check: PASSED

Files exist (negative.yml, scan_usernames.yml, restart_probe.yml, evidence/07-11/run.json and results.json); commits 520089e, f3e52f6, 9e564cf, 3518655 are on the branch; run 48732448920 success at the pushed headSha of the code.
