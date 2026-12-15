---
phase: 08
review: 08-REVIEW.md
titles: json
findings:
  - id: CR-01
    severity: critical
    disposition: fixed
    title: "API token is forwarded on HTTP redirects (bypasses the plain-http guard)"
  - id: WR-01
    severity: warning
    disposition: open
    title: "Non-numeric entry in an existing profile `user` list crashes the profile step mid-apply"
  - id: WR-02
    severity: warning
    disposition: open
    title: "A malformed AD entry aborts the whole run as an anonymous \"unexpected error\""
  - id: IN-01
    severity: info
    disposition: open
    title: "`secret_file_warnings` is dead code, so the secret-file mode check never runs"
  - id: IN-02
    severity: info
    disposition: open
    title: "Ownership and name regexes use `$` instead of `\\Z` or `fullmatch`"
open: 4
total: 5
recorded: 2026-12-15T08:29:35.684Z
---

# Phase 08: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-01 | critical | fixed | 08-08 |
| WR-01 | warning | open | - |
| WR-02 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
