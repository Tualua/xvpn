---
phase: quick-261130-fwi
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - plugins/modules/remnawave_config_profile.py
  - tests/unit/test_config_profile.py
autonomous: true
requirements: [LAN-03]

estimate:
  tokens: 45000
  raw_tokens: 45000
  tasks: 2
  confidence: low

must_haves:
  truths:
    - "With required_dns empty, a declared profile with any inbound tagged dns_tag (xvpn-dns) fails before any Panel write, and the message names xvpn_node_profile_override"
    - "With required_dns empty, a declared profile with any routing rule whose inboundTag includes dns_tag fails before any Panel write"
    - "With required_dns empty, a declared profile with any routing rule targeting dns_outbound_tag (DNS-DIRECT) fails before any Panel write"
    - "With required_dns empty, a declared profile with any outbound tagged dns_outbound_tag fails before any Panel write"
    - "The auditor's bypass (second xvpn-dns inbound + rule inboundTag [xvpn-dns] -> DNS-DIRECT before the own BLOCK + unpinned DNS-DIRECT outbound) is refused on a node with own CIDRs, with or without LAN, when required_dns is empty"
    - "The role's own no-LAN profile (scripts/selfsteal/profile-nolan.golden.json), the own-only profile and a LAN-without-DNS profile still pass and re-run as a no-op"
    - "The LAN-DNS path (required_dns non-empty, enforce_dns) is unchanged: every existing test in tests/unit/test_config_profile.py still passes unmodified"
  artifacts:
    - path: plugins/modules/remnawave_config_profile.py
      provides: "enforce_no_dns_path guard, called from enforce_declared when dns_groups is empty"
      contains: "def enforce_no_dns_path"
    - path: tests/unit/test_config_profile.py
      provides: "refusal + acceptance tests for the no-LAN-DNS guard"
      contains: "def test_nodns_"
  key_links:
    - from: plugins/modules/remnawave_config_profile.py
      to: plugins/modules/remnawave_config_profile.py
      via: "enforce_declared: `if dns_groups: enforce_dns(...) else: enforce_no_dns_path(...)`"
      pattern: "enforce_no_dns_path\\(module, desired"
    - from: tests/unit/test_config_profile.py
      to: scripts/selfsteal/profile-nolan.golden.json
      via: "acceptance test loads the golden no-LAN profile as config"
      pattern: "profile-nolan.golden.json"
---

<objective>
Close 04-SECURITY.md "Auditor Observations" item 1: on a node without LAN DNS, `remnawave_config_profile` must refuse any DNS path in the declared profile, so an operator override cannot use the `_is_dns_rule` exemption of `enforce_own_and_lan` to route client traffic around the own BLOCK (LAN-03, D-04).

Today `enforce_own_and_lan` always drops a rule matching `_is_dns_rule` (inboundTag [dns_tag] -> dns_outbound_tag) from the client-rule list, but the checks that make that exemption safe live only in `enforce_dns`, which `enforce_declared` calls only when `dns_groups` (required_dns) is non-empty. Fix: when `dns_groups` is empty, call a new guard that refuses every DNS artefact. The role's no-LAN template (`roles/node/templates/config-profile.json.j2`, `dnson` false) renders no `dns` block, no `DNS-DIRECT` outbound and no `xvpn-dns` rule; the golden `scripts/selfsteal/profile-nolan.golden.json` has inbound `vless-reality-gate`, outbounds `DIRECT`/`BLOCK`, two BLOCK rules and no `dns` key, so the guard never rejects the role's own profile.

Purpose: the exemption is only reachable when its safety checks run; a no-LAN-DNS profile contains no DNS path at all.
Output: guard function + wiring in the module; unit tests that fail if the guard is removed. 04-SECURITY.md is NOT edited (the orchestrator records closure).
</objective>

<execution_context>
@~/.claude/gsd-core/workflows/execute-plan.md
@~/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md
@.planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-SECURITY.md
@plugins/modules/remnawave_config_profile.py
@roles/node/templates/config-profile.json.j2
@tests/unit/test_config_profile.py
@scripts/selfsteal/profile-nolan.golden.json

<interfaces>
plugins/modules/remnawave_config_profile.py (current):
- OVERRIDE = "xvpn_node_profile_override" (line ~205)
- _is_dns_rule(rule, dns_tag, dns_outbound_tag) -> bool (exact keys {type, inboundTag, outboundTag}, inboundTag == [dns_tag])
- _outbound(config, tag) -> dict
- _fail_override(module, text): fail_json(msg="<text>; xvpn_node_profile_override must not change it")
- enforce_own_and_lan(module, desired, own, lan, required_cidrs, block_tag, direct_tag, dns_tag, dns_outbound_tag)
- enforce_dns(module, desired, dns_groups, upstreams, block_tag, dns_tag, dns_outbound_tag)
- enforce_declared(module, desired, managed, required_cidrs, block_tag, own=(), lan=(), dns_groups=(), upstreams=(), direct_tag="DIRECT", dns_tag="xvpn-dns", dns_outbound_tag="DNS-DIRECT"); ends with
  `if own: enforce_own_and_lan(...)` then `if dns_groups: enforce_dns(...)`.
- enforce_declared runs in main() before any Panel request that writes.

tests/unit/test_config_profile.py helpers (current):
- base_config(), own_config(own=None), lan_config(upstreams=(UPSTREAM,), own=None), managed(**extra), run_module(args)
- ConfigProfileTest.args(fake, **extra), own_args(fake, cfg, own=None, **extra), lan_args(...) (always passes required_dns)
- assert_refused(args_fn, cfg) asserts failed + "xvpn_node_profile_override" in msg + no POST/PATCH/DELETE
- assert_accepted(args_fn, cfg) asserts create passes and re-run is a no-op with no writes
- own_refused(cfg), lan_refused(cfg), lan_cfg(mutate), direct(cfg), dns_direct(cfg)
- FakePanel from tests/unit/fake_panel.py
</interfaces>
</context>

<tasks>

<task type="tracer" tdd="true">
  <name>Task 1: Tracer - refuse the auditor's no-LAN-DNS bypass end-to-end through the module</name>
  <files>plugins/modules/remnawave_config_profile.py, tests/unit/test_config_profile.py</files>
  <behavior>
    - test_nodns_auditor_bypass_fails: config = own_config() plus (a) a second inbound {"tag": "xvpn-dns", "port": 8444, "protocol": "vless", "settings": {"clients": [], "decryption": "none"}}, (b) rule {"type": "field", "inboundTag": ["xvpn-dns"], "outboundTag": "DNS-DIRECT"} inserted at routing.rules index 0 (before the own BLOCK), (c) outbound {"tag": "DNS-DIRECT", "protocol": "freedom", "settings": {}}; run with own_args (required_own_cidrs, NO required_dns) -> refused via assert_refused (failed, msg names xvpn_node_profile_override, zero writes). This test PASSES THE MODULE today (RED).
  </behavior>
  <action>
RED first: add a new test section comment "--- no LAN DNS: the profile carries no DNS path (04-SECURITY auditor observation 1, LAN-03, D-04) ---" after the Phase 4 dns tests in tests/unit/test_config_profile.py, a helper method `nodns_bypass_config(self)` building the config from the behavior block, and `test_nodns_auditor_bypass_fails` calling `self.own_refused(self.nodns_bypass_config())`. Run it and confirm it fails (module accepts the bypass). Commit as test(quick-261130-fwi).

GREEN: in plugins/modules/remnawave_config_profile.py add `enforce_no_dns_path(module, desired, dns_tag, dns_outbound_tag)` next to `enforce_dns`. It must, in this order, call `_fail_override` (so the message names xvpn_node_profile_override) when:
1. any dict in `desired["inbounds"]` has `tag == dns_tag` -> text like "without xvpn_node_lan_dns no inbound may carry the dns tag %s (it would skip the own BLOCK, D-04)";
2. any dict in `routing.rules` has an `inboundTag` that contains dns_tag; accept both a list and a bare string for inboundTag (normalize a string to a one-element list; ignore other types) -> "without xvpn_node_lan_dns no routing rule may match inboundTag %s";
3. any dict in `routing.rules` has `outboundTag == dns_outbound_tag` -> "without xvpn_node_lan_dns no routing rule may target outbound %s";
4. any dict in `desired["outbounds"]` has `tag == dns_outbound_tag` -> "without xvpn_node_lan_dns the profile must not define outbound %s (it is pinned only by required_dns)".
Use `(desired.get("routing") or {}).get("rules") or []` and `desired.get("outbounds") or []` like the existing code; tolerate non-dict entries. Do NOT refuse a top-level `dns` block (not part of this scope; Xray's own queries without a matching rule follow the client rules and hit the own BLOCK).

Wire it in `enforce_declared`: change the trailing `if dns_groups: enforce_dns(...)` to an if/else whose else branch calls `enforce_no_dns_path(module, desired, dns_tag, dns_outbound_tag)`. The else branch runs whether or not `own` is set (a no-own Phase 3 profile renders no DNS artefacts either). Leave `enforce_dns`, `enforce_own_and_lan` and `_is_dns_rule` byte-identical so the LAN-DNS path is unchanged. Add one sentence to the `required_dns` option description in DOCUMENTATION: when empty, the profile must contain no inbound tagged O(dns_tag), no rule matching or targeting the DNS path and no outbound O(dns_outbound_tag). Run the tracer test (passes) and the full unit suite (all existing tests still pass). Commit as fix(quick-261130-fwi).
  </action>
  <verify>
    <automated>PY="$(head -1 "$(command -v ansible-playbook)" | sed -n 's/^#![[:space:]]*//p' | awk '{print $1}')"; PYTHONPATH=.ansible/collections "$PY" -m unittest tests.unit.test_config_profile -q</automated>
    <automated>grep -v '^\s*#' plugins/modules/remnawave_config_profile.py | grep -c 'def enforce_no_dns_path'</automated> [HEAD=0 EXPECT==1]
    <automated>grep -v '^\s*#' plugins/modules/remnawave_config_profile.py | grep -c 'enforce_no_dns_path(module, desired'</automated> [HEAD=0 EXPECT==1]
  </verify>
  <done>test_nodns_auditor_bypass_fails passes with the guard and failed before it (RED commit precedes GREEN commit); every pre-existing test in tests/unit/test_config_profile.py passes unmodified; enforce_dns/enforce_own_and_lan/_is_dns_rule unchanged in `git diff`.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Expand - one refusal test per DNS artefact, acceptance of the role's own profiles, guard-removal proof</name>
  <files>tests/unit/test_config_profile.py</files>
  <behavior>
    Each refusal config passes every OTHER module check, so it is refused only by the new guard (removing the guard must make it fail):
    - test_nodns_inbound_with_dns_tag_fails: own_config() + inbound tagged "xvpn-dns" (port 8444) -> own_refused.
    - test_nodns_rule_matching_dns_tag_fails: own_config() + rule {"type": "field", "inboundTag": ["other", "xvpn-dns"], "outboundTag": "DIRECT"} APPENDED after the existing rules -> own_refused.
    - test_nodns_rule_matching_dns_tag_string_fails: same but inboundTag the bare string "xvpn-dns" -> own_refused.
    - test_nodns_rule_targeting_dns_direct_fails: own_config() + appended rule {"type": "field", "ip": ["10.77.0.2/32"], "outboundTag": "DNS-DIRECT"} -> own_refused.
    - test_nodns_dns_direct_outbound_fails: own_config() + outbound {"tag": "DNS-DIRECT", "protocol": "freedom", "settings": {}} -> own_refused.
    - test_nodns_lan_without_dns_bypass_fails: LAN-without-DNS shape (below) + the three bypass artefacts of Task 1, args own_args(..., required_lan_cidrs=list(LAN)) without required_dns -> refused.
    - test_nodns_phase3_profile_with_dns_inbound_fails: base_config() + inbound tagged "xvpn-dns", args self.args (no own, no dns) -> refused (failed, msg names xvpn_node_profile_override, no writes).
    - test_nodns_golden_nolan_profile_passes: config = json of scripts/selfsteal/profile-nolan.golden.json, reality_inbounds [{"tag": "vless-reality-gate", "target": "127.0.0.1:8443", "server_names": ["node.test"]}], required_block_cidrs = golden routing.rules[1].ip, required_own_cidrs = golden routing.rules[0].ip, no required_dns -> create passes, re-run no-op, no writes.
    - test_nodns_lan_without_dns_passes: LAN-without-DNS shape with own_args(..., required_lan_cidrs=list(LAN)) and no required_dns -> assert_accepted.
  </behavior>
  <action>
Add a helper `lan_nodns_config()` (module-level, next to lan_config) that returns lan_config() with the DNS-DIRECT outbound removed, the {"inboundTag": ["xvpn-dns"], ...} rule removed and the "dns" key deleted - the shape the template renders for xvpn_node_lan_cidrs set and xvpn_node_lan_dns empty (dnson false). Add argument helper `lan_nodns_args(self, fake, cfg, **extra)` returning own_args(fake, cfg, required_lan_cidrs=list(LAN), **extra) (no required_dns). For the golden test, read ROOT / "scripts" / "selfsteal" / "profile-nolan.golden.json" with json.load, build args with self.args(fake, config=..., reality_inbounds=..., required_block_cidrs=..., required_own_cidrs=...), and assert create not failed, re-run not changed and no writes (inline, mirroring assert_accepted). Implement every test in the behavior block in the Task 1 section; reuse nodns_bypass_config pieces rather than duplicating literals where natural. Do not modify any pre-existing test.

Guard-removal proof (mandatory, not committed): temporarily replace the else-branch call to enforce_no_dns_path in plugins/modules/remnawave_config_profile.py with `pass`, run the unit suite and confirm that every test_nodns_*_fails test fails while the test_nodns_*_passes tests still pass; then restore the call with `git checkout -- plugins/modules/remnawave_config_profile.py` only if Task 1 is already committed (otherwise undo the edit by hand) and confirm `git diff --stat plugins/modules/remnawave_config_profile.py` is empty. Record the failing test names in the SUMMARY.

Finally run the full local gate. Commit as test(quick-261130-fwi).
  </action>
  <verify>
    <automated>bash scripts/check.sh</automated>
    <automated>grep -c 'def test_nodns_' tests/unit/test_config_profile.py</automated> [HEAD=0 EXPECT>=10]
    <automated>grep -c 'profile-nolan.golden.json' tests/unit/test_config_profile.py</automated> [HEAD=0 EXPECT>=1]
  </verify>
  <done>All test_nodns_* tests pass with the guard; with the guard call removed every test_nodns_*_fails test fails (recorded in SUMMARY); golden no-LAN, own-only and LAN-without-DNS profiles are accepted and re-run as no-ops; `bash scripts/check.sh` exits 0; module file has no uncommitted diff.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| operator override -> declared profile | `xvpn_node_profile_override` is merged into the rendered profile; the module is the last gate before the Panel stores it, and override lists replace (not merge) role lists |
| client (LAN squad / any VLESS user) -> node routing | client connections are routed by the declared rules; the own BLOCK must be the first rule any client connection meets |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-261130-fwi-01 | Elevation of Privilege | enforce_declared / enforce_own_and_lan `_is_dns_rule` exemption | medium | mitigate | With required_dns empty, enforce_no_dns_path refuses any inbound tagged dns_tag, any rule whose inboundTag includes dns_tag, any rule targeting dns_outbound_tag and any outbound tagged dns_outbound_tag, via _fail_override before any Panel write; so a client connection can never carry the exempt tag and reach an unpinned DNS-DIRECT ahead of the own BLOCK |
| T-261130-fwi-02 | Tampering | guard regression | low | mitigate | test_nodns_* refusal tests built to pass every other check, proven to fail with the guard call removed |
| T-261130-fwi-03 | Denial of Service | false refusal of the role's own profile | low | mitigate | acceptance tests on scripts/selfsteal/profile-nolan.golden.json, own_config() and the LAN-without-DNS shape |
</threat_model>

<verification>
- `bash scripts/check.sh` exits 0 (ansible-lint, yamllint, unit tests, build).
- `git diff` of plugins/modules/remnawave_config_profile.py over the task touches only: new enforce_no_dns_path, the if/else in enforce_declared, one DOCUMENTATION sentence.
- Guard-removal proof recorded in SUMMARY.
- CI (lint, gate, selfsteal, molecule-container, molecule-node-vm) runs after the push to main; the molecule node-lan-* and selfsteal cases render the role's own profiles and must stay green.
</verification>

<success_criteria>
- On a node without LAN DNS the module refuses each of the four DNS artefacts and the auditor's combined bypass, naming xvpn_node_profile_override, with zero Panel writes.
- The role's own no-LAN, own-only and LAN-without-DNS profiles pass; the LAN-DNS path and its tests are unchanged.
</success_criteria>

<output>
Create `.planning/quick/261130-fwi-close-security-auditor-observation-confi/261130-fwi-SUMMARY.md` when done
</output>
