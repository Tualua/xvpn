---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 07
subsystem: e2e-squads-vm
tags: [molecule, vagrant, selinux, squads, ci, blocked]
requires: ["07-06"]
provides:
  - "extensions/molecule/squads-vm scenario (product playbooks, Panel fixtures, tracer cells, contract probes)"
  - ".github/workflows/molecule-squads-vm.yml (alma10 on push, three platforms nightly and by dispatch)"
affects: [07-11, 07-08, 07-14, 07-12, 07-13, 07-09]
key-files:
  created:
    - extensions/molecule/squads-vm/molecule.yml
    - extensions/molecule/squads-vm/converge.yml
    - extensions/molecule/squads-vm/load_vars.yml
    - extensions/molecule/squads-vm/node_run.yml
    - extensions/molecule/squads-vm/vars/squads.yml
    - extensions/molecule/squads-vm/tasks/panel_fixtures.yml
    - extensions/molecule/squads-vm/verify.yml
    - .github/workflows/molecule-squads-vm.yml
  modified:
    - plugins/filter/node_lan_squads.py
    - tests/unit/test_node_lan_squads.py
    - meta/runtime.yml
decisions:
  - "Scenario reuses the spike helpers and tasks (client.yml, c3_attempt.yml) by relative path; the Panel fixtures install the helpers themselves because the prepare stage is the node-vm one"
  - "The negative LAN cell is true when no marker and no SSH banner came back and the request reached the node (block class is recorded in details, not required)"
  - "The workflow plan job picks the matrix (push and dispatch alma10 -> alma10 only, otherwise three platforms); the box of a platform is chosen in a step"
status: blocked
commits: 5
plan_head_before: 479a175f6e7dec01d537b5b2e1612d2373a751f3
plan_head_after: 744ed731e082106b1d9549a89c8c64f45195da48
actuals:
  tokens: 40000
  tasks: 0
  commits: 5
completed: 2026-12-10
---

# Phase 7 Plan 07: Squads-mode VM scenario Summary

**Status: BLOCKED (tracer not done).** The squads-vm scenario and workflow exist and the squads-mode converge plus the idempotence stage are now green on enforcing AlmaLinux 10 VMs, but the fourth CI run is still red in the verify stage because of a harness gap, so the plan's bounded fix loop (3 fix cycles) is exhausted and no green evidence exists. No `evidence/07-07/run.json` and no `results.json` were committed, because the plan requires a success conclusion.

## What was built

- Scenario `extensions/molecule/squads-vm/` (molecule.yml with the node-vm prepare, load_vars.yml, node_run.yml, converge.yml, vars/squads.yml, tasks/panel_fixtures.yml, verify.yml) running `playbooks/panel.yml` and `playbooks/node.yml` unchanged, with `xvpn_node_lan_cidrs: []` and `xvpn_node_lan_squads_enabled: true`. Fixtures create the five LAN squads and five users through the Panel API.
- verify.yml: SELinux assertion, client Xray roles u-a and u-none, tracer cells `u-a__lan-a` (positive, marker), `u-none__lan-a` (negative), recorded `u-none__internet`, contract probes (`users_stream_cursor`, `members_count_present`, `profile_tag_hash`, `route_json`, `user_disable_enable`), a results object written first and asserted last, `stage`/`failed_task` recorded on failure.
- Workflow `molecule-squads-vm.yml`: plan job for the matrix, timeout 120, push-only cancel-in-progress, results always collected and uploaded (artifact `squads-vm-results-<run>-<attempt>-<platform>`).
- Local gates: ansible-lint, yamllint, `scripts/check.sh` (full) green before the first push; all acceptance greps pass.

## CI runs (fix loop: 3 of 3 used)

| Run | headSha | Result | Cause |
|-----|---------|--------|-------|
| 48569638054 | bcd891d | red at fixtures | the by-username answer of Panel 3.4.11 has no `uuid` key; the per-user file now keeps present keys (abb7c88) |
| 48572187769 | abb7c88 | red in the node role | `node_lan_route_warnings` received the probe list as JSON text (Jinja block) on ansible-core 2.21; the filter now accepts the text (f25cb7d) |
| 48574665719 | f25cb7d | red in the node role | `remnawave_lan_squad_members` was missing from `action_groups.remnawave`, so the group module_defaults never reached it (db23c15); workflow paths gained `meta/runtime.yml` (744ed73) |
| 48578553006 | 744ed73 | red at verify (converge and idempotence green) | `c3_attempt.yml` of the spike reads `/var/lib/xvpn-molecule/spike-dns.log` on the node; the node-vm stand has no such file (it is created only by the spike prepare), so `tail` fails with rc 1 on the first cell |

## Diagnosed blocker and the one-line fix (not pushed, loop exhausted)

Cause of run 48578553006: harness gap, not a product defect. Proposed fix for whoever continues (a new plan run or an explicit user decision to extend the loop): in `verify.yml`, before the first cell, create the stub log on the node (`ansible.builtin.copy` with `content: ""`, `force: false`, path `/var/lib/xvpn-molecule/spike-dns.log`, `delegate_to` the node, `become`). After that the cells and contract probes run for the first time; further contract surprises (RESEARCH A1, A2, A5, the disable endpoint) are possible and are what the probes record.

## Deviations from Plan

**1. [Rule 1 - Bug] `node_lan_route_warnings` rejected the Jinja-rendered probe list** (07-04 file). Found during CI run 2. Fix: the filter reads a list or JSON text; unit test `test_json_text_inputs` added. Commit f25cb7d.

**2. [Rule 1 - Bug] `remnawave_lan_squad_members` missing from the action group** (07-02 file). Found during CI run 3. Fix: added to `meta/runtime.yml`; the workflow path filter also lists `meta/runtime.yml`. Commits db23c15, 744ed73.

**3. [Rule 3 - Blocking] by-username answer without `uuid`** (this plan's fixtures). Commit abb7c88.

**Total deviations:** 3 auto-fixed (2 product bugs found by the first real VM run, 1 fixture issue). Impact: product code of 07-02 and 07-04 now verified against the real Panel and ansible-core 2.21 up to the point where the membership read and the profile module succeed (converge and idempotence green).

## Not done

- Tracer cells `u-a__lan-a` and `u-none__lan-a` never ran; `results.contracts` was never recorded (A1, A2, A5 unproven on the real Panel).
- `evidence/07-07/run.json` and `results.json` absent. Plans 07-11, 07-08, 07-14, 07-12, 07-13 and 07-09 must not start their CI part until this plan is done (blocked-upstream rule).
- LSQ-02 and LSQ-03 must not be marked complete.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Files exist (scenario, workflow, SUMMARY); commits bcd891d, abb7c88, f25cb7d, db23c15, 744ed73 are on origin/main. Status is blocked by design of the bounded fix loop, not hidden.
