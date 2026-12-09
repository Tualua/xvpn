---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 07
subsystem: testing
tags: [ansible, remnawave, api-tokens, scopes, spike, molecule]
status: complete

requires:
  - phase: 06-spayk-i-fiksatsiya-dizayna-geyt
    provides: plan 02 xvpn_spike_panel.py helper (login, call), plan 01 part dispatcher
provides:
  - tasks/c10.yml and tasks/c10_call.yml: scope catalog, minimal sync token, scoped replay with two negatives, users-list shape, description/tag checks
  - evidence/07-c10: c10.json, c10-scopes.json (resource and scope strings only), run.json
affects: [06-09, 06-10, 08, 09]

c10_outcome: passed
c10_decision: none (no stop-point reached)
c10_token_decision: none (token not refused)

actuals:
  tokens: 30000
  tasks: 3
  commits: 2
plan_head_before: 84ef5a0ce6088a2ec142737d021cf9824f23c146
plan_head_after: fec35833f4f14af369b911100ea305741dbc2896

key-files:
  created:
    - extensions/molecule/spike-v11/tasks/c10.yml
    - extensions/molecule/spike-v11/tasks/c10_call.yml
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/07-c10/
  modified: []

key-decisions:
  - "Sync scope set users:*, internal-squads:read, config-profiles:read, config-profiles:write is sufficient on Panel 3.4.11 (no system:read, no widening)"

requirements-completed: []

coverage:
  - id: D1
    description: "every sync scope string listed in GET /api/tokens/scopes (63 strings), token created with the unchanged set"
    requirement: DSGN-04
    verification:
      - kind: integration
        ref: "run 48208344745 (parts c10), c10.json status passed, scope_*_listed all true, sync_token_created true"
        status: pass
  - id: D2
    description: "eleven scoped calls 2xx, GET /api/nodes and POST /api/tokens 403 with the scoped token"
    requirement: DSGN-04
    verification:
      - kind: integration
        ref: "c10.json scoped_*_ok all true, scoped_nodes_forbidden and scoped_tokens_forbidden true; jq gate of task 2 exit 0"
        status: pass
---

# Phase 6 Plan 07: C10 token scopes Summary

**The sync token with exactly `users:*`, `internal-squads:read`, `config-profiles:read`, `config-profiles:write` performs every call of the AD sync on Panel 3.4.11 and is refused (403) on `GET /api/nodes` and `POST /api/tokens`; all asserts were green on the first live run (48208344745).**

## Result (run 48208344745, parts c10, headSha 9a568ed)

- Catalog: `GET /api/tokens/scopes` lists 63 strings (21 resources x `*`, `read`, `write`); format `resource:*`, `resource:read`, `resource:write`. All four expected strings are present (`scope_*_listed` true).
- Token: created with the unchanged set (HTTP 201, run-unique name `xvpn-spike-sync-{epoch}`). Token answer carries `response.token`.
- Replay with the scoped token, all 2xx: users create, PATCH (selector `id`), by-username, disable, enable, delete (`/api/users/{id}`, numeric id), internal-squads list, config-profiles list, get, PATCH with the unchanged stored profile.
- Negatives: `/api/nodes` 403, `POST /api/tokens` 403.
- Users-list shape for Phase 8: both `GET /api/users?start=0&size=1` (keys `total`, `users`) and `GET /api/users/stream?size=1` (keys `hasMore`, `nextCursor`, `users`) answer 200 with the scoped token (`users_list_endpoint: both`).
- `GET /api/system/metadata` with the scoped token: 403 (`system_metadata_status`). Phase 8 needs `system:read` if its client wants to check the Panel version.
- Description/tag: `ad:guid=<36>;off=<ISO>` and a 2000-character description survive create, PATCH and GET unchanged; tag `AD_SYNC` accepted. No D-07 fallback needed.

No stop-point fired: `c10-undecided` (no absent string) and `c10-token-refused` (token works, both negatives 403) are not reached. Task 3: no stop-point fired: every expected scope string listed and the sync token works. No file changed.

## Task Commits

1. Task 1: `9a568ed` feat(06-07): c10 part, scope catalog, scoped sync token replay and description checks
2. Task 2: `fec3583` docs(06-07): spike evidence c10 run 48208344745
3. Task 3: no-op (no stop-point)

## Deviations from Plan

**1. [Rule 3 - Blocking] Shared call helper as a second file**
- **Issue:** the replay needs about twenty helper calls with the same status/body bookkeeping; inline repetition in one file was unreadable.
- **Fix:** `tasks/c10_call.yml` (admin JWT with the browser client-type header or the scoped token; answers stay in `private/`). Verified locally against a mock Panel before the live run.
- **Files modified:** extensions/molecule/spike-v11/tasks/c10_call.yml
- **Commit:** 9a568ed

Otherwise the plan was executed as written.

## Known Stubs

None.

## Threat Flags

None. Admin JWT, admin password and the sync token live only under `/var/lib/xvpn-spike/private` (0600, `no_log`); `grep -E 'accessToken|Bearer |adminpass|vlessUuid'` on `evidence/07-c10` is 0.

## DSGN-04

The token half (C10) is answered. DSGN-04 is NOT marked complete here: the Samba half (plan 08, filter 1941 returned false) is decided by plan 10.

## Self-Check: PASSED
