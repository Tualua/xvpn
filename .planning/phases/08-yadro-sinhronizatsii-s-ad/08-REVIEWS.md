---
phase: 8
reviewers: [opencode, qwen]
reviewed_at: 2026-12-15T04:43:41Z
plans_reviewed: [08-01-PLAN.md, 08-02-PLAN.md, 08-03-PLAN.md, 08-04-PLAN.md, 08-05-PLAN.md, 08-06-PLAN.md, 08-07-PLAN.md]
models:
  opencode: "unknown"
  qwen: "unknown"
model_sources:
  opencode: "unknown"
  qwen: "unknown"
---

# Cross-AI Plan Review — Phase 8

<!-- gsd:plan-revision-conflicts:begin -->
## Plan-Revision Conflicts
<!-- gsd:plan-revision-conflicts:end -->

## OpenCode Review

I'll verify the plans' claims against the actual repository before writing the review.
# Cross-AI Plan Review — Phase 8: AD Sync Core (plans 08-01 … 08-07)

I verified the plans' claims against the repository: `plugins/module_utils/lan_rules.py`, `plugins/module_utils/remnawave.py`, `plugins/modules/remnawave_lan_squad_members.py`, `tests/unit/fake_panel.py`, `extensions/molecule/shared/files/xvpn_spike_ldap.py`, `tests/unit/` test fixtures, `galaxy.yml`, and `scripts/check.sh`. Claims I could not check from the repo (remnawave/backend 3.4.11 sources, MS/Samba LDAP behavior) are marked as external claims and treated as such.

**Verification highlights up front (evidence the plans rely on, confirmed in code):**
- F5 is real: `apply_user_lists` assigns `by_tag.get(tag, [])` → sentinel to any `xvpn-lan:*` rule not in the passed lists (`plugins/module_utils/lan_rules.py:225-233`). Plan 08-05's all-tags computation is the correct countermeasure.
- The spike's paged search does treat a missing control as end-of-results (`xvpn_spike_ldap.py:89-91`), so plan 08-02's strictness is a genuine fix, not a restatement (F7).
- `RemnawaveClient` refuses plain http to non-loopback (`plugins/module_utils/remnawave.py:84-85`), reads tokens from files (`:88-96`), and sends `X-Forwarded-For/Proto` headers (`:98-105`) — plans 08-01/08-04 re-implement these correctly on urllib.
- `read_users` in `remnawave_lan_squad_members.py:113-146` matches the loop/guards (repeat-cursor, hasMore-without-cursor, page cap) the plans say to mirror; constants at `:107-110` match the cited `PAGE_SIZE=1000`/`TOTAL_GUARD=200000`.
- `fake_panel.py:156-158` handles **only** `GET /api/users/stream`; the catch-all `_handle` returns `200 {"response": {}}` for any unhandled route (`fake_panel.py:430`). Plan 08-04's requirement to answer unknown `/api/users*` with 404 is therefore necessary and correctly identified.
- `galaxy.yml` `build_ignore` (galaxy.yml:23-32) does **not** exclude `files/` — the plan-08-01 claim that the package ships in the collection tarball is correct (`files/` does not exist yet; 08-01 creates it).
- `scripts/check.sh` runs `unittest discover -s tests/unit -t "$ROOT"` then `echo "unit: OK"` — the 08-07 gate greps a string that actually exists, and new `test_ad_sync_*` files are auto-discovered.
- The 08-04 "regression list" is exactly the set of modules importing `fake_panel` (verified by grep: `test_client`, `test_config_profile`, `test_host`, `test_internal_squad`, `test_lan_squad_members`, `test_node`, `test_node_secret` — 7 of 7).
- `.ansible/collections/ansible_collections/xvpn/remnawave` is a symlink to the repo, so the plan-08-01/08-04 regression commands see edited fakes.

---

## 08-01

**Summary.** Builds the thinnest end-to-end tracer (AD user → reconcile → FakePanel create with `AD_SYNC` marker per D-20, base squads per D-04, `expireAt`), plus the frozen data model, pure helpers, and strict JSON config. Interface-first design is the right call for a 4-plan parallel wave, and the plan explicitly freezes `SyncConfig` attribute names with a per-plan consumer list — excellent cross-plan contract discipline.

**Strengths.**
- Dry-run default is asserted behaviorally (zero write requests in `FakePanel.requests`), not just by mode string; `--dry-run` overriding `apply: true` is tested (SAFE-04, D-13).
- D-20 marker format (`;name=` between guid and off, strict anchored parse, legacy records parse with `name=None`) is consistently threaded through `format_marker`/`parse_marker` and the tracer test expectations.
- Python 3.9 compat is made concrete (regex ISO parsing instead of `fromisoformat`, no `datetime.UTC`) — matches the EL10 target (`python3 3.12` per research STACK).
- The scope note defending 13 files > 10 is honest and correct: the tracer genuinely must cross every layer once.
- Model excludes `shortUuid`/`subscriptionUrl` by construction (D-15) — redaction-by-architecture, not by filtering.

**Concerns.**
- **MEDIUM** — Task 1 is enormous for a single TDD tracer: 8 package modules + 2 fakes + test file, including a urllib Panel client with strict contract parsing and a cursor loop. The plan itself rates confidence `low`. A misstep mid-task leaves the tracer red across many layers at once.
- **MEDIUM** — 08-01's partial `reconcile` specifies the create rule only for the happy path ("valid and not used by any Panel user"). What the 08-01 reconcile does when the name **is** held is undefined — `Finding` kinds and conflict semantics arrive only in 08-03. An interim undefined branch in a module wave-2 plans build against.
- **LOW** — `directory.collect` is written twice (direct members here, full rewrite in 08-02). Deliberate, but it is throwaway work inside an already oversized task.
- **LOW** — The `account_expires` overflow boundary (`2650467743999999991 → None`) is asserted in tests but the plan doesn't pin the exact boundary constant in `names.py`'s spec; the implementer must re-derive it.

**Suggestions.**
- Define 08-01's interim behavior for a held username explicitly (e.g., emit a `Finding("conflict", ...)` placeholder kind that 08-03 later refines) so the create rule is total, not partial.
- Consider splitting the Panel client strict-parse + cursor loop into its own task within 08-01 (it's already half of 08-04's domain).

**Risk Assessment: MEDIUM** — high-value plan, correct contracts, but the single-tracer scope is the phase's biggest execution risk after 08-03.

---

## 08-02

**Summary.** Replaces the tracer's direct-member collect with the production LDAP edge: LDAPS with CA pinning, strict paged bulk read, ranged `member`, client-side BFS recursion with chains for `explain`, and fail-closed aborts. This plan carries ADS-01 and the read half of SAFE-01, and it does so against python-ldap-shaped fakes so unit tests run without the RPM installed.

**Strengths.**
- Fixes a real defect class in the spike: `xvpn_spike_ldap.py:89-91` breaks on "no control" — 08-02 requires exactly one control in **every** response with a mutation guard test (`test_missing_control_aborts` explicitly says the spike behavior must fail the test). Verified the spike shortcut exists; the fix is warranted.
- Ranged `member` handling covers both Samba (plain attribute) and AD (`member;range=a-b`) with a non-advancing-range guard and case-insensitive key matching (F6) — matches the MS-ADTS behavior cited in research.
- Exception mapping by `type(exc).__name__` is a clean seam: product code runs unmodified in tests without `import ldap`; the lazy import inside `connect()` is enforced by an acceptance grep (`grep -cE '^(import ldap|from ldap)' … EXPECT==0`).
- D-19 fail-closed (unreadable member → abort, FSP skipped with warning) is tested with a mutation guard; empty-VPN-group abort (D-10) correctly counts disabled users as members before deciding emptiness.
- TLS option ordering (CA/DEMAND before bind, `NEWCTX` last, `PROTOCOL_MIN` via `getattr` per A2) mirrors `_connect` in `xvpn_spike_ldap.py:104-114` and adds the protocol floor safely.

**Concerns.**
- **MEDIUM** — Assumption A1 (paged control present in every response, including the final empty-cookie page) gates the whole SAFE-01 read path, and its proof is deferred to Phase 9 e2e. If Samba omits the control on the last page, **every** production run aborts — the strictness inverts into a self-inflicted outage. The plan is honest about this, but nothing in Phase 8 forces early discovery; the risk is discovered only when Phase 9 touches a live DC.
- **LOW** — Depth cap 32 aborts rather than warns; consistent with fail-closed, but a legitimate deep nesting (>32) becomes a total outage of sync. A warning-at-depth with abort at a much higher bound would be gentler while still cycle-safe (the `visited` set already terminates cycles).
- **LOW** — Tasks verify only their own test file; wave-wide regression is deferred to 08-06 Task 3. Correct given parallel edits, but a fake_ldap.py contract change by 08-02 can silently break 08-03/08-05 fixtures until wave 3.
- **LOW** — `MAX_PAGES = 1000` (page cap) is generous; with `page_size ≤ 1000` the cap allows ~10⁶ users. Harmless, just note it differs in spirit from the module's tighter `TOTAL_GUARD`-derived cap (`remnawave_lan_squad_members.py:109-110`).

**Suggestions.**
- Add a task to 08-02 (or a note binding Phase 9) that the **first** Phase 9 e2e must probe A1 before any timer is enabled — make the dependency explicit rather than incidental.
- Record in the SUMMARY that `read_users()` returns original-DN-keyed entries and that `collect` re-indexes by `normalize_dn`, since 08-03's ownership logic depends on that shape.

**Risk Assessment: MEDIUM** — technically the best-grounded plan (all key claims verified in repo code); residual risk is concentrated in the A1 e2e assumption.

---

## 08-03

**Summary.** The pure `reconcile` core: ownership, conflicts, collisions, lifecycle (L1–L9), exact squads, `expireAt` with the D-17 clamp, rename with D-18/D-20 semantics, the POST gate, fallback actions, and `Decision` records for `explain`. This is the phase's brain and its densest plan.

**Strengths.**
- The D-20 rename trigger (marker `name=` vs normalized AD name, **never** the Panel username) is precisely specified and mutation-guarded (`test_panel_renamed_no_writes`: guard fails if the code compares the AD name to the Panel username). Verified this is consistent with ADS-02's current wording in `.planning/REQUIREMENTS.md`.
- The POST gate ("no DELETE without a guaranteed POST") closes the worst D-18 hazard: a rename whose POST 409s after a successful DELETE leaves a guid recordless. The name-holder rule (`freed` computed from this plan's own delete actions; renames never free names in-plan) makes swap cycles **hold** instead of thrash — a genuinely fail-safe design, matching the recorded user guidance.
- Freeze-before-term ordering (`test_frozen_expired_term_no_delete`: D-05 freeze evaluated before D-07 term rule) with an explicit control case — this is exactly the kind of rule-interaction test that prevents silent mass behavior.
- Determinism (KIND_ORDER + username) and idempotence (`reconcile(ad, project(panel, plan, now), now, cfg)` yields no actions) are tested on a mixed scenario; `project()` enabling that check is well-conceived.
- The whole-second comparison discipline plus ±1 s boundary tests on the delete term, `off > now` clock-skew, and `N=0` covers Pitfall 6 thoroughly.

**Concerns.**
- **MEDIUM/HIGH** — Complexity concentration. The rename/fallback/name-holder/POST-gate interactions span three must_haves truths that are each paragraphs long, and the executor side lives in 08-06. The `fallback` mechanism (identical writes whether reconcile held the rename or the executor skipped it, built by one shared helper) is elegant but is the hardest thing in the phase to implement correctly; the 100k-token/low-confidence estimate is likely optimistic. The mitigation (table tests + mutation guards + 08-06 executor proofs `test_rename_skipped_applies_fallback`, `test_rename_chain_held_executor`) is real, but the *specification* itself is at the edge of what a single implementer holds in their head.
- **MEDIUM** — `project()` ignores `fallback` ("the projection assumes the rename lands"), so `test_idempotent_projection` never exercises the fallback-executed end state. Next-run convergence after fallback is covered in 08-06 (`test_rename_skipped_applies_fallback` third-run assertion), but there is no pure-core test that `reconcile` after a fallback-executed state is action-free — the guarantee is only integration-level.
- **LOW** — `test_gate_failed_rename_still_enables` requires a record holding a squad uuid absent from the Panel — a state only reachable by squad deletion in the Panel. Realistic but rare; fine as a gate test, just note the gate's practical trigger surface.
- **LOW** — The rename expireAt rule ("old Panel value only if in `(now, now+60s]`, else clamp") interacts with whole-second serialization: an old value at `now + 0.5 s` serializes to `now` and fails the gate, silently holding the rename. Behavior is safe (hold + finding), but non-obvious; worth a comment-level note in the payload contract.
- **LOW** — `panel_by_name` blocks a create on **any** holder including `held_manual` records inside their term — correct per D-05/D-06, and tested (`test_create_blocked_by_owned_holder`), but it means a manually-disabled user's name permanently reserves a normalized username. Documented consequence, worth surfacing in docs (Phase 9 ADOP-07).

**Suggestions.**
- Extract the rename decision into a named pure function with its own mini truth-table in the module docstring; the plan text is the last place this logic should live.
- Add one pure-core test: `reconcile` over a panel state emulating "fallback was executed" (DISABLED→ACTIVE, off cleared, old name kept) produces only the rename, nothing else — closing the projection gap above.
- Consider asserting in `test_rename_recreates_same_guid` that no two rename actions in one plan share a target username (implied by the name-holder rule but not directly asserted).

**Risk Assessment: MEDIUM-HIGH** — indispensable and well-specified, but the spec density itself is the risk; the heaviest plan in the phase.

---

## 08-04

**Summary.** Completes the stdlib Panel client (users CRUD/actions, profiles, strict parsing, GET-only retry) and makes `FakePanel` faithful to 3.4.11 user semantics (F1–F4) with failure injection.

**Strengths.**
- Client-side no-op refusal (`disable_user(id, "DISABLED")` raises without a request) directly encodes F2 and keeps the runner honest; the fake answers a direct repeated disable with an error so a regression to unconditional calls fails both layers.
- The fake encodes F1 (PATCH status only two transitions) and F3/F4 (past `expireAt` → 400; EXPIRED + future expireAt → ACTIVE) as **executable** contract documentation — a PATCH-status disable implementation cannot pass `test_disable_expired_user` and `test_patch_status_noop_in_fake` simultaneously.
- Fixing the catch-all 200 for unknown `/api/users*` routes (`fake_panel.py:430` currently returns `200 {"response": {}}` for everything unhandled) removes a whole class of silently-passing buggy-client tests.
- The regression verify list is provably complete: I grepped, and the 7 modules listed are exactly the 7 files importing `fake_panel`.
- Leak discipline: canary tests over `str()`/`repr()` of every error type; error text built from `errorCode`/`message` only, truncated; URL path only for connection errors (mirrors `remnawave.py:130-134`).

**Concerns.**
- **MEDIUM** — `FakePanel` is shared infrastructure for all v1.0/v1.1 module tests; 08-04 changes dispatcher semantics (new POST/PATCH/DELETE handlers, 404 for unknown users routes, default `expire_at` on `seed_user`). The plan correctly enumerates and re-runs all dependents, and `seed_user`'s call shape is preserved, but the added default `expireAt` field changes every streamed user payload — if any existing module test asserts an exact user dict, it breaks. The enumerated regression run will catch it; just budget for fixing those assertions inside 08-04.
- **LOW** — `delete_user` success on "HTTP 200 with any JSON body" rests on A9 (unverified DELETE response shape). Acceptable; flag for the Phase 9 VM pass.
- **LOW** — HTTPS/`ssl.create_default_context(cafile=...)` path is untested in the unit tier (FakePanel is http); consistent with the phase's no-real-TLS scope, but the `panel_ca_file` config key ships untested until Phase 9.
- **LOW** — `retry_status(n, status)` + `fail_on` give two overlapping injection mechanisms; the plan notes `fail_on` doesn't consume unrelated requests (unlike `fail_next`), but the coexistence rules deserve one clarifying sentence in the fake's docstring.

**Suggestions.**
- Add an explicit test that `users_stream`'s `tag` filter, when used, still returns all fields the strict parser requires (the research notes the sync needs **all** users anyway; make the unused filter can't-mislead).
- Consider having `create_user`'s returned `PanelUser` be cross-checked against a follow-up `read_users()` in one test — the strict parser sees two different response shapes (single vs stream item).

**Risk Assessment: LOW-MEDIUM** — well-scoped, verified regression surface, faithful fake; the only real exposure is collateral damage to shared test infrastructure.

---

## 08-05

**Summary.** The profile layer: load the one shared `lan_rules.py` by path (no vendored copy), compute desired user lists for **every** `xvpn-lan:*` rule (F5 protection), and decide changed/unchanged purely.

**Strengths.**
- The F5 countermeasure is correctly derived from the verified code path (`lan_rules.py:232`: `by_tag.get(tag, [])` → sentinel for unlisted tags): lists are computed for all rule tags, and unknown/ambiguous squads **keep their current list** with a warning rather than being sentinel-wiped.
- Two strong negative guards: `git ls-files --error-unmatch files/xvpn_ad_sync/lan_rules.py` must fail (no vendored copy committed), and `git diff --name-only HEAD -- plugins/module_utils/lan_rules.py | wc -l` under `pipefail` must be 0 (shared file untouched). Both are executable, not aspirational.
- The parity test (sync's `desired_profile` equals a direct `lan_rules` load on the same fixtures) is the operational form of LSQ-06.
- `CANDIDATES` path arithmetic is correct: `Path(__file__).resolve().parents[2]` from `files/xvpn_ad_sync/rules.py` lands at the repo root.
- `ProfileChange` carries no config content (Reality keys, D-15) — consistent with the threat model.

**Concerns.**
- **MEDIUM** — Port-suffixed rules: `build_squad_blocks` emits `xvpn-lan:<tag>#2…` for multi-port-group squads (`lan_rules.py:160-164`), and `rule_tag_squad` strips the suffix (`:195-198`), so multiple rules share a base tag. `apply_user_lists` writes the same list to all of them (keyed by base tag), so the F5 branch's `next(r["user"] ...)` sampling the first rule is *currently* safe — but no test in the behaviors exercises a `#2` rule, and the safety depends on an invariant of `apply_user_lists` rather than on the sync's own logic. One fixture with a ports-suffixed squad would lock this down.
- **LOW** — `MEMBER_CEILING` (defined `lan_rules.py:24`, warned at `remnawave_lan_squad_members.py:230-233`) is not surfaced by the sync; a huge AD-driven squad silently exceeds the ceiling the playbook warns about. ADOP-07 documents the 1000 limit in Phase 9, but a cheap warning here would keep playbook and sync observability symmetric.
- **LOW** — The ambiguous-squad warning keeps the current list, but "current" for a sentinel rule maps to `[]` before `apply_user_lists` — correct (the mapping is explicitly specified), just subtle; the `test_missing_squad_keeps_rule` sentinel sub-case covers it.

**Suggestions.**
- Add `test_port_group_rules_share_list`: a squad with two port groups (`#1`/`#2` rules) gets the identical computed list in both rules and `changed` detection works.
- Add the `MEMBER_CEILING` warning to `ProfileChange.warnings` when `len(unique ids across tags)` exceeds it.

**Risk Assessment: LOW** — small, pure, and guarded by executable negative tests; the only gap is the untested `#k`-rule interaction.

---

## 08-06

**Summary.** The production runner: read-all → validate → reconcile → ordered writes (delete, rename, create, disable, enable, update) → profile PATCHes, with pair ordering that survives partial failure, fatal-stop semantics, executor-level name guard, dry-run parity, and the D-11 no-threshold proof.

**Strengths.**
- The abort-before-write tests assert **zero** non-GET requests in `FakePanel.requests` — the strongest possible formulation of SAFE-01, and the ordering is enforced structurally (reads → validate → reconcile → writes), with a mutation guard that "validating after the first write must fail."
- Pair ordering (stamp→disable, enable→clear) plus the convergence tests (`test_disable_pair_fails_second`, `test_enable_pair_fails_second`) directly address Pitfall 4, including the crucial negative property: a crash can never produce DISABLED-without-off (the state that looks like a manual stop-crank and never returns, per L3/D-06).
- The executor name guard is the missing half of 08-03's name-holder rule: reconcile's guarantees hold only if a failed freeing-delete doesn't release the executor to POST anyway. `test_rename_after_failed_delete_skipped` and `test_create_after_failed_delete_skipped` (with next-run convergence) close it, and `test_rename_skipped_applies_fallback` proves the fallback end-to-end (T-08-41).
- `test_no_threshold` (50 simultaneous leavers, all disabled in one run) is an executable record of the D-11 decision — the absence of SAFE-02 is itself tested.
- Profile step: re-read users after user writes, re-read the profile immediately before PATCH, exactly one PATCH per changed profile, invariant problems block the PATCH, fatal stop skips the profile step entirely (no PATCH after a dead token). All match C6/ADS-08.
- This plan hosts the wave-wide `test_ad_sync_*` regression — the right place, since wave 2 is complete here.

**Concerns.**
- **MEDIUM** — The executor's name guard depends on a run-local ledger of successfully deleted ids combined with the pre-read `panel_users_by_id`; correctness requires that *no other* path can free a name mid-run (e.g., a rename's DELETE freeing its old name for a later create). The truths say "a rename never frees a name for another action in the same plan" (reconcile side) and the guard checks holder-deleted-by-`delete`-outcome — but the interplay of a *performed* rename's DELETE with a later create targeting the renamed-away name is not explicitly tested. Unlikely (reconcile wouldn't plan it), yet this is exactly the seam where the two layers' invariants must agree.
- **MEDIUM** — Dry-run profile parity compares "planned profile changes equal the apply run's patched profiles (names and added/removed)." Projection uses synthetic ids (`max+1`); if the Panel assigns different ids for concurrent creations, added/removed lists differ. Single-process fake makes this moot in tests, but the parity claim is weaker than it reads for real concurrent Panels; a sentence acknowledging id-skew in dry-run reports would prevent operator confusion.
- **LOW** — `counters.conflicts` lumping `panel_renamed` in with hard conflicts is defensible (operator must look) but muddies the D-16 counter semantics Phase 9 forwards to the webhook; document the composition in the report.
- **LOW** — `test_profile_reread_before_patch` needs a mutation hook mid-run; the plan routes new hooks to a local FakePanel subclass in the test file (since `fake_panel.py` belongs to 08-04) — good ownership discipline, slightly awkward mechanics.

**Suggestions.**
- Add `test_created_name_not_reused_by_later_create`: a rename performed early in the run whose old name is the target of a later create must show the create skipped (guards the run-local ledger invariant above).
- Document in `RunResult`/report that dry-run `added/removed` id lists use projected ids.

**Risk Assessment: MEDIUM** — the integration plan where all wave-2 contracts meet; the specified tests are the right ones, but the executor ledger is subtle enough to warrant the extra test above.

---

## 08-07

**Summary.** The CLI (`run`/`explain`), exit codes 0/1/2/3/4, text + `--json` reports with the D-16 schema, control-character escaping, the abort-report contract Phase 9 consumes for the webhook, a leak-canary sweep over every output path, and one-to-one scenario tests for ROADMAP Phase 8 success criteria 1–5.

**Strengths.**
- SAFE-04 is enforced at the CLI surface, not just the config: no flag can enable writes (argparse rejection of `--apply`/`--force`/`--no-dry-run` is tested), and `explain` always calls `run(..., dry_run=True)` (enforced by an acceptance grep).
- The abort contract (exit 3, one stderr line, `--json` object with `exit_class: "abort"`, zeroed counters) is precisely the seam Phase 9's webhook needs (ADOP-03/D-10), and `test_abort_json` asserts the full object shape plus "FakePanel requests all GET."
- Leak canaries are runtime-generated (`secrets.token_hex`) — consistent with `scripts/check.sh`'s own secret-scan design (assembled key names, runtime random values), so the tests won't trip the repo scan.
- Scenario tests map 1:1 to ROADMAP SC1–5 and the task instruction is exemplary: if the product diverges from a criterion, **stop, keep the failing sub-case, and record a deviation** rather than weakening the assertion — this protects the phase gate from quiet erosion.
- The verify chain ends with the real project gate (`bash scripts/check.sh`, grep `unit: OK`) — and I confirmed `scripts/check.sh` actually emits that marker after the unittest discovery line.

**Concerns.**
- **LOW** — `explain` for a name that is neither an AD user nor a Panel user prints "not found" and exits 0. Reasonable for a diagnostic, but an operator typo then looks identical to a clean state at a glance; consider exiting 0 but with a distinctive marker the playbook report can surface.
- **LOW** — `XVPN_AD_SYNC_DEBUG=1` tracebacks may print local variables containing usernames (permitted, D-15) but the plan doesn't state that tracebacks must still exclude secrets caught in exception args; the canary sweep covers `run`/`explain`/abort/failed-write paths — with DEBUG on, exception chains could carry `PanelError` text (already canary-clean) but also `ConfigError` text (path-only, clean). Probably fine; one sentence in the task would make it airtight.
- **LOW** — Scenario tests duplicate fixtures from runner/CLI tests; drift risk as later phases evolve fakes. Acceptable for a phase-gate file.
- **LOW** — `render_abort` includes `mode`; for an abort during `explain`-style reads the mode value needs a defined default (dry-run) — minor spec gap.

**Suggestions.**
- Specify `mode` for `render_abort` when the abort precedes mode determination (default `"dry-run"`).
- Add one canary assertion with `XVPN_AD_SYNC_DEBUG=1` set and a forced unexpected exception.

**Risk Assessment: LOW** — a well-bounded surface plan whose verification (unit glob + full `check.sh`) genuinely gates the phase.

---

## Cross-Plan Comparison

- **Dependency ordering:** Sound. 08-01 is the interface-freezing root; wave-2 file ownership is disjoint and verified from the `files_modified` lists (08-02: `directory.py`+`fake_ldap.py`; 08-03: `reconcile.py`+`model.py`; 08-04: `panel.py`+`fake_panel.py`; 08-05: `rules.py`+`profiles.py`). The only shared-in-wave file is `tests/unit/fake_panel.py` (08-04 sole owner after 08-01) and `fake_ldap.py` (08-02 sole owner). The wave-wide regression correctly lands in 08-06 Task 3.
- **Requirement coverage:** All 12 phase requirements map to ≥1 plan with named tests (ADS-01→08-02; ADS-02/07→08-01+08-03; ADS-03/06→08-03; ADS-04/05→08-03/04/06; ADS-08→08-05/06; SAFE-01→08-02/04/06; SAFE-03→08-03/06; SAFE-04→08-01/06/07; ADOP-05→08-03/07). ROADMAP SC1–5 each have a dedicated scenario test in 08-07. No gaps found.
- **Research integration:** The five backend findings (F1–F5) are not just cited — each is enforced by an executable fake behavior or a mutation-guarded test (F1/F2/F4 in FakePanel; F3 in the clamp + gate; F5 in 08-05's all-tags rule; F6/F7 in 08-02). This is the strongest aspect of the plan set.
- **Consistency of the cross-plan contracts:** `SyncConfig` attributes, `Action.fallback`, the executor signature `execute(action, panel_users_by_id)`, and `PanelState.squads` as the `profiles.py` argument type are all explicitly pinned with consumer lists. Residual seam risks: the 08-06 run-local deletion ledger vs. reconcile's name-holder rule (see 08-06 concerns), and the A1 paged-control assumption that 08-02's SAFE-01 strictness and any live Samba must agree on.
- **Scope discipline:** The plans resist the phase's temptations well — no webhook (Phase 9), no threshold logic (D-11 recorded as a *test*), no version check (D-12, strict parsing instead). The one place complexity concentrates is rename/fallback (08-03/08-06), and that complexity is user-mandated (D-18/D-20), not planner gold-plating.

## Overall Risk Assessment: **MEDIUM**

- The architecture (pure core + thin edges + shared `lan_rules`, single-copy by path) is verifiably grounded in the actual code, and the verification style — mutation guards, zero-write abort assertions, executable negative guards (`git ls-files`, `git diff | wc -l`), leak canaries — is above the bar for this kind of dangerous-lifecycle code.
- The risk is concentrated in two places: (1) **08-03/08-06's rename machinery**, where specification density and the reconcile/executor invariant seam make implementation errors likely even with good tests; (2) **08-02's A1 assumption**, where the phase can end "green" on fakes while production correctness hinges on an unproven Samba behavior deferred to Phase 9.
- Recommended before execution: define 08-01's interim held-name behavior; add the two cheap tests flagged (08-05 `#k` rules; 08-06 rename-frees-name guard); and write the Phase 9 A1 probe into the roadmap as a hard gate before any `apply: true` timer ships.


---

## Qwen Review

Now I have sufficient evidence. Here is the review:

---

# Phase 8 Plan Review: Ядро синхронизации с AD

## 08-01

### Summary
Plan 08-01 establishes the foundational package structure, data model, pure helpers, strict JSON config, and a tracer that proves one AD user flows end-to-end into a fake Panel. The plan is exceptionally well-specified with precise acceptance criteria, mutation guards, and a clear interface contract for wave-2 plans. The scope note acknowledging 13 files > 10 threshold is honest and justified.

### Strengths
- **Interface-first design**: `model.py` frozen dataclasses lock the contract before wave-2 parallel work begins, preventing cascading rework
- **SyncConfig flat attributes** are carefully enumerated with consumer plans listed (`08-02` uses `ldap_uri`, `ldap_ca_file`, etc.), making cross-plan dependencies auditable
- **`desired_squads(guid, ad, cfg, squads)`** as a single helper shared by create and update (D-04) is verified by `test_created_lan_member_gets_union` with a mutation guard — this prevents the most likely integration bug
- **D-20 marker format** (`ad:guid=<g>;name=<name>[;off=<iso>]`) with strict anchored regex and `parse_marker` returning a NamedTuple including `name` is well-designed for the rename logic of 08-03
- **`normalize_dn`** specification (RFC 4514 with canonical re-escaping) is precise enough to implement directly
- **Secret handling**: `read_secret` rejects empty files (F8), `secret_file_warnings` checks `st_mode & 0o077`, secrets never stored in `SyncConfig` — verified against `remnawave.py:89-97` pattern
- **No Ansible imports**: acceptance criterion `grep -rlE '^(from|import) ansible' files/xvpn_ad_sync` with mutation guard is excellent

### Concerns
- **LOW**: `panel.py` `read_users()` in this plan only implements `create_user` — the full user stream loop with guards is specified but the tracer test doesn't exercise pagination. The first real pagination test comes in 08-04. This is acceptable for a tracer but means the stream loop code is untested until wave 2.
- **LOW**: `directory.py` in this plan only does direct member resolution (no recursion). The `collect()` function will be substantially rewritten in 08-02. The plan acknowledges this but the tracer test's `FakeDirectory` must be compatible with both the simple and recursive `collect` — the source protocol docstring helps, but there's a risk of the 08-01 `collect` being dead code after 08-02.
- **LOW**: `parse_panel_iso` must handle Python 3.9 which lacks `datetime.fromisoformat` with `Z` suffix support. The plan correctly specifies regex-based parsing, but the regex isn't given — implementers must be careful with fractional seconds of varying length.

### Suggestions
- Consider adding one pagination test to the tracer (even 2 pages) to catch stream loop bugs early rather than waiting for 08-04
- The `PanelUser` dataclass deliberately omits `shortUuid`/`subscriptionUrl` (D-15) — add a comment in `model.py` explaining why, so future implementers don't "helpfully" add them

### Risk Assessment
**LOW** — The plan is a solid foundation. The interface contracts are precise, the tracer covers the critical path, and the acceptance criteria with mutation guards are thorough.

---

## 08-02

### Summary
Plan 08-02 implements the production LDAP edge: LDAPS with CA verification, strict paged search, ranged `member` reads, client-side recursive group expansion with cycle protection, and fail-closed aborts. The two-level fake design (FakeDirectory for scenarios, FakeConn for python-ldap API shape) is well-justified by the constraint that tests must run without `python3-ldap` installed.

### Strengths
- **Strict paging** (F7): every response must carry exactly one paged control; absence = abort. This directly fixes the spike's unsafe behavior at `xvpn_spike_ldap.py:89-91` (`if not cookies or not cookies[0]: break`)
- **Ranged member** (F6): handles both `member` (Samba) and `member;range=a-b` (AD) with case-insensitive attribute matching and non-advancing range detection
- **Exception mapping by `type(exc).__name__`** (Pattern 7): allows fakes to raise same-named classes without `import ldap` — verified workable against `test_spike_ldap.py:46-68` FakeConn pattern
- **Chain recording** for `explain`: BFS guarantees shortest chain, `visited` on normalized DNs prevents cycles, `MAX_DEPTH=32` prevents pathological nesting
- **Empty VPN group aborts** (D-10) while empty LAN group only warns — correct asymmetry
- **`foreignSecurityPrincipal` skip with warning** (D-19) — correct cross-domain handling

### Concerns
- **MEDIUM**: `MAX_PAGES = 1000` and `MAX_RANGE_STEPS = 1000` are plan constants but the actual `PAGE_SIZE` comes from config (default 500, max 1000). With 1000 pages × 1000 page_size = 1M users max. The `TOTAL_GUARD = 200000` from `remnawave_lan_squad_members.py:109` is a Panel-side guard; the LDAP side has no equivalent documented ceiling. If AD has >1M entries in the search base, the plan silently truncates at MAX_PAGES with an abort — this is correct behavior (fail-closed) but the error message should be clear.
- **LOW**: The plan says "referral entries (dn None) in the bulk search are dropped and counted into one warning" but doesn't specify what happens if *all* entries are referrals. This would result in an empty user index, which would then trigger the empty VPN group abort — correct but potentially confusing error message.
- **LOW**: `FakeConn` base searches by normalized DN — but the product code's `read_entry(dn)` passes the original DN text. The normalization must happen inside `FakeConn` or `read_entry` must normalize before calling `search_ext`. The plan doesn't specify which side normalizes for base searches.

### Suggestions
- Add a test where `MAX_PAGES` is exactly reached with a final empty cookie (boundary case mentioned in must_haves but easy to implement wrong)
- Document in `directory.py` that `read_entry` should pass the original DN to `search_ext` (LDAP is case-insensitive for DN comparison but the server expects the original form)

### Risk Assessment
**LOW** — The plan faithfully implements the research findings (F6, F7) and the spike's patterns. The fail-closed design is consistent throughout.

---

## 08-03

### Summary
Plan 08-03 is the most complex plan in the phase — it implements the full pure `reconcile` core with ownership, conflicts, name collisions, lifecycle (leave/delete/return), rename with fallback, exact squad membership, expireAt clamping, and Decision records. At ~100k estimated tokens and 51+ tests, this is appropriately the largest plan.

### Strengths
- **D-20 rename trigger** is precisely specified: only `marker name=` vs normalized AD name triggers rename; Panel username edits produce `panel_renamed` finding with zero writes. This is verified against the threat T-08-40 (admin edit rotating subscription links)
- **Name-holder rule** (D-05 revision): `freed` set from `delete` actions computed before naming decisions; swap cycles held by default; rename never frees a name for another action in the same plan — this closes T-08-37
- **Rename fallback** (`Action.fallback`): emitted renames carry the held-path actions for the executor to apply when the rename is skipped — this closes T-08-41 (returning user stuck DISABLED)
- **POST gate** (`post_payload_problems`): every create/rename payload validated before entering the plan; gate-failed rename held like rename_blocked with enable still proceeding — closes T-08-39
- **D-05 freeze evaluated before D-07 term rule**: `test_frozen_expired_term_no_delete` ensures name-invalid/colliding guids don't get deleted even when their off= term expired — critical safety ordering
- **`project(panel, plan, now)`** for idempotence verification — excellent design for testing convergence
- **Decision records** with `squads_why` mapping squad name → (group DN, chain) pairs — directly serves ADOP-05 `explain`

### Concerns
- **HIGH**: The rename semantics are extremely complex (held renames, fallback, POST gate, name-holder rule, D-05 freeze, D-20 marker name, panel_renamed, legacy backfill). The interaction matrix has ~8 orthogonal conditions. While each has a test with mutation guard, the *combinatorial* space is large. **Recommendation**: add a property-based test or fuzz test that generates random Panel+AD states and verifies: (a) no action targets a deleted id, (b) reconcile on project(plan) is idempotent, (c) no secret leaks through actions. This catches interaction bugs that scenario tests miss.
- **MEDIUM**: The plan specifies `KIND_ORDER = ("delete", "rename", "create", "disable", "enable", "update")` but the interaction between rename ordering and the `freed` set is subtle. A rename's DELETE sorts before a create that needs the name, but the plan says "a rename never frees a name for another action in the same plan" — this means the `freed` set only includes `delete` actions (kind=`delete`), not rename DELETEs. This is correct but must be implemented precisely; a mutation guard should verify that removing the rename-from-freed exclusion breaks the test.
- **MEDIUM**: `expire_clamped` uses `now + 60s` but the plan acknowledges "a POST sent later in a long run may reach the Panel after that value has passed." For a run with thousands of users, the time between `now` injection and the actual POST could exceed 60s. The plan accepts this tolerance, but it should be documented as a known limitation for the operator.
- **LOW**: The `managed_squads` computation resolves squad names through `panel.squads`. If a squad name in the config doesn't exist in the Panel, the runner's `validate()` catches it — but reconcile must not crash on unknown names. The plan says "skip them" but doesn't specify the behavior precisely.

### Suggestions
- Add a randomized property test (even 100 iterations) verifying the three invariants above
- Consider adding a `run_duration_seconds` field to the report so operators can see if 60s clamp is at risk
- Add a test where `now` is exactly `off + N days` (boundary) — the plan mentions it but the exact semantics (>= vs >) should be locked

### Risk Assessment
**MEDIUM** — The plan is brilliantly specified but the complexity of the rename/lifecycle/ownership interaction is at the edge of what scenario tests can cover. The mutation guards help but don't replace combinatorial testing.

---

## 08-04

### Summary
Plan 08-04 completes the Panel client with full user lifecycle (PATCH, actions, DELETE), strict parsing, GET-only retry, and extends FakePanel with 3.4.11-faithful behavior (F1-F4). The plan correctly identifies the critical finding that `PATCH status: DISABLED` is a no-op for EXPIRED/LIMITED users.

### Strengths
- **F1 fidelity**: FakePanel reproduces the exact 3.4.11 status transition rules (`ACTIVE <- non-ACTIVE`, `DISABLED <- ACTIVE` only) — verified against `users.service.ts:140-180` per research. A `PATCH status` implementation of disable would fail `test_disable_expired_user`
- **F2 enforcement**: `disable_user(id, "DISABLED")` raises `ValueError` without sending a request; FakePanel returns `USER_ALREADY_DISABLED` on direct repeated disable — double protection
- **F3 enforcement**: `expireAt` in past → 400 with errorCode A033 — verified against `update-user.command.ts` refine
- **F4 enforcement**: EXPIRED + future expireAt → ACTIVE automatically — verified against `users.service.ts:195-206`
- **GET-only retry**: `RETRY_STATUSES`, `RETRY_DELAYS`, `Retry-After` cap at 30s, injectable `sleep` — correct design
- **Leak-free errors**: canary tests for token, shortUuid, subscriptionUrl in `str()`/`repr()` of every error type
- **`fail_on` hook**: more precise than `fail_next` — matched by method + path prefix, consumed per match

### Concerns
- **MEDIUM**: The current `FakePanel._handle` dispatch at `tests/unit/fake_panel.py:430` falls through to `return self._send(200, {"response": {}})` for unhandled routes. Plan 08-04 says "every other `/api/users` path or method -> 404" but this requires changing the fallthrough behavior. If the fallthrough is changed globally, it could break existing tests (e.g., `test_lan_squad_members.py` tests that hit `/api/system/metadata` which is handled before the fallthrough, but other tests may rely on the 200 fallthrough for unknown routes). **Recommendation**: scope the 404 to `/api/users*` paths only, keeping the global fallthrough for backward compatibility.
- **LOW**: The plan adds `tag` filter to `users/stream` but the sync's `read_users()` reads ALL users (not filtered by tag). The filter is for test convenience. This should be documented to avoid confusion.
- **LOW**: `patch_profile` sends `{uuid, config}` — the plan should verify that the existing `seed_profile` / `_profiles_request` PATCH handler at `tests/unit/fake_panel.py:102-112` correctly handles the sync's usage pattern (full config replacement).

### Suggestions
- Add a test that verifies existing `test_lan_squad_members.py` and other FakePanel consumers still pass after the 404 change (the plan has a second verify command for this — good)
- Document that `fail_on` with `times=1` consumes one matching request, not one request of any kind

### Risk Assessment
**LOW** — The plan is well-scoped and the FakePanel extensions are faithful to 3.4.11. The backward compatibility concern is manageable.

---

## 08-05

### Summary
Plan 08-05 implements the profile computation layer: loading the shared `lan_rules.py` by path, computing desired profiles with F5 protection, and detecting changes. This is the smallest plan (55k tokens, 2 tasks) and the most straightforward.

### Strengths
- **F5 protection**: lists computed for EVERY `xvpn-lan:*` rule, not just sync-managed squads — directly verified against `lan_rules.py:225-232` (`by_tag.get(tag, [])` returns empty for missing tags → sentinel overwrite)
- **No vendored copy**: `rules.load()` searches package-local then repo path; `git ls-files --error-unmatch` acceptance criterion ensures no copy is committed — verified against `galaxy.yml` which does NOT list `files/` in `build_ignore` (so it ships in the tarball, as intended for Phase 9 image build)
- **Parity test**: sync result equals direct `lan_rules.py` call on same fixtures — this is the LSQ-06 proof
- **Missing/ambiguous squad handling**: keeps current rule list with warning instead of crashing — correct fail-safe behavior
- **`invariant_problems` check**: desired config validated before PATCH — prevents broken profiles

### Concerns
- **LOW**: The plan says `squads` parameter is `PanelState.squads` (dict name → Squad) but `desired_profile` builds a name→uuid map internally. If two squads have the same `squad_tag(name)` (which `squad_tag` prevents with ValueError), the behavior is undefined. The plan handles this as "ambiguous" — correct.
- **LOW**: `ProfileChange` carries `added`/`removed` per rule tag as sorted id lists. For large squads (1000 members), this could be verbose in the report. The plan correctly says the report prints only counts, not the full lists.

### Suggestions
- None significant — this is a clean, well-scoped plan

### Risk Assessment
**LOW** — The plan directly implements the research's Pattern 6 with verified code references.

---

## 08-06

### Summary
Plan 08-06 assembles the full run pipeline: read → validate → reconcile → ordered execution → profile step. It implements the ApplyExecutor with all six action kinds, the name guard, rename fallback execution, partial-failure recovery, and dry-run parity.

### Strengths
- **Write order**: `delete → rename → create → disable → enable → update → profiles` — verified against research Pattern 2 ordering rationale (delete frees names for rename, rename frees names for create)
- **Pair ordering**: disable = PATCH description (stamp `off=`) THEN POST disable; enable = POST enable THEN PATCH (clear `off=`) — closes Pitfall 4 (crash mid-pair leaving DISABLED without off)
- **Name guard**: shared by create and rename; checks `panel_users_by_id` for holder, allows only if holder was successfully deleted earlier in this run — closes T-08-38
- **Rename fallback execution**: when name guard skips or DELETE fails non-fatally, fallback actions run on old id — closes T-08-41
- **Fatal stop on 401/403/connection**: no further writes including profile step — correct safety behavior
- **Profile re-read before PATCH**: prevents overwriting concurrent playbook changes
- **Dry-run parity**: same `reconcile` call, profiles computed on `project(panel, plan, now)` — SAFE-04 proof
- **Wave-wide regression**: Task 3 runs `test_ad_sync_*.py` glob, catching integration issues between wave-2 plans

### Concerns
- **HIGH**: The `validate()` function checks squad existence and inbound counts, but the plan says "unknown names are validated by the runner in 08-06 and must not crash reconcile." The reconcile in 08-03 says "skip them" for unknown squad names. If `validate()` runs AFTER reconcile (due to a bug), reconcile would silently skip unknown squads. **Recommendation**: add an acceptance criterion that `validate` is called BEFORE `reconcile` in `run()`, with a test that verifies the ordering.
- **MEDIUM**: The plan specifies `exit_class` as `ok`, `write_errors`, or `abort` but the `RunResult` only holds `ok` or `write_errors`. An abort raises `SyncAbort` before `RunResult` is created. This is correct but the type system doesn't enforce it — a missing `try/except` in `run()` could swallow the abort. **Recommendation**: add a test where `directory.collect` raises `SyncAbort` and verify it propagates out of `run()` unmodified.
- **MEDIUM**: The profile step re-reads users after writes, but if a fatal stop occurred during user writes, the profile step is skipped. The plan says "a warning that profiles were not updated because of the fatal stop" — but this warning goes where? Into `RunResult.warnings`? The operator needs to see this prominently. **Recommendation**: ensure the warning appears in both text and `--json` output.
- **LOW**: `test_no_threshold`: 50 users leaving → 50 disable pairs. This test verifies D-11 (no mass-disable threshold) but doesn't test the performance implication. With 1000 users, the run would send 2000 HTTP requests. The plan doesn't discuss batching or connection pooling.

### Suggestions
- Add explicit ordering assertion in `run()`: `validate` before `reconcile`
- Add a fatal-stop test that verifies the profile-step-skipped warning appears in `--json` output
- Consider documenting the expected run duration for 1000 users (research says 7.3s for 1000 creations; disable pairs are 2 requests each, so ~15s for 500 leavers)

### Risk Assessment
**MEDIUM** — The plan is well-designed but the ordering invariant (validate before reconcile) and fatal-stop warning visibility need explicit enforcement.

---

## 08-07

### Summary
Plan 08-07 implements the CLI (`run`/`explain`), text and JSON reports, exit codes, escaping, leak canary sweep, and scenario tests mapping to ROADMAP success criteria 1-5. This is the phase acceptance plan.

### Strengths
- **No write-enabling flag**: argparse rejects `--apply`/`--force`/`--no-dry-run` — closes T-08-32
- **Exit codes**: 0 (success), 1 (unexpected), 2 (config), 3 (abort), 4 (write errors) — matches RESEARCH Open Question 6
- **Abort JSON contract**: `exit_class: "abort"`, zero counters, empty lists, plus `stage` and `message` — this is the Phase 9 webhook contract
- **`escape(text)`**: every Unicode category "C" character → `\xNN`/`\uNNNN` — closes T-08-31 (terminal escape injection)
- **Leak canaries**: runtime-generated with `secrets.token_hex`, tested against every output path (text, JSON, apply, dry-run, explain, abort, failed-write) — closes T-08-30
- **Scenario tests**: one per ROADMAP success criterion, driving `cli.main` with injected fakes — direct phase acceptance proof
- **`explain` resolves by sAMAccountName OR Panel username OR `panel_username`** (D-20 admin edit) — correct
- **Deviation policy**: if a scenario fails because product behaves differently from the criterion, stop and record a deviation rather than weakening the test — excellent discipline

### Concerns
- **MEDIUM**: The plan says `render_explain` prints "marker name= (or 'legacy, none')" but doesn't specify what happens when `explain` is called for a user that exists in AD but has no Panel record yet. The plan says "not found" line and exit 0 — but the operator might want to see *why* (e.g., name collision, invalid name, LAN-only). **Recommendation**: if the user is found in `ad.users` but has a finding (name_invalid, name_collision, lan_only, conflict), show the finding in the explain output instead of "not found."
- **MEDIUM**: The `XVPN_AD_SYNC_DEBUG=1` environment variable shows full traceback. The plan says "class name only" without the env var — but the class name of a `SyncAbort` includes the stage and message, which could contain group DNs. This is acceptable (DNs are not secrets) but should be documented.
- **LOW**: The subprocess smoke test (`PYTHONPATH=files python3 -m xvpn_ad_sync --help`) requires `files/` to be importable as a package. The plan says "no `files/__init__.py`" — but `python3 -m xvpn_ad_sync` needs `xvpn_ad_sync/__main__.py` to be findable. With `PYTHONPATH=files`, Python looks for `xvpn_ad_sync` package under `files/` — this works because `files/xvpn_ad_sync/__init__.py` exists. Correct.
- **LOW**: `test_sc4` tests abort scenarios (LDAP error, missing paged control, size limit, empty VPN group) but these overlap significantly with 08-06 Task 2's abort tests. The scenario tests should focus on the CLI-level behavior (exit code 3, stderr message, JSON abort object) rather than re-testing the abort conditions.

### Suggestions
- Enhance `explain` to show findings for AD users that exist but can't be created
- Clarify that `SyncAbort` messages are safe for stderr (they name groups/squads, not secrets)
- Deduplicate scenario tests with runner abort tests — scenario tests should assert CLI behavior, not re-assert abort conditions

### Risk Assessment
**LOW** — The plan closes the phase with comprehensive acceptance tests. The explain enhancement is a minor improvement.

---

## Cross-Plan Assessment

### Overall Risk: **MEDIUM**

**Justification:**
The plans are exceptionally well-designed with precise specifications, mutation guards, and threat modeling. The architecture (pure core + thin edges + one executor protocol) is sound. The primary risk is the **complexity of the rename/lifecycle interaction in 08-03** — the interaction matrix of ownership, naming, lifecycle, rename, fallback, and POST gate has ~8 orthogonal conditions that are tested individually but not combinatorially. The second risk is **cross-plan integration** — wave-2 plans (08-02, 08-03, 08-04, 08-05) run in parallel against 08-01's interfaces, and subtle interface mismatches (e.g., `collect()` signature changes between 08-01 and 08-02) could cause integration failures discovered only in 08-06's wave-wide regression.

**Mitigations already in place:**
- 08-06 Task 3 runs the full `test_ad_sync_*.py` glob (wave-wide regression)
- Acceptance criteria with mutation guards on every protective condition
- `project()` function for idempotence verification
- Scenario tests in 08-07 mapping directly to ROADMAP success criteria

**Remaining gaps:**
1. No property-based/fuzz testing for the reconcile interaction matrix (08-03)
2. No explicit ordering assertion for validate-before-reconcile (08-06)
3. `explain` doesn't show findings for AD users that exist but can't be created (08-07)


---

## Consensus Summary

Both reviewers read the repository and cited `file:line` evidence (`lan_rules.py:225-233`, `xvpn_spike_ldap.py:89-91`, `fake_panel.py:430`, `remnawave.py:84-105`, `remnawave_lan_squad_members.py:107-146`). Both rate the overall risk as **MEDIUM**. Neither found a coverage gap: all 12 requirements and ROADMAP SC1–5 map to named tests.

### Agreed Strengths
- **Interface-first wave 1 (08-01).** `SyncConfig` attributes, `Action.fallback`, `execute(action, panel_users_by_id)` and `PanelState.squads` are frozen, and each lists the plans that consume it. File ownership in wave 2 is disjoint.
- **Research findings are enforced by executable tests, not only cited:**
  - F1–F4 are reproduced by FakePanel behaviour.
  - F5 is covered by computing lists for all `xvpn-lan:*` rules in 08-05.
  - F6 and F7 are covered by strict paging and the ranged `member` read in 08-02, which fixes the spike shortcut.
- **D-20 rename trigger.** A rename fires on marker `name=` versus the AD name, not on the Panel username. `panel_renamed` produces zero writes, and mutation guards back this.
- **SAFE-01 abort tests assert zero non-GET requests**, and a mutation guard fails if validation runs after the first write.
- **Pair ordering** (stamp→disable, enable→clear) is backed by convergence tests.
- **Leak canaries use runtime-generated values.** Dry-run is enforced at the CLI level: no flag can enable writes.
- **Shared `fake_panel.py`.** Changing its catch-all 200 to 404 for `/api/users*` is justified. The regression list of 7 dependent test modules was verified by grep.

### Agreed Concerns
1. **Spec density of the rename/fallback/name-holder/POST gate machinery in 08-03 and 08-06.** OpenCode rates it MEDIUM-HIGH and Qwen rates it HIGH. Every condition has its own test, but their combinations are not tested.
   - Qwen proposes a property/fuzz test over random AD+Panel states with three invariants:
     - no action targets an already deleted id;
     - `reconcile(project(plan))` is idempotent;
     - no secrets appear in actions.
   - OpenCode proposes a pure-core test for the state "after fallback". `project()` ignores fallback, so convergence after a fallback is proven only by the integration test in 08-06.
2. **The seam between reconcile's name-holder rule and the executor's run-local deletion ledger (08-06).**
   - OpenCode wants an explicit test showing that a rename's DELETE does not free its old name for a later create in the same run.
   - Qwen wants a mutation guard on excluding the rename from `freed`.
3. **Assumption A1** (Samba returns the paged control on the last page). If it is wrong, the strict paging in 08-02 aborts every production run. Proof is deferred to Phase 9 (OpenCode, MEDIUM). OpenCode recommends making the Phase 9 A1 check a hard gate before any `apply: true` timer is enabled.
4. **The now+60s expireAt clamp in long runs** (Qwen, MEDIUM; OpenCode adds the whole-second case at LOW). A POST may reach the Panel after the clamped time has passed, or a value at `now+0.5s` may serialize to `now`. The behaviour is safe (the action is held and a finding is reported), but it is not obvious and should be documented.

### Divergent Views
- **Qwen HIGH on 08-06, "validate before reconcile not enforced".** Not confirmed. 08-06-PLAN.md:170 fixes the order reads → validate → reconcile → writes. 08-06-PLAN.md:157 adds a mutation guard ("validating after the first write must fail these tests"), and T-08-25 is in the threat model. OpenCode explicitly notes this as a strength.
- **Qwen MEDIUM on 08-04, "a global 404 could break other tests".** The plan already limits the 404 to `/api/users*`, and OpenCode confirmed that.
- **Qwen MEDIUM on 08-06, where the fatal-stop warning appears.** 08-06-PLAN.md:208 puts it in `result.warnings`. It is not explicitly tested that the warning reaches `--json`.
- **Only OpenCode raised:**
  - **(MEDIUM) 08-05:** no test covers `#2` port-group rules sharing a base tag.
  - **(LOW) 08-05:** no warning when `MEMBER_CEILING` is exceeded.
  - **(LOW) 08-07:** `mode` is undefined for `render_abort`.
  - **(LOW) 08-07:** no canary test with `XVPN_AD_SYNC_DEBUG=1`.
  - **(MEDIUM) 08-01:** the interim behaviour of the 08-01 tracer for an already taken name is undefined.
- **Only Qwen raised:**
  - **(MEDIUM) 08-07:** `explain` should show findings for an AD user who has no Panel record yet. The plan's "not found" applies only when the user is absent everywhere (08-07-PLAN.md:92), so this needs a check.
  - **(LOW) 08-02:** which side normalizes the DN in base searches of FakeConn.
- **Risk ratings of individual plans differ.** OpenCode rates 08-01 MEDIUM (oversized tracer) and Qwen rates it LOW. Both see 08-03 as the riskiest plan.
