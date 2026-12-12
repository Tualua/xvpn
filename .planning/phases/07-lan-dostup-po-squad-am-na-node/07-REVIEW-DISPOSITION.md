---
phase: 07
review: 07-REVIEW.md
titles: json
findings:
  - id: IN-01
    severity: info
    disposition: fixed
    title: "The squad-membership read warns spuriously on the first run (node squad not yet created)"
  - id: IN-02
    severity: info
    disposition: fixed
    title: "The two-LAN-modes refusal is implemented three times"
  - id: IN-03
    severity: info
    disposition: fixed
    title: "Smaller code-quality items in the new library"
  - id: IN-04
    severity: info
    disposition: fixed
    title: "Squads mode in the module needs a non-empty `required_block_cidrs` and reports a misleading error otherwise"
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "A squad name containing `#` passes declaration validation but breaks every run"
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "The pagination cursor is not URL-encoded"
  - id: WR-03
    severity: warning
    disposition: fixed
    title: "The squads-mode module does not validate that ports and CIDRs satisfy the same rules as the role pre-flight"
open: 0
total: 7
recorded: 2026-12-12T13:57:50.350Z
---

# Phase 07: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| IN-01 | info | fixed | 07-REVIEW-FIX.md |
| IN-02 | info | fixed | 07-REVIEW-FIX.md |
| IN-03 | info | fixed | 07-REVIEW-FIX.md |
| IN-04 | info | fixed | 07-REVIEW-FIX.md |
| WR-01 | warning | fixed | 07-REVIEW-FIX.md (not in the current review) |
| WR-02 | warning | fixed | 07-REVIEW-FIX.md (not in the current review) |
| WR-03 | warning | fixed | 07-REVIEW-FIX.md (not in the current review) |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
