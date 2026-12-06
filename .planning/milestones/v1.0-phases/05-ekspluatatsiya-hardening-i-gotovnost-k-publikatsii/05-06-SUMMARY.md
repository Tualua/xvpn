---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 06
subsystem: ops-alerts
status: complete
tags: [cert-check, node, self-steal, expose-defaults, molecule-node-vm, OPS-05, OPS-02, OPS-04]
requires: [05-05]
provides:
  - node play runs role notify with the node certificate target (127.0.0.1:8443, node domain); empty targets when the node is decommissioned
  - extensions/molecule/node-vm/ops/alerts.yml (node certificate alert proof) imported at the end of node-vm/side_effect.yml
  - roles/panel and roles/podman_rootless tasks/expose_defaults.yml (meta noop entry points for restore/rollback plays)
  - xvpn_panel_secret_keys and xvpn_panel_secret_immutable_keys in the panel defaults (one shared list)
  - scripts/check.sh gate: expose_defaults must stay without an argument_specs entry
affects: [05-07, 05-08, 05-10, 05-11]
key-files:
  created:
    - extensions/molecule/node-vm/ops/alerts.yml
    - roles/panel/tasks/expose_defaults.yml
    - roles/podman_rootless/tasks/expose_defaults.yml
  modified:
    - playbooks/node.yml
    - extensions/molecule/node-vm/prepare.yml
    - extensions/molecule/node-vm/vars/node-vm.yml
    - extensions/molecule/node-vm/side_effect.yml
    - roles/panel/defaults/main.yml
    - roles/panel/meta/argument_specs.yml
    - roles/panel/tasks/secrets.yml
    - scripts/check.sh
key-decisions:
  - "Node certificate is probed through the loopback TLS entrypoint xvpn_edge_https_address, never through the public 443 owned by Xray"
  - "Defaults of panel and podman_rootless are exposed through include_role tasks_from expose_defaults public true (role-default precedence), not vars_files"
requirements-completed: [OPS-05, OPS-02, OPS-04]
plan_head_before: b560bbef6d9f88f4265fb4d1b58dd0187a513f55
plan_head_after: 65b2500273a08fd794729526601650d7f00a65b6
commits: 2
actuals:
  tokens: 9000
  tasks: 3
  commits: 2
---

# Phase 5 Plan 06: Node certificate check and expose_defaults Summary

Every node host now carries the shared failure hook and a daily check of its self-steal certificate through 127.0.0.1:8443, proven on the enforcing node VM on all four legs; panel and podman_rootless defaults are exposable to later multi-play playbooks without touching the host.

## Accomplishments

- `playbooks/node.yml`: roles `common, notify, podman_rootless, edge, node`; `xvpn_notify_cert_targets` is `[]` when `xvpn_node_state == absent`, else the loopback entrypoint with the node domain as SNI.
- node-vm stand: webhook sink play in prepare.yml (idempotent include; vm/prepare.yml already starts it), stand vars for the sink URL, `ops/alerts.yml` (default threshold succeeds, `cert_warn_days: 36500` fails and posts `xvpn-cert-check.service: failed (result=exit-code)` to the sink, default threshold succeeds again).
- Decommission / re-registration assertions: timer not `enabled` and no targets after the confirmed decommission; timer `enabled` and node domain in the targets file after re-registration.
- Task 3: secret key lists moved from task-local/inline in `secrets.yml` to the panel defaults (and argument_specs); `expose_defaults.yml` entry points for both roles with the argument_specs warning header; check.sh gate against a spec entry. Load-bearing proof: a planted `expose_defaults:` entry in roles/panel/meta/argument_specs.yml made check.sh print `expose_defaults must stay without an argument_specs entry (roles/panel)` and stop; reverted.

## CI (HEAD 65b2500)

lint, selfsteal, gate, molecule-container: success. molecule-node-vm (dispatch, run 46844256275): all four legs success including idempotence, durations: alma10 31 min, alma10-core222 33 min, rocky10 37 min, oracle10 40 min (the plan estimated about 38 min). The sink line is asserted by regex in ops/alerts.yml (the job log keeps asserts quiet, so it is not quoted here).

## Deviations from Plan

**1. [Process] Tasks 1 and 2 share one commit.** The node-vm side_effect.yml carries both the ops import (Task 1) and the timer assertions (Task 2), so they were committed together (ebb7930); Task 3 is 65b2500. One combined molecule-node-vm dispatch on the final HEAD covered all three tasks (orchestrator note 2).

**2. [Rule 1 - Bug] Regex escape in the decommission assertion.** The first draft used `'^\\s*(#|$)'` inside a folded scalar; replaced with `'^ *(#|$)'` before the first commit.

**Total deviations:** 2 (1 process, 1 self-fixed before commit). **Impact:** none.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Created files exist; commits ebb7930 and 65b2500 are on main and pushed; check.sh OK; ops path gate OK; acceptance greps match (notify 1, edge address 2, absent 2, webhook_sink 1, ops/alerts 1, timer 2).
