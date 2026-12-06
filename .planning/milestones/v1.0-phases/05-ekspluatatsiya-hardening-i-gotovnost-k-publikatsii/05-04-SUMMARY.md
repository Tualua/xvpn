---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 04
subsystem: ops-alerts
tags: [webhook, failure-hook, backup-age, systemd-timer, molecule-vm, OPS-01, OPS-05]
requires: [05-02, 05-03]
provides:
  - shared/files/xvpn_webhook_sink.py + shared/webhook_sink.yml (transient unit xvpn-molecule-webhook-sink, 127.0.0.1:18099, log /var/lib/xvpn-molecule/webhook.log, lines "<content-type>TAB<body>")
  - vm stand vars xvpn_notify_webhook_url (loopback sink, fixture-marked) and xvpn_notify_webhook_allow_http
  - extensions/molecule/vm/ops/alerts.yml (system and rw-panel user scope delivery, secrecy check, backup-age case)
  - xvpn_backup_max_age_hours (50), script mode --check-age, marker backups/.deployed
  - system units xvpn-panel-backup-age.service and .timer (hourly, OnFailure hook)
affects: [05-05, 05-06, 05-14, 05-17]
plan_head_before: 12642c4b936e13fea8c3c3e27e204ca0464dc96c
plan_head_after: b69a38f69dab1ae8be796fbb7a99ceadd1beaba7
actuals:
  tokens: 14000
  tasks: 2
  commits: 2
tech-stack:
  added: []
  patterns:
    - "stdlib Python sink as a transient systemd unit for webhook assertions, polled by line offset"
    - "system timer watching a user-timer product, so a broken user manager cannot silence the alert"
key-files:
  created:
    - extensions/molecule/shared/files/xvpn_webhook_sink.py
    - extensions/molecule/shared/webhook_sink.yml
    - extensions/molecule/vm/ops/alerts.yml
    - roles/backup/templates/xvpn-panel-backup-age.service.j2
    - roles/backup/templates/xvpn-panel-backup-age.timer.j2
  modified:
    - extensions/molecule/vm/prepare.yml
    - extensions/molecule/vm/vars/panel.yml
    - extensions/molecule/vm/side_effect.yml
    - roles/backup/defaults/main.yml
    - roles/backup/meta/argument_specs.yml
    - roles/backup/tasks/main.yml
    - roles/backup/templates/xvpn-panel-backup.sh.j2
key-decisions:
  - "Sink is test stand only; the stand URL carries the '# xvpn-test-fixture: non-secret' marker so the DOC-04 gitleaks rule stays strict elsewhere"
  - "Age is measured from the newest scheduled archive, or from the .deployed marker (force: false, first deploy time) before any archive exists"
  - "xvpn_backup_max_age_hours is coupled to xvpn_backup_calendar in defaults and argument_specs"
requirements-completed: [OPS-01, OPS-05]
duration: ~110min
completed: 2026-12-02
status: complete
---

# Phase 5 Plan 04: Webhook delivery proof and backup staleness check Summary

**Failure hooks from system and rw-panel user scope are proven to reach an HTTP receiver on the enforcing Panel VM with the URL absent from journal and ps, and an hourly system timer raises the same hook when the newest backup is older than 50 hours.**

## Performance

- **Tasks:** 2 (tracer + auto), **Files:** 12
- CI for HEAD b69a38f: lint (core 2.21 and 2.22) success; molecule-container (6 jobs) success; molecule-vm dispatched run 46817238480 success on all three legs.
- Measured molecule-vm leg durations: alma10 25m57s, rocky10 22m39s, oracle10 21m48s (plan estimate ~30 min; within budget).
- The molecule-vm idempotence pass ended with `changed=0` on alma10. The zero-AVC check passed with the system age service active, which resolves the flagged SELinux assumption: the system unit running as rw-panel reads the 0700 backup directory without a denial.

## Accomplishments

- Webhook sink and `ops/alerts.yml`: a failed transient system unit posts `<host>: xvpn-molecule-hook-probe.service: failed (result=exit-code)` and a failed rw-panel `xvpn-panel-backup.service` posts `<host>: xvpn-panel-backup.service: failed (result=exit-code)`, both with `text/plain; charset=utf-8` (exact-line and content-type asserts in the play). The user-scope case first asserts the three companion files (curl, body, content-type) are rw-panel 0600.
- Secrecy: `journalctl -b` and `ps -eo args` contain no `18099/hook` (bracketed grep pattern so the check itself cannot self-match).
- Backup age: aged archives (touch -d '-3 days') make `xvpn-panel-backup-age.service` fail and the system hook posts `xvpn-panel-backup-age.service: failed (result=exit-code)`; after a fresh backup it succeeds. Original mtimes are restored with `touch -d @epoch`.
- The alerts play re-points the recorded backend InvocationID after it restarts the backend (same as ops/backup.yml), so the post-converge idempotence comparison stays valid.

## Task Commits

1. Task 1 (tracer): `984626e` feat(05-04) sink stand and VM proof of both scopes
2. Task 2: `b69a38f` feat(05-04) backup staleness check

Per the dispatch note both tasks were verified by one molecule-vm round on HEAD (b69a38f), which includes Task 1.

## Deviations from Plan

None - plan executed as written. One local fix before commit: ansible-lint risky-shell-pipe on the two secrecy shells, fixed with `set -o pipefail` (Rule 1, inside Task 1 before its commit).

## Known Stubs

None.

## Threat Flags

None. The sink listens on loopback only and exists on the test VM only.

## Next Phase Readiness

`shared/webhook_sink.yml` is ready for reuse in the node-vm stand (05-06) and hardening (05-14). `ops/alerts.yml` can be extended by 05-05. The backup guide (05-17) must state the max-age/calendar coupling and that on an upgraded installation the first age baseline is the `.deployed` marker.

## Self-Check: PASSED

All listed files exist, commits 984626e and b69a38f are in history on origin/main.
