---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 02
subsystem: node-lan-squads
tags: [ansible, panel-api, lan, squads, tdd, read-only-module]
requires: ["07-01"]
provides:
  - "xvpn.remnawave.remnawave_lan_squad_members: read-only Panel module (squad existence, sorted member ids, username-free summary, warnings, optional report)"
  - "FakePanel seed_user, set_members_count and GET /api/users/stream keyset handler"
affects: [07-03, 07-06, 07-07, phase-08]
tech-stack:
  added: []
  patterns:
    - "keyset pagination with repeated-cursor, missing-cursor and page-count guards"
    - "default result free of usernames; usernames only under return_report"
key-files:
  created:
    - plugins/modules/remnawave_lan_squad_members.py
    - tests/unit/test_lan_squad_members.py
  modified:
    - tests/unit/fake_panel.py
key-decisions:
  - "Cursor query key of users/stream is 'cursor' (GetUsersStreamCommand.RequestQuerySchema at tag 3.4.11), pinned as USERS_STREAM_CURSOR_PARAM"
  - "Ansible turns the reserved warnings result key into WarningSummary events; tests read texts through a helper, the module still returns plain strings"
requirements-completed: [LSQ-01, LSQ-02, LSQ-03, LSQ-06, LSQ-08]
duration: 25 min
completed: 2026-12-10
status: complete
commits: 2
plan_head_before: 1a7bda2aa801dccc532079f91dc87d60f6811d4e
plan_head_after: 73cfc2203115aba58cdb1d0c9439a652c53ecdd0
actuals:
  tokens: 14000
  tasks: 2
  commits: 2
coverage:
  - deliverable: "Read-only module: squad existence, sorted ids, check mode, GET only"
    verification:
      - {kind: test, ref: "tests/unit/test_lan_squad_members.py#test_tracer_one_squad", status: pass}
      - {kind: test, ref: "tests/unit/test_lan_squad_members.py#test_only_get_requests", status: pass}
      - {kind: test, ref: "tests/unit/test_lan_squad_members.py#test_missing_squad_fails", status: pass}
    human_judgment: false
  - deliverable: "Pagination guards, contract checks and the warning kinds"
    verification:
      - {kind: test, ref: "tests/unit/test_lan_squad_members.py#test_pagination", status: pass}
      - {kind: test, ref: "tests/unit/test_lan_squad_members.py#test_repeated_cursor_fails", status: pass}
      - {kind: test, ref: "tests/unit/test_lan_squad_members.py#test_warning_ceiling", status: pass}
    human_judgment: false
  - deliverable: "Username-free summary and the report variant"
    verification:
      - {kind: test, ref: "tests/unit/test_lan_squad_members.py#test_summary_has_no_usernames", status: pass}
      - {kind: test, ref: "tests/unit/test_lan_squad_members.py#test_report_variant", status: pass}
    human_judgment: false
---

# Phase 7 Plan 02: LAN squad members module Summary

Read-only `remnawave_lan_squad_members` module that fails on a missing squad, reads all users via keyset-paginated `users/stream` (size 1000, guarded) and returns `lan_rules`-sorted id lists, a username-free summary, six warning kinds and an optional per-user report; 16 unit tests against an extended FakePanel.

## Accomplishments

- Tracer: one declared squad resolved in the fake Panel and returned as `["9", "10"]` (DISABLED member included), normal and check mode, GET only.
- Missing squads fail with `xvpn_lan_squads: squad 'x' does not exist in the Panel ... (the role never creates LAN squads)`.
- Pagination: repeated cursor, `hasMore` without cursor, more than 200000 users fail with a `users/stream` contract message; duplicate ids counted once; non-numeric id or missing `activeInternalSquads` fail.
- Warnings: empty squad, all squads empty ("LAN is reachable by nobody on node X", no failure), members without node access, overlapping subnets, ceiling of 1000, `membersCount` mismatch (only when the Panel returns it).
- Default result carries no usernames; `return_report` adds `report` with `node_access` (orphan case covered).

## Task Commits

1. Task 1 (tracer): `05592d9` module, FakePanel users support, tracer tests
2. Task 2: `73cfc22` behavior tests for guards, warnings, summary and report

## Deviations from Plan

**1. [Rule 3 - Process] Module written complete in the Task 1 commit**
- **Found during:** Task 1
- **Issue:** the full module was authored before the Task 2 tests, so Task 2 has no separate RED commit; its tests were written afterwards and all 11 new behaviors pass.
- **Impact:** commit granularity only; the five warning tests initially failed on the test side (see 2).

**2. [Rule 1 - Bug in test] Ansible rewrites the `warnings` result key**
- **Found during:** Task 2 test run
- **Issue:** the module result `warnings` list comes back as `WarningSummary` events once `module.warn` is also used, so string matching failed.
- **Fix:** `texts(res)` helper in the test file; the module returns plain strings and calls `module.warn` as planned.
- **Commit:** 73cfc22

**Total deviations:** 2 (process, test helper). **Impact:** none on behavior.

## Known Stubs

None.

## Threat Flags

None. T-07-05..T-07-08 implemented (shared token spec, username-free default, pagination guards, missing squad fails).

## Notes

- Live confirmation of the cursor key and of `info.membersCount` is the job of the 07-07 contract probe.
- `bash scripts/check.sh` result is recorded in the final report of the executor run.

## Next Phase Readiness

Ready for 07-03 and 07-06 (node playbook consumes the module).

## Self-Check: PASSED

- Files exist: remnawave_lan_squad_members.py, test_lan_squad_members.py, fake_panel.py changes.
- Commits 05592d9 and 73cfc22 are in HEAD; 107 tests of the module, internal_squad and config_profile suites green after fixing the test helper (16 module tests OK); DOCUMENTATION declares the four options.
