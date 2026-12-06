---
phase: quick-261206-fbp
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - extensions/molecule/diagnostics/collect.yml
  - .github/workflows/molecule-vm.yml
  - .github/workflows/molecule-node-vm.yml
  - extensions/molecule/node-vm/verify.yml
autonomous: true
requirements: [QUICK-261206-fbp]

estimate:
  tokens: 70000
  raw_tokens: 70000
  tasks: 3
  confidence: low

must_haves:
  truths:
    - "When the molecule-vm or molecule-node-vm scenario fails, the VMs stay alive long enough for a diagnostics playbook to collect, from every VM, the system journal, per-service-user journals, `systemctl --user --failed`, `podman ps -a`, `ss -ltnp`, firewalld state, `nft list ruleset` and `ausearch -m avc`, and the result is uploaded as a CI artifact with 7-day retention"
    - "The job still fails when the scenario failed; diagnostics collection and upload never change the job verdict on their own (best-effort)"
    - "VMs are always destroyed at the end of the job (green, failed or cancelled), so no libvirt domain outlives the molecule step"
    - "The green path is unchanged in outcome: a passing scenario still ends green, skips the diagnostics and upload steps, and is destroyed by the explicit destroy step"
    - "When <node>:8443 answers from the Panel VM in node-vm verify, the assertion fail_msg carries `ss -ltnp` for :8443 with the owning process, `firewall-cmd --state`/`--list-all` and a bounded `nft list ruleset` excerpt gathered on the node; the pass path (8443 unreachable) is unchanged"
    - "The artifact never contains env files, Quadlet secret contents, podman secret store data, inventory or vault variables, or container inspect output; journal lines that look like credentials are masked before upload"
  artifacts:
    - path: extensions/molecule/diagnostics/collect.yml
      provides: "Best-effort diagnostics playbook (hosts: all) that writes per-VM tarballs to a controller directory"
    - path: .github/workflows/molecule-vm.yml
      provides: "molecule test --destroy=never + failure-only collect/upload + always destroy"
    - path: .github/workflows/molecule-node-vm.yml
      provides: "Same diagnostics/destroy tail for the two-VM scenario"
    - path: extensions/molecule/node-vm/verify.yml
      provides: "loopback-entrypoint-from-panel negative with node-side listener/firewall evidence in fail_msg"
  key_links:
    - from: .github/workflows/molecule-vm.yml
      to: extensions/molecule/diagnostics/collect.yml
      via: "ansible-playbook -i $MOLECULE_EPHEMERAL_DIRECTORY/inventory in an `if: failure() && steps.molecule.outcome == 'failure'` step"
    - from: .github/workflows/molecule-node-vm.yml
      to: extensions/molecule/diagnostics/collect.yml
      via: "same invocation, scenario node-vm"
    - from: extensions/molecule/node-vm/verify.yml
      to: extensions/molecule/node-vm/verify.yml
      via: "registered node-side diagnostics var (delegate_to the node) referenced in the 8443 assert fail_msg"
---

<objective>
Add CI failure diagnostics to the two VM tiers so the next intermittent oracle10 failure leaves evidence behind:

1. molecule-vm and molecule-node-vm: run the scenario with destroy deferred, collect per-VM diagnostics only when the scenario failed, upload them as a short-lived artifact, then always destroy the VMs.
2. node-vm verify negative `loopback-entrypoint-from-panel`: when <node>:8443 answers from the Panel VM, gather listener/firewall evidence on the node and put it into the assertion fail_msg.

Purpose: two scheduled molecule-node-vm oracle10 failures (run 47261864471: 8443 answered from the Panel VM; run 47475287732: rootless `traefik.service` failed to start in the first Panel converge) left no journal or listener evidence, because Molecule destroys the VMs right after a failure and the workflows have no diagnostics step. Tests/CI only: no file under roles/ or playbooks/ changes. The molecule-container workflow and the container tier stay out of scope.

Output: extensions/molecule/diagnostics/collect.yml (new), modified .github/workflows/molecule-vm.yml, .github/workflows/molecule-node-vm.yml, extensions/molecule/node-vm/verify.yml; pushed to origin/main with green dispatched molecule-vm and molecule-node-vm runs on the pushed SHA.
</objective>

<execution_context>
@~/.claude/gsd-core/workflows/execute-plan.md
@~/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md
@.github/workflows/molecule-vm.yml
@.github/workflows/molecule-node-vm.yml
@extensions/molecule/vm/molecule.yml
@extensions/molecule/node-vm/molecule.yml
@extensions/molecule/node-vm/verify.yml
@.ansible-lint
@scripts/check.sh

Facts verified at planning time (do not re-derive):
- molecule 26.11.0 (requirements-dev.txt) `molecule test` accepts `--destroy [always|never]` (default always) and `--platform-name/-p`. The scenario ephemeral directory honours the `MOLECULE_EPHEMERAL_DIRECTORY` env var; the generated inventory lives at `<ephemeral>/inventory` (src/molecule/scenario.py v26.11.0). Without the env var it is `<cache_dir>/tmp/molecule.<checksum>.<scenario>`, which is not predictable from the workflow, so set the env var.
- Both scenarios use `test_sequence: destroy, syntax, create, prepare, converge, idempotence, side_effect, verify, destroy`.
- Service users are not to be hard-coded: the rootless users are exactly the ones with linger enabled by roles/podman_rootless (playbooks/panel.yml sets rw-edge + rw-panel, playbooks/node.yml sets rw-edge + rw-node; preflight defaults list rw-edge, rw-panel, rw-node). Discover them live on each VM from `/var/lib/systemd/linger/` and resolve the uid with `id -u`.
- Existing precedent for reading a service user's journal: roles/panel/tasks/stack.yml uses `journalctl --no-pager -n 80 _UID=<uid>` with `no_log: true`, because those journals can echo env content. Treat user journals as sensitive (see threat model).
- actions/upload-artifact latest release v7.0.2 = commit cf430e030ddbb5b0abf93d22962f4752f3646cd9 (resolved via `gh api repos/actions/upload-artifact/git/ref/tags/v7.0.2`; type commit). Pin as `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9  # v7.0.2`, matching the SHA+comment style of the other actions.
- Recent green job durations: molecule-vm legs 26-50 min (job timeout 150), molecule-node-vm legs 33-59 min (job timeout 120).
- .ansible-lint `kinds` makes `extensions/molecule/shared/*.yml` task files, so the new playbook must NOT live in shared/; `extensions/molecule/diagnostics/` has no molecule.yml, so Molecule does not treat it as a scenario.
- Local tools: ansible-playbook 2.22.0 and ansible-lint are on PATH; molecule, yamllint, actionlint and gitleaks are NOT on PATH locally (check.sh skips yamllint/gitleaks locally, CI enforces them). System python3 has no PyYAML; the ansible-playbook interpreter has it.
- extensions/molecule/container/verify.yml carries exactly 7 `# xvpn-test-fixture: non-secret` markers; this plan does not touch that file.

Gate baselines at HEAD 212d4cc:
- `grep -c 'upload-artifact' .github/workflows/molecule-vm.yml` [HEAD=0 EXPECT>=1]; same for molecule-node-vm.yml [HEAD=0 EXPECT>=1]
- `grep -c 'destroy=never' .github/workflows/molecule-vm.yml` [HEAD=0 EXPECT>=1]; molecule-node-vm.yml [HEAD=0 EXPECT>=1]
- `grep -c 'MOLECULE_EPHEMERAL_DIRECTORY' .github/workflows/molecule-vm.yml` [HEAD=0 EXPECT>=2]; molecule-node-vm.yml [HEAD=0 EXPECT>=2]
- `grep -v '^ *#' extensions/molecule/node-vm/verify.yml | grep -c 'nft'` [HEAD=0 EXPECT>=1]
- `grep -o 'xvpn-test-fixture: non-secret' extensions/molecule/container/verify.yml | wc -l` (matches, not lines) [HEAD=7 EXPECT=7]
- `git diff --quiet HEAD -- roles playbooks` exits 0 [HEAD=exit 0 EXPECT=exit 0]
</context>

<tasks>

<task type="tracer">
  <name>Task 1: Tracer — diagnostics playbook wired into molecule-vm end-to-end (defer destroy, collect on failure, upload, always destroy)</name>
  <files>extensions/molecule/diagnostics/collect.yml, .github/workflows/molecule-vm.yml</files>
  <read_first>.github/workflows/molecule-vm.yml, extensions/molecule/vm/molecule.yml, roles/panel/tasks/stack.yml (lines 60-170, failure-journal precedent), .ansible-lint</read_first>
  <action>
Create extensions/molecule/diagnostics/collect.yml, a single play, production-profile ansible-lint clean:
- `hosts: all`, `become: true`, `gather_facts: false`, `ignore_unreachable: true` (a wedged VM must not stop collection from the others). Header comment: purpose, that it is run by the VM workflows only after a failed scenario, that every command is best-effort, and the list of things it deliberately never collects (env files, Quadlet Secret= contents, `podman secret` data, `podman inspect`, inventory/vault vars).
- Variable `xvpn_diag_dest` (controller directory, required; passed with `-e` by the workflow; assert it is a non-empty absolute path with `ansible.builtin.assert` delegated to localhost, run_once).
- One `ansible.builtin.shell` task (`executable: /bin/bash`, `changed_when: false`, `failed_when: false`) that creates a root-only directory /root/xvpn-diag (mode 0700, emptied first) and writes one text file per section; every command is wrapped in `timeout 60 ... || true` with stdout+stderr redirected into its file so nothing is printed into the CI log. Sections: system `journalctl -b --no-pager -n 3000`; `systemctl --failed --no-pager`; `ss -ltnp` (and `ss -lunp`); `firewall-cmd --state` and `firewall-cmd --list-all`; `nft list ruleset` piped through `head -n 400`; `ausearch -m avc,user_avc -ts boot -i` (exit 1 on no matches is fine); `getenforce`. Then per service user discovered live from `ls -1 /var/lib/systemd/linger/` (do not hard-code rw-edge/rw-panel/rw-node): uid via `id -u`, then `journalctl --no-pager -b -n 2000 _UID=<uid>` (same selector as roles/panel/tasks/stack.yml; this captures the user manager lines such as "control process exited" for traefik/remnanode/panel units), and via `runuser -u <user> -- env XDG_RUNTIME_DIR=/run/user/<uid> ...`: `systemctl --user --failed --no-pager`, `systemctl --user list-units --all --no-pager`, `systemctl --user list-timers --all --no-pager`, `podman ps -a` with its default table output (do not pass a Go-template `--format`, it would collide with Jinja). Every journal file is passed through a redaction filter (sed -E, case-insensitive) that replaces the value after any key containing PASSWORD, PASSWD, SECRET, TOKEN, JWT, API_KEY, PRIVATE_KEY or AUTH followed by `=` or `:` with `<redacted>`, plus a filter for `Bearer <token>` strings. Use `set -o pipefail` only where it does not turn an expected non-zero (ausearch no-match, head SIGPIPE) into a masking failure; the task is failed_when false anyway. Finally tar+gzip the directory to /root/xvpn-diag.tar.gz (mode 0600).
- `ansible.builtin.fetch` the tarball to `{{ xvpn_diag_dest }}/{{ inventory_hostname }}.tar.gz` with `flat: true`, `failed_when: false`.
- A last task removes /root/xvpn-diag and the tarball from the VM (failed_when false) — hygiene only, the VM is destroyed right after.
- No task registers or prints journal content (no debug of output), so nothing sensitive reaches the job log.

Edit .github/workflows/molecule-vm.yml (keep every existing step and pin untouched):
- Job-level `env: MOLECULE_EPHEMERAL_DIRECTORY: ${{ runner.temp }}/molecule-vm` (shared by test, collect and destroy so the inventory path is known), and `XVPN_DIAG_DIR: ${{ runner.temp }}/xvpn-diag`.
- Molecule step: add `id: molecule`, add step `timeout-minutes: 120` (job is 150; green legs take 26-50 min) so the tail steps still run if the scenario hangs, and change the command to `molecule test -s vm --platform-name ${{ matrix.platform }} --destroy=never`.
- New step "Collect failure diagnostics": `if: failure() && steps.molecule.outcome == 'failure'`, `continue-on-error: true`, `timeout-minutes: 15`, env `ANSIBLE_HOST_KEY_CHECKING: "False"`; runs `mkdir -p "$XVPN_DIAG_DIR"`, then, only if `"$MOLECULE_EPHEMERAL_DIRECTORY/inventory"` exists (a failure before create has no VMs; print a notice and exit 0 otherwise), `ansible-playbook -i "$MOLECULE_EPHEMERAL_DIRECTORY/inventory" extensions/molecule/diagnostics/collect.yml -e "xvpn_diag_dest=$XVPN_DIAG_DIR"`, ending with `|| echo "::warning::failure diagnostics are incomplete"`. Before running, print the inventory directory listing (file names only, not contents) so a missing-inventory case is debuggable.
- New step "Upload failure diagnostics": same `if:`, `continue-on-error: true`, `uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9  # v7.0.2`, with `name: molecule-vm-${{ matrix.platform }}-diagnostics-${{ github.run_attempt }}`, `path: ${{ env.XVPN_DIAG_DIR }}`, `if-no-files-found: ignore`, `retention-days: 7`. Add a comment that the artifact may contain redacted container stdout (T-fbp-01) and why retention is short.
- New step "Destroy VMs": `if: always()`, `timeout-minutes: 20`, runs `molecule destroy -s vm --platform-name ${{ matrix.platform }}`. Comment: test runs with --destroy=never so diagnostics can reach the VMs; this step is the only destroy at the end and must stay `always()`.
- The job verdict is untouched: the failed Molecule step already fails the job, collect/upload are continue-on-error, destroy failure on a green run must still fail the job (do not mark destroy continue-on-error), so a leaked VM is visible.
  </action>
  <verify>
    <automated>ansible-playbook --syntax-check -i localhost, extensions/molecule/diagnostics/collect.yml -e xvpn_diag_dest=/tmp/x && ansible-lint extensions/molecule/diagnostics/collect.yml && "$(sed -n '1s/^#!//p' "$(command -v ansible-playbook)")" -c 'import sys,yaml; [yaml.safe_load(open(p)) for p in sys.argv[1:]]' .github/workflows/molecule-vm.yml && grep -c 'destroy=never' .github/workflows/molecule-vm.yml && grep -c 'upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9' .github/workflows/molecule-vm.yml && grep -c 'molecule destroy -s vm' .github/workflows/molecule-vm.yml</automated>
  </verify>
  <done>collect.yml passes syntax-check and ansible-lint (production); molecule-vm.yml parses, runs `molecule test ... --destroy=never` with id molecule and a step timeout, has failure-only collect and upload steps (SHA-pinned upload-artifact v7.0.2, retention 7 days, continue-on-error) and an `if: always()` destroy step; gate counts match the baselines' EXPECT values; if actionlint is available it reports nothing for the file.</done>
</task>

<task type="auto">
  <name>Task 2: Expand — same tail for molecule-node-vm, and node-side evidence in the 8443 loopback negative</name>
  <files>.github/workflows/molecule-node-vm.yml, extensions/molecule/node-vm/verify.yml</files>
  <read_first>.github/workflows/molecule-node-vm.yml, extensions/molecule/node-vm/verify.yml (lines 168-224), extensions/molecule/diagnostics/collect.yml (from Task 1)</read_first>
  <action>
Edit .github/workflows/molecule-node-vm.yml exactly as Task 1 did for molecule-vm, with the scenario name node-vm and no `--platform-name` (the scenario always runs both VMs, panel and node): job-level env `MOLECULE_EPHEMERAL_DIRECTORY: ${{ runner.temp }}/molecule-node-vm` and `XVPN_DIAG_DIR: ${{ runner.temp }}/xvpn-diag` (add under the existing job `env:` block that holds the XVPN_NODE_VM_BOX* keys; do not touch the workflow-level memory env); Molecule step gets `id: molecule`, `timeout-minutes: 95` (job is 120; green legs 33-59 min) and `molecule test -s node-vm --destroy=never`; collect and upload steps identical in shape (artifact name `molecule-node-vm-${{ matrix.platform }}-diagnostics-${{ github.run_attempt }}`, same SHA pin, retention 7, ignore if no files); `if: always()` step `molecule destroy -s node-vm`. The destroy step runs after the "Drop the box version constraint" sed already rewrote molecule.yml, so destroy sees the same config as create — keep that ordering.

Edit extensions/molecule/node-vm/verify.yml, negative `loopback-entrypoint-from-panel` (play "Verify the node from the Panel VM"):
- Leave the existing block/rescue and set_fact logic exactly as is (pass path unchanged).
- After the block and before the assert, add a task "Gather the listener and firewall state of the node for the failed loopback negative", `when: xvpn_verify_node_8443_reachable | bool`, `delegate_to: "{{ groups['remnawave_nodes'][0] }}"`, `ansible.builtin.shell` with `executable: /bin/bash`, `changed_when: false`, `failed_when: false`, registering `xvpn_verify_node_8443_diag`. It prints labelled sections: `ss -ltnp 'sport = :8443'` (listener with owning process), `ss -tnp state established '( sport = :8443 )'`, `firewall-cmd --state`, `firewall-cmd --list-all`, and `nft list ruleset | head -n 120`. It must sit outside the block: inside it, a failure would trigger the rescue and flip the fact to unreachable, hiding the problem.
- Add a second task, same `when:`, on the Panel VM itself: `ansible.builtin.command` running curl with `-vsk --max-time 5 -o /dev/null https://<xvpn_verify_node_ip>:8443/` registering `xvpn_verify_node_8443_probe`, changed_when false, failed_when false — records which TLS server answered (certificate subject in the verbose output).
- Extend the assert fail_msg (keep the current first sentence verbatim so the failure is still greppable) with the node evidence `xvpn_verify_node_8443_diag.stdout | default('n/a')` and the probe evidence from `xvpn_verify_node_8443_probe.stderr | default('n/a')` limited to its last ~30 lines. Use `| default` so templating never breaks on the pass path where both tasks are skipped.
- No secrets are involved in these commands (listener table, firewall config, TLS handshake); no no_log needed.
  </action>
  <verify>
    <automated>"$(sed -n '1s/^#!//p' "$(command -v ansible-playbook)")" -c 'import sys,yaml; [yaml.safe_load(open(p)) for p in sys.argv[1:]]' .github/workflows/molecule-node-vm.yml && grep -c 'destroy=never' .github/workflows/molecule-node-vm.yml && grep -c 'molecule destroy -s node-vm' .github/workflows/molecule-node-vm.yml && grep -v '^ *#' extensions/molecule/node-vm/verify.yml | grep -c 'nft' && ansible-lint extensions/molecule/node-vm/verify.yml extensions/molecule/diagnostics/collect.yml && bash scripts/check.sh && git diff --quiet HEAD -- roles playbooks && test "$(grep -o 'xvpn-test-fixture: non-secret' extensions/molecule/container/verify.yml | wc -l)" -eq 7</automated>
  </verify>
  <done>molecule-node-vm.yml carries the same defer/collect/upload/destroy tail; node-vm verify.yml gathers node-side ss/firewalld/nft evidence and a Panel-side TLS probe only when 8443 answered and shows them in the fail_msg; scripts/check.sh passes; no roles/ or playbooks/ change; container verify still has 7 markers.</done>
</task>

<task type="auto">
  <name>Task 3: Commit, push to main, dispatch both VM workflows and watch them green</name>
  <files>extensions/molecule/diagnostics/collect.yml, .github/workflows/molecule-vm.yml, .github/workflows/molecule-node-vm.yml, extensions/molecule/node-vm/verify.yml</files>
  <action>
Stage only the four files of this plan by explicit path (never .planning/config.json, .planning/state.json, .devcontainer/, any .review-diagnostics/ directory). Commit with a `ci(quick-261206-fbp): ...` subject describing the failure diagnostics, body ending with the two lines `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and `Claude-Session: https://claude.ai/code/session_01CASTPDPALJqq9p9W5NALLN`. Push directly to origin/main (user-confirmed, no branch).

Watch the push-triggered workflows (lint/gate) in the foreground with `timeout 580 gh run watch <id> --exit-status`, re-issuing foreground calls until done (no background watchers, no pgrep wait loops). Then dispatch `gh workflow run molecule-vm.yml --ref main` and `gh workflow run molecule-node-vm.yml --ref main`, confirm via `gh run list` that the dispatched runs use the pushed SHA, and watch each the same way until all legs finish. In the logs of one green leg per workflow confirm: the Molecule step ran with --destroy=never, the collect and upload steps were skipped, and the destroy step ran and succeeded. Galaxy/cache/download flakes: `gh run rerun <id> --failed`. A genuine scenario failure is acceptable evidence too: then download the artifact (`gh run download`), confirm it contains per-VM tarballs, scan its contents for unredacted secret-looking values, and report both the failure and the artifact in the SUMMARY.

Record in the SUMMARY whether the failure path was exercised in CI (expected: not exercised, reasoned only, plus local syntax/lint) and the run ids.
  </action>
  <verify>
    <automated>msg="$(git log -1 --format=%B)" && [[ "$msg" == *'Claude-Session: https://claude.ai/code/session_01CASTPDPALJqq9p9W5NALLN'* ]] && test "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" && gh run list --workflow molecule-node-vm.yml --commit "$(git rev-parse HEAD)" -L 1 --json conclusion --jq '.[0].conclusion' | grep -x success && gh run list --workflow molecule-vm.yml --commit "$(git rev-parse HEAD)" -L 1 --json conclusion --jq '.[0].conclusion' | grep -x success</automated>
  </verify>
  <done>The commit is on origin/main; lint/gate runs on the SHA are green; dispatched molecule-vm (3 legs) and molecule-node-vm (4 legs) runs on the SHA are green with the destroy step executed and diagnostics steps skipped; SUMMARY states the failure path was not exercised in CI (or documents the artifact if a real failure occurred).</done>
</task>

</tasks>

<threat_model>
Security enforcement: ASVS level 1, block on high.

## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| test VM -> CI artifact | Journals and command output from ephemeral test VMs leave the runner as a downloadable artifact of a public repository |
| CI log | Command output printed by Ansible/steps is visible in public job logs |
| workflow -> third-party action | actions/upload-artifact runs with the job token |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-fbp-01 | Information disclosure | collect.yml user journals in the artifact | medium | mitigate | Never collect env files, Quadlet Secret= contents, podman secrets, `podman inspect`, inventory/vault vars; journals pass a sed redaction for PASSWORD/SECRET/TOKEN/JWT/API_KEY/PRIVATE_KEY/AUTH key=value and Bearer tokens; artifact only on failure, retention 7 days; values are per-run test fixtures on VMs destroyed in the same job. Residual: container stdout in free form may still leak a fixture value; accepted for test-only data |
| T-fbp-02 | Information disclosure | CI job log | medium | mitigate | Collection writes all output to files on the VM, no task registers/prints journal content; the 8443 fail_msg carries only listener/firewall/TLS-handshake data |
| T-fbp-03 | Denial of service / cost | leaked libvirt VMs | low | mitigate | `if: always()` destroy step without continue-on-error; step-level timeout on Molecule (120 / 95 min) leaves room for collect (15) and destroy (20) inside the job timeout |
| T-fbp-04 | Repudiation (masked verdict) | workflow verdict | medium | mitigate | Collect/upload are continue-on-error and gated on `steps.molecule.outcome == 'failure'`; the failed Molecule step keeps the job red; verify negative block/rescue logic unchanged, diagnostics tasks sit outside the block with failed_when false |
| T-fbp-05 | Tampering | actions/upload-artifact | low | mitigate | Pinned by full commit SHA cf430e030ddbb5b0abf93d22962f4752f3646cd9 (v7.0.2), workflow permissions stay `contents: read` |
| T-fbp-SC | Tampering | npm/pip/cargo installs | low | accept | No package installs added by this plan |
</threat_model>

<verification>
- ansible-lint (production) and `scripts/check.sh` pass locally; workflows parse as YAML (actionlint if available).
- No change under roles/ or playbooks/; 7 fixture markers in extensions/molecule/container/verify.yml.
- Dispatched molecule-vm and molecule-node-vm runs on the pushed SHA are green; destroy step executed, diagnostics steps skipped.
</verification>

<success_criteria>
- A failed VM scenario produces a `molecule-*-diagnostics-*` artifact with per-VM tarballs (system journal, per-service-user journals and units, podman ps, ss, firewalld, nft, AVC) and the job stays red.
- VMs are destroyed in every outcome.
- The node-vm 8443 negative explains itself on failure (listener + owning process, firewalld, nft excerpt, TLS probe).
- Green path unchanged in outcome; no role code changed.
</success_criteria>

<output>
Create `.planning/quick/261206-fbp-ci-failure-diagnostics-for-vm-tiers-node/261206-fbp-SUMMARY.md` when done
</output>
