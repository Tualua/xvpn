# Deferred items (phase 6)

## 06-01

- `lint` workflow, gitleaks step (`scripts/check.sh` check_secrets) is red on the pushed head 607f656:
  - `.planning/research/FEATURES.md:11` (rule generic-api-key) - already red on main before plan 06-01 (run on 1c20670).
  - `.planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-PATTERNS.md:323` (rule xvpn-secret-key) - an example line of a planning document.
  Both are planning-document false positives outside plan 06-01 files; fix with a gitleaks allowlist or by rewording the two lines.
