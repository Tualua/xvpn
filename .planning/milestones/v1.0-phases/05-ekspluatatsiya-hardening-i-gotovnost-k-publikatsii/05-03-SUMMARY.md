---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 03
subsystem: ops-backup
tags: [backup, pg_dump, systemd-user-timer, rotation, OPS-01, selinux]
requires: [05-02]
provides:
  - role xvpn.remnawave.backup (entrypoint main, internal script.yml)
  - /usr/local/sbin/xvpn-panel-backup (--kind scheduled|pre-update, last stdout line = archive name)
  - archive contract xvpn-panel-<ts>[-pre-update].tar = {db.dump, panel-secrets.yml, manifest.yml (format 1)}
  - vm ops/backup.yml (archive content, A8 restore-flags spike, rotation, failure isolation)
affects: [05-04, 05-07, 05-08, 05-10, 05-11, 05-17]
tech-stack:
  added: []
  patterns:
    - "root-owned script in /usr/local/sbin with every setting baked in by Jinja, run by a user timer"
    - "password handed to podman exec by variable name only (--env NAME)"
    - "tmp dir inside the 0700 backup dir + mv + rotation only after mv"
key-files:
  created:
    - roles/backup/defaults/main.yml
    - roles/backup/meta/main.yml
    - roles/backup/meta/argument_specs.yml
    - roles/backup/tasks/main.yml
    - roles/backup/tasks/script.yml
    - roles/backup/templates/xvpn-panel-backup.sh.j2
    - roles/backup/templates/xvpn-panel-backup.service.j2
    - roles/backup/templates/xvpn-panel-backup.timer.j2
    - extensions/molecule/vm/ops/backup.yml
  modified:
    - playbooks/panel.yml
    - extensions/molecule/vm/side_effect.yml
key-decisions:
  - "Archive layout (D-02) is exactly db.dump, panel-secrets.yml, manifest.yml with format: 1; rotation counts only finalized archives of the same kind"
  - "script.yml is self-sufficient (directory 0700 + script), so pre-update callers need no prior role run"
  - "ops/backup.yml loads the panel role defaults before the stand vars so include_role of the backup role renders the same script as the converge"
  - "The ops play proves the backend InvocationID check itself and re-points the recorded value after the db-stopped restart, because it runs before side_effect.yml compares it"
requirements-completed: [OPS-01]
status: complete
duration: 120 min
completed: 2026-12-02
commits: 5
plan_head_before: 61bd37e53215328906a62a80a925bcec01071e10
plan_head_after: 8abd07ee32d7325d82278d6512ab07b115dc123f
actuals:
  tokens: 20000
  tasks: 2
  commits: 5
---

# Phase 5 Plan 03: Panel database backup Summary

Daily Panel database dump by an rw-panel user timer into self-contained 0600 archives (db.dump, panel-secrets.yml, manifest.yml), rotated to the newest N per kind, with a failed dump leaving no trace except the shared failure hook; proven on all three enforcing VM legs without AVC.

## Tasks

| Task | Name | Commits |
|------|------|---------|
| 1 | Tracer: rw-panel timer service writes one self-contained archive | af57441, 34cf759 (assert normalized calendar), 62b9baf (quote manifest assertions) |
| 2 | Rotation of the last N archives and failure isolation | 96d59ab, 8abd07e (InvocationID check across the db-stopped case) |

Task 2 was committed on top of the Task 1 fixes before the first green VM run, because each VM round costs 15-25 minutes; the green dispatched run (46809430287) is for HEAD 8abd07e and covers both tasks.

## Evidence

- Archive (alma10 leg): `/var/lib/xvpn/rw-panel/backups/xvpn-panel-20261202T043243Z.tar`, `tar -tf`: `db.dump`, `panel-secrets.yml`, `manifest.yml`. Mode 0600, directory 0700, owner rw-panel (asserted).
- pg_hba method of the local socket (all legs): `local all all trust` and `local replication all trust`. The password path (`--env PGPASSWORD`, name only) is wired but unused with local trust (RESEARCH A7 confirmed: container-local socket reachable).
- A8 early spike (all three legs): `pg_restore --clean --if-exists --no-owner -1` run twice into scratch database `xvpn_a8_probe` returned rc 0 both times; the scratch database and the copied dump were removed in `always` and `psql -lqt` no longer lists it. Plan 05-07 can build on these flags.
- Rotation: with `xvpn_backup_keep: 2`, three runs spaced by 2 s leave exactly the two newest scheduled archives (asserted on every leg); the role is then re-included with the default.
- Failed run (database unit stopped): `Result=exit-code`, archive names unchanged, no `.partial.*`, hook line in the journal: `alma10: xvpn-panel-backup.service: failed (result=exit-code)` (same form on rocky10 and oracle10); backend answers 200 again after restart.
- Zero AVC in verify_runtime on all legs (RESEARCH A3 confirmed: a script in `/usr/local/sbin` runs from the rw-panel user manager under enforcing SELinux). `grep -rcE 'setenforce|SecurityLabelDisable|--privileged' roles/backup` = 0.
- Timer: enabled, calendar `daily` (systemd shows `*-*-* 00:00:00`), `Persistent=yes`.
- CI for HEAD 8abd07e: lint (rerun after a Galaxy cache flake), gate, selfsteal, molecule-container, molecule-vm all success.
- molecule-vm leg durations (run 46809430287): oracle10 18.5 min, alma10 23.4 min, rocky10 25.2 min (plan estimate for alma10 about 26 min, limit 120).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Timer calendar assertion used the unnormalized value**
- **Found during:** Task 1 VM run
- **Issue:** systemd reports `OnCalendar=*-*-* 00:00:00` for `daily`
- **Fix:** assert the normalized form
- **Files modified:** extensions/molecule/vm/ops/backup.yml
- **Commit:** 34cf759

**2. [Rule 1 - Bug] Unquoted `format: 1` assertion parsed as a YAML mapping**
- **Found during:** VM run (Conditional expressions must be strings)
- **Fix:** quoted both manifest assertions
- **Commit:** 62b9baf

**3. [Rule 3 - Blocking] Backend InvocationID comparison in side_effect.yml broke after the db-stopped case**
- **Found during:** VM run; the ops play restarts the backend through the database dependency and runs before the comparison
- **Fix:** the ops play performs the same comparison first, then re-points the recorded value after the restart
- **Commit:** 8abd07e

**4. [Rule 3 - Blocking] script.yml lacked the `postgres.env` reference required by the acceptance gate**
- **Fix:** the env file path is computed in script.yml and baked into the script
- **Commit:** af57441

Tasks 1 and 2 were verified by one combined VM dispatch instead of one per task (see Tasks).

## Known Stubs

None.

## Threat Flags

None. The archive holds secrets by design (T-05-03): umask 077, 0600 file, 0700 directory.

## Self-Check: PASSED

- roles/backup (defaults, meta x2, tasks x2, templates x3), extensions/molecule/vm/ops/backup.yml exist
- commits af57441, 34cf759, 62b9baf, 96d59ab, 8abd07e are ancestors of HEAD
