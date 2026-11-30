---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
reviewed: 2026-11-30T12:00:00Z
depth: standard
files_reviewed: 6
files_reviewed_list:
  - extensions/molecule/node-vm/verify.yml
  - plugins/modules/remnawave_node.py
  - roles/node/meta/argument_specs.yml
  - roles/node/tasks/register.yml
  - tests/unit/fake_panel.py
  - tests/unit/test_node.py
findings:
  critical: 0
  warning: 1
  info: 2
  total: 3
  necessity: 0
status: issues_found
---

# Phase 4: Code Review Report (incremental, fix 4564c50)

**Reviewed:** 2026-11-30T12:00:00Z
**Depth:** standard
**Files Reviewed:** 6
**Status:** issues_found

## Summary

Рассмотрен фикс 4564c50 (`wait_applied`). Сам алгоритм ожидания корректен: базовая точка `lastStatusChange` берётся только при `isConnected && !isConnecting`, поэтому любое задание, завершившееся позже, стартовало после PATCH и читает новый профиль. Цикл ограничен `wait_retries`, лишних запросов в неизменённом прогоне нет (changed=0 без restart), в check mode ожидание пропускается, токен API в диагностике не выводится. Найден один пробел восстановления (повторный запуск после сбоя подтверждения) и два замечания к тестам и граничным значениям.

## Warnings

### WR-05: Failed apply confirmation is never retried — a re-run reports success while the node may still run the old profile

**File:** `roles/node/tasks/register.yml:61`
**Issue:** `wait_applied: "{{ xvpn_node_profile is changed }}"` ties the re-sync to the single run in which the profile PATCH happened. If that run fails after the PATCH (the module's own timeout "did not confirm the current config profile", a failure in the squad task, a lost SSH connection, Ctrl-C), the next run sees the profile unchanged and the node unchanged. `wait_applied` is then false, no restart is requested and the role returns green. The Panel's start job that read the old profile can have been the one that finished last, and nothing corrects it (health check ignores connected nodes, per the debug record). This is the original defect (old LAN access stays open after a successful playbook) reproduced on the second run, and it breaks the "re-run converges" expectation.
**Fix:** Do not rely on the in-run `changed` flag alone. Either persist a marker on the Panel host when the profile changed and clear it only after a confirmed `wait_applied` (for example a small state file next to the token, removed after the node task succeeds), or let the module decide itself: compare the node's `lastStatusChange` with the profile's `updatedAt` and re-sync when the last finished start predates the last profile update.
```yaml
# sketch: confirm when the last finished start is older than the profile revision
wait_applied: "{{ xvpn_node_profile is changed or xvpn_node_apply_pending | default(false) }}"
```

## Info

### IN-05: Unit tests do not model the race they claim to pin

**File:** `tests/unit/fake_panel.py:262-267`, `tests/unit/test_node.py:149-152,157-160`
**Issue:** The fake snapshots the profile at job completion (`self.applied[key] = deepcopy(profile["config"])`), not at job start, and no test PATCHes the profile or runs a job that read the old one. `assertEqual(fake.applied[...], config_profiles[0]["config"])` therefore holds for any job and does not distinguish "read after the change" from "read before". `assertGreater(first_restart, 0)` in the in-flight test is also weak (any GET before the POST satisfies it). The settle condition is covered only through `fake._stamp == 2`. The fake also merges a restart POST into a queued job but does not model `startNode` returning early while `isConnecting` (the request being dropped).
**Fix:** Record the profile when the job moves to the "connecting" state (first GET that decrements), let a test mutate the profile between that point and completion, and assert the module does not return on that job's `lastStatusChange`. Assert in the in-flight test that no restart POST precedes the stamp of the in-flight job.

### IN-06: Budgets of 1 or 2 retries make a changed run fail by construction

**File:** `plugins/modules/remnawave_node.py:179-199`, `roles/node/meta/argument_specs.yml:142-147`
**Issue:** The settle poll, the restart POST and the confirmation poll share one `retries` counter and the confirming poll comes only after a `delay` sleep. With `xvpn_node_connect_retries: 1` the loop does GET, POST and fails without ever observing the result; with 2 it succeeds only if the job finishes within one delay. `max(wait_retries, 1)` accepts these values and the role spec has no lower bound, so a changed run fails with a misleading "did not confirm" message.
**Fix:** Add `minimum: 3` for the role variable (or document the floor), or run one final GET after the last `time.sleep` before failing.

---

_Reviewed: 2026-11-30T12:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
