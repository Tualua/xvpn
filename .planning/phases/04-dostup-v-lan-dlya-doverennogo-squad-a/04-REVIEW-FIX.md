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

**Verification location:** the main checkout (`workflow.use_worktrees` was not used; edits and commits were made on `main` directly). Local gate `bash scripts/check.sh` (ansible-lint, yamllint, unit tests, collection build) passed after WR-01 and again after the combined WR-02..WR-04 changes (the files of the findings do not overlap, so they were committed separately). Molecule and the selfsteal gate cannot run in this container (no podman or VMs). Nothing was pushed and no CI run was dispatched.

## Fixed Issues

### WR-01: resolv.conf nameserver, совпадающий с объявленным LAN DNS-сервером, ломает регистрацию

**Files modified:** `plugins/filter/node_lan.py`, `tests/unit/test_node_lan.py`
**Commit:** 51506de
**Applied fix:** `_lan_dns_errors` now reports an early, explicit error when a declared LAN DNS server is also a resolv.conf nameserver (the first of the two options from the review; the template is unchanged). Unit test `test_server_equal_to_resolv_conf_nameserver` added.
**Verified locally:** unit tests and `scripts/check.sh`.
**Status:** fixed: requires human verification (logic change in validation).

### WR-02: Нет защиты от `xvpn_node_inbound_tag == dns_tag` (клиентский трафик попадает в правило DNS-DIRECT выше own BLOCK)

**Files modified:** `plugins/modules/remnawave_config_profile.py`, `roles/node/tasks/main.yml`, `tests/unit/test_config_profile.py`
**Commit:** 031baaf
**Applied fix:** the inbound-tag assert in `roles/node/tasks/main.yml` rejects `xvpn-dns`. `enforce_dns` in the module refuses any desired config that has an inbound with the dns tag. Unit test `test_inbound_with_dns_tag_fails` checks the refusal reason and that nothing is written to the Panel.
**Verified locally:** the `test_config_profile` module tests (69 pass) and `scripts/check.sh`. The golden profile and gate cases did not change because the rendered profile is the same.
**Status:** fixed: requires human verification.

### WR-03: Валидатор допускает LAN-диапазоны link-local и CGNAT (169.254.0.0/16, 100.64.0.0/10), включая metadata-эндпоинты облака

**Files modified:** `plugins/filter/node_lan.py`, `tests/unit/test_node_lan.py`
**Commit:** 048ba9c
**Applied fix:** 169.254.0.0/16 was added to `_NO_LAN_V4`. The message now says the range holds the cloud metadata service. 100.64.0.0/10 stays allowed, as the review suggested (the risk is not documented in README or argument_specs). Tests: `test_link_local_metadata_overlap`, `test_cgnat_stays_allowed`.
**Verified locally:** unit tests and `scripts/check.sh`. No molecule case uses 169.254 as a LAN CIDR (node-vm uses 169.254.77.0/16 only as a non-LAN client case), and `blocked_cidrs` and the golden profile did not change.
**Status:** fixed: requires human verification.

### WR-04: Отрицательные molecule-кейсы проверяют только имя переменной в сообщении, поэтому могут проходить по постороннему отказу

**Files modified:** `extensions/molecule/node/verify.yml`
**Commit:** 86fc5ff
**Applied fix:** each of the nine node-lan-* negative cases (cidr-public, supernet, host-bits, loopback, overlap, dns-outside-lan, dns-own-address, dns-domain-matcher, dns-without-lan) now also requires its specific reason substring in the error message. The DNS cases pass `xvpn_node_dns_upstreams_resolved: ["192.0.2.53"]` explicitly, so they no longer depend on the CI container's resolv.conf. cidr-ipv6 already had a reason check.
**Verified locally:** only yamllint, ansible-lint and syntax-check through `scripts/check.sh`. The substrings were matched by hand against the messages in `plugins/filter/node_lan.py`. The case behavior can only be confirmed in CI (molecule `node` scenario). Residual risk: `node-lan-dns-own-address` builds its LAN from the container's default_ipv4. If that address is not in a private range, the case now fails instead of passing by accident, which is the intended strictness.
**Status:** fixed: requires human verification (CI).

---

_Fixed: 2026-11-30_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
