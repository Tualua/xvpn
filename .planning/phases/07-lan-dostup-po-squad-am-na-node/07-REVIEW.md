---
phase: 07-lan-dostup-po-squad-am-na-node
reviewed: 2026-12-12T00:00:00Z
depth: standard
files_reviewed: 7
files_reviewed_list:
  - plugins/module_utils/lan_rules.py
  - plugins/modules/remnawave_config_profile.py
  - plugins/modules/remnawave_lan_squad_members.py
  - tests/unit/fake_panel.py
  - tests/unit/test_config_profile.py
  - tests/unit/test_lan_rules.py
  - tests/unit/test_lan_squad_members.py
findings:
  critical: 0
  warning: 0
  info: 4
  total: 4
  necessity: 1
status: issues_found
---

# Phase 7: Code Review Report

**Reviewed:** 2026-12-12
**Depth:** standard
**Files Reviewed:** 7 (incremental re-review after fix commits bc35072, 8177c28, 8989790)

## Summary

I verified the three warning fixes against the current source.

- **WR-01 (fixed, complete).** `squad_tag` now rejects any tag outside `[\w.\-]+` after whitespace collapse (`lan_rules.py:32-40`). `normalize_squads`, `declaration_problems` and `apply_user_lists` all go through `squad_tag`, so `#`, `:`, quotes and `/` are refused everywhere. The module catches the `ValueError`. `test_lan_rules.py:141` covers `a#b`, `a:b`, `a"b` and `a/b`.
- **WR-02 (fixed, complete).** The cursor is passed through `quote(cursor, safe="")` (`remnawave_lan_squad_members.py:127`). `test_pagination_cursor_is_url_encoded` uses the cursor `a+b/=&#`.
- **WR-03 (fixed).** `remnawave_config_profile.py:870-879` runs `declaration_problems` before `normalize_squads`. IPv6, public ranges, loopback, link-local and 0/8 are refused for direct module users. `test_config_profile.py:1013` covers them. I found no fail-open path and no regression, only the small gap in IN-04.

The earlier info items IN-01 to IN-03 still hold and are carried forward.

## Info

### IN-01: The squad-membership read warns spuriously on the first run (node squad not yet created)

**File:** `plugins/modules/remnawave_lan_squad_members.py:175, 210-215`
**Issue:** `node_squad_uuids` silently skips `xvpn_node_squads` entries missing from the Panel. The role creates a missing non-default squad later, in `register.yml`, so on a first run every LAN member counts as having "no access to node X". A typo in `xvpn_node_squads` is never reported either.
**Fix:** Emit a distinct warning for node squads that do not exist yet, and skip the "no access" warning for those.

### IN-02: The two-LAN-modes refusal is implemented three times

**File:** `roles/node/tasks/main.yml:16-23`, `roles/node/tasks/lan_squads.yml:20-26`, `plugins/modules/remnawave_config_profile.py:864-869`
**Category:** necessity
**Issue:** The same mutual-exclusion rule is asserted in `main.yml`, in `lan_squads.yml` and in the module. `main.yml` includes `lan.yml` unconditionally for `xvpn_node_state == 'present'` (line 137). `lan.yml:32-33` includes `lan_squads.yml` whenever the flag is on, and that file repeats the assert. The `main.yml` copy is therefore a second pass over a state `lan.yml` rejects a few tasks later in the same run, with the same message. The module copy is justified because the module is public API.
**Fix:** Keep the early `main.yml` check only if the goal is failing before any other validation. Otherwise drop one copy and document the choice.

### IN-03: Smaller code-quality items in the new library

**File:** `plugins/modules/remnawave_lan_squad_members.py:142`, `plugins/module_utils/lan_rules.py:301`
**Issue:** `nxt == cursor` is redundant, because every `cursor` is already in `seen_cursors` (the first loop has `None`, and `nxt` is a `str`). `declaration_problems` builds `blocked_nets` with `ip_network(..., strict=False)` outside any per-entry try. A malformed `xvpn_node_blocked_cidrs` entry raises a `ValueError` that names no entry. Callers now catch it and report the generic message.
**Fix:** Drop the redundant clause. Validate the `blocked` entries one by one and name the bad one.

### IN-04: Squads mode in the module needs a non-empty `required_block_cidrs` and reports a misleading error otherwise

**File:** `plugins/modules/remnawave_config_profile.py:870-879, 888-892`, `plugins/module_utils/lan_rules.py:301, 338-343`
**Issue:** The WR-03 fix feeds `required_block_cidrs` into `declaration_problems`. When it is empty, `blocked_nets` is empty and every squad CIDR fails with "not inside a private or reserved range of xvpn_node_blocked_cidrs". `enforce_lan_squads` still treats `required_cidrs` as optional (`if required_cidrs and ...`, line 659), and the option docs do not say it is mandatory in squads mode. A direct user gets a misleading message. Likewise the check runs before the "needs required_own_cidrs" check at line 888, so with both options empty the user sees the CIDR error first. It fails closed, so this is not a security issue.
**Fix:** Add an explicit early check, "lan_squads needs required_block_cidrs and required_own_cidrs", before calling `declaration_problems`. Document it under O(lan_squads).

---

_Reviewed: 2026-12-12_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
