---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 04
subsystem: node-lan-squads
tags: [ansible, jinja, filter, lan, squads, tdd, golden]
requires: ["07-01"]
provides:
  - "squads branch of roles/node/templates/config-profile.json.j2 (DIRECT-{tag} outbounds, xvpn-lan rules with the xvpn:noone sentinel)"
  - "filters node_lan_squads_blocks, node_lan_squads_errors, node_lan_squads_warnings, node_lan_squads_cidrs, node_lan_route_warnings"
  - "public alias node_lan.lan_dns_errors and label keyword of _lan_dns_errors"
affects: [07-05, 07-08, 07-10]
tech-stack:
  added: []
  patterns:
    - "template emits build_squad_blocks output via to_json, the module recomputes the same function"
    - "squad variables read only inside if-squads guards so the frozen nolan/cidrs renders stay byte-identical"
key-files:
  created:
    - plugins/filter/node_lan_squads.py
    - tests/unit/test_node_lan_squads.py
    - scripts/lan_squads/case_squads.yml
    - scripts/lan_squads/golden/squads-one.json
    - scripts/lan_squads/golden/squads-multi.json
    - scripts/lan_squads/golden/squads-dns.json
  modified:
    - plugins/filter/node_lan.py
    - roles/node/templates/config-profile.json.j2
    - scripts/lan_squads/render.yml
key-decisions:
  - "Squad goldens are parsed JSON via a separate case_squads.yml; case.yml (raw compare) is untouched"
  - "node_lan_route_warnings gets probes without a squad name, so the warning names the CIDR only"
status: complete
commits: 3
plan_head_before: 96bf5bbefe4e3b3dc55e604caa28574570105ad6
plan_head_after: 93a23b08ff609e408bb6e72f30535c2e96e13fce
actuals:
  tokens: 12000
  tasks: 2
  commits: 3
coverage:
  - deliverable: "Squads branch renders through the filter; old branches byte-identical (LSQ-03, LSQ-05)"
    verification:
      - {kind: script, ref: "scripts/lan_squads/run.sh (6 cases, nolan and cidrs raw goldens untouched)", status: pass}
    human_judgment: false
  - deliverable: "Validation incl. LAN-DNS union, warnings, probe addresses, route warnings (LSQ-01, LSQ-07)"
    verification:
      - {kind: test, ref: "tests/unit/test_node_lan_squads.py", status: pass}
      - {kind: test, ref: "tests/unit/test_node_lan.py", status: pass}
    human_judgment: false
---

# Phase 7 Plan 04: Squads branch in the node profile template Summary

The production template renders squads mode from the raw `xvpn_lan_squads` map through `node_lan_squads_blocks` (plain DIRECT in the no-LAN form, `DIRECT-{tag}` after DNS-DIRECT, `xvpn-lan:*` rules with `user ["xvpn:noone"]` between the own and blocked BLOCK), with the validation, warning and route-warning filters the role needs.

## Accomplishments

- Template: `squads` flag, lazy mandatory `xvpn_node_lan_validated` naming `xvpn_lan_squads`, `blocks` computed only inside the guard, LAN-DNS in squads mode (`dnson`).
- Render gate now 6 cases: nolan and cidrs (raw, unchanged), squads-one, squads-multi (port groups, `#2` tag), squads-dns, and the negative `squads-unvalidated`.
- `node_lan_squads_errors` reuses the v1.0 DNS rules through the public alias `lan_dns_errors` with the label "xvpn_lan_squads subnet"; a unit test pins the alias to the v1.0 function.
- `node_lan_squads_cidrs` returns in-subnet probe addresses (10.9.9.9/32 probed at 10.9.9.9); `node_lan_route_warnings` flags no route and default-gateway routing, never fails on a parse error.

## Task Commits

1. Task 1 (tracer): `2c79366`
2. Task 2 RED: `ec6c63a` (11 failing tests)
3. Task 2 GREEN: `93a23b0`

## Deviations from Plan

**1. [Rule 3 - Minor] Route warnings do not name the squad**
- The probe contract (`{cidr, address, rc, stdout}`) carries no squad name, so the text is `<cidr> is routed through the default gateway (...)` without `of <squad>`. The required phrases ("has no route", "is routed through the default gateway", "check the LAN uplink of the node") are present.

**2. [Rule 3 - Minor] Separate case file for squad goldens**
- `scripts/lan_squads/case_squads.yml` compares parsed JSON and writes `golden/<case>.json`, so the raw-compare `case.yml` for the old branches is unchanged.

## Known Stubs

None.

## Threat Flags

None. T-07-12, T-07-13, T-07-14 mitigated (raw goldens untouched, DNS union test, template uses the library output).

## Notes

- LSQ-01, LSQ-03, LSQ-05, LSQ-07 are shared with sibling plans without SUMMARY, so none is marked complete here.

## Self-Check: PASSED

- Created files exist; commits 2c79366, ec6c63a, 93a23b0 are in HEAD; run.sh prints `lan_squads: OK (6 cases)`; 71 unit tests OK.
