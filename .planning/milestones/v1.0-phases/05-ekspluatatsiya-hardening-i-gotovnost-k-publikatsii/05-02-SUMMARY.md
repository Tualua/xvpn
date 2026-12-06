---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 02
subsystem: ops-alerting
tags: [notify, systemd, OnFailure, webhook, DOC-04, gitleaks]
requires: [05-01]
provides:
  - role xvpn.remnawave.notify (entrypoints main, user_hook)
  - /usr/local/sbin/xvpn-notify and template unit xvpn-notify@.service (system and user scope)
  - DOC-04 gates for the webhook URL (check_no_log, gitleaks, self-test planted-webhook)
affects: [05-03, 05-04, 05-05, 05-06, 05-14]
tech-stack:
  added: []
  patterns:
    - "secret URL only in a curl -K config (0600), validated into booleans under no_log"
    - "hook companion files derived from the --config path (.body, .content-type)"
key-files:
  created:
    - roles/notify/defaults/main.yml
    - roles/notify/meta/main.yml
    - roles/notify/meta/argument_specs.yml
    - roles/notify/tasks/main.yml
    - roles/notify/tasks/user_hook.yml
    - roles/notify/templates/xvpn-notify.sh.j2
    - roles/notify/templates/xvpn-notify@.service.j2
  modified:
    - playbooks/panel.yml
    - scripts/check_no_log.py
    - scripts/check.sh
    - .gitleaks.toml
    - extensions/molecule/container/verify.yml
key-decisions:
  - "URL validity is computed into booleans by a no_log set_fact; the refusing assert names the variable in a static message and references only booleans, so the message stays visible"
  - "check_no_log skips static (Jinja-free) fail_msg/success_msg text; a message with a Jinja expression is still checked (decoy webhook message)"
  - "SENSITIVE uses webhook_ followed by word characters (not any webhook word) so the SECRET_FILE entry for the curl config is load-bearing on its own"
requirements-completed: [OPS-05]
status: complete
duration: 95 min
completed: 2026-12-02
commits: 2
plan_head_before: 58a1097
plan_head_after: d32e8c7
actuals:
  tokens: 14000
  tasks: 2
  commits: 2
---

# Phase 5 Plan 02: Shared failure hook (notify role) Summary

Role notify gives every host one OnFailure hook: a safe-alphabet journal line always, an optional webhook whose URL lives only in a 0600 curl config, with the DOC-04 gates extended and the hook proven end to end in the container tier.

## Accomplishments

- Hook script renders `<host>: <unit>: failed (result=<Result>)` from hostname, unit name and systemd Result only (reduced to a safe alphabet); the Result contract is documented in the script header. Webhook POST via `curl -K <config>` with `--proto-redir '=https'`, body and Content-Type read from `<config>.body` / `.content-type` (derived from the config path, a missing companion is a logged hook error, exit 1).
- Container probe (all 3 platforms, both core lines): a transient failing unit with OnFailure on the hook leaves the line `<host>: xvpn-molecule-hook-probe.service: failed (result=exit-code)` tagged xvpn-notify in the journal.
- Refusals (placeholder URL, plain http without the allow flag) name `xvpn_notify_webhook_url` without echoing the value and leave `/etc/xvpn/notify` byte-identical (find snapshot before and after). Valid URL gives `webhook.curl` root 0600; empty URL removes it.
- `user_hook` entrypoint installs the user-scope unit plus `notify-webhook.curl` (only with URL), `.body` and `.content-type` under `<home>/secrets` (owner service user, 0600).
- Gates: check_no_log SENSITIVE plus SECRET_FILE entries with 3 decoys; gitleaks `webhook_url` keyword in both rules with self-test case `planted-webhook`.

Load-bearing proof of the decoys (observed locally): reverting the SECRET_FILE extension gives exit 1 with `decoy 'decoy webhook curl' was not flagged`; removing the SENSITIVE entry for the URL variable gives exit 1 with `decoy 'decoy webhook url' was not flagged`.

CI for HEAD d32e8c7: lint, gate, selfsteal and molecule-container (6 legs) success; idempotence passed.

## Deviations from Plan

**1. [Rule 1 - Bug] no_log on the URL assert would censor the refusal message**
- Found during: Task 1. With no_log true, Ansible replaces a failed result message, so the negative cases could not see the variable name.
- Fix: validity is computed under no_log into booleans; the assert has no no_log and references only booleans; check_no_log learned to skip static (Jinja-free) fail_msg/success_msg text (`scripts/check_no_log.py`, committed in Task 1 because check.sh needed it). Extra decoy `decoy webhook message` keeps Jinja messages flagged.

**2. [Rule 1 - Bug] SENSITIVE `\bwebhook\w*\b` made the SECRET_FILE decoy non-load-bearing**
- The broad pattern matched the `webhook.curl` path itself. Narrowed to `\bwebhook_\w+\b`; both decoys are now independently load-bearing.

**3. [Rule 3 - Blocking] gitleaks `webhook_url` rule flagged prose in later plan docs**
- `.planning/` is scanned. Example values after `xvpn_notify_webhook_url:` in 05-02, 05-04, 05-06 PLAN.md were reworded ("set to"). Later plans that put a literal URL under this key in files under `extensions/molecule/` or `scripts/gate/` must end the line with `# xvpn-test-fixture: non-secret`; elsewhere use a placeholder.

**4. Task 1 CI wait**: the first lint run on Task 1 (64084f1) failed on a Galaxy 502 download (infrastructure). Task 2 was pushed next and CI for d32e8c7 (covers both tasks) is fully green.

**Total deviations:** 4 (2 bug, 1 blocking, 1 CI infrastructure). **Impact:** none on scope.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model.

## Self-Check: PASSED

Created files exist (roles/notify/*, SUMMARY), commits 64084f1 and d32e8c7 are on origin/main, CI green for d32e8c7.
