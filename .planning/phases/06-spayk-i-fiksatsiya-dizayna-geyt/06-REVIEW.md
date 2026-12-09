---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
reviewed: 2026-12-09T00:00:00Z
depth: standard
files_reviewed: 40
files_reviewed_list:
  - .github/workflows/molecule-spike-v11.yml
  - extensions/molecule/shared/files/xvpn_spike_accesslog.py
  - extensions/molecule/shared/files/xvpn_spike_blockclass.py
  - extensions/molecule/shared/files/xvpn_spike_dns.py
  - extensions/molecule/shared/files/xvpn_spike_ldap.py
  - extensions/molecule/shared/files/xvpn_spike_panel.py
  - extensions/molecule/shared/files/xvpn_spike_stream.py
  - extensions/molecule/shared/samba-ad/Containerfile
  - extensions/molecule/shared/samba-ad/entrypoint.sh
  - extensions/molecule/spike-v11/collect.yml
  - extensions/molecule/spike-v11/converge.yml
  - extensions/molecule/spike-v11/molecule.yml
  - extensions/molecule/spike-v11/prepare.yml
  - extensions/molecule/spike-v11/tasks/build_profile.yml
  - extensions/molecule/spike-v11/tasks/c1.yml
  - extensions/molecule/spike-v11/tasks/c10.yml
  - extensions/molecule/spike-v11/tasks/c10_call.yml
  - extensions/molecule/spike-v11/tasks/c3.yml
  - extensions/molecule/spike-v11/tasks/c3_apply.yml
  - extensions/molecule/spike-v11/tasks/c3_attempt.yml
  - extensions/molecule/spike-v11/tasks/c7.yml
  - extensions/molecule/spike-v11/tasks/c7_step.yml
  - extensions/molecule/spike-v11/tasks/c7load.yml
  - extensions/molecule/spike-v11/tasks/c7load_syn.yml
  - extensions/molecule/spike-v11/tasks/client.yml
  - extensions/molecule/spike-v11/tasks/fixtures_node.yml
  - extensions/molecule/spike-v11/tasks/part.yml
  - extensions/molecule/spike-v11/tasks/samba.yml
  - extensions/molecule/spike-v11/tasks/secondary.yml
  - extensions/molecule/spike-v11/tasks/secondary_variant.yml
  - extensions/molecule/spike-v11/tasks/secondary_wait.yml
  - extensions/molecule/spike-v11/tests/build_profile_smoke.yml
  - extensions/molecule/spike-v11/vars/spike.yml
  - extensions/molecule/spike-v11/verify.yml
  - tests/unit/test_spike_accesslog.py
  - tests/unit/test_spike_blockclass.py
  - tests/unit/test_spike_dns.py
  - tests/unit/test_spike_ldap.py
  - tests/unit/test_spike_panel.py
  - tests/unit/test_spike_stream.py
findings:
  critical: 0
  warning: 7
  info: 5
  total: 12
  necessity: 2
status: issues_found
---

# Phase 6: Code Review Report

**Reviewed:** 2026-12-09
**Depth:** standard
**Files Reviewed:** 40
**Status:** issues_found

## Summary

Проверен manual-only стенд spike-v11 (workflow, Python-хелперы, задачи Molecule, Samba-фикстура, unit-тесты). Это не продуктовый код, поэтому BLOCKER-уровня (утечки продуктовых секретов, инъекции) нет. Входы workflow проходят в shell только через env и проверяются регулярками, действия закреплены по SHA, права `contents: read`, у шагов есть таймауты, а чтение сетевого хелпера ограничено loopback. Это сделано правильно.

Основные проблемы касаются достоверности результатов спайка: хелпер `create-users` возвращает 0 при провале создания, восстановление сохранённого профиля после частей молча проглатывается, привязка к логу по номеру строки уязвима к ротации s6-log, DNS-заглушка падает на не-ASCII пакете. Одна находка касается контракта «в JSON результата нет секретов»: пароль админа Samba может попасть в `samba.json` через вывод `ps`.

Структурный пре-проход (fallow) не передавался. Unit-тесты pytest в окружении ревью не запускались (нет pytest); чтение тестов не выявило проблем надёжности.

## Warnings

### WR-01: `create-users` завершается с кодом 0 при частичном или нулевом создании

**File:** `extensions/molecule/shared/files/xvpn_spike_panel.py:224-225`
**Issue:** `cmd_create_users` всегда возвращает 0, даже если `created < count` (например, 4xx/5xx, исчерпан бюджет). Для `c7load` это учтено собственным gate, но `c1.yml:31-37,49-50`, `c3.yml:111-119`, `c7.yml:73-81`, `secondary.yml:74-82` вызывают его с `no_log: true` и сразу читают `[0].id`. При нулевом создании файл содержит `[]`, и падение становится невнятной ошибкой «undefined/index» под `no_log`, а не харнес-ошибкой «пользователь не создан». Причина отказа теряется.
**Fix:** добавить в хелпер возврат 1 при `len(users) < args.count` и флаг `--allow-partial`, который `c7load.yml` передаёт явно (там gate по `created/failed` уже есть):
```python
print("created %d of %d users" % (len(users), args.count))
return 0 if (len(users) == args.count or args.allow_partial) else 1
```

### WR-02: восстановление сохранённого профиля никогда не проверяется

**File:** `extensions/molecule/spike-v11/tasks/c3.yml:707-715` (аналогично `c7.yml:297-305`, `c7load.yml:552-560`, `secondary.yml:285-293`); `extensions/molecule/shared/files/xvpn_spike_panel.py:241-259`
**Issue:** в секции `always` восстановление идёт через `patch-profile` с `failed_when: false`, а `cmd_patch_profile` возвращает 0 при любом HTTP-статусе (статус пишется только в timing-файл). Если Panel отклонила restore (или узел не вернул Xray), стенд остаётся в мутированном профиле (`empty-user:lan-a`, cache-on, 20k синтетических записей). Следующие части (`c7`, `secondary`, `c7load`) читают «сохранённый» профиль уже испорченным, и их измерения тихо искажаются. Ни одно утверждение не смотрит `*-patch-restore.json`.
**Fix:** после `always` добавить проверку статуса restore, либо дать `patch-profile` флаг `--fail-on-http-error`:
```yaml
- name: Spike c3 | assert the restore was accepted
  ansible.builtin.assert:
    that: (lookup('ansible.builtin.file', xvpn_spike_results_dir ~ '/c3-patch-restore.json') | from_json).http_status in [200, 201]
```

### WR-03: пароль админа Samba может попасть в артефакт через вывод `ps`

**File:** `extensions/molecule/spike-v11/tasks/samba.yml:235-240,316-318`; `extensions/molecule/shared/samba-ad/entrypoint.sh:25-34`
**Issue:** entrypoint передаёт пароль как `--adminpass "$(cat "$PASSFILE")"`, то есть в argv процесса `samba-tool domain provision`. Если provision не завершился, `samba.yml` выполняет `podman exec samba-ad ps -eo pid,etime,stat,args` и кладёт вывод в `notes` без маскирования (маскирование `replace(xvpn_samba_password.stdout|trim, '***')` применено только к `log_tail` и `log head`). `samba.json` собирается `collect.yml` и выгружается артефактом на 30 дней. Это нарушает контракт `part.yml` («значения без секретов»). Пароль эфемерный и одноразовый, но контракт нарушается именно в отказном пути, когда файл больше всего изучают. Пароли тестовых пользователей также идут в argv `samba-tool user create` в `xvpn_spike_ldap.py:_tool`.
**Fix:** убрать `args` из `ps` (`-eo pid,etime,stat,comm`) или применить то же `replace` к `xvpn_samba_state`:
```yaml
| join(' | ') | replace(xvpn_samba_password.stdout | trim, '***') | replace('\n', ' | ') | truncate(1200)
```

### WR-04: DNS-заглушка падает на не-ASCII имени в запросе; счётчики циклов теряются

**File:** `extensions/molecule/shared/files/xvpn_spike_dns.py:41,116-125`
**Issue:** `parse_question` декодирует метки с `errors="replace"`, получая U+FFFD, а лог открыт с `encoding="ascii"`. `log.write(...)` бросает `UnicodeEncodeError`, процесс завершается (воспроизведено: метка `\xc3\xa9` даёт `'ascii' codec can't encode`). Один посторонний пакет в LAN-namespace роняет заглушку; systemd перезапускает её (`Restart=on-failure`), а счётчики `--cycle` (`rebind-ab`, `rebind-own` и др.) обнуляются. Тест на «два A-запроса на имя» и чередование ответов тогда даёт искажённое свидетельство без явной ошибки.
**Fix:** писать лог безопасно и не падать на плохом пакете:
```python
with open(args.log, "a", buffering=1, encoding="ascii", errors="backslashreplace") as log:
```
либо отбрасывать пакеты с не-ASCII метками в `parse_question` (`decode("ascii")` внутри `try/except UnicodeDecodeError: return None`).

### WR-05: привязка к логу узла по номеру строки уязвима к ротации s6-log

**File:** `extensions/molecule/spike-v11/tasks/c3_attempt.yml:16-19,50-52`; `c3.yml:268-278,340-343`; `c1.yml:71-76`
**Issue:** границы окна берутся как `wc -l /var/log/xray/current` до запроса и `tail -n +N` после. `current` — файл s6-log, который ротируется по размеру. Если ротация случится между замером смещения и чтением (матрица из 33 ячеек на уровне `info` пишет много строк), `tail -n +N` вернёт пустой или обрезанный вывод. Блок-классификатор тогда отдаёт `no-entry`/`none`, а негативная ячейка выглядит как провал «блок не наблюдался» (или, наоборот, окно теряет блок-строку). Заметьте: недетерминированно, зависит от размера ротации в образе узла; в представленном коде проверка того, что `current` не ротировался, отсутствует.
**Fix:** привязываться к метке времени (TAI64N или временной метке Xray) вместо номера строки, либо проверять, что размер `current` не уменьшился между замерами, и считать ячейку «harness»-провалом при ротации:
```yaml
# запомнить и сверить size: podman exec remnanode stat -c %s /var/log/xray/current
```

### WR-06 (necessity): rootless-остатки в `samba.yml` после перехода на root podman

**File:** `extensions/molecule/spike-v11/tasks/samba.yml:60-107,115-122`
**Category:** necessity
**Issue:** заголовок файла (стр. 5-8) фиксирует решение D-16: фикстура запускается под root podman. `podman build` и `podman run` выполняются от root (`become: true` из `verify.yml`, без `--user`), но задачи по-прежнему создают пользователя `spk-samba`, проверяют `/etc/subuid`/`/etc/subgid` (grep без `failed_when: false`, то есть отсутствие записи уронит часть), включают linger и ждут `/run/user/<uid>`. Всё это относится к rootless-варианту, от которого отказались (доказательство: `argv: [podman, run, -d, ...]` без `--user`/`become_user`, комментарий стр. 5-8). Стр. 115 упоминает TMPDIR, который нигде не задаётся. Имя утверждения `provision_rootless_ok` вводит в заблуждение. Задачи могут уронить часть на `grep` по subuid на образе без записи, не имея отношения к root-запуску.
**Fix:** убрать создание пользователя, subuid/linger/runtime-dir задачи и устаревший комментарий; хранить файлы в `/var/lib/xvpn-spike/private/samba/`; переименовать утверждение в `provision_ok` (с обновлением `verify`/решений плана 10, если они на него ссылаются).

### WR-07 (necessity): `concurrency` с `run_id` в группе ничего не делает

**File:** `.github/workflows/molecule-spike-v11.yml:44-47`
**Category:** necessity
**Issue:** группа `${{ github.workflow }}-${{ github.run_id }}` уникальна для каждого запуска, поэтому ограничение никогда не срабатывает: `cancel-in-progress: false` не нужен, а комментарий («Parallel dispatches must not cancel each other») описывает поведение, которого блок не обеспечивает (параллельные запуски и так независимы). Блок создаёт ложное впечатление защиты.
**Fix:** удалить блок `concurrency` или использовать общую группу без `run_id` с `cancel-in-progress: false`, если нужна именно сериализация.

## Info

### IN-01: `build_profile_smoke.yml` нигде не подключён

**File:** `extensions/molecule/spike-v11/tests/build_profile_smoke.yml:1-3`
**Issue:** заголовок говорит, что файл «keeps a CI run from being spent on a broken task file», но ни `scripts/check.sh`, ни один workflow на него не ссылаются (поиск по репозиторию без `.planning` и `.git` даёт ноль совпадений). Утверждение ничем не обеспечено, регрессия `build_profile.yml` будет обнаружена только на дорогом прогоне двух VM.
**Fix:** добавить запуск `ansible-playbook extensions/molecule/spike-v11/tests/build_profile_smoke.yml` в `scripts/check.sh`, либо убрать утверждение из комментария.

### IN-02: проверка «копия узла в converge.yml не расходится с продуктом» не автоматизирована

**File:** `extensions/molecule/spike-v11/converge.yml:5-8`
**Issue:** комментарий обещает, что дрейф сверяется и «cannot diverge silently», но сверка была разовой проверкой плана 06-01 (сейчас копия совпадает с `playbooks/node.yml`, кроме `module_defaults`). В CI ничего не сравнивает файлы.
**Fix:** добавить в `scripts/check.sh` сравнение `diff` с нормализацией блока `module_defaults`, либо смягчить формулировку комментария.

### IN-03: `parts` принимает любое имя файла из `tasks/`

**File:** `extensions/molecule/spike-v11/verify.yml:39-45`; `.github/workflows/molecule-spike-v11.yml:76`
**Issue:** проверка `tasks/<name>.yml is file` пропускает служебные файлы (`part`, `client`, `build_profile`, `c3_apply`, `fixtures_node` и т.д.). `parts=part` запускает `part.yml` из самого себя (рекурсия до лимита include), остальные запускаются без входных переменных. Инъекции путей нет (регулярка `[a-z0-9]+`), поэтому только удобство и устойчивость.
**Fix:** явный список допустимых частей: `that: item in ['c1','c3','c10','c7','secondary','c7load','samba']`.

### IN-04: `enable_wait_seconds` не равен реальной границе ожидания

**File:** `extensions/molecule/spike-v11/tasks/secondary_wait.yml:25-26`; `secondary.yml:8-19`
**Issue:** границы ожидания записываются как 180 с, но `retries = 180 // 5 = 36` попыток по `--max-time 8` плюс `delay 5` дают до ~8 минут. Записанное в `secondary.json` значение занижает реальную границу, а сообщение harness-проверки ссылается на «bounded wait 180 s».
**Fix:** считать `retries` как `wait // (delay + max_time)` либо записывать фактическую верхнюю границу.

### IN-05: прочие мелкие дефекты хелперов и фикстуры

**File:** `extensions/molecule/shared/files/xvpn_spike_stream.py:run_meter` (конец функции); `xvpn_spike_ldap.py:cmd_probe`; `samba-ad/entrypoint.sh:20`
**Issue:**
- `run_meter`: `still_down` выставляется только когда `t_first_ok_after is None`, поэтому второй разрыв, после которого поток так и не восстановился, не отражён (метр измеряет только первый разрыв).
- `xvpn_spike_ldap.py`: результат `accountexpires_is_never(...)` отбрасывается (вызов без эффекта; считается лишь наличие атрибута); после `except ldap.SERVER_DOWN` ветка `isinstance(exc, (CONNECT_ERROR, SERVER_DOWN))` частично недостижима, а «отказ» по чужому CA неотличим от недоступного сервера.
- `entrypoint.sh`: провижининг пропускается, если есть `sam.ldb`, а именованный том `xvpn-samba-data` переживает повторный `podman run`; при повторе на той же VM новый случайный пароль не совпадёт с паролем в БД, и привязка упадёт. Частично проваленный provision тоже оставит `sam.ldb`.
**Fix:** проставлять `still_down` и для повторного разрыва; убрать мёртвый вызов или использовать его результат; удалять том (`podman volume rm xvpn-samba-data`) перед запуском или хранить маркер «provision done» вместо проверки `sam.ldb`.

---

_Reviewed: 2026-12-09_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
