---
phase: 08-yadro-sinhronizatsii-s-ad
plan: 01
subsystem: ad-sync
tags: [python, stdlib, reconcile, panel-api, ldap-fake, config]
requires: []
provides:
  - "files/xvpn_ad_sync package: model, names, config, directory, reconcile, panel, runner"
  - "FakeDirectory and FakePanel POST /api/users for wave-2 plans"
affects: [08-02, 08-03, 08-04, 08-05, 08-06, 08-07]
tech-stack:
  added: []
  patterns: [pure reconcile core, one executor protocol for apply and dry-run, redaction by construction]
key-files:
  created:
    - files/xvpn_ad_sync/__init__.py
    - files/xvpn_ad_sync/model.py
    - files/xvpn_ad_sync/names.py
    - files/xvpn_ad_sync/config.py
    - files/xvpn_ad_sync/directory.py
    - files/xvpn_ad_sync/reconcile.py
    - files/xvpn_ad_sync/panel.py
    - files/xvpn_ad_sync/runner.py
    - tests/unit/fake_ldap.py
    - tests/unit/test_ad_sync_tracer.py
    - tests/unit/test_ad_sync_names.py
    - tests/unit/test_ad_sync_config.py
  modified:
    - tests/unit/fake_panel.py
key-decisions:
  - "Dry-run is the default (apply false); run(dry_run=True) overrides apply true"
  - "Create rule is total: name_invalid and conflict findings, no action"
status: complete
commits: 2
plan_head_before: 25221f161dff99759598e7d6ec27fd1c2433e9aa
plan_head_after: 9502491642ef7b04e6f15ddf508f84e4a12368fe
actuals:
  tokens: 12900
  tasks: 2
  commits: 2
metrics:
  completed: 2026-12-15
---

# Phase 8 Plan 01: AD sync tracer, helpers and config Summary

Stdlib-only Python package `xvpn_ad_sync` where an enabled AD user in a configured VPN group is created in a FakePanel over real HTTP with the `AD_SYNC` tag, the `ad:guid=..;name=..` marker (D-20), the union of VPN and LAN squads and the AD expiry, with dry-run as the default.

## What was built

- Task 1 (tracer, f36075b): all eight package modules, `fake_ldap.py`, FakePanel user creation (`POST /api/users`, tag/description/expireAt/shortUuid/subscriptionUrl fields), 8 tracer tests. `desired_squads` is shared by create and later updates. `PanelUser` has no shortUuid/subscriptionUrl by construction.
- Task 2 (9502491): edge-table tests for names (18) and config (19). Helper and config code from Task 1 already satisfied the tables.

## Verification

- `test_ad_sync_*.py`: 45 tests OK.
- The seven FakePanel consumer modules (lan_squad_members, internal_squad, config_profile, node, client, host, node_secret): 194 tests OK.

## Deviations from Plan

**1. [Rule 1 - Bug in plan test data] Overflow value for account_expires**
- **Found during:** Task 2
- **Issue:** the plan's overflow value 2650467743999999991 is exactly datetime.max (9999-12-31 23:59:59.999999), so it does not overflow and is correctly returned as a datetime.
- **Fix:** the test uses 2650467744000000000 (first tick count past datetime.max), which maps to None through the OverflowError path the plan prescribes.
- **Files modified:** tests/unit/test_ad_sync_names.py
- **Commit:** 9502491

**2. [Environment] Regression command**
- The plan's second verify command (`PYTHONPATH="$PWD/.ansible/collections"`) has no `.ansible` in the worktree. I ran it with `PYTHONPATH=/workspaces/xvpn/.ansible/collections` (symlink to the main checkout, whose plugins are unchanged) and the interpreter of ansible-playbook. FakePanel and the tests came from the worktree.

Task 1 and Task 2 test files were written before Task 1 was committed; the commits were split by file ownership as the plan lists them.

## Known Stubs

None. `ApplyExecutor` raises NotImplementedError for kinds other than `create` by design until plan 08-06.

## Threat Flags

None. The new network surface (Panel client) is covered by T-08-01 (plain http to non-loopback refused, errors built from the response body only).

## Self-Check: PASSED

- Files exist: package modules, fakes, three test files.
- Commits f36075b and 9502491 are in HEAD history.
