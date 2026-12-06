---
phase: 04
review: 04-REVIEW.md
titles: json
findings:
  - id: WR-06
    severity: warning
    disposition: fixed
    title: "Concurrent first runs of several nodes race on creating the marker directory"
  - id: WR-07
    severity: warning
    disposition: fixed
    title: "`changed` reports a completed pending apply when nothing was completed (`wait_connected: false`, not check mode)"
  - id: IN-07
    severity: info
    disposition: fixed
    title: "Marker file is keyed by the sanitized tag, not by the Panel-unique node name"
  - id: IN-08
    severity: info
    disposition: fixed
    title: "An empty `xvpn_node_panel_pending_dir` puts markers into `/` instead of disabling them"
  - id: WR-05
    severity: warning
    disposition: fixed
    title: "Failed apply confirmation is never retried — a re-run reports success while the node may still run the old profile"
  - id: IN-05
    severity: info
    disposition: fixed
    title: "Unit tests do not model the race they claim to pin"
  - id: IN-06
    severity: info
    disposition: fixed
    title: "Budgets of 1 or 2 retries make a changed run fail by construction"
  - id: IN-01
    severity: info
    disposition: fixed
    title: "nameserver с IPv6 zone id попадает в profile как невалидный CIDR"
  - id: IN-02
    severity: info
    disposition: fixed
    title: "`node_own_cidrs` падает трассировкой при нестандартных фактах"
  - id: IN-03
    severity: info
    disposition: fixed
    title: "100.64.0.0/10 (CGNAT) остаётся допустимым LAN-диапазоном без документации риска"
  - id: IN-04
    severity: info
    disposition: fixed
    title: "Сообщение об overlap объединяет три диапазона, а кейс node-lan-cidr-loopback проверяет подстроку 'overlaps the loopback'"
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
open: 0
total: 15
recorded: 2026-11-30T11:15:06.180Z
---

# Phase 04: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-06 | warning | fixed | 04-REVIEW-FIX.md (not in the current review) |
| WR-07 | warning | fixed | 04-REVIEW-FIX.md (not in the current review) |
| IN-07 | info | fixed | 04-REVIEW-FIX.md (not in the current review) |
| IN-08 | info | fixed | 04-REVIEW-FIX.md (not in the current review) |
| WR-05 | warning | fixed | 04-REVIEW-FIX.md (not in the current review) |
| IN-05 | info | fixed | 04-REVIEW-FIX.md (not in the current review) |
| IN-06 | info | fixed | 04-REVIEW-FIX.md (not in the current review) |
| IN-01 | info | fixed | 04-REVIEW-FIX.md (not in the current review) |
| IN-02 | info | fixed | 04-REVIEW-FIX.md (not in the current review) |
| IN-03 | info | fixed | 04-REVIEW-FIX.md (not in the current review) |
| IN-04 | info | fixed | 04-REVIEW-FIX.md (not in the current review) |
| WR-01 | warning | fixed | 04-REVIEW-FIX.md (not in the current review) |
| WR-02 | warning | fixed | 04-REVIEW-FIX.md (not in the current review) |
| WR-03 | warning | fixed | 04-REVIEW-FIX.md (not in the current review) |
| WR-04 | warning | fixed | 04-REVIEW-FIX.md (not in the current review) |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
