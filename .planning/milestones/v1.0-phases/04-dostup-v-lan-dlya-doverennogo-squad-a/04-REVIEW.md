---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
reviewed: 2026-11-30T16:00:00Z
depth: standard
files_reviewed: 10
files_reviewed_list:
  - README.md
  - plugins/module_utils/remnawave.py
  - plugins/modules/remnawave_config_profile.py
  - plugins/modules/remnawave_node.py
  - roles/node/defaults/main.yml
  - roles/node/meta/argument_specs.yml
  - roles/node/tasks/main.yml
  - roles/node/vars/main.yml
  - tests/unit/test_client.py
  - tests/unit/test_node.py
findings:
  critical: 0
  warning: 0
  info: 0
  total: 0
  necessity: 0
status: clean
---

# Phase 4: Code Review Report (incremental, fixes 2614c68, 023be9a, c9d107c, e9e5228)

**Reviewed:** 2026-11-30T16:00:00Z
**Depth:** standard
**Files Reviewed:** 10
**Status:** clean

## Summary

Reviewed the diff `cebf8d1..HEAD` of the four fix commits.

- **WR-06** (`mark_apply_pending`): `os.makedirs(..., exist_ok=True)` removes the isdir/makedirs window. The new symlink and not-a-directory check runs before `mkstemp`. The tests are not vacuous. The race test creates the directory inside the patched `makedirs`, which raised `FileExistsError` before the fix. The 16-thread barrier test, the symlink test (which asserts nothing is written to the target) and the file-in-place test all exercise real failure paths.
- **WR-07** (`remnawave_node`): `completes = pending and (check_mode or wait_connected)`. Without `wait_connected` outside check mode the marker stays and `changed` is false, with no restart and no write. Check mode reports `changed` and keeps the marker. With `wait_connected`, the marker is cleared only after `wait_applied` succeeds. The guarantees hold: the marker is created before any Panel write (`_mark`), it is cleared only after a confirmed re-sync, nothing is written in check mode, and a run with no marker and no change stays at `changed=0`. The new test covers both runs without `wait_connected` plus check mode.
- **IN-07**: the role passes the same `xvpn_node_apply_pending_file` to `remnawave_config_profile` (`register.yml:38`), `remnawave_node` (`register.yml:67`) and the decommission node call (`decommission.yml:26`). All three therefore derive the same file name, keyed by `xvpn_node_name` through sha256. The folded `>-` scalar adds no stray whitespace. The name stays within the length limit: `node-` + at most 64 + `-` + 64 hex + `.pending`. It contains only `[A-Za-z0-9_-]`, which the `xvpn_node_tag_sanitized` regex guarantees.
- **IN-08**: the assert rejects an empty value, a relative path, `/` and `.`/`..` components. It runs when `xvpn_node_register` is true, and decommission requires that value, so no path reaches the marker with an unvalidated directory. The `regex_replace('/+$','')` normalisation in the assert and in the var is consistent.

No defects found. A marker left by a pre-IN-07 role run (`<tag>.pending`) is not migrated to the new name. This is not reported as a finding because the format is unreleased and a stale marker only costs one extra re-sync.

---

_Reviewed: 2026-11-30T16:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
