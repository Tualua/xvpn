---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 11
subsystem: infra
tags: [rollback, podman, quadlet, backup, restore, ansible, molecule]

requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: image state file and pre-update dump (05-10), restore_validate/restore_apply (05-07/05-08), expose_defaults entry points (05-06)
provides:
  - playbooks/rollback.yml, one confirmed rollback playbook for Panel, edge and node hosts
  - backup option xvpn_backup_restore_start (restore without starting the backend)
  - VM proof of backend-only, backend-and-Traefik and node rollback, plus the refusals
affects: [05-12, 05-17 update guide]

actuals:
  tokens: 30000
  tasks: 2
  commits: 2
plan_head_before: 55d5802a1ef19f86a5c1c1af59dfc71cfe4f8cc2
plan_head_after: 9f00fff0fc561b8e375e28add55e9eec8d988d6e

tech-stack:
  added: []
  patterns:
    - "Rollback set per host = components whose previous entry differs from current and is not rolled back; empty set never blocks"
    - "Previous refs set as host facts (beat inventory), same roles render the units through the imported panel.yml/node.yml"

key-files:
  created:
    - playbooks/rollback.yml
    - extensions/molecule/shared/ops_snapshot_panel.yml
    - extensions/molecule/node-vm/ops/rollback.yml
  modified:
    - roles/backup/tasks/restore_apply.yml
    - roles/backup/defaults/main.yml
    - roles/backup/meta/argument_specs.yml
    - extensions/molecule/vm/ops/update_rollback.yml
    - extensions/molecule/node-vm/side_effect.yml
    - .github/workflows/molecule-vm.yml

key-decisions:
  - "Rollback without any host holding an un-rolled-back previous ref refuses with 'nothing to roll back on any targeted host'; a component the update did not touch is not in the set"
  - "Play 1 loads role defaults through the expose_defaults entry points of podman_rootless and panel before reading the state file"
  - "molecule-vm job timeout raised 120 to 150 minutes up front (plan decision); molecule-node-vm unchanged"

requirements-completed: [OPS-04]

duration: 4h
completed: 2026-12-02
status: complete
---

# Phase 5 Plan 11: Rollback playbook Summary

**One confirmed `playbooks/rollback.yml` returns exactly the components an update changed (backend alone, backend and Traefik, or the node) to their previous pinned refs, restores the pre-update archive on the Panel without a second dump, and refuses without the flag or when nothing is left to roll back.**

## Accomplishments

- `playbooks/rollback.yml`: play 1 includes the `expose_defaults` entry points, asserts `xvpn_rollback_confirm` first, reads the root-only state file per host, computes `xvpn_rollback_set`, refuses when every host's set is empty, ends the play for hosts with an empty set (they get an ordinary converge), warns about the data loss, restores the predump on the Panel (`restore_validate`, then `restore_apply` with `xvpn_backup_restore_start: false`), sets the previous refs as host facts plus `xvpn_podman_rootless_image_rollback: true`, then `import_playbook: panel.yml` and `node.yml`. No second render path (no template/copy tasks). A final play prints the inventory reminder, including that every later run re-applies the inventory refs.
- `roles/backup`: new input `xvpn_backup_restore_start` (default true, in defaults and argument specs); false skips backend start, health wait and subscription page start.
- VM (alma10, `vm/ops/update_rollback.yml`): `rollback-unconfirmed`, `rollback-backend-only` (marker `xvpn-after-update` gone, `traefik.container` sha256 and Traefik InvocationID unchanged, pre-update archive count unchanged, `panel.rolled_back: true`, `edge` entry unchanged, `/api/nodes` 200), `rollback-backend-and-traefik` (second update adds exactly one archive, rollback returns both refs, no new archive), a default converge after the rollback with zero changed tasks and no new archive, `rollback-twice` refused. Helper `shared/ops_snapshot_panel.yml` collects refs, checksums, InvocationIDs, archive count, state and health.
- Node VM (`node-vm/ops/rollback.yml`, AlmaLinux legs): alias `localhost/xvpn-test/node:3.4.7`, nested update, state `previous.node` = pinned ref, nested rollback, unit back on the pinned ref, node connected in the Panel, no archive created on the Panel host.
- Local probe (no VM): check-mode run on a host without a state file ends with the refusal and no undefined variable; a fabricated state file with only `edge` changed selects exactly the edge refs and skips a rolled-back node and an untouched panel.

State after the node rollback (alma10 leg, refs only): `current.node` and `previous.node` both `docker.io/remnawave/node:3.4.6`, `predump: ""`, `rolled_back: true`. After a rollback `previous` equals `current`, which is why a repeated rollback finds an empty set and refuses.

## CI for HEAD 9f00fff

- lint, gate, selfsteal, molecule-container: success (push run).
- molecule-vm (dispatched run 46958729695): rocky10 23.8 min, oracle10 27.6 min, alma10 58.5 min (rerun of the failed job after a Galaxy cache error during dependency install, unrelated to the code; first attempt died after 80 s). The 130-minute checkpoint rule did not fire. Idempotence `changed=0`, zero AVC findings.
- molecule-node-vm (dispatched run 46958742323): alma10 43.5 min, alma10-core222 43.5 min, oracle10 42.4 min, rocky10 30.0 min, all success.
- The printed rollback reminder is produced inside the nested run, whose output is captured with `no_log`; it is therefore not quoted here.

## Deviations from Plan

None - plan executed exactly as written. Tasks 1 and 2 were verified in one combined dispatch round (accepted by the orchestrator note on VM cost); the refusal cases `rollback-unconfirmed` and `rollback-twice` live in the same ops file as Task 1 and were committed with it, the node ops file and its import with Task 2. One extra shared helper file (`ops_snapshot_panel.yml`) was added to avoid repeating the snapshot tasks.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Files exist: playbooks/rollback.yml, extensions/molecule/shared/ops_snapshot_panel.yml, extensions/molecule/node-vm/ops/rollback.yml. Commits d6a37cc and 9f00fff are on origin/main. `bash scripts/check.sh` ok; acceptance greps and the ops path gate pass.
