---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 11
subsystem: testing
tags: [ansible, xray, remnawave, spike, load, molecule]
status: complete

requires:
  - phase: 06-spayk-i-fiksatsiya-dizayna-geyt
    provides: plan 02 create-users/patch-profile, plan 03 build_profile.yml, plan 05 c7_step.yml and xvpn_spike_stream.py sweep
provides:
  - tasks/c7load.yml and tasks/c7load_syn.yml (1k real-user load, 5k/20k synthetic sizes, D-13 body-limit probe)
  - evidence/11-c7load: calibration run 48223727474 (100 users) and full run 48225380964 (1000 users)
affects: [06-09, 06-10, 07]

requirements-completed: []
requirements-partial: [DSGN-03]

actuals:
  tokens: 40000
  tasks: 2
  commits: 3
plan_head_before: 801c6bc7abc288b5ff6b82d2bc9ccdce93a6806f
plan_head_after: 7fee806

key-files:
  created:
    - extensions/molecule/spike-v11/tasks/c7load.yml
    - extensions/molecule/spike-v11/tasks/c7load_syn.yml
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/11-c7load/
  modified:
    - extensions/molecule/shared/files/xvpn_spike_panel.py

key-decisions:
  - "D-11 ceiling 1000 is measured: 1000 of 1000 users created and all 1000 reached the LAN through Panel, node, Xray (first pass, no retry)"

patterns-established:
  - "created-count gate before any sweep; all-connected compared to the requested count"

coverage:
  - id: D1
    description: "1000 real users created and all connected through the whole chain"
    requirement: DSGN-03
    verification:
      - kind: integration
        ref: "run 48225380964 c7load.json status passed, load_1000_created_all/patch_accepted/all_connected true, sweep_ok 1000"
        status: pass
  - id: D2
    description: "5k and 20k synthetic PATCH size, time, restart, member A still served"
    requirement: DSGN-03
    verification:
      - kind: integration
        ref: "c7load.json synthetic_5000 / synthetic_20000, after_synthetic_*_member_a_ok true"
        status: pass
---

# Phase 6 Plan 11: C7 load half Summary

**All 1000 real users were created through the Panel API and every one reached the LAN host through Panel -> node -> Xray (1000/1000 on the first sweep pass). 20000 synthetic entries PATCH fine (228 KB, accepted); the Panel body limit is a literal 100mb with no env setting.**

## Result (run 48225380964, parts c1,c7load, headSha 02018b3)

- Create: requested 1000, created 1000, failed 0, http_429 0, retries 0, 8.46 s. No Panel throttling at this rate.
- 1k PATCH: accepted (200), 8437 bytes, 0.023 s; node restart logged, port gap 100 ms, log to ready 0.157 s.
- Client Xray with 1001 roles: RSS 48.7 MB, 1006 fds (limit 65536), 1000 listening ports. Chain wait for the last user 0.57 s.
- Sweep: 1000 ok, 10 batches of 100, 16 concurrent, 141.6 s, no retry needed (ok_first_pass 1000).
- 5000 synthetic (lan-b 6000 entries): body 63 437 B, PATCH 0.055 s, restart log to ready 0.117 s, member A back in 0.54 s.
- 20000 synthetic (lan-b 21000 entries): body 228 437 B, PATCH 0.090 s, restart log to ready 0.153 s, port gap 100 ms, member A back in 0.53 s.
- D-13 probe: `ran: true`; backend is an rspack bundle (`/opt/app/dist/app.js`); `json({limit:"100mb"})` global, 64 KiB on the auth path, 0 on the subscription path; no env setting (`env_setting_found: false`). 228 KB is far below 100 MB, so no stop item and `ceiling-1000-unverified` does not fire.
- Calibration (100 users, run 48223727474): create 0.909 s total, x10 = 9 s, far below 1200 s, so the create budget default stays 1500 s (rule not triggered).

## Task Commits

1. Task 1: `2ba6391` feat(06-11): c7load part with created-count gate, 1k sweep and synthetic sizes
2. Fix: `02018b3` fix(06-11): body limit probe reads the rspack bundle fragments
3. Task 2: `7fee806` docs(06-11): spike evidence c7load run 48225380964

## Deviations from Plan

**1. [Rule 3 - Blocking] Extra helper file `tasks/c7load_syn.yml`**
- One include per synthetic size (a loop over a block is not possible in Ansible); also holds the rescue so a failed size is recorded.

**2. [Rule 1 - Bug] D-13 probe found no file on the first calibration**
- **Issue:** upstream bundles `http-pipeline.ts` with rspack into `dist/*.js`; no `http-pipeline*.js` exists, probe recorded `limit_source_file: null`.
- **Fix:** probe now finds the bundle holding the `json({limit})` call and reads only those call fragments (still never the environment). Calibration re-run, then the full run. Commit `02018b3`.

**3. [Rule 2] Panel helper (`xvpn_spike_panel.py`)**
- `patch-profile` timing now carries `error_code` (short code of a refused PATCH, never the body) and the PATCH uses a 300 s request timeout instead of 30 s so 20k entries cannot fail on the client side. 62 spike unit tests pass.

**4.** Step 6 stops the client (as plan 05 c7 does) instead of restarting a member-A-only client; the stored profile is restored.

No auth gates, no stop-point reached.

## Items for plans 09/10 (data)

- `load-1k`: not needed, all three booleans true. `ceiling-1000-unverified`: not needed, ceiling proven (load_1000_all_connected true).
- `synthetic-after-restart`: not needed, member A is served after 5k and 20k restarts.
- Restart at 21000 list entries is still about 0.15 s; the tear measured in plan 05 (1.6 s at 3 users) was not re-measured at scale.

## Known Stubs

None.

## Threat Flags

None. `grep -rEc 'vlessUuid|accessToken|Bearer '` on evidence/11-c7load is 0 for every file. No packages installed (T-06-SC-11).

## Self-Check: PASSED

- Files FOUND: c7load.yml, c7load_syn.yml, evidence/11-c7load/run.json.
- Commits 2ba6391, 02018b3, 7fee806 are ancestors of HEAD; lint run on 2ba6391 success; check.sh OK; verify jq programs of task 2 exit 0.
