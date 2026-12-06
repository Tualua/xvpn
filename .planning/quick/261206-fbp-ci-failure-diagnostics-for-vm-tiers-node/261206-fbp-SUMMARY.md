---
phase: quick-261206-fbp
plan: 01
status: complete
subsystem: ci
tags: [molecule, ci, diagnostics]
key-files:
  created: [extensions/molecule/diagnostics/collect.yml]
  modified:
    - .github/workflows/molecule-vm.yml
    - .github/workflows/molecule-node-vm.yml
    - extensions/molecule/node-vm/verify.yml
actuals:
  tasks: 3
  commits: 3
plan_head_before: 212d4cc
plan_head_after: 75b6a75
---

# Quick 261206-fbp: CI failure diagnostics for the VM tiers

Both VM workflows now run `molecule test --destroy=never`, collect per-VM diagnostics (via the new `extensions/molecule/diagnostics/collect.yml`) and upload them as a 7-day artifact only when the Molecule step failed, and always destroy the VMs in a final `if: always()` step. The node-vm `loopback-entrypoint-from-panel` negative now puts node-side listener, firewalld and nft evidence plus a Panel-side TLS probe into its fail_msg.

## Commits
- dd2efa4 initial change
- 8d8c159 fix: the `runner` context is unavailable in job-level env, so literal /tmp paths are used
- 75b6a75 fix: `molecule destroy` has no `--platform-name` option, so molecule-vm uses `molecule destroy -s vm`

## Deviations
- [Rule 1 - Bug] Both defects above only surfaced in CI (the first dispatch was rejected with a parse error; the second run had the Destroy step fail on legs rocky10 and oracle10). That run, 47642998175, was cancelled. The earlier node-vm run, 47643003242, was superseded by the redispatch.
- Local check.sh and ansible-lint (production) passed. yamllint, actionlint and gitleaks are not available locally.

## CI on the pushed SHA 75b6a75
- molecule-vm run 47645857092: success (alma10, rocky10, oracle10). Molecule success, Collect and Upload skipped, Destroy VMs success.
- molecule-node-vm run 47645889000: success (alma10, oracle10, rocky10, alma10-core222). Same step pattern.
- lint, gate, selfsteal and molecule-container on the same SHA: success.

## Failure path
NOT exercised in CI. The collect and upload steps were skipped on every leg because all scenarios passed. That path was verified only by ansible syntax-check, ansible-lint production and by reasoning. The first real failure will show whether the artifact is produced as intended, and whether the molecule inventory is at `$MOLECULE_EPHEMERAL_DIRECTORY/inventory` after `--destroy=never`.
The molecule-vm destroy step now destroys the whole scenario, not just one platform. It is green in CI, but confirm it behaves as expected if a leg ever fails.

## Self-Check: PASSED
roles/ and playbooks/ unchanged; 7 fixture markers in container/verify.yml intact.
