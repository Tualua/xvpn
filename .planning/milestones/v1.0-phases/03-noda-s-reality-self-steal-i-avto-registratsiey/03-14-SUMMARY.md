---
phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
plan: 14
subsystem: node-registration
status: complete
tags: [host, idempotency, molecule-node-vm]
requires:
  - phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
    provides: node and squad registration (03-13), resolve_profile and module pattern (03-12)
provides:
  - module xvpn.remnawave.remnawave_host keyed on the node config profile
  - variable xvpn_node_host_remark, internal xvpn_node_host_fingerprint
  - two-VM proof of exactly one host and an in-place remark rename
affects: [03-15, 03-16]
actuals:
  tokens: 28000
  tasks: 2
  commits: 2
plan_head_before: 10ffe8f0bfad8dd1e328e856d7a424d6d2469327
plan_head_after: 51b48875c5276bf31417761cc0b285d875010e01
key-files:
  created:
    - plugins/modules/remnawave_host.py
    - tests/unit/test_host.py
    - extensions/molecule/shared/node_host_read.yml
  modified:
    - roles/node/defaults/main.yml
    - roles/node/vars/main.yml
    - roles/node/meta/argument_specs.yml
    - roles/node/tasks/register.yml
    - tests/unit/fake_panel.py
    - extensions/molecule/shared/verify_node_panel.yml
    - extensions/molecule/node-vm/verify.yml
key-decisions:
  - "Host key is the node profile; several candidates are disambiguated by remark, else the module fails and writes nothing"
requirements-completed: [API-01, API-02, API-03]
---

# Phase 3 Plan 14: Node host Summary

One run of the node role now issues exactly one host (client entry) for the node in the Panel, bound to the node profile inbound; the re-run writes nothing and renaming the remark patches the same host.

## Upstream contract (3.4.11, read from remnawave/backend libs/contract)

- `POST /api/hosts` body: `inbound {configProfileUuid, configProfileInboundUuid}`, `remark` (1..100), `address`, `port`, optional `sni`, `fingerprint` (free string), `securityLayer` enum `DEFAULT|TLS|NONE` (default DEFAULT).
- `PATCH /api/hosts` body: `uuid` plus any of the same fields. `GET /api/hosts` returns `response[]`, each with `inbound.{configProfileUuid, configProfileInboundUuid}` (nullable after the profile is deleted). `DELETE /api/hosts/{uuid}`.

## Accomplishments

- `remnawave_host`: present reconciles managed fields (remark, address, port, sni, fingerprint, inbound) with one POST or one PATCH; absent deletes every host bound to the profile (or the unbound remark match when the profile is gone); check mode and diff supported.
- Fake Panel got hosts; 9 unit tests (create, no-op rerun, rename PATCH on the same uuid, remark disambiguation, "several hosts" failure, absent, absent with profile gone, check mode create/update/missing profile/absent).
- register.yml issues the host after the node; the node-vm verify has a "Host remark rename" sequence (rename, then restore the default; one host and an unchanged uuid in both states) and verify_node_panel asserts the declared host fields.

## CI (HEAD 51b4887)

| Workflow | Run | Result |
|----------|-----|--------|
| lint (incl. unit tests via check.sh) | 46177939723 | success |
| molecule-container | 46177939740 | success |
| molecule-node-vm (dispatched) | 46179156201 | success |

Local `scripts/check.sh` also passed before the push.

## Deviations from Plan

- Task 1 commit (f2e7a99) already carries the full unit contract planned for Task 2 (9 tests); Task 2 commit (51b4887) holds the VM rename blocks and a fix of the host remark assertion in verify_node_panel (it referenced a variable that is local to an include). Both tasks were verified by one CI round on the final HEAD.

None otherwise: no auth gates, no stubs, no new threat surface beyond the plan's T-03-45 (mitigated by the profile key and the unit tests).

## Self-Check: PASSED
