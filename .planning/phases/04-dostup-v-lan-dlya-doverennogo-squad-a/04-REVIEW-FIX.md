---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
fixed_at: 2026-11-30T00:00:00Z
review_path: /workspaces/xvpn/.planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-REVIEW.md
iteration: 1
findings_in_scope: 4
fixed: 4
skipped: 0
status: all_fixed
---

# Phase 4: Code Review Fix Report

**Fixed at:** 2026-11-30
**Source review:** /workspaces/xvpn/.planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 4
- Fixed: 4
- Skipped: 0

The counts above describe this pass only (IN-01..IN-04). The four warnings fixed in an earlier pass are carried forward at the end of this report.

**Verification location:** the main checkout (edits and commits on `main` directly). Local gate `bash scripts/check.sh` (ansible-lint, yamllint, unit tests, collection build) passed after IN-04, after IN-03, and on the combined IN-01 + IN-02 tree (those two touch the same files and were committed as two separate commits afterwards; the final tree is identical to the verified one). Molecule and the selfsteal gate cannot run in this container (no podman or VMs). Nothing was pushed and no CI run was dispatched.

## Fixed Issues

### IN-01: nameserver с IPv6 zone id попадает в profile как невалидный CIDR

**Files modified:** `plugins/filter/node_lan.py`, `tests/unit/test_node_lan.py`
**Commit:** fc528e3
**Applied fix:** `_lan_dns_errors` rejects a resolv.conf nameserver that contains `%` (IPv6 zone id) with an explicit message. Unit test `test_upstream_with_zone_id_fails` added.
**Verified locally:** unit tests and `scripts/check.sh`. No molecule case depends on this.
**Status:** fixed: requires human verification (logic change in validation).

### IN-02: `node_own_cidrs` падает трассировкой при нестандартных фактах

**Files modified:** `plugins/filter/node_lan.py`, `tests/unit/test_node_lan.py`
**Commit:** ee61003
**Applied fix:** parsing of `all_ipv4_addresses`, `all_ipv6_addresses` and per-interface `ipv6` entries is wrapped; a bad value or a missing `address`/`prefix` key raises `AnsibleFilterError` naming the interface or the value. Unit tests: `test_bad_ipv4_fact_is_a_filter_error`, `test_ipv6_entry_without_address_is_a_filter_error`, `test_bad_ipv6_address_is_a_filter_error`.
**Verified locally:** unit tests and `scripts/check.sh`.
**Status:** fixed: requires human verification (error-handling change).

### IN-03: 100.64.0.0/10 (CGNAT) остаётся допустимым LAN-диапазоном без документации риска

**Files modified:** `README.md`, `roles/node/meta/argument_specs.yml`, `roles/node/defaults/main.yml`
**Commit:** dd334f8
**Applied fix:** the range stays allowed (deliberate, pinned by `test_cgnat_stays_allowed`). A note was added to the README LAN section, to the `xvpn_node_lan_cidrs` description in argument_specs and to the defaults comment: CGNAT may hold cloud metadata endpoints, so declare the narrowest prefix of the real LAN. The opt-in variant from the review was not applied (it would change the decided behavior).
**Verified locally:** `scripts/check.sh` (ansible-lint, yamllint, collection build). Documentation only.
**Status:** fixed

### IN-04: Сообщение об overlap объединяет три диапазона, а кейс node-lan-cidr-loopback проверяет подстроку 'overlaps the loopback'

**Files modified:** `plugins/filter/node_lan.py`, `extensions/molecule/node/verify.yml`, `tests/unit/test_node_lan.py`
**Commit:** ce529e2
**Applied fix:** `_NO_LAN_V4` now pairs each range with its own description, so the message names the exact range (`overlaps the loopback range 127.0.0.0/8`, `the unspecified range 0.0.0.0/8`, `the link-local range 169.254.0.0/16 (it holds the cloud metadata service)`). The long line is split. The molecule case `node-lan-cidr-loopback` now matches `overlaps the loopback range 127.0.0.0/8`; unit tests for loopback, unspecified and link-local check the specific range text.
**Verified locally:** unit tests and `scripts/check.sh` (yamllint, ansible-lint, syntax-check of the molecule playbook).
**Verifiable only in CI:** the behavior of the `node-lan-cidr-loopback` case in the molecule `node` scenario (`extensions/molecule/node/verify.yml`); the substring was matched by hand against the new message.
**Status:** fixed

## Fixed in an earlier pass

These four were fixed and committed before this pass and are listed here so their record is not lost. They are not counted in the frontmatter.

### WR-01: resolv.conf nameserver, совпадающий с объявленным LAN DNS-сервером, ломает регистрацию

**Files modified:** `plugins/filter/node_lan.py`, `tests/unit/test_node_lan.py`
**Commit:** 51506de
**Applied fix:** `_lan_dns_errors` reports an early, explicit error when a declared LAN DNS server is also a resolv.conf nameserver. Unit test `test_server_equal_to_resolv_conf_nameserver` added.
**Status:** fixed: requires human verification (logic change in validation).

### WR-02: Нет защиты от `xvpn_node_inbound_tag == dns_tag` (клиентский трафик попадает в правило DNS-DIRECT выше own BLOCK)

**Files modified:** `plugins/modules/remnawave_config_profile.py`, `roles/node/tasks/main.yml`, `tests/unit/test_config_profile.py`
**Commit:** 031baaf
**Applied fix:** the inbound-tag assert rejects `xvpn-dns`; `enforce_dns` in the module refuses any desired config with an inbound carrying the dns tag. Unit test `test_inbound_with_dns_tag_fails` added.
**Status:** fixed: requires human verification.

### WR-03: Валидатор допускает LAN-диапазоны link-local и CGNAT (169.254.0.0/16, 100.64.0.0/10), включая metadata-эндпоинты облака

**Files modified:** `plugins/filter/node_lan.py`, `tests/unit/test_node_lan.py`
**Commit:** 048ba9c
**Applied fix:** 169.254.0.0/16 added to the forbidden LAN ranges; 100.64.0.0/10 stays allowed. Tests: `test_link_local_metadata_overlap`, `test_cgnat_stays_allowed`.
**Status:** fixed: requires human verification.

### WR-04: Отрицательные molecule-кейсы проверяют только имя переменной в сообщении, поэтому могут проходить по постороннему отказу

**Files modified:** `extensions/molecule/node/verify.yml`
**Commit:** 86fc5ff
**Applied fix:** each of the nine node-lan-* negative cases also requires its specific reason substring; DNS cases pass `xvpn_node_dns_upstreams_resolved` explicitly.
**Status:** fixed: requires human verification (CI).

---

_Fixed: 2026-11-30_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
