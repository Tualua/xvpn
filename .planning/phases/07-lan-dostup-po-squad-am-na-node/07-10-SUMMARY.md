---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 10
subsystem: node-lan-squads
tags: [ansible, lan, squads, panel-read, route-probe]
requires: ["07-02", "07-04", "07-05"]
provides:
  - "facts xvpn_node_lan_squad_users, xvpn_node_lan_squads_summary, xvpn_node_lan_warnings set on the node host"
  - "once-per-run Panel membership read and route probe in roles/node/tasks/lan_squads.yml"
  - "role-level assert 'Node | refuse two LAN modes' in roles/node/tasks/main.yml"
affects: [07-06, 07-11, 07-12]
key-files:
  modified:
    - roles/node/tasks/lan_squads.yml
    - roles/node/tasks/main.yml
    - scripts/lan_squads/validate_positive.yml
decisions:
  - "Panel read, route probe and prints sit in one block guarded by xvpn_node_lan_squad_users is not defined (single read per node per run, D-11)"
  - "Only the module task is delegated; all set_fact tasks run on the node host, proven by an assert"
  - "Read errors surface through a visible assert placed before any other use of the read result"
status: complete
commits: 2
plan_head_before: a4cf3712ec2672ad3012bdfe4c1b7c232191b4d0
plan_head_after: d4f069e20adf4c6166acfbef412e8a3671e66f9d
actuals:
  tokens: 6000
  tasks: 2
  commits: 2
completed: 2026-12-10
---

# Phase 7 Plan 10: LAN squads Panel read and route probe Summary

The first read-only node play now reads LAN squad membership from the Panel once per run, probes routes from the node to every squad subnet, and prints username-free summaries and WARNING lines; the role also refuses both LAN modes on its own.

## What was done

- Task 1 and the probe of Task 2 (commit 25e4f26): `lan_squads.yml` got the once-per-run block: `ip -j route get` per squad subnet, `ip -j route show default`, route warnings via `node_lan_route_warnings`, delegated `remnawave_lan_squad_members` call with `failed_when: false`, the error set_fact and the visible assert, then the node-host facts, the facts assert, and the summary/warning prints.
- Task 2 (commit d4f069e): `main.yml` asserts "Node | refuse two LAN modes".

## Deviations from Plan

**1. [Rule 3 - Blocking] validate_positive.yml sets xvpn_node_panel_host**
- **Found during:** Task 1 verification
- **Issue:** `delegate_to` is templated before the block's `when` is evaluated, so the D-09 positive smoke case (pre-set `xvpn_node_lan_squad_users`, no Panel host) failed with "Empty hostname produced from delegate_to".
- **Fix:** added `xvpn_node_panel_host: localhost` to the positive case vars; the guard still skips the read.
- **Files modified:** scripts/lan_squads/validate_positive.yml
- **Commit:** 25e4f26

**2. [Rule 3] lint suppressions** `# noqa: yaml[line-length]` on the single-line read-error fact (the plan requires one line for the order gate) and `# noqa: jinja[invalid]` on the route-warnings task (lint cannot render the loop results).

## Known Stubs

None.

## Threat Flags

None.

## Verification

- ansible-lint passes on the touched files; validate_smoke: OK (10 cases); all acceptance greps/awk gates pass.
- scripts/check.sh result recorded in the return message.

## Self-Check: PASSED
