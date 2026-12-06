---
phase: quick-261206-klq
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - plugins/modules/remnawave_internal_squad.py
  - tests/unit/test_internal_squad.py
  - roles/node/tasks/register.yml
  - roles/node/defaults/main.yml
  - roles/node/meta/argument_specs.yml
  - docs/variables.md
  - docs/en/node.md
  - docs/en/lan-access.md
  - docs/ru/lan-access.md
  - extensions/molecule/node-vm/side_effect.yml
autonomous: true
requirements: [LAN-02]

estimate:
  tokens: 90000
  raw_tokens: 90000
  tasks: 3
  confidence: low

must_haves:
  truths:
    - "After xvpn_node_squads is narrowed, the node inbound (xvpn_node_inbound_tag of xvpn_node_profile_name) is no longer a member of any internal squad outside xvpn_node_squads"
    - "Squads are never deleted, and inbounds of other profiles (other nodes, foreign profiles) stay members of every squad"
    - "A second run with the same xvpn_node_squads reports changed=0 and sends no write to the Panel"
    - "Check mode sends no write and reports the squads that would lose the inbound"
    - "Decommission is unchanged (squad membership still goes by cascade when the profile is deleted)"
    - "docs/en/node.md, docs/en/lan-access.md, docs/ru/lan-access.md and docs/variables.md describe xvpn_node_squads as the exact squad set of the node inbound, not union only"
  artifacts:
    - path: plugins/modules/remnawave_internal_squad.py
      provides: "prune_except reconciliation mode (list squads, remove only this profile's listed inbound tags from squads not in the list)"
      contains: "prune_except"
    - path: tests/unit/test_internal_squad.py
      provides: "unit tests of prune mode against tests/unit/fake_panel.py"
      contains: "prune_except"
    - path: roles/node/tasks/register.yml
      provides: "one prune call after the union loop, registered as xvpn_node_squad_prune"
      contains: "prune_except"
    - path: extensions/molecule/node-vm/side_effect.yml
      provides: "Squad narrowing scenario on the real Panel"
      contains: "Squad narrowing"
  key_links:
    - from: roles/node/tasks/register.yml
      to: plugins/modules/remnawave_internal_squad.py
      via: "xvpn.remnawave.remnawave_internal_squad with prune_except: xvpn_node_squads, config_profile: xvpn_node_profile_name, inbound_tags: [xvpn_node_inbound_tag]"
    - from: extensions/molecule/node-vm/side_effect.yml
      to: roles/node/tasks/register.yml
      via: "shared/node_nested_run.yml with -e xvpn_node_squads, changed task name 'Node register | remove the inbound from the dropped squads'"
---

<objective>
Close the v1.0 audit tech_debt item LAN-02 (.planning/v1.0-MILESTONE-AUDIT.md): squad membership of the node inbound is
union-only today (roles/node/tasks/register.yml loop over xvpn_node_squads with remnawave_internal_squad state present),
so a squad dropped from xvpn_node_squads keeps node and LAN access. Make xvpn_node_squads the exact set of squads that
hold the node inbound: after the union loop, one module call removes this profile's inbound from every other squad.

Purpose: clients of a dropped squad lose node and LAN access on the next run, without touching other inbounds or
deleting squads.
Output: prune mode in the squad module + unit tests, role wiring, docs, a node-vm side_effect scenario, CI green.

API coverage note: no new external API integration. The module already uses GET and PATCH /api/internal-squads of the
Remnawave Panel; this plan adds no new endpoint.
</objective>

<execution_context>
@~/.claude/gsd-core/workflows/execute-plan.md
@~/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md
@.planning/v1.0-MILESTONE-AUDIT.md
@plugins/modules/remnawave_internal_squad.py
@tests/unit/test_internal_squad.py
@tests/unit/fake_panel.py
@roles/node/tasks/register.yml
@roles/node/tasks/decommission.yml
@extensions/molecule/shared/node_nested_run.yml
@extensions/molecule/shared/node_registration_read.yml

Facts gathered at planning time (do not re-derive):
- Module today: name (required), config_profile, inbound_tags, state present|absent, create. It GETs
  /api/internal-squads (response key internalSquads, each {uuid, name, inbounds:[{uuid}]}), resolves the profile with
  resolve_profile(client, name) -> (profile_uuid or None, {tag: inbound_uuid}), PATCHes {uuid, inbounds:[uuids]}
  (the Panel replaces the whole set). It never deletes a squad.
- Inbound uuids belong to one profile. Every node has its own profile (xvpn_node_profile_name, validated in
  roles/node/tasks/main.yml), so removing the uuid of xvpn_node_inbound_tag of xvpn_node_profile_name can never remove
  an inbound of another node or of a foreign profile. Matching MUST be by inbound uuid from the profile, never by tag
  string across profiles.
- tests/unit/fake_panel.py already models squads: seed_squad(name, inbound_uuids), GET/POST/PATCH on
  /api/internal-squads, fake.requests records every call. No fake_panel change is expected.
- decommission.yml does not patch squads (cascade on profile delete); it stays unchanged.
- side_effect.yml: "Foreign squad member" plays at lines ~292-419 (assert at ~359-364 on xvpn_node_squad_results);
  "Decommission, join a non-default squad" starts at ~899 after the comment
  "# Decommission (API-05, D-08) and re-registration, through the real playbooks/node.yml with extra variables.";
  squad DELETE pattern (uri DELETE /api/internal-squads/<uuid>, status [200, 204], token from
  shared/node_registration_read.yml fact xvpn_nr_token) at ~1240-1273. node-vm vars do not set xvpn_node_squads, so
  the default is [Default-Squad].
- Unit tests run via `bash scripts/check.sh` (unittest discover over tests/unit with PYTHONPATH .ansible/collections).
- docs/variables.md is generated by scripts/gen_variables.py from roles/*/meta/argument_specs.yml; check.sh runs
  `gen_variables.py --check`.
</context>

<tasks>

<task type="tracer" tdd="true">
  <name>Task 1: prune_except mode in remnawave_internal_squad, wired into register.yml, with unit tests</name>
  <files>plugins/modules/remnawave_internal_squad.py, tests/unit/test_internal_squad.py, roles/node/tasks/register.yml</files>
  <behavior>
    - Test prune removes ours only: seeded() profiles; squads Default-Squad [ours, foreign] and lan-old [ours, foreign];
      prune_except=[Default-Squad] -> changed true; exactly one PATCH, for lan-old, inbounds == [foreign];
      Default-Squad untouched; no DELETE and no POST; result pruned_squads == ["lan-old"]. Re-run -> changed false and
      zero non-GET requests.
    - Test empty keep list: prune_except=[] with ours in Default-Squad and lan-old -> both patched to drop ours only,
      pruned_squads == ["Default-Squad", "lan-old"]; no squad deleted.
    - Test squads not holding ours are never written (a squad with only foreign, not in the keep list -> no PATCH).
    - Test check mode: same seed as the first test, _ansible_check_mode -> changed true, pruned_squads == ["lan-old"],
      zero non-GET requests, diff mentions lan-old.
    - Test missing profile: no profile "node-1" seeded -> changed false, no writes, no failure (normal and check mode).
    - Test name and prune_except together -> failed (mutually exclusive), no writes; neither given -> failed.
  </behavior>
  <action>
    RED first: add the tests above to tests/unit/test_internal_squad.py in the existing SquadTest style (run_module,
    self.args(fake, ...), self.writes(fake), seeded()). For prune-mode calls build args without "name" (pop it from
    self.args output). Run the unit suite and confirm the new tests fail; commit as
    test(quick-261206-klq): add failing tests for squad pruning.

    GREEN in plugins/modules/remnawave_internal_squad.py:
    - Make name optional (required False). Add option prune_except (type list, elements str). AnsibleModule gets
      mutually_exclusive [[name, prune_except]] and required_one_of [[name, prune_except]].
    - When prune_except is given (prune mode): GET /api/internal-squads, resolve_profile(config_profile). If the
      profile does not exist, exit changed false (nothing of a missing profile can be a member) in both normal and
      check mode. Build the uuid set of the listed inbound_tags that exist in the profile (tags missing from the
      profile are skipped: nothing references them). For every squad whose name is NOT in prune_except and whose
      current inbound uuids intersect that set, compute current minus that set; PATCH {uuid, inbounds: sorted(rest)}
      unless check mode. Squads are never deleted or created; inbounds of other profiles are never removed because
      matching is by the uuids of this profile only. state and create are not used in prune mode (document that).
    - Return pruned_squads (sorted list of affected squad names, always returned, empty in the existing name mode),
      uuid "" in prune mode, changed true exactly when at least one squad is (or would be) patched, and diff with
      before/after text lines "squad: tag" for the affected squads only.
    - Update DOCUMENTATION (description bullet for prune mode; option prune_except; name no longer required, note it
      is required unless prune_except is set), EXAMPLES (one prune example keeping Default-Squad) and RETURN
      (pruned_squads). Keep the existing name-mode behaviour byte-for-byte; existing tests must stay green.

    Wire the role in roles/node/tasks/register.yml inside the existing delegated block, directly after the task
    "Node register | put the inbound into the squads" (so a renamed squad gains the inbound before the old one loses
    it): a new task named exactly "Node register | remove the inbound from the dropped squads" calling
    xvpn.remnawave.remnawave_internal_squad with config_profile xvpn_node_profile_name, inbound_tags
    [xvpn_node_inbound_tag], prune_except xvpn_node_squads, register xvpn_node_squad_prune. Replace the comment
    "Union-only membership: ..." above the loop with one explaining exact membership: the loop adds the inbound to
    every listed squad (creating a missing non-default one), the next task removes this node's inbound from every
    other squad; inbounds of other profiles stay and squads are never deleted (LAN-02). No secret flows through these
    tasks (token stays in api_token_file via module_defaults), so no no_log is added; do not remove any existing
    no_log. Decommission (roles/node/tasks/decommission.yml) is not touched.

    Run the unit suite; commit as fix(quick-261206-klq): reconcile node squad membership (LAN-02).
  </action>
  <verify>
    <automated>PYTHONPATH="$PWD/.ansible/collections" python3 -m unittest tests.unit.test_internal_squad -q && grep -v '^ *#' roles/node/tasks/register.yml | grep -c 'prune_except' && test "$(grep -c 'prune_except' plugins/modules/remnawave_internal_squad.py)" -ge 3</automated>
    Gate baselines: register.yml prune_except [HEAD=0 EXPECT>=1]; module prune_except [HEAD=0 EXPECT>=3].
    If plain python3 lacks ansible, use the interpreter from the shebang of ansible-playbook (as scripts/check.sh does).
  </verify>
  <done>All tests in tests/unit/test_internal_squad.py pass (old and new); register.yml calls the module once in prune mode after the union loop; decommission.yml has no diff.</done>
</task>

<task type="auto">
  <name>Task 2: docs, argument_specs and the node-vm "Squad narrowing" scenario</name>
  <files>roles/node/defaults/main.yml, roles/node/meta/argument_specs.yml, docs/variables.md, docs/en/node.md, docs/en/lan-access.md, docs/ru/lan-access.md, extensions/molecule/node-vm/side_effect.yml</files>
  <action>
    Variable text (roles/node/defaults/main.yml comment above xvpn_node_squads and the description in
    roles/node/meta/argument_specs.yml): xvpn_node_squads is the exact set of internal squads that hold the node
    inbound. Every run adds the inbound to each listed squad (Default-Squad is seeded by the Panel, another listed
    squad is created when missing) and removes the inbound of this node from every squad not listed; inbounds of
    other profiles stay, squads are never deleted. An empty list removes the inbound from every squad. Membership of
    this node's inbound added by hand in the Panel to an unlisted squad is removed on the next run. Drop the words
    "union only" everywhere. Regenerate docs/variables.md with python3 scripts/gen_variables.py (never hand-edit it).

    docs/en/node.md (sentence at the end of the Profile override section, currently "(union only, squads are never
    deleted)"): replace with the exact-set wording above in one or two sentences, mentioning that a dropped squad
    loses the inbound on the next run (its clients lose access to the node and, with LAN, to the LAN).

    docs/en/lan-access.md bullet "There is one inbound on 443 only ... Access to the node itself is still decided by
    xvpn_node_squads." and the matching Russian bullet in docs/ru/lan-access.md ("Доступ к самой ноде по-прежнему
    определяет xvpn_node_squads."): append that xvpn_node_squads is the exact squad list of the node inbound; removing
    a squad from it removes the inbound from that squad on the next run, so its clients lose node and LAN access;
    squads themselves and inbounds of other nodes are not touched. Russian text in the project's existing style
    (squad'ы, no English filler).

    extensions/molecule/node-vm/side_effect.yml: insert a "Squad narrowing" scenario directly before the comment line
    "# Decommission (API-05, D-08) and re-registration, ..." (it is self-contained and cleans up, so the decommission
    scenario and its xvpn-molecule-decom squad are unaffected). Use only existing helpers
    (../shared/node_nested_run.yml, ../shared/node_registration_read.yml) and the module_defaults block pattern of the
    "Foreign squad member" plays. Plays, in order:
    1. remnawave_nodes, "Squad narrowing, join a second squad": include vars/node-vm.yml; nested run with flags
       -e '{"xvpn_node_squads": ["Default-Squad", "xvpn-molecule-narrow"]}'; assert rc == 0.
    2. remnawave_panel, "Squad narrowing, a foreign inbound in the second squad": create profile xvpn-narrow-foreign
       with one plain vless inbound tag narrow-foreign-in on port 4444 (copy the xvpn-foreign profile shape), add it
       to xvpn-molecule-narrow with remnawave_internal_squad, read through node_registration_read (profile
       xvpn-narrow-foreign, tag narrow-foreign-in) and keep its uuid in a fact, then read again for profile node /
       tag vless-reality-node and assert our uuid is in both Default-Squad and xvpn-molecule-narrow (no_log true on
       asserts, as the existing ones).
    3. remnawave_nodes, "Squad narrowing, drop the second squad": nested run with no flags and xvpn_nested_parse true;
       assert rc == 0 and that xvpn_nested_changed_tasks contains an entry matching
       "Node register | remove the inbound from the dropped squads".
    4. remnawave_panel, "Squad narrowing, the dropped squad lost only our inbound": read (profile node); assert our
       uuid in Default-Squad, not in xvpn-molecule-narrow, 'xvpn-molecule-narrow' still a key of xvpn_nr_squads
       (squad not deleted) and the foreign uuid still in xvpn-molecule-narrow.
    5. remnawave_nodes, "Squad narrowing, the second run changes nothing": nested run, xvpn_nested_parse true; assert
       rc == 0 and xvpn_nested_changed_tasks | length == 0 (fail_msg may print the task name list: it holds no secret).
    6. remnawave_panel, "Squad narrowing, clean up": remove narrow-foreign-in from xvpn-molecule-narrow (state absent),
       delete profile xvpn-narrow-foreign (state absent), read squads through node_registration_read, DELETE
       /api/internal-squads/<uuid of xvpn-molecule-narrow> with the uri pattern of "Decommission | delete the test
       squad" (token from xvpn_nr_token, no_log true, changed_when true), list squads again and assert the squad is
       gone and our uuid is still in Default-Squad.
    Also extend the existing assert "Foreign squad member | assert the run changed nothing" with
    `not xvpn_node_squad_prune.changed` (a foreign inbound in Default-Squad must not trigger pruning).
    Every task that reads the API token keeps no_log true, as the existing helpers do. Do not touch
    extensions/molecule/container/verify.yml (its 7 `# xvpn-test-fixture: non-secret` markers must stay).
  </action>
  <verify>
    <automated>python3 scripts/gen_variables.py --check && test "$(grep -ci 'union.only' docs/en/node.md roles/node/defaults/main.yml roles/node/meta/argument_specs.yml docs/variables.md roles/node/tasks/register.yml | awk -F: '{s+=$2} END {print s}')" -eq 0 && test "$(grep -c 'Squad narrowing' extensions/molecule/node-vm/side_effect.yml)" -ge 6 && grep -c 'xvpn_node_squad_prune' extensions/molecule/node-vm/side_effect.yml && ansible-playbook --syntax-check -i localhost, extensions/molecule/node-vm/side_effect.yml >/dev/null</automated>
    Gate baselines: "union only" total across the five files [HEAD=5 EXPECT==0]; "Squad narrowing" [HEAD=0 EXPECT>=6]; xvpn_node_squad_prune in side_effect [HEAD=0 EXPECT>=1].
  </verify>
  <done>Docs (en node, en/ru lan-access, generated variables.md) describe exact membership; no "union only" left in the five files; the node-vm side_effect has the six Squad narrowing plays and the extended foreign-member assert; the playbook syntax-checks.</done>
</task>

<task type="auto">
  <name>Task 3: local gate, push to origin/main, watch CI to green</name>
  <files>(no new files; commits only)</files>
  <action>
    Run bash scripts/check.sh and fix every finding (ansible-lint production profile, yamllint, no_log check,
    gen_variables --check, docs links, unit tests, gitleaks). Stage only the files of this plan by explicit path;
    never stage .planning/config.json, .planning/state.json, .devcontainer/ or any .review-diagnostics/ directory.
    Commit messages end with the two lines:
    Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
    Claude-Session: https://claude.ai/code/session_01CASTPDPALJqq9p9W5NALLN
    Push directly to origin/main (no branch, user-confirmed project rule). Find the run ids of the pushed commit with
    gh run list --commit <sha>, and watch each in the foreground with timeout 580 gh run watch <id> --exit-status,
    repeating the watch while a run is still in progress (no pgrep wait loops, no sleep polling). The proof is
    molecule-node-vm green on alma10, rocky10 and oracle10 plus core 2.22, and gate/lint/molecule-container green.
    On a failure read gh run view <id> --log-failed (and the VM diagnostics artifact), fix the root cause, re-run
    check.sh, push a new commit and watch again. Never weaken SELinux (no permissive, no setenforce 0), never loosen
    an existing assertion to get green.
  </action>
  <verify>
    <automated>bash scripts/check.sh && test -z "$(git status --porcelain -- plugins roles docs tests extensions)" && test "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)"</automated>
  </verify>
  <done>check.sh passes locally; HEAD equals origin/main; every workflow run for HEAD (gate, lint, molecule-container, molecule-node-vm incl. alma10/rocky10/oracle10 and core 2.22) concluded success.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| Panel host -> Panel API (loopback) | module sends PATCH to /api/internal-squads with the API token from api_token_file |
| inventory -> role | xvpn_node_squads decides which client groups reach the node and its LAN |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-klq-01 | Elevation of privilege | register.yml squad membership | high | mitigate | prune task removes this node's inbound from every squad not in xvpn_node_squads, so a dropped squad loses node and LAN access (LAN-02); proven by the node-vm Squad narrowing scenario |
| T-klq-02 | Tampering | remnawave_internal_squad prune mode | high | mitigate | match by inbound uuids of config_profile only, never by tag across profiles; PATCH only squads that hold one of those uuids; never DELETE/POST; unit tests assert foreign uuids stay and no DELETE is sent; side_effect asserts a foreign inbound survives |
| T-klq-03 | Denial of service | prune ordering | medium | mitigate | prune runs after the union loop, so a squad rename adds the new squad before the old one loses the inbound |
| T-klq-04 | Information disclosure | API token in molecule tasks | medium | mitigate | token stays in api_token_file / module_defaults; side_effect tasks that slurp the token keep no_log true; scripts/check_no_log.py gate |
| T-klq-05 | Tampering | hand-made Panel membership of this node's inbound in unlisted squads | low | accept | documented: xvpn_node_squads is authoritative for this node's inbound; inbounds of other profiles are never touched |
| T-klq-SC | Tampering | npm/pip/cargo installs | low | accept | no package installs in this plan |
</threat_model>

<verification>
- Unit: tests/unit/test_internal_squad.py green, incl. prune, empty list, check mode, missing profile, mutual exclusion.
- Role: register.yml has one prune call after the union loop; decommission.yml unchanged (git diff empty for it).
- Docs: no "union only" in node docs, defaults, argument_specs, generated variables.md; en and ru lan-access describe the narrowing.
- CI: molecule-node-vm Squad narrowing scenario green on alma10/rocky10/oracle10 + core 2.22 (inbound removed from the dropped squad, squad kept, foreign inbound kept, second run changed=0).
</verification>

<success_criteria>
- Narrowing xvpn_node_squads removes the node inbound from the dropped squad on the real Panel; squads are never deleted; other inbounds stay.
- Second run changed=0; check mode writes nothing.
- bash scripts/check.sh passes; all CI workflows for the pushed HEAD on main are green.
</success_criteria>

<output>
Create `.planning/quick/261206-klq-lan-02-squad-narrowing-remove-node-inbou/261206-klq-SUMMARY.md` when done
</output>
