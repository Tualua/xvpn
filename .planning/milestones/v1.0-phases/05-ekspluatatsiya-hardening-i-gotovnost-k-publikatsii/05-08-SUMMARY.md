---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 08
subsystem: ops-restore
tags: [restore, new-host, crafted-archives, backup, OPS-02, selinux]
requires: [05-07]
provides:
  - restore source (b) xvpn_backup_restore_src (controller path copied to restore-incoming.tar, rw-panel 0600)
  - hardened member checks (slash in name, non-regular entry) with separate format and postgres major refusals
  - roles/backup restore_subpage entry point and xvpn_backup_restore_defer_subpage switch of restore_apply
  - vm ops/restore_new_host.yml (alma10 leg only) and shared/restore_refusal.yml
affects: [05-10, 05-11, 05-17]
tech-stack:
  added: []
  patterns:
    - "refusal helper: nested restore run + proof that marker, secrets sha256 and backend InvocationID did not change"
    - "crafted archives built on the controller with the Python stdlib tarfile module"
key-files:
  created:
    - roles/backup/tasks/restore_subpage.yml
    - extensions/molecule/shared/restore_refusal.yml
    - extensions/molecule/vm/ops/restore_new_host.yml
  modified:
    - roles/backup/tasks/restore_validate.yml
    - roles/backup/tasks/restore_apply.yml
    - roles/backup/meta/argument_specs.yml
    - roles/panel/tasks/secrets.yml
    - playbooks/restore.yml
    - extensions/molecule/vm/side_effect.yml
key-decisions:
  - "The restore playbook starts the subscription page after the panel role reconciled the API token (restore_subpage), because on a new host the token written before the dump is not in the restored database"
  - "The simulated host loss removes the remnawave* Quadlet files too: the Quadlet deployment starts a unit only when its file changed"
  - "restore_stage was left unchanged: it already compared xvpn_panel_secret_immutable_keys and hard-codes no key"
requirements-completed: [OPS-02]
status: complete
duration: 3 h
completed: 2026-12-02
commits: 4
plan_head_before: 960077046621a504c68b2b5b4d39148e03212f11
plan_head_after: 233c0c5fc3d9a94044a1c64e5b8fc00d0b179ca5
actuals:
  tokens: 40000
  tasks: 2
  commits: 4
coverage:
  - deliverable: "new-host restore from a controller archive"
    verification:
      - {kind: molecule-vm, ref: "extensions/molecule/vm/ops/restore_new_host.yml (run 46903590264, alma10)", status: pass}
    human_judgment: false
  - deliverable: "five crafted archives refused without any change"
    verification:
      - {kind: molecule-vm, ref: "extensions/molecule/shared/restore_refusal.yml via restore_new_host.yml (run 46903590264, alma10)", status: pass}
    human_judgment: false
---

# Phase 5 Plan 08: New-host restore and refused crafted archives Summary

A Panel that lost its database volume, secrets, API token and unit files is restored on the enforcing VM from a controller-side archive (`xvpn_backup_restore_src`) with the archive's secrets and data, and five crafted archives are refused before anything changes.

## Accomplishments

- `restore_validate.yml`: source (b) (absolute controller path, stat on the controller, copy to `restore-incoming.tar` 0600, mutually exclusive with `xvpn_backup_restore_archive`); members with a `/` in the name or a non-regular entry are refused with only the offending names printed; manifest format and postgres major are separate assertions with separate messages.
- `roles/panel/tasks/secrets.yml`: the guard message points at `playbooks/restore.yml`; `grep -c 'Phase 5'` went 3 -> 2.
- `ops/restore_new_host.yml` (alma10 leg only): backup, fetch to the controller, simulated host loss (stack stopped, `podman volume rm -f remnawave-db-data`, Quadlet files, secrets, token and admin URL removed), restore, assertions, five refusals, hand-off assertions.

## New-host restore assertions (alma10 leg, green)

Marker present after the restore; `GET /api/nodes` with the newly written token = 200; secrets sha256 equal to the one recorded before the loss; admin URL file re-created; `POST /api/auth/login` with the archive's admin password returned an access token. A9 (token re-created by the bootstrap reconcile after pg_restore) is confirmed.

## Refusals (first line of each message; marker, secrets sha256 and backend InvocationID unchanged after each)

- restore-traversal-member: "Restore validate | refuse path components and non-regular members: the archive has members that are not plain regular files named without a path: ../evil"
- restore-extra-member: "Restore validate | assert the member allowlist: the archive members are not exactly db.dump, panel-secrets.yml and manifest.yml as regular files: ..."
- restore-manifest-format: "Restore validate | assert the manifest format: the archive manifest is not format 1"
- restore-postgres-major: "Restore validate | assert the postgres major: the archive postgres major 17 differs from the configured image docker.io/library/postgres:18.4"
- restore-secrets-mismatch: "Restore stage | assert the stored secrets belong to the archive: the Panel secrets file on this host differs from the archive in a key that belongs to the initialised database; ..."

## Hand-off state for Plans 05-10 and 05-11

- Identical to before the loss: panel-secrets.yml (byte-identical; admin password, app_secret, postgres password and gate values unchanged; vars/panel.yml holds no secret values, so nested converges see no divergence), image refs and Quadlet units (re-rendered identically).
- Re-created: database volume `remnawave-db-data` (holds archive-time data), `secrets/api-token` (new value, valid), `secrets/admin-url`.
- The marker squad was in the archive; the file deletes it at the end so later ops see the original Panel (small difference from the plan text, which left it in the database).
- The recorded backend InvocationID and token checksum are re-pointed to the restarted state.
- Known leftover: a refused run leaves `restore-incoming.tar` and `.restore` on the host; the ops file removes them, the role does not (an operator re-run overwrites both).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] gitleaks flagged `xvpn_ops_nh_secrets`** - the variable (key contains "secret", literal path value) failed the lint job on the first push. Renamed to `xvpn_ops_nh_panel_file`. Commit b43be52.

**2. [Rule 1 - Bug in test design] Stopped stack was never started by the converge** - the LSR podman role starts a unit only when its file changed, so with unchanged Quadlet files the backend never came up (bootstrap timed out after 300 s). The simulated host loss now removes the `remnawave*` Quadlet files (as on a real new host) and reloads the user manager. Commit c2a2ec9.

**3. [Rule 1 - Bug] Subscription page failed to start on a new host** - restore_apply started the page with the token written before the dump, which the restored database no longer holds. Added `xvpn_backup_restore_defer_subpage` and a new `restore_subpage` entry point; `playbooks/restore.yml` defers the start until the panel role reconciled the token. Other callers keep the start inside restore_apply. Commit 233c0c5.

**4. [Plan structure] One production commit for both tasks** - the task 2 content (refusals, helper) was written together with task 1 and both were proven by one combined molecule-vm dispatch on the final HEAD (allowed by the orchestrator notes, each VM round costs 20-40 min).

**Total deviations:** 3 auto-fixed, 1 structural. **Impact:** none on scope; two molecule-vm rounds failed (alma10) before the green round.

## Verification

- `bash scripts/check.sh` OK locally before each push; local probe of source (b) fails with the controller-path message and without `is undefined`; ops path gate passes; all grep acceptance criteria hold (negative cases 5, order guard 1, hand-off mention present).
- CI for HEAD 233c0c5: lint, gate, selfsteal, molecule-container success; molecule-vm run 46903590264 success on all three legs, zero AVC on the alma10 leg.
- Leg durations (run 46903590264): alma10 37 min 37 s (14:31:36 - 15:09:13), rocky10 27 min 49 s, oracle10 24 min 41 s.

## Known Stubs

None.

## Threat Flags

None. T-05-12 and T-05-39 mitigations are proven by the VM negatives above.

## Self-Check: PASSED

Created files exist (restore_subpage.yml, restore_refusal.yml, restore_new_host.yml); commits 0662411, b43be52, c2a2ec9, 233c0c5 are on main and pushed.
