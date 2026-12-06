---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 05
subsystem: ops-alerts
status: complete
tags: [cert-check, openssl, systemd-timer, failure-hook, molecule-vm, OPS-05]
requires: [05-02, 05-04]
provides:
  - role notify vars xvpn_notify_cert_targets, xvpn_notify_cert_warn_days (14), xvpn_notify_cert_calendar (daily)
  - /usr/local/sbin/xvpn-cert-check, /etc/xvpn/notify/cert-targets, /etc/xvpn/notify/cert-warn-days
  - system units xvpn-cert-check.service (OnFailure hook) and xvpn-cert-check.timer
  - panel.yml targets for the Panel and subscription domains
affects: [05-06, 05-14, 05-17]
plan_head_before: 6eec69910a6cbf838da582a8a3e8e3a017c5dd2b
plan_head_after: bf2a722f4b5ba8146a710773e7da9a79250a4bd4
requirements-completed: [OPS-05]
actuals:
  tokens: 20000
  tasks: 2
  commits: 4
tech-stack:
  added: []
  patterns:
    - "SNI TLS probe of the local Traefik entrypoint with openssl x509 -checkend/-checkhost and default-certificate refusal"
key-files:
  created:
    - roles/notify/tasks/cert_check.yml
    - roles/notify/templates/xvpn-cert-check.sh.j2
    - roles/notify/templates/xvpn-cert-check.service.j2
    - roles/notify/templates/xvpn-cert-check.timer.j2
  modified:
    - roles/notify/defaults/main.yml
    - roles/notify/meta/argument_specs.yml
    - roles/notify/tasks/main.yml
    - playbooks/panel.yml
    - extensions/molecule/vm/ops/alerts.yml
    - extensions/molecule/container/verify.yml
key-decisions:
  - "The targets file always starts with a '# address servername' header line; the script skips comment lines. ansible.builtin.copy refuses empty content, which an empty target list renders"
  - "Hostname match is read from the checkhost output text, not its exit status"
duration: 3h
completed: 2026-12-02
---

# Phase 5 Plan 05: Certificate check Summary

Daily openssl SNI probe of the Panel and subscription certificates against the local Traefik entrypoint; an expiring, wrong-host, default Traefik or unanswered certificate fails xvpn-cert-check.service and raises the shared OnFailure hook (journal, webhook when set).

## Accomplishments

- Role notify validates targets (host:port, lowercase FQDN), threshold (1..36500) before any change, installs openssl, the script, service and timer; timer is enabled only with targets.
- panel.yml feeds `127.0.0.1:443` with the Panel domain and, when `xvpn_panel_subscription_enabled`, the subscription domain.
- VM case (vm/ops/alerts.yml): the service succeeds with 14 days, fails with 36500 days and the sink receives `<host>: xvpn-cert-check.service: failed (result=exit-code)`, succeeds again after restore.
- Container verify: `systemd-analyze verify` over the five system units, negative case `notify-cert-target-invalid` (targets file hash unchanged), empty target list leaves the timer not enabled.

## CI for HEAD bf2a722

lint, molecule-container, molecule-vm (3 legs, dispatch run 46835043808) all success. VM leg durations: alma10 25 min, oracle10 22 min, rocky10 21 min (run 46828125620 on 833cc63: 24 / 24 / 18 min). Sink-line assertion passes quietly in the VM case; the matched line is `text/plain; charset=utf-8<TAB><host>: xvpn-cert-check.service: failed (result=exit-code)`.

## Deviations from Plan

**1. [Rule 1 - Bug] Empty targets rendered empty copy content**
- Found during: Task 2 (molecule-container verify, empty target list)
- Fix: header comment line in the targets file; script and verify skip comments
- Commit: 833cc63

**2. [Rule 3 - Blocker] yamllint line length 170 > 160 in verify.yml**
- Fix: folded the assertion; commit bf2a722

**3. Verification combined:** both tasks were proven in one CI round on HEAD (permitted by the dispatch brief); the first container run on 548112b failed on deviation 1 and the first VM run was cancelled by me.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Files exist, commits 152a9da, 548112b, 833cc63, bf2a722 are on origin/main, acceptance greps and the ops path gate pass.
