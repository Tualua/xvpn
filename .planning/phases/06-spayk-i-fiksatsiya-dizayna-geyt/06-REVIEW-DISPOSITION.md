---
phase: 06
review: 06-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "`create-users` завершается с кодом 0 при частичном или нулевом создании"
  - id: WR-02
    severity: warning
    disposition: skipped
    title: "восстановление сохранённого профиля никогда не проверяется"
  - id: WR-03
    severity: warning
    disposition: fixed
    title: "пароль админа Samba может попасть в артефакт через вывод `ps`"
  - id: WR-04
    severity: warning
    disposition: fixed
    title: "DNS-заглушка падает на не-ASCII имени в запросе; счётчики циклов теряются"
  - id: WR-05
    severity: warning
    disposition: skipped
    title: "привязка к логу узла по номеру строки уязвима к ротации s6-log"
  - id: IN-01
    severity: info
    disposition: open
    title: "`build_profile_smoke.yml` нигде не подключён"
  - id: IN-02
    severity: info
    disposition: open
    title: "проверка «копия узла в converge.yml не расходится с продуктом» не автоматизирована"
  - id: IN-03
    severity: info
    disposition: open
    title: "`parts` принимает любое имя файла из `tasks/`"
  - id: IN-04
    severity: info
    disposition: open
    title: "`enable_wait_seconds` не равен реальной границе ожидания"
  - id: IN-05
    severity: info
    disposition: open
    title: "прочие мелкие дефекты хелперов и фикстуры"
open: 5
total: 10
unparsed: 2
recorded: 2026-12-09T07:48:41.396Z
---

# Phase 06: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | fixed | 06-REVIEW-FIX.md |
| WR-02 | warning | skipped | 06-REVIEW-FIX.md |
| WR-03 | warning | fixed | 06-REVIEW-FIX.md |
| WR-04 | warning | fixed | 06-REVIEW-FIX.md |
| WR-05 | warning | skipped | 06-REVIEW-FIX.md |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |
| IN-04 | info | open | - |
| IN-05 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
