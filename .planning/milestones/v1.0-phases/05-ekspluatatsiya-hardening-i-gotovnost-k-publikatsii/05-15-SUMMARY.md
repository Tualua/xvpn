---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 15
subsystem: examples
tags: [examples, inventory, molecule, site-playbook]
requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: notify, backup and hardening components (05-02..05-14)
provides:
  - examples/inventory (Panel + 1 LAN node, vault placeholders)
  - examples/requirements.yml and examples/site.yml (consumer side)
  - node-vm converge running the full playbooks/site.yml over the example values
affects: [05-16, 05-17, 05-18]
status: complete
actuals:
  tokens: 6000
  tasks: 2
  commits: 1
plan_head_before: 2fbff44
plan_head_after: f3108ad
commits: 1
key-files:
  created:
    - examples/inventory/hosts.yml
    - examples/inventory/group_vars/all.yml
    - examples/inventory/group_vars/remnawave_panel.yml
    - examples/inventory/group_vars/remnawave_nodes.yml
    - examples/inventory/host_vars/node1.yml
    - examples/inventory/vault.yml.example
    - examples/requirements.yml
    - examples/site.yml
  modified:
    - extensions/molecule/node-vm/converge.yml
    - extensions/molecule/node-vm/vars/node-vm.yml
key-decisions:
  - "node-vm converge loads the example group_vars/host_vars with include_vars, then vars/node-vm.yml overrides stand facts only"
  - "stand sets xvpn_edge_acme_email empty and xvpn_panel_admin_password empty (generated on first run)"
---

# Phase 5 Plan 15: Example inventory and full site.yml converge Summary

The published example (Panel + one LAN node, hardening, notify, backup) is now the configuration that CI deploys with the full `playbooks/site.yml`, twice, with `changed=0`, on ansible-core 2.21 and 2.22.

## Accomplishments

- Example inventory with vault references and `<from vault>` placeholders only; example.com domains stay refused by the roles.
- Consumer files: `examples/requirements.yml` (exact pins) and `examples/site.yml` (imports `xvpn.remnawave.site`).
- node-vm converge: one `import_playbook` of `playbooks/site.yml`, preceded by four include_vars plays over `examples/inventory`.

## Task Commits

Both tasks were committed together because the Task 2 files were already written when Task 1 was verified: `f3108ad` (feat(05-15)).

## CI evidence (HEAD f3108ad)

- lint: success (run 47029662849).
- molecule-node-vm: success (run 47031410615). The first dispatched run 47030297213 was cancelled by the nightly schedule concurrency group and re-selected, not a code failure. Legs: alma10 35m59s, rocky10 35m40s, oracle10 38m17s, alma10-core222 35m31s.
- alma10-core222 idempotence step: `node: ok=470 changed=0 failed=0`, `panel: ok=723 changed=0 failed=0`.
- molecule-vm: success (run 47036361621). Legs: rocky10 23m, oracle10 24m, alma10 63m.

## Deviations from Plan

None. No idempotence defect surfaced, so no role fix was needed. Tasks 1 and 2 share one commit (see above).

## Notes

- `ansible-playbook -i examples/inventory` prints a harmless warning that `vault.yml.example` cannot be parsed as an inventory source (the file sits in the inventory directory as the plan specifies). The syntax-check passes.
- The local syntax-check needs `ANSIBLE_COLLECTIONS_PATH=/workspaces/xvpn/.ansible/collections` because the user collections directory lacks community.general.
- DOC-02 is left open: the placeholder gate and docs follow in Plan 05-16.

## Known Stubs

None.

## Self-Check: PASSED

Files exist (examples/inventory/*, examples/requirements.yml, examples/site.yml); commit f3108ad is on origin/main; check.sh passed locally.
