---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 08
subsystem: testing
tags: [samba, ldap, python-ldap, podman, spike, selinux]
status: complete

requires:
  - phase: 06-spayk-i-fiksatsiya-dizayna-geyt
    provides: plan 01 spike-v11 scenario, part.yml record-then-assert contract
provides:
  - xvpn_spike_ldap.py: python-ldap probes (wait-bind, seed, probe) with unit-tested pure functions
  - shared/samba-ad Containerfile + entrypoint: pinned Debian 13 Samba AD DC fixture (Phase 9 reuse candidate)
  - tasks/samba.yml: build/run DC, seed, LDAPS/filter/paging probes, timings
affects: [06-09, 06-10, 08, 09]

samba_outcome: samba-root-podman
ldap_outcome: ldap-appstream

actuals:
  tokens: 60000
  tasks: 3
  commits: 12
plan_head_before: f9c342c15496c127b8639235427ff02cd8c6512e
plan_head_after: 004b070a21daa87e301bc0daa0c9d3ab7e9880d0

key-files:
  created:
    - extensions/molecule/shared/files/xvpn_spike_ldap.py
    - tests/unit/test_spike_ldap.py
    - extensions/molecule/shared/samba-ad/Containerfile
    - extensions/molecule/shared/samba-ad/entrypoint.sh
    - extensions/molecule/spike-v11/tasks/samba.yml
  modified: []

key-decisions:
  - "Stop-point 2 (rootless provision failed) answered by the user: samba-root-podman, fixture only, no added capability"
  - "python3-ldap 3.4.7-1.el10 comes from AlmaLinux AppStream: ldap_outcome ldap-appstream, no client stop"
---

# Phase 6 Plan 08: Samba AD DC fixture and LDAP probes Summary

Samba 4.22.11 AD DC fixture (Debian 13 snapshot 20261123) answers LDAPS to python-ldap from AlmaLinux AppStream; it provisions only under root podman, the rootless run panicked in smbd.

## Outcome ids

- `samba_outcome: samba-root-podman` (user answer to the D-16 stop-point 2, given 2026-12-08/09 after the rootless failure of run 48154988754). Fixture-only deviation: root podman on the ephemeral Panel VM, no `--cap-add`, no `--privileged`, no `SecurityLabelDisable`; SELinux stays enforcing; roles/ and product units untouched (`grep -rlE 'AddCapability|cap-add' roles/` prints nothing). FINDINGS (plan 09) records it as a fixture-only deviation; plan 10 asks whether Phase 9 may reuse it.
- `ldap_outcome: ldap-appstream` (python3-ldap 3.4.7-1.el10 installed from AppStream on the Panel VM, `python3_ldap_available: true`, `samba_client_gate: passed`).

## Evidence

- Run 48154988754 (rootless, `samba_runtime: rootless`): `provision_rootless_ok: false`. smbd panic within 2-4 s ("INTERNAL ERROR: Security context active token stack underflow", preceded by "find_service() failed ... snum == -1"), 0 AVC. Tried vfs objects acl_xattr+xattr_tdb with posix:eadb, posix:eadb only, and `--use-ntvfs` (not available in Debian samba 4.22). Earlier rootless runs 48136109540..48152359220 were diagnostic iterations and are not kept as evidence.
- Run 48198729660 (root podman, `samba_runtime: root`): `provision_rootless_ok: true` (key name kept; it means the provision finished and LDAPS answered), provision 3 s, ready 0.0 s, build 22.7 s, bulk add 5.8 s (seed 6.3 s), image 280167507 bytes, 1212 entries created, 0 existing, 0 failed, `enabled_user_method: ldap`.
- Evidence files: `.planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/08-samba/` (`run.json` lists both runs, one samba.json per run-id subdirectory).

## Filter and probe results (run 48198729660)

| Check | Result |
|-------|--------|
| LDAPS bind with the DC CA | true |
| Foreign CA (Pebble root) refused | true |
| 1941 in-chain (`memberOf:1.2.840.113556.1.4.1941:=vpn-a`) exact {u-direct, u-nested} | **false** |
| 803 bitwise UAC (disabled) exact {u-disabled} | true |
| combined 1941 and not-803 exact | **false** (follows from 1941) |
| paging (size 500, 3 pages, 1209 unique GUIDs, accountExpires read on 1209 entries) | true |
| first page size at 1000 | 1000 |
| restricted OU 1941 (bug-15515 informational) | "returned 0", ACL applied |

The part ended `failed` at the assert task "assert LDAPS, the filters and the paging" because 1941 and combined are false. Per plan and user decision 2026-12-07 this is not a stop-point here: it is a D-17 item for the plan 10 batch. The filter was not changed to make it pass. The probe records only booleans, not the names the 1941 query returned, so whether the cause is Samba's `memberOf` in-chain behaviour or the seed (group nesting vpn-b in vpn-a) is undecided; plan 10 may need one diagnostic re-run recording the returned names.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Fixture and harness fixes before the stop-point**
- **Found during:** Task 1/2 (runs 48136109540..48152359220)
- **Fix:** samba.yml and entrypoint.sh adjusted (build TMPDIR, provision log capture, provision options); commits 4a6fc59, d2cad76, f036f0f, f08b123, 8f4eaa7, 40e91e9.

**2. [Rule 3 - Blocking] ansible-lint line-length in samba.yml**
- **Found during:** Task 3 local gate
- **Fix:** two long `notes` lines folded; no behaviour change. Commit 65a3cf7.

### Applied stop-point answer (Task 3)

- samba.yml: every podman task of the fixture runs as root (the `become spk-samba` and `XDG_RUNTIME_DIR` blocks removed), `samba_runtime` recorded as `root`; all hard asserts unchanged. The now-unused spk-samba user and directories remain in the part (harmless, fixture only). Commit 65a3cf7.

## Known Stubs

None.

## Threat Flags

None. T-06-14 (fixture privileges): the elevated runtime was applied only after the explicit user answer, limited to samba.yml on the throwaway VM.

## Self-Check: PASSED

Commits 4187953, 39efa25, 85fb93c, 077d70f, 65a3cf7, 004b070 exist; evidence run.json lists runs 48154988754 and 48198729660; latest samba.json has `samba_runtime == root`.
