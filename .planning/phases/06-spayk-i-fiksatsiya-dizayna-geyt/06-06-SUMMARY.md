---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 06
subsystem: testing
tags: [ansible, xray, remnawave, spike, disable, live-session, net-admin, molecule]
status: complete

requires:
  - phase: 06-spayk-i-fiksatsiya-dizayna-geyt
    provides: plan 05 xvpn_spike_stream.py meter and the node stream fixture, plan 04 c3_apply.yml and client.yml, plan 03 build_profile.yml
provides:
  - tasks/secondary.yml with secondary_variant.yml and secondary_wait.yml: disable vs live session, both capability variants
  - evidence/06-secondary: secondary.json of run 48216957690
affects: [06-09, 06-10, 07]

requirements-completed: []
requirements-partial: [DSGN-03]

actuals:
  tokens: 14000
  tasks: 2
  commits: 2
plan_head_before: 449c3087c6321bd4a7603074d352ddb2e5df804e
plan_head_after: 35da40699ec80f74656b6f2ab5dba5587643e89d

key-files:
  created:
    - extensions/molecule/spike-v11/tasks/secondary.yml
    - extensions/molecule/spike-v11/tasks/secondary_variant.yml
    - extensions/molecule/spike-v11/tasks/secondary_wait.yml
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/06-secondary/
  modified: []

key-decisions:
  - "The disable result is recorded as data; whether a surviving live session changes the ADS-04 wording is decided in plan 10 (D-07/D-17)"

patterns-established:
  - "spike-only Quadlet drop-in written by the part and removed in an always section; the product template stays without AddCapability"

coverage:
  - id: D1
    description: "after a Panel disable a new connection of the disabled user is refused, with and without NET_ADMIN"
    requirement: DSGN-03
    verification:
      - kind: integration
        ref: "run 48216957690 (parts c1,secondary), secondary.json asserts.disabled_new_connect_refused_no_cap and _net_admin true, status passed, jq gate of task 2 exit 0"
        status: pass
  - id: D2
    description: "fate of the already-open stream after a disable, both capability variants"
    requirement: DSGN-03
    verification:
      - kind: integration
        ref: "secondary.json measurements.disable_stream_outcome (both survived), variant_completed both true"
        status: pass
---

# Phase 6 Plan 06: Secondary, disable vs live session Summary

**A Panel disable does not tear an already-open VPN stream: it kept delivering for about 79.5 s after the disable call in both variants (no capability and AddCapability=NET_ADMIN, `[CAP_NET_ADMIN]` confirmed on the running container), while a new connection of the disabled user is refused in both. All hard asserts green on the first live run (48216957690).**

## Result (run 48216957690, parts c1,secondary, headSha 857ffd6)

- Dedicated user spkd1 reached LAN-A before the disable and again after each re-enable (0.6 s no_cap, 0.7 s net_admin from enable to a positive).
- Variant no_cap: disable call 0.094 s, `disable_torn` false, `disable_stream_outcome` survived, `disable_live_session_survived_seconds` 79.532, no reconnect attempt. New CONNECT after the disable refused.
- Variant net_admin (spike-only drop-in, removed afterwards, node reconnected after the restore): same outcome, 79.53 s, survived, new CONNECT refused. NET_ADMIN changes nothing for this question.
- Meaning for plans 09/10: this is the stop item `disable-live-session` (D-07 model-level: disable does not end an open session; the 90 s meter window ended with the stream still alive). Per D-17 it does not stop this plan; the user decides it, and the ADS-04 wording ("ushedshiy polzovatel srazu otklyuchaetsya" holds for new connections only), in the batch checkpoint of plan 10 Task 1. `disable-new-connect` did not fire.
- Accuracy: the survival number is meter `t_last_byte` minus `t_disable_returned` on the Panel VM clock, accurate to the 0.09 s call time. The stream outlived the whole window, so it is a lower bound, not a duration.

## Task Commits

1. Task 1: `857ffd6` feat(06-06): secondary part and its two helper files
2. Task 2: `35da406` docs(06-06): spike evidence secondary run 48216957690 (evidence/06-secondary/)

## Deviations from Plan

### Auto-fixed / additions

**1. [Rule 3 - Blocking] Two helper task files beyond `files_modified`**
- **Issue:** the variant procedure runs twice and the bounded LAN-A wait five times; inline copies would diverge.
- **Fix:** `secondary_variant.yml` (one capability variant) and `secondary_wait.yml` (bounded wait). All plan acceptance greps are satisfied on secondary.yml itself (`disable_stream_outcome` is also named in a note there).

**2. [Rule 1 - Fact correction] Disable and enable by numeric id**
- **Issue:** the plan writes `/api/users/{uuid}/actions/disable`; Panel 3.4.11 users have no `uuid` (plans 02/04/05), c10 already uses the id.
- **Fix:** `/api/users/{id}/actions/disable|enable`.

**3. Additions recorded for the verifier:** `net_admin_cap_add` (podman inspect of the running container), `meter_ever_streamed`, `disable_gap_ms`, `disable_call_seconds`; an `always` best-effort re-enable of spkd1 before the stored profile is restored.

No auth gates. No stop-point reached in the plan sense (the found item goes to plan 10 per D-17).

## Items for plans 09/10

- `disable-live-session`: a disable does not tear a live session, with or without NET_ADMIN (stream alive for the whole 90 s window).

## Known Stubs

None.

## Threat Flags

None. `grep` of `vlessUuid|accessToken|Bearer ` is 0 in `evidence/06-secondary`; `roles/node/templates/remnanode.container.j2` has 0 `AddCapability` (T-06-08); no packages installed (T-06-SC-06).

## Issues Encountered (out of scope, not fixed)

None new.

## Self-Check: PASSED

- Files FOUND: secondary.yml, secondary_variant.yml, secondary_wait.yml, evidence/06-secondary/run.json and secondary.json.
- Commits 857ffd6 and 35da406 are ancestors of HEAD; lint run 48216356216 success on 857ffd6; scripts/check.sh exit 0; ansible-lint 0 failures.
- jq gate of task 2 exit 0 on secondary.json.
