---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
plan: 01
subsystem: node-profile-security
tags: [xray, routing, finalRules, ansible-filter, ipaddress, selfsteal-gate]

requires:
  - phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
    provides: config-profile.json.j2, selfsteal gate, remnawave_config_profile module
provides:
  - "Filter xvpn.remnawave.node_own_cidrs (stdlib ipaddress)"
  - "roles/node/tasks/lan.yml: fact xvpn_node_own_cidrs on every node host"
  - "Always-on own BLOCK rule (routing rule 0 + DIRECT finalRules) in the node profile"
  - "scripts/selfsteal/profile-nolan.golden.json and gate cases nolan-own-public, nolan-private"
affects: [04-02, 04-03, 04-04]

actuals:
  tokens: 14000
  tasks: 2
  commits: 3
plan_head_before: fd2fe92327d229fec86cee051627ba76a2376f55
plan_head_after: e593dbe19204844a0f4cba03817d01f6c9d361e4

tech-stack:
  added: []
  patterns:
    - "Own-address set computed from host facts in a collection filter, exposed as a role fact, never an option"
    - "Golden-file comparison of the rendered no-LAN profile in the selfsteal gate"

key-files:
  created:
    - plugins/filter/node_lan.py
    - roles/node/tasks/lan.yml
    - scripts/selfsteal/profile-nolan.golden.json
    - tests/unit/test_node_lan.py
  modified:
    - roles/node/tasks/main.yml
    - roles/node/tasks/register.yml
    - roles/node/templates/config-profile.json.j2
    - scripts/selfsteal/render.yml
    - scripts/selfsteal/run.sh

key-decisions:
  - "Own addresses are blocked on every node with or without LAN; no variable can open or trim them"
  - "IPv6 own entries are on-link subnets capped at /64 (SLAAC rotation changes nothing); uncovered addresses stay /128"
  - "Template reads the own list through mandatory(): a missing list is a hard failure, never an empty default"

requirements-completed: [LAN-03]

coverage:
  - id: D1
    description: "Own addresses of every node are computed from facts and blocked first in the profile"
    requirement: LAN-03
    verification:
      - kind: unit
        ref: "tests/unit/test_node_lan.py (14 tests)"
        status: pass
      - kind: integration
        ref: "scripts/selfsteal/run.sh: ok nolan-own-public, ok nolan-private, selfsteal: OK (15 cases)"
        status: pass
      - kind: integration
        ref: "CI molecule-container and dispatched molecule-node-vm for 237b381"
        status: pass
    human_judgment: false

duration: 66min
completed: 2026-11-29
status: complete
---

# Phase 4 Plan 01: Always-on own-address block Summary

**Every node now collects its own addresses (all interface IPv4, on-link IPv6 subnets capped at /64, xvpn_public_ip, loopback) with a stdlib filter and blocks them first in its Xray profile; the pinned Xray proves a non-private own address is blocked.**

## Performance

- **Duration:** 66 min (mostly CI waits)
- **Completed:** 2026-11-29
- **Tasks:** 2
- **Files modified:** 9

## Accomplishments
- Filter `node_own_cidrs` plus `roles/node/tasks/lan.yml` (included from `main.yml` and `register.yml`) produce `xvpn_node_own_cidrs`, sorted and de-duplicated.
- `config-profile.json.j2` renders the own BLOCK rule as routing rule 0 and `finalRules: [block own]` on DIRECT; `mandatory` forbids an empty fallback.
- Selfsteal gate gained a no-LAN leg against the role template without the sink override: `selfsteal: OK (15 cases)`.
- 14 unit tests pin the set (sorting, SLAAC rotation, /64 cap, error contract).

## Task Commits

1. **Task 1 (tracer): own addresses from facts to profile, gate leg** - `237b381` (feat)
2. **Task 2 RED: failing own-address tests** - `e36195a` (test; 3 of 14 failing: the error contract)
3. **Task 2 GREEN: AnsibleFilterError contract** - `e593dbe` (feat)

## No-LAN golden diff (vs Phase 3 profile, sort_keys rendering)

Only two differences: `outbounds[0].settings` changed from `{}` to `{finalRules: [{action: block, ip: OWN}]}`, and routing rule 0 `{type: field, ip: OWN, outboundTag: BLOCK}` was prepended before the unchanged `xvpn_node_blocked_cidrs` BLOCK rule. Golden OWN in the gate = `127.0.0.0/8, ::1/128, 198.51.100.10/32`.

## Notes for operators and later plans

- `lan.yml` runs twice on a full converge (main.yml, then present.yml -> register.yml). Both runs are idempotent; the second is needed because `side_effect`/`verify` call `tasks_from: register` directly. The IPv6 NOTICE may print twice.
- Upgrade note for early adopters: the first run after this plan applies exactly one profile PATCH (own BLOCK rule) and one Xray restart per node; later runs change nothing unless the host IPv4 set, on-link IPv6 prefixes or `xvpn_public_ip` change.
- node-vm still merges the Phase 3 test-sink override; the stored scenario profile stays the sink shape until Plan 04-03.

## Deviations from Plan

None - plan executed exactly as written. (The unit test file has 14 tests, floor was 13.)

## Issues Encountered

None. Local `render.yml` runs need `ANSIBLE_COLLECTIONS_PATH=.ansible/collections` for `community.general.filetree`; podman is absent in the dev container, so the gate was proven in CI only.

## Self-Check: PASSED

Files exist; commits 237b381, e36195a, e593dbe in history; CI for 237b381: lint, molecule-container, selfsteal (15 cases), dispatched molecule-node-vm success; unit and check.sh OK for e593dbe.
