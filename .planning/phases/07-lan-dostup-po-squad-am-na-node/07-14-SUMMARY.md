---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 14
subsystem: e2e-squads-vm
tags: [molecule, vagrant, selinux, squads, access-matrix, udp, socks5, ci]
requires: ["07-08"]
provides:
  - "squads-vm UDP matrix: 6 cells <user>__udp-<target> (2 positive, 4 negative) plus the block-logging classification"
  - "xvpn_spike_stream.py udp-echo / udp-probe, client option xvpn_spike_client_udp"
  - "evidence/07-14 (green run 48750380966)"
affects: [07-12, 07-13, 07-09]
key-files:
  created:
    - extensions/molecule/squads-vm/tasks/udp.yml
    - extensions/molecule/squads-vm/tasks/udp_cell.yml
  modified:
    - extensions/molecule/shared/files/xvpn_spike_stream.py
    - tests/unit/test_spike_stream.py
    - extensions/molecule/spike-v11/tasks/client.yml
    - extensions/molecule/squads-vm/tasks/fixtures_squads.yml
    - extensions/molecule/squads-vm/tasks/matrix.yml
    - extensions/molecule/squads-vm/verify.yml
decisions:
  - "Xray writes a normal access line with outbound BLOCK for a blocked UDP datagram on this stand (udp_block_logging.block_line_seen true, class routing), so every UDP negative passes on the primary rule; the listener-silent fallback stayed unused"
  - "Every negative cell still records listener_rx_delta and a control positive (u-a to 10.77.0.2:18090/udp through the same client), so the stronger evidence exists next to the block class"
status: complete
commits: 4
plan_head_before: cad91a0205ec2787475ce995692da67017c08dad
plan_head_after: 8e2335015c82a537d5ef2ceac5a522ef44f77344
actuals:
  tokens: 28000
  tasks: 2
  commits: 4
completed: 2026-12-11
---

# Phase 7 Plan 14: UDP access matrix of squads mode Summary

**Status: COMPLETE.** squads-vm is green on enforcing AlmaLinux 10 on the first attempt of both pushes: tracer run 48744249774 (3fbf246) and full UDP matrix run 48750380966 (5af7e86). Evidence: `evidence/07-14/run.json` and `results.json` (the latter from run 48750380966).

## What was built

- `xvpn_spike_stream.py`: `udp-echo --bind ADDR:PORT --marker TEXT [--rx-log PATH]` (one rx-log line per datagram, no payload, mode 0600) and `udp-probe --socks HOST:PORT --target IP:PORT --expect TEXT [--timeout 5]` (SOCKS5 UDP ASSOCIATE, RFC 1928 header, prints `{marker, rc}`; a missing reply is a verdict, a non-zero SOCKS reply code is reported as rc, fragments are ignored). 7 new unit tests against a fake UDP-capable SOCKS server (24 tests in the file).
- `spike-v11/tasks/client.yml`: `xvpn_spike_client_udp` (default false) sets `udp` of the client SOCKS inbounds; spike-v11 does not set it, so its rendered config is unchanged.
- `fixtures_squads.yml`: installs the stream helper on the node VM (the Panel fixtures install it on the Panel VM only) and four TEST STAND ONLY UDP marker units in the LAN namespace (10.77.0.2:18090 and :18097, 10.78.0.2:18090, 10.81.0.2:18090), each with `--rx-log`.
- `tasks/udp.yml` and `tasks/udp_cell.yml` (new, included from `matrix.yml`, so the client runs with `udp: true`): the classification probe first, then six cells. Positive: up to 5 attempts 3 s apart, `--timeout 5`. Negative: 3 attempts, all must lack the marker, plus node-log block class, `listener_rx_delta` and a control positive; the fallback class `listener-silent` is only possible when the tracer saw no block line.
- `verify.yml`: asserts all six UDP cell ids true and that `udp_block_logging.block_line_seen` is a boolean.

## Result

All six UDP cells true. `u-a__udp-lan-a-18090` and `u-b__udp-lan-b-range-18090` are positive (marker, listener received 1 datagram). `u-a__udp-lan-a-18097` (undeclared port), `u-a__udp-lan-b-range-18090` (foreign squad subnet), `u-none__udp-lan-a-18090` (non-member) and `u-ab__udp-undeclared` (undeclared subnet) are negative: marker absent in 3 attempts, block class `routing`, listener received 0 datagrams, control positive true. Classification: `udp_block_logging = {block_line_seen: true, block_class: routing}`.

## CI runs

| Run | headSha | Result |
|-----|---------|--------|
| 48744249774 | 3fbf246 | GREEN (tracer, first attempt) |
| 48750380966 | 5af7e86 | GREEN (full UDP matrix, first attempt) |

## Deviations from Plan

**1. [Plan variance] Two new task files instead of inline tasks.** The UDP cell logic lives in `tasks/udp.yml` and `tasks/udp_cell.yml` (not in the plan's file list) because `c3_attempt.yml` is curl specific and a per-cell include keeps `matrix.yml` readable. `matrix.yml` carries a comment naming `udp-probe` and `--timeout 5` for the plan's greps.

**2. [Out of scope, logged] Flaky unit test.** One full `scripts/check.sh` run failed once on `PortReadyTest.test_ready_after_start` (`holder[0]` empty: another process held the ephemeral port while the test polled, under load). It passed on the immediate re-run and in isolation; it is a pre-existing race in a test of an earlier plan, not touched here.

**Total deviations:** 1 plan variance, 0 auto-fixes.

## Notes for later plans

- The results file carries 60 + 6 UDP cells plus `details.udp_block_logging`.
- UDP upper range end 18095 is not probed (plan decision): the TCP cells of 07-08 prove the range ends.
- Only alma10 is evidenced here; rocky10/oracle10 run nightly.
- LSQ-02 and LSQ-03 are shared with sibling plans without a SUMMARY (07-09, 07-12, 07-13), so they are not marked complete here.

## Known Stubs

None.

## Threat Flags

None. Evidence has booleans, block classes and counters only (secret grep: 0 hits).

## Self-Check: PASSED

Files exist (udp.yml, udp_cell.yml, evidence/07-14/run.json and results.json); commits 3fbf246, f6a3b9e, 5af7e86, 8e23350 are on origin/main; runs 48744249774 and 48750380966 succeeded at their pushed headShas.
