---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
plan: 04
subsystem: node-lan-vm-e2e
tags: [xray, lan, molecule, selinux, netns, veth, systemd, e2e, readme]

requires:
  - phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
    provides: own BLOCK, LAN template branch, module guards, LAN validation, node-vm stand without override (plans 04-01..04-03)
provides:
  - "node-vm LAN host: netns xvpn-lan + veth xvlan0/xvlan1, HTTP listener :18090, DNS stub 10.77.0.2:53 (units xvpn-molecule-lan-*)"
  - "client matrix: client-lan-ip, client-lan-name, 14 negatives in the LAN-on state, 9 in the LAN-off state (16 markers)"
  - "LAN-off leg with a resolvable-name precondition, listener journal zero-GET count, sshd zero count, DNS query log check"
  - "verify_node_panel: stored-profile shape assert for LAN on and no-LAN (own BLOCK) on the real Panel"
  - "side_effect negative profile-override-lan-before-own"
  - "README: Own addresses of the node, Upgrade note, LAN access, Troubleshooting LAN access"
affects: []

actuals:
  tokens: 19000
  tasks: 2
  commits: 9
plan_head_before: d0e2810f8d49015e9de6d4e43d8ba01d23d9f7ad
plan_head_after: 11b6711910e6ed9c6369bf8ff043a970c423dc2b

tech-stack:
  added: []
  patterns:
    - "Stand units that must bind sockets join the namespace through NetworkNamespacePath, never through ip netns exec (ifconfig_t)"
    - "Journal cursor windows (global cursor from journalctl -n 1 --show-cursor, then -u/-t filters) for listener and sshd zero counts"
    - "A shape assert evaluates every check into a dict of booleans and names only the failed checks"

key-files:
  created: []
  modified:
    - extensions/molecule/node-vm/prepare.yml
    - extensions/molecule/node-vm/vars/node-vm.yml
    - extensions/molecule/node-vm/verify.yml
    - extensions/molecule/node-vm/side_effect.yml
    - extensions/molecule/shared/verify_client.yml
    - extensions/molecule/shared/verify_node_panel.yml
    - README.md

key-decisions:
  - "Listeners and the namespace-side addresses use systemd NetworkNamespacePath units instead of ip netns exec / ip -n (SELinux, see Deviations)"
  - "Cursors are global journal cursors taken with -n 1; the unit/identifier filter is applied only when reading after the cursor"
  - "sshd window is read by syslog identifier (sshd, sshd-session), not by unit"
  - "No regex backslashes in folded scalars and plain scalars of the verify files: character classes ([.]) and backreference-free replacements"

requirements-completed: [LAN-01, LAN-02, LAN-03, LAN-04]

coverage:
  - id: D1
    description: "A real Reality Vision client reaches the LAN host marker through the node by IP (10.77.0.2) and by name (fileserver.corp.test through the LAN DNS) on the SELinux-enforcing VM stand"
    requirement: LAN-02
    verification:
      - kind: integration
        ref: "molecule-node-vm run 46305432516 (alma10, rocky10, oracle10 success): client-lan-ip, client-lan-name; listener journal shows >= 2 GET /marker from 10.77.0.1"
        status: pass
    human_judgment: false
  - id: D2
    description: "With LAN on, no leak: node primary IPv4, 198.51.100.20, own IPv6 fd00:77::1, node LAN IP 10.77.0.1, loopback and the loopback sink, undeclared private, link-local, ULA, and names resolving to own or undeclared addresses are all refused; the LAN listener and the node sshd never logged a request from the negatives"
    requirement: LAN-03
    verification:
      - kind: integration
        ref: "run 46305432516: 16 client-private-* negatives (all curl rc 52), 'negatives never reached the LAN listener' and the sshd zero count passed on all three platforms"
        status: pass
    human_judgment: false
  - id: D3
    description: "LAN-off leg: the no-LAN shape (own BLOCK, no dns) is stored in the real Panel, 10.77.0.2 and the resolvable name fileserver.corp.test stay unreachable, own addresses stay blocked, the LAN host receives zero requests"
    requirement: LAN-04
    verification:
      - kind: integration
        ref: "run 46305432516: 'LAN-off precondition: fileserver.corp.test resolves to 10.77.0.2 inside remnanode via getent hosts', no-LAN shape assert, client-private-lan-off and -lan-name-off rc 52, zero GET /marker after cursor B"
        status: pass
    human_judgment: false
  - id: D4
    description: "Stored LAN-on profile in the Panel matches the contract (rule order dns-tag, own, LAN, blocked; DIRECT UseIP finalRules; dns tag xvpn-dns; DNS-DIRECT pinned to the DNS set on :53); an override that puts the LAN rule before the own BLOCK is refused"
    requirement: LAN-01
    verification:
      - kind: integration
        ref: "run 46305432516: verify_node_panel LAN-on shape assert (verify and side_effect restore), profile-override-lan-before-own refusal naming xvpn_node_profile_override"
        status: pass
    human_judgment: false
  - id: D5
    description: "Idempotence with LAN on (changed=0) and zero AVC after the LAN traffic; the DNS stub query log holds only names under corp.test"
    requirement: LAN-04
    verification:
      - kind: integration
        ref: "run 46305432516: idempotence node ok=358 changed=0, panel ok=582 changed=0; 'Assert zero AVC denials since the marker' after the LAN traffic; lan-dns-only-internal"
        status: pass
    human_judgment: false
  - id: D6
    description: "README documents LAN access, the closed *.local behaviour, upstream resolvers, the DNS-DIRECT pin and the DNS rule order deviation, the own-address block on every node, the upgrade PATCH and restart, and IPv4-only LAN in v1"
    requirement: LAN-04
    verification:
      - kind: unit
        ref: "grep acceptance: '### LAN access', 'Upgrade note', 'IPv4 only in v1', 'precedes the own-address rule', '#### Troubleshooting LAN access', use_tempaddr, xvpn_node_dns_upstreams_resolved"
        status: pass
    human_judgment: true
    rationale: "Wording and operator comprehension of the README sections are a judgment call"

duration: 3h
completed: 2026-11-29
status: complete
---

# Phase 4 Plan 04: LAN host on the VM stand and the full leak matrix Summary

**On the SELinux-enforcing node VM a real Reality Vision client reaches a LAN host (a network namespace behind the node) by IP and by name through the single 443 inbound, and every leak path (node itself, loopback, undeclared private, link-local, ULA, names resolving to them, a no-LAN node) is proven closed, with the stored-profile shape asserted on the real Panel in both states.**

## Accomplishments

- LAN host stand on the node VM: netns `xvpn-lan`, veth `xvlan0`/`xvlan1` (10.77.0.0/24 declared, 10.78.0.0/24 undeclared, 169.254.77.0/16, fd00:77::/64), HTTP listener on :18090 (marker `xvpn-lan-host-ok`), DNS stub on 10.77.0.2:53 (`fileserver.corp.test`, `own.corp.test`, `priv.corp.test`), NetworkManager told to leave the veth alone, preflight and liveness checks on every listener address.
- Scenario declares `xvpn_node_lan_cidrs: [10.77.0.0/24]` and the `corp.test` DNS group; the node's own 10.77.0.1 lies inside the declared subnet on purpose.
- Client matrix (`verify_client.yml`, input `xvpn_verify_lan`): 2 positives, 16 `# xvpn_negative_case:` markers; every negative also asserts curl rc not in [7, 97] (the request entered the tunnel). Observed rc of every negative: **52 (empty reply) on all of them, on all three platforms** (the plan expected 52/56/28).
- LAN-off leg in `verify.yml`: `/etc/hosts` entry plus a remnanode restart (and again after the removal), registration with `xvpn_node_lan_cidrs: []`, precondition assert that the name resolves inside remnanode, same-leg liveness probe with a two-cursor window, no-LAN stored shape on the real Panel, client matrix without LAN, listener journal zero `GET /marker`, LAN-on-again re-registration.
- LAN-on non-vacuity: listener journal window (zero requests from 10.78.0.1, 169.254.77.1, fd00:77::1, at least 2 positives from 10.77.0.1) and an sshd window (stand-only `LogLevel VERBOSE` drop-in, positive control from inside the namespace, zero `Connection from fd00:77::1`).
- `verify_node_panel.yml`: own block assert in every state, LAN-on shape and no-LAN shape, with failures naming the failed checks only.
- `side_effect.yml`: `profile-override-lan-before-own` refused on the real Panel naming `xvpn_node_profile_override`; restore verifies the LAN-on shape.
- README: `### Own addresses of the node` (with the Upgrade note), `### LAN access` (with `#### Troubleshooting LAN access`), the profile-override paragraph updated for the own rule.

## Task Commits

1. **Task 1 (tracer): LAN host stand and LAN positives** - `627f320` (feat), then stand fixes `a9bf575`, `995da69`, `5df8fb4` (see Deviations). Tracer gate: dispatched `molecule-node-vm` run **46295199397** for `5df8fb4`: alma10, rocky10, oracle10 success; idempotence `node: ok=358 changed=0`, `panel: ok=582 changed=0`; `client-lan-ip` and `client-lan-name` ok; lint run 46295076763 success.
2. **Task 2: full leak matrix, LAN-off leg, README** - `a4685a0` (feat), then verify fixes `8cec2ed`, `6097dfb`, `5b15ccd`, `11b6711`. Final gate: dispatched `molecule-node-vm` run **46305432516** for `11b6711`: alma10, rocky10, oracle10 success (`SCENARIO RECAP ... successful=9 failed=0`); lint run 46305430044 success.

## Verification

- Final run 46305432516 (HEAD `11b6711`), all three platforms: idempotence changed=0 with LAN on; side effects incl. `profile-override-lan-before-own`; LAN-on matrix; LAN-off leg; DNS query log (`lan-dns-only-internal`); zero AVC after the LAN traffic.
- LAN-off stored-profile assert: `Verify node panel | assert the stored no-LAN shape` ok (two rules, DIRECT settings only `finalRules`, no dns key).
- LAN-off precondition: `fileserver.corp.test resolves to 10.77.0.2 inside remnanode via getent hosts` (method: **getent**, the Node.js fallback did not run).
- Routing evidence branch: the remnanode log carried **no Xray access lines** (loglevel warning), so the `-> BLOCK` line assert was skipped with the NOTICE; the mandatory proof was the listener journal zero-GET count (zero requests after cursor B).
- Zero AVC: `Assert zero AVC denials since the marker` passes after the LAN traffic (second window, node VM); no SELinux relaxation anywhere (grep for setenforce / SecurityLabelDisable / --privileged in the changed files: 0).
- The Plan 04-02 deferred item "confirm `freedom.domainStrategy: UseIP` on the node image": the real remnawave/node 3.4.6 Xray accepted the field and routed LAN names through it (client-lan-name ok).
- Panel mutation of `dns.disableFallbackIfMatch`, freedom `finalRules` or `domainStrategy`: none (the stored shape equals the rendered one, idempotence changed=0).
- `bash scripts/check.sh` OK locally before each push.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Stand units: `ip netns exec` / `ip -n` fail under SELinux**
- **Found during:** Task 1 (dispatched node-vm runs 46292610765, 46293690992, 46294461483)
- **Issue:** the listeners started through `ip netns exec` stay in the `ifconfig_t` domain and `bind()` returned EACCES (`PermissionError: [Errno 13]`); on Rocky Linux 10 `ip -n xvpn-lan addr add` also failed with `mount of /sys failed: Permission denied`.
- **Fix:** the HTTP and DNS units use `NetworkNamespacePath=/run/netns/xvpn-lan` and run python directly; the namespace-side addresses are set by a third oneshot unit `xvpn-molecule-lan-nsconf.service` with `NetworkNamespacePath` (so `xvpn-molecule-lan-` has four units, the plan named three). The units stay TEST STAND ONLY, SELinux unchanged. Added failure diagnostics (unit status, journal, AVC by comm) around the namespace start and the liveness checks.
- **Files modified:** extensions/molecule/node-vm/prepare.yml
- **Commits:** a9bf575, 995da69, 5df8fb4

**2. [Rule 1 - Bug] Regex escapes in verify files**
- **Found during:** Task 2 (run 46301586830: DNS-DIRECT expected set `'\\1/32'`)
- **Issue:** in a folded scalar Jinja does not decode `\\`; the cursor parse (`regex_search` with a backreference), the source-address counts and the expected DNS-DIRECT set were wrong (the counts would have been vacuous zeros).
- **Fix:** cursors from `stdout_lines` + `replace`, character classes (`10[.]78[.]0[.]1`), backreference-free `regex_replace('$', ...)`.
- **Files modified:** extensions/molecule/node-vm/verify.yml, extensions/molecule/shared/verify_node_panel.yml
- **Commits:** 8cec2ed, 6097dfb, 5b15ccd

**3. [Rule 1 - Bug] sshd window by unit missed the control line on oracle10**
- **Found during:** Task 2 (run 46302756550, oracle10: "sshd control: VERBOSE connection logging is not active")
- **Fix:** the sshd journal is read by syslog identifier (`-t sshd -t sshd-session`); the failure message reports the effective log level (`sshd -T`). Green on all three platforms afterwards. The root cause on oracle10 was not isolated (the unit filter or the unit name differs there), the identifier-based read is independent of it.
- **Files modified:** extensions/molecule/node-vm/verify.yml
- **Commit:** 11b6711

**4. [Rule 2 - Missing critical] Failed-check naming for the stored-shape assert**
- The LAN-on shape assert evaluates every check into a dict of booleans and prints only the names of failed checks (and the DNS-DIRECT address sets); no config content reaches the log.
- **Commits:** 8cec2ed, 6097dfb

**5. Minor, no behaviour change:** the DNS stub is copied with `src: ../shared/files/xvpn_lan_dns.py` (the pattern of the A1 probe in side_effect.yml) instead of the `MOLECULE_SCENARIO_DIRECTORY` lookup; the helper directories are two separate `file` tasks (`path:` per task); the README own-address text lives in `## Node host` as its own `### Own addresses of the node` section.

**Total deviations:** 4 auto-fixed (2 Rule 1, 1 Rule 3, 1 Rule 2) + 1 cosmetic. **Impact:** none on scope; the AVC/checkpoint rule of the plan was not triggered (no denial caused by the LAN traffic).

## Issues Encountered

- No libvirt/SELinux in the dev container; the VM tier was proven through the dispatched `molecule-node-vm` runs (each ~25-40 min). Eight dispatches were needed (stand SELinux domain issue, escape handling, oracle10 sshd read).
- Pre-existing `unix_chkpwd` AVC lines (user_devpts_t, from sudo over the vagrant tty) appear in the early diagnostic `ausearch` output; they are outside the zero-AVC marker windows' scope of this plan and unchanged.

## Known Stubs

None.

## Threat Flags

None. The sshd `LogLevel VERBOSE` drop-in, the netns/veth units and the LAN host exist only on the molecule VM stand (TEST STAND ONLY comments); the production sshd role is untouched.

## Self-Check: PASSED

Files exist (prepare.yml, node-vm.yml, verify.yml, side_effect.yml, verify_client.yml, verify_node_panel.yml, README.md); commits 627f320, a9bf575, 995da69, 5df8fb4, a4685a0, 8cec2ed, 6097dfb, 5b15ccd, 11b6711 are in history; acceptance greps (task 1 and task 2) pass at HEAD; molecule-node-vm run 46305432516 and lint run 46305430044 are green for 11b6711.
