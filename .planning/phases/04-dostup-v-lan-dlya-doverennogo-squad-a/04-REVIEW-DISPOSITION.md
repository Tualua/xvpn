---
phase: 04
review: 04-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "resolv.conf nameserver, совпадающий с объявленным LAN DNS-сервером, ломает регистрацию"
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "Нет защиты от `xvpn_node_inbound_tag == dns_tag` (клиентский трафик попадает в правило DNS-DIRECT выше own BLOCK)"
  - id: WR-03
    severity: warning
    disposition: fixed
    title: "Валидатор допускает LAN-диапазоны link-local и CGNAT (169.254.0.0/16, 100.64.0.0/10), включая metadata-эндпоинты облака"
  - id: WR-04
    severity: warning
    disposition: fixed
    title: "Отрицательные molecule-кейсы проверяют только имя переменной в сообщении, поэтому могут проходить по постороннему отказу"
  - id: IN-01
    severity: info
    disposition: open
    title: "nameserver с IPv6 zone id попадает в profile как невалидный CIDR"
  - id: IN-02
    severity: info
    disposition: open
    title: "`node_own_cidrs` падает трассировкой при нестандартных фактах"
open: 2
total: 6
recorded: 2026-11-30T03:22:25.907Z
---

# Phase 04: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | fixed | 04-REVIEW-FIX.md |
| WR-02 | warning | fixed | 04-REVIEW-FIX.md |
| WR-03 | warning | fixed | 04-REVIEW-FIX.md |
| WR-04 | warning | fixed | 04-REVIEW-FIX.md |
| IN-01 | info | open | - |
| IN-02 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
