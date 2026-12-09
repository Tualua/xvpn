---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 09
subsystem: testing
tags: [ansible, xray, remnawave, spike, findings, design-lock]
status: complete

requires:
  - phase: 06-spayk-i-fiksatsiya-dizayna-geyt
    provides: plans 01-08 and 11 (spike scenario, parts c1, c3, c10, c7, secondary, c7load, samba)
provides:
  - evidence/09-full: authoritative full run 48234518360 (all seven parts, headSha 0983a5c) and superseded run 48228992500 (part JSONs only)
  - 06-FINDINGS.md: design-lock record, verdicts C1/C3/C4/C7/C9/C10/C5, secondary questions, measurements, Open decisions
affects: [06-10, 07, 08, 09]

requirements-completed: []
requirements-partial: [DSGN-01, DSGN-02, DSGN-03, DSGN-04]

actuals:
  tokens: 45000
  tasks: 2
  commits: 3
plan_head_before: d86e5f27f26419019e73d406563ffe0fbed71bec
plan_head_after: 5f68b1d

key-files:
  created:
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-FINDINGS.md
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/09-full/run.json
  modified:
    - extensions/molecule/spike-v11/tasks/secondary_variant.yml

key-decisions:
  - "Authoritative run is 48234518360 (second dispatch); the first run is superseded for a harness reason (sec-meter side file names)"
  - "Ceiling 1000 (D-11): proven (load_1000_all_connected true)"
  - "Undecided stop items: disable-live-session, samba-filters, samba (decided by the user in the plan 10 batch)"

patterns-established:
  - "side files of a part are named {part}-*.json so that evidence is attributable by file name"

coverage:
  - id: E1
    description: "One full run at the final spike commit with default versions, committed as evidence/09-full"
    requirement: DSGN-03
    verification:
      - kind: integration
        ref: "run 48234518360: c1, c3, c10, c7, secondary, c7load passed; samba failed on filter_1941_exact; t1 verify prints all-parts-present"
        status: pass
  - id: E2
    description: "06-FINDINGS.md with one verdict section per item and Open decisions"
    requirement: DSGN-04
    verification:
      - kind: other
        ref: "verify commands 1-4 of Task 2 (sections, no dangling evidence paths, findings-keys-ok, ceiling-ok)"
        status: pass
---

# Phase 6 Plan 09: Authoritative full run and FINDINGS Summary

**One full spike run at the final commit confirms C1 (key = id), C3 incl. cache-on rebinding, C7 (restart about 0.12 s, tear 1.7 s, 1000 users all connected), C9, C10; the Samba 1941 filter is unstable between identical runs, and a Panel disable does not tear a live session; both go to the plan 10 batch with a third item (samba runtime reuse).**

## Task Commits

1. Harness fix: `0983a5c` fix(06-09): name the secondary meter files after their part
2. Task 1: `672b15e` docs(06-09): spike full-run evidence (`evidence/09-full/`, run.json lists both runs)
3. Task 2: `5f68b1d` docs(06-09): spike findings (`06-FINDINGS.md`)

## Runs

- Run 1: https://github.com/Tualua/xvpn/actions/runs/48228992500 (headSha d86e5f2): failed. c3 failed on one cell (`nonmember__rebind-pub-lan`, `matrix_block none`, no marker, no LAN access: classification flake, passed in run 2); samba passed (1941 true). The `sec-meter-*.json` side files of `secondary` were not attributable by file name (harness), so the run is marked `superseded_by` 48234518360 and only its seven part JSONs are kept.
- Run 2 (authoritative): https://github.com/Tualua/xvpn/actions/runs/48234518360 (headSha 0983a5c, backend 3.4.11, node 3.4.6, `panel_version_check: true`): six parts passed; `samba` failed on `filter_1941_exact` and `filter_combined_exact` (the only red).

## Results (details and evidence paths in 06-FINDINGS.md)

- C1: key `id`, re-created username gets a new id (2 to 3), PATCH does not rename. C3: 33 cells (7 positive, 26 negative) true, cache-on rebinding confirmed (`cacheon_*` true), sentinel required (`empty_user_fails_open`), C9 DNS stays global. C7: identical PATCH no restart, user-only and permutation restart (0.12 s log to ready, tear 1722 ms at 3 users), 1000 of 1000 users created and connected, PATCH 8.4 KB / 63 KB / 228 KB accepted, body limit 100mb without env setting (D-13 closed). C10: four scopes work, 403 on nodes and tokens, `users_list_endpoint: both`.
- Machine line: `Ceiling 1000 (D-11): proven`.

## Open decisions for plan 10 (`Undecided stop items: disable-live-session, samba-filters, samba`)

- `disable-live-session`: stream survived the whole 90 s window after disable in both capability variants (79.66 s lower bound); new connections refused. Options `accept-new-connections-refused`, `restart-xray-on-disable` (`net-admin-capability` omitted: net_admin variant did not tear either).
- `samba-filters`: filter 1941 (and combined) false in run 2 and in plan 08, true in run 1 at the same code; cause unknown (probe records booleans only). Options written in FINDINGS: `samba-1941-diagnose-rerun`, `samba-1941-client-side-expand`, `samba-1941-phase8-research`.
- `samba`: root-podman fixture runtime is the user's plan 08 choice (recorded as decided); the Phase 9 reuse question uses `samba-accept-elevated-fixture` / `samba-require-rootless`.

## Deviations from Plan

**1. [Rule 3 - Blocking] Harness side file names**
- **Found during:** Task 1 verify (first full run)
- **Issue:** `secondary_variant.yml` wrote `sec-meter-{variant}.json`; the evidence attribution rule needs `secondary-*`, so the verify printed `unattributable`.
- **Fix:** renamed to `secondary-meter-*.json`, re-dispatched the full part list; run 1 superseded as a whole, reduced to its seven part JSONs.
- **Files modified:** extensions/molecule/spike-v11/tasks/secondary_variant.yml
- **Commit:** 0983a5c

## Notes for plan 10

- Run 1 (superseded) holds a failed c3.json whose harness keys are valid; `c3_decision:` exists in 06-04-SUMMARY.md (`none (...)`), so `c3-undecided` should not fire; if the predicate reads that line differently, treat it as the documented flake of FINDINGS C3.
- Run 1's samba.json has filters true; the predicate reads model-level keys of every run, run 2 is false: `samba-filters` fires either way.

## Known Stubs

None.

## Threat Flags

None. `grep -rEc 'vlessUuid|accessToken|Bearer |adminpass'` over `evidence/09-full` is 0 in every file (T-06-15). Every FINDINGS evidence path exists (T-06-16). No packages installed (T-06-SC-09).

## Self-Check: PASSED

- Files FOUND: 06-FINDINGS.md, evidence/09-full/run.json, seven part JSONs of run 48234518360.
- Commits 0983a5c, 672b15e, 5f68b1d are ancestors of HEAD; lint green on 0983a5c (run 48233801739).
- Verify: Task 1 command prints all-parts-present; Task 2 commands: sections present, `no-dangling`, `findings-keys-ok`, `ceiling-ok`.
