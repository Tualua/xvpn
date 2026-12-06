---
phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
reviewed: 2026-11-29T00:00:00Z
depth: standard
files_reviewed: 78
files_reviewed_list:
  - .github/workflows/molecule-container.yml
  - .github/workflows/molecule-node-vm.yml
  - .github/workflows/selfsteal.yml
  - README.md
  - extensions/molecule/container/verify.yml
  - extensions/molecule/node-vm/converge.yml
  - extensions/molecule/node-vm/molecule.yml
  - extensions/molecule/node-vm/prepare.yml
  - extensions/molecule/node-vm/side_effect.yml
  - extensions/molecule/node-vm/vars/node-vm.yml
  - extensions/molecule/node-vm/verify.yml
  - extensions/molecule/node/converge.yml
  - extensions/molecule/node/molecule.yml
  - extensions/molecule/node/prepare.yml
  - extensions/molecule/node/verify.yml
  - extensions/molecule/shared/node_decoy_each.yml
  - extensions/molecule/shared/node_decoy_variant.yml
  - extensions/molecule/shared/node_fw_zone.yml
  - extensions/molecule/shared/node_host_read.yml
  - extensions/molecule/shared/node_nested_run.yml
  - extensions/molecule/shared/node_panel_read.yml
  - extensions/molecule/shared/node_registration_read.yml
  - extensions/molecule/shared/node_rekey_run.yml
  - extensions/molecule/shared/node_state.yml
  - extensions/molecule/shared/templates/test-sink-override.json.j2
  - extensions/molecule/shared/verify_client.yml
  - extensions/molecule/shared/verify_common.yml
  - extensions/molecule/shared/verify_node.yml
  - extensions/molecule/shared/verify_node_panel.yml
  - extensions/molecule/shared/verify_selfsteal.yml
  - extensions/molecule/vm/tasks/pebble.yml
  - meta/runtime.yml
  - playbooks/node.yml
  - playbooks/site.yml
  - plugins/doc_fragments/remnawave.py
  - plugins/module_utils/remnawave.py
  - plugins/modules/remnawave_config_profile.py
  - plugins/modules/remnawave_host.py
  - plugins/modules/remnawave_internal_squad.py
  - plugins/modules/remnawave_node.py
  - plugins/modules/remnawave_node_secret.py
  - roles/edge/defaults/main.yml
  - roles/edge/meta/argument_specs.yml
  - roles/edge/tasks/decoy.yml
  - roles/edge/tasks/main.yml
  - roles/edge/templates/decoy-nginx.conf.j2
  - roles/edge/vars/main.yml
  - roles/node/defaults/main.yml
  - roles/node/meta/argument_specs.yml
  - roles/node/meta/main.yml
  - roles/node/tasks/decommission.yml
  - roles/node/tasks/firewall.yml
  - roles/node/tasks/gate.yml
  - roles/node/tasks/main.yml
  - roles/node/tasks/present.yml
  - roles/node/tasks/register.yml
  - roles/node/tasks/secret.yml
  - roles/node/tasks/service.yml
  - roles/node/templates/config-profile.json.j2
  - roles/node/templates/node-runtime.env.j2
  - roles/node/templates/node-selfsteal.yml.j2
  - roles/node/templates/node.env.j2
  - roles/node/templates/remnanode.container.j2
  - roles/node/vars/main.yml
  - roles/podman_rootless/tasks/restart_stale.yml
  - scripts/check.sh
  - scripts/check_no_log.py
  - scripts/selfsteal/render.yml
  - scripts/selfsteal/run.sh
  - tests/__init__.py
  - tests/unit/__init__.py
  - tests/unit/fake_panel.py
  - tests/unit/test_client.py
  - tests/unit/test_config_profile.py
  - tests/unit/test_host.py
  - tests/unit/test_internal_squad.py
  - tests/unit/test_node.py
  - tests/unit/test_node_secret.py
findings:
  critical: 1
  warning: 4
  info: 3
  total: 8
  necessity: 0
status: issues_found
---

# Phase 3: Code Review Report

**Reviewed:** 2026-11-29
**Depth:** standard
**Files Reviewed:** 78
**Status:** issues_found

## Summary

I read the Python plugins, the node and edge role tasks and templates, the restart helper, check.sh and check_no_log.py, the CI workflows and the selfsteal runner closely. I only skimmed the Molecule scenarios and unit tests, so those got little scrutiny. `necessity-review.md` was not consulted, so there is no `necessity:` category.

The most serious problem is that the private-destination block rule does not cover domain destinations, so a client can still reach loopback and LAN addresses. Four further defects follow: `--check` fails on a fresh node, the address-collision check is create-only, `shortIds` leak into `--diff`, and stale API-port firewall rules are never removed.

Of the three audit observations, the first two are confirmed (WR-03, WR-02). The third (`::ffff:0:0/96` absent) is a deliberate and justified decision (IN-01).

## Critical Issues

### CR-01: The private-destination BLOCK rule is bypassable through domain destinations

**File:** `roles/node/templates/config-profile.json.j2:29-33`, `roles/node/vars/main.yml:21-33`
**Issue:** The BLOCK rule is `{"type":"field","ip":[...],"outboundTag":"BLOCK"}`. The profile sets neither `routing.domainStrategy` nor a `freedom` outbound `domainStrategy`/`ipsBlocked`. I grepped `roles`, `plugins`, `extensions`, `scripts` and the phase directory for `domainStrategy`, `IPIfNonMatch` and `routeOnly`; there are no matches.

Xray's default routing `domainStrategy` is `AsIs`. With it, `ip` rules match only destinations that arrive as IP literals. A VLESS client can instead request a domain name (for example `x.attacker.tld`, whose DNS answer is `127.0.0.1` or `10.x`) and the rule never matches. `DIRECT` (freedom) then resolves the name and dials the private address.

The inbound's `sniffing.destOverride` of `http/tls/quic` has no `routeOnly`. It also rewrites an IP destination to the sniffed domain, so an attacker controls what routing sees even when the client dials the private IP.

Net effect: any client can reach `127.0.0.1` on the node (the node API on `:2222` and Traefik on `:8443`), cloud metadata, and the node's LAN. This defeats the purpose of `xvpn_node_blocked_cidrs`. The unit tests and verify scenarios appear to exercise IP-literal targets only.

**Fix:**
```json
"routing": {
  "domainStrategy": "IPIfNonMatch",
  "rules": [ {"type":"field","ip":[...],"outboundTag":"BLOCK"} ]
}
```
Also set `"sniffing": {"enabled": true, "destOverride": [...], "routeOnly": true}`. Optionally add `"domainStrategy": "UseIPv4v6"` with `ipsBlocked` on the freedom outbound, and a molecule check that a domain resolving to 127.0.0.1 is refused. Update `enforce_declared` as well: it only checks for the BLOCK rule, not the strategy.

## Warnings

### WR-01: `--check` on a fresh node fails with "malformed SECRET_KEY"

**File:** `roles/node/tasks/secret.yml:35-69`
**Issue:** In check mode `remnawave_node_secret` returns `secret_key: ""` and `changed: true`. The `set_fact` that computes `xvpn_node_secret_format_ok` still runs (set_fact is not skipped in check mode), so the format check yields false. The following `fail` task then aborts with "the node key returned by the Panel is not a single base64 line". A first-time `--check` run therefore always fails on a node without `node.env`. The same applies to idempotence and dry-run flows with `xvpn_node_rekey`.
**Fix:** Add `not ansible_check_mode` to the `when:` of the format check and the malformed-key `fail`. Also add `when: not ansible_check_mode` or a `check_mode`-safe placeholder to the `node.env` template task.

### WR-02: remnawave_node checks address uniqueness only on create (audit item 2, confirmed)

**File:** `plugins/modules/remnawave_node.py:~215-225` (create branch) versus the update branch
**Issue:** `_same_address` is evaluated only when `node is None`. When an existing node's `address` is changed through `xvpn_node_address` to a value already used by another node, the module sends a PATCH. This is the documented "refused before any write" guarantee, which does not hold on update, and the Panel's own error is then surfaced instead.
**Fix:** Run the collision loop for every other node (`other["uuid"] != node["uuid"]`) whenever `desired["address"] != current["address"]` or the node is new, before check-mode handling.

### WR-03: Reality `shortIds` are not redacted in `--diff` (audit item 1, confirmed)

**File:** `plugins/module_utils/remnawave.py:25`, used in `plugins/modules/remnawave_config_profile.py` diff construction
**Issue:** `_SENSITIVE_KEY` is `(private|secret|password|seed|token)`. `shortIds` (a client-authentication credential for Reality) match none of these, so they appear in `diff.before`/`diff.after`, in `-v` output and in logs. `privateKey` is redacted, but its sibling is not.
**Fix:** Add `short_?ids?` to the pattern, for example `r"(?i)(private|secret|password|seed|token|short_?ids?)"`, and add a unit test.

### WR-04: Stale node-API firewall rules are never removed

**File:** `roles/node/tasks/firewall.yml:13-23`
**Issue:** Rules are only ever added (`state: enabled`) for `xvpn_node_panel_sources_resolved`. If the Panel IP changes (migration, NAT change, corrected `xvpn_node_panel_sources`), the old rich rule for port 2222 stays permanently, so a former Panel address keeps access to the node API. Only the decommission path removes rules.
**Fix:** List the permanent rich rules in the role's shape, as `decommission.yml` already does, and disable those whose source is not in the resolved list.

## Info

### IN-01: `::ffff:0:0/96` omitted from the block list (audit item 3, accepted but moot)

**File:** `roles/node/vars/main.yml:21-33`
**Issue:** The comment is credible: Xray rejects a /96 mapped prefix and folds mapped addresses to IPv4. It is not a defect by itself. Other special ranges are also absent (`198.18.0.0/15`, `192.0.0.0/24`, `64:ff9b::/96`, multicast), and the whole list is ineffective until CR-01 is fixed.
**Fix:** Decide deliberately on the remaining ranges after CR-01 is addressed.

### IN-02: `GET /api/keygen` bypasses the Panel version guard

**File:** `plugins/module_utils/remnawave.py:~158-162`, `plugins/modules/remnawave_node_secret.py`
**Issue:** `request()` calls `_ensure_supported_version` only for non-GET methods. `GET /api/keygen` mutates Panel state (it issues a new node certificate), so it runs against an unsupported Panel without the check.
**Fix:** Let `remnawave_node_secret` call `client._ensure_supported_version()` before the keygen, or add a `guard_version=True` parameter to `get`.

### IN-03: Weak validation of Panel source addresses and restart timing

**File:** `roles/node/tasks/main.yml` (the source regex `[0-9]{1,3}`), `roles/podman_rootless/tasks/restart_stale.yml:55-58`
**Issue:** The IPv4 regex accepts `999.999.999.999/99`, which only fails later inside firewalld. `restart_stale` compares whole-second `mtime` with `select('gt', started)`, so an env file written in the same second the unit started does not trigger a restart.
**Fix:** Validate with the `ansible.utils.ipaddr` filter or `ipaddr` from `ansible.utils`, or tighten the octet regex. Use `ge` instead of `gt` (an extra restart is cheap).

---

_Reviewed: 2026-11-29_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
