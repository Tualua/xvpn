---
phase: 03
review: 03-REVIEW.md
titles: json
findings:
  - id: CR-01
    severity: critical
    disposition: fixed
    title: "The private-destination BLOCK rule is bypassable through domain destinations"
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "`--check` on a fresh node fails with \"malformed SECRET_KEY\""
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "remnawave_node checks address uniqueness only on create (audit item 2, confirmed)"
  - id: WR-03
    severity: warning
    disposition: fixed
    title: "Reality `shortIds` are not redacted in `--diff` (audit item 1, confirmed)"
  - id: WR-04
    severity: warning
    disposition: fixed
    title: "Stale node-API firewall rules are never removed"
  - id: IN-01
    severity: info
    disposition: open
    title: "`::ffff:0:0/96` omitted from the block list (audit item 3, accepted but moot)"
  - id: IN-02
    severity: info
    disposition: open
    title: "`GET /api/keygen` bypasses the Panel version guard"
  - id: IN-03
    severity: info
    disposition: open
    title: "Weak validation of Panel source addresses and restart timing"
open: 3
total: 8
recorded: 2026-11-29T01:41:32.916Z
---

# Phase 03: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-01 | critical | fixed | 03-REVIEW-FIX.md |
| WR-01 | warning | fixed | 03-REVIEW-FIX.md |
| WR-02 | warning | fixed | 03-REVIEW-FIX.md |
| WR-03 | warning | fixed | 03-REVIEW-FIX.md |
| WR-04 | warning | fixed | 03-REVIEW-FIX.md |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
