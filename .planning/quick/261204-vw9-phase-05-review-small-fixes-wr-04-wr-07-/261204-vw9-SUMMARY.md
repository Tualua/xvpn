---
phase: quick-261204-vw9
plan: 01
status: complete
requirements: [WR-04, WR-07, IN-01, IN-02, IN-03, IN-05]
commits: 3
plan_head_before: 09cb4f3
plan_head_after: af2e9a9
---

# Quick 261204-vw9: Phase 05 review small fixes Summary

Shared webhook URL validation (refuses quotes, backslashes, anchored example host), 0700 restore directory with a VM assertion, archive encryption warning in en/ru docs, and a consistent example inventory vault layout.

## Commits

- 557eac7 fix(notify): share webhook URL validation, refuse quotes and backslashes (WR-07, IN-02)
- e83bada fix(backup,docs): 0700 restore dir, archive encryption warning, example vault layout (WR-04, IN-01, IN-03, IN-05)
- af2e9a9 docs(05): mark review batch fixed (disposition: 6 fixed, IN-04 deferred, open 1 = WR-01)

## CI (fix sha e83bada)

- gate 47445041590 success; lint 47445041431 success; selfsteal 47445041408 success
- molecule-container 47445041395 success
- molecule-vm 47445052305 success (dispatch)
- molecule-node-vm 47445059637 success after rerun of the failed job

## Deviations

- Galaxy cache corruption (flake) failed `node-vm (oracle10)` in "Link collection and install deps"; fixed with `gh run rerun --failed`.
- The regex proof (8 inputs) ran as a scratch playbook before editing verify.yml; all passed.

## Self-Check: PASSED

- Files: roles/notify/tasks/validate_webhook_url.yml, examples/inventory/group_vars/all/main.yml present; group_vars/all.yml removed.
- Commits 557eac7, e83bada, af2e9a9 are on origin/main.
- scripts/check.sh exit 0 before each push.
