---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
fixed_at: 2026-11-30T09:21:43Z
review_path: /workspaces/xvpn/.planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-REVIEW.md
iteration: 1
findings_in_scope: 3
fixed: 3
skipped: 0
status: all_fixed
---

# Phase 4: Code Review Fix Report

**Fixed at:** 2026-11-30T09:21:43Z
**Source review:** /workspaces/xvpn/.planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-REVIEW.md (incremental review of fix 4564c50)
**Iteration:** 1

**Summary:**
- Findings in scope: 3 (WR-05, IN-05, IN-06; fix_scope all)
- Fixed: 3
- Skipped: 0

The counts above cover this pass only. Entries marked "(earlier pass)" under Fixed Issues (WR-01..WR-04, IN-01..IN-04) were fixed and committed before this pass and are carried forward so the per-finding ledger keeps them.

**Verification location:** all edits and commits were made in the main checkout, on `main`. No worktree was used: the orchestrator asked for the main working tree. The local gate `bash scripts/check.sh` (ansible-lint, yamllint, argument_specs, check_no_log, unit tests against the fake Panel, syntax-check, collection build) passed (rc=0, `unit: OK`, `check.sh: OK`) after each of the three commits. Its only lint output is the two existing `jinja[spacing]` warnings in `roles/edge/tasks/decoy.yml`, which do not fail the gate. gitleaks is not installed locally; CI enforces it. Molecule cannot run in this container (no podman, no VMs). Nothing was pushed and no CI run was dispatched.

**Needs the VM run (molecule-node-vm, orchestrator):**
- The marker on a real Panel host: the root-owned directory `/var/lib/xvpn-node-sync` (0700) and the `<node>.pending` file are created under SELinux enforcing on the delegated Panel task. The LAN-off and "LAN on again" legs must still block the LAN after the profile change.
- The idempotence converge still reports changed=0. The side_effect assertions `not xvpn_node_registration.changed` still hold for unchanged runs.
- The new `Node | validate the Panel wait budget` assert passes with the scenario values (default 30, and 3 in side_effect).
- Behavior change to watch: in a run that changes the profile, the registration task now reports `changed` (it completes the pending apply). No current molecule assertion expects it to be unchanged in such a run (checked by grep).

## Fixed Issues

### WR-05: Failed apply confirmation is never retried — a re-run reports success while the node may still run the old profile

**Files modified:** `plugins/module_utils/remnawave.py`, `plugins/modules/remnawave_config_profile.py`, `plugins/modules/remnawave_node.py`, `roles/node/tasks/register.yml`, `roles/node/tasks/decommission.yml`, `roles/node/defaults/main.yml`, `roles/node/vars/main.yml`, `roles/node/meta/argument_specs.yml`, `README.md`, `tests/unit/test_config_profile.py`, `tests/unit/test_node.py`
**Commit:** 655a3fc
**Status:** fixed: requires human verification (logic change; VM run needed)

**Panel-side signal: none is sound (checked against upstream `remnawave/backend` tag 3.4.11, fetched from GitHub raw):**
- `libs/contract/models/config-profile.schema.ts` exposes `updatedAt`. In `prisma/schema.prisma`, `ConfigProfiles.updatedAt` is `@updatedAt`, set by the backend when `updateConfigProfileTransactional` writes the profile. `libs/contract/models/nodes.schema.ts` exposes `isConnected`, `isConnecting`, `lastStatusChange`, `lastStatusMessage`, `updatedAt`, `xrayUptime` and `versions`. None of them is a config hash or a profile revision.
- In `src/queue/_nodes/processors/start-node.processor.ts`, a job first writes `isConnecting: true`, then reads the profile through `GetPreparedConfigWithUsersQuery`, calls `startXray` and only then writes `lastStatusChange: new Date()` with `isConnecting: false`. `start-all-nodes-by-profile.processor.ts` follows the same order and does not check `isConnecting`.
- So a job that read the profile before the PATCH and ended after it has `lastStatusChange > updatedAt`. That is exactly the interleaving that leaks: a run that follows an interrupted one would see "applied" and skip the re-sync. Comparing `lastStatusChange` with the profile `updatedAt` is a necessary condition but not a sufficient one. Both sides are Panel clocks, so the clock source is not the problem: the semantics are. `node.updatedAt` changes on every `UpdateNodeCommand`, so it also marks only the end of the last job. `xrayUptime` comes from the node's cache and resets only when Xray restarts, which happens only when the config hash changes. It is wrong both ways: a stale job after a remnanode restart starts Xray anew on the old config, and a change that leaves the hash unchanged never restarts it.

**Chosen alternative (the safest one available):** a pending-apply marker on the Panel host, managed by the modules themselves so that the order of operations holds:
- `remnawave_config_profile` takes a new `apply_pending_file`. It creates the marker atomically (file 0600, a missing parent directory 0700) before the POST or PATCH of the profile, so an interruption at any point after the Panel accepted the write leaves the marker behind. Nothing is written in check mode, for an unchanged profile or for `absent`. If the marker cannot be written, the module fails before the write.
- `remnawave_node` takes the same option. It creates the marker before its own create or PATCH. While the marker exists it re-syncs the node exactly like `wait_applied` (settle, non-forced restart, observed job end). It removes the marker only after that confirmation. A failed or interrupted wait keeps it. With `wait_connected` false or in check mode the marker is kept. `absent` removes it.
- The role adds `xvpn_node_panel_pending_dir` (default `/var/lib/xvpn-node-sync`). The directory is outside `/var/lib/xvpn`, whose file context is made equivalent to `/home`. The internal `xvpn_node_apply_pending_file` is `<dir>/<xvpn_node_tag_sanitized>.pending`. The role passes it to the profile task, the node task and the decommission node task. `wait_applied: xvpn_node_profile is changed` stays as belt and braces.

**`changed` semantics (stated and justified):** the node task reports `changed` when it completed a pending apply. In that case the module removed the marker and requested a start that may restart Xray if the config hash differs, so the run did corrective work. The same holds in the normal run that changes the profile: the marker was written by the profile task in that run, and that run is changed anyway. A run without a marker sends no restart and stays changed=0, so idempotence holds: the run after a completed re-sync finds no marker. In check mode a present marker reports `changed` without any write.

**Residual risk:** the marker lives on the Panel host. A rebuilt Panel host loses it, but such a run reconciles the profile anyway. Two node names that differ only in characters outside `[A-Za-z0-9_-]` share a marker file. Their default inbound tags collide too, so such a pair already conflicts. The blind spot from the debug record (three overlapping jobs) is unchanged.

**Tests:** `test_apply_pending_marker_is_written_before_the_patch_only` (the profile module writes no marker when unchanged or in check mode, the marker exists when a refused PATCH arrives, and its modes are 0600/0700). In `test_node.py`: `test_failed_confirmation_keeps_the_marker_and_the_next_run_re_syncs` (run 1 times out, run 2 with an unchanged profile re-syncs and reports changed, run 3 sends nothing and is changed=0), `test_node_write_leaves_the_marker_until_confirmed`, `test_pending_marker_in_check_mode_reports_changed_and_keeps_it`, `test_absent_removes_the_marker`. Mutation: dropping the marker trigger (`or pending`) fails 3 tests, among them the race test `test_interrupted_run_with_a_stale_job_re_syncs_on_the_next_run` added under IN-05.

### IN-05: Unit tests do not model the race they claim to pin

**Files modified:** `tests/unit/fake_panel.py`, `tests/unit/test_node.py`
**Commit:** 79bb3aa
**Status:** fixed

**Applied fix:** the fake Panel now models the 3.4.11 start-job contract:
- A START_NODE job reads the profile when it starts. That is the first status GET after it was queued, or `start_job()` for a job that is already in flight. The fake keeps that snapshot in `applied` when the job ends.
- A restart POST while a START_NODE job of the node exists is a no-op: merged when the job is queued, dropped when it is active. This models the BullMQ jobId `START_NODE-<uuid>` (`nodes-queues.service.ts`).
- A config PATCH of a profile starts a profile job on every node of that profile. While another job of the node runs, the node rejects it with 'Request already in progress'.
- Every job end clears `isConnecting`, even while another job of the node still runs.
- `job_log` records the order of requests, starts and ends.

**Tests:**
- `test_a_stale_start_job_that_ends_last_is_not_taken_as_the_apply`: a stale job reads the old profile, the PATCH is rejected, the stale job ends last. The test asserts that the new profile is applied and pins the exact order.
- `test_a_stale_start_job_still_running_after_the_connected_wait_is_not_taken_as_the_apply`: the node still looks connected while the stale job runs. The test asserts that no restart is dropped and that the first restart comes after the stale job ended.
- `test_interrupted_run_with_a_stale_job_re_syncs_on_the_next_run`: links the race to WR-05.
- The existing in-flight test now asserts the full `job_log` instead of `assertGreater(first_restart, 0)`.

**Mutation check (tests/unit/test_node.py, 24 tests at that commit):**
- Removing the re-sync call fails 10 tests and errors 2, among them all three race tests.
- Dropping the settle condition (restart requested while a job is connecting) fails `test_a_stale_start_job_still_running_after_the_connected_wait_is_not_taken_as_the_apply` and `test_wait_applied_lets_an_in_flight_start_job_settle_first`.
- Dropping the marker trigger fails 3 tests.

The module was restored after each mutation; `git diff` was empty before the commit.

### IN-06: Budgets of 1 or 2 retries make a changed run fail by construction

**Files modified:** `plugins/modules/remnawave_node.py`, `roles/node/tasks/main.yml`, `roles/node/meta/argument_specs.yml`, `README.md`, `tests/unit/test_node.py`
**Commit:** ec45671
**Status:** fixed

**Applied fix:**
- With `wait_connected`, `remnawave_node` refuses `wait_retries` below 3 before any Panel request. The message is "wait_retries must be at least 3 with wait_connected ... raise xvpn_node_connect_retries". It also refuses a negative `wait_delay`.
- The role asserts `xvpn_node_connect_retries >= 3` and `xvpn_node_connect_delay >= 0` in its validation block (`Node | validate the Panel wait budget`, only with `xvpn_node_register`).
- Role argument_specs has no `minimum` key, so the floor is documented in the descriptions and in the README.

**Tests:** `test_wait_budget_below_three_fails_before_any_request` (budgets 1 and 2 fail with the message and send no request; without waiting a budget of 1 still works). Mutation: lowering the floor to 1 fails it. The molecule scenarios use 30 and 3.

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

_Fixed: 2026-11-30T09:21:43Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
