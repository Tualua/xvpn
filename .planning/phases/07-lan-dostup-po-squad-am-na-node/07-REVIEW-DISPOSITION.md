---
phase: 07
review: 07-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: open
    title: "Имя squad с `#` проходит pre-flight роли, но ломает каждый запуск модуля (fail-closed, но поздно)"
  - id: WR-02
    severity: warning
    disposition: open
    title: "Курсор пагинации users/stream не URL-кодируется"
  - id: WR-03
    severity: warning
    disposition: open
    title: "Модуль remnawave_config_profile в squads-режиме не повторяет проверки CIDR/портов из pre-flight роли"
  - id: IN-01
    severity: info
    disposition: open
    title: "Ложное предупреждение на первом запуске, пока node-squad ещё не создан"
  - id: IN-02
    severity: info
    disposition: open
    title: "Отказ от двух LAN-режимов реализован трижды"
  - id: IN-03
    severity: info
    disposition: open
    title: "Мелкие замечания по качеству в lan_rules.py и remnawave_lan_squad_members.py"
---

# Phase 07 — Review disposition

Ledger for `07-REVIEW.md` (0 critical, 3 warning, 3 info). Every finding starts `open`; `/gsd:code-review 07 --fix` or a follow-up plan updates the rows.
