---
phase: 08
review: 08-REVIEW.md
titles: json
note: "08-REVIEW.md was rewritten by the incremental review of plan 08-08 (scope: panel.py, test_ad_sync_panel.py since adcac5d). Findings of the previous full-phase review (08-REVIEW.md at adcac5d) are carried over with the R1- prefix because their ids collide with the new report."
findings:
  - id: WR-01
    severity: warning
    disposition: open
    title: "Environment proxies receive the Bearer token for plain-http loopback targets"
  - id: WR-02
    severity: warning
    disposition: open
    title: "Failure while reading an HTTPError body escapes as a raw exception"
  - id: WR-03
    severity: warning
    disposition: open
    title: "`_is_loopback` accepts non-loopback and malformed 127.x strings"
  - id: IN-01
    severity: info
    disposition: open
    title: "Duplicate user ids across stream pages are silently overwritten"
  - id: IN-02
    severity: info
    disposition: open
    title: "Redundant int/str round trip in `update_user`"
  - id: R1-CR-01
    severity: critical
    disposition: fixed
    title: "API token is forwarded on HTTP redirects (bypasses the plain-http guard)"
  - id: R1-WR-01
    severity: warning
    disposition: open
    title: "Non-numeric entry in an existing profile `user` list crashes the profile step mid-apply"
  - id: R1-WR-02
    severity: warning
    disposition: open
    title: "A malformed AD entry aborts the whole run as an anonymous \"unexpected error\""
  - id: R1-IN-01
    severity: info
    disposition: open
    title: "`secret_file_warnings` is dead code, so the secret-file mode check never runs"
  - id: R1-IN-02
    severity: info
    disposition: open
    title: "Ownership and name regexes use `$` instead of `\\Z` or `fullmatch`"
open: 9
total: 10
recorded: 2026-12-15T10:43:26.000Z
---

# Phase 08: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | open | - |
| WR-02 | warning | open | - |
| WR-03 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| R1-CR-01 | critical | fixed | 08-08 (previous full-phase review, adcac5d) |
| R1-WR-01 | warning | open | previous full-phase review (adcac5d) |
| R1-WR-02 | warning | open | previous full-phase review (adcac5d) |
| R1-IN-01 | info | open | previous full-phase review (adcac5d) |
| R1-IN-02 | info | open | previous full-phase review (adcac5d) |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved.
R1- rows come from the previous full-phase 08-REVIEW.md (commit adcac5d); their ids were reused by the incremental 08-08 review, so they are prefixed instead of dropped.
