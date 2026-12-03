---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 13
subsystem: infra
tags: [fail2ban, firewalld, epel, hardening, molecule]

requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: hardening role with the SSH component (05-12)
provides:
  - fail2ban component of role hardening with its own toggle and an sshd jail that bans through firewalld rich rules
  - ban/unban proof on every VM leg and the node-vm hosts
affects: [05-14, 05-15, 05-17]

status: complete
actuals:
  tokens: 12000
  tasks: 2
  commits: 3
plan_head_before: 6e086c822ad954eccaa7b2c8239cb11aa5f82d48
plan_head_after: 1e2f1f2faad7b584fffebda5ade9ecc81246205c

key-files:
  created:
    - roles/hardening/tasks/fail2ban.yml
    - roles/hardening/templates/50-xvpn-sshd.local.j2
    - roles/hardening/handlers/main.yml
  modified:
    - roles/hardening/defaults/main.yml
    - roles/hardening/meta/argument_specs.yml
    - roles/hardening/tasks/main.yml
    - extensions/molecule/shared/verify_hardening.yml
    - extensions/molecule/container/verify.yml
    - extensions/molecule/node-vm/verify.yml
    - extensions/molecule/node-vm/vars/node-vm.yml
    - extensions/molecule/vm/vars/panel.yml
    - extensions/molecule/vm/prepare.yml

key-decisions:
  - "fail2ban-server/-firewalld/-systemd from EPEL (never the meta-package); epel-release or oracle-epel-release-el10 by distribution; xvpn_hardening_epel_manage skips it"
  - "Role default ignoreip is empty; both VM stands set 192.168.121.0/24 (T-05-22)"
  - "VM prepare pre-installs EPEL + fail2ban so the policy rebuild from fail2ban-selinux happens before semodule -DB"

requirements-completed: [HARD-02]

metrics:
  duration: "about 3h wall (CI waits)"
  completed: 2026-12-03
---

# Phase 5 Plan 13: fail2ban sshd jail through firewalld Summary

fail2ban from EPEL with an sshd jail (backend systemd, banaction firewallcmd-rich-rules, port xvpn_common_ssh_port); a banned TEST-NET-3 address becomes a rich rule in the SSH zone and disappears on unban, proven on alma10, rocky10, oracle10 and both node-vm hosts.

## Accomplishments
- Role: toggle `xvpn_hardening_fail2ban_enabled`, `xvpn_hardening_epel_manage`, maxretry/findtime/bantime/ignoreip with input asserts and argument specs; handler restarts fail2ban unless firewalld is offline; the role never reloads firewalld.
- Verifier section `fail2ban`: jail status, ignoreip contains 192.168.121.0/24, controller address inside it, action chain printed, `banip` -> rich rule in the SSH zone (bounded retries) -> `unbanip` -> rule gone, no `fail2ban-sendmail`.
- Container tier asserts the rendered jail and subpackages; node-vm verify includes the shared hardening verifier on both hosts.

## Evidence (oracle10 leg, run 47004899908)
- `fail2ban-client status sshd`: "Status for the jail: sshd", Currently banned 0, Total banned 0.
- `fail2ban-client get sshd actions`: "The jail sshd has the following actions:" (firewallcmd-rich-rules chain, asserted).
- Observed controller address: 192.168.121.1 (inside the ignored 192.168.121.0/24, CIDR unchanged).
- Rich rule seen after the ban: `rule family="ipv4" source address="203.0.113.9" port ...`.

## CI (HEAD 1e2f1f2): lint, selfsteal, gate, molecule-container success
Leg durations (final run): vm oracle10 24 min, rocky10 24 min, alma10 47 min; node-vm oracle10 31 min, alma10 35 min, rocky10 36 min, alma10-core222 45 min. All under the checkpoint thresholds.

## Deviations from Plan

**1. [Rule 1 - Bug] alma10 legs failed the dontaudit-free probe**
- **Found during:** first molecule-vm / molecule-node-vm dispatch on c7f0d4a (alma10, alma10-core222; rocky/oracle passed).
- **Issue:** installing fail2ban (pulls fail2ban-selinux) rebuilt the policy after `semodule -DB`, re-enabling dontaudit rules, so verify_runtime refused the AVC check.
- **Fix:** extensions/molecule/vm/prepare.yml installs EPEL and the three fail2ban packages before the dontaudit disable (shared by node-vm prepare).
- **Commit:** 1e2f1f2

Otherwise the plan ran as written. Two quirks: the jail port falls back to `ansible_port | default(22)` when `xvpn_common_ssh_port` is undefined; the container verify task names use "Fail2ban |" for the ansible-lint casing rule.

## Known Stubs
None.

## Threat Flags
None.

## Self-Check: PASSED
Files and commits (c7f0d4a, 1e2f1f2 and the feat commit) exist; CI green for HEAD.
