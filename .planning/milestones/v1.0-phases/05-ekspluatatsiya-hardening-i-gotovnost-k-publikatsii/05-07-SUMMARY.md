---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 07
subsystem: ops-restore
tags: [restore, pg_restore, backup, playbook, OPS-02, selinux]
requires: [05-03, 05-06]
provides:
  - playbooks/restore.yml (validate and stage, import panel.yml, apply the dump)
  - backup entry points restore_validate, restore_stage, restore_apply (shared with the rollback of a later plan)
  - test helpers shared/nested_playbook_run.yml and shared/panel_marker.yml
  - vm ops/restore.yml (alma10 leg only): same-host restore proof and the unconfirmed refusal
affects: [05-08, 05-10, 05-11, 05-17]
tech-stack:
  added: []
  patterns:
    - "multi-play playbook loads role defaults with include_role tasks_from expose_defaults public true at the top of each play"
    - "pg_restore runs inside the running database container with the password expanded from the container's own environment"
key-files:
  created:
    - playbooks/restore.yml
    - roles/backup/tasks/restore_validate.yml
    - roles/backup/tasks/restore_stage.yml
    - roles/backup/tasks/restore_apply.yml
    - extensions/molecule/shared/nested_playbook_run.yml
    - extensions/molecule/shared/panel_marker.yml
    - extensions/molecule/vm/ops/restore.yml
  modified:
    - roles/backup/defaults/main.yml
    - roles/backup/meta/argument_specs.yml
    - extensions/molecule/vm/side_effect.yml
    - scripts/check_no_log.py
key-decisions:
  - "Only remnawave.service is stopped; remnawave-db.service must be active before pg_restore (asserted with a recovery message)"
  - "A failed pg_restore (single transaction, database unchanged) starts the backend again before failing"
  - "The subscription page requires the backend, so restore_apply starts it again whenever its unit file exists"
  - "xvpn_backup_restore_src is accepted in the specs but refused while non-empty; the controller-path source belongs to the new-host plan"
  - "The archive manifest is read with tar -xOf, so no file under the .restore staging path is slurped without no_log"
requirements-completed: [OPS-02]
status: complete
duration: 5 h
completed: 2026-12-02
commits: 4
plan_head_before: e406c83e4fe36c46d4ac6e3ffc0d6ee9a0bfb2f3
plan_head_after: 576285b59c854416ec8528b42de6213ebd38db26
actuals:
  tokens: 50000
  tasks: 2
  commits: 4
---

# Phase 5 Plan 07: Same-host Panel restore Summary

One confirmed playbook run (`playbooks/restore.yml`) brings the Panel database back from the newest scheduled archive on the same host: validated archive, staged secrets, `pg_restore --clean --if-exists --no-owner -1` inside the running database container, backend and subscription page back up, token reconciled; without `xvpn_backup_restore_confirm` it refuses before any change. Proven on the enforcing alma10 VM.

## Tasks

| Task | Name | Commits |
|------|------|---------|
| 1 | Tracer: confirmed same-host restore | fabb696, b3ad579 (page restart), 85d7466 (page probe), 576285b (page start rule) |
| 2 | Unconfirmed restore refuses before any change | in fabb696 (the negative case lives in the same ops file as the tracer and was written with it; one combined VM dispatch covers both tasks) |

## Evidence

- Alma10 leg (run 46871004088, HEAD 576285b): restored archive `xvpn-panel-20261202T113839Z.tar` (the newest scheduled archive, taken seconds before). Marker `xvpn-restore-marker` created, backup run, marker deleted (asserted absent), restore run rc 0, marker present again, `GET /api/nodes` with the token file answers 200, the page token is accepted by the Panel API, the subscription domain is routed to the page through Traefik, and the converge after the restore reports no changed task.
- `restore-unconfirmed`: the run without the flag exits non-zero, the output names `xvpn_backup_restore_confirm`, the marker stays absent and the backend InvocationID is unchanged.
- Imported `Panel preflight (read-only)` play ran in the restore run on the already deployed host without a failed task (asserted from the nested JSON).
- Local probe without a VM (ansible-playbook -i localhost, -c local --check, confirm flag, no archive): ends with `no backup archive to restore in /var/lib/xvpn/rw-panel/backups`, no `is undefined`.
- check_no_log: with the `/.restore/` and `panel-secrets.yml` alternatives removed from SECRET_FILE the self test prints `decoy 'decoy restore staging' was not flagged` and exits 1; restored, it exits 0.
- molecule-vm leg durations (run 46871004088): alma10 35.8 min (with the restore ops), oracle10 21.2 min, rocky10 29.2 min (rerun after a Galaxy cache flake; limit 120, alma10 well under the 100 min stop threshold).
- CI for HEAD 576285b: lint success (46870045938), gate, selfsteal, molecule-container success; molecule-vm run 46871004088 success on all three legs (rocky10 after one rerun of the Galaxy cache flake).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Subscription page stayed stopped after the restore**
- **Found during:** VM run 1 (HTTP 502 on the page probe)
- **Issue:** the page `Requires=remnawave.service`; stopping the backend stops it and nothing started it again. A first fix keyed on the page being active before the stop; run 3 showed the page was already inactive because an earlier ops file (database-stopped case) leaves it stopped.
- **Fix:** restore_apply starts `remnawave-subscription-page.service` after the backend is healthy whenever its unit file exists
- **Files modified:** roles/backup/tasks/restore_apply.yml
- **Commits:** b3ad579, 576285b

**2. [Rule 1 - Bug] Page probe judged a status that is 502 by design**
- **Found during:** VM run 1
- **Issue:** a non-browser request for an unknown id is answered by closing the socket (Traefik 502), so the status cannot show that the page is up (verify_subpage documents this)
- **Fix:** the ops file judges the page by its unit being active, by the token it holds being accepted by the Panel API, and by the route answering 200 or 502 (never Traefik's 404)
- **Files modified:** extensions/molecule/vm/ops/restore.yml
- **Commit:** 85d7466

**3. [Rule 3 - Blocking] Backend InvocationID and token checksum records**
- **Issue:** side_effect.yml and verify.yml compare against values recorded after the first converge; the restore restarts the backend on purpose
- **Fix:** the ops file re-points both records after the converge check (same pattern as ops/backup.yml)

**4. Rule 2 - failed pg_restore leaves the Panel down**
- **Fix:** a rescue starts the backend again on the unchanged database (single transaction) before failing; the dump copy inside the container is removed in an `always` block

**5. Acceptance quirk**
- `grep -c 'PGPASSWORD="$POSTGRES_PASSWORD"'` returns 0 with basic regex (the `$P` sequence); the fixed-string grep returns 1. The line is present in restore_apply.yml; the automated verify uses the plain `PGPASSWORD` pattern.

Tasks 1 and 2 were verified by one combined VM dispatch chain; the Galaxy 502/cache flake hit the rocky10 leg once and was rerun.

## Known Stubs

None. `xvpn_backup_restore_src` is a documented reserved variable that is refused while non-empty (new-host plan).

## Threat Flags

None. Mitigations T-05-10 (allowlist, no-same-owner, 0700 stage), T-05-11 (confirm first, proven), T-05-13 and T-05-48 (no_log, extended SECRET_FILE gate), T-05-49 (password never in Ansible vars or argv) are implemented.

## Self-Check: PASSED

- restore.yml, three backup task files, two helpers, ops/restore.yml exist
- commits fabb696, b3ad579, 85d7466, 576285b are ancestors of HEAD
