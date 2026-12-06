---
phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
plan: 16
subsystem: node-decommission-check-diff-readme
status: complete
tags: [decommission, check-mode, diff, readme, site-playbook, molecule-node-vm]
requires:
  - phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
    provides: node role, registration and Panel objects (03-07, 03-11..03-14), node-vm verify (03-15)
provides:
  - xvpn_node_state absent with xvpn_node_decommission_confirm (D-08), roles/node/tasks/decommission.yml
  - nested check/diff proof and decommission/re-registration proof in node-vm side_effect
  - README section "Node host", site.yml imports node.yml after panel.yml
affects: []
actuals:
  tokens: 60000
  tasks: 2
  commits: 8
plan_head_before: d8f0711cf4c8eee193523c28c2dd20cf3bcefc86
plan_head_after: 11937ab92fd3a00137b349cbbc64a40cc2923fb0
key-files:
  created:
    - roles/node/tasks/decommission.yml
    - extensions/molecule/shared/node_nested_run.yml
    - extensions/molecule/shared/node_fw_zone.yml
  modified:
    - roles/node/defaults/main.yml
    - roles/node/meta/argument_specs.yml
    - roles/node/tasks/main.yml
    - roles/podman_rootless/tasks/restart_stale.yml
    - playbooks/node.yml
    - playbooks/site.yml
    - extensions/molecule/node/verify.yml
    - extensions/molecule/node-vm/side_effect.yml
    - extensions/molecule/node-vm/converge.yml
    - README.md
key-decisions:
  - "Decommission and the check/diff proof run as nested ansible-playbook calls of the scenario converge.yml (limit remnawave_nodes, inventory from ansible_inventory_sources), so playbooks/node.yml, the end_host preflight skip and the real role vars are exercised, not a hand-built include_role"
  - "After decommission the rootless user manager of rw-node is gone (the LSR cleanup of the last Quadlet ends linger), so the stopped state is proven by the absence of remnanode processes and the image by the rootless store, not by systemctl --user / podman"
requirements-completed: [API-05, API-01, API-03]
---

# Phase 3 Plan 16: Decommission, check/diff honesty, node README Summary

A node is retired with one explicit flag (host, node, profile removed from the Panel, remnanode stopped, unit, env files, route and its own firewalld rules removed), comes back with a normal run, `--check --diff` previews the node honestly without writing or leaking keys, and the README documents the node workflow.

## What was built

- `xvpn_node_decommission_confirm` (default false). `main.yml`: absent without the flag fails before any change naming the variable and the consequences; absent with `xvpn_node_register: false` fails naming `xvpn_node_register`; then `decommission.yml`.
- `decommission.yml`: Panel (delegated, no `when`): host, node (polled until gone), config profile; host: stop remnanode, remove the Quadlet unit (LSR absent spec, plain file removal when not activated), `node.env` and `runtime.env`, the `node-selfsteal` route, 443/tcp, and only those 2222 rich rules that match the role's exact IPv4 shape, read from `firewall-cmd --permanent --list-rich-rules` (no Panel sources needed, works with `--limit`). Users, homes, ACME store, images, edge and foreign rules stay.
- `playbooks/node.yml`: preflight play ends the host for state absent. `playbooks/site.yml`: Panel then node hosts.
- Container verify: `node-state-absent` now expects `xvpn_node_decommission_confirm` (still 13 negative cases).
- node-vm side_effect (new plays at the end) and shared helper `node_nested_run.yml` / `node_fw_zone.yml`.
- README `## Node host` with inventory, prerequisites, what one run does, decoy selection, override semantics, `xvpn_node_panel_sources` (IPv4 only, NAT), re-key opt-in, check mode, decommission (blockquote warning), reboot note and residuals, Reality keys only in the Panel DB.

## Verification on the stand

- Normal run on the converged stand: changed=0. `--check --diff`: changed=0, no changed task in the JSON callback, neither the Reality private key nor the API token in stdout/stderr.
- Drift (loglevel debug through the API): check run changed>=1, the profile task diff has `loglevel` and `<redacted>`, the Panel still holds `debug`; a normal run restores `warning` and the key checksum is unchanged.
- Decommission: unconfirmed run and register-false run both fail with the expected messages and change nothing (node.env sha, InvocationID, Panel node uuid); the confirmed run (no `xvpn_node_panel_sources`) removes node, host and profile; the old inbound uuid is in no squad of the full list including the non-default `xvpn-molecule-decom`, which survives (D-06) and is then deleted by the test harness; the host keeps users, ACME store and the node image, has `80/tcp` only, and exactly the foreign rich rule remains.
- Re-registration: connected, new Reality keys and node uuid; recorded checksums, uuid, env sha and InvocationID overwritten so the later verify compares against the new registration; the client e2e and scanner matrix of 03-15 pass afterwards.

Route recorded (re-read from remnawave/backend 3.4.11): `INTERNAL_SQUADS_ROUTES.DELETE: (uuid) => uuid`, command method `delete`, path param `uuid`. Observed at run time: the Panel answers **204**, not 200; the scenario accepts 200 and 204.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Changed task list was a JSON string, not a list** (`node_nested_run.yml`): `| length` measured the string. Fixed by converting with `from_json`. Commit 21fcf32.

**2. [Rule 1 - Bug] Profile task not found in the JSON callback** (`side_effect.yml`): the callback names tasks with the role prefix (`xvpn.remnawave.node : Node register | ...`); matched with `endswith`. Commit 8377317.

**3. [Rule 3 - Blocking] converge.yml recording plays failed on a decommission run** (`Read the InvocationID of remnanode`): the plan did not foresee that the nested decommission reuses converge.yml. Added `meta: end_host` for state absent. Commit 3793740.

**4. [Rule 1 - Bug] Plan assumption: remnanode state read through `systemctl --user` after decommission.** The LSR cleanup of the last Quadlet also ends linger, so rw-node has no user bus. Stopped state is proven by `pgrep -u rw-node -f remnanode` (rc 1); the image by the rootless store file (`podman` returned 125 without the manager). Re-registration restores linger through the normal run. Commits feaf6ba, b41b73a.

**5. [Rule 1 - Bug] Plan said the squad DELETE returns 200; the Panel returns 204.** Accepted both. Commit 11937ab.

**6. [Rule 2 - robustness] `restart_stale.yml`: read-only `systemctl show` got `check_mode: false`** so check mode does not skip it. No other check-mode-impure task was found by the converged check run (changed=0, empty changed list), so no further fixes in roles/node or roles/edge were needed.

## Deferred Issues

- Check-mode honesty of the Panel plays (`panel.yml`) stays out of scope (Phase 2 never promised it); the nested run is limited to `remnawave_nodes`.
- Decommission of a node host that is already gone is not supported in v1.

## Known Stubs

None.

## CI (HEAD 11937ab)

| Workflow | Run | Result |
|----------|-----|--------|
| lint | 46203529725 | success |
| molecule-container | 46203529794 | success |
| gate | 46203529740 | success |
| selfsteal | 46203529989 | success |
| molecule-node-vm (dispatched) | 46203631564 | success (alma10 23m, rocky10 30m, oracle10 32m) |

Earlier dispatched node-vm runs failed on the defects above: 46192083624 (string list), 46193931214 and 46195595321 (callback name, converge recording), 46197483115 (user bus), 46199741790 (image check), 46201890840 (DELETE 204). Several other dispatched runs were cancelled by concurrency when duplicate ci_watch dispatches overlapped.

## Threat Flags

None. No new network surface; decommission only removes what the role added.

## Self-Check: PASSED

Created files exist (`roles/node/tasks/decommission.yml`, `extensions/molecule/shared/node_nested_run.yml`, `extensions/molecule/shared/node_fw_zone.yml`); commits 9303992 .. 11937ab are on origin/main; the node-vm run for HEAD is green.
