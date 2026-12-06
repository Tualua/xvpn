---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 14
subsystem: hardening
tags: [dnf-automatic, systemd, selinux, molecule]
requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: hardening role with SSH and fail2ban (05-12, 05-13), notify hook xvpn-notify@ (05-04)
provides:
  - dnf-automatic component of role hardening (security-only, no reboot)
  - xvpn-reboot-check timer raising the failure hook while a reboot is pending
  - container proof that all three hardening toggles off create nothing
affects: [05-17, 05-18 docs]
actuals:
  tokens: 6500
  tasks: 2
  commits: 2
plan_head_before: 4b79438839fc402067825fcd26fd9f827dd4ef85
plan_head_after: 7ca1aec446914e34b420dfee754a280bc4975512
commits: 2
tech-stack:
  added: [dnf-automatic, dnf-plugins-core (BaseOS RPMs)]
  patterns: [component toggle with "not managed" semantics, shared VM verifier section]
key-files:
  created:
    - roles/hardening/tasks/dnf_automatic.yml
    - roles/hardening/templates/50-xvpn-notify.conf.j2
    - roles/hardening/templates/xvpn-reboot-check.service.j2
    - roles/hardening/templates/xvpn-reboot-check.timer.j2
  modified:
    - roles/hardening/defaults/main.yml
    - roles/hardening/meta/argument_specs.yml
    - roles/hardening/tasks/main.yml
    - extensions/molecule/shared/verify_hardening.yml
    - extensions/molecule/container/verify.yml
    - extensions/molecule/node/converge.yml
    - extensions/molecule/node/verify.yml
key-decisions:
  - "reboot defaults to never; when-needed only by explicit opt-in, with the daily check timer then stopped"
  - "systemctl actions are skipped under xvpn_common_firewalld_offline (container tier), same convention as fail2ban"
requirements-completed: [HARD-03, HARD-04]
duration: ~3h (mostly CI)
completed: 2026-12-03
status: complete
---

# Phase 5 Plan 14: dnf-automatic and hardening toggles Summary

**Security-only dnf-automatic (apply yes, reboot never) with an OnFailure hook and a daily pending-reboot check, plus container proof that every hardening toggle off creates nothing.**

## Accomplishments
- `dnf_automatic.yml`: installs dnf-automatic and dnf-plugins-core, sets upgrade_type security, download/apply yes, reboot from variable, emit_via stdio, OnFailure drop-in, enables dnf-automatic.timer and xvpn-reboot-check.timer.
- Shared VM verifier section checks both timers enabled, the OnFailure link, automatic.conf values and runs the reboot check (success or hook line in the journal).
- Container: Panel scenario asserts config and units; node scenario sets all three toggles off and asserts no files and no fail2ban-server/dnf-automatic packages.
- CI evidence (`systemctl show -p OnFailure dnf-automatic.service`): `OnFailure=xvpn-notify@dnf-automatic.service.service` on every VM leg; reboot check `start rc=0, no reboot pending`.

## Task Commits
1. Task 1 (tracer): `f18ea4f` (feat)
2. Task 2: `7ca1aec` (test)

## CI for HEAD 7ca1aec
- lint, gate, selfsteal, molecule-container: success.
- molecule-vm: rocky10 21 min, oracle10 25 min, alma10 46 min (first attempt was cancelled by the runner at 38 min with "The operation was canceled", rerun with `gh run rerun --failed` succeeded).
- molecule-node-vm: oracle10 34 min, rocky10 32 min, alma10-core222 36 min, alma10 48 min. All success.
- No dnf-automatic activity was observed before verify (timer only started, first run is delayed).

## Decisions Made
- Reboot-check units are always templated, the timer is enabled only when reboot is never.

## Deviations from Plan
None - plan executed exactly as written. Both tasks were pushed together and verified in one CI round on the final HEAD (allowed by orchestrator notes).

## Issues Encountered
- Runner cancellation of vm alma10 and transient GitHub API TLS timeouts; resolved by rerun/retry.

## Known Stubs
None.

## Next Phase Readiness
Hardening component set complete (HARD-01..04); docs plans 05-17/05-18 should document the toggles ("not managed" semantics, manual removal) and the reboot variable.

## Self-Check: PASSED
Files and commits f18ea4f, 7ca1aec exist on main; CI green on HEAD.
