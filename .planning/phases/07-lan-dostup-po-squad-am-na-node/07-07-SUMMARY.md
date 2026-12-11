---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 07
subsystem: e2e-squads-vm
tags: [molecule, vagrant, selinux, squads, ci]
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
status: complete
commits: 7
plan_head_before: 479a175f6e7dec01d537b5b2e1612d2373a751f3
plan_head_after: 54d8f010f528a5b03805f4fe4c6f209698de3d9c
actuals:
  tokens: 40000
  tasks: 3
  commits: 7
completed: 2026-12-11
---

# Phase 7 Plan 07: Squads-mode VM scenario Summary

**Status: COMPLETE.** The squads-vm tracer is green on enforcing AlmaLinux 10: run 48721361306 at headSha 54d8f010f528a5b03805f4fe4c6f209698de3d9c (attempt 1, conclusion success). The user extended the bounded fix loop by up to 2 cycles after the 3 original cycles; one extra cycle was needed. Evidence: `evidence/07-07/run.json` and `evidence/07-07/results.json` in the phase directory.

Results of the real Panel 3.4.11 / node 3.4.6 run: cells `u-a__lan-a`, `u-none__lan-a`, `u-none__internet` true (negative cell blocked with class `routing`); contracts `users_stream_cursor`, `members_count_present`, `profile_tag_hash`, `route_json`, `user_disable_enable` all true (disable/enable works by the numeric `id` key, stream paged in 3 pages without a repeated cursor).

## What was built

- Scenario `extensions/molecule/squads-vm/` (molecule.yml with the node-vm prepare, load_vars.yml, node_run.yml, converge.yml, vars/squads.yml, tasks/panel_fixtures.yml, verify.yml) running `playbooks/panel.yml` and `playbooks/node.yml` unchanged, with `xvpn_node_lan_cidrs: []` and `xvpn_node_lan_squads_enabled: true`. Fixtures create the five LAN squads and five users through the Panel API.
- verify.yml: SELinux assertion, client Xray roles u-a and u-none, tracer cells `u-a__lan-a` (positive, marker), `u-none__lan-a` (negative), recorded `u-none__internet`, contract probes (`users_stream_cursor`, `members_count_present`, `profile_tag_hash`, `route_json`, `user_disable_enable`), a results object written first and asserted last, `stage`/`failed_task` recorded on failure.
- Workflow `molecule-squads-vm.yml`: plan job for the matrix, timeout 120, push-only cancel-in-progress, results always collected and uploaded (artifact `squads-vm-results-<run>-<attempt>-<platform>`).
- Local gates: ansible-lint, yamllint, `scripts/check.sh` (full) green before the first push; all acceptance greps pass.

## CI runs (fix loop: 3 original cycles plus 1 of 2 user-authorized extra cycles)

| Run | headSha | Result | Cause |
|-----|---------|--------|-------|
| 48569638054 | bcd891d | red at fixtures | the by-username answer of Panel 3.4.11 has no `uuid` key; the per-user file now keeps present keys (abb7c88) |
| 48572187769 | abb7c88 | red in the node role | `node_lan_route_warnings` received the probe list as JSON text (Jinja block) on ansible-core 2.21; the filter now accepts the text (f25cb7d) |
| 48574665719 | f25cb7d | red in the node role | `remnawave_lan_squad_members` was missing from `action_groups.remnawave`, so the group module_defaults never reached it (db23c15); workflow paths gained `meta/runtime.yml` (744ed73) |
| 48578553006 | 744ed73 | red at verify (converge and idempotence green) | `c3_attempt.yml` of the spike reads `/var/lib/xvpn-molecule/spike-dns.log` on the node; the node-vm stand has no such file (it is created only by the spike prepare), so `tail` fails with rc 1 on the first cell |
| 48721361306 | 54d8f01 | GREEN (plan, squads-vm alma10) | verify now creates the empty stub log on the node before the first cell (`force: false`, root 0644); extra cycle authorized by the user |

## Resolution of the verify blocker

The harness gap (missing spike stub log on the node) was fixed in `verify.yml` (commit 54d8f01); the spike prepare creates nothing else the cells need here (the helpers are installed by the Panel fixtures). A nightly run 48699325798 at f607e83 was red for the same reason and is superseded.

## Deviations from Plan

**1. [Rule 1 - Bug] `node_lan_route_warnings` rejected the Jinja-rendered probe list** (07-04 file). Found during CI run 2. Fix: the filter reads a list or JSON text; unit test `test_json_text_inputs` added. Commit f25cb7d.

**2. [Rule 1 - Bug] `remnawave_lan_squad_members` missing from the action group** (07-02 file). Found during CI run 3. Fix: added to `meta/runtime.yml`; the workflow path filter also lists `meta/runtime.yml`. Commits db23c15, 744ed73.

**3. [Rule 3 - Blocking] by-username answer without `uuid`** (this plan's fixtures). Commit abb7c88.

**4. [Rule 3 - Blocking] missing DNS stub log on the squads stand** (this plan's verify). Commit 54d8f01, extra fix cycle authorized by the user.

**Total deviations:** 4 auto-fixed (2 product bugs found by the first real VM run, 2 harness issues). Impact: product code of 07-02 and 07-04 now verified against the real Panel and ansible-core 2.21 up to the point where the membership read and the profile module succeed (converge and idempotence green).

## Not done

- Nightly and dispatch runs for rocky10 and oracle10 were not verified in this plan; only alma10 (push) is evidenced.
- LSQ-02 and LSQ-03 are shared with sibling plans without SUMMARY, so they are not marked complete here.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Files exist (scenario, workflow, SUMMARY); commits bcd891d, abb7c88, f25cb7d, db23c15, 744ed73, f607e83, 54d8f01 are on origin/main; evidence files exist; run 48721361306 success at the pushed headSha.
