---
phase: 08-yadro-sinhronizatsii-s-ad
plan: 05
subsystem: ad-sync
tags: [python, stdlib, lan-rules, xray-profiles]
requires: [08-01]
provides:
  - "files/xvpn_ad_sync/rules.py: load() of the shared lan_rules.py by path"
  - "files/xvpn_ad_sync/profiles.py: ProfileChange, lan_users, desired_profile, profile_changes"
affects: [08-06, 08-07]
key-files:
  created:
    - files/xvpn_ad_sync/rules.py
    - files/xvpn_ad_sync/profiles.py
    - tests/unit/test_ad_sync_profiles.py
key-decisions:
  - "lan_rules.py is loaded by path (package-local copy first, then plugins/module_utils), never vendored under files/"
  - "profile_changes accepts (uuid, name, config) tuples or dicts with uuid/name/config keys; ProfileChange carries configs but 08-07 must not print them"
status: complete
actuals:
  tokens: 9000
  tasks: 2
  commits: 1
plan_head_before: b9a3131d849b76d76d832b876e8c5d35214ccca6
plan_head_after: 5ba1dff
---

# Phase 8 Plan 05: Squads-mode profile computation Summary

Pure computation of desired squads-mode node profiles through the shared `lan_rules` functions, with F5 protection (missing or ambiguous squad keeps the current list with a warning), per-base-tag added/removed, port-group parity, member-ceiling warning, and invariant problems.

## Deviations from Plan

- Both tasks were committed in one commit (5ba1dff): the tracer implementation was complete enough that all 12 tests passed at once, so splitting would have been artificial.
- `profile_changes` input shape was unspecified in the plan; it accepts `(uuid, name, config)` tuples or dicts with `uuid`, `name`, `config`. Plan 08-06 must pass one of these.

## Verification

- `test_ad_sync_profiles`: 12 tests green. `test_lan_rules`: green, `plugins/module_utils/lan_rules.py` unchanged.

## Known Stubs

None.

## Self-Check: PASSED
