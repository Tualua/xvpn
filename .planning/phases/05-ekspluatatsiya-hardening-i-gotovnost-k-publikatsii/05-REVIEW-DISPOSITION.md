---
phase: 05
review: 05-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "Digest-pinned Postgres refs break the major-version logic (manifest, restore gate, pre-update gate)"
  - id: WR-02
    severity: warning
    disposition: accepted
    title: "SSH hardening can lock out the automation account (`PermitRootLogin no` with a root session)"
  - id: WR-03
    severity: warning
    disposition: fixed
    title: "Certificate check has no timeout and can hang forever"
  - id: WR-04
    severity: warning
    disposition: fixed
    title: "Backup directory mode flips between runs (non-idempotent)"
  - id: WR-05
    severity: warning
    disposition: deferred
    title: "Image state `previous` is overwritten on a retry after a partial update, so rollback can target the wrong refs"
  - id: WR-06
    severity: warning
    disposition: fixed
    title: "A failed restore leaves plaintext secrets staged and the subscription page stopped"
  - id: WR-07
    severity: warning
    disposition: fixed
    title: "Webhook URL is written into a curl config without escaping (config injection)"
  - id: IN-01
    severity: info
    disposition: fixed
    title: "Stale default comment"
  - id: IN-02
    severity: info
    disposition: fixed
    title: "Webhook URL placeholder checks differ between the two entry points"
  - id: IN-03
    severity: info
    disposition: fixed
    title: "Backup archives hold the DB and the Panel secrets unencrypted"
  - id: IN-04
    severity: info
    disposition: deferred
    title: "`xvpn_common_firewalld_offline` is used as a \"no running systemd\" switch in hardening"
  - id: IN-05
    severity: info
    disposition: fixed
    title: "Example inventory vault path is inconsistent with the file layout"
open: 0
total: 12
recorded: 2026-12-03T06:46:24.760Z
---

# Phase 05: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | fixed | quick 261205-7yk (4f25c04, 0f3fe0b) |
| WR-02 | warning | accepted | user decision: documented in docs/en/hardening-alerts.md, docs/{en,ru}/troubleshooting.md; no code change |
| WR-03 | warning | fixed | quick 261203-a71 (2eb78b5) |
| WR-04 | warning | fixed | quick 261204-vw9 (e83bada) |
| WR-05 | warning | deferred | ROADMAP backlog 999.1 |
| WR-06 | warning | fixed | quick 261204-38q (1a403bf) |
| WR-07 | warning | fixed | quick 261204-vw9 (557eac7) |
| IN-01 | info | fixed | quick 261204-vw9 (e83bada) |
| IN-02 | info | fixed | quick 261204-vw9 (557eac7) |
| IN-03 | info | fixed | quick 261204-vw9 (e83bada) |
| IN-04 | info | deferred | user decision: refactor, not user-visible |
| IN-05 | info | fixed | quick 261204-vw9 (e83bada) |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
