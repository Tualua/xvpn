---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
fixed_at: 2026-11-30T15:30:00Z
review_path: /workspaces/xvpn/.planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-REVIEW.md
iteration: 1
findings_in_scope: 4
fixed: 4
skipped: 0
status: all_fixed
---

# Phase 4: Code Review Fix Report

**Fixed at:** 2026-11-30T15:30:00Z
**Source review:** /workspaces/xvpn/.planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-REVIEW.md (incremental review of fixes 655a3fc, 79bb3aa, ec45671)
**Iteration:** 1

**Summary:**
- Findings in scope: 4 (WR-06, WR-07, IN-07, IN-08; fix_scope all)
- Fixed: 4
- Skipped: 0

The counts above cover this pass only. Entries marked "(earlier pass)" under Fixed Issues (WR-01..WR-05, IN-01..IN-06) were fixed and committed in earlier passes. They are carried forward so that the per-finding ledger keeps them.

**Marker guarantees kept:** the marker is still created before any Panel write (profile POST/PATCH, node create/PATCH). It is still removed only after a confirmed re-sync (`wait_applied` returned). Nothing is written or removed in check mode. An unchanged run without a marker still sends no restart and stays changed=0. The existing WR-05/IN-05 marker tests pass unchanged.

**Verification location:** all edits and commits were made in the main checkout, on `main`. No worktree was used, because the orchestrator asked for the main working tree. The local gate `bash scripts/check.sh` (ansible-lint, yamllint, argument_specs, check_no_log, unit tests against the fake Panel, syntax-check, collection build) passed after each of the four commits (rc=0, `unit: OK`, `check.sh: OK`). Its only lint output is the two existing `jinja[spacing]` warnings in `roles/edge/tasks/decoy.yml`, which do not fail the gate. gitleaks is not installed locally; CI enforces it. Molecule cannot run in this container (no podman, no VMs). Nothing was pushed and no CI run was dispatched.

**Verified locally:**
- WR-06: the new unit tests fail on the old code (FileExistsError from the simulated race, 16 parallel threads, a symlink accepted) and pass on the fix.
- WR-07: the new unit test fails on the old code and passes on the fix.
- IN-07: the rendered paths for `de.1`, `de-1`, `de 1`, `-x`, `..`, `a/b` and `node-1` were checked with a throwaway playbook. All are distinct and contain only `[A-Za-z0-9_-]` after the `node-` prefix.
- IN-08: the new assert was run against `''`, `/`, `///`, `relative/dir`, `/var/lib/../etc`, `/var/./lib` and null (all refused) and against `/var/lib/xvpn-node-sync`, `/var/lib/xvpn-node-sync/` and `/srv/..x/a` (all accepted).

**Needs the VM run (molecule-node-vm, orchestrator):**
- The marker on a real Panel host under SELinux enforcing, with the new file name `node-<tag>-<sha256>.pending` in `/var/lib/xvpn-node-sync`.
- A multi-node first install (several nodes delegating to one Panel host in parallel) completes without a marker-directory error. The unit tests model this race; only the VM exercises it for real.
- The new `Node | validate the pending-apply marker directory` assert passes with the scenario values (default directory).
- Idempotence converge stays changed=0. The side_effect assertions `not xvpn_node_registration.changed` hold.

## Fixed Issues

### WR-06: Concurrent first runs of several nodes race on creating the marker directory

**Files modified:** `plugins/module_utils/remnawave.py`, `plugins/modules/remnawave_config_profile.py`, `tests/unit/test_client.py`
**Commit:** 2614c68
**Status:** fixed
**Applied fix:** `mark_apply_pending` drops the `isdir` check before `makedirs`. It now calls `os.makedirs(directory, 0o700, exist_ok=True)`, which is race-free because an existing directory is not an error. After that it refuses (`OSError ENOTDIR`) when the path is a symlink or not a directory, because the module runs as root. The module documentation states both behaviors.
**Tests:** these were added to `ApplyPendingMarkerTest` in `tests/unit/test_client.py`:
- `test_directory_created_by_a_concurrent_run_is_not_an_error` deterministically reproduces the race: a wrapped `os.makedirs` lets "another worker" create the directory first.
- `test_parallel_first_runs_all_write_their_marker` starts 16 threads behind a barrier.
- `test_symlinked_directory_is_refused` and `test_file_in_place_of_the_directory_is_refused` cover the refusals.

On the old code the first three fail (FileExistsError [Errno 17], an error collected from the threads, and a symlink that was accepted).

### WR-07: `changed` reports a completed pending apply when nothing was completed (`wait_connected: false`, not check mode)

**Files modified:** `plugins/modules/remnawave_node.py`, `tests/unit/test_node.py`
**Commit:** 023be9a
**Status:** fixed: requires human verification (logic change in `changed` semantics)
**Applied fix:** `completes = pending and (module.check_mode or p["wait_connected"])`, followed by `exit_json(changed=changed or completes, ...)`. In check mode a present marker still reports changed whatever `wait_connected` is; the role runs check mode with `wait_connected: false`. With `wait_connected` false outside check mode, the marker is kept and does not set changed. The `apply_pending_file` option text and the `changed` return documentation now state this. Role behavior is unchanged, because outside check mode the role always waits.
**Tests:** `test_pending_marker_without_wait_completes_nothing_and_is_not_a_change`. With a marker present, no wait and an unchanged node, two runs both return changed=false, send no write and no restart, and keep the marker. Check mode still reports changed. The test fails on the old code.

### IN-07: Marker file is keyed by the sanitized tag, not by the Panel-unique node name

**Files modified:** `roles/node/vars/main.yml`, `roles/node/meta/argument_specs.yml`, `README.md`
**Commit:** c9d107c
**Status:** fixed
**Applied fix (chosen approach: key by an injective encoding of the node name):** `xvpn_node_apply_pending_file` is now `<dir>/node-<xvpn_node_tag_sanitized[:64]>-<xvpn_node_name | hash('sha256')>.pending`:
- The sha256 of the Panel node name, which is unique in the Panel, separates `de.1`, `de-1` and `de 1`.
- The sanitized tag stays as a readable prefix, so operators can find the file.
- The fixed `node-` prefix keeps a leading `-` out, and both parts use only `[A-Za-z0-9_-]`, so the name contains no `/` and no `..`.
- A trailing `/` of the directory is stripped.

The payload check alternative was not used. The profile module does not know the node name, so a payload match would need a second identity in the marker, while a collision-free file name removes the shared-marker case outright. The choice is documented in vars/main.yml, argument_specs and the README.
**Note:** a marker left under the old `<tag>.pending` name, written by an unreleased build of this phase, is no longer read. No release ever shipped that name.

### IN-08: An empty `xvpn_node_panel_pending_dir` puts markers into `/` instead of disabling them

**Files modified:** `roles/node/tasks/main.yml`, `roles/node/meta/argument_specs.yml`, `roles/node/defaults/main.yml`, `README.md`
**Commit:** e9e5228
**Status:** fixed
**Applied fix (chosen option: refuse in the role):** a new `Node | validate the pending-apply marker directory` assert runs with `xvpn_node_register`, which also covers decommission because decommission requires `xvpn_node_register`. It requires a non-empty absolute path that is not `/` after stripping trailing slashes and contains no `.` or `..` component (`search('/[.][.]?/')`, with no backslashes, following the role convention). The role always keeps the marker and cannot disable it. The module keeps its documented "empty disables the marker" for direct module users, so the two do not conflict: the role never passes an empty path. The choice is documented in argument_specs, defaults and the README.

### WR-05: Failed apply confirmation is never retried — a re-run reports success while the node may still run the old profile

(earlier pass)
**Files modified:** `plugins/module_utils/remnawave.py`, `plugins/modules/remnawave_config_profile.py`, `plugins/modules/remnawave_node.py`, `roles/node/tasks/register.yml`, `roles/node/tasks/decommission.yml`, `roles/node/defaults/main.yml`, `roles/node/vars/main.yml`, `roles/node/meta/argument_specs.yml`, `README.md`, `tests/unit/test_config_profile.py`, `tests/unit/test_node.py`
**Commit:** 655a3fc
**Applied fix:** a pending-apply marker on the Panel host. It is created atomically before any profile or node write and removed by `remnawave_node` only after a confirmed re-sync. A run interrupted in between re-syncs the node on the next run and reports changed. The role variable is `xvpn_node_panel_pending_dir`. Panel 3.4.11 has no field that proves which profile a node runs (checked against upstream).
**Status:** fixed: requires human verification (logic change; VM run needed).

### IN-05: Unit tests do not model the race they claim to pin

(earlier pass)
**Files modified:** `tests/unit/fake_panel.py`, `tests/unit/test_node.py`
**Commit:** 79bb3aa
**Applied fix:** the fake Panel models the 3.4.11 start-job contract. A job reads the profile when it starts. A restart is merged or dropped while a START_NODE job exists. A profile PATCH starts profile jobs that are rejected while another job runs. Every job end clears `isConnecting`. A `job_log` records the order. Three race tests pin the order.
**Status:** fixed

### IN-06: Budgets of 1 or 2 retries make a changed run fail by construction

(earlier pass)
**Files modified:** `plugins/modules/remnawave_node.py`, `roles/node/tasks/main.yml`, `roles/node/meta/argument_specs.yml`, `README.md`, `tests/unit/test_node.py`
**Commit:** ec45671
**Applied fix:** with `wait_connected`, `remnawave_node` refuses `wait_retries < 3` and a negative `wait_delay` before any request. The role asserts `xvpn_node_connect_retries >= 3` and `xvpn_node_connect_delay >= 0`.
**Status:** fixed

### WR-01: resolv.conf nameserver, совпадающий с объявленным LAN DNS-сервером, ломает регистрацию

(earlier pass)
**Files modified:** `plugins/filter/node_lan.py`, `tests/unit/test_node_lan.py`
**Commit:** 51506de
**Applied fix:** `_lan_dns_errors` reports an early, explicit error when a declared LAN DNS server is also a resolv.conf nameserver. Unit test `test_server_equal_to_resolv_conf_nameserver` added.
**Status:** fixed: requires human verification (logic change in validation).

### WR-02: Нет защиты от `xvpn_node_inbound_tag == dns_tag` (клиентский трафик попадает в правило DNS-DIRECT выше own BLOCK)

(earlier pass)
**Files modified:** `plugins/modules/remnawave_config_profile.py`, `roles/node/tasks/main.yml`, `tests/unit/test_config_profile.py`
**Commit:** 031baaf
**Applied fix:** the inbound-tag assert rejects `xvpn-dns`; `enforce_dns` in the module refuses any desired config with an inbound carrying the dns tag. Unit test `test_inbound_with_dns_tag_fails` added.
**Status:** fixed: requires human verification.

### WR-03: Валидатор допускает LAN-диапазоны link-local и CGNAT (169.254.0.0/16, 100.64.0.0/10), включая metadata-эндпоинты облака

(earlier pass)
**Files modified:** `plugins/filter/node_lan.py`, `tests/unit/test_node_lan.py`
**Commit:** 048ba9c
**Applied fix:** 169.254.0.0/16 added to the forbidden LAN ranges; 100.64.0.0/10 stays allowed. Tests: `test_link_local_metadata_overlap`, `test_cgnat_stays_allowed`.
**Status:** fixed: requires human verification.

### WR-04: Отрицательные molecule-кейсы проверяют только имя переменной в сообщении, поэтому могут проходить по постороннему отказу

(earlier pass)
**Files modified:** `extensions/molecule/node/verify.yml`
**Commit:** 86fc5ff
**Applied fix:** each of the nine node-lan-* negative cases also requires its specific reason substring; DNS cases pass `xvpn_node_dns_upstreams_resolved` explicitly.
**Status:** fixed: requires human verification (CI).

### IN-01: nameserver с IPv6 zone id попадает в profile как невалидный CIDR

(earlier pass)
**Files modified:** `plugins/filter/node_lan.py`, `tests/unit/test_node_lan.py`
**Commit:** fc528e3
**Applied fix:** `_lan_dns_errors` rejects a resolv.conf nameserver that contains `%` (IPv6 zone id) with an explicit message. Unit test `test_upstream_with_zone_id_fails` added.
**Status:** fixed: requires human verification (logic change in validation).

### IN-02: `node_own_cidrs` падает трассировкой при нестандартных фактах

(earlier pass)
**Files modified:** `plugins/filter/node_lan.py`, `tests/unit/test_node_lan.py`
**Commit:** ee61003
**Applied fix:** parsing of `all_ipv4_addresses`, `all_ipv6_addresses` and per-interface `ipv6` entries is wrapped; a bad value or a missing `address`/`prefix` key raises `AnsibleFilterError` naming the interface or the value. Unit tests: `test_bad_ipv4_fact_is_a_filter_error`, `test_ipv6_entry_without_address_is_a_filter_error`, `test_bad_ipv6_address_is_a_filter_error`.
**Status:** fixed: requires human verification (error-handling change).

### IN-03: 100.64.0.0/10 (CGNAT) остаётся допустимым LAN-диапазоном без документации риска

(earlier pass)
**Files modified:** `README.md`, `roles/node/meta/argument_specs.yml`, `roles/node/defaults/main.yml`
**Commit:** dd334f8
**Applied fix:** the range stays allowed (deliberate, pinned by `test_cgnat_stays_allowed`); README, argument_specs and defaults document that CGNAT may hold cloud metadata endpoints, so the narrowest prefix of the real LAN should be declared.
**Status:** fixed

### IN-04: Сообщение об overlap объединяет три диапазона, а кейс node-lan-cidr-loopback проверяет подстроку 'overlaps the loopback'

(earlier pass)
**Files modified:** `plugins/filter/node_lan.py`, `extensions/molecule/node/verify.yml`, `tests/unit/test_node_lan.py`
**Commit:** ce529e2
**Applied fix:** `_NO_LAN_V4` pairs each range with its own description, so the message names the exact range; the molecule case `node-lan-cidr-loopback` matches `overlaps the loopback range 127.0.0.0/8`.
**Status:** fixed

---

_Fixed: 2026-11-30T15:30:00Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
