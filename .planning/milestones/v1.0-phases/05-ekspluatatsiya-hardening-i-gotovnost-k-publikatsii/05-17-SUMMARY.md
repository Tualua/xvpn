---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 17
subsystem: docs
tags: [docs, readme, quickstart, link-gate, operations-guides]
requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: example inventory (05-15), docs/variables.md (05-16), backup/rollback/hardening/notify behaviour (05-02..05-14)
provides:
  - scripts/check_docs_links.py wired into check.sh
  - short English README with Quickstart
  - docs/en guides (quickstart, panel, node, lan-access, backup-restore-upgrade, hardening-alerts, troubleshooting, development)
affects: [05-18]
status: complete
requirements-completed: []  # DOC-01 closes with 05-18 (Russian guides)
actuals:
  tokens: 40000
  tasks: 2
  commits: 4
plan_head_before: d55baa8
plan_head_after: 67afacd
commits: 4
key-files:
  created:
    - scripts/check_docs_links.py
    - docs/en/quickstart.md
    - docs/en/panel.md
    - docs/en/node.md
    - docs/en/lan-access.md
    - docs/en/backup-restore-upgrade.md
    - docs/en/hardening-alerts.md
    - docs/en/troubleshooting.md
    - docs/en/development.md
  modified:
    - README.md
    - scripts/check.sh
key-decisions:
  - "Development and testing notes of the old README moved to docs/en/development.md (not in the plan file list) so no CI/test warning is lost"
  - "Own-address and upgrade-note sections live in lan-access.md; node.md links to them"
---

# Phase 5 Plan 17: English README and guides Summary

A 52-line English README with a working Quickstart, a relative-link gate in check.sh, and eight English guides that keep every operator warning of the old 286-line README and add the backup/restore/update/rollback, hardening/alerts and troubleshooting guides.

## Accomplishments

- `scripts/check_docs_links.py` checks every relative link of README.md and docs/**/*.md (anchors stripped, code fences skipped); wired into `scripts/check.sh` ("docs links: OK").
- README: what the collection does, requirements (ansible-core 2.21/2.22, registry-qualified pinned image refs), Quickstart, guide table.
- Old README content redistributed verbatim to panel.md, node.md, lan-access.md (CGNAT, IPv4 only in v1, DNS without fallback, decommission, re-key, check mode, residuals preserved).
- backup-restore-upgrade.md: archive format and sensitivity, restore (same host, new host via `xvpn_backup_restore_src`, confirm flag), update by tag with the pre-update dump and the image-ref rule (`docker.io/library/postgres:18.4`), `remnawave-db.service is not running` recovery, `.deployed` age baseline, `image-tags.yml` as rollback preview, rollback with data loss and inventory reminder, manual Postgres major procedure.
- hardening-alerts.md: SSH key-session guard (only escape `xvpn_hardening_ssh_enabled: false`), fail2ban ignoreip and multi-zone caveat, security-only dnf-automatic, "not managed" manual removal, ntfy / Slack / Telegram webhook examples.
- troubleshooting.md: SELinux (never permissive, ausearch), ACME, node registration, Panel start failure, backups, lockout recovery.

## Task Commits

1. Task 1 (tracer): `2f0a578` - link gate, short README, quickstart; CI lint success
2. Task 2: `b3c10b9` (Panel/node/LAN guides), `c763457` (operations guides), `67afacd` (README and quickstart links)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing content] docs/en/development.md added**
- **Found during:** Task 1
- **Issue:** the README Development/Testing/CI notes had no destination among the planned guides and would have been lost.
- **Fix:** moved into docs/en/development.md and linked from README.
- **Commit:** 2f0a578

**2. Task 2 committed in three commits** (panel/node/lan, operations guides, README+quickstart links) instead of one per guide; the final tree passes check.sh.

CI note: the molecule-container run of c90e1fc (05-16) was `cancelled` (superseded by later pushes), not failed; lint, gate and selfsteal of that commit were green.

## Known Stubs

None.

## Self-Check: PASSED

- docs/en/*.md (8 files), scripts/check_docs_links.py, README.md present; commits 2f0a578, b3c10b9, c763457, 67afacd on main; check.sh OK locally; lint (Task 1) and gate (HEAD) green.
