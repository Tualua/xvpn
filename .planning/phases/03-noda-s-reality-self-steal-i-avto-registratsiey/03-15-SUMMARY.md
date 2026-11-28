---
phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
plan: 15
subsystem: node-e2e-verification
status: complete
tags: [client-e2e, reality, vision, selfsteal-matrix, molecule-node-vm]
requires:
  - phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
    provides: node host (03-14), node and squad registration (03-13), shared test sink template and blocked CIDRs (03-10)
provides:
  - verify_client.yml, a real Xray Reality Vision client built from the Panel subscription link
  - verify_selfsteal.yml, the scanner and SNI matrix against the real node
  - node-vm prepare with a cached pinned Xray client and a loopback sink on the node VM
  - xvpn_node_profile_override of the scenario rendered from the shared sink template
affects: [03-16]
actuals:
  tokens: 14000
  tasks: 2
  commits: 5
plan_head_before: 9eade61a4f1781909db35669661ad106241bb577
plan_head_after: e92c19a4c9688fd6d946b7a6d54c44f80e17051e
key-files:
  created:
    - extensions/molecule/shared/verify_client.yml
    - extensions/molecule/shared/verify_selfsteal.yml
  modified:
    - extensions/molecule/node-vm/prepare.yml
    - extensions/molecule/node-vm/vars/node-vm.yml
    - extensions/molecule/node-vm/verify.yml
    - extensions/molecule/node-vm/side_effect.yml
    - .github/workflows/molecule-node-vm.yml
key-decisions:
  - "Sink template path comes from MOLECULE_SCENARIO_DIRECTORY, not playbook_dir (playbook_dir is playbooks/ when converge imports playbooks/node.yml)"
requirements-completed: [NODE-03, STEAL-01, STEAL-02, STEAL-03, API-02]
---

# Phase 3 Plan 15: Client e2e and scanner matrix Summary

On the two-VM enforcing stand a real Xray client built from the vless link of the Panel subscription connects to the node over Reality/Vision on 443 and reaches the internet and the test sink; private destinations are blocked, and scanners see only the decoy with the real certificate or nothing.

## Upstream contract (3.4.11, read from remnawave/backend libs/contract)

- `POST /api/users`: `username` (3..36, `[a-zA-Z0-9_-]`), `expireAt` (ISO datetime, required), `activeInternalSquads` (uuid[], optional), `status`, `shortUuid` optional.
- Subscription: `GET /api/sub/{shortUuid}` (public controller `sub`) returns the plain list of links for a non-browser User-Agent (base64 or plain, the verifier accepts both); raw API variant `GET /api/subscriptions/by-short-uuid/{shortUuid}/raw` was not needed. Link format used: `vless://<uuid>@<host>:443?...security=reality&flow=xtls-rprx-vision&sni=..&fp=..&pbk=..&sid=..#<remark>`.

## Accomplishments

- prepare.yml: Xray v26.11.9 zip downloaded once on the controller into `~/.cache/xvpn-molecule` with the pinned sha256 (get_url re-verifies on every run), copied into the Panel VM and unpacked to `/opt/xray` (labelled bin_t via sefcontext so a transient systemd unit may execute it); loopback sink `xvpn-molecule-sink.service` on the node VM (127.0.0.1:18090, marker `xvpn-node-sink-ok`).
- vars/node-vm.yml: the scenario override is rendered from the shared `test-sink-override.json.j2`, the same file the selfsteal gate merges. The existing restore step of side_effect.yml reruns the registration without a task-level override, so it restores this scenario value.
- verify_client.yml: gets or creates the fixture user `xvpn-molecule-client` (Default-Squad, expiry + 1 day, never deleted, roles never create users), reads the subscription, asserts security reality, flow xtls-rprx-vision, sni, fp chrome, pbk and sid present and the fragment equals the host remark, writes the client config (0600), runs the client as a transient unit and executes the cases.
- verify_selfsteal.yml: copies the node issuer root to the Panel VM and runs the TLS and decoy cases.
- molecule-node-vm workflow: `actions/cache` (pinned by commit sha 55cc8345863c7cc4c66a329aec7e433d2d1c52a9) keyed on the Xray sha256.
- verify.yml: client and selfsteal plays at the end (after the host remark round trip), then the runtime and zero-AVC check again on the node VM.

## Case results (dispatched molecule-node-vm, all three platforms green)

| Case | Result |
|------|--------|
| client-public (github.com, fallback www.kernel.org, 3 x 5 s each) | pass |
| client-sink (127.0.0.1:18090 on the node through the client) | pass |
| client-private-node (127.0.0.1:22 on the node) | pass (no `SSH-`, curl rc != 0) |
| client-private-lan (Panel VM private address, port 22) | pass (same criterion) |
| client-private-mapped (`[::ffff:127.0.0.1]:22`, IPv4-mapped IPv6) | pass (same criterion) |
| sni-valid (TLSv1.3, ALPN h2, chain verifies against the node Pebble root) | pass |
| decoy-200 / decoy-404 (bodies equal the node index.html / 404.html) | pass |
| sni-foreign / sni-none (alert 112 or no peer certificate, no TRAEFIK DEFAULT CERT, no `404 page not found`) | pass |
| zero AVC on the node VM after the client traffic | pass |

IPv4-mapped destination: it is not reachable through the client (request fails, no SSH banner). Note for the orchestrator: the case proves "not reachable", not which layer stopped it; the Xray log of the node was not inspected, so the distinction between the BLOCK rule and the freedom finalRules (which also deny everything except 127.0.0.1:18090 in this scenario) is not proven by this run. Dropping `::ffff:0:0/96` from the CIDR list (Plan 03-10) is therefore not contradicted, but also not independently confirmed for a production profile without the test finalRules.

## CI (HEAD e92c19a)

| Workflow | Run | Result |
|----------|-----|--------|
| lint | 46187633498 | success |
| molecule-container | 46187633477 | success |
| molecule-node-vm (dispatched) | 46187860087 | success (rocky10 14m, oracle10 18m, alma10 32m; alma10 was slow, not failing) |

Earlier dispatched runs failed on defects fixed below: 46182271702 (template path), 46183855639 (template path ok, `last(20)` filter), 46185729819 (missing openssl).

## Deviations from Plan

**1. [Rule 3 - Blocking] Template path via playbook_dir**
- Found during: Task 1 CI. `playbook_dir` resolves to `playbooks/` when converge imports `playbooks/node.yml`, so the shared template was not found.
- Fix: `lookup('env', 'MOLECULE_SCENARIO_DIRECTORY')` in vars/node-vm.yml. Commit 126843a.

**2. [Rule 1 - Bug] `last(20)` is not a valid Jinja filter call**
- Fix: slice `[-20:]` in the failure messages of verify_selfsteal.yml. Commit 6020e1d.

**3. [Rule 3 - Blocking] openssl client missing on the Panel VM**
- Fix: install `openssl` together with `unzip` in prepare.yml. Commit e92c19a.

**4. [Rule 2] sefcontext bin_t label for /opt/xray** so the transient unit can execute the client under enforcing SELinux (test path only, no policy change; the Panel VM zero-AVC check was not asserted here, the node VM was).

**5. Added case client-private-mapped** (IPv4-mapped IPv6 destination) on the orchestrator's request.

Task 1 and Task 2 content was written in one pass; commits 4997993 (client, prepare, override, workflow) and 4f95a46 (selfsteal matrix and verify wiring) follow the task split, CI was verified on the final HEAD.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register (T-03-25, T-03-26 accepted, T-03-27, T-03-28, T-03-SC).

## Self-Check: PASSED
