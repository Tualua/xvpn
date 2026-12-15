---
phase: 08-yadro-sinhronizatsii-s-ad
plan: 03
subsystem: ad-sync
tags: [python, stdlib, reconcile, lifecycle, rename, property-test]
requires: ["08-01"]
provides:
  - "reconcile(ad, panel, now, cfg) -> Plan: ownership, D-05 freeze, lifecycle, rename with fallback, POST gate, squads, expireAt, Decisions"
  - "post_payload_problems, managed_squads, desired_squads, project, _rename_decision, CLAMP, KIND_ORDER"
affects: [08-06, 08-07]
tech-stack:
  added: []
  patterns: [pure core, one helper for held path and rename fallback, seeded stdlib property test]
key-files:
  created:
    - tests/unit/test_ad_sync_reconcile.py
  modified:
    - files/xvpn_ad_sync/reconcile.py
    - files/xvpn_ad_sync/model.py
key-decisions:
  - "Held path and rename fallback come from one helper (_held_guid_actions), so they cannot diverge"
  - "A name is free only if unheld or held by a record deleted by term_expired in the same plan; a rename never frees a name"
status: complete
commits: 3
plan_head_before: b9a3131d849b76d76d832b876e8c5d35214ccca6
plan_head_after: b3ad263b52aa0e5995312dc39e743a647f5a7f26
actuals:
  tokens: 21000
  tasks: 3
  commits: 3
metrics:
  completed: 2026-12-15
---

# Phase 8 Plan 03: Pure reconcile core Summary

The full `reconcile` function (ownership, D-05 freeze, leaver/return/term delete, D-20 marker-name rename with fallback, POST gate, exact squads, expireAt clamp, Decisions) with 55 scenario tests and a seeded 200-case property test, all stdlib.

## What was built

- `reconcile.py`: all rules in one pure function. `_rename_decision` carries the truth table in its docstring. `project()` applies a plan to a PanelState and ignores `fallback`. `post_payload_problems` is the POST gate for every create and rename.
- `model.py`: only `Decision.panel_username = None` added.
- `test_ad_sync_reconcile.py`: 55 tests; names follow the plan's fixed list (plus `test_decisions_conflict_holder`).

## Verification

- `test_ad_sync_reconcile.py`: 55 tests OK (about 1 s, property test included).
- All `test_ad_sync_*.py` of the worktree (tracer, names, config, reconcile): 100 tests OK.
- Mutation spot checks run by hand: adding a renamed record to `freed` fails `test_rename_does_not_free_name_for_create`; disabling the POST gate fails `test_post_gate`, `test_gate_failed_rename_still_enables` and `test_property_invariants`.
- The property generator reaches create, delete, disable, enable, update and rename actions and every finding kind (checked by counting over the 200 seeds).

## Deviations from Plan

**1. [Rule 1 - Plan inconsistency] Property invariant (b)**
- The plan says every round after the first holds only rename actions. A create that was blocked by a record being renamed (`test_rename_does_not_free_name_for_create`) is legitimately emitted in the next round, once the old name is free.
- Fix: rounds after the first may hold rename and create actions; the fixpoint bound stays len(users) + 2 rounds (the plan says + 1; the extra round covers a create that follows the last rename).

**2. [Rule 1 - Plan inconsistency] Control in test_frozen_expired_term_no_delete**
- A present user with a valid name and an expired term returns (enable or rename), it is not deleted. The control therefore uses the same record with the guid not present (left the groups): it gets the term_expired delete, which shows the freeze, not the term rule, is what stops the delete.

**3. [Process] Commit split**
- The full implementation was written before Task 1 tests, so the first commit holds the whole `reconcile.py` and the Task 1 tests; the commits for Tasks 2 and 3 are tests only. No code changed after Task 1 apart from none (tests passed on first run for Tasks 2 and 3).

**4. [Environment] `tests.unit` regression** ran from the worktree with only the four ad_sync test files (no FakePanel consumers changed by this plan).

## Known Stubs

None.

## Threat Flags

None. The change adds no I/O.

## Self-Check: PASSED

- Files exist: reconcile.py, model.py, test_ad_sync_reconcile.py.
- Commits eaf20f6, 0ec853f and b3ad263 are in HEAD history.
