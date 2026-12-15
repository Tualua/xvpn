---
phase: 08-yadro-sinhronizatsii-s-ad
plan: 02
subsystem: ad-sync
tags: [python, ldap, ldaps, paging, recursion, fake-ldap]
requires: [08-01]
provides:
  - "LdapDirectory: LDAPS source with strict paging, ranged member, base reads"
  - "collect(): client-side BFS group expansion, chains, fail-closed aborts"
  - "FakeConn/FakeControl/FakeLdapModule python-ldap shaped fakes"
affects: [08-03, 08-06, 08-07]
key-files:
  modified:
    - files/xvpn_ad_sync/directory.py
    - tests/unit/fake_ldap.py
  created:
    - tests/unit/test_ad_sync_directory.py
key-decisions:
  - "Group key in AdState.vpn/lan/chains is cfg group.key (normalized DN), not the squad name"
  - "Source returns None for NO_SUCH_OBJECT/INSUFFICIENT_ACCESS; collect turns None into an abort"
status: complete
commits: 2
plan_head_before: b9a3131d849b76d76d832b876e8c5d35214ccca6
plan_head_after: a90abc5eeb31092a7dd78d4111655575788d9311
actuals:
  tokens: 14000
  tasks: 3
  commits: 2
metrics:
  completed: 2026-12-15
---

# Phase 8 Plan 02: LDAP edge Summary

`LdapDirectory` reads AD/Samba over LDAPS (CA verified, TLS >= 1.2 when available) with strict paging and both `member` formats, and `collect` expands nested groups on the client with cycle protection and recorded chains; every incomplete read aborts before any write.

## Shape contract

- `read_users()` returns a dict keyed by the ORIGINAL DN text; `collect` re-indexes users by `normalize_dn`.
- Base searches (`read_group`, `read_entry`) send the original DN text to `search_ext`; only `FakeConn` compares by `normalize_dn`.
- `read_group`/`read_entry` return None for a missing or unreadable entry (NO_SUCH_OBJECT, INSUFFICIENT_ACCESS); `collect` turns that into a SyncAbort. Other LDAP errors abort inside the source.
- A source may expose `referrals` (count dropped by the bulk read); `collect` warns and appends the count to the empty-VPN-group abort.
- AdState group keys are `cfg.vpn_groups[i].key` (normalized DN).

## Phase 9 hard gate (A1)

The first Phase 9 e2e against a real Samba DC must prove that every paged-search response, including the final empty-cookie page, carries exactly one paged-results control, BEFORE any `apply: true` timer is enabled. Until proven, strict paging may abort every run (fail-closed, nothing is written). Threat T-08-42.

## Verification

`test_ad_sync_*.py`: 76 tests OK (31 in the new directory file, including the 08-01 tracer with the full collect), without python-ldap installed.

## Deviations from Plan

**1. [Process] Two commits instead of three.** `directory.py` was written in full in one pass, so task 1 to 3 code is in one feat commit and all tests in one test commit.

**2. [Rule 1 - test data] Group key.** Plan tests implied the squad name as key; the existing 08-01 contract uses the normalized group DN, so the tests assert that.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- directory.py, fake_ldap.py, test_ad_sync_directory.py exist; commits in HEAD history (2 since base).
