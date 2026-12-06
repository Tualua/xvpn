---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 12
subsystem: infra
tags: [ssh, hardening, sshd, ansible, molecule]

requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: notify role and playbook layout (05-02..05-11)
provides:
  - role xvpn.remnawave.hardening with the SSH component and its own toggle
  - key-session lockout guard and sshd -T assertions
  - shared verifier extensions/molecule/shared/verify_hardening.yml
affects: [05-13, 05-14, 05-17]

actuals:
  tokens: 14000
  tasks: 2
  commits: 2
plan_head_before: e6564b3d5c4615e3b00206114fb268028d846fd7
plan_head_after: 0ff9e09ec24cf59ee102b049a6e0b35cd7b31a79

key-files:
  created:
    - roles/hardening/defaults/main.yml
    - roles/hardening/meta/main.yml
    - roles/hardening/meta/argument_specs.yml
    - roles/hardening/tasks/main.yml
    - roles/hardening/tasks/ssh.yml
    - extensions/molecule/shared/verify_hardening.yml
  modified:
    - playbooks/panel.yml
    - playbooks/node.yml
    - extensions/molecule/container/converge.yml
    - extensions/molecule/container/verify.yml
    - extensions/molecule/node/converge.yml
    - extensions/molecule/vm/verify.yml

key-decisions:
  - "Guard stays strict: no assume-key-auth variable; the only bypass is xvpn_hardening_ssh_enabled: false"
  - "Toggle false means not managed (nothing installed or removed)"

requirements-completed: []

duration: 3h
completed: 2026-12-02
status: complete
---

# Phase 5 Plan 12: SSH hardening Summary

**Role hardening writes /etc/ssh/sshd_config.d/00-xvpn-hardening.conf through the LSR sshd role (keys only, PermitRootLogin prohibit-password, MaxAuthTries 3, LoginGraceTime 30) only after the sshd journal proves the current session logged in with a public key.**

## Accomplishments

- ssh.yml: SSH-connection assert, SSH_CONNECTION and login name read without become, journal match of "Accepted publickey for <user> from <ip> port <port>", debug of the matched prefix, LSR drop-in, flush_handlers, sshd -T assertion of the five values. No cipher/MAC/KEX keys.
- Wired after notify in panel.yml and node.yml; container tiers set xvpn_hardening_ssh_enabled: false; container negative hardening-ssh-not-ssh-connection proves the refusal and no drop-in.
- vm verify includes verify_hardening.yml (drop-in owner, sshd -T, sshd -t, no earlier drop-in sets PasswordAuthentication).

## CI evidence (HEAD 0ff9e09ec24cf59ee102b049a6e0b35cd7b31a79)

lint, gate, selfsteal, molecule-container success; molecule-vm run 46984793744 and molecule-node-vm run 46984803356 (dispatched on HEAD) success, idempotence changed=0 and the reconnect after the reload proven by the following steps.

Matched guard line (journal format identical on every leg):
- vm alma10: "Accepted publickey for vagrant from 192.168.121.1 port 39684"
- vm rocky10: "Accepted publickey for vagrant from 192.168.121.1 port 47610"
- vm oracle10: "Accepted publickey for vagrant from 192.168.121.1 port 48918"
- node-vm alma10: "... for vagrant from 192.168.121.1 port 33358" (4 matches across the two hosts' runs)
- node-vm alma10-core222: "... port 40996" (4 matches)
- node-vm rocky10: "... port 36552" (4 matches)
- node-vm oracle10: "... port 41588" (4 matches)

Leg durations: vm alma10 51 min, rocky10 21 min, oracle10 23 min; node-vm alma10 33, rocky10 33, oracle10 42, alma10-core222 43 min. All under the checkpoint limits.

## Deviations from Plan

None - plan executed as written. The plan_head_before ledger file was not created; the base is the commit preceding the first task commit (e6564b3).

## Known Stubs

None.

## Self-Check: PASSED

Role files, verifier and both task commits exist; check.sh and CI green.
