---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 10
subsystem: infra
tags: [podman, quadlet, update, backup, state-file, ansible, molecule]

requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: image ref validator (05-09), backup script and script.yml (05-03)
provides:
  - podman_rootless entrypoints image_deployed (refs read from rendered Quadlet files) and image_state (state file format 1)
  - backup entrypoint pre_update (Postgres major guard, script install, pre-update dump, state recording for the Panel)
  - state recording on edge and node hosts
  - VM proof of the update path on a host without a backup directory
affects: [05-11 rollback, 05-17 update guide]

actuals:
  tokens: 14000
  tasks: 2
  commits: 2
plan_head_before: 575142f38ae1f0815343388e1d038122c7bce798
plan_head_after: b26580171392d00d5ee1a597f64a427dab9f6f7d

tech-stack:
  added: []
  patterns:
    - "Deployed refs come from the Image= line of the rendered Quadlet files, never from the state file"
    - "State file written by one root-scope task, only when the component entry changes"

key-files:
  created:
    - roles/podman_rootless/tasks/image_deployed.yml
    - roles/podman_rootless/tasks/image_state.yml
    - roles/backup/tasks/pre_update.yml
    - extensions/molecule/vm/ops/update_rollback.yml
  modified:
    - roles/podman_rootless/defaults/main.yml
    - roles/podman_rootless/meta/argument_specs.yml
    - roles/backup/meta/argument_specs.yml
    - roles/panel/tasks/main.yml
    - roles/edge/tasks/main.yml
    - roles/node/tasks/present.yml
    - extensions/molecule/vm/side_effect.yml
    - extensions/molecule/container/verify.yml

key-decisions:
  - "pre_update includes script.yml before the dump, so a Phases 2-4 host without a backup directory dumps successfully"
  - "A stopped remnawave-db.service fails the run with a message naming the recovery path; no skip variable"
  - "Check mode skips the database check and the dump, prints 'would dump', and leaves the single write task under normal check-mode semantics"
  - "Unchanged refs with a missing state entry write only current (idempotent first record on upgraded hosts)"

requirements-completed: [OPS-03, OPS-04]

duration: 3h
completed: 2026-12-02
status: complete
---

# Phase 5 Plan 10: Update path with pre-update dump Summary

**Changing one pinned backend/Postgres/Valkey/subscription ref now dumps the Panel database first (even on a host with no backup directory or script), then records previous/current/predump in a root-only state file; edge and node record their refs without a dump; a Postgres major change is refused before anything changes.**

## Accomplishments

- `image_deployed.yml` reads the `Image=` lines of the service user's rendered Quadlet files (check-mode safe); `image_state.yml` writes `{{ xvpn_podman_rootless_home_root }}/state/image-tags.yml` (dir 0700, file 0600, root) only when a component entry changes.
- `roles/backup/tasks/pre_update.yml`, called from the panel role between secrets and stack: Postgres major guard (message contains `manual dump/restore procedure`), `script.yml` include, database-running check, `xvpn-panel-backup --kind pre-update`, state recording for `panel`.
- Edge (`traefik`, `decoy`) and node (`node`) record their refs before their units change, no dump.
- Container tier: negative case `postgres-major-change` (units unchanged by sha256), state file assertion (root 0600, panel and edge `current` filled).
- VM tier (`vm/ops/update_rollback.yml`, alma10 only): backup dir, marker and script removed, backend tagged with local alias `localhost/xvpn-test/backend:3.4.12`, nested converge; asserts dir recreated 0700, exactly one `-pre-update` archive older than the new unit file, alias in `Image=`, backend healthy, state fields.

State file after the VM update (refs only):

```
panel:
  current:  backend localhost/xvpn-test/backend:3.4.12, postgres docker.io/library/postgres:18.4,
            subscription docker.io/remnawave/subscription-page:8.0.1, valkey docker.io/valkey/valkey:9.2.1-alpine
  previous: same, backend docker.io/remnawave/backend:3.4.11
  predump:  xvpn-panel-20261202T184715Z-pre-update.tar
  rolled_back: false
```

## CI for HEAD b265801 (b26580171392)

- lint, gate, selfsteal: success. molecule-container: success (25 min).
- molecule-vm (dispatched run 46939778200): rocky10, oracle10, alma10 success; alma10 leg 36.5 min (18:25 to 19:01 UTC), far below the 100 minute stop; idempotence executed successfully.
- molecule-node-vm (dispatched run 46946612821): alma10, alma10-core222, oracle10, rocky10 success.
- Task 1 and Task 2 were pushed together and verified in one combined dispatch round (accepted by the orchestrator note on VM cost).

## Deviations from Plan

None - plan executed exactly as written. The one-round combined dispatch of both tasks is an orchestrator-approved cost choice.

## Known limitations

- The script template embeds the refs at render time; the pre-update dump renders it with the new refs, so the archive manifest image fields show the refs about to be deployed (the Postgres major is unchanged by the guard, so restore validation is unaffected).
- The VM hand-off leaves the Panel on the alias ref with the state file filled; Plan 05-11 consumes it.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Files exist: image_deployed.yml, image_state.yml, pre_update.yml, update_rollback.yml. Commits a78353e and b265801 are on origin/main. `bash scripts/check.sh` ok; all acceptance greps pass.
