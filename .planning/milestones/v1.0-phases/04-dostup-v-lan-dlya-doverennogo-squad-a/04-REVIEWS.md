---
phase: 4
reviewers: [opencode, qwen]
reviewed_at: 2026-11-29T08:06:53Z
plans_reviewed: [04-01-PLAN.md, 04-02-PLAN.md, 04-03-PLAN.md, 04-04-PLAN.md]
models:
  opencode: "unknown"
  qwen: "unknown"
model_sources:
  opencode: "unknown"
  qwen: "unknown"
---

# Cross-AI Plan Review — Phase 4

<!-- gsd:plan-revision-conflicts:begin -->
## Plan-Revision Conflicts
<!-- gsd:plan-revision-conflicts:end -->

## OpenCode Review

# Phase 4 Plan Review — xvpn.remnawave (LAN access)

Reviewed against the actual repo. HEAD-state numbers claimed by the plans were independently verified (case counts, marker counts, test counts, guard mutations) and are accurate throughout — a strong signal of planning discipline.

---

## 04-01

**Summary.** Adds the always-on own-address block: a new filter plugin `node_own_cidrs`, `roles/node/tasks/lan.yml`, wiring into `main.yml`/`register.yml`, an own BLOCK rule (routing rule 0 + DIRECT `finalRules`) in `config-profile.json.j2`, a golden no-LAN profile, and a no-LAN gate leg. Well-scoped, correctly sized, and the W3 "no pushed state renders without the own list" invariant is enforced mechanically (template `mandatory`, not defaults).

**Strengths.**
- Hard-fail design is genuinely enforced, not aspirational: `config-profile.json.j2:28` currently renders `"settings": {}`; the plan replaces it with the own finalRule and gates rendering on `xvpn_node_own_cidrs | mandatory(...)` — an empty/missing list can never silently produce a profile without the block.
- Guard against the own set becoming an operator knob (`grep -c ... argument_specs.yml == 0`, GUARD MUTATION hash) directly implements D-04 "открыть адрес ноды переменной нельзя".
- Determinism is addressed: sorted/de-duplicated list so DHCP/IPv6 churn cannot cause run-to-run flapping beyond a real address change; golden-file equality assert in `render.yml` (extends `scripts/selfsteal/render.yml:78-85`, which today merges the sink override).
- HEAD claims verified: `run.sh` prints exactly 13 cases today (11 standalone `CASES=$((CASES + 1))` at `scripts/selfsteal/run.sh:233,246,256,288,299,301,304,313,342,360,369` + 2 `blocked_dest` calls at :339-340); `write_server` currently takes only `<xver>` (:139) — the second-argument extension is as described.
- Correct routing of facts: `lan.yml` runs on the node host before the delegated block (`register.yml:5` delegates to the Panel; template lookup there would otherwise have no node facts). All existing `tasks_from: register` call sites (`side_effect.yml:44,97,113,158,443,487,629`, `verify.yml` remark plays) run with `gather_facts: true` — verified, so the facts dependency holds.

**Concerns.**
- **MEDIUM — security invariant shipped incrementally.** Task 1's tracer `node_own_cidrs` returns only IPv4 + loopback; global IPv6 and `xvpn_public_ip` land only in Task 2's GREEN commit. Task 1's verify dispatches `molecule-node-vm`, so CI (and any user on that commit) runs a profile whose own-block misses global IPv6 `/128` addresses. For a plan whose whole point is LAN-03, a one-commit window with a weaker own set is worth avoiding — either complete the filter before the template change, or state explicitly that no IPv6-enabled node exists in any tier.
- LOW — `lan.yml` will run twice on a full converge: `main.yml` includes it after validation, and `present.yml:36` includes `register.yml`, which per the plan also includes it. Harmless (idempotent `set_fact`), but the NOTICE debug will print twice.
- LOW — `xvpn_public_ip` is a preflight-role variable (`roles/preflight/defaults/main.yml:22`), not a node-role one. `| default('')` handles absence, but the node role silently accepts a NAT node without it; this is only documented in 04-04's README. Consider a NOTICE in `lan.yml` when LAN is on and `xvpn_public_ip` is empty.
- LOW — transitional note is correct but worth restating: until 04-03, node-vm's stored profile keeps the Phase 3 sink shape (override at `node-vm/vars/node-vm.yml:22-25` replaces `outbounds`/`routing.rules` wholesale, per `test-sink-override.json.j2:3-5`), so the own rule is only proven in the gate leg, not on the VM, in this plan.

**Suggestions.**
- Move the full `node_own_cidrs` behaviour (IPv6, public_ip, errors) ahead of the template edit, or add a temporary assert in Task 1 that the computed list covers every `all_ipv6_addresses` global entry.
- Note the double-run of `lan.yml` in the SUMMARY rather than discovering it in an idempotence diff.

**Risk Assessment: MEDIUM.** The mechanism is sound and heavily verified; the residual risks are the incremental-invariant window and ordinary template-edit regressions, both covered by golden + gate + dispatched VM run.

---

## 04-02

**Summary.** Spikes the `.local`-proof DNS shape on the pinned Xray, renders the LAN branch (DNS-DIRECT pinned to :53, no `localhost`, resolv.conf-only upstreams), adds the gate LAN leg with a stdlib DNS stub, and extends `enforce_declared` with unit-tested own/LAN/dns/DNS-DIRECT guards. The spike-first + blocking-checkpoint construction is exactly right for the one genuinely uncertain behaviour.

**Strengths.**
- The Task 2 checkpoint is properly blocking and pre-commits to no alternative — correct handling of a user decision ("close `*.local` by configuration") that research shows may be unclosable (04-RESEARCH Pitfall 3, executed evidence).
- The DNS-DIRECT pin (T-04-18) closes the hole the dns-tag rule opens: the rule necessarily precedes the own BLOCK (loopback resolvers like 127.0.0.53 are own addresses), and the `finalRules [allow DNS-set :53, block all]` pin plus module checks (5)/(6) and gate case `dnsdirect-pinned` (zero connections logged on 127.9.0.99:18095) bound it tightly.
- HEAD claims verified: `test_config_profile.py` has exactly 27 `def test_` at HEAD (matches `[HEAD=27 EXPECT>=56]`); `enforce_declared` is at `remnawave_config_profile.py:160-216` with the exact Phase 3 checks the plan says it preserves; the plan's message pattern matches the existing strings at :214 ("must keep that rule", naming `OVERRIDE`, defined :138).
- The `disableFallbackIfMatch` + domain-less upstream + per-server `skipFallback` trio is grounded in executed findings, and the plan explicitly supersedes the research's original `localhost`-trailing shape — plans and research are consistent.
- Guard for "no operator upstream variable" (`grep ':0$' >= 2` across defaults/argument_specs) implements user guidance iteration 3 as a testable invariant.
- Case arithmetic verified: 13 current cases in `run.sh` + 2 (04-01) + 13 listed LAN case ids = 28.

**Concerns.**
- **MEDIUM — one-wave unguarded public interface.** Task 1 adds `xvpn_node_lan_cidrs`/`xvpn_node_lan_dns` to `defaults/main.yml` and `argument_specs.yml` (public, documented), but `register.yml` passes `required_*` only from 04-03. Between waves, an operator declaring LAN gets a rendered LAN profile with zero module enforcement. The transitional note acknowledges this; consider making the defaults descriptions say "enforced from collection version X" or landing the option specs with 04-03 instead.
- **MEDIUM — template/module coupling on DNSSET normalization.** Module check (5) requires the DNS-DIRECT allow `ip set == DNSSET` computed from `required_dns` servers + `required_dns_upstreams`; the template normalizes each entry to /32 or /128 and de-duplicates. IPv6 upstreams from `resolv.conf` are explicitly accepted (04-03), but the listed unit matrix (`lan_config()` with `{10.77.0.2/32, 192.168.121.1/32}`) contains no IPv6 upstream case, so the /128 normalization path of the equality check is untested. A real host with an IPv6 nameserver would be the first exerciser.
- LOW — the gate port preflight (`run.sh:17-22`, `ss -ltn`) checks TCP only; the DNS stubs bind UDP 15353 and an occupied UDP port will surface later as a confusing stub failure. Add the stub PIDs' liveness to the LAN-leg wait.
- LOW — `lan-upstream-public` expects a connect to 198.51.100.77 to fail; the pass criterion is the stub log (deterministic), but the curl output on a NAT'd runner that blackholes vs. rejects differs — fine, just keep the assertion log-only as written.
- LOW — Task 3 modifies `write_server` to rewrite ports 53→15353 in the test copy; make sure the rewrite also covers the `port` key of the DNS-DIRECT allow rule (the plan says it does — worth an assert).

**Suggestions.**
- Add a unit case: `required_dns_upstreams` containing an IPv6 address, DNS-DIRECT allow carrying the /128.
- Record in the spike section the exact accepted spelling of `network` ("tcp,udp") and `port` ("53" as string vs int) — the module pins it exactly and a spelling mismatch template-vs-module would only surface at first real run.

**Risk Assessment: MEDIUM.** The uncertain part is fenced behind a human checkpoint; the remaining risk is implementation-bug class in a large guard surface, mitigated by ~29 new unit tests and an established test style (`run_module`/`FakePanel`, `remnawave_config_profile.py` test harness verified at `tests/unit/test_config_profile.py:44-56`).

---

## 04-03

**Summary.** Wires the module guards to the real Panel (`required_own_cidrs`/`required_lan_cidrs`/`required_dns`/`required_dns_upstreams` in `register.yml`), removes the node-vm test-sink override, proves own-address blocking on the VM with a dummy interface, adds `node_lan_errors` validation and container-tier negative cases, and resolves DNS upstreams on the node host.

**Strengths.**
- Correctly identifies that override removal and `required_own_cidrs` wiring are atomic ("either alone breaks node-vm") — verified: with the override at `node-vm/vars/node-vm.yml:22-25` still merging, the module's own-first check would fail the converge; without the module check, the override would silently drop the own rule.
- The dummy interface (`xvpnpub0`, 198.51.100.20/32, outside every blocked CIDR — verified against `roles/node/vars/main.yml:19-30`) isolates the own rule as the only thing that can block the negative — a clean, production-shaped proof (real facts, real Panel, no test override).
- The container-tier negative-case mechanics match the repo's existing pattern (`node/verify.yml` block/rescue with `# xvpn_negative_case:` markers and the exact-set assert at :708-709); HEAD count of 13 markers verified, +10 = 23 as claimed.
- The I1 note about `verify_client.yml` running on the Panel host is accurate (`verify_client.yml:2-3`; included from `node-vm/verify.yml:310-318` under `hosts: remnawave_panel`), so the `client-private-lan` vs `client-private-node-default` distinction is real and correctly reasoned.
- Validation rules cover the right failure classes: host bits, public/supernet containment (RESEARCH Open Question 1 resolution), loopback/0.0.0.0/8 overlap, matcher injection (`regexp:`/`geosite:` — T-04-08), nested domains across groups, LAN-DNS server inside LAN and not own (Pitfall 5).
- Transitional asymmetry is handled: `xvpn_node_dns_upstreams_resolved` referenced through `mandatory` in the template when LAN-DNS is declared, never an empty default.

**Concerns.**
- **MEDIUM — positive-coverage window between 04-03 and 04-04.** After removing the loopback sink positive (it depended on the override; the own rule now blocks it — verified: `127.0.0.0/8` will be in the own set, and the sink at `prepare.yml:146-165` binds 127.0.0.1), node-vm's only positive e2e is `client-public` until 04-04 lands the LAN host. If 04-04 stalls, the VM tier's data-path proof is materially thinner than Phase 3's. Acceptable given wave sequencing, but worth naming in the 04-03 SUMMARY.
- LOW — `node-lan-dns-own-address` case derives the LAN from the container's `default_ipv4` network; on a container-tier runner the network/prefix comes from facts with prefixlen — make sure the case uses the facts' `network` + `prefix` (the plan says "network/prefix from facts" — fine, just flagging the composite templating).
- LOW — Task 2's positive `include_role tasks_from: lan` with `xvpn_public_ip: 203.0.113.7` sets a role variable that persists for the host for the rest of the verify play (`set_fact`-like host var scope for role-invocation vars is per-include, but `xvpn_public_ip` here is passed as role var — scoped correctly; no leak).
- LOW — 04-01's LAN-on `argument_specs` guard (`xvpn_node_own_cidrs` absent) is re-verified implicitly, but this plan adds `xvpn_node_dns_upstreams_resolved` to `vars/main.yml`, which outranks inventory by design — confirm the README (04-04) tells operators they cannot override it deliberately.

**Suggestions.**
- In Task 1's SUMMARY, list exactly which node-vm plays run the node role and their `gather_facts` state (the plan already asks for the grep — keep the output).
- Consider one container-tier case: LAN declared with `xvpn_node_register: true` refused unless `xvpn_node_activate: true` interplay still holds (the existing `main.yml:5-14` assert) — cheap regression insurance now that LAN variables enter the same validation block.

**Risk Assessment: LOW-MEDIUM.** Mostly wiring and tests of already-designed mechanisms; the main exposure is the dispatched VM run (like 04-01) and the temporary positive-coverage gap.

---

## 04-04

**Summary.** The VM-tier e2e proof: netns+veth LAN host with HTTP listener and DNS stub on the node VM, LAN scenario vars, the full leak matrix (LAN-on and LAN-off), stored-profile shape asserts on the real Panel in both states, DNS query-log check, override refusal, zero-AVC window, README. The most complex plan, and the non-vacuity engineering (preconditions, cursor-bounded journal counts) is exemplary.

**Strengths.**
- Non-vacuous negatives (T-04-13) are handled with unusual rigor: the LAN-off name negative first asserts the name resolves *inside remnanode* (getent probe with `node` fallback), probes the LAN listener's liveness, captures a journal cursor *after* the probe so the probe's own GET is excluded, and asserts zero `GET /marker` lines — independent of Xray logs.
- Stored-profile shape asserts run against the real Panel in **both** states (LAN-on exact rule order incl. dns-tag rule 0, DNS-DIRECT pin; LAN-off = Phase 3 + own BLOCK, no dns key), which is the authoritative check that the template + Panel transform pipeline produce the intended artifact.
- SELinux posture is preserved: any AVC triggers a checkpoint quoting the AVC lines; the acceptance grep forbids `setenforce|SecurityLabelDisable|--privileged` in the changed files — matches the repo's existing zero-AVC gate (`verify.yml:326-339`, `verify_runtime.yml:298-354`, whose fail_msg explicitly forbids booleans).
- The idempotence requirement is real: node-vm's `test_sequence` includes `idempotence` right after converge (`molecule.yml:41-49`), so LAN-on `changed=0` is exercised by the scenario itself, not a bespoke step.
- HEAD counts verified: `verify_client.yml` has 4 `# xvpn_negative_case:` markers (:228-231), `side_effect.yml` has 5 (:154, :440, :541, :953, :967) — the plan's growth expectations (16 and ≥6) are internally consistent with 04-03's +2/+1.

**Concerns.**
- **MEDIUM (likely test-stand defect) — the LAN-off `/etc/hosts` entry may never be visible inside remnanode.** The plan writes `10.77.0.2 fileserver.corp.test` via `ansible.builtin.lineinfile` (atomic replace → new inode) *after* the container started. Podman bind-mounts `/etc/hosts` into the container; a rename-based replacement on the host does not propagate to the container's mount, so the in-container resolution precondition (`getent`/`node dns.lookup`) can structurally fail even though the stand is correct — turning the leg red for the wrong reason. Mitigations to pre-plan: restart remnanode after the hosts edit (with `wait_connected`, matching Pitfall 7's restart discipline), or write the entry in a way that preserves the inode (`blockinfile` with `unsafe_writes` is worse), or assert resolution on the node host instead and drop the in-container claim. This should be an explicit branch in the task, not a diagnose-on-red.
- **MEDIUM — A1 (SELinux) is discovered at the end of the phase.** The AVC question (`container_t` → UDP/53 and TCP to the LAN netns) is flagged LOW-confidence and only exercisable in the dispatched VM run — i.e., wave 4. A denial here stops the whole phase at a user checkpoint after three waves of dependent work. A cheap early probe (netns + listener + a `podman`-context connect attempt during 04-03's already-dispatched node-vm run) would surface A1 a wave earlier without changing scope.
- MEDIUM — two extra profile PATCHes mid-verify (LAN-off, LAN-on again), each restarting the node's Xray; the plan relies on `wait_connected` and a bounded `lan-ip` retry, but the *client* unit also needs restarting after each PATCH (Phase 3 pattern) — the plan restarts it for the matrix (Task 1 via verify_client's own unit lifecycle; ensure the LAN-off matrix restarts it too, the plan says "restarts the client unit" only in the research text, not in Task 2's action). Make it explicit.
- LOW — `verify_node_panel.yml` gains stand-specific literals (198.51.100.20/32, 10.77.0.x, fd00:77::1) gated behind `xvpn_verify_node_lan`; acceptable, but document the input as node-vm-only in the header (planned).
- LOW — `journalctl --show-cursor -n 0 -o cat` cursor parsing is fine, but add a non-empty-cursor assert so a parsing regression fails loudly instead of counting the whole journal.
- LOW — the netns listener binds `--bind ::` dual-stack; the negative `client-private-ula` targets `[fd00:77::2]:18090` — fine, but confirm `http.server` on `::` also listens the v4 addresses in the netns (it does with dual-stack), else `client-lan-ip` (v4) needs `--bind 0.0.0.0`.

**Suggestions.**
- Add the remnanode restart (or hosts-entry-before-start) step for the LAN-off leg and cite the inode/bind-mount rationale in the plan.
- Pull an A1 probe into 04-03's dispatched run.
- In Task 2's client matrix, restart the client unit after both PATCH transitions explicitly.

**Risk Assessment: MEDIUM.** The phase's proof burden sits here, on infrastructure (netns, bind mounts, SELinux) that the planning sandbox could not execute; the plan compensates with preconditions, dual evidence sources, checkpoints, and a diagnose-from-log loop, but the `/etc/hosts` issue above has a good chance of costing a red VM iteration and should be fixed on paper now.

---

## Cross-Plan Assessment

- **Coverage:** LAN-01 (single 443 inbound asserted in render + `verify_node_panel`), LAN-02 (gate + VM positives by IP and name), LAN-03 (own block on every node, both states, plus VM negatives incl. own LAN IP inside the declared subnet), LAN-04 (VM-tier matrix). All four requirements map to concrete, verifiable tests; the ROADMAP success criteria are each covered by at least one acceptance grep or CI case.
- **Sequencing:** wave dependencies are real, not nominal: 04-02 needs 04-01's own rule in the template; 04-03 Task 1 consumes 04-02 Task 4's module options and is inseparable from the override removal; 04-04 consumes 04-03's dummy interface and NM drop-in. No circularity.
- **Consistency of numbers:** every HEAD baseline cited (13 gate cases, 27 unit tests, 13/4/5 negative markers, override presence) checked out against the repo — this plan set is unusually well-grounded.
- **Top risks, in order:** (1) 04-04's in-container `/etc/hosts` propagation (MEDIUM, fixable on paper); (2) A1/SELinux surfacing only in wave 4 (MEDIUM, probe earlier); (3) 04-01's one-commit weaker own set (MEDIUM, reorder TDD); (4) the one-wave unguarded LAN interface after 04-02 Task 1 (MEDIUM, documentation or spec-landing fix); (5) IPv6-upstream DNSSET normalization untested in 04-02 (MEDIUM-LOW, one unit test).
- **Scope:** no over-engineering detected; the guard surface in 04-02 is large but each check maps to a named threat (T-04-02/03/04/17/18). Estimates marked low-confidence with calibration-pending, which is honest given three of four plans end in dispatched VM runs.


---

## Qwen Review

# Phase 4 Plan Review

## 04-01

**Summary:** Plan 04-01 establishes the always-on own-address blocking foundation for Phase 4. The plan is well-structured with clear TDD methodology, proper separation of concerns (filter plugin, task file, template change, gate extension), and comprehensive acceptance criteria. The research-backed understanding of Xray's `finalRules` behavior is correctly applied.

**Strengths:**
- **Research-grounded design**: The plan correctly identifies that `freedom.finalRules` are mandatory (RESEARCH finding 1) and that routing rules alone are insufficient. The own BLOCK rule in both routing and finalRules is properly sequenced.
- **Deterministic own-address computation**: Using stdlib `ipaddress` in a filter plugin avoids external dependencies and ensures consistent sorting/deduplication across runs, preventing unnecessary profile PATCHes.
- **Golden file validation**: The `profile-nolan.golden.json` approach pins the exact no-LAN profile shape, preventing regressions and making the template change auditable.
- **Backward compatibility**: The plan explicitly preserves the Phase 3 behavior for no-LAN nodes while adding the own-address block, with a clear upgrade path (one PATCH + one restart).
- **Comprehensive threat model**: T-04-01, T-04-07, and T-04-15 correctly identify the elevation-of-privilege risk of missing own addresses, with mitigations at multiple layers (filter, template, gate, module guards in 04-02).
- **Gate extension is minimal**: Adding only 2 cases (`nolan-own-public`, `nolan-private`) to the existing selfsteal gate is proportionate and proves the core invariant against the pinned Xray binary.

**Concerns:**
- **LOW: Confidence estimate**: The plan estimates "confidence: low" with "0 calibration samples," but the research is thorough and the implementation is straightforward. This may be overly conservative given the executed spike evidence.
- **LOW: IPv6 privacy address churn**: The plan acknowledges this in assumptions but defers detailed handling to documentation. While acceptable for v1, operators with IPv6-enabled hosts may see unexpected profile churn. The NOTICE mechanism is good, but consider adding a FAQ entry in the README about disabling IPv6 privacy extensions.
- **LOW: `mandatory` filter error message**: The template uses `xvpn_node_own_cidrs | mandatory('xvpn_node_own_cidrs is computed by roles/node/tasks/lan.yml on the node host')`. If `lan.yml` is skipped (e.g., `xvpn_node_state: absent`), this could confuse operators. The plan's `when: xvpn_node_state == 'present'` guard in `main.yml` mitigates this, but the error message could be clearer about the state precondition.

**Suggestions:**
- Consider adding a unit test that verifies the filter raises `AnsibleFilterError` when called with an empty facts dict (not just missing `all_ipv4_addresses`), to prove the error path is reachable.
- The gate's `write_server` function signature change (adding optional profile argument) is mentioned but not shown in detail. Ensure the bash function's default value for the second argument is explicitly documented in the task description to avoid implementation ambiguity.
- The plan mentions "README upgrade note" but defers it to Plan 04-04. Consider adding a minimal note in 04-01's SUMMARY file (even if not in README yet) to document the one-time PATCH behavior for early adopters who might run Phase 3 roles after 04-01 is merged.

**Risk Assessment:** LOW. The plan is a solid foundation with minimal blast radius (adds one routing rule and finalRules to every node profile). The research is executed against the pinned Xray version, the filter logic is straightforward, and the gate extension is isolated. The main risk is the one-time profile PATCH on upgrade, but this is explicitly documented and accepted by the user decision.

---

## 04-02

**Summary:** Plan 04-02 is the most complex of the four, introducing the LAN branch, DNS configuration, and module guards. The plan correctly identifies and addresses the critical `.local` domain fallback issue (Pitfall 3) through a spike-first approach with a decision checkpoint. The DNS-DIRECT pinning mechanism is well-designed and the module guard extensions are comprehensive.

**Strengths:**
- **Spike-first approach with decision checkpoint**: Task 1 Step 0 validates the DNS shape on the pinned Xray before committing to the implementation. The conditional checkpoint (Task 2) if the spike fails is excellent risk management, preventing lock-in to an unworkable approach.
- **DNS-DIRECT pinning is security-critical and well-designed**: The dns-tag route (`inboundTag: [xvpn-dns]` → `DNS-DIRECT`) with finalRules restricting to port 53 and the declared DNS server set (T-04-17, T-04-18) prevents the DNS path from being abused to reach own/private addresses. This is verified by the `dnsdirect-pinned` gate case.
- **Comprehensive module guards**: Task 4's `enforce_declared` extension covers all critical invariants: own-first ordering, LAN rule placement, finalRules shape, DNS configuration, and DNS-DIRECT pinning. The 29 new unit tests (27 → 56) provide strong regression protection.
- **Correct handling of `skipFallback` vs `disableFallbackIfMatch`**: The plan correctly identifies (RESEARCH finding 4) that `skipFallback: true` does not prevent system resolver fallback, and uses `disableFallbackIfMatch: true` instead. This is a subtle but critical distinction.
- **No operator variable for upstreams**: Following user guidance iteration 3, the plan takes upstreams only from resolv.conf, preventing misconfiguration and reducing the attack surface. The internal variable `xvpn_node_dns_upstreams_resolved` is not exposed in `argument_specs`.
- **Gate case coverage is comprehensive**: The 13 new gate cases cover LAN positives, negatives (own-in-LAN, loopback, undeclared, link-local, ULA, domain-based), DNS isolation (lan-local-down, lan-dns-only-internal), and DNS-DIRECT pinning.

**Concerns:**
- **MEDIUM: Spike complexity and time budget**: The spike (Task 1 Step 0) must validate 6 PASS criteria against Xray 26.11.9, including DNS fallback behavior, DNS-DIRECT pinning, and client traffic isolation. If the spike fails on criteria (4)-(6) and requires trying shape B2, this could consume significant time. The plan estimates 95000 tokens, but the spike alone may require multiple iterations.
- **MEDIUM: DNS-DIRECT rule order deviation**: The plan acknowledges (D-04 order deviation) that the dns-tag rule precedes the own BLOCK rule. While the pinned residual (DNS-DIRECT finalRules restrict to DNS servers on :53) mitigates this, it's a subtle invariant that could be broken by a future override. The module guards (Task 4) enforce this, but the deviation from the documented D-04 order should be prominently documented in the README.
- **LOW: `localhost` removal from DNS servers**: The plan removes the built-in `localhost` DNS server to prevent `.local` fallback (Pitfall 3). This is correct but changes the DNS behavior from Phase 3 for LAN-mode nodes. Operators who rely on `/etc/hosts` resolution for non-LAN names may be surprised. The plan's README section should explicitly state that `/etc/hosts` is not consulted for client names in LAN-DNS mode.
- **LOW: Test count arithmetic**: The plan expects ≥56 unit tests (27 HEAD + 29 new). The behavior list in Task 4 describes ~30 test cases, but some may require multiple test functions (e.g., separate tests for passing vs failing cases). Ensure the implementation matches the acceptance criteria.

**Suggestions:**
- Add a comment in the template above the dns-tag rule explaining the D-04 order deviation and the pinned residual, so future maintainers understand why the dns rule precedes the own BLOCK.
- The `force-dnsdirect` third argument to `write_server` in Task 3 is a test-only mechanism that prepends a routing rule. Ensure this is clearly marked as "TEST ONLY, never in a role template" in the bash script comments to prevent accidental use in production.
- Consider adding a gate case that verifies DNS queries to a loopback upstream (e.g., 127.0.0.53) pass through DNS-DIRECT, since the plan explicitly allows this (user guidance iteration 3). This would prove the DNS-DIRECT finalRules correctly handle loopback addresses.
- The plan mentions "Panel 3.4.11 stores dns.disableFallbackIfMatch, freedom finalRules and domainStrategy without transformation" as a flagged assumption. If the Panel mutates these keys, the plan defers to the Phase 3 landing rule (apply_panel_mutations + fake Panel switch). Ensure the SUMMARY documents whether any Panel mutations were observed during implementation.

**Risk Assessment:** MEDIUM. The plan is well-designed but complex, with multiple interacting components (template branch, DNS configuration, module guards, gate extension). The spike-first approach mitigates the risk of an unworkable DNS shape, but the implementation requires careful attention to the dns-tag rule order, DNS-DIRECT pinning, and the `.local` fallback closure. The module guards are critical and must be thoroughly tested.

---

## 04-03

**Summary:** Plan 04-03 wires the LAN validation and module enforcement into the role, removes the test-sink override from node-vm, and adds comprehensive container-tier negative cases. The plan correctly identifies that the own-address block makes the loopback sink unreachable, necessitating the override removal. The LAN input validation is thorough, covering CIDR containment, domain format, DNS server placement, and IPv4-only LAN.

**Strengths:**
- **Correct override removal**: The plan identifies (Pitfall 6) that the test-sink override replaces `outbounds` and `routing.rules` wholesale, which would drop the own BLOCK rule. Removing the override in the same task that adds `required_own_cidrs` is mandatory to avoid breaking node-vm.
- **Comprehensive LAN input validation**: The `node_lan_errors` filter covers all critical validation rules: CIDR parsing, containment in `xvpn_node_blocked_cidrs`, loopback/unspecified overlap, IPv6 rejection, duplicate/overlap detection, domain format, DNS server placement, and upstream resolution. The 36 new unit tests (6 → 42) provide strong coverage.
- **Public-looking own address on node-vm**: Adding a dummy interface with 198.51.100.20/32 (TEST-NET-2) proves that the own-address block covers non-private addresses, not just RFC1918. This is a strong e2e validation of the user decision.
- **Container-tier negative cases**: The 10 new container cases (node-lan-cidr-*, node-lan-dns-*) prove that invalid inputs are rejected before any change, with the variable name in the error message. This catches misconfigurations early in the CI pipeline.
- **Correct handling of adjacent CIDRs**: The plan accepts adjacent CIDRs (10.0.0.0/25 and 10.0.0.0/128/25) as separate entries without merging, which is correct for operator intent preservation.
- **Upstream resolution from resolv.conf**: The plan correctly resolves upstreams on the node host from `ansible_facts['dns'].nameservers`, with a clear error message when resolv.conf is empty. Loopback upstreams (127.0.0.53) are accepted because DNS-DIRECT pins them to :53.

**Concerns:**
- **MEDIUM: node-vm override removal timing**: The plan removes the override in Task 1, which also adds `required_own_cidrs` to register.yml. If the override removal is done in a separate commit before the module guards are ready (04-02), the node-vm converge will fail because the module will refuse the override that drops the own rule. The plan's "TRANSITIONAL NOTE" in 04-01 acknowledges this, but the execution order must be carefully managed.
- **MEDIUM: `client-private-node-default` vs `client-private-lan` confusion**: The plan notes that `client-private-lan` targets the Panel's IP (because verify_client.yml runs on the Panel host), while `client-private-node-default` targets the node VM's primary IPv4. This distinction is subtle and could lead to test maintenance issues. Consider renaming `client-private-lan` to `client-private-panel` for clarity.
- **LOW: IPv6 LAN-DNS server rejection**: The plan rejects IPv6 LAN-DNS servers with "IPv6 LAN subnets are not supported in v1," but accepts IPv6 upstreams from resolv.conf. This asymmetry is correct (upstreams are not LAN servers) but could confuse operators. The error message should clarify that IPv6 is supported for upstreams but not for LAN-DNS servers.
- **LOW: Container-tier own-set positive**: The plan moves the container-tier own-set positive from 04-01 to 04-03. This is acceptable but delays the validation of the own-address computation until the third plan. Consider adding a minimal own-set check in 04-01's gate (e.g., assert the golden file contains 127.0.0.0/8) to catch filter bugs earlier.

**Suggestions:**
- Add a comment in `verify_client.yml` explaining why `client-private-lan` targets the Panel IP and `client-private-node-default` targets the node IP, to prevent future maintainers from "fixing" the apparent inconsistency.
- The plan's `node_lan_errors` filter accepts a domain that is a subdomain of another group's domain as an error (nesting). Ensure the error message names both domains to help the operator identify the conflict.
- Consider adding a container-tier positive case that verifies a valid LAN configuration (e.g., `xvpn_node_lan_cidrs: [10.255.0.0/24]`, `xvpn_node_lan_dns: [{domains: [corp.test], servers: [10.255.0.53]}]`) passes validation without error. The plan mentions this in Task 2 but does not give it a case ID.
- The plan's `xvpn_node_dns_upstreams_resolved` variable is defined in `roles/node/vars/main.yml` with a conditional that checks `xvpn_node_lan_dns | length > 0`. Ensure this variable is not referenced in templates when LAN-DNS is empty, to avoid unnecessary fact gathering.

**Risk Assessment:** LOW-MEDIUM. The plan is well-structured with comprehensive validation and testing. The main risk is the override removal timing, which must be carefully coordinated with 04-02's module guards. The container-tier negative cases provide strong regression protection, and the public-looking own address on node-vm is a strong e2e validation.

---

## 04-04

**Summary:** Plan 04-04 delivers the full VM-tier e2e validation with a LAN host (netns + veth), comprehensive client matrix (LAN-on and LAN-off), stored-profile shape assertions, DNS query log validation, and README documentation. The plan correctly identifies the need for a resolvable-name precondition in the LAN-off leg to prove that routing (not DNS failure) stops the request. The zero-AVC gate and SELinux enforcement are critical for production readiness.

**Strengths:**
- **Comprehensive e2e matrix**: The 16 client negative cases (plus 2 positives) cover all leak paths: own addresses (primary IPv4, public-looking, own LAN IP, own IPv6), loopback, undeclared private, link-local, ULA, domain-based (own, undeclared, localhost), and LAN-off negatives. This is thorough coverage of LAN-03.
- **Resolvable-name precondition**: The LAN-off leg's `/etc/hosts` entry and in-container resolution assert (plan-check W2, W6) prove that the name resolves but routing blocks the request. This prevents vacuous negatives where DNS failure, not routing, stops the request.
- **DNS query log validation**: The `lan-dns-only-internal` check (every query log line ends with `corp.test`) proves D-06: internal servers see only internal names. This is a strong privacy validation.
- **Stored-profile shape assertions**: The `verify_node_panel.yml` extensions verify the exact profile shape in both LAN-on and LAN-off states, including the dns-tag rule order, DNS-DIRECT finalRules, and the absence of `localhost` in DNS servers. This catches Panel mutations and override drift.
- **LAN listener request count**: The journal cursor approach (plan-check W6) deterministically excludes the liveness probe's own GET request, proving that zero client requests reached the LAN listener during the LAN-off leg. This is independent of Xray logs and provides strong evidence.
- **SELinux enforcement**: The zero-AVC gate after LAN traffic (plan-check W5) proves that the LAN access works under SELinux enforcing without policy relaxation. The checkpoint rule for AVC denials is correct security practice.
- **README documentation**: The plan adds comprehensive LAN access documentation, including the closed `.local` behavior, DNS-DIRECT pinning, IPv4-only LAN, and the one-time upgrade PATCH. This is critical for operator understanding.

**Concerns:**
- **HIGH: netns + veth complexity on EL10**: The LAN host setup (netns, veth, multiple IP addresses, systemd units) is complex and has not been executed in the research sandbox (ASSUMED: not executable here). If NetworkManager on EL10 manages the veth despite the unmanaged-devices drop-in, or if firewalld blocks the netns traffic, the stand will fail. The plan's flagged assumptions (A1, A2) acknowledge this, but the risk is real.
- **MEDIUM: LAN-off leg timing and state management**: The LAN-off leg involves multiple plays (LAN off, stored profile, client matrix, routing evidence, LAN on again). If any play fails, the subsequent plays may run in an inconsistent state. The plan's "Restore the scenario profile" play in side_effect.yml mitigates this, but the failure mode should be explicitly documented.
- **MEDIUM: Xray access log branch**: The plan's routing evidence (Task 2) reads `podman logs remnanode` and asserts a `-> BLOCK` line if Xray access lines are present. If the remnanode image does not log access lines (loglevel: warning), this branch is skipped with a NOTICE. This is acceptable but means the routing evidence is not always proven. Consider adding a gate case in the selfsteal gate (04-02) that proves the routing BLOCK log line format, so the VM test can rely on it.
- **LOW: IPv6 LAN host addresses**: The netns setup includes IPv6 addresses (fd00:77::1/::2) for the own-IPv6 and undeclared-ULA negatives, but IPv6 LAN is not supported in v1. This is correct for testing the own-address block, but the plan should clarify that these addresses are for negative testing only, not for IPv6 LAN access.
- **LOW: `getent` fallback to `node -e`**: The plan's in-container resolution probe (plan-check W6) tries `getent` first, then falls back to `node -e "require('dns').lookup(...)"`. This is robust but adds complexity. Ensure the SUMMARY documents which method was used in the CI run.

**Suggestions:**
- Add a pre-flight check in `prepare.yml` that verifies the netns and veth are correctly set up (e.g., `ip netns exec xvpn-lan ip addr show` lists the expected addresses) before starting the listener units. This catches NetworkManager/firewalld issues early.
- Consider adding a gate case in the selfsteal gate (04-02) that verifies the Xray BLOCK log line format for a routing-blocked destination, so the VM test can assert on it confidently.
- The plan's `xvpn-molecule-lan-http.service` binds to `::` (dual-stack) but the LAN host's IPv4 address is 10.77.0.2. Ensure the HTTP listener is reachable on 10.77.0.2:18090, not just on the netns's loopback.
- The README's "LAN access" section should include a troubleshooting subsection for common issues: DNS names not resolving (check resolv.conf), LAN host unreachable (check firewalld zones), and `.local` domains (explain the closed behavior).
- The plan's `verify_node_panel.yml` assertions for the LAN-on profile check `routing.rules[0]` is the dns-tag rule and `routing.rules[1]` is the own BLOCK. Ensure these assertions use `| first` and `| last` or explicit indexing consistently, to avoid off-by-one errors if the rule order changes.

**Risk Assessment:** MEDIUM-HIGH. The plan delivers comprehensive e2e validation but relies on complex netns + veth setup on EL10, which has not been pre-validated. The SELinux enforcing requirement adds another layer of complexity. The resolvable-name precondition and DNS query log validation are strong, but the Xray access log branch may not always provide evidence. The plan is well-designed but requires careful execution and debugging in the CI environment.

---

## Cross-Plan Comparison

**Dependency ordering**: The wave structure (04-01 → 04-02 → 04-03 → 04-04) is correct, with each plan building on the previous. The override removal in 04-03 depends on the module guards in 04-02, which depend on the template branch in 04-02, which depends on the own-address computation in 04-01. The plans correctly identify these dependencies.

**Scope creep**: The plans stay focused on the Phase 4 requirements (LAN-01..04) and do not introduce out-of-scope features. The deferred ideas (variant B, AD sync) are correctly excluded. The README documentation is appropriately scoped.

**Security considerations**: The plans correctly prioritize security: own-address block on every node (D-04), DNS-DIRECT pinning (T-04-17, T-04-18), SELinux enforcing (LAN-04), and comprehensive override guards. The threat models are thorough and the mitigations are layered.

**Performance implications**: The own-address block adds one routing rule and one finalRule to every node profile, which is negligible. The LAN branch adds more rules but the first-match semantics keep the performance impact low. The DNS configuration adds a dns-tag route and DNS-DIRECT outbound, which are evaluated only for DNS queries.

**Overall achievement of phase goals**: The plans collectively achieve LAN-01..04:
- LAN-01: Single inbound on 443, LAN enabled by `xvpn_node_lan_cidrs` (04-02 template, 04-03 validation)
- LAN-02: Access to declared subnets by IP and name (04-02 template, 04-04 e2e)
- LAN-03: No access to own addresses, loopback, undeclared private, link-local, ULA, or names resolving to them (04-01 own block, 04-02 template, 04-03 validation, 04-04 e2e)
- LAN-04: Positive and negative e2e tests in VM tier (04-04)

**Consensus risk assessment**: MEDIUM. The plans are well-designed and thoroughly researched, but the complexity of the DNS configuration (04-02) and the netns + veth setup on EL10 (04-04) introduce real implementation risks. The spike-first approach in 04-02 and the comprehensive testing mitigate these risks, but the execution requires careful attention to detail and debugging in the CI environment.


---

## Consensus Summary

Both reviewers covered all four plans. OpenCode cites concrete `file:line` evidence throughout and independently re-verified every HEAD baseline (13 gate cases, 27 unit tests, 13/4/5 negative markers, the node-vm override); Qwen's review is mostly reasoning over the plan text with few source citations, so its unique concerns carry less weight. Neither reviewer found a design-level flaw; both rate the phase MEDIUM risk, concentrated in 04-02 (DNS shape + guard surface) and 04-04 (VM stand).

### Agreed Strengths
- Spike-first DNS shape with a blocking checkpoint that pre-commits to no fallback is the right handling of the one uncertain Xray behaviour (`*.local`).
- DNS-DIRECT pin (`finalRules` allow DNS set :53, then block all) + module checks + gate case `dnsdirect-pinned` closes the bypass the dns-tag rule opens (T-04-17/18).
- Own-address block on every node with a hard-fail `mandatory` template reference (no silent empty default) and a golden no-LAN profile.
- Non-vacuous LAN-off negatives: in-container resolution precondition, same-leg liveness probe, journal-cursor zero-GET count.
- Wave ordering is genuine; LAN-01..04 each map to concrete tests; no scope creep.

### Agreed Concerns
- **MEDIUM — 04-04 VM stand is the main execution risk (both).** netns + veth + listeners on EL10 have never been executed; OpenCode adds a concrete likely defect: the LAN-off `/etc/hosts` entry written with `lineinfile` (rename → new inode) after remnanode started will not be visible inside the container's bind-mounted `/etc/hosts`, so the in-container resolution precondition can fail for the wrong reason. Fix on paper: write the entry before starting remnanode or restart remnanode (with `wait_connected`) after the edit. Qwen: add a preflight that the netns/veth addresses are up before starting listeners, and confirm the `::`-bound listener answers on 10.77.0.2.
- **MEDIUM — the D-04 order deviation (dns-tag rule before own BLOCK) must stay visible (both).** Document it in the template (comment above the rule) and README so a future override/maintainer does not "fix" it; module guards already enforce it.
- **LOW/MEDIUM — Xray access-log routing evidence is optional (Qwen; OpenCode implicitly via loglevel).** The journal zero-GET check is the mandatory proof; record the NOTICE branch outcome in SUMMARY.

### Divergent Views / Single-Reviewer Concerns Worth Considering
- OpenCode (grounded): **SELinux A1 surfaces only in wave 4** — pull a cheap LAN-path AVC probe into 04-03's already-dispatched node-vm run.
- OpenCode (grounded): **04-01 tracer ships a weaker own set for one commit** (IPv4 + loopback; global IPv6 / `xvpn_public_ip` only in Task 2 GREEN) while Task 1 dispatches node-vm — either note no tier has a global IPv6 or add a temporary coverage assert.
- OpenCode (grounded): **LAN options are public after 04-02 Task 1 but enforced by the module only from 04-03** — one-wave window with no module enforcement for an operator who declares LAN.
- OpenCode (grounded): **IPv6 upstream /128 normalization in the DNS-DIRECT allow set is untested** — add a unit case with an IPv6 nameserver; pin the exact `network`/`port` spellings in the spike notes.
- OpenCode: explicitly restart the client unit after each profile PATCH in the LAN-off/LAN-on transitions; assert the journal cursor is non-empty; `lan.yml` runs twice on a full converge (harmless, note it); NOTICE when LAN is on and `xvpn_public_ip` is empty.
- Qwen: rated 04-04 netns complexity HIGH (OpenCode MEDIUM) — not corroborated as HIGH; treated as the MEDIUM agreed concern above. Qwen also suggests renaming `client-private-lan` → `client-private-panel` for clarity and a README troubleshooting subsection.
