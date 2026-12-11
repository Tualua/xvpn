---
phase: 07-lan-dostup-po-squad-am-na-node
reviewed: 2026-12-11T00:00:00Z
depth: standard
files_reviewed: 57
files_reviewed_list:
  - plugins/module_utils/lan_rules.py
  - plugins/modules/remnawave_lan_squad_members.py
  - plugins/modules/remnawave_config_profile.py
  - plugins/filter/node_lan_squads.py
  - plugins/filter/node_lan.py
  - roles/node/tasks/lan_squads.yml
  - roles/node/tasks/main.yml
  - roles/node/tasks/register.yml
  - roles/node/tasks/lan.yml
  - roles/node/defaults/main.yml
  - roles/node/meta/argument_specs.yml
  - roles/node/templates/config-profile.json.j2
  - playbooks/node.yml
  - meta/runtime.yml
  - scripts/check_no_log.py
  - .github/workflows/molecule-squads-vm.yml
  - "(remaining 41 test/harness/docs files from rf2.txt skimmed, no findings)"
findings:
  critical: 0
  warning: 3
  info: 3
  total: 6
  necessity: 1
status: issues_found
---

# Phase 7: Code Review Report

**Reviewed:** 2026-12-11
**Depth:** standard
**Files Reviewed:** 57 (product code read in full; test and harness files skimmed)

## Summary

I traced the LAN access-control path. The own BLOCK comes first in the template, in `finalRules` of every squad outbound, and in the module's enforce step. Squad rules sit between the own BLOCK and the blocked-CIDR BLOCK. An empty squad becomes the sentinel and never `[]`. `invariant_problems` rejects empty, mixed and unsorted user lists. A squad missing from the member map falls back to the sentinel, so it fails closed. Usernames reach only the 0600 report file, and every task that touches the report has `no_log`. I found no fail-open path and no critical issue. The warnings below are robustness defects: one in input validation, one in the Panel API client, and one in the unit-test coverage claim.

## Warnings

### WR-01: A squad name containing `#` passes declaration validation but breaks every run

**File:** `plugins/module_utils/lan_rules.py:32-36, 160, 191-194, 293-353`
**Issue:** `squad_tag` only collapses whitespace, and `declaration_problems` does not restrict the characters of the tag. The second and later port groups get the ruleTag suffix `#k`, and `rule_tag_squad` recovers the squad with `split("#", 1)[0]`. For a squad named `a#b`, the ruleTag is `xvpn-lan:a#b` and the outbound is `DIRECT-a#b`. `rule_tag_squad` returns `a`, so `invariant_problems` reports "points to DIRECT-a#b, not DIRECT-a" and the module fails on every run. `apply_user_lists` also looks up the wrong key, so the user list falls back to the sentinel. A squad `a` with two port groups (`xvpn-lan:a#2`) can collide with a squad literally named `a#2`. This fails closed, but the role's pre-flight assert (`node_lan_squads_errors`) accepts the input. The failure shows up only mid-run, in the module, after earlier host changes.
**Fix:** Reject names whose tag does not match a safe pattern in `declaration_problems`, and in `normalize_squads` and `squad_tag`:
```python
if not re.fullmatch(r"[A-Za-z0-9_.\-]+", tag):
    raise ValueError("squad name %r may contain only letters, digits, '_', '.', '-' and whitespace" % (name,))
```
Add a unit test for a name with `#`, `:` or a quote.

### WR-02: The pagination cursor is not URL-encoded

**File:** `plugins/modules/remnawave_lan_squad_members.py:124-126`
**Issue:** `path += "&%s=%s" % (USERS_STREAM_CURSOR_PARAM, cursor)` appends the Panel's opaque `nextCursor` raw. If the cursor holds `+`, `/`, `=`, `&` or `#` (base64 and similar encodings do), the server decodes a different cursor or the query is cut off. Possible results are a "repeated cursor" failure, or a silently skipped or duplicated page. A skipped page means missing members get the sentinel and lose LAN access. A malformed cursor (for example one with `&`) also lets the Panel response inject extra query parameters.
**Fix:**
```python
from ansible.module_utils.six.moves.urllib.parse import quote
path += "&%s=%s" % (USERS_STREAM_CURSOR_PARAM, quote(cursor, safe=""))
```

### WR-03: The squads-mode module does not validate that ports and CIDRs satisfy the same rules as the role pre-flight

**File:** `plugins/module_utils/lan_rules.py:106-134`, `plugins/modules/remnawave_config_profile.py:864-877`, `plugins/modules/remnawave_lan_squad_members.py:160-163`
**Issue:** `normalize_squads` is the only validation the two modules run. It accepts IPv6 networks, public ranges and 127/8, 169.254/16 (cloud metadata) and 0/8. Those checks exist only in `declaration_problems`, which only the role's assert calls. Both modules are public collection API (`runtime.yml` action group). A direct user of `remnawave_config_profile` with `lan_squads` can therefore open a metadata or public range to squad members, and the module-level enforce only compares against the same declaration. The 127/8 and own-range cases are saved by the own BLOCK. The 169.254 and public-range cases are only blocked by the later blocked-CIDR rule, which is behind the squad rules. That makes this a real bypass of the "inside xvpn_node_blocked_cidrs" invariant for direct users.
**Fix:** In `enforce_lan_squads`, run `lan_rules.declaration_problems(raw_map, required_block_cidrs, own)` and fail on any problem, or at least check that every squad CIDR is IPv4 and inside `required_block_cidrs` and outside the `_NO_LAN_V4` ranges.

## Info

### IN-01: The squad-membership read warns spuriously on the first run (node squad not yet created)

**File:** `plugins/modules/remnawave_lan_squad_members.py:174, 209-214`
**Issue:** `node_squad_uuids` silently skips `xvpn_node_squads` entries missing from the Panel. The role creates a missing non-default squad later, in `register.yml`, so on a first run every LAN member counts as having "no access to node X". A typo in `xvpn_node_squads` is never reported either.
**Fix:** Emit a distinct warning for node squads that do not exist yet, and skip the "no access" warning for those.

### IN-02: The two-LAN-modes refusal is implemented three times

**File:** `roles/node/tasks/main.yml:16-23`, `roles/node/tasks/lan_squads.yml:20-26`, `plugins/modules/remnawave_config_profile.py:864-869`
**Category:** necessity
**Issue:** The same mutual-exclusion rule is asserted in `main.yml`, in `lan_squads.yml` (included by `lan.yml` from `main.yml` and `register.yml`) and in the module. The module copy is justified because it is public API, and `register.yml` can be called directly through `tasks_from`. The `main.yml` copy is a second pass over a state `lan.yml` rejects a few tasks later in the same run, with the same message. The evidence is that `main.yml` includes `lan.yml` unconditionally for `xvpn_node_state == 'present'` (line 137) and that include runs the `lan_squads.yml` assert.
**Fix:** Keep the early `main.yml` check only if the goal is failing before any other validation; otherwise drop one copy and document the choice.

### IN-03: Smaller code-quality items in the new library

**File:** `plugins/modules/remnawave_lan_squad_members.py:141`, `plugins/module_utils/lan_rules.py:297`
**Issue:** `nxt == cursor` is redundant, because `cursor` is always added to `seen_cursors`, except on the first loop where it is `None`. `declaration_problems` builds `blocked_nets` with `ip_network(..., strict=False)` outside the per-entry try. A malformed `xvpn_node_blocked_cidrs` raises an uncaught `ValueError`, which `node_lan_squads_errors` catches only by wrapping the whole call into one generic message. Pass them through `_parse_net`-style handling to name the bad entry.
**Fix:** Drop the redundant clause, and validate the `blocked` entries individually.

---

_Reviewed: 2026-12-11_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
