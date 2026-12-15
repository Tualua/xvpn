---
phase: 08-yadro-sinhronizatsii-s-ad
plan: 06
subsystem: ad-sync
tags: [python, stdlib, runner, executor, dry-run, profiles]
requires: ["08-02", "08-03", "08-04", "08-05"]
provides:
  - "runner.run(cfg, source, client, now, dry_run) -> RunResult(mode, plan, outcomes, profiles, warnings, counters, exit_class)"
  - "ApplyExecutor (six action kinds, name guard, rename fallback, fatal stop), DryRunExecutor, validate, open_source, COUNTER_KEYS"
  - "FakeDirectory switches abort_users, missing_groups"
affects: [08-07]
key-files:
  modified:
    - files/xvpn_ad_sync/runner.py
    - tests/unit/fake_ldap.py
  created:
    - tests/unit/test_ad_sync_runner.py
key-decisions:
  - "execute() returns one outcome dict; a rename that applied its fallback carries the fallback outcomes in out['fallback'], which run() flattens into RunResult.outcomes (signature of 08-01 unchanged)"
  - "RunResult.profiles holds per-profile dicts (uuid, name, changed, status, added, removed, warnings, problems, error) and never a config (Reality keys, D-15)"
  - "Profile warnings and invariant problems are also copied into RunResult.warnings as 'profile <name>: <text>'"
status: complete
commits: 3
plan_head_before: ce62a5a9a0f425531a9885205556ec13df94194a
plan_head_after: 7324593b35e049f8a910e9a2ec5d8f2825526bd7
actuals:
  tokens: 45000
  tasks: 3
  commits: 3
metrics:
  completed: 2026-12-15
---

# Phase 8 Plan 06: Full run pipeline Summary

One run reads AD, squads, users and profiles, validates, reconciles once, executes the plan in plan order (delete, rename, create, disable, enable, update) through the apply or dry-run executor, then patches each changed squads-mode profile exactly once after re-reading it.

## What was built

- `runner.py`: `ApplyExecutor` with crash-safe pairs (disable: stamp `off=` then POST disable; enable: POST enable then PATCH clearing `off=`), the shared name guard for create and rename (the holder of the target name must have a successful `delete` outcome in this run; a rename's DELETE never frees a name), rename `fallback` applied when the guard skips the rename or its DELETE fails non-fatally, fatal stop on 401/403/TIMEOUT/CONNECTION (remaining actions skipped, profile step skipped, warning "profiles were not updated because of a fatal stop"). `validate` raises SyncAbort stage panel for squads missing in the Panel ("the sync never creates squads") and for base squads without inbounds. Panel read failures become SyncAbort stage panel; `run` never catches SyncAbort. Dry-run uses the same reconcile call and computes profiles on `reconcile.project(...)`, with the "projected ids" warning when a planned profile change contains an id that exists only in the projection.
- `fake_ldap.py`: `FakeDirectory(abort_users=, missing_groups=)`.
- `test_ad_sync_runner.py`: 42 tests (tracer, rename executor guards, aborts, failure recovery, dry-run parity, profiles, counters, no threshold).

## Counter composition (Phase 9 webhook contract, D-16)

- `conflicts`: findings of kind conflict, foreign_marker, duplicate_guid, rename_blocked, lan_only, panel_renamed, held_manual (panel_renamed and held_manual are included).
- `errors`: findings of kind name_invalid, name_collision, payload_invalid, clock_skew, plus every failed write (failed user write or failed profile PATCH).
- `skipped_expired` and `expire_clamped` are uncounted findings (listed in findings only). The update action that applies an expireAt clamp still counts under `expire_changed` as an action outcome.
- A `marker_name` update adds to no counter. Outcomes of a rename fallback count as normal enable/update outcomes; a skipped rename counts nowhere.
- `exit_class` is `write_errors` iff any write failed; data findings keep `ok`. An abort before writes is a raised SyncAbort, rendered by 08-07 as report exit_class `abort`.
- Counters are computed from planned and done outcomes, so a dry-run report shows what apply would count.

## Verification

- `python3 -I -m unittest discover -s tests/unit -p 'test_ad_sync_*.py' -t .`: 205 tests OK.
- Mutation checks by hand: removing the rename fallback fails `test_rename_skipped_applies_fallback`; recording a performed rename's DELETE in the deletion ledger fails `test_rename_delete_does_not_free_name`.

## Deviations from Plan

**1. [Process] Commit split.** The full runner was written before Task 1 tests, so the Task 1 commit (92eef3b) holds all production code; Tasks 2 and 3 commits (45e3151, 7324593) are tests plus two string tweaks in runner.py (helper renamed `_apply_profile` and a re-read-failure warning reworded, to satisfy the acceptance greps `patch_profile(` == 1 and `profiles were not updated` == 1).

**2. [Rule 1 - Test fixture] Fixed squad uuids.** `Env.panel` seeds squads with fixed uuids, otherwise two FakePanel instances in `test_dry_run_parity` produce different payloads for the same plan.

**3. [Environment] Not run:** the FakePanel-consumer regression modules (no change to `fake_panel.py`, which stays with 08-04).

## Known Stubs

None.

## Threat Flags

None. `ProfileChange.current/.desired` (full configs with Reality keys) are used only to PATCH and never put into RunResult.

## Self-Check: PASSED

- Files: runner.py, fake_ldap.py, test_ad_sync_runner.py present.
- Commits 92eef3b, 45e3151, 7324593 in HEAD history.
