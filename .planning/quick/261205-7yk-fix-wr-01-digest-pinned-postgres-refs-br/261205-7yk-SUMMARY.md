---
phase: quick-261205-7yk
plan: 01
status: complete
requirements: [WR-01]
commits: 4
plan_head_before: f01d5f90947b0d71bacfcc14c0afe44deefae045
plan_head_after: a2d27c49efd0e280eee17eacd1626ef4199bd833
actuals:
  tasks: 3
  commits: 4
completed: 2026-12-05
---

# Quick 261205-7yk: WR-01 digest-pinned Postgres refs

One shared derivation (`roles/backup/tasks/postgres_major.yml`: strip `@digest`, take the last `/` segment, tag digits) now feeds the backup manifest, the restore major gate and the pre-update major gate. Digest support is kept.

## Commits

- 4f25c04 fix(backup): derive the postgres major from the tag, not the digest (WR-01)
- 0f3fe0b fix(backup): restore and pre-update major gates accept digest-pinned refs (WR-01)
- 1304320 fix(test): restore the non-secret fixture markers dropped from verify.yml (WR-01)
- a2d27c4 docs(05): mark WR-01 fixed

## Deviations

**1. [Rule 1 - Bug] Fixture markers stripped from verify.yml.** My first edit removed every `# xvpn-test-fixture: non-secret` marker in the file (to avoid them on new lines); gitleaks in CI lint (47486393023) flagged 7 pre-existing notify webhook lines. Restored in 1304320. The new case builds the digests with Jinja (`'a' * 64`) to stay under the 160 column limit, so it needs no marker.

The restore gate additionally requires a non-empty derived major (threat T-q7yk-01). The restore and pre-update gates are not exercised with a digest ref in the VM tier (see below).

## VM tier digest case: skipped by design

A real digest-pinned ref in the VM update/rollback ops needs skopeo/podman inspect at test time and would trigger a Postgres redeploy in the update op. Parsing is fully covered by the container case `postgres-major-from-ref` (5 refs: tag, digest with letter-first and digit-first hex, registry port + digest, port + digest without tag); the VM run proves the tag-pinned path is unchanged.

## Self-Check: PASSED

- Files present: roles/backup/tasks/postgres_major.yml, roles/backup/meta/argument_specs.yml, docs/variables.md, roles/backup/tasks/script.yml, roles/backup/templates/xvpn-panel-backup.sh.j2, roles/backup/tasks/restore_validate.yml, roles/backup/tasks/pre_update.yml, extensions/molecule/container/verify.yml
- `scripts/check.sh` exit 0 before push; no `split(':')` on image refs left in roles/backup outside postgres_major.yml
- Commits 4f25c04, 0f3fe0b, 1304320, a2d27c4 on origin/main
- CI on 0f3fe0b: gate 47486393032 success, selfsteal 47486393084 success, lint 47486393023 failure (gitleaks markers, fixed in 1304320), molecule-container 47486393004 cancelled (superseded)
- CI on 1304320: gate 47486944516 success, lint 47486944592 success, selfsteal 47486944438 success, molecule-container 47486944482 success
- molecule-vm (dispatched) 47489088020: success (rocky10, oracle10, alma10)
- WR-01 fixed, `open: 0` in 05-REVIEW-DISPOSITION.md
