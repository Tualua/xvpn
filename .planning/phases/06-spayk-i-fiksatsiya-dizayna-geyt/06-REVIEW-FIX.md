---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
fixed_at: 2026-12-09T00:00:00Z
review_path: /workspaces/xvpn/.planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 3
skipped: 2
status: partial
---

# Phase 6: Отчёт об исправлениях по code review

**Исправлено:** 2026-12-09
**Источник:** 06-REVIEW.md
**Итерация:** 1

**Итого:**
- Находок в области: 5 (WR-01..WR-05)
- Исправлено: 3
- Пропущено: 2

WR-06 и WR-07 помечены `Category: necessity`, поэтому при `fix_scope: critical_warning` они вне области и остаются в REVIEW.md без изменений (WR-06 дополнительно: решение о root-podman фикстуре принято, `/home/spk-samba` используется дальше по файлу, удаление не безрисковое).

Проверка выполнена в основном checkout (`workflow` без worktree: коммиты в `main`), локально: `python3 -m unittest discover -s tests/unit -p 'test_spike_*.py'` (63 теста, OK). yamllint/PyYAML недоступны, Molecule/VM не запускались.

## Fixed Issues

### WR-01: `create-users` завершается с кодом 0 при частичном или нулевом создании

**Файлы:** `extensions/molecule/shared/files/xvpn_spike_panel.py`, `extensions/molecule/spike-v11/tasks/c7load.yml`, `tests/unit/test_spike_panel.py`
**Коммит:** d7f7d7a
**Статус:** fixed: requires human verification (логика кода возврата)
**Применено:** хелпер возвращает 1, если создано меньше `--count`, кроме случая флага `--allow-partial`. `c7load.yml` передаёт флаг (там свой gate по created/failed). Три unit-теста частичного создания обновлены на ожидание 1, добавлен тест `--allow-partial`.

### WR-03: пароль админа Samba может попасть в артефакт через вывод `ps`

**Файлы:** `extensions/molecule/spike-v11/tasks/samba.yml`
**Коммит:** 123e2ba
**Применено:** к заметке `container state` применён тот же `replace(xvpn_samba_password.stdout | trim, '***')`; колонка `args` в `ps` сохранена для диагностики.

### WR-04: DNS-заглушка падает на не-ASCII имени в запросе; счётчики циклов теряются

**Файлы:** `extensions/molecule/shared/files/xvpn_spike_dns.py`
**Коммит:** 2803669
**Применено:** лог открывается с `errors="backslashreplace"`, запись больше не бросает `UnicodeEncodeError`.

## Skipped Issues

### WR-02: восстановление сохранённого профиля никогда не проверяется

**Файл:** `extensions/molecule/spike-v11/tasks/c3.yml:707-715` (и c7, c7load, secondary)
**Причина:** исправление затрагивает четыре плейбука с секциями `always` и логикой restore, которую нельзя проверить без запуска двух VM (Molecule запрещён); риск сломать recorded-evidence стенда выше пользы. Нужен отдельный план с прогоном CI.
**Исходная проблема:** `patch-profile` возвращает 0 при любом HTTP-статусе, статус restore не утверждается.

### WR-05: привязка к логу узла по номеру строки уязвима к ротации s6-log

**Файл:** `extensions/molecule/spike-v11/tasks/c3_attempt.yml:16-19,50-52` (и c3.yml, c1.yml)
**Причина:** требует смены механизма привязки окна (метки времени или контроль размера `current`) в нескольких задачах; не верифицируемо без VM и меняет методику измерения спайка.
**Исходная проблема:** ротация s6-log между замером смещения и чтением даёт пустое окно.

---

_Fixed: 2026-12-09_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
