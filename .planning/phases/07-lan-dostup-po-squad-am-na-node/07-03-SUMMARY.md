---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 03
subsystem: node-lan-squads
tags: [ansible, panel-api, lan, squads, tdd, config-profile, fail-closed]
requires: ["07-01"]
provides:
  - "remnawave_config_profile options lan_squads and lan_squad_users (squads mode)"
  - "enforce_lan_squads(): second independent fail-closed check of the squad profile shape in the module"
affects: [07-04, 07-06, 07-07]
tech-stack:
  added: []
  patterns:
    - "inject member lists with lan_rules.apply_user_lists before the normalized compare, so equal membership is changed=false and no PATCH"
    - "module recomputes the expected squad rules and outbounds with build_squad_blocks and compares, never re-implements the shape"
key-files:
  created: []
  modified:
    - plugins/modules/remnawave_config_profile.py
    - tests/unit/test_config_profile.py
key-decisions:
  - "Ids of lan_squad_users are converted to decimal strings in the module before apply_user_lists (Ansible keeps ints as ints, the stored Xray user list must be strings)"
  - "enforce_declared still runs in squads mode with lan=() (own checks, v1.0 DNS checks unchanged); enforce_lan_squads adds the squad checks and the LAN-DNS union check without touching the enforce_dns signature"
  - "enforce_lan_squads takes two extra keyword parameters (required_cidrs, dns_groups) beyond the planned signature"
requirements-completed: []
duration: 20 min
completed: 2026-12-10
status: complete
commits: 1
plan_head_before: 473d8ad1b9a8307f3cb9749204f3d7b4b15aaa0c
plan_head_after: 3630cc1cd2a6ea42a542d95a3b2867e1331e7ecf
actuals:
  tokens: 9000
  tasks: 2
  commits: 1
coverage:
  - deliverable: "Squads mode: sorted ids injected, one PATCH, no PATCH for unchanged membership"
    verification:
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_tracer_squads_patch_then_noop", status: pass}
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_membership_change_patches_once", status: pass}
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_empty_squad_becomes_sentinel", status: pass}
    human_judgment: false
  - deliverable: "enforce_lan_squads refuses every fail-open or rebinding-unsafe profile"
    verification:
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_squad_rule_removed", status: pass}
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_plain_direct_with_allow", status: pass}
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_squads_rule_extension_refused", status: pass}
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_squads_cr01_domain_strategy", status: pass}
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_squads_cr01_route_only", status: pass}
    human_judgment: false
  - deliverable: "Mutual exclusion, DNS union, ceiling warning, v1.0 paths unchanged"
    verification:
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_mutual_exclusion", status: pass}
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_dns_union_outside_refused", status: pass}
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_ceiling_warning", status: pass}
      - {kind: test, ref: "tests/unit/test_config_profile.py#test_v1_args_unchanged_without_squads", status: pass}
    human_judgment: false
---

# Phase 7 Plan 03: Squads mode in remnawave_config_profile Summary

`remnawave_config_profile` accepts the raw squad map and the member lists, injects sorted ids before the normalized compare (unchanged membership: no PATCH) and refuses any desired config that deviates from the `build_squad_blocks` shape, including CR-01 weakening and a plain DIRECT that allows LAN.

## Accomplishments

- New options `lan_squads` and `lan_squad_users` with DOCUMENTATION; squads mode normalizes through `lan_rules.normalize_squads` and requires `required_own_cidrs`.
- `apply_user_lists` runs immediately before `enforce_declared`, so enforcement sees the injected lists and the later compare yields `changed=false` without a PATCH; a changed membership gives exactly one PATCH.
- `enforce_lan_squads`: `invariant_problems`, CR-01 (domainStrategy, routeOnly) independent of `required_cidrs`, own BLOCK first, exact squad rules between the own and blocked BLOCK, exact `DIRECT-{tag}` outbounds (freedom, UseIP/ForceIP, finalRules), no undeclared `DIRECT-*`, plain DIRECT exactly `[block own]`, LAN-DNS union check, ceiling warning above 1000 ids.
- Added keys on squad rules or outbounds get the dedicated message "extending the LAN squad rules is not supported in squads mode".
- Mutual exclusion with `required_lan_cidrs` fails explicitly before any Panel request.
- 25 new tests (`LanSquadsTest`); `test_config_profile` has 105 tests, all green including the 80 pre-existing ones.

## Task Commits

1. Tasks 1 and 2 together: `3630cc1` module and tests (see deviation 1)

## Deviations from Plan

**1. [Rule 3 - Process] Both tasks in one commit**
- **Issue:** the module was written complete (tracer path and full enforcement) and tested in one pass; the tests passed on first run, so there is no separate RED commit and no separate Task 2 commit.
- **Impact:** commit granularity only.

**2. [Rule 1 - Bug avoided] ids converted to strings**
- `lan_squad_users` ints would have been stored as ints (`_sorted_ids` keeps elements); the module converts to decimal strings first.

**Total deviations:** 2 (process, implementation detail). **Impact:** none on behavior.

## Known Stubs

None.

## Threat Flags

None. T-07-09, T-07-10, T-07-11, T-07-37 mitigated and covered by refusal tests.

## Notes

- Own addresses are compared as passed (`required_own_cidrs` text and order) against the squad outbound `finalRules`; the 07-04 template must render the same own list.
- LSQ-03..LSQ-06 are shared with later plans that have no SUMMARY yet, so none is marked complete here.

## Self-Check: PASSED

- Files modified exist; commit 3630cc1 is in HEAD; `tests.unit.test_config_profile` ran 105 tests OK.
