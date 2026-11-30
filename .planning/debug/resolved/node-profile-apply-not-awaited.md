---
status: resolved
trigger: "node role returns success before the node applies a changed config profile: nightly molecule-node-vm run 46349308992 (oracle10, commit 11b6711) failed client-private-lan-off and client-private-lan-name-off — 25 s after the profile PATCH to the no-LAN shape the client still reached 10.77.0.2 through the node, because remnawave_node wait_connected only checks isConnected (already true) and does not wait for the Panel to push the new profile and Xray to restart"
created: 2026-11-30
updated: 2026-11-30
---

## Symptoms

DATA_START
- expected: When the node role changes a node's config profile in the Panel (e.g. LAN removed or narrowed), the role returns only after the node is actually serving clients under the new profile. On the node-vm stand the LAN-off leg then always finds 10.77.0.2 and fileserver.corp.test unreachable through the client.
- actual: Scheduled molecule-node-vm run 46349308992 on commit 11b6711 failed on oracle10 only (rocky10 and alma10 green). In the LAN-off leg, cases `client-private-lan-off` (http://10.77.0.2:18090/marker) and `client-private-lan-name-off` (http://fileserver.corp.test:18090/marker) returned rc 0 with body `xvpn-lan-host-ok`. The own-address negatives in the same matrix were blocked (the own BLOCK exists in both profile shapes). The stored profile in the Panel already had the no-LAN shape ("Verify node panel | assert the stored no-LAN shape" passed at 04:20:52).
- errors: "client-private-lan-off: a private destination answered through the public inbound or the request never entered the tunnel (rc 0, body 'xvpn-lan-host-ok')" at extensions/molecule/shared/verify_client.yml:317; same for client-private-lan-name-off. Full log: `gh run view 46349308992 --log` (job "node-vm (oracle10)").
- timeline: Observed 2026-11-30 03:48 UTC (schedule). The manually dispatched run 46305432516 on the SAME commit 11b6711 passed on all three platforms on 2026-11-29, so the failure is intermittent (timing). The LAN-off leg was added in plan 04-04 (phase 04). Timestamps on oracle10: 04:20:39 "LAN off | register the node without a LAN" -> 04:20:39.4 "Node register | reconcile the config profile" (PATCH) -> 04:20:40.8 "Node register | register the node and wait until it is connected" (returned at once) -> 04:20:55 "LAN off | verify the client matrix without a LAN" -> 04:21:04.16 and 04:21:04.49 the two leaking curls. So ~25 s after the PATCH the node still routed by the old LAN-on profile.
- repro: intermittent; CI VM tier only (this dev container has no podman or VMs). Relevant code: roles/node/tasks/register.yml (profile reconcile, then `remnawave_node` with wait_connected), plugins/modules/remnawave_node.py (`wait_connected` polls only `isConnected`, lines ~128-145 and ~259-261), plugins/modules/remnawave_config_profile.py (PATCH of the profile), extensions/molecule/node-vm/verify.yml (LAN-off leg, lines ~465-705; "LAN on again" leg ~709-746), extensions/molecule/shared/verify_client.yml.
DATA_END

Hypothesis seed (orchestrator, unverified): the Panel (remnawave/backend 3.4.11) applies a changed config profile to its nodes asynchronously (queue/debounce, then node restart of Xray). `remnawave_node.wait_connected` sees `isConnected: true` from before the change and returns immediately, so the role reports success while the node still serves the old profile. This is a product gap, not only a test race: after an operator removes or narrows a LAN, the old access stays open for some time after ansible-playbook finished. Which signal of the Panel API 3.4.11 proves that a node applied the new profile (e.g. a status-change timestamp, Xray uptime, a connecting/restart flag, a config hash, an explicit restart endpoint) has NOT been checked and must be established from the upstream contract (remnawave/backend `libs/contract`, tag 3.4.11) or from evidence, not guessed.

Constraints for the fix (orchestrator):
- Project rules in /workspaces/xvpn/.claude/CLAUDE.md apply (SELinux enforcing, no policy relaxation, idempotence: a run that changes nothing must stay changed=0 and must not restart nodes).
- Local gate: `bash scripts/check.sh` (lint, unit tests against the stdlib fake Panel in tests/unit/fake_panel.py, build) must pass; extend the fake Panel and unit tests for new module behavior.
- The VM tier can be verified only in GitHub Actions: `molecule-node-vm` runs on schedule or by manual workflow_dispatch (scripts/ci_watch.sh exists). The user already pushed main (HEAD == origin/main == f3f2edd); pushing fix commits to main and dispatching molecule-node-vm to verify is expected for this session, as earlier phase-04 plans did.
- Pre-existing uncommitted/untracked items are not part of this work: `.planning/config.json`, `.planning/state.json`, `.devcontainer/`, `.planning/phases/*/.review-diagnostics/`.
- response_language: ru for user-facing prose; code, paths, commit messages in English.

## Current Focus

bug_class: Mandelbug/Concurrency (order violation between Panel BullMQ start jobs; isConnected is a stale proxy)
reasoning_checkpoint:
  hypothesis: "roles/node returns before the node runs the changed profile because remnawave_node.wait_connected accepts isConnected, which Panel 3.4.11 leaves untouched on a profile change; the profile is pushed by async start jobs, and a start job that read the pre-PATCH profile (startNode from the remnanode restart / 10 s health check) can finish last while the post-PATCH job is rejected by the node ('Request already in progress'); nothing re-pushes afterwards"
  confirming_evidence:
    - "upstream 3.4.11 updateConfigProfile only enqueues startAllNodesByProfile; start jobs read the profile at job time and write isConnected/lastStatusChange/isConnecting at the end"
    - "upstream node 3.4.6 startXray rejects overlapping requests with isStarted=false; health check ignores connected nodes"
    - "CI oracle10: wait_connected took 5.6 s (false then true) right after a remnanode restart and the PATCH, inside the :40 health-check tick; 25 s later the old LAN route still answered"
  falsification_test: "with the re-sync in place the LAN-off leg would still leak on the VM tier (node reports a finished start after the restart request yet routes LAN)"
  fix_rationale: "after a change, wait until no start job is in flight, request POST /api/nodes/{uuid}/actions/restart (forceRestart false, node restarts Xray only on a hash change) and wait for that job's completion via lastStatusChange; that job reads the profile after the PATCH, so the node provably runs it; unchanged runs send no restart"
  blind_spots: "exact interleaving in run 46349308992 unproven (no Panel logs collected); residual race if two concurrent jobs clear isConnecting while a stale one still runs on the node (requires three overlapping jobs)"
  candidate_causes:
    - "code: module waits on isConnected only (confirmed)"
    - "environment/timing: remnanode restart in the test right before the PATCH widens the race window (test-only trigger; product gap remains for operator restarts/health-check reconnects)"
    - "config/data: BullMQ dedup of startAllNodesByProfile by profileUuid could drop a job if one was active (eliminated for this run: no earlier profile change in the preceding 40 s)"
  and_gate: "yes - leak needs (a) a start job holding the pre-PATCH profile overlapping the PATCH AND (b) the role not confirming the apply; (b) is the fixable product gap, (a) is Panel-internal"
next_action: human verification checkpoint (fix 4564c50 pushed; molecule-node-vm 46361630754 green on all three platforms)
## Evidence

- timestamp: 2026-11-30
  checked: knowledge-base.md
  found: one entry (flaky-panel-secrets-ci, set_fact+until); no symptom overlap
  implication: no known pattern
- timestamp: 2026-11-30
  checked: upstream remnawave/backend@3.4.11 src/modules/config-profiles/config-profile.service.ts updateConfigProfile
  found: after the DB write it only enqueues nodesQueuesService.startAllNodesByProfile (BullMQ, deduplication id = profileUuid) and returns; no node field is reset
  implication: the profile PATCH response precedes any node-side apply; isConnected stays true from before
- timestamp: 2026-11-30
  checked: upstream start-all-nodes-by-profile.processor.ts and start-node.processor.ts @3.4.11
  found: both set isConnecting=true, read the profile (GetPreparedConfigWithUsersQuery) at job time, call node startXray, then write isConnected=isStarted, lastStatusChange=new Date(), isConnecting=false. startNode returns early when node.isConnecting. On a failed pre-check/startXray: isConnected=false, lastStatusChange=now
  implication: lastStatusChange + isConnecting are the Panel-side completion signal of a start job; isConnected alone is not
- timestamp: 2026-11-30
  checked: upstream remnawave/node@3.4.6 src/modules/xray-core/xray.service.ts startXray
  found: synchronous; restarts Xray when the whole-config hash (XRayConfig.getConfigHash over the sorted profile, backend) differs, answers after Xray is up. A concurrent request gets ok(isStarted=false, 'Request already in progress')
  implication: two overlapping start jobs - the one holding a pre-PATCH config can win; the post-PATCH one is rejected
- timestamp: 2026-11-30
  checked: upstream node-health-check.processor.ts and scheduler intervals @3.4.11
  found: health check every 10 s; for a reachable node with isConnected=true it does nothing; for isConnected=false it sets isConnected=true FIRST and only then enqueues startNode
  implication: no later job corrects a node left on an old config; isConnected can also flip true before Xray got any config
- timestamp: 2026-11-30
  checked: upstream nodes.service.ts + libs/contract commands/nodes/actions/restart.command.ts @3.4.11
  found: POST /api/nodes/{uuid}/actions/restart body {forceRestart: bool} enqueues startNode (jobId START_NODE-uuid); node PATCH with configProfile/address/port also enqueues startNode asynchronously; GET /api/nodes/{uuid} returns isConnected, isConnecting, lastStatusChange, lastStatusMessage
  implication: an explicit restart after the PATCH reads the new profile; its completion is observable via lastStatusChange
- timestamp: 2026-11-30
  checked: molecule-node-vm run 46361630754 (fix 4564c50), oracle10 log
  found: all three platforms green; the changed-profile node tasks wait 10.8 s for the requested start job, unchanged ones 0.6 s; the LAN-off negatives are blocked
  implication: the re-sync runs only after a change and the role now returns after the node applied the new profile
- timestamp: 2026-11-30
  checked: CI log run 46349308992 job oracle10
  found: 04:20:35.2-39.0 'LAN off | restart remnanode' (container restart, Xray down); 04:20:39.38-40.28 profile reconcile changed (PATCH); health check cron fires at :40; 04:20:40.77-46.37 wait_connected took 5.6 s = first poll not connected, second poll connected (delay 5 s). No Panel logs collected. Host remark rename runs at 04:20:00/06 left the profile unchanged (ok), so no earlier profile job was in flight
  implication: the node went disconnected->connected around the PATCH through jobs racing the PATCH commit; the wait accepted the reconnect of a job that may have read the old profile; the exact interleaving is not provable without Panel logs, but every interleaving that leaks requires a start job that read the pre-PATCH profile, which the role never excludes

## Eliminated

- hypothesis: BullMQ deduplication (id=profileUuid) dropped the startAllNodesByProfile job of the LAN-off PATCH because an earlier job of the same profile was still active
  evidence: the two preceding role runs (04:20:00, 04:20:06) left the profile unchanged (ok), so no profile job was enqueued in the preceding 40 s
  timestamp: 2026-11-30

## Resolution

root_cause: remnawave_node treated the Panel's isConnected as proof that the node runs the current profile; Panel 3.4.11 applies profile/node changes through async start jobs and never resets isConnected, and a start job that read the pre-change profile can finish last (the post-change job being rejected by the node as 'Request already in progress'), so the role returned while the node kept the old (LAN-on) config
fix: remnawave_node gains wait_applied (implied when the module itself created/updated the node): after wait_connected it waits until isConnecting=false and isConnected=true, records lastStatusChange, POSTs /api/nodes/{uuid}/actions/restart {forceRestart:false}, and waits until lastStatusChange moves with isConnecting=false and isConnected=true (re-requests on a rejected start, fails with diagnostics on timeout); roles/node passes wait_applied = xvpn_node_profile is changed
verification:
  oracle_type: derived (Panel 3.4.11 start-job contract: lastStatusChange written at job end, isConnecting cleared)
  signals:
    - local gate: bash scripts/check.sh rc=0 (unit: OK, check.sh: OK) on the final tree
    - regression tests: tests/unit/test_node.py 17/17 (new: stale isConnected, in-flight job settles first, start rejected by the node is retried, timeout diagnostics, node PATCH implies re-sync, check mode, unchanged run sends no restart)
    - mutation: disabling the re-sync -> 6 failures + 1 error; dropping the settle condition -> test_wait_applied_lets_an_in_flight_start_job_settle_first fails
    - idempotence: unchanged run sends no restart (unit test); molecule idempotence covered by the VM run
    - VM tier: molecule-node-vm run 46361630754 on 4564c50 - alma10, oracle10, rocky10 all success (includes the molecule idempotence converge)
    - oracle10 timings: the node task after a changed profile now takes 10.8 s (LAN off 06:19:30.5-41.4, LAN on again 06:20:08.0-18.8) vs 5.6 s in the failing run, i.e. the requested start job was observed to finish; unchanged runs (06:18:51.7, 06:18:57.5) take 0.6-0.7 s with no restart; client-private-lan-off / -name-off blocked
    - caveat: the original failure was intermittent (1 of 6 platform runs on 11b6711), so one green run is consistent with the fix but not statistical proof; the mechanism is pinned by the unit tests
    - follow-up runs on 4564c50: molecule-node-vm 46366010990 and 46370088053 success on alma10, oracle10, rocky10 (9 of 9 platform runs green across three runs; 46365997888 cancelled by a concurrent dispatch); lint, gate, selfsteal, molecule-container success
    - human verification: confirmed fixed by the user 2026-11-30
  guardrail_verdict: accepted
files_changed: [plugins/modules/remnawave_node.py, roles/node/tasks/register.yml, tests/unit/fake_panel.py, tests/unit/test_node.py, extensions/molecule/node-vm/verify.yml]
