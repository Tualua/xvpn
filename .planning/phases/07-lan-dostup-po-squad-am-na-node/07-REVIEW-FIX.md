---
phase: 07-lan-dostup-po-squad-am-na-node
fixed_at: 2026-12-12T00:00:00Z
review_path: /workspaces/xvpn/.planning/phases/07-lan-dostup-po-squad-am-na-node/07-REVIEW.md
iteration: 1
findings_in_scope: 4
fixed: 4
skipped: 0
status: all_fixed
---

# Phase 7: Code Review Fix Report

**Fixed at:** 2026-12-12
**Source review:** /workspaces/xvpn/.planning/phases/07-lan-dostup-po-squad-am-na-node/07-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 4
- Fixed: 4
- Skipped: 0

**Verification:** `scripts/check.sh` ran in the main checkout (no worktree: its gates need the repo environment) and exited 0 (full unit suite included). The IN-02 change was checked on its own before its commit. The IN-01, IN-03 and IN-04 changes were checked together in one run, then committed separately by file.

## Fixed Issues

### IN-01: The squad-membership read warns spuriously on the first run (node squad not yet created)

**Files modified:** `plugins/modules/remnawave_lan_squad_members.py`, `tests/unit/test_lan_squad_members.py`
**Commit:** 2fca47e
**Applied fix:** Node squads from `xvpn_node_squads` that are missing in the Panel now produce a distinct warning ("does not exist in the Panel yet ... check the name for a typo"). The misleading "no access to node X" warning is suppressed while any node squad is absent. Added `test_warning_node_squad_not_created_yet`.

### IN-02: The two-LAN-modes refusal is implemented three times

**Files modified:** `roles/node/tasks/main.yml`
**Commit:** 01902e4
**Applied fix:** Removed the `Node | refuse two LAN modes` assert from `main.yml` (necessity finding). `lan.yml` runs on every present run and includes `lan_squads.yml` whenever the flag is on, and that file asserts the same condition with the same message. The playbook's first play reaches the check through `tasks_from: lan`. The module copy stays as public API. No host change happens between the removed assert and `lan.yml`, so the refusal is not weakened. Status: fixed, requires human verification (code removal).

### IN-03: Smaller code-quality items in the new library

**Files modified:** `plugins/module_utils/lan_rules.py`, `tests/unit/test_lan_rules.py`, `plugins/modules/remnawave_lan_squad_members.py`
**Commit:** 79ad160 (lan_rules), 2fca47e (the `nxt == cursor` removal, included in the IN-01 commit because both touch the same file)
**Applied fix:** `declaration_problems` now validates `blocked` entries one by one and returns a problem that names the malformed entry in `xvpn_node_blocked_cidrs`. The redundant `nxt == cursor` clause is gone. Added `test_malformed_blocked_entry_is_named`.

### IN-04: Squads mode in the module needs a non-empty `required_block_cidrs` and reports a misleading error otherwise

**Files modified:** `plugins/modules/remnawave_config_profile.py`, `tests/unit/test_config_profile.py`
**Commit:** fd82728
**Applied fix:** In squads mode, an empty `required_block_cidrs` or `required_own_cidrs` is refused up front with an explicit message, before `declaration_problems`. Fail-closed behaviour is kept. The `lan_squads` option doc now states the requirement. Added two tests: empty block list, and both lists empty. Both assert the old misleading message is gone.

---

_Fixed: 2026-12-12_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
