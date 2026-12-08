---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 03
subsystem: testing
tags: [ansible, xray, remnawave, spike, dns, unittest]
status: complete

requires:
  - phase: 06-spayk-i-fiksatsiya-dizayna-geyt
    provides: plan 01 spike-v11 scenario, part.yml no_log/result conventions
provides:
  - tasks/build_profile.yml: per-squad profile assembled in Ansible tasks with a DNS-safe rule order
  - tests/build_profile_smoke.yml: localhost pre-flight of the task file on a fixture base
  - xvpn_spike_dns.py: rebinding DNS stub (cycling A answers, TTL, query log with answers)
affects: [06-04, 06-05, 06-06, 06-07, 06-08, 06-09, 06-10, 06-11]

actuals:
  tokens: 9500
  tasks: 2
  commits: 3
plan_head_before: 9b87c92
plan_head_after: 16ae8c3620e9387fca804fd37edfbd37150b852d

tech-stack:
  added: []
  patterns:
    - "profile assembled by set_fact plus Jinja block to JSON string plus from_json (no Python builder, D-05)"
    - "rules classified by content (inboundTag, ip equality, outboundTag), never by index"
    - "structural no_log check: every task naming the stored config or the base carries task-level no_log"

key-files:
  created:
    - extensions/molecule/spike-v11/tasks/build_profile.yml
    - extensions/molecule/spike-v11/tests/build_profile_smoke.yml
    - extensions/molecule/shared/files/xvpn_spike_dns.py
    - tests/unit/test_spike_dns.py
  modified: []

key-decisions:
  - "Rule order fixed for the whole spike: kept, before-dns extras, xvpn-dns rule, own BLOCK, after-own-block extras, squad rules, blocked BLOCK"
  - "Node-prepended rules are recognised as everything that is not dns / own BLOCK / blocked BLOCK / LAN allow; BLOCK rules without ip (domain, protocol) stay in the kept group"

patterns-established:
  - "profile conventions for Phase 7: ruleTag xvpn-lan:{squad}, outbound DIRECT-{squad} (UseIP, finalRules block own then allow squad CIDRs, no sockopt), sentinel user xvpn:noone"
  - "DNS stub log line: name TYPE answer (answer - for none)"

requirements-completed: [DSGN-02, DSGN-03]

coverage:
  - id: D1
    description: "build_profile.yml with DNS-safe order, sentinel, mutations, extras, synthetic and shuffle"
    requirement: DSGN-02
    verification:
      - kind: integration
        ref: "ansible-playbook tests/build_profile_smoke.yml: failed=0, rescued=1 (shuffle on one entry); ansible-lint production passes; no-log-ok 6"
        status: pass
  - id: D2
    description: "Cycling DNS stub with unit tests"
    requirement: DSGN-02
    verification:
      - kind: unit
        ref: "python3 -m unittest tests.unit.test_spike_dns: 8 tests OK; live UDP smoke answered 10.77.0.2 then 10.78.0.2"
        status: pass
---

# Phase 6 Plan 03: build_profile.yml and rebinding DNS stub Summary

**Per-squad Remnawave profile assembled in plain Ansible tasks with an explicit DNS-safe rule order (verified by a localhost smoke), plus a unit-tested rebinding DNS stub for the C3/DSGN-02 matrix.**

## Accomplishments

- `build_profile.yml` turns a stored v1.0 LAN profile into the `DIRECT-{squad}` shape. The xvpn-dns rule stays ahead of both BLOCK rules, so Xray's own DNS to 10.77.0.2 keeps working. Supports empty-user (`[]`), the `xvpn:noone` sentinel, synthetic users (numeric or prefixed), a seeded shuffle that is guaranteed to differ from the input order (fails on fewer than 2 entries), extra rules before-dns / after-own-block, `disableCache`, and stats (`profile_json_bytes` as a pre-PATCH estimate only).
- The smoke playbook covers two squads, extras, the C9 shape (disableCache plus xvpn-c9 plus key control), node-prepended rules, sentinel, empty-user, 5000 synthetic users in both id forms, shuffle on 3 and on 1 entries, file mode 0600, and removes its tempdir in `always`.
- `xvpn_spike_dns.py` cloned from the v1.0 stub (unchanged): `--cycle`, `--ttl` (default 0), query log with answers; counter advances only on A.
- TDD: RED commit 6ef5871 (module missing), GREEN commit 16ae8c3; 8 tests.

## Deviations from Plan

None - plan executed as written. The plan ledger file for the commit base was not created in advance, so `plan_head_before` is the commit preceding the first plan commit (9b87c92); the count of 3 commits is measured against it.

## Known Stubs

None.

## Threat Flags

None. The fixture key in the smoke is a dummy; evidence-free plan.

## Self-Check: PASSED

- Files FOUND: build_profile.yml, build_profile_smoke.yml, xvpn_spike_dns.py, test_spike_dns.py.
- Commits cd9e6ba, 6ef5871, 16ae8c3 are ancestors of HEAD.
- v1.0 template, plugins and xvpn_lan_dns.py unchanged against acfe378; no xvpn_spike_profile file exists.
