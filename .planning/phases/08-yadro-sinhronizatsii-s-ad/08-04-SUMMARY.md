---
phase: 08-yadro-sinhronizatsii-s-ad
plan: 04
subsystem: ad-sync
tags: [panel-client, fake-panel, urllib, strict-parsing]
requires: [08-01]
provides:
  - "PanelClient: update_user, disable_user, enable_user, delete_user, read_profiles, patch_profile, GET-only retry, strict parsers"
  - "FakePanel with 3.4.11 user semantics (F1-F4), fail_on, retry_status, tag filter"
affects: [08-06]
key-files:
  modified:
    - files/xvpn_ad_sync/panel.py
    - tests/unit/fake_panel.py
    - tests/unit/test_ad_sync_panel.py
decisions:
  - "Errors are built from errorCode/message only (message cut to 300 chars), raised with `from None`; the CONNECTION/TIMEOUT text carries method and path, not headers"
  - "Strict parsing also covers read_squads (inbounds must be a list) and the users/stream envelope"
status: complete
actuals:
  tokens: 30000
  tasks: 2
  commits: 2
plan_head_before: b9a3131d849b76d76d832b876e8c5d35214ccca6
plan_head_after: a5c7ba252aef0b19fbdf59ba12dbe21538f4cc63
---

# Phase 08 Plan 04: Panel client and 3.4.11-faithful FakePanel Summary

Stdlib Panel client with the whole user lifecycle through id-addressed PATCH and action endpoints, strict contract parsing, GET-only retry and leak-free errors, tested against a FakePanel that reproduces the 3.4.11 status quirks (F1-F4).

## Tasks

| Task | Commit | Result |
| ---- | ------ | ------ |
| 1 tracer | 9ec8cac | create/patch/disable/enable/delete lifecycle, no-op actions refused client-side and rejected by the fake |
| 2 | a5c7ba2 | strict parsers, retry, pagination and page cap, profiles, hooks, leak canaries (20 tests total) |

Note: the Task 1 commit already carried the Task 2 production code in panel.py (retry, parsers, profiles); Task 2 added its tests.

## Verification

- `test_ad_sync_panel`: 20 tests OK.
- Existing FakePanel consumers (7 modules, 194 tests): OK.
- All `test_ad_sync_*`: 65 tests OK.

## Deviations from Plan

- Added tests beyond the fixed list: `test_get_retry_after_header`, `test_update_fields_and_ids_validated`. Added `exc.close()` on HTTPError to avoid a ResourceWarning (Rule 1).

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Files and commits 9ec8cac, a5c7ba2 exist.
