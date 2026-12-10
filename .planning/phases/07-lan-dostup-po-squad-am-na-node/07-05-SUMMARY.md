---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 05
subsystem: node-lan-squads
tags: [ansible, validation, lan, squads, argument-specs, smoke]
requires: ["07-02", "07-04"]
provides:
  - "variables xvpn_lan_squads, xvpn_node_lan_squads_enabled, xvpn_node_lan_report_dir (defaults + argument_specs + docs/variables.md)"
  - "roles/node/tasks/lan_squads.yml: type, mode-exclusion, register and declaration checks"
  - "first read-only play 'Node LAN squads check (read-only)' in playbooks/node.yml"
  - "scripts/lan_squads/validate_smoke.yml negative smoke, wired into run.sh"
affects: [07-06, 07-10, 07-11]
tech-stack:
  added: []
  patterns:
    - "spec-less role entry tasks_from: lan with explicit asserts, included from the first play before any host change"
    - "flag read with | bool everywhere; type assert accepts bool or the strings true/false"
key-files:
  created:
    - roles/node/tasks/lan_squads.yml
    - scripts/lan_squads/validate_smoke.yml
    - scripts/lan_squads/validate_case.yml
    - scripts/lan_squads/validate_positive.yml
  modified:
    - roles/node/defaults/main.yml
    - roles/node/tasks/lan.yml
    - roles/node/meta/argument_specs.yml
    - playbooks/node.yml
    - docs/variables.md
    - scripts/lan_squads/run.sh
key-decisions:
  - "Smoke cases live in helper task files (validate_case.yml, validate_positive.yml) because include_role vars cannot be a templated dict; case vars are passed as explicit keys"
  - "The first play uses tags [always] and any_errors_fatal so the declaration is validated before common/notify/hardening/podman_rootless/edge"
requirements-completed: [LSQ-01, LSQ-05]
status: complete
commits: 2
plan_head_before: d795ce5f1bc21144f04fbf72a21a802ce255a91e
plan_head_after: a8b039f7fdedad86b6ecd9b721d22f792ea0c3ce
actuals:
  tokens: 14000
  tasks: 2
  commits: 2
coverage:
  - deliverable: "Declaration, mode exclusion, register gate and flag typing are refused in the first play before any host change (LSQ-01, LSQ-05)"
    verification:
      - {kind: script, ref: "scripts/lan_squads/validate_smoke.yml (8 refusal + 2 positive cases)", status: pass}
    human_judgment: false
  - deliverable: "Public interface documented with migration order and D-07 wording"
    verification:
      - {kind: command, ref: "scripts/gen_variables.py --check; scripts/check_examples.py", status: pass}
    human_judgment: false
---

# Phase 7 Plan 05: Squads mode interface and pre-change validation Summary

The node role now exposes `xvpn_lan_squads`, `xvpn_node_lan_squads_enabled` and `xvpn_node_lan_report_dir`, and `playbooks/node.yml` starts with a read-only play that runs `tasks_from: lan` and refuses a bad squads declaration, both LAN modes, a missing registration or a mistyped flag before any role changes a host.

## Accomplishments

- `roles/node/tasks/lan_squads.yml`: bool/string flag assert, map assert, `xvpn_node_lan_cidrs` exclusion, non-empty map, `xvpn_node_register` gate (before any Panel call), and `node_lan_squads_errors` validation.
- `lan.yml`: v1.0 assert is skipped in squads mode, the squads checks are included only with the flag on; nodes without the flag see no new task.
- Defaults, argument_specs (migration order, D-07 wording, report lifecycle) and regenerated `docs/variables.md`.
- `validate_smoke.yml`: both-modes, empty map, register off, bad ports, public CIDR, own-address-only `/32`, flag `"yes"`, non-map refusals; D-09 (squad in both maps) and CLI string `"true"` pass. `run.sh` now ends with `validate_smoke: OK (10 cases)`.

## Task Commits

1. Task 1 (tracer): `98181cb`
2. Task 2: `a8b039f`

## Deviations from Plan

**[Rule 3 - Blocking] Smoke case plumbing:** `include_role` rejects a templated dict for `vars`, so the cases run through two helper task files (`validate_case.yml`, `validate_positive.yml`) with explicit variable keys. Files added beyond the plan list; behavior as specified. Task names put the Jinja at the end (ansible-lint `name[template]`).

**Total deviations:** 1 auto-fixed (Rule 3). **Impact:** none on behavior.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Created files exist, commits `98181cb` and `a8b039f` are in HEAD, `scripts/lan_squads/run.sh` prints `lan_squads: OK (6 cases)` and `validate_smoke: OK (10 cases)`, ansible-lint production profile passes.
