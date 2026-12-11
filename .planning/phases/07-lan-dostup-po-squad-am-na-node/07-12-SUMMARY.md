---
phase: 07-lan-dostup-po-squad-am-na-node
plan: 12
subsystem: e2e-squads-vm
tags: [molecule, vagrant, selinux, squads, dns-rebinding, cache, warnings, profile-roundtrip, ci]
requires: ["07-08", "07-11", "07-14"]
provides:
  - "squads-vm rebinding cells on the product dns block: 6 plain cells and 4 cache-on cells, all true"
  - "LSQ-07 warning cells warning__route_lan-void, no_warning__route_onlink, warning__overlap from the nested check-mode stdout"
  - "profile_roundtrip cell: stored profile keeps rule tags, port strings and sorted user lists"
  - "evidence/07-12 (green run 48762506055)"
affects: [07-13, 07-09]
key-files:
  created:
    - extensions/molecule/squads-vm/tasks/rebind.yml
  modified:
    - extensions/molecule/squads-vm/verify.yml
decisions:
  - "A2 closed from the 07-07 record (contracts.route_json true): the route filter and its unit test stay untouched"
  - "A plain rebinding cell judges the attempts that were served a forbidden answer (the product profile resolves a name once per request); it also needs at least one such attempt"
  - "The cache-on leg runs with stub TTL 30, the switch to the rebound records is proved by a direct DNS query from the node VM and the wait is TTL + 2 s"
status: complete
commits: 4
plan_head_before: 5121d89
plan_head_after: f6c20f96fa38fd4ff8177560904e844af5083fcf
actuals:
  tokens: 26000
  tasks: 2
  commits: 4
completed: 2026-12-11
---

# Phase 7 Plan 12: Rebinding, warnings and profile round-trip on the squads stand Summary

**Status: COMPLETE.** squads-vm is green on enforcing AlmaLinux 10 in the second run: run 48762506055 at headSha 4730d8c (one fix cycle, run 48756649352 at 0ada447 was red). Evidence: `evidence/07-12/run.json` and `results.json`. One run covers both tasks (the plan allows evidence per task; the task 2 cells were pushed together with the rebinding fix).

## What was built

- `tasks/rebind.yml` (included from `verify.yml` after the matrix, records only): installs `xvpn_spike_dns.py` on the node VM, starts the phase 6 stub through `fixtures_node.yml` (it replaces the v1.0 LAN stub on 10.77.0.2:53, the address of the product dns block), runs the plain cells with TTL 0, then the cache-on leg (TTL 30: cold and warm attempts, switch to the rebound records, direct query proof, TTL + 2 s wait, expired attempts), and restores the stub to TTL 0 and the prime records.
- Cells: `u-a__rebind-ab`, `u-b__rebind-ab`, `u-a__rebind-own`, `u-ab__rebind-own`, `u-none__rebind-own`, `u-none__rebind-pub-lan`, `u-a__rebindc-ab`, `u-none__rebindc-pub-lan`, `u-a__rebindc-own`, `u-none__rebindc-own`. A negative cell needs marker and SSH banner absent and a block class from the node log (routing or dial); the pub-lan cells are decided by marker and banner (06-FINDINGS), the block class is recorded. `details.cacheleg` = `{phase: rebound, ttl_s: 30, waited_s: 49, stub_answer_rebound: true, stub_answer_ttl: 30}`.
- `verify.yml`: includes `rebind.yml`; after the nested `--check` run it records `warning__route_lan-void`, `no_warning__route_onlink`, `warning__overlap` (from `xvpn_nested.stdout`; `details.warnings` = 7 total, 2 route, 1 overlap); `profile_roundtrip` checks the six rule tags (`xvpn-lan:lan-a`, `lan-b`, `lan-b#2`, `lan-s`, `lan-void`, `lan-ov`), the port strings `18090` and `18090-18095` and the sorted user id lists (sentinel `xvpn:noone` for the empty squads). The final assert covers all new cells and the cacheleg evidence.

## Result

All 10 rebinding cells, the 3 warning cells and `profile_roundtrip` are true in `results.json`; the 48 TCP, 6 UDP and earlier cells stay true. Observed: the 07-07 record said `route_json: true`, so no filter edit was made (`git log --grep='(07-12)'` on the filter files prints nothing). RESEARCH A2 (ip -j route on EL10), A3/A4/A5 (ports in routing rules and finalRules, `#` in the rule tag surviving the Panel) are closed by observation.

## CI runs

| Run | headSha | Result |
|-----|---------|--------|
| 48756649352 | 0ada447 | RED: u-a__rebind-ab and u-b__rebind-ab (marker received) |
| 48762506055 | 4730d8c | GREEN |

## Deviations from Plan

**1. [Rule 1 - Test design] Plain rebinding cells judged one attempt.** In run 48756649352 the stub log of `u-a__rebind-ab` showed ONE A query for the request (answer 10.77.0.2, the allowed one) and for `u-b__rebind-ab` also one (10.78.0.2, its own squad). On the product profile (cache on) a name is resolved once per request, so the routing decision and the dial use the same address: there is no second answer to hit, and an allowed answer legitimately returns the marker. This is not a leak. The cells now make 2 to 3 attempts, judge only the attempts the stub answered with a forbidden address (marker and banner absent, block class routing or dial) and require at least one such attempt (`details.<cell>.exercised`). The own-address and pub-lan cells had passed vacuously in the first run for the same reason; the attempt record (`details.<cell>.attempts`, with the stub answers) now shows which attempt carried the forbidden answer. The cache-on cells were meaningful from the start (forbidden answer served by the stub, blocked with class routing).
**2. [Plan variance] `waited_s` is 49, not TTL + 2.** It is measured from before the pause to after the expired attempts (the attempts take time); it is above the TTL (30), as required.
**3. [Plan variance] One CI run for both tasks.** The warning and round-trip cells were pushed together with the rebinding fix, in separate commits; the evidence of both tasks comes from run 48762506055.

**Total deviations:** 1 auto-fix (Rule 1), 2 plan variances.

## Notes for later plans

- The stub stays installed on the node VM after verify (TTL 0, prime records); the old v1.0 stub is stopped. A later plan on this stand (07-13 side-effect, 07-09) must not rely on `xvpn-molecule-lan-dns.service`.
- The route warning for lan-void is the default-gateway variant or the no-route variant depending on the box; the cell only requires a WARNING line with 10.98.0.0/24.
- Only alma10 is evidenced here; rocky10/oracle10 run nightly.

## Known Stubs

None.

## Threat Flags

None. Evidence has booleans, block classes, stub answers (fixture addresses) and counters only (secret grep: 0 hits).

## Self-Check: PASSED

Files exist (rebind.yml, evidence/07-12/run.json and results.json); commits 0ada447, e4b81f8, 4730d8c, f6c20f9 are on origin/main (f6c20f9 pushed with the docs commit); run 48762506055 succeeded at headSha 4730d8c.
