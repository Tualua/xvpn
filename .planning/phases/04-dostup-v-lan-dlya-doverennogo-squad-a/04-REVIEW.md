---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
reviewed: 2026-11-30T14:00:00Z
depth: standard
files_reviewed: 13
files_reviewed_list:
  - README.md
  - plugins/module_utils/remnawave.py
  - plugins/modules/remnawave_config_profile.py
  - plugins/modules/remnawave_node.py
  - roles/node/defaults/main.yml
  - roles/node/meta/argument_specs.yml
  - roles/node/tasks/decommission.yml
  - roles/node/tasks/main.yml
  - roles/node/tasks/register.yml
  - roles/node/vars/main.yml
  - tests/unit/fake_panel.py
  - tests/unit/test_config_profile.py
  - tests/unit/test_node.py
findings:
  critical: 0
  warning: 2
  info: 2
  total: 4
  necessity: 0
status: issues_found
---

# Phase 4: Code Review Report (incremental, fixes 655a3fc, 79bb3aa, ec45671)

**Reviewed:** 2026-11-30T14:00:00Z
**Depth:** standard
**Files Reviewed:** 13
**Status:** issues_found

## Summary

Рассмотрен диапазон `a21a2f0..HEAD`: маркер незавершённого применения (WR-05), модель гонки стартовых заданий в fake Panel (IN-05) и нижняя граница бюджета ожидания (IN-06).

Порядок операций с маркером корректен. `remnawave_config_profile` пишет маркер после проверки на отсутствие изменений и после выхода в check mode, но до POST/PATCH. `remnawave_node` пишет его до своего create/PATCH. Удаляется маркер только после успешного `wait_applied`; при любом `fail_json` внутри ожидания он остаётся. Промежуточная задача squad не пишет ничего, что требовало бы пересинхронизации ноды. Запись атомарна (`mkstemp` + `fsync` + `os.replace`), поэтому символическая ссылка на месте маркера заменяется, а не разыменовывается, и `os.remove` ссылку тоже не разыменовывает. Имя файла берётся из `xvpn_node_tag_sanitized` (`[A-Za-z0-9_-]`), так что `/` и `..` в путь не попадают. Каталог `/var/lib/xvpn-node-sync` получает `var_lib_t`, модуль работает от root через `delegate_to`. Неизменённый прогон без маркера даёт changed=0 и не шлёт restart. Check mode маркер не пишет и не удаляет. Decommission удаляет маркер вместе с нодой; маркер, оставшийся от удалённой ноды, при повторной регистрации того же имени вызывает лишь безвредный повторный restart. Мутационная проверка из отчёта о фиксах (удаление `or pending` ломает 3 теста) согласуется с тестами `test_failed_confirmation_keeps_the_marker_and_the_next_run_re_syncs` и `test_interrupted_run_with_a_stale_job_re_syncs_on_the_next_run`.

Найдено: гонка TOCTOU при создании каталога маркера, когда несколько нод одновременно делегируют задачи на хост Panel (воспроизведена), отчёт `changed` модуля расходится с его документацией при `wait_connected: false`, плюс два замечания уровня Info (коллизия имени маркера и пустой `xvpn_node_panel_pending_dir`).

## Warnings

### WR-06: Concurrent first runs of several nodes race on creating the marker directory

**File:** `plugins/module_utils/remnawave.py:275-276`
**Issue:** `mark_apply_pending` checks `os.path.isdir(directory)` and then calls `os.makedirs(directory, 0o700)` without `exist_ok`. The role runs the profile task of every node host in parallel (linear strategy, forks), and every one of those tasks is delegated to the same Panel host. On the first deployment the directory does not exist and each new node creates its profile, so all of them reach this code at nearly the same moment. A worker that passed the `isdir` check after another worker created the directory gets `FileExistsError`. The module turns that into `fail_json("cannot write the pending-apply marker ...")` and the node's registration fails on a fresh install. The failure is spurious: a re-run succeeds. Reproduced by making `isdir` return False for a directory that already exists, which gives `FileExistsError [Errno 17] File exists`. The window is short, but it opens exactly on the multi-node first install that the README documents.
**Fix:** Make directory creation idempotent and race-free:
```python
directory = os.path.dirname(path) or "."
try:
    os.makedirs(directory, 0o700)
except OSError as exc:
    if exc.errno != errno.EEXIST or not os.path.isdir(directory):
        raise
```
(or `os.makedirs(directory, 0o700, exist_ok=True)`, since the targets run Python 3.12). Add a unit test that pre-creates the directory between the check and the creation, for example by patching `os.path.isdir` the way the reproduction above does.

### WR-07: `changed` reports a completed pending apply when nothing was completed (`wait_connected: false`, not check mode)

**File:** `plugins/modules/remnawave_node.py:383-391` (docs at lines 79-86 and 121-125)
**Issue:** The return documentation says `changed` is true "when a pending apply of an earlier run was completed (or would be, in check mode)". However, `module.exit_json(changed=changed or pending, ...)` also returns `changed=True` when `wait_connected` is false outside check mode. In that case the module requests no re-sync, does not remove the marker and completes nothing. A direct user of the public module who reconciles without waiting therefore gets `changed=True` on every run for as long as the marker exists. The marker is never cleared on that path, so the task never becomes idempotent, and the result contradicts the documented contract. The role is not affected, because outside check mode it always passes `wait_connected: true`. No unit test covers this combination. `test_node_write_leaves_the_marker_until_confirmed` reports changed only because of its own PATCH.
**Fix:** Count the marker only where the apply is completed, or would be completed in check mode:
```python
completes = pending and (module.check_mode or p["wait_connected"])
module.exit_json(changed=changed or completes, ...)
```
In check mode the role passes `wait_connected: false`, so the check-mode branch must not depend on `wait_connected`. The expression above keeps that behaviour. Alternatively, document that `changed` reflects the existence of the marker whenever `wait_connected` is false. Add a test: marker present, `wait_connected` false, unchanged node, no check mode.

## Info

### IN-07: Marker file is keyed by the sanitized tag, not by the Panel-unique node name

**File:** `roles/node/vars/main.yml:8`
**Issue:** `xvpn_node_apply_pending_file` uses `xvpn_node_tag_sanitized`, which maps different Panel node names to one file, for example `de.1` / `de-1` / `de 1`. The profile name keeps spaces (`xvpn_node_name_sanitized`), and `xvpn_node_inbound_tag` can be overridden. So the operator can make two such nodes valid in the Panel while they still share one marker. Node A's successful re-sync then removes the marker that node B's interrupted run left behind, and B's unconfirmed profile change is lost silently, which brings back the WR-05 gap for B. `remnawave_node` never reads the marker's payload (`{"node": name}`), so it cannot detect a marker that belongs to another node. The fix report accepts this residual risk only for the default inbound tags.
**Fix:** Derive the file name from an injective encoding of `xvpn_node_name` (for example `xvpn_node_name | hash('sha1')` or a reversible escape), or store the node name in the payload and have `remnawave_node` refuse or ignore a marker whose `node`/`profile` does not match.

### IN-08: An empty `xvpn_node_panel_pending_dir` puts markers into `/` instead of disabling them

**File:** `roles/node/vars/main.yml:8`, `roles/node/meta/argument_specs.yml:64-71`
**Issue:** The module documents "Empty disables the marker". The role, however, always builds `"{{ xvpn_node_panel_pending_dir }}/{{ tag }}.pending"`. An operator who sets the directory to `""` to turn the feature off therefore gets `/<node>.pending` written as root into the root directory of the Panel host, and the role spec does not reject it.
**Fix:** Either reject an empty value in the `Node | validate the Panel wait budget` assert (`xvpn_node_panel_pending_dir | length > 0` and absolute), or map an empty directory to an empty `xvpn_node_apply_pending_file` (`{{ (xvpn_node_panel_pending_dir ~ '/' ~ xvpn_node_tag_sanitized ~ '.pending') if xvpn_node_panel_pending_dir else '' }}`) and document that this disables the recovery.

---

_Reviewed: 2026-11-30T14:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
