---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
plan: 03
subsystem: node-lan-validation
tags: [xray, routing, own-block, lan, molecule, selinux, tdd, ansible-filter]

requires:
  - phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
    provides: always-on own BLOCK, LAN template branch, module guards (plans 04-01, 04-02)
provides:
  - "Filter xvpn.remnawave.node_lan_errors (IPv4-only LAN, duplicates, overlaps, loopback, domain shape, nesting, DNS server rules)"
  - "lan.yml: LAN input validation, xvpn_node_lan_validated marker, NAT NOTICE"
  - "register.yml passes required_own_cidrs, required_lan_cidrs, required_dns, required_dns_upstreams to the module on every run"
  - "node-vm stand without test override: dummy address 198.51.100.20, own-address client negatives, early A1 probe"
  - "Container tier: 10 LAN negative cases (23 markers), valid-LAN positive, own-set assert"
affects: [04-04]

actuals:
  tokens: 11350
  tasks: 2
  commits: 3
plan_head_before: 0d5e28888104f7bbb7f12c46f0210085f81e5e30
plan_head_after: f020b096c9ec8138ad73efdad8986f2ff2a2ce8b

tech-stack:
  added: []
  patterns:
    - "Validation filter returns a list of messages that each start with the variable name; the assert joins them"
    - "TEST STAND ONLY dummy interface (198.51.100.20/32, NetworkManager unmanaged) as a negative target that only the own rule can block"

key-files:
  created: []
  modified:
    - plugins/filter/node_lan.py
    - roles/node/tasks/lan.yml
    - roles/node/tasks/register.yml
    - extensions/molecule/node-vm/prepare.yml
    - extensions/molecule/node-vm/vars/node-vm.yml
    - extensions/molecule/node-vm/side_effect.yml
    - extensions/molecule/shared/verify_client.yml
    - tests/unit/test_node_lan.py
    - extensions/molecule/node/verify.yml

key-decisions:
  - "Task 1 implements a tracer subset of node_lan_errors; Task 2 RED/GREEN completes it"
  - "A LAN entry is checked in the order: parse, IPv6 refusal, containment in blocked CIDRs, loopback/0.0.0.0/8 overlap, duplicate, overlap, so each bad input yields exactly one message"
  - "DNS errors for a LAN-less declaration return early with one message instead of per-server noise"

requirements-completed: [LAN-01, LAN-02, LAN-03]

coverage:
  - id: D1
    description: "The module enforces the own BLOCK on the real Panel for every node; a real client of a no-LAN node cannot reach the node's primary IPv4 or the public-looking address 198.51.100.20"
    requirement: LAN-03
    verification:
      - kind: integration
        ref: "molecule-node-vm run 46288077655 (alma10, rocky10, oracle10 success): client-private-node-default and client-private-node-public ok, idempotence changed=0"
        status: pass
    human_judgment: false
  - id: D2
    description: "Invalid LAN CIDRs and DNS groups fail before any change naming the variable (public, supernet, host bits, loopback, IPv6, overlap, DNS outside LAN, own address, matcher, without LAN)"
    requirement: LAN-01
    verification:
      - kind: unit
        ref: "tests/unit/test_node_lan.py (50 tests, 36 new)"
        status: pass
      - kind: integration
        ref: "molecule-container run 46288765899 for f020b09 (23 negative markers)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Early A1 probe: container_t TCP to a non-standard port and UDP DNS to :53 on a non-loopback node address succeed with zero AVC"
    requirement: LAN-02
    verification:
      - kind: integration
        ref: "node-vm side_effect play 'LAN-path SELinux probe (A1 probe)', run 46288077655: getent rc 0, tcp rc 0, dns rc 0 (198.51.100.20), avc records 0 on all three platforms"
        status: pass
    human_judgment: false

duration: 4h
completed: 2026-11-29
status: complete
---

# Phase 4 Plan 03: LAN input validation and own-block e2e Summary

**The own block is now enforced by the module on the real Panel for every node and proven with a real Vision client on the enforcing VM stand (no test override), and every invalid LAN input fails before any change with the variable name.**

## Accomplishments

- `node_lan_errors` plus the `lan.yml` assert, the `xvpn_node_lan_validated` marker for the template guard, and a NAT NOTICE on every present node without `xvpn_public_ip`.
- `register.yml` passes the own, LAN, dns and upstream arguments to the module on every run (empty for a no-LAN node).
- node-vm: the test sink override is removed; a dummy interface `xvpnpub0` with 198.51.100.20/32 becomes an own address; the client negatives `client-private-node-default` and `client-private-node-public` pass; the loopback sink positive is gone.
- Container tier: 10 LAN negative cases, positive `Node LAN | valid LAN inputs pass`, and the own-set assert (marker count 23).

## Task Commits

1. **Task 1 (tracer): own block e2e on the no-LAN VM, LAN validation** - `3aa3203` (feat)
2. **Task 2 RED: failing LAN input tests** - `b18d54c` (test; 17 of the 36 new tests failed against the tracer subset, the other 19 already passed, none on import or fixture faults)
3. **Task 2 GREEN: complete validation, container cases** - `f020b09` (feat; unit 50/50, check.sh OK)

## Verification

- Tracer feedback gate: node-vm dispatched on `3aa3203`, run 46288077655, success on alma10, rocky10 and oracle10. Idempotence second converge: `node: ok=356 changed=0`, `panel: ok=582 changed=0` (alma10; rocky10 and oracle10 also changed=0). `client-private-node-default` and `client-private-node-public` ok on all three.
- A1 probe results (all three platforms): `getent rc 0` inside remnanode (getent exists in remnawave/node:3.4.6, node runs there), TCP probe rc 0 to 198.51.100.20:18096, DNS probe rc 0 returning 198.51.100.20, `avc records 0`. No SELinux relaxation needed.
- CI for `f020b09`: lint, gate, selfsteal success; molecule-container run 46288765899 success. The molecule-container run for `3aa3203` was cancelled by the next push (concurrency), so the container tier was proven on `f020b09`, which contains Task 1.
- gather_facts: every play of node-vm that runs the node role has `gather_facts: true` (grep `xvpn.remnawave.node` over node-vm and shared playbooks: 15 matches, all in plays verified with `gather_facts: true`; the converge play entries come through playbooks/node.yml which gathers facts).

## Positive-coverage window

Between this plan and 04-04, node-vm's only data-path positive is `client-public` (the loopback sink positive is removed because the own rule blocks it); the LAN host positive arrives in Plan 04-04.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] ansible-lint and YAML fixes in the new test code**
- **Issue:** `no-handler` on the NetworkManager reload, `command-instead-of-shell` on ausearch, a trailing blank line, and nested double quotes in the generated container cases (a YAML load failure at verify.yml:695).
- **Fix:** `# noqa: no-handler`, ausearch via `command` with an argv built from the recorded start time, quotes removed. Found by `scripts/check.sh` before the push, so no CI run was affected.
- **Files modified:** extensions/molecule/node-vm/prepare.yml, side_effect.yml, extensions/molecule/node/verify.yml

**Total deviations:** 1 auto-fixed (Rule 3). **Impact:** none on scope.

## Issues Encountered

- No podman in the dev container; the molecule tiers were proven only by CI (as in earlier plans).
- yamllint and gitleaks are not installed locally; CI lint covers them (success on `f020b09`).

## Known Stubs

None.

## Threat Flags

None. The dummy interface and the A1 listeners exist only on the molecule VM stand (transient units are stopped in an `always` section).

## Self-Check: PASSED

Files exist (filter, lan.yml, register.yml, node-vm prepare/vars/side_effect, verify_client.yml, unit tests, container verify.yml); commits 3aa3203, b18d54c, f020b09 are in history; acceptance greps: `required_own_cidrs` and friends >= 4 in register.yml, `test-sink-override` count 0 in node-vm vars, `xvpn_negative_case` 6 in verify_client.yml and 23 in the container verify.yml, 50 `def test_` in test_node_lan.py.
