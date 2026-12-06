---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 16
subsystem: docs-gates
tags: [docs, argument_specs, generator, examples, drift-gate]
requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: example inventory (05-15), notify/backup/hardening specs
provides:
  - scripts/gen_variables.py and generated docs/variables.md
  - scripts/check_examples.py example drift gate
  - check.sh wiring (variables, examples, syntax-check of site.yml over the example)
affects: [05-17, 05-18]
status: complete
actuals:
  tokens: 14000
  tasks: 2
  commits: 2
plan_head_before: 32bf7fb
plan_head_after: c90e1fc
commits: 2
key-files:
  created:
    - scripts/gen_variables.py
    - tests/unit/test_gen_variables.py
    - docs/variables.md
    - scripts/check_examples.py
    - tests/unit/test_check_examples.py
  modified:
    - scripts/check.sh
    - roles/edge/meta/argument_specs.yml
    - roles/backup/meta/argument_specs.yml
    - roles/podman_rootless/meta/argument_specs.yml
key-decisions:
  - "Generator uses PyYAML only; no new package (aar-doc, antsibull-docs rejected)"
  - "Syntax-check of the example uses examples/inventory/hosts.yml, not the directory, so vault.yml.example is not parsed as an inventory source"
---

# Phase 5 Plan 16: Variable reference and example drift gate Summary

docs/variables.md is now a build product of every roles/*/meta/argument_specs.yml, and the example inventory cannot drift from the role interfaces; both gates run in scripts/check.sh.

## Accomplishments

- `scripts/gen_variables.py` renders roles, entrypoints and options (name, type, required, default, description), escapes `|`, converts `C()` markup, sorts everything; `--check` fails on drift; it exits 1 when a role default has no spec entry (scope: role defaults only, stated in docstring and generated header).
- `scripts/check_examples.py` checks xvpn_* keys of examples/inventory against argument_specs plus playbook words, and vault_* keys of vault.yml.example for references and placeholder values.
- check.sh runs both plus `ansible-playbook --syntax-check` of playbooks/site.yml over the example.

## Task Commits

1. Task 1 (tracer): 3fac3e0 - generator, tests (5), variables.md, spec entries
2. Task 2: c90e1fc - example gate, tests (7), check.sh wiring

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] Two more undocumented defaults found by the generator**
- **Issue:** besides the two edge paths named in the plan, `xvpn_backup_restore_stage` (backup) and `xvpn_podman_rootless_image_state_file` (podman_rootless) had no spec entry.
- **Fix:** added both to their entrypoint specs (internal-path wording for the stage directory).
- **Files modified:** roles/backup/meta/argument_specs.yml, roles/podman_rootless/meta/argument_specs.yml
- **Commit:** 3fac3e0

**2. [Rule 3 - Blocking] Syntax-check inventory argument**
- **Issue:** `-i examples/inventory` makes Ansible try vault.yml.example as an inventory source (warning noise).
- **Fix:** the check.sh line passes `examples/inventory/hosts.yml`; group_vars/host_vars are still loaded.
- **Commit:** c90e1fc

Both tasks were pushed together (one push, one lint run on HEAD c90e1fc) rather than one push per task.

## Probes recorded

- Edited a spec description in a scratch copy: `gen_variables.py --check` exited 1 (scratch removed).
- Planted `xvpn_panel_domian: x` into a scratch copy of examples/inventory/group_vars/all.yml: `check_examples.check()` returned the error line (scratch removed).

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Files exist, commits 3fac3e0 and c90e1fc are in history, `bash scripts/check.sh` exits 0.
