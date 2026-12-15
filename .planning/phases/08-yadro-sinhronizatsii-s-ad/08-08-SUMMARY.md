---
phase: 08-yadro-sinhronizatsii-s-ad
plan: 08
subsystem: ad-sync
tags: [security, urllib, redirect, panel-client, gap-closure]
requires: []
provides:
  - "Panel client refuses all HTTP redirects (token never forwarded)"
affects: [files/xvpn_ad_sync/panel.py]
tech-stack:
  added: []
  patterns: ["urllib build_opener with a no-op HTTPRedirectHandler subclass"]
key-files:
  created: []
  modified:
    - files/xvpn_ad_sync/panel.py
    - tests/unit/test_ad_sync_panel.py
    - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-REVIEW-DISPOSITION.md
key-decisions:
  - "Opener built once in PanelClient.__init__; any 3xx is a hard PanelError (no retry, no follow)"
requirements-completed: []
status: complete
commits: 3
plan_head_before: cbbfab3906cd9ea4a1ca2edb24dcea5bba573d39
plan_head_after: 0c6a85a5774874cdc230179b949c46b523628eb2
actuals:
  tokens: 4500
  tasks: 2
  commits: 3
duration: 12 min
completed: 2026-12-15
coverage:
  - deliverable: "Panel client never follows redirects (CR-01 / T-08-20)"
    human_judgment: false
    verification:
      - kind: test
        ref: "tests/unit/test_ad_sync_panel.py#RedirectTest"
        status: pass
---

# Phase 8 Plan 08: Redirect-safe Panel client Summary

`PanelClient` now uses a per-client urllib opener with a `_NoRedirect` handler, so a 3xx from the Panel never reaches the Location target and the Bearer token is never forwarded (CR-01, T-08-20/T-08-50).

## Accomplishments

- `_NoRedirect.redirect_request` returns None; `_once` uses `self._opener.open`; https keeps the `create_default_context(cafile=ca_file)` context via `HTTPSHandler`.
- `RedirectTest`: loopback origin plus sink servers prove zero sink requests for 301/302/303/307/308 across GET/POST/PATCH, one origin request each, no token or Location in the error, and the https opener carries the verified context.
- 08-REVIEW-DISPOSITION.md: CR-01 `fixed`, open count 4.

## Task Commits

1. Task 1 RED: cfdcf93 `test(08-08)` failed as expected (sink received the redirected request).
2. Task 1 GREEN: 409ac82 `fix(08-08)`.
3. Task 2: 0c6a85a `test(08-08)`.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- `scripts/check.sh` once reported one unit error in `tests.unit.test_spike_stream.PortReadyTest.test_ready_after_start` (IndexError, timing). Unrelated to this plan; the module passed 3/3 when rerun in isolation. Flaky pre-existing test, left untouched (out of scope). The ad_sync suite (232 tests) is green.

## Known Stubs

None.

## Self-Check: PASSED
