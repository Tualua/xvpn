---
phase: 07-lan-dostup-po-squad-am-na-node
fixed_at: 2026-12-12T00:00:00Z
review_path: /workspaces/xvpn/.planning/phases/07-lan-dostup-po-squad-am-na-node/07-REVIEW.md
iteration: 1
findings_in_scope: 3
fixed: 3
skipped: 0
status: all_fixed
---

# Phase 07: Code Review Fix Report

**Fixed at:** 2026-12-12
**Source review:** 07-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 3
- Fixed: 3
- Skipped: 0

Verification ran in the main checkout (no worktree; edits and commits were made directly on `main`). `scripts/check.sh` exited 0 before each commit. Nothing was pushed.

## Fixed Issues

### WR-01: A squad name containing `#` passes declaration validation but breaks every run

**Files modified:** `plugins/module_utils/lan_rules.py`, `tests/unit/test_lan_rules.py`
**Commit:** bc35072
**Applied fix:** `squad_tag` now accepts only `[\w.\-]+` after whitespace collapse (unicode letters allowed) and raises `ValueError` otherwise. The role pre-flight (`declaration_problems`), `normalize_squads` and both modules share it. Added a unit test for `#`, `:`, `"` and `/`.

### WR-02: The pagination cursor is not URL-encoded

**Files modified:** `plugins/modules/remnawave_lan_squad_members.py`, `tests/unit/fake_panel.py`, `tests/unit/test_lan_squad_members.py`
**Commit:** 8177c28
**Applied fix:** The cursor is passed through `quote(cursor, safe="")`. The fake Panel gained `users_cursor_prefix` (an opaque cursor containing `+/=&#`) and rejects a mismatched cursor, and a new test paginates with it.

### WR-03: The squads-mode module does not validate that ports and CIDRs satisfy the same rules as the role pre-flight

**Files modified:** `plugins/modules/remnawave_config_profile.py`, `tests/unit/test_config_profile.py`
**Commit:** 8989790
**Applied fix:** In squads mode the module now runs `lan_rules.declaration_problems(lan_squads, required_block_cidrs, required_own_cidrs)` and fails on any problem (IPv6, public range, loopback, link-local, 0/8, own-only subnet). Added a test for rejected subnets. Two existing CR-01 tests (`domainStrategy`, `routeOnly`) passed `required_block_cidrs=[]`, which the new check now rejects earlier. They now use the default block list and still assert their original refusals.

Status: fixed: requires human verification (validation logic: confirm that rejecting squads when `required_block_cidrs` is empty is the intended contract for direct module users).

---

_Fixed: 2026-12-12_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
