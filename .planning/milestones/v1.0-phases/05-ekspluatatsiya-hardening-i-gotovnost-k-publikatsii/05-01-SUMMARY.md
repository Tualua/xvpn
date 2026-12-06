---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 01
subsystem: testing
tags: [ci, ansible-core, github-actions, molecule, ansible-lint]
requires:
  - phase: 01-rootless-fundament-i-testovyy-stend
    provides: lint and molecule workflows, deferred D-23 item
provides:
  - ansible-core 2.21/2.22 matrix on lint, molecule-container and molecule-node-vm
  - per-leg core-line assertion step
affects: [all later Phase 5 plans (CI runs on both core lines), 05-15]
actuals:
  tokens: 3500
  tasks: 2
  commits: 2
plan_head_before: b848c4e73811ca538c1a3e4178ac88f441889b9d
plan_head_after: 7a173e1443a79f110ca7a4b3333d9f2ccdada059
tech-stack:
  added: []
  patterns: ["matrix leg pins ansible-core==<line>.* and asserts the installed line"]
key-files:
  created: []
  modified:
    - requirements-dev.txt
    - .github/workflows/lint.yml
    - .github/workflows/molecule-container.yml
    - .github/workflows/molecule-node-vm.yml
    - roles/edge/tasks/decoy.yml
key-decisions:
  - "Range ansible-core>=2.21,<2.23 in requirements-dev.txt; legs pin their line on the pip command; 2.22 legs on Python 3.13"
  - "jinja[spacing] fixed by whitespace only in decoy.yml; .ansible-lint untouched"
requirements-completed: [QA-06]
status: complete
duration: 1h 10m
completed: 2026-12-02
---

# Phase 5 Plan 01: ansible-core 2.21/2.22 CI matrix Summary

Lint, the three container scenarios and one AlmaLinux 10 VM leg now run on ansible-core 2.22 (Python 3.13) next to 2.21 (Python 3.12), and every leg asserts its installed core line.

PLAN_BASE=b848c4e73811ca538c1a3e4178ac88f441889b9d

## Accomplishments

- Task 1 (tracer, ac06737): requirements range widened, lint matrix with two legs, `Assert the ansible-core line` step (parses `ansible --version`, cross-checks `ansible.release`, empty/mismatch fails). `roles/edge/tasks/decoy.yml` Jinja whitespace fixed (reported at :27 and :37 by ansible-lint on 3.13, verified locally with 2.22.1/py3.13 before pushing: production profile passes).
- Task 2 (7a173e1): molecule-container scenario x core matrix (6 legs), molecule-node-vm leg `alma10-core222` (box = alma10 box) plus `core`/`python` on every include.

## CI evidence (HEAD 7a173e1)

- lint run 46782986271: success. `ansible [core 2.21.7]` and `ansible [core 2.22.1]`.
- molecule-container run 46782986342: 6 legs success (container, preflight, node x 2.21, 2.22).
- molecule-node-vm dispatched run 46785895597: 4 legs success. alma10-core222: `ansible [core 2.22.1]`; alma10, rocky10, oracle10: `ansible [core 2.21.7]`.
- Unchanged gate (run 46782986287) and selfsteal (run 46782986325) workflows still resolve `ansible-core-2.21.7` under the widened range on Python 3.12.

## Deviations from Plan

None - plan executed exactly as written. (Task 1 `<verify>` ran `check.sh` locally on the sandbox Python 3.14 toolchain plus a separate Python 3.13/2.22 ansible-lint run via uv; tool bump contingency (A10) was not needed: molecule/ansible-lint 26.11.0 ran on 2.22.)

## Known Stubs

None.

## Self-Check: PASSED

Commits ac06737 and 7a173e1 exist; all acceptance greps satisfied; `.ansible-lint`, molecule-vm.yml, gate.yml, selfsteal.yml unchanged.
