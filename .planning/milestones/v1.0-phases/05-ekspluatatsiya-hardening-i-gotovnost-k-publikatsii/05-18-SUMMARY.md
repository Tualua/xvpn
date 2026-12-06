---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 18
subsystem: docs
tags: [docs, russian, quickstart, backup, lan, troubleshooting]
requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: English guides and link gate (05-17)
provides:
  - docs/ru quickstart, backup-restore-upgrade, lan-access, troubleshooting
  - EN<->RU cross-links and a Russian section in README
affects: []
status: complete
requirements-completed: [DOC-01]
actuals:
  tokens: 17000
  tasks: 2
  commits: 2
plan_head_before: d750500
plan_head_after: 60286ab
commits: 2
key-files:
  created:
    - docs/ru/quickstart.md
    - docs/ru/backup-restore-upgrade.md
    - docs/ru/lan-access.md
    - docs/ru/troubleshooting.md
  modified:
    - docs/en/quickstart.md
    - docs/en/backup-restore-upgrade.md
    - docs/en/lan-access.md
    - docs/en/troubleshooting.md
    - README.md
key-decisions:
  - "RU guides keep commands, paths and variable names in English and carry the same safety statements as EN"
  - "Each RU guide has a link to its EN pair and one 'Синхронизировано с EN: 2026-12-03' freshness line"
duration: 15min
completed: 2026-12-03
---

# Phase 5 Plan 18: Russian guides Summary

Four Russian operator guides (quickstart, backup/restore/upgrade/rollback, LAN access, troubleshooting) cross-linked with their EN pairs and the README.

## Tasks

1. Tracer: `docs/ru/quickstart.md`, EN back-link, README Russian section (82ca2e2).
2. RU backup-restore-upgrade (sensitivity warning, restore.yml, rollback.yml, image-tags.yml, registry-host rule with `docker.io/library/postgres:18.4`, db-stopped failure and recovery), RU lan-access (CGNAT, own-address block, IPv4 only), RU troubleshooting (ausearch, never permissive, ACME, registration, SSH recovery); EN guides link to RU (60286ab).

## Verification

- `bash scripts/check.sh` exit 0 (link gate included); all acceptance greps pass (one freshness line per RU file, README has 4 `docs/ru/` links).
- Pushed to origin/main; `git diff origin/main -- docs README.md` is empty. Markdown-only change, lint CI is path-filtered, so no CI run was required.

## Deviations from Plan

None. Minor note: the tracer commit's README links to RU guides that land in the second commit (both pushed together, so origin never exposed a broken state).

## Known Stubs

None.

## Self-Check: PASSED
