---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 10
subsystem: design-lock
tags: [spike, design-gate, requirements, decisions]
requires:
  - phase: 06-09
    provides: authoritative full run 48234518360 and 06-FINDINGS.md
provides:
  - design decisions of Phase 6 recorded in FINDINGS, ROADMAP, REQUIREMENTS, research SUMMARY, STATE
key-files:
  modified:
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-FINDINGS.md
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-04-SUMMARY.md
    - .planning/ROADMAP.md
    - .planning/REQUIREMENTS.md
    - .planning/research/SUMMARY.md
    - .planning/STATE.md
decisions:
  - "disable-live-session: accept-new-connections-refused (user 2026-12-09)"
  - "samba-filters: samba-1941-client-side-expand (user 2026-12-09)"
  - "samba: samba-accept-elevated-fixture (user 2026-12-09)"
  - "c3-undecided: closed as harness flake of superseded run 48228992500 (user 2026-12-09)"
stop_predicate: "stop-fired findings=disable-live-session, samba-filters, samba fired=c3-undecided,disable-live-session,samba-filters samba=samba-root-podman ldap=ldap-appstream"
plan_head_before: 50878c8f18ec44f4654c3fd7d6adc61efd9088a4
commits: 1
status: complete
actuals:
  tokens: 30000
  tasks: 2
  commits: 1
---

stop-fired findings=disable-live-session, samba-filters, samba fired=c3-undecided,disable-live-session,samba-filters samba=samba-root-podman ldap=ldap-appstream

# Phase 6 Plan 10: Design lock Summary

The stop predicate fired on four items; the user decided all of them on 2026-12-09, and the decisions and the resulting requirement changes were written into FINDINGS, ROADMAP, REQUIREMENTS, research SUMMARY and STATE.

## Task 1: stop predicate

First output (above): `stop-fired`, with `c3-undecided` in the fired list in addition to the three items FINDINGS listed. `c3-undecided` fired because the predicate reads model-level keys of superseded runs too: c3.json of run 48228992500 had `status: failed` on one flaked cell (`nonmember__rebind-pub-lan`, rc 28, no marker or banner), and 06-04-SUMMARY.md carried `c3_decision: none`, which the predicate does not accept (it requires `c3-*`). The checkpoint was returned; no planning document changed before the answer.

User answers (2026-12-09): `disable-live-session: accept-new-connections-refused`, `samba-filters: samba-1941-client-side-expand`, `samba: samba-accept-elevated-fixture`, `c3-undecided`: close as a harness flake, no design change.

Predicate re-run after the answer: still `stop-fired` for `disable-live-session` and `samba-filters` (`fired=disable-live-session,samba-filters`; `samba` is printed through `samba_outcome: samba-root-podman`). `c3-undecided` no longer fires after the owner line was written. The remaining items cannot disappear: the predicate evaluates the model keys of the evidence (`disable_torn.no_cap` false, `filter_1941_exact` false) and `samba_outcome`, none of which a user answer changes. They are covered by the recorded decisions in FINDINGS `## Decisions taken`; FINDINGS `Undecided stop items:` is now `none`.

06-04-SUMMARY.md: the line `c3_decision: none (...)` was replaced by `c3_decision: c3-flake-superseded-run (user 2026-12-09)`, with the old value kept as a comment, because the predicate's owner line must match `c3-*` and an explanatory history comment keeps the plan 04 record.

## Task 2: applied changes

BASE for the diff checks: `5f68b1d0c191f71fa7302932b7bdbe4033b7788b` (the `docs(06-09): spike findings` commit).

- FINDINGS: `## Decisions taken` added; open-decision block replaced; "pending decision" markers resolved; Changes for Phases 7-9 rewritten with the decided consequences.
- REQUIREMENTS: ADS-01 (client-side nested group expansion), ADS-02, ADS-04 (cannot reconnect, open session lives), ADS-05, ADS-06, LSQ-03, LSQ-04, LSQ-06 (sorted user lists), ADOP-02 (exact scopes), ADOP-06 (root-podman fixture only in tests), ADOP-07 (restart price, ceiling 1000, disable limitation). DSGN-03 marked complete (checkbox and traceability).
- ROADMAP: Phase 6 criterion 5 text, Phase 7/8/9 criteria, Phase 8 research flag.
- research/SUMMARY: five `Spike verdict (Phase 6)` lines (C1, C3, C4, C5, gaps) and corrected the PATCH body limit (100 MB) and throttler statements.
- STATE: seven `[Phase 06]` decision lines.

Open: Phase 6 success criterion 4 and DSGN-04 stay open for the Samba 1941 filter (unstable: true, false, false in three identical runs). The design change (client-side expansion) replaces the filter, but the filter is not confirmed by measurement. DSGN-01 and DSGN-02 were already complete; DSGN-03 closed here.

## Deviations from Plan

**1. [Rule 3 - Blocking] Owner line for c3 replaced in 06-04-SUMMARY.md** (at the user's instruction): see Task 1. Commit: the plan 10 task commit.

Otherwise none. Deferred ideas were not turned into requirements (`deferred-clean` checked).

## Known Stubs

None.

## Self-Check: PASSED
