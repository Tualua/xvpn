---
phase: quick-261130-fwi
plan: 01
subsystem: remnawave_config_profile
tags: [security, selinux-n/a, lan-03, d-04]
status: complete
requirements: [LAN-03]
key-files:
  modified:
    - plugins/modules/remnawave_config_profile.py
    - tests/unit/test_config_profile.py
actuals:
  tokens: 9000
  tasks: 2
  commits: 3
plan_head_before: 1cb3a0a915b593354dc5d5884e34fb15b09a42d1
plan_head_after: 42d55ba0cd66a1ce2b06265ea24431d62b498f5a
---

# Quick 261130-fwi: no-LAN-DNS guard Summary

With `required_dns` empty, `remnawave_config_profile` now refuses any DNS path in the declared profile (closes 04-SECURITY auditor observation 1).

## What was done

- `enforce_no_dns_path` added next to `enforce_dns`; `enforce_declared` calls it in the `else` branch of `if dns_groups`. It refuses (via `_fail_override`, message names `xvpn_node_profile_override`, before any Panel write): an inbound tagged `dns_tag`; a rule whose `inboundTag` (list or bare string) contains `dns_tag`; a rule targeting `dns_outbound_tag`; an outbound tagged `dns_outbound_tag`.
- `enforce_dns`, `enforce_own_and_lan`, `_is_dns_rule` unchanged. One sentence added to the `required_dns` DOCUMENTATION.
- 10 new `test_nodns_*` tests (8 refusals including the auditor's bypass, 2 acceptances: golden `profile-nolan.golden.json` and LAN-without-DNS).

## Commits

- 6b74e5f test: failing auditor-bypass test (RED)
- fcd8061 fix: guard + wiring (GREEN)
- 42d55ba test: per-artefact refusals and acceptances

## Guard-removal proof

With the else-call replaced by `pass`, 8 tests failed: test_nodns_auditor_bypass_fails, test_nodns_dns_direct_outbound_fails, test_nodns_inbound_with_dns_tag_fails, test_nodns_lan_without_dns_bypass_fails, test_nodns_phase3_profile_with_dns_inbound_fails, test_nodns_rule_matching_dns_tag_fails, test_nodns_rule_matching_dns_tag_string_fails, test_nodns_rule_targeting_dns_direct_fails. Both `*_passes` tests stayed green. Module restored (`git checkout`), no diff.

## Verification

- `tests.unit.test_config_profile`: 80 tests OK (all 71 pre-existing unmodified).
- `bash scripts/check.sh`: OK.
- CI not run (orchestrator pushes).

## Deviations from Plan

None. Note: one small helper `args_cfg` was added for the Phase 3 refusal test.

## Known Stubs

None.

## Self-Check: PASSED
