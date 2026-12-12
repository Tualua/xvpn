---
phase: 07
review: 07-REVIEW.md
titles: json
findings:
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
  - id: IN-01
    severity: info
    disposition: open
    title: "The squad-membership read warns spuriously on the first run (node squad not yet created)"
  - id: IN-02
    severity: info
    disposition: open
    title: "The two-LAN-modes refusal is implemented three times"
  - id: IN-03
    severity: info
    disposition: open
    title: "Smaller code-quality items in the new library"
open: 3
total: 6
recorded: 2026-12-12T08:49:57.842Z
---

# Phase 07: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | fixed | 07-REVIEW-FIX.md |
| WR-02 | warning | fixed | 07-REVIEW-FIX.md |
| WR-03 | warning | fixed | 07-REVIEW-FIX.md |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
