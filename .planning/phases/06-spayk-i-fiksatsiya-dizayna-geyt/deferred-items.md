# Deferred items (phase 6)

## 06-01

- `lint` workflow, gitleaks step (`scripts/check.sh` check_secrets) is red on the pushed head 607f656:
  - `.planning/research/FEATURES.md:11` (rule generic-api-key) - already red on main before plan 06-01 (run on 1c20670).
  - `.planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-PATTERNS.md:323` (rule xvpn-secret-key) - an example line of a planning document.
  Both are planning-document false positives outside plan 06-01 files; fix with a gitleaks allowlist or by rewording the two lines.

## 06-04

- `tests.unit.test_config_profile.ConfigProfileTest.test_override_keys_discarded_on_create` is flaky: it asserts that the literal `ab12` is absent from a request blob that holds a random hex Reality key, so it fails by chance (seen in one local `scripts/check.sh` run, passes on rerun). Outside plan 06-04 files; fix by asserting on a sentinel value instead of a hex substring.
