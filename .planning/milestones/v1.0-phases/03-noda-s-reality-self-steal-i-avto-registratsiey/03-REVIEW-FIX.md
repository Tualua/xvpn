---
phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
fixed_at: 2026-11-29T01:45:00Z
review_path: /workspaces/xvpn/.planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 3: Code Review Fix Report

**Fixed at:** 2026-11-29
**Source review:** 03-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 5 (CR-01, WR-01, WR-02, WR-03, WR-04)
- Fixed: 5
- Skipped: 0

Work was done in the main checkout on `main` (as the task instructions specified), not in a separate worktree. No recovery sentinel was created.

## Fixed Issues

### CR-01: The private-destination BLOCK rule is bypassable through domain destinations

**Status:** fixed: requires human verification (logic change)
**Files modified:** `roles/node/templates/config-profile.json.j2`, `plugins/modules/remnawave_config_profile.py`, `extensions/molecule/shared/templates/test-sink-override.json.j2`, `extensions/molecule/node-vm/side_effect.yml`, `extensions/molecule/shared/verify_client.yml`, `scripts/selfsteal/run.sh`, `tests/unit/test_config_profile.py`
**Commit:** bd7994a
**Applied fix:**
- The profile now sets `routing.domainStrategy: IPIfNonMatch` and `sniffing.routeOnly: true`. The first makes the IP rule see domains after resolution. The second stops a sniffed domain from replacing an IP destination.
- `enforce_declared` now fails when `required_block_cidrs` is set and `domainStrategy` is not `IPIfNonMatch` or `IPOnDemand`. It also fails when a managed inbound has sniffing enabled without `routeOnly`. Four unit tests cover this.
- The test sink override and the foreign-key override in `side_effect.yml` were updated to keep the same shape.
- Regression cases:
  - The selfsteal gate has new `client-private-domain` (`localhost:18091`) and `client-private-mapped` (`[::ffff:127.0.0.1]:18091`) cases. Each asserts that the forbidden sink did not answer and that the Xray log written after the request contains `-> BLOCK`. This does not rely on the sink override's freedom `finalRules`, which is the 03-SECURITY.md note 1 concern.
  - The node-vm client check has a new `client-private-domain` case (`http://localhost:22/`).
- Not done: a `finalRules` block on the production freedom outbound, which would defend against DNS rebinding between routing resolution and dial. The reviewer listed it as optional. See IN-01.

### WR-01: `--check` on a fresh node fails with "malformed SECRET_KEY"

**Files modified:** `roles/node/tasks/secret.yml`
**Commit:** 74cca13
**Applied fix:** Added `not ansible_check_mode` to the `when:` of the format-check `set_fact` and the malformed-key `fail`. Check mode never gets a key from the Panel, so the payload cannot be judged there. There is no dedicated fresh-node check-mode test. The existing nested check run in the VM tier covers a node that already has `node.env`.

### WR-02: remnawave_node checks address uniqueness only on create (audit item 2, confirmed)

**Files modified:** `plugins/modules/remnawave_node.py`, `tests/unit/test_node.py`
**Commit:** e253a42
**Applied fix:** The collision loop now runs on create and whenever an existing node's address would change. It skips the node itself and runs before the check-mode exit. The new unit test `test_address_change_to_another_nodes_address_fails_before_patch` covers apply and check mode and asserts that no write is sent.

### WR-03: Reality `shortIds` are not redacted in `--diff` (audit item 1, confirmed)

**Files modified:** `plugins/module_utils/remnawave.py`, `plugins/modules/remnawave_config_profile.py` (docs note), `tests/unit/test_client.py`, `tests/unit/test_config_profile.py`
**Commit:** ef7a916
**Applied fix:** `_SENSITIVE_KEY` now includes `short_?ids?`. The unit tests assert that `shortIds` and `shortId` are redacted and that no shortId value appears in the module diff. The check-mode test now expects `"shortIds": "<redacted>"` instead of the `<generated on apply>` placeholder. The placeholder text is no longer visible in the diff for `shortIds`, which is a small loss of diff detail. The module documentation note was adjusted to match.

### WR-04: Stale node-API firewall rules are never removed

**Status:** fixed: requires human verification (logic change)
**Files modified:** `roles/node/tasks/firewall.yml`, `extensions/molecule/node/verify.yml`
**Commit:** 23e71c4
**Applied fix:** After adding the rules, the role lists the permanent rich rules (offline or online). It selects only rules in its exact shape (`rule family="ipv4" source address="..." port port="<api port>" protocol="tcp" accept`) whose source is not in `xvpn_node_panel_sources_resolved`, and disables them. The comparison ignores a `/32` suffix, so a normalised listing cannot remove the rule just added. Operator rules, including ones on other ports, never match. The container verify case adds a stale `192.0.2.99:2222` rule and an operator `198.51.100.7:2223` rule. It then runs the firewall tasks with `192.0.2.10` and asserts that the stale rule is gone and the other two remain. It removes its operator rule afterwards.

## Verification

Local verification ran in the main checkout. `bash scripts/check.sh` passed (unit tests, lint helpers, syntax-check, build). CI ran on HEAD `23e71c4` and all four workflows passed:

| Workflow | Run id | Result |
|----------|--------|--------|
| lint | 46208445981 | success |
| selfsteal | 46208446021 | success (`ok client-private-domain`, `ok client-private-mapped`, `ok client-private-blocked`) |
| molecule-container | 46208445999 | success |
| molecule-node-vm (dispatch) | 46209890668 | success (`client-private-domain` ok) |

The VM run's log shows `client-private-node`, `-lan`, `-mapped` and `-domain` all ok. I did not run a fix-reverted control to confirm that the new domain case fails without the CR-01 change.

## Notes for the orchestrator

- Fix commits on `main`: bd7994a, 74cca13, e253a42, ef7a916, 23e71c4.
- IN-01 to IN-03 were out of scope for `critical_warning` and remain open in REVIEW.md.
- 03-SECURITY.md T-03-25 note 1 (mapped-address follow-up) is now covered by the gate case `client-private-mapped`, and the two unregistered observations (shortIds redaction, address collision on update) are fixed as WR-03 and WR-02.

---

_Fixed: 2026-11-29_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
