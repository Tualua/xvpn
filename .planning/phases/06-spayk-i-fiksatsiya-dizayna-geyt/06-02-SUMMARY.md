---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 02
subsystem: testing
tags: [molecule, remnawave, spike, panel-api, unittest]
status: complete

requires:
  - phase: 06-spayk-i-fiksatsiya-dizayna-geyt
    provides: plan 01 tracer (spike-v11 scenario, c1 part, helper subset)
provides:
  - complete stdlib Panel API helper (call, login, create-users with timing and 429 budget, get-profile, patch-profile)
  - unit tests for the Panel helper and the access-log parser (23 tests, run by scripts/check.sh)
  - c1 DSGN-01 consequences: re-created username gets a new numeric id; rename attempt recorded
affects: [06-03, 06-04, 06-05, 06-06, 06-07, 06-08, 06-09, 06-10, 06-11]

actuals:
  tokens: 14500
  tasks: 2
  commits: 7
plan_head_before: 32a6ce0c89443ce871a66faca8273f52d96dc2da
plan_head_after: c562b2cf73efc9a9c7f6e530b937833afd1da83d

tech-stack:
  added: []
  patterns:
    - "helper requests send Content-Type only with a body (Fastify refuses a bodiless request with that header)"
    - "users of backend 3.4.11 are addressed by numeric id (DELETE /api/users/{id}, PATCH {id|username}), they have no uuid"

key-files:
  created:
    - tests/unit/test_spike_panel.py
    - tests/unit/test_spike_accesslog.py
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/02-c1/run.json
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/02-c1/spike-v11-results-48126850000-1/panel/c1.json
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/02-c1/spike-v11-results-48126850000-1/panel/c1-access.log
  modified:
    - extensions/molecule/shared/files/xvpn_spike_panel.py
    - extensions/molecule/spike-v11/tasks/c1.yml

key-decisions:
  - "Client key stays id (plan 01 result reconfirmed on run 48126850000); no c1_decision line needed"
  - "recreated_username_new_id is true (old id 2, new id 3): the c1-recreate-same-id stop item does not fire, no c1_recreate_decision line"
  - "Rename: PATCH /api/users with id + username answers HTTP 200 but the username stays unchanged (username is a selector, not a field to change); recorded as design input"

patterns-established:
  - "create-users timing JSON: requested, created, failed, seconds_total, http_429, retries, http_other_errors, budget_exhausted, first_error_status, first_id, last_id"
  - "patch-profile body_bytes is the byte length of the compact body actually sent"

requirements-completed: [DSGN-01]

coverage:
  - id: D1
    description: "Complete Panel helper plus unit tests of both helpers"
    requirement: DSGN-01
    verification:
      - kind: unit
        ref: "python3 -m unittest tests.unit.test_spike_panel tests.unit.test_spike_accesslog: 23 tests OK; lint workflow green on b79bf90"
        status: pass
  - id: D2
    description: "c1 records re-created username id and rename consequences before the hard asserts"
    requirement: DSGN-01
    verification:
      - kind: integration
        ref: "gh run 48126850000 (parts=c1) success; evidence/02-c1 c1.json: passed, recreated_username_new_id true, rename_http_status 200"
        status: pass
---

# Phase 6 Plan 02: Panel helper, helper tests and c1 consequences Summary

**Complete stdlib Panel helper (login, bounded 429 retry with a time budget, get/patch-profile with timing), 23 unit tests, and live c1 evidence: a re-created username gets a new numeric id and a username rename through PATCH /api/users is not possible.**

## Accomplishments

- `xvpn_spike_panel.py`: `login` (password and token only through files, no client-type header), `create-users` with bounded backoff, `Retry-After` honoured and cut to the overall budget, timing JSON; `get-profile`; `patch-profile` (compact body, `body_bytes`); `call --header-browser --status-only`.
- Unit tests for both helpers use an in-test HTTP server and a TAI64N-labelled access-log line.
- c1 live run (https://github.com/Tualua/xvpn/actions/runs/48126850000, head cde9475, backend 3.4.11, node 3.4.6): `email_key = id`, `recreated_username_new_id = true` (2 -> 3), `rename_http_status = 200`, username unchanged after rename.

## c1 routing

Key `id`, no stop. `recreated_username_new_id` is true, so the stop item `c1-recreate-same-id` does not fire and no `c1_recreate_decision:` line is written. Plan 10 treats the missing line as "not needed" only because plan 09/10 will see `true` in c1.json.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Users have no `uuid` in backend 3.4.11**
- **Found during:** Task 2 (first live runs failed in "delete the user")
- **Issue:** the plan addressed the user by uuid; the 3.4.11 user schema has only the numeric `id`; DELETE takes `:userId`, PATCH takes `id` or `username`.
- **Fix:** c1 uses the numeric id for DELETE, rename and read-back. Plans 04-08 must not expect a user `uuid` from `create-users` (the allowlist still lists it, it is simply absent).
- **Commit:** c90be2f

**2. [Rule 1 - Bug] Delete answers HTTP 204, not 200**
- **Fix:** accepted 200 and 204 in the recorded assert condition and the harness check. **Commit:** cde9475

**3. [Rule 2 - Hardening] No `Content-Type` on bodiless requests**
- **Fix:** the helper sets the header only when a body is sent (Fastify refuses an empty body with a JSON content type). **Commit:** bfaf16a

**4. [Rule 3 - Diagnostics] delete task result shown, helper error kept as note**
- The delete task has no `no_log` (no credentials in it) and a failed helper run is kept as a note in c1.json. **Commits:** bfaf16a, e83818f

**Total deviations:** 4 (2 bugs, 1 hardening, 1 diagnostics). **Impact:** four extra live runs (about 25 minutes each) before the green one; no scope change.

## Known Stubs

None.

## Threat Flags

None. Evidence grep for `vlessUuid|accessToken|Bearer ` reports 0 in every file.

## Self-Check: PASSED

- Files FOUND: helper, both test modules, c1.yml, evidence run.json, c1.json, c1-access.log.
- Commits cacfb6f, b79bf90, bfaf16a, e83818f, c90be2f, cde9475, c562b2c are ancestors of HEAD.
- Verify: unit tests OK (23); ansible-lint production profile passes on c1.yml; c1 jq gate prints true; lint workflow green on b79bf90.
