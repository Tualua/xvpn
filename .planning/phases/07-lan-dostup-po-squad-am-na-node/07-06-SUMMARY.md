---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 06
subsystem: node-lan-squads
tags: [ansible, lan, squads, report, no_log]
requires: ["07-03", "07-10"]
provides:
  - "lan_squads / lan_squad_users arguments of remnawave_config_profile in register.yml"
  - "per-node access report <xvpn_node_lan_report_dir>/<inventory_hostname>.json on the controller (0600 in 0700)"
  - "check_no_log.py guard for xvpn_node_lan_members and xvpn_node_lan_report"
affects: [07-07, 07-11]
key-files:
  modified:
    - roles/node/tasks/register.yml
    - roles/node/tasks/lan_squads.yml
    - scripts/check_no_log.py
    - examples/inventory/group_vars/all/main.yml
    - examples/inventory/host_vars/node1.yml
decisions:
  - "The single 07-10 membership read became the return_report read under no_log; profile lists, summary, warnings and report all come from it (D-11)"
  - "Read errors stay visible: error set_fact (no_log) then a visible assert before any other task reads the report"
  - "Report is JSON only, sorted keys, no timestamp"
status: complete
commits: 3
plan_head_before: 17f9df849b983aab6b025833eb142e2b22c29d97
plan_head_after: 96c93246ba9c11e39afb5795e65a292893db7061
actuals:
  tokens: 5000
  tasks: 3
  commits: 3
completed: 2026-12-10
---

# Phase 7 Plan 06: Membership lists into the profile and the access report Summary

In squads mode the profile module now receives the run's single Panel membership read, and every squads-mode run writes a 0600 JSON access report per node on the controller while printing only the summary, the warnings and the report path.

## What was done

- Task 1 (01b4ba5): `register.yml` passes `lan_squads` / `lan_squad_users` (empty outside squads mode) and asserts the membership was read; internal-squad tasks untouched (D-09).
- Task 2 (9c81d01): `lan_squads.yml` read switched to `return_report: true` under `no_log`, register `xvpn_node_lan_report`; the report directory (0700), report file (0600, check_mode false, diff false, no_log) and the "LAN access report: <path>" line sit inside the once-per-run block; `check_no_log.py` gained the two patterns.
- Task 3 (96c9324): commented `xvpn_lan_squads` and `xvpn_node_lan_squads_enabled` examples; check_examples passes.

## Deviations from Plan

None - plan executed as written.

Note: `ansible-playbook --syntax-check playbooks/node.yml` fails in this environment because `community.general.sefcontext` is not installed in the local collections path (pre-existing, unrelated to this plan); lint and the lan_squads/validate_smoke suites pass.

## Known Stubs

None.

## Threat Flags

None.

## Verification

- ansible-lint passes on register.yml and lan_squads.yml; check_no_log: OK; check_examples: OK; scripts/lan_squads/run.sh and validate_smoke green; all acceptance greps/awk gates pass.
- scripts/check.sh result recorded in the return message.

## Self-Check: PASSED
