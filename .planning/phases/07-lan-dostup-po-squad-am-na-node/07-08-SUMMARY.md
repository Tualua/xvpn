---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 08
subsystem: e2e-squads-vm
tags: [molecule, vagrant, selinux, squads, access-matrix, tcp, ci]
requires: ["07-11"]
provides:
  - "squads-vm TCP matrix: 48 cells <user>__<target> (4 users x 12 targets), 14 positive, 34 negative"
  - "evidence/07-08 (green run 48738556496)"
affects: [07-14, 07-12, 07-13, 07-09]
key-files:
  created:
    - extensions/molecule/squads-vm/tasks/fixtures_squads.yml
    - extensions/molecule/squads-vm/tasks/matrix.yml
  modified:
    - extensions/molecule/squads-vm/converge.yml
    - extensions/molecule/squads-vm/verify.yml
    - roles/node/tasks/lan_squads.yml
    - scripts/lan_squads/validate_positive.yml
decisions:
  - "Fixtures add 10.79/10.80/10.81 and listeners 18095/18096/18097 themselves instead of including the spike fixtures_node.yml: its DNS stub and stream units need helper files that only the Panel VM carries on this stand"
  - "The matrix restarts the client Xray with four roles (ports 10811-10814) and records only; verify asserts all 48 cells last"
status: complete
commits: 2
plan_head_before: 2675e97075b53f5fcc18d4c1349f274cc0137597
plan_head_after: 335d31ad71c1c2997ffc51ea3430b4c8aedb7733
actuals:
  tokens: 22000
  tasks: 1
  commits: 2
completed: 2026-12-11
---

# Phase 7 Plan 08: TCP access matrix of squads mode Summary

**Status: COMPLETE.** squads-vm is green on enforcing AlmaLinux 10 on the first run: run 48738556496 at headSha 335d31ad71c1c2997ffc51ea3430b4c8aedb7733 (attempt 1, success). Evidence: `evidence/07-08/run.json` and `results.json`. The SUMMARY commit follows the two counted commits.

## What was built

- `tasks/fixtures_squads.yml` (TEST STAND ONLY units, namespace side through NetworkNamespacePath): subnets 10.79.0.0/24, 10.80.0.0/24, 10.81.0.0/24 on xvlan0/xvlan1, marker listeners on 10.77.0.2:18097, 10.78.0.2:18095/18096/18097, 10.80.0.2:18097; a probe from the node confirms every fixture host answers the marker. Included from `converge.yml` before the negatives and the node converge, so the own-address set is identical in every run.
- `tasks/matrix.yml`: client Xray with the roles u-a, u-b, u-ab, u-none; 4 x 12 cells through the spike `c3_attempt.yml`. Positive cell: marker (internet cell: HTTP 200/301). Negative cell: marker and SSH banner absent AND block class `routing` or `dial` from the node log. `details[cell]` carries `expected`, `marker`, `block_class`, `rc`.
- `verify.yml`: includes the matrix before the final assert; asserts 48 ids and all cells true.

## Result

All 48 matrix cells true. 14 positive cells (u-a: lan-a-18090 and internet; u-b/u-ab: lan-b-all 18090 and 18097, lan-b-range 18090 and 18095; u-ab also lan-a-18090; everybody: internet), 34 negative cells, all with block class `routing` (the A3/A4 observations: undeclared port 18097 and the port just above the range, 18096, are blocked; the upper range end 18095 is reachable; the empty squad host, the undeclared host and the own address are blocked for every user, including multi-membership u-ab).

## CI runs

| Run | headSha | Result |
|-----|---------|--------|
| 48738556496 | 335d31a | GREEN (first attempt) |

## Deviations from Plan

**1. [Rule 3 - Blocking] Product lint and smoke red from 07-11.** `lan` CI job `lint` was red on 9e564cf: yamllint line-length in `roles/node/tasks/lan_squads.yml` (a `# noqa` does not silence yamllint), and `scripts/lan_squads/validate_smoke.yml` failed locally because the 07-11 marker fact `xvpn_node_lan_squads_read_done` made the smoke start a Panel read it used to skip. The read-error fact is now a folded scalar and the smoke positive case presets the marker. No role behaviour changed. Commit 335d31a.

**2. Plan variance (documented).** The spike `fixtures_node.yml` is not included (see decisions); its sentinel subnet 10.79.0.0/24 is rebuilt in `fixtures_squads.yml`. The old `u-none__internet` cell definition of 07-07 was removed from `verify.yml`; the matrix produces the same cell id for all four users.

## Notes for later plans

- The results file carries 60 cells (48 matrix + 12 earlier); 07-14 appends the UDP cells `<user>__udp-<target>` after `tasks/matrix.yml`.
- Only alma10 is evidenced; rocky10/oracle10 run nightly.
- Requirements LSQ-02 and LSQ-03 are listed by this plan; sibling plans without a SUMMARY (07-09, 07-12, 07-13, 07-14) share them, so they are not marked complete here.

## Known Stubs

None.

## Threat Flags

None. The evidence contains booleans, block classes and key names only (secret grep: 0 hits).

## Self-Check: PASSED

Files exist (fixtures_squads.yml, matrix.yml, evidence/07-08/run.json and results.json); commits d2ea7b1 and 335d31a are on the branch; run 48738556496 success at the pushed headSha.
