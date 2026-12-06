---
phase: quick-261206-klq
plan: 01
subsystem: node-registration
tags: [lan-02, internal-squads, remnawave_internal_squad, molecule]
requirements: [LAN-02]
status: complete
commits: 4
plan_head_before: bcc07a4869b5c4ba7e1598e99dc1701cf80b4b4d
plan_head_after: db8e1565a2a50de5cea63aceae81541f8194b27e
final_sha: db8e1565a2a50de5cea63aceae81541f8194b27e
ci_runs:
  gate: 47665892365
  selfsteal: 47665892307
  molecule-node-vm: 47665990615
  molecule-container: 47665398569
  lint_failed_run_on_1c20670: 47665398537
actuals:
  tasks: 3
  commits: 4
---

# Quick 261206-klq: LAN-02 squad narrowing

One-liner: `xvpn_node_squads` is now the exact set of squads holding the node inbound; a new `prune_except` mode of `remnawave_internal_squad` removes this node's inbound (matched by uuid within its own profile) from every unlisted squad, never deleting squads.

## What was done

- Module `plugins/modules/remnawave_internal_squad.py`: `prune_except` mode (name optional, mutually exclusive, one required), returns `pruned_squads`, check-mode safe, no-op for a missing profile. Six new unit tests (RED commit, then GREEN).
- `roles/node/tasks/register.yml`: task "Node register | remove the inbound from the dropped squads" after the union loop, registered as `xvpn_node_squad_prune`. Decommission unchanged.
- Docs: defaults, argument_specs, generated `docs/variables.md`, `docs/en/node.md`, `docs/en|ru/lan-access.md` describe exact membership.
- `extensions/molecule/node-vm/side_effect.yml`: six "Squad narrowing" plays (join, foreign inbound, drop, assert only ours left and squad kept, second run changed=0, cleanup) plus `not xvpn_node_squad_prune.changed` in the foreign-member assert.

## Commits

- test(quick-261206-klq): failing tests for squad pruning
- fix(quick-261206-klq): reconcile node squad membership (LAN-02)
- docs(quick-261206-klq): exact squad membership docs and node-vm narrowing scenario (1c20670)
- fix(quick-261206-klq): reword a plan line that tripped gitleaks generic-api-key (db8e156)

## Deviations

**[Rule 3 - Blocking] gitleaks finding in an earlier planning file.** The lint workflow (first run to include the `.planning` scan since the fbp docs commit) failed on `generic-api-key` at line 28 of `.planning/quick/261206-fbp-.../261206-fbp-PLAN.md` (prose containing `Secret= contents`). Reworded that line (db8e156). Not caused by this task's code.

## Known issues / verification gaps

- The lint workflow has `paths-ignore: .planning/**, **.md` and no `workflow_dispatch`, so the fix commit db8e156 did not trigger it. The only lint run on this work (47665398537, commit 1c20670) failed solely on that gitleaks finding; ansible-lint production, no_log, variables, docs links, examples, 217 unit tests and the check_secrets self-test passed in it. The lint workflow will pass on the next push that touches non-ignored files (gitleaks not installed locally, so the reword is unverified).
- molecule-vm was not run (not affected by this change; node-vm covers it).

## CI

- molecule-node-vm 47665990615 (workflow_dispatch on db8e156): alma10, rocky10, oracle10, alma10-core222 all success, so the Squad narrowing scenario is proven on the real Panel.
- gate 47665892365, selfsteal 47665892307 success on db8e156; molecule-container 47665398569 success on 1c20670.

## Self-Check: PASSED
