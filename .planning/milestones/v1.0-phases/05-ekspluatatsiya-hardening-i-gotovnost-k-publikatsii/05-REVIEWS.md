---
phase: 5
reviewers: [opencode, qwen]
reviewed_at: 2026-12-01T12:50:40Z
plans_reviewed: [05-01-PLAN.md, 05-02-PLAN.md, 05-03-PLAN.md, 05-04-PLAN.md, 05-05-PLAN.md, 05-06-PLAN.md, 05-07-PLAN.md, 05-08-PLAN.md, 05-09-PLAN.md, 05-10-PLAN.md, 05-11-PLAN.md, 05-12-PLAN.md, 05-13-PLAN.md, 05-14-PLAN.md, 05-15-PLAN.md, 05-16-PLAN.md, 05-17-PLAN.md, 05-18-PLAN.md]
models:
  opencode: "unknown"
  qwen: "unknown"
model_sources:
  opencode: "unknown"
  qwen: "unknown"
---

# Cross-AI Plan Review — Phase 5

<!-- gsd:plan-revision-conflicts:begin -->
## Plan-Revision Conflicts
<!-- gsd:plan-revision-conflicts:end -->

## OpenCode Review

# Cross-AI Plan Review — Phase 5 (05-01 … 05-18)

**Verification basis:** I read the actual repo before reviewing. Claims I confirmed against source: `requirements-dev.txt:3` (`ansible-core>=2.21,<2.22`), `roles/edge/tasks/main.yml:7,9` (`:latest$` checks), floating tags at `roles/panel/defaults/main.yml:19`, `roles/edge/defaults/main.yml:7`, `extensions/molecule/shared/templates/xvpn-fixture.container.j2:5`, node image assert at `roles/node/tasks/main.yml:27-29`, decommission confirm at `roles/node/tasks/main.yml:108-113`, task-local `xvpn_panel_secret_keys` at `roles/panel/tasks/secrets.yml:58-63` and inline immutable list at `:84`, node-vm converge imports at `extensions/molecule/node-vm/converge.yml:2,12,17`, node-vm matrix + `box_version` sed at `.github/workflows/molecule-node-vm.yml:30-57,127-128`, node-vm side_effect plays at `:1061` ("Decommission, the confirmed run") and `:1254` ("Re-register after the decommission"), token reconcile at `roles/panel/tasks/bootstrap.yml:169`, panel role include order (`secrets.yml:38` → `stack.yml:41`), `playbooks/site.yml` composition, `scripts/check.sh:96-105` (ANSIBLE_PYTHON/self-test), `scripts/check_no_log.py:14,40,42,104-111`, `.gitleaks.toml` keywords, `meta/runtime.yml:2-3`, `fedora.linux_system_roles` in `requirements.yml:19`. Claims I could not verify are marked as open questions.

---

## 05-01

**Summary.** CI-matrix plan: widens the ansible-core range to `<2.23`, adds matrix legs to lint/container workflows, one 2.22 VM leg on node-vm, plus the Python 3.13 lint fix in `decoy.yml`. Anchors verified: the current pin exists (`requirements-dev.txt:3`), `.ansible-lint` already declares `supported_ansible_also: ["2.20","2.21","2.22"]` and `meta/runtime.yml:2` `requires_ansible: ">=2.20.0"`, so the "no meta change" claim holds. The node-vm matrix mechanics (matrix `include`, `box_version` sed gated on empty value at `molecule-node-vm.yml:127`) match the proposed `alma10-core222` leg: it carries a non-empty `box_version`, so the sed is correctly skipped for it.

**Strengths.** The per-leg "Assert the ansible-core line" step directly closes the real risk (pip resolving 2.21 on Python 3.12 for a leg labelled 2.22 — T-05-01); pin-on-command-line plus range-in-file is the right pip idiom. The reasoning that non-matrix workflows on Python 3.12 keep resolving 2.21 (pip honours `Requires-Python >=3.13` of 2.22) is correct.

**Concerns.**
- LOW: the plan asserts workflows outside the matrix (gate.yml, selfsteal.yml) need no change because they use Python 3.12 — I did not verify those two workflows install from `requirements-dev.txt`; if any of them pins ansible-core independently, the "leave unchanged" guarantee is untested.
- LOW: the version assert reads `ansible.release` — present in ansible-core 2.21/2.22, but the plan should assert the import works rather than assuming (a fallback to parsing `ansible --version` output would be more robust).

**Suggestions.** Add one line to the SUMMARY quoting `pip index`/resolution output for the 2.21 leg to document why it stays on 2.21 (auditable evidence for QA-06).

**Risk Assessment.** LOW. Cheap, well-anchored, correct sequencing as wave 1.

---

## 05-02

**Summary.** Creates the `notify` role (shared OnFailure hook, system template unit, `user_hook` entrypoint) and extends the DOC-04 gates (check_no_log SENSITIVE/SECRET_FILE, gitleaks keyword, `check.sh` self-test). Verified: `scripts/check_no_log.py:40` `SECRET_FILE` regex `(/secrets/.*)$` will indeed match the user-scope companion paths `~rw-panel/secrets/notify-webhook.curl` without extension, and `self_test()` decoys exist at `:104-111` with the claimed load-bearing pattern; `.gitleaks.toml` rules use `keywords = ["xvpn_"]`, so adding `webhook_url` to the word group fits the existing structure.

**Strengths.** Threat modelling is genuinely good: URL only via `curl -K` 0600 config (never argv/ps), `--proto '=http,https' --proto-redir '=https'`, safe-alphabet message (`%i` reduced to `[A-Za-z0-9@._-]`), journal content never forwarded. The companion-files-derived-from-config-path design solves the system/user scope sharing cleanly. Proving each new gate entry load-bearing by temporarily reverting it is excellent discipline.

**Concerns.**
- MEDIUM: the container-tier hook probe assumes the container scenario runs systemd as PID 1 (`systemd: always` claimed as existing convention). I did not verify this in `extensions/molecule/container/molecule.yml`. If false, `systemd-run`/OnFailure cannot work there and Task 1's tracer fails in CI for environmental reasons.
- MEDIUM: acceptance criteria assert exact hook text (`failed (result=exit-code)`) — `systemctl show -p Result` values vary (`exit-code`, `signal`, `core-dump`, `timeout`); the forced failures use `/bin/false` and stopped-DB paths so `exit-code` should hold, but a signal death in later plans' negative cases would silently break this contract. The message template should be tolerant or the convention documented.
- LOW: the "would be refused" negative for `notify-placeholder-url` depends on assert ordering — refusal must occur before any file write; the plan states this but the container check only asserts the curl file's absence, not that `/etc/xvpn/notify/` wasn't created.

**Suggestions.** Document the Result-value contract in the role header; consider asserting the whole `/etc/xvpn/notify` tree state after the placeholder refusal.

**Risk Assessment.** MEDIUM. New foundational role consumed by six later plans; container-stand assumption is the main unknown, and the plan already flags the enforcing-VM proof for 05-03/05-04.

---

## 05-03

**Summary.** `backup` role: user-timer `pg_dump -Fc` via `podman exec`, self-contained 3-member tar (the D-02 costly contract), same-kind rotation only after successful `mv`, failure isolation with the shared hook. Anchors verified: `roles/panel/templates/remnawave-db.container.j2` exists (ContainerName target), `roles/podman_rootless/tasks/restart_stale.yml` provides the user-scope `XDG_RUNTIME_DIR` pattern, panel defaults `xvpn_panel_secrets_file` at `roles/panel/defaults/main.yml:62` matches the archived secret path.

**Strengths.** The tmp+`mv`-under-`pipefail` + `pg_restore --list` before finalization + rotation-only-after-`mv` chain directly implements the PITFALLS 17 anti-patterns; the "failed dump changes nothing" prohibition is test-enforced on a real enforcing VM (db-stopped negative). Script in `/usr/local/sbin` (bin_t) instead of the user home is the correct SELinux-first choice. The `ops path rule` (all scenario paths from `{{ playbook_dir }}/..`) with a repo-wide grep gate is a solid guard against the Ansible relative-path trap in imported ops files.

**Concerns.**
- MEDIUM: A7 (passwordless `pg_dump` over the container-local socket) is the load-bearing assumption of Task 1; the PGPASSWORD fallback via `podman exec --env` is fine, but the fallback plan should be written into the script template from the start (read from the already-backed-up `postgres.env`) rather than as a mid-execution redesign.
- LOW: the awk order gate ("first `mv ` line precedes first `rm -f` line") is brittle to refactoring (e.g., a comment mentioning `rm -f` above `mv`); it is a heuristic, not a proof — acceptable given the VM negative.
- LOW: 1-second spacing between the three rotation runs uses wall-clock filenames at second resolution; on a slow leg two runs could land in the same second, hitting the "refuse when target exists" path and failing the rotation case spuriously. Use ≥2 s or sort by mtime.

**Suggestions.** Bake the PGPASSWORD-from-env-file fallback into the template; bump the rotation test spacing.

**Risk Assessment.** MEDIUM. Core contract (archive format) fixed here is consumed by 05-07/05-08/05-10/05-11, but the format is simple and the VM proof is direct.

---

## 05-04

**Summary.** Webhook sink test stand (stdlib HTTP, 127.0.0.1:18099) proving delivery from both systemd scopes on enforcing VMs, plus the backup-staleness system timer (`--check-age`, `.deployed` marker). The design decision to make the staleness check a *system* timer (survives broken linger/user-manager) is the right one and directly addresses the "silent backup stop" threat (T-05-08).

**Strengths.** The secrecy assertions (`journalctl -b` and `ps -eo args` contain no `18099/hook`) convert the D-10 secret-handling requirement into a tested property. Sink reuse across vm and node-vm avoids stand duplication. The `.deployed` marker with `force: false` gives a sensible pre-first-archive baseline.

**Concerns.**
- MEDIUM: the age-check service runs as `User=rw-panel` from a *system* unit reading a 0700 directory in the user's home. Same-UID access is fine for DAC, but SELinux may label the backups dir with a user/container-specific type; a system-service AVC here would be a new domain interaction not covered by any `[ASSUMED]` entry (A3 covers executing the script from the *user* manager, not the reverse direction). Should be added to the flagged assumptions / AVC window coverage explicitly.
- LOW: the marker is written on first role run — for installations upgraded from Phases 2–4 the baseline is "role install time", not actual last dump; acceptable, but the docs should say the first alert may fire on genuinely old installs until the first archive lands.
- LOW: `touch -d '-3 days'` on archives in the VM test mutates mtimes that a later plan's asserts may rely on; ordering within `ops/alerts.yml` must keep the age case last or restore mtimes.

**Suggestions.** Add the system-service-reads-user-home SELinux question to the AVC-window description; restore archive mtimes at the end of the age case.

**Risk Assessment.** MEDIUM. Mostly test-stand work; the staleness logic itself is simple.

---

## 05-05

**Summary.** Daily certificate check (TLS probe with SNI against local Traefik, `x509 -checkend`/`-checkhost`, default-cert refusal), wired for Panel + subscription domains from `panel.yml`; container-tier `systemd-analyze verify` for all phase units so far.

**Strengths.** Probing the loopback entrypoint (what clients actually get) rather than parsing the ACME store is the right call and matches the existing `roles/node/tasks/gate.yml` openssl pattern. The 36500-day-threshold failure case is an elegant forcing function for the alert path. Refusing the `TRAEFIK DEFAULT CERT` issuer closes the "check passes on the fallback cert" hole (T-05-36).

**Concerns.**
- LOW: the plan references `xvpn_panel_subscription_enabled | default(true)` — I did not verify this variable name in `roles/panel/defaults/main.yml`; if the real switch differs, the targets expression in `panel.yml` needs the actual name (trivial to fix but will break the tracer if wrong).
- LOW: `checkhost` on the subscription domain when the subscription page is disabled would fail daily against a name Traefik has no cert for; the plan correctly omits it when disabled, but a *disabled-later* subscription (toggled off after being on) leaves a stale target file unless `cert_check.yml` re-renders on every run — it does render unconditionally per the action text, so this is fine; just ensure the timer enable/disable branch also re-evaluates on toggle (it does).
- LOW: `After=network-online.target` on a host-network Traefik at boot is fine, but `Persistent=true` + daily timer could fire while Traefik is still starting after reboot; one bounded retry inside the script would avoid a false page.

**Suggestions.** Add a single in-script retry (sleep 5, retry once) before declaring "no TLS answer".

**Risk Assessment.** LOW–MEDIUM. Logic is small and well-anchored; the only unverified string is the subscription toggle name.

---

## 05-06

**Summary.** Node half of cert alerts plus Task 3: `expose_defaults` entrypoints for panel/podman_rootless and moving the secret key lists into `roles/panel/defaults/main.yml`. Anchors verified: the node-vm side_effect plays referenced exist (`:1061`, `:1254`), `xvpn_edge_https_address` usage in `playbooks/node.yml`, task-local key list at `roles/panel/tasks/secrets.yml:58-63` and inline immutable list at `:84` exactly as described, `dependencies: []` claim not directly checked but consistent with the role layout.

**Strengths.** The `expose_defaults` mechanism (include_role with `tasks_from` on a single `meta: noop`, `public: true`) is correct Ansible behaviour: role defaults load at role-default precedence (inventory/`-e` still win), unlike `vars_files`/`include_vars` which would silently outrank operator settings — the plan's own rationale (T-05-46) is accurate, and the claim of local validation on 2.22.0 is stated with the fallback failure mode ("is undefined"), which is the right falsifiable form. Single shared template for system/user cert units is clean.

**Concerns.**
- MEDIUM: `expose_defaults` having deliberately *no* argument_specs entry is subtle; a future contributor adding validation would break restore/rollback plays that include it with no inputs. The acceptance grep guarding "no spec entry" is good, but add a header comment in the entrypoint file stating *why* it must stay spec-less (the plan does include a header, but it should name the validation side effect explicitly).
- LOW: probing the node cert via `127.0.0.1:8443` is correct given STEAL-01's Reality→Traefik-on-8443 wiring; the prohibition against probing public 443 is right and test-anchored via grep-count rise.
- LOW: Task 3's placement in this plan (justification: 05-07 file budget) is sound but means the panel secrets refactor is exercised only by the container tier here; VM coverage arrives with 05-07's restore tests. Acceptable given the negatives exist in the container tier.

**Suggestions.** Make the "no spec for expose_defaults" guard a repo grep in `check.sh` (like the ops-path gate) rather than only plan acceptance, so it survives past this phase.

**Risk Assessment.** MEDIUM. Task 3 touches the Phase 2 secrets guard, but the guard negatives already exist in the container scenario, giving immediate regression coverage.

---

## 05-07

**Summary.** Same-host restore: `playbooks/restore.yml` (validate/stage → import panel.yml → apply dump → panel role re-run for token reconcile), three backup entrypoints, nested-run and marker helpers, VM proof. Anchors verified: token reconcile exists (`roles/panel/tasks/bootstrap.yml:169` "Lost or rejected token: revoke…"), confirm-flag model (`roles/node/tasks/main.yml:108-113`), `Requires=`-based subpage stop claim consistent with the stack templates.

**Strengths.** The order (validate archive fully — member allowlist, manifest format, postgres major — *before* the confirm-gated destructive steps) is the right shape; refusals before panel.yml runs mean a refused restore has touched nothing. The marker (internal squad) before/after test is a real data-level assertion, stronger than health checks. Local check-mode probe of the expose_defaults failure mode ("refusal, never 'is undefined'") is exactly the right falsifiable test for the 05-06 mechanism. The plan keeps archive format frozen (Open Question 4 resolved: no token/admin-url in archive).

**Concerns.**
- MEDIUM (gate gap): the plan's prohibition claims "check_no_log.py SECRET_FILE covers /secrets/ and the staging path" — the staging dir is `{{ xvpn_backup_dir }}/.restore`, and the current regex (`scripts/check_no_log.py:40`, `(\.env(\.j2)?|/secrets/.*)$`) does **not** match it. Tasks copying the extracted `panel-secrets.yml` within `.restore/` would escape the gate unless the regex is extended (e.g., add `\.restore/`) — the plan never says to extend it. Fix: add the staging-path pattern to SECRET_FILE in this plan (or 05-02) and add a decoy.
- MEDIUM: import of `panel.yml` into the restore playbook also imports its preflight play; on a "new host" restore path (05-08) that is intended, but on same-host restore the preflight re-run must tolerate the running stack (ports in use are checked as *our* listeners presumably — preflight was verified in Phase 1 for the deploy case, not the restore case). Should be asserted in the VM test that preflight passes mid-restore.
- LOW: the local probe runs `restore.yml` on the dev host with `become=false` and `--check`; tasks marked `check_mode: false` (tar listing, stat) will execute for real against nonexistent paths — they fail, which is expected, but the probe's reliance on "fails at the refusal, not earlier" is order-sensitive; keep the archive-resolution refusal strictly first after the asserts.
- LOW: `-1` single-transaction pg_restore on a large schema can be slow/locky; the plan flags A8 for a spike — good.

**Suggestions.** Extend SECRET_FILE for the staging dir in this plan; add an explicit VM assertion that the imported preflight play passes on an already-deployed host.

**Risk Assessment.** MEDIUM-HIGH. The most complex plan of the phase; mitigated by refusing-early design and a direct VM proof, but the gate gap above should be fixed before execution.

---

## 05-08

**Summary.** New-host restore (controller-source archive), secrets guard message pointing at the restore playbook, and five crafted-archive refusals proven non-destructive on the VM.

**Strengths.** The immutable-key comparison against the *shared* `xvpn_panel_secret_immutable_keys` default (from 05-06) with the "no hard-coded key list" grep gate is exactly the right seam. The loss simulation (volume `rm`, secrets and token deletion) is a genuine loss test, not a mock. Refusal negatives each assert marker state + secrets sha256 + InvocationID unchanged — non-destructiveness is proven, not assumed.

**Concerns.**
- MEDIUM: after the successful new-host restore, the stand's state (restored secrets from archive) persists into later ops files in the same side_effect run (05-10's update_rollback etc. run after). The restored admin password/token now differ from what `vars/panel.yml` originally had — later nested converges that assume the original vault values could fail confusingly. The plan should state the hand-off state explicitly (it does note the post-reboot verify records the re-created token, but later *nested converges* also matter).
- LOW: the mismatch negative requires a host secrets file to exist; sequencing after the successful restore provides it — correct, but fragile to reordering of cases within the file.
- LOW: `grep -c 'Phase 5' roles/panel/tasks/secrets.yml <= 2 [HEAD=3]` — I confirmed the fail_msg at `:93-95` mentions restore, but did not count the three occurrences; the executor should re-verify the count before relying on the gate.

**Suggestions.** Document the post-restore stand state at the end of `restore_new_host.yml` (what differs from `vars/panel.yml` now) so 05-10/05-11 authors inherit it consciously.

**Risk Assessment.** MEDIUM. Heavy but well-guarded; the stand-state hand-off is the main intangible.

---

## 05-09

**Summary.** Shared image-ref validator called from panel/edge/node; exact pins for the two floating defaults and the fixture. Every anchor verified: the `:latest$` checks at `roles/edge/tasks/main.yml:7,9` (grep count HEAD=2 matches the acceptance gate), floating tags at `roles/panel/defaults/main.yml:19`, `roles/edge/defaults/main.yml:7` and the fixture (5 occurrences repo-wide, matching `HEAD=5`), and — importantly — the node role's own regex (`roles/node/tasks/main.yml:27-29`) really does accept `:stable`, so the `node-image-floating-word` negative genuinely exercises the *new* validator and not the old assert.

**Strengths.** The refusal matrix per role with rendered-unit sha256 before/after is a strong "refusal changes nothing" pattern. Pins chosen with digest match to the floating tags at planning time (no content change) and the tag-API re-check at execution with a `CHECKPOINT REACHED` fallback is the right reversibility handling. Replacing the two partial edge checks (rather than stacking a third layer) avoids divergent validators.

**Concerns.**
- MEDIUM: the validator demands a registry host ("contains a dot or a port, or is localhost"). Any existing operator inventory using Docker-Hub official-image shorthand (e.g., `postgres:18.4` without `docker.io/library/`) will be refused on upgrade — a breaking change that must be documented loudly (docs in 05-17 do not explicitly mention the registry-host requirement per the plan text). Check the shipped panel postgres default actually carries the `docker.io/` prefix; if it does, ship-time is safe, but user inventories may not.
- LOW: `edge` token in the forbidden list (`latest|dev|main|master|edge|nightly|rolling|stable`) — the substring "edge" also appears in... image names like `nginx-unprivileged`? No, token check is on the *tag* portion only per the assumption text; ensure implementation scopes the check to the tag (the plan says "tags containing the tokens", good).
- LOW: pin drift (Docker Hub re-tags) has the checkpoint fallback — good.

**Suggestions.** Add the registry-host requirement to the 05-17 docs checklist and to the validator's fail_msg (it presumably already names the rule).

**Risk Assessment.** LOW–MEDIUM. Simple, thoroughly anchored; the breaking-change-for-operators angle deserves a doc mention.

---

## 05-10

**Summary.** Deployed-vs-desired tag guard reading `Image=` from rendered Quadlet files (truth independent of the state file, so Phases 2–4 installs are covered), root-owned state file, `pre_update` entrypoint (script.yml include → dump → state), Postgres major guard, state recording on edge/node. Anchors verified: the panel role include order (`secrets.yml:38` → `stack.yml:41`) matches the "between secrets and stack" placement; the decommission-side quadlet path precedent exists.

**Strengths.** Using the deployed units — not the state file — as the change detector is the single best decision in the update design (works on upgraded installs, immune to state-file loss/tampering). The VM case proving the dump works on a host with *no* backup dir/script yet (Phases 2–4 reality) closes T-05-40. The mtime comparison (archive not newer than the unit file) is a clever temporal proof of "dump before units change". Major-guard refusal with the manual-procedure pointer satisfies D-09 exactly.

**Concerns.**
- MEDIUM: check-mode semantics are under-specified: "in check mode the run reports 'would dump' and changes nothing" — must also skip the state-file write; if the state write is guarded by the same check-mode branch, fine, but say so, or the check-mode idempotence tests (used by the local probes of 05-07/05-11) will exercise a divergent path.
- MEDIUM: "fail when the DB container is not running" blocks tag changes for an operator who deliberately stopped the Panel for maintenance; a documented override (e.g., the existing rollback flag, or an explicit `xvpn_backup_skip_pre_update`) would be kinder. Current design is safe-by-default; just document the recovery path.
- LOW: state file at `xvpn_podman_rootless_home_root/state` root-owned: three roles (running under different service users via include_role with become) all write it — ensure all writers run as root (they do, tasks are root-scope) and that slurp in rollback is also root (it is).
- LOW: `postgres:19.0` negative depends on the desired-image validator (05-09) accepting it *and* the major guard refusing — correct layering.

**Suggestions.** Specify check-mode behaviour for the state write explicitly; add the "Panel stopped" recovery path to docs (05-17 checklist).

**Risk Assessment.** MEDIUM. Core OPS-04 plumbing; verified anchors and the VM proof make it tractable.

---

## 05-11

**Summary.** `playbooks/rollback.yml`: per-host rollback set from the state file, predump restore before re-rendering previous tags via the *same* roles (no second render path — enforced by a zero-grep on template/copy in the playbook), `xvpn_backup_restore_start: false`, rollback flag suppressing the second dump, refusals for unconfirmed/empty-set/double rollback.

**Strengths.** This is the hardest plan and the design is right: set_fact of previous refs beats inventory precedence, persists across imported plays, and the imported `panel.yml`/`node.yml` guarantee one render path (the zero-`template|copy` grep gate turns that claim into a checked invariant). The backend-only case (untouched Traefik: byte-identical unit, no restart, set non-empty so no false refusal) resolves the classic rollback edge case; the `rollback-twice` refusal follows naturally from `rolled_back` marking; Pitfall 2 (self-destructing rollback) is explicitly closed by the rollback flag and the pre/post archive-count assertions.

**Concerns.**
- MEDIUM: budget creep — 05-11 adds two full update+rollback cycles (~2 nested converges + 2 nested rollbacks) to `vm/ops/update_rollback.yml` without restating the alma10 leg budget (05-10 estimated the ops chain at ~45 min cumulative; 05-11 likely pushes the alma10 `vm` leg past 75 min toward the 100-min checkpoint). The checkpoint mechanism exists, but the plan should carry its own leg-duration estimate as its siblings do.
- MEDIUM: ordering inside rollback — predump restore (old data in) happens *before* previous tags are rendered/started; the backend start then comes from the imported converge. If stack.yml recreates the backend unit *before* the restored volume data is fully consistent (pg_restore completed synchronously, so fine) — OK — but the health-wait in the imported converge is on the *old* backend; verify the bootstrap token reconcile (which runs again inside the imported panel role against the *rolled-back* DB) is exercised — it is the same reconcile path proven in 05-07, good.
- LOW: `xvpn_panel_hosts_group`/`xvpn_node_hosts_group` defaults in the play target — the local probe overrides both to `all`; on the dev host this also targets "nodes"=localhost; fine under `--check`.
- LOW: the final reminder play prints refs — good — but nothing verifies the printed refs match `previous` exactly; the VM asserts state fields, close enough.

**Suggestions.** Re-state the alma10 leg budget in the plan; add one VM assert that the post-rollback converge (default vars) does not create a new pre-update archive (it is implied by the "no dump" assertion — make it explicit for the backend-only case too).

**Risk Assessment.** MEDIUM-HIGH. Complexity is inherent; the design and gates are the best in the phase, but the two nested-converge-heavy cases are where CI flakiness will land.

---

## 05-12

**Summary.** `hardening` role SSH component: LSR sshd drop-in `00-xvpn-hardening.conf`, key-session guard (journal `Accepted publickey` match), `sshd -t` via LSR `validate:`, reload-not-restart, `sshd -T` effective-value assert; wired into both playbooks after notify.

**Strengths.** The three-layer lockout defence (guard → validate → effective-config assert) plus Molecule's own SSH reconnect as the ultimate "session survived" proof is exactly right. The guard refusal naming the toggle (only escape = disabling the component) avoids a silent-bypass variable. No cipher lists + a zero-grep gate respects crypto-policies. `sshd -T` printing `permitrootlogin without-password` for `prohibit-password` is correctly anticipated.

**Concerns.**
- MEDIUM: A1 (journal line format) is the single point of failure across 3 vm legs + 2 node-vm hosts; the plan defines the checkpoint fallback but no *soft* fallback. Consider a secondary signal in the same guard (e.g., also accept `sshd[NN]: Accepted publickey` in `lastlog`/`journalctl _COMM=sshd`) only if the executor confirms the format varies — keep it strict until evidence says otherwise.
- LOW: on node-vm, hardening is applied during converge *before* idempotence; the second converge re-runs the guard (journalctl now has multiple `Accepted publickey` lines — still matches). Fine.
- LOW: LSR `sshd_config_file` pointing into `sshd_config.d/` relies on the main config including the dir (EL10 default does); the `sshd -T` assert would catch a non-including image, good.

**Suggestions.** None substantive; keep the guard strict.

**Risk Assessment.** MEDIUM. Behaviour is VM-only (correctly), and the reconnect test is the strongest possible evidence.

---

## 05-13

**Summary.** fail2ban from EPEL subpackages (no meta-package/sendmail), `firewallcmd-rich-rules`, jail port from `xvpn_common_ssh_port`, distribution-specific EPEL release package, real ban/unban proof per leg; node-vm verifier include.

**Strengths.** Verified-in-research package selection (`fail2ban-server/-firewalld/-systemd`, avoiding `fail2ban-sendmail`) with an rpm-level negative (`rpm -q fail2ban-sendmail` → not installed) is precise. The ban→rich-rule→unban lifecycle test with bounded retries on a TEST-NET address is a real functional proof. The "never reload firewalld" prohibition with a grep gate protects podman runtime rules — the correct EL10 instinct.

**Concerns.**
- MEDIUM: **CI-runner self-ban risk.** `ignoreip` defaults to loopback only; the Molecule/GHA runner connects from a non-loopback IP. Any transient SSH auth hiccup (e.g., during the sshd reload in 05-12, or VM boot races) × maxretry 5 within findtime = the runner is banned mid-leg and the whole matrix reds with a confusing timeout. Add the runner/host-only network address to `xvpn_hardening_fail2ban_ignoreip` in the vm/node-vm stand vars (and say so in the plan).
- LOW: A4 (ban lands in the zone carrying SSH) is tested only on single-zone stands; the docs caveat (05-17) is correctly planned. Good honesty.
- LOW: enabling EPEL via `epel-release`/`oracle-epel-release-el10` keyed on `ansible_facts['distribution']` — A14 covers Oracle; ensure the unknown-distribution failure message names `xvpn_hardening_epel_manage` (plan says it does).

**Suggestions.** Add runner ignoreip to the stands; record `fail2ban-client get sshd actions` output in the SUMMARY to document the action chain actually in effect.

**Risk Assessment.** MEDIUM. Solid design; the runner-ban scenario is the main operational risk and is cheap to prevent.

---

## 05-14

**Summary.** dnf-automatic (security-only, `reboot = never`), OnFailure drop-in on `dnf-automatic.service`, optional reboot-check timer via `dnf needs-restarting -r` raising the shared hook; per-component toggles proven by the all-off node container case.

**Strengths.** The reboot-check unit "either succeeds or fails *with a hook line*" acceptance is the correct non-silent formulation (no assertion that all VMs are reboot-clean). ini_file on `automatic.conf` matches the verified no-drop-in reality of dnf config. The toggles-off container negative asserting *absence of packages* (not just files) is stronger than usual.

**Concerns.**
- LOW: with `apply_updates = yes` and the timer enabled, a long-running CI leg could theoretically cross a `dnf-automatic.timer` firing window (default 06:00/18:00 + Persistent); improbable, but a kernel update applying mid-leg would contaminate later asserts. Acceptable residual risk; note it.
- LOW: A5/A6 (unit names, non-zero exit on failure) are checked in-VM per plan — the verify already asserts `systemctl show -p OnFailure` and the hook line, which covers A6's consequence directly. Good.
- LOW: `emit_via = stdio` sends output to the journal only — consistent with D-10's journal-always channel.

**Suggestions.** None beyond the existing assumptions.

**Risk Assessment.** LOW. Small surface, direct VM asserts.

---

## 05-15

**Summary.** Canonical `examples/inventory` (Panel + 1 LAN node, vault placeholders), consumer-side `requirements.yml`/`site.yml`, and switching node-vm to full `site.yml` fed by the *example* values, twice, `changed=0`, on both core lines. Anchors verified: current converge imports at `converge.yml:12,17` + comment at `:2` (the acceptance gate `HEAD=3` for `playbooks/(panel|node).yml` matches exactly), `playbooks/site.yml` is the two-import composition, `check_acme_ca` exists in `scripts/check.sh` (referenced as a gate for the site.yml-referencing converge), gitleaks placeholder forms.

**Strengths.** "CI deploys exactly what users copy" (T-05-28) is the strongest possible answer to doc/example drift, and loading example vars *then* stand overrides ("later include wins") is the correct layering. Unedited-example refusal (example.com + `<from vault>`) turns the example into a safe-by-default artifact. The idempotence step over `site.yml` satisfies QA-04 and the QA-06 2.22 full-playbook leg in one stroke.

**Concerns.**
- MEDIUM: switching node-vm converge to `site.yml` changes what the *existing* side_effect plays (profile drift, decommission, LAN probe at `side_effect.yml:6-1354`) run against; those plays were built around `panel.yml`+`node.yml` semantics. Since `site.yml` is compositionally identical, risk is low, but the plan should explicitly state that no side_effect/verify edits are needed and why (the recording plays and nested runs target role behaviour, not playbook names).
- MEDIUM: this plan red-runs the heaviest workflow (node-vm, 4 legs) with the full stack including hardening SSH + notify + backup on both VMs; any unresolved idempotence defect from 05-02..05-14 surfaces here. That is by design (wave 15 after all behaviour), but it is the phase's integration pinch point — expect debugging cost here.
- LOW: `vars: ansible_pipelining: true` on an `import_playbook` is legal but affects nothing functionally; fine.
- LOW: example `xvpn_edge_acme_ca: staging` + comment is good; ensure `check_acme_ca`'s gate matches the converge's reference form (`playbooks/site.yml` string) — the verify includes it in `check.sh` non-zero fails_when, so a mismatch fails locally first.

**Suggestions.** Add an explicit "no side_effect changes needed" note; run the syntax-check + `check.sh` before dispatch to fail fast.

**Risk Assessment.** MEDIUM. Integration risk concentrated here, deliberately.

---

## 05-16

**Summary.** `scripts/gen_variables.py` (TDD, 5 tests) generating `docs/variables.md` from `argument_specs` with a `--check` drift gate and an undocumented-default failure mode; `scripts/check_examples.py` (6 tests) gating example keys against specs/playbook allowlist and vault placeholder rules; wired into `check.sh`.

**Strengths.** Rejecting aar-doc/antsibull-docs (both SUS per the legitimacy audit) for a PyYAML script is the right call, and the two known undocumented defaults (`xvpn_edge_dynamic_dir`, `xvpn_edge_home`) are fixed rather than allowlisted away — the generator can then *fail* on future undocumented defaults, which is the durable property. The example gate's vault-reference + placeholder rules close the realistic "secret committed into the example" path with a unit-tested contract.

**Concerns.**
- LOW: the "default must have a spec entry" check scans `defaults/main.yml` keys — role defaults that are Jinja references to other roles' vars (e.g., `xvpn_backup_activate` defaulting to `xvpn_panel_activate`) are fine as keys, but *playbook-level* vars (like the planned `xvpn_notify_cert_targets` set in `panel.yml` plays, never in defaults) are invisible to this check — fine, but document that the check covers defaults only.
- LOW: the playbook-word allowlist in `check_examples.py` (any `xvpn_*` word in `playbooks/*.yml`) is loose (a typo introduced into a playbook would legitimize the same typo in examples); acceptable given the reference gate covers specs precisely.
- LOW: `--check` determinism depends on sorted iteration and stable YAML rendering — tests 3 covers it.

**Suggestions.** Consider asserting in test 4 that the error message names both role and file (the acceptance only checks exit 1).

**Risk Assessment.** LOW. TDD'd, repository-local, no new dependencies.

---

## 05-17

**Summary.** Link-checker gate, short EN README (≤90 lines, Quickstart), 7 EN guides with the old README's warnings preserved (grep-enforced), push-based verification exploiting the lint path filter.

**Strengths.** The "paste verbatim into a temporary Reference section, then redistribute and delete the heading" workflow makes content loss mechanically impossible mid-task, and the final greps (CGNAT, IPv4-only, Decommission/Re-key/Check mode, `permissive` prohibition) pin the safety-critical statements. The link gate converts doc rot into CI failure. Correctly sequencing docs *after* all behaviour plans.

**Concerns.**
- LOW: the Task 2 verify includes `git diff --quiet origin/main -- docs/en README.md` (push-based proof) — Markdown-only pushes skip lint, but the *gitleaks* gate still runs on every push per the WR-01 decision, so the push is not entirely unverified. Fine.
- LOW: the ≤90-line README cap is arbitrary; if the links table plus quickstart genuinely need 95 lines the gate fails spuriously — minor.
- LOW: guides must track behaviour plans' *final* decisions (e.g., fail2ban zone caveat, dnf unit names) — the read_first correctly includes 05-02..05-16 SUMMARYs.

**Suggestions.** Add `xvpn_podman_rootless_image_refs` registry-host requirement (05-09 concern) to the 05-17 docs checklist.

**Risk Assessment.** LOW. Mechanical, gated.

---

## 05-18

**Summary.** Four mandatory RU guides written from the final EN guides, cross-linked both ways, README links all four; link-gate + safety-statement greps (`чувствител`, `ausearch`, `permissive`) enforce content.

**Strengths.** The acceptance greps for the safety-critical statements (archive sensitivity, never-permissive) prevent the RU guides from being softer than the EN ones — the exact failure mode of translated docs. Commands/variables stay English per project language rules; the link gate covers the cross-references.

**Concerns.**
- LOW: RU guides are hand-maintained translations with no drift gate against the EN content beyond the few greps; over time they will lag. Acceptable for v1; a future `docs/ru` freshness note (last-reviewed date) would help.
- LOW: `git diff --quiet origin/main` gates rely on the push having happened; the fails_when covers it.

**Suggestions.** Add a "last synced with EN: <date>" header line per RU guide.

**Risk Assessment.** LOW. Docs-only, gated, last in sequence.

---

## Cross-Plan Observations

1. **HIGH (schedule, deliberate):** the phase-level assumption in 05-01 makes all 18 plans strictly sequential (each pushes to `main` and waits for CI of that HEAD, several with dispatched 30–120-min VM runs). Even at best-case durations this is a very long chain; any red leg in waves 3–14 (restore/rollback VM cases are the flaky candidates) blocks everything behind it. The checkpoint/timeout mechanics exist, but the plan set has no fast-path for the independent hardening trio (05-12..05-14 could conceptually parallel 05-07..05-11). If schedule matters, consider relaxing the "wait for CI of exact HEAD" rule for waves whose files provably don't overlap.
2. **MEDIUM — VM leg budget creep:** the alma10 `vm` leg accumulates backup (05-03) + alerts (05-04/05-05) + restore (05-07) + restore_new_host (05-08) + update_rollback (05-10) + *two more rollback cycles* (05-11). Only 05-10/05-11 carry explicit budget numbers, and 05-11 does not restate the running total. The 100-min checkpoint will likely fire first here. Require each plan touching `vm/ops/*` to restate cumulative leg estimates.
3. **MEDIUM — check_no_log SECRET_FILE gap (05-07):** the restore staging dir `{{ xvpn_backup_dir }}/.restore` is not matched by the current regex (`scripts/check_no_log.py:40`); the plan's prohibition cites the gate as covering it, which is currently false. Extend SECRET_FILE and add a decoy in 05-07 (or 05-02).
4. **MEDIUM — fail2ban vs CI runner (05-13):** add the runner address to stand `ignoreip` before this lands, or expect transient red legs.
5. **Verified-strength pattern:** across the set, refusals are consistently proven *non-destructive* (sha256/InvocationID/marker/archive-count unchanged), destructive operations carry confirm flags modelled on the existing `xvpn_node_decommission_confirm` (`roles/node/tasks/main.yml:108-113`), and secrets never cross process argv. The threat models are not decorative — nearly every STRIDE row maps to a grep gate or VM negative.

## Overall Risk Assessment

**MEDIUM-HIGH** for execution, **LOW** for design quality. The plan set is unusually well-anchored: I verified ~20 specific file:line claims and found the plans accurate, including subtle ones (node regex accepting `:stable`, converge import counts, side_effect play names, `secrets.yml` list locations). The residual risk concentrates in (a) the 18-deep sequential CI chain with VM-heavy legs, (b) the restore/rollback plans (05-07/05-08/05-11) where live-EL10 assumptions (A7/A8/A13, pg_restore flags, local tag aliases) are only closable in CI, and (c) the small but real gate gap in 05-07 and runner-ban risk in 05-13 — both cheap to fix before execution. The phase achieves its five ROADMAP criteria if the chain completes: OPS-01/02 (05-03..05-08), OPS-03/04 (05-09..05-11), OPS-05 (05-02..05-06), HARD-01..04 (05-12..05-14), QA-04/06 + DOC-01..03 (05-01, 05-15..05-18), with D-20 topology respected throughout.

---

## Qwen Review


# Phase 5 Plan Review — xvpn.remnawave

## Overall Assessment

The 18 plans form an exceptionally well-structured, dependency-aware execution chain. The research is thorough, the threat modeling is consistent, and the verification strategy (container tier for rendering, VM tier for behavior, local probes for defaults loading) is sound. The plans demonstrate deep familiarity with the existing codebase and build on established patterns rather than introducing ad-hoc approaches. The primary risks are concentrated in the `[ASSUMED]` items that can only be proven on real EL10 VMs, and in the sheer length of the sequential chain (18 waves, each waiting for CI).

---

## 05-01

**Summary:** Introduces the ansible-core 2.21/2.22 matrix. Correctly identifies the `ansible-core>=2.21,<2.22` pin in `requirements-dev.txt:3`, the hardcoded `python-version: "3.12"` in all three workflows, and the `jinja[spacing]` issue in `roles/edge/tasks/decoy.yml`. The approach of widening the range and pinning per-leg on the pip command line is correct.

**Strengths:**
- Verified: `requirements-dev.txt` line 3 is indeed `ansible-core>=2.21,<2.22`; `.ansible-lint:3` already has `supported_ansible_also: ["2.20", "2.21", "2.22"]` so no lint config change needed
- The `Assert the ansible-core line` step using `ansible.release.__version__` is a robust guard against silent pip resolution mismatches
- Correctly leaves molecule-vm.yml, gate.yml and selfsteal.yml unchanged (Python 3.12 resolves to 2.21)
- Local probe of `ansible-playbook --check` for restore.yml/rollback.yml is an excellent pre-VM safety net

**Concerns:**
- **LOW**: The plan says `decoy.yml:27,37` are the `jinja[spacing]` hits. Verified: `roles/edge/tasks/decoy.yml` lines 20-45 contain the `set_fact` blocks with complex Jinja. The line numbers are plausible but should be confirmed at execution time since the file could have shifted.
- **LOW**: The plan mentions `molecule 26.11.0` might need bumping to `26.11.1` if the 2.22 leg fails inside molecule itself. This is a reasonable contingency but should be documented as a checker-verified fact, not assumed.

**Suggestions:**
- Consider adding a `ansible --version` output capture to the SUMMARY template so the proof is copy-pasteable

**Risk Assessment:** LOW — well-scoped, minimal file changes, clear verification

---

## 05-02

**Summary:** Creates the `notify` role with the shared OnFailure hook, webhook secret handling, and DOC-04 gate extensions. The design of deriving companion file paths from the `--config` path (`${config%.curl}.body`) is elegant and avoids cross-scope shared directories.

**Strengths:**
- The safe-alphabet message construction (`[A-Za-z0-9 @._-]` reduction) correctly prevents journal content leakage to third-party webhooks
- `curl -K` config file approach keeps the URL out of `ps` output — verified threat mitigation
- The `check_no_log.py` self-test extension with two webhook decoys follows the established pattern (11 existing decoys in `scripts/check_no_log.py:88-98`)
- Container-tier proof of the hook via `systemd-run --unit ... -p OnFailure=...` is a sound end-to-end test

**Concerns:**
- **MEDIUM**: The plan says `xvpn_notify_webhook_url` assert uses `quiet: true, no_log: true`. However, the assert's `fail_msg` must name the variable without echoing its value. The plan says "naming the variable and the rule, never the value" but doesn't show the exact `fail_msg` template. If the fail_msg accidentally includes `{{ xvpn_notify_webhook_url }}`, it would leak. This needs careful implementation.
- **LOW**: The plan creates 12 files (above the 10-file warning). The justification is sound (one concern, one CI round), but the checker's scope_sanity warning is expected and handled.
- **LOW**: The template unit `xvpn-notify @.service` uses `%i` as the instance name. The plan correctly sanitizes this in the script, but systemd itself passes `%i` unmodified to `ExecStart`. The sanitization happens inside the script, which is correct but means the script must be robust against any string systemd passes.

**Suggestions:**
- Add an explicit acceptance grep: `grep -c 'xvpn_notify_webhook_url' roles/notify/templates/xvpn-notify.sh.j2` must be 0 (the URL never appears in the script text)

**Risk Assessment:** LOW-MEDIUM — the webhook secret handling is security-critical but well-designed with multiple gate layers

---

## 05-03

**Summary:** Creates the `backup` role with the dump script, user timer, rotation, and failure isolation. The archive format (db.dump + panel-secrets.yml + manifest.yml in one tar) is the restore contract for Plans 05-07/05-08.

**Strengths:**
- Verified: `roles/panel/defaults/main.yml:19` has `xvpn_panel_valkey_image: docker.io/valkey/valkey:9-alpine` (floating tag) — the plan correctly identifies this will trigger a pre-update dump on first run after Plan 05-09 pins it
- The `script.yml` self-sufficiency (creates backup dir + renders script) is important for Phase 2-4 upgrade paths
- The awk order gate (`mv` before `rm -f`) is a clever static proof that rotation cannot precede finalization
- The VM negative `backup-db-stopped` proves both failure isolation and hook delivery in one test

**Concerns:**
- **MEDIUM**: The plan assumes `pg_dump` works without a password via local socket inside the container (`[ASSUMED]` A7). The official postgres image does trust local connections by default, but if the `remnawave-db.container.j2` overrides `pg_hba.conf` or sets `POSTGRES_HOST_AUTH_METHOD= scram-sha-256`, this would fail. The plan mentions `PGPASSWORD` as a fallback but doesn't specify how it would be passed (the script bakes in PG_USER/PG_DB but not the password). This needs resolution before VM testing.
- **LOW**: The `xvpn_backup_dir` default `{{ xvpn_panel_home }}/backups` depends on `xvpn_panel_home`, which is itself a default. In the ops plays where role defaults are not loaded, the plan correctly uses literal paths. This is well-handled.

**Suggestions:**
- Add a comment in the backup script template about the `pg_dump` auth assumption and the `PGPASSWORD` fallback path

**Risk Assessment:** MEDIUM — the archive format is a costly contract (D-02), and the `pg_dump` auth assumption needs VM proof

---

## 05-04

**Summary:** Builds the webhook sink test stand and proves webhook delivery from both system and user scopes on the enforcing VM. Adds the backup staleness check (`xvpn-panel-backup-age`).

**Strengths:**
- The stdlib HTTP sink (`xvpn_webhook_sink.py`) is a clean, self-contained test stand that avoids external dependencies
- The system timer for staleness check (rather than user timer) correctly handles the case where the user manager or linger is broken
- The secrecy assertion (`journalctl -b` and `ps -eo args` contain no `18099/hook`) is a strong proof that the URL stays in the 0600 config files

**Concerns:**
- **MEDIUM**: The sink binds to `127.0.0.1:18099`. The plan says the user-scope hook uses the rw-panel curl config to reach it. But the user-scope hook runs as `rw-panel`, and the sink runs as a system service. The loopback address should be reachable from any user, but the plan should verify this explicitly in the VM test (it does — the user-scope sink line assertion covers this).
- **LOW**: The `xvpn_backup_max_age_hours` default of 50 (two daily intervals plus slack) is reasonable but could be surprising if the operator changes the calendar to `hourly` without adjusting the age threshold. The plan could add a note about this coupling.

**Suggestions:**
- Consider adding a comment in the backup script about the relationship between `xvpn_backup_calendar` and `xvpn_backup_max_age_hours`

**Risk Assessment:** LOW — well-scoped, builds cleanly on Plan 05-03

---

## 05-05

**Summary:** Adds the daily certificate check to role `notify`, with TLS probe via `openssl s_client` + `x509 -checkend`. Proves success and failure on the enforcing VM.

**Strengths:**
- The check correctly refuses the Traefik default certificate (`TRAEFIK DEFAULT CERT` issuer check), preventing false positives when ACME renewal fails silently
- The `-checkhost <domain>` flag catches wrong-certificate scenarios (e.g., a cert for a different domain served by Traefik)
- The empty-target case (timer disabled when no targets) is correctly handled
- Container-tier `systemd-analyze verify` for all system units is a good static validation

**Concerns:**
- **LOW**: The plan uses `127.0.0.1:443` for Panel cert checks. Verified: `playbooks/panel.yml` doesn't set `xvpn_edge_https_address`, so it uses the role default. The Panel's Traefik listens on `:443` (public), but the check probes loopback. This is correct because Traefik binds to all interfaces by default (`:443` includes loopback). However, if the operator later restricts Traefik to a specific interface, the check would break. This is an acceptable trade-off for v1.
- **LOW**: The plan says "Pebble certificate is valid for less than 100 years" to justify the 36500-day threshold test. Pebble's default cert validity is actually 24h for issuance but the test sets the threshold to 36500 days (100 years), which would fail any real cert. This is correct for testing purposes.

**Suggestions:**
- None significant — this is a clean, well-scoped plan

**Risk Assessment:** LOW

---

## 05-06

**Summary:** Wires role `notify` into the node play with the node certificate target (loopback `xvpn_edge_https_address` = `127.0.0.1:8443`). Proves the node certificate alert on all four node-vm legs. Also introduces `expose_defaults` entry points for `panel` and `podman_rootless` roles.

**Strengths:**
- Verified: `playbooks/node.yml:36` sets `xvpn_edge_https_address: "127.0.0.1:8443"` — the cert check correctly probes the loopback TLS entrypoint, not the public 443 owned by Xray
- The `expose_defaults` pattern (single `meta: noop` task, `public: true`) is a clever solution to the role-defaults-precedence problem. The plan correctly validates this locally on ansible-core 2.22.0
- Moving `xvpn_panel_secret_keys` and `xvpn_panel_secret_immutable_keys` to `roles/panel/defaults/main.yml` eliminates the hard-coded key lists in `secrets.yml` and `restore_stage.yml`

**Concerns:**
- **MEDIUM**: The `expose_defaults` entry point has no `argument_specs` entry. The plan explicitly guards against adding one (`grep -c 'expose_defaults' roles/panel/meta/argument_specs.yml` must be 0). This is correct because argument_specs validation would run for that entry point and fail on the missing inputs. However, this means `check.sh`'s argument_specs existence check (which only checks for the file, not entry points) won't catch a missing spec for `expose_defaults`. This is intentional and well-documented.
- **LOW**: The plan says the node-vm converge stays idempotent with `notify` on both hosts. This is a strong claim that depends on the `notify` role being fully idempotent (no `changed` on re-run). The plan's acceptance criteria include `changed=0` on all four legs, which is the correct proof.

**Suggestions:**
- Consider adding a comment in `expose_defaults.yml` explaining why it has no argument_specs entry (the plan already does this in the task description, but a code comment would help future maintainers)

**Risk Assessment:** LOW-MEDIUM — the `expose_defaults` pattern is novel but well-validated

---

## 05-07

**Summary:** Creates `playbooks/restore.yml` with validation, staging, and apply task files. Proves same-host restore and the unconfirmed refusal on the enforcing VM.

**Strengths:**
- The three-phase structure (validate → import panel.yml → apply) correctly handles the token reconciliation: `bootstrap.yml` already has the "Lost or rejected token: revoke ... then create" logic (verified in `roles/panel/tasks/bootstrap.yml:117-165`)
- The `tar -tvf` allowlist (exactly 3 regular files) and `--no-same-owner --no-same-permissions` are strong tampering mitigations
- The local probe (`ansible-playbook --check` without a VM) catching "is undefined" errors is an excellent pre-VM safety net
- The `nested_playbook_run.yml` helper with `xvpn_nested_playbook is abs` assert enforces the ops path rule

**Concerns:**
- **HIGH**: The plan assumes `pg_restore --clean --if-exists --no-owner -1` (single transaction) works on the Remnawave 3.4.11 schema (`[ASSUMED]` A8). If the schema has circular foreign keys or dependent objects, `--clean` might fail to drop them in the right order. The plan says "on failure the executor records the pg_restore error in the SUMMARY and adjusts flags (e.g. dropping -1)". This is a reasonable contingency, but the `-1` flag (single transaction) might need to be dropped if `pg_restore` fails with dependency errors. This is the single highest-risk assumption in the phase.
- **MEDIUM**: The plan uses `podman cp` to get the dump into the container, then `podman exec` to restore. This is correct (PITFALLS 17: don't copy volume files), but the `podman cp` + `podman exec rm` pattern needs the container to be running. The plan correctly stops `remnawave.service` first but starts it after `pg_restore`. Wait — the plan says "stop remnawave.service" then "pg_restore" then "start remnawave.service". But `remnawave-db.service` is a separate unit. The plan needs to ensure `remnawave-db.service` is running during `pg_restore`. Looking at the plan again: it says "stop remnawave.service (the subscription page stops with it through Requires=)" — so only the backend is stopped, not the DB. This is correct.
- **LOW**: The `xvpn_backup_restore_start: false` option (added in this plan, consumed by rollback in 05-11) is a good design that avoids starting the new backend on restored data.

**Suggestions:**
- Add a spike task before the main restore implementation: run `pg_restore --clean --if-exists --no-owner -1` on a test dump in the VM and verify it succeeds. If it fails, adjust flags before implementing the full restore flow.
- Document the `remnawave-db.service` must be running during restore (the plan implies this but doesn't state it explicitly)

**Risk Assessment:** MEDIUM-HIGH — the `pg_restore` flags assumption is the single biggest technical risk in the phase

---

## 05-08

**Summary:** Adds the controller-source branch (restore from a new host) and five crafted-archive refusals. Proves new-host restore and refusals on the enforcing VM.

**Strengths:**
- The immutable-key comparison using `xvpn_panel_secret_immutable_keys` (from Plan 05-06) eliminates hard-coded key lists
- The five crafted-archive negatives (traversal, extra member, manifest format, postgres major, secrets mismatch) provide comprehensive tampering coverage
- The "imitation in the same VM" approach (stop stack, remove volume, restore) is pragmatic and avoids the cost of a second VM pair

**Concerns:**
- **MEDIUM**: The plan says "the Phase 2 secrets guard message points the operator at playbooks/restore.yml". Verified: `roles/panel/tasks/secrets.yml:30-35` has `fail_msg: ... restore the secrets file from backup (Phase 5) ...`. The plan updates this to name `playbooks/restore.yml` specifically. This is a good improvement.
- **LOW**: The `fetch` module is used to copy the archive from the VM to the controller. The plan doesn't specify the `flat: true` option, which is needed to avoid creating a directory structure on the controller. The task description says "fetch the newest archive to `{{ lookup('env', 'MOLECULE_EPHEMERAL_DIRECTORY') }}/restore/` (flat)", so this is handled.

**Suggestions:**
- None significant — this is a clean continuation of Plan 05-07

**Risk Assessment:** MEDIUM — inherits the `pg_restore` risk from 05-07

---

## 05-09

**Summary:** Adds the shared image-ref validator, calls it from panel/edge/node, pins the two floating defaults, and proves the refusal matrix in the container tier.

**Strengths:**
- Verified: `roles/panel/defaults/main.yml:19` has `xvpn_panel_valkey_image: docker.io/valkey/valkey:9-alpine` and `roles/edge/defaults/main.yml:7` has `xvpn_edge_decoy_image: docker.io/nginxinc/nginx-unprivileged:1.31-alpine` — both are floating tags that the plan correctly identifies and pins
- Verified: `roles/edge/tasks/main.yml:7,9` has the two `:latest$` checks that the plan replaces with the validator call
- The validator's refusal of `latest|dev|main|master|edge|nightly|rolling|stable` is comprehensive
- The digest verification via Docker Hub tag API before editing is a good practice

**Concerns:**
- **MEDIUM**: The plan pins `valkey:9.2.1-alpine` and `nginx-unprivileged:1.31.7-alpine` based on Docker Hub tag API lookups done at planning time. If these tags are deleted or re-tagged before execution, the plan would fail. The plan acknowledges this ("if Docker Hub no longer serves 9.2.1-alpine or 1.31.7-alpine at execution time, the executor stops with ## CHECKPOINT REACHED"). This is a reasonable contingency.
- **LOW**: The node scenario negative `node-image-floating-word` uses `docker.io/remnawave/node:stable`. The plan says this is "accepted by the node role's own regex in tasks/main.yml, which only rejects untagged and `:latest`". Verified: `roles/node/tasks/main.yml` doesn't show the image validation in the lines I read, but the plan's claim is plausible given the edge role's current validation only checks `:latest$`.

**Suggestions:**
- Record the Docker Hub tag API response timestamps and digests in the SUMMARY for auditability

**Risk Assessment:** LOW-MEDIUM — the pin drift risk is acknowledged and handled

---

## 05-10

**Summary:** Adds the deployed-ref reader, state file writer, backup `pre_update` entrypoint with Postgres major guard, and state recording in edge/node. Proves the update path on the enforcing VM.

**Strengths:**
- Reading deployed refs from rendered Quadlet files (not the state file) correctly handles Phase 2-4 installations without a state file
- The `script.yml` include in `pre_update.yml` ensures the backup directory exists before the first dump (critical for upgrade paths)
- The Postgres major guard (fail before any change) is a strong safety net
- The local `podman tag` alias approach for offline VM testing is pragmatic

**Concerns:**
- **MEDIUM**: The plan says "If the DB container is not running while a dump is required, the run fails (no silent skip)". This is correct behavior, but the error message should be clear about why the dump failed and what to do (start the Panel first). The plan mentions this but doesn't show the exact `fail_msg`.
- **LOW**: The state file format (format 1, components.<panel|edge|node>) is a costly contract (D-06). The plan correctly identifies this and notes that future versions must maintain backward compatibility.

**Suggestions:**
- Add an explicit acceptance grep for the Postgres major guard `fail_msg` mentioning "manual dump/restore procedure"

**Risk Assessment:** LOW-MEDIUM — the state file format is a contract, but the implementation is straightforward

---

## 05-11

**Summary:** Creates `playbooks/rollback.yml` with the per-host rollback set, pre-update archive restore, and refusal of double rollback. Proves Panel-stack and Traefik rollback on the Panel VM and node rollback on the node VM.

**Strengths:**
- The "rollback set" concept (components with `previous != current` and `rolled_back` false) is elegant and handles partial updates correctly
- The `xvpn_podman_rootless_image_rollback: true` flag suppresses the second dump and marks `rolled_back: true` — this correctly prevents the "self-destructing rollback" anti-pattern (Pitfall 2)
- The reminder to update the inventory after rollback is a good UX touch
- The node rollback on node-vm (alma10 only, AlmaLinux gate) is a good budget decision

**Concerns:**
- **MEDIUM**: The plan says "hosts with an empty set end their rollback play and get an ordinary converge from the imported playbooks". This means a host that was not updated (or was already rolled back) will still run `panel.yml`/`node.yml` with the inventory refs. If the inventory refs match the deployed refs, this is a no-op (idempotent). But if the operator forgot to update the inventory after a previous rollback, this could re-apply the old refs. The plan's reminder message mitigates this, but it's worth noting.
- **LOW**: The plan uses `set_fact` to override the image refs with the previous values. The `set_fact` precedence beats inventory, which is correct. However, this means the rollback playbook must run on all hosts in the inventory, even those not being rolled back, to avoid fact leakage. The plan handles this with `meta: end_host` for hosts with empty sets.

**Suggestions:**
- Consider adding a `--check` mode test for rollback that shows what would be rolled back without actually doing it

**Risk Assessment:** MEDIUM — the rollback logic is complex but well-designed

---

## 05-12

**Summary:** Creates role `hardening` with the SSH component, wires it into panel.yml/node.yml, proves it on all vm legs and in node-vm.

**Strengths:**
- The key-session guard (read `SSH_CONNECTION`, check `journalctl -u sshd` for `Accepted publickey`) is a strong lockout prevention
- Using `fedora.linux_system_roles.sshd` (already in dependencies) with `sshd_config_file: /etc/ssh/sshd_config.d/00-xvpn-hardening.conf` is correct — the `00-` prefix sorts before cloud images' `50-*`
- The `sshd -T` assert after `meta: flush_handlers` proves the effective configuration
- No cipher/MAC/KEX lists (crypto-policies owns them) is the correct decision for EL10

**Concerns:**
- **MEDIUM**: The key-session guard assumes `SSH_CONNECTION` is visible without `become` and that the sshd journal line format is `Accepted publickey for <user> from <ip> port <port>`. These are `[ASSUMED]` (A1, A2) and must be proven on all three vm legs. If the journal format differs (e.g., Oracle Linux uses a different sshd version), the guard would fail. The plan says "If the line is absent on a leg, the executor stops with ## CHECKPOINT REACHED". This is a reasonable contingency.
- **LOW**: The plan sets `xvpn_hardening_ssh_enabled: false` in the container tier (no sshd). This is correct and well-tested.

**Suggestions:**
- Add a fallback variable `xvpn_hardening_ssh_assume_key_auth` for environments where the journal check cannot work (the plan mentions this in the RESEARCH but doesn't include it in the plan itself)

**Risk Assessment:** MEDIUM — the key-session guard assumption needs VM proof on all three distros

---

## 05-13

**Summary:** Adds the fail2ban component to role `hardening`, proves the jail and a real ban/unban through firewalld rich rules on every enforcing VM leg.

**Strengths:**
- Using subpackages `fail2ban-server fail2ban-firewalld fail2ban-systemd` (not the meta-package) correctly avoids pulling `fail2ban-sendmail`
- The EPEL package selection by `ansible_facts['distribution']` (`epel-release` vs `oracle-epel-release-el10`) is correct
- The `firewallcmd-rich-rules` banaction with `backend = systemd` is the right choice for EL10
- The ban/unban test (`fail2ban-client set sshd banip 203.0.113.9` → rich rule appears → `unbanip` → rule gone) is a strong end-to-end proof

**Concerns:**
- **MEDIUM**: The plan assumes the `firewallcmd-rich-rules` action bans in the zone that carries the SSH traffic (`[ASSUMED]` A4). On a single-interface Molecule VM, there's only one zone, so this is likely correct. But on a multi-zone production host, the action might write to the default zone instead of the interface's zone. The plan acknowledges this ("the multi-zone case is documented, not tested") and defers it to documentation. This is acceptable for v1.
- **LOW**: The plan never reloads firewalld from the hardening role. This is correct (runtime rules of other roles and podman would be dropped).

**Suggestions:**
- Add a comment in the fail2ban jail template about the multi-zone limitation

**Risk Assessment:** LOW-MEDIUM — the single-interface assumption is acceptable for Molecule testing

---

## 05-14

**Summary:** Adds the dnf-automatic component with the failure hook and reboot check, proves it on every VM host, and proves that all three toggles switch their components off.

**Strengths:**
- `upgrade_type = security`, `reboot = never` is the correct default (D-18)
- The `xvpn-reboot-check` timer with `dnf needs-restarting -r` is a good complement to dnf-automatic
- The OnFailure drop-in for `dnf-automatic.service` integrates it into the shared hook
- The container-tier toggle proof (all three off → nothing created) is a strong idempotence test

**Concerns:**
- **LOW**: The plan assumes `dnf-automatic.service` and `dnf-automatic.timer` exist on EL10 (`[ASSUMED]` A5). The RESEARCH says these were verified in the BaseOS package listing. This is a safe assumption.
- **LOW**: The plan uses `community.general.ini_file` to edit `/etc/dnf/automatic.conf`. This is correct (the config is INI format, no drop-in directory).

**Suggestions:**
- None significant — this is a clean, well-scoped plan

**Risk Assessment:** LOW

---

## 05-15

**Summary:** Writes the canonical example inventory, vault example, and consumer files, and switches node-vm to the full site.yml fed by the example values.

**Strengths:**
- Verified: `extensions/molecule/node-vm/converge.yml` currently imports `playbooks/panel.yml` and `playbooks/node.yml` separately — the plan correctly identifies this needs changing to `playbooks/site.yml`
- Verified: `examples/` only has `gitlab-deploy/` — the plan correctly adds `examples/inventory/` with the Panel + LAN node topology
- The `include_vars` approach (load example group_vars/host_vars, then override with stand vars) is correct and ensures every example variable is exercised by a real converge
- The vault.yml.example with `<from vault>` placeholders is correctly refused by the role asserts

**Concerns:**
- **MEDIUM**: The plan says the node-vm converge imports `playbooks/site.yml` with `vars: ansible_pipelining: true`. The current converge.yml uses `vars: ansible_pipelining: true` on each import_playbook. The plan must preserve this. Looking at the plan description: "replace the two import plays with one `ansible.builtin.import_playbook: ../../../playbooks/site.yml` with `vars: ansible_pipelining: true`". This is correct.
- **LOW**: The plan says "An unedited copy of the example is refused by the roles (example.com domains, <from vault> placeholders)". Verified: `roles/panel/tasks/main.yml:7` refuses `example.com` domains. The vault placeholders are refused by `roles/panel/tasks/secrets.yml` placeholder detection. This is correct.

**Suggestions:**
- Add a syntax-check test: `ansible-playbook --syntax-check -i examples/inventory playbooks/site.yml` should pass (the plan includes this)

**Risk Assessment:** LOW — well-scoped, builds on existing patterns

---

## 05-16

**Summary:** Generates `docs/variables.md` from `argument_specs` with a drift gate, and adds the example drift gate, both wired into `scripts/check.sh`.

**Strengths:**
- Verified: `xvpn_edge_home` and `xvpn_edge_dynamic_dir` exist in `roles/edge/defaults/main.yml:24-25` but not in `argument_specs` — the plan correctly identifies this gap and adds them
- The `--check` mode (regenerate and compare) is the correct approach for CI drift detection
- The `check_examples.py` gate (every `xvpn_*` key must be in some `argument_specs`, every `vault_*` key must be referenced and a placeholder) is comprehensive
- Using PyYAML from the ansible-core environment avoids new dependencies

**Concerns:**
- **LOW**: The plan rejects `aar-doc` and `antsibull-docs` (both rated SUS in the RESEARCH). The custom script approach is pragmatic and well-justified.
- **LOW**: The plan says "every default in `roles/*/defaults/main.yml` has a spec entry" after adding the two edge entries. This is a strong invariant that prevents future drift.

**Suggestions:**
- None significant — this is a clean, well-scoped plan

**Risk Assessment:** LOW

---

## 05-17

**Summary:** Adds the relative-link gate, writes the short README with Quickstart, and moves the old README content into EN guides.

**Strengths:**
- The README target of ≤90 lines (from 286) is a significant improvement in usability
- The "Reference (moved from README)" temporary heading in `quickstart.md` is a clever way to avoid losing content between the two tasks
- The link gate (`check_docs_links.py`) prevents broken links from accumulating
- The plan correctly preserves all operator warnings (CGNAT, own-address block, DNS without fallback, etc.)

**Concerns:**
- **LOW**: The plan says "docs are written after the behaviour plans so they describe the final behaviour of Plans 05-02..05-16". This is correct — the docs should describe the implemented behavior, not the planned behavior.
- **LOW**: The plan says `docs/` and `examples/` are not in `build_ignore`, so they ship in the collection tarball. This is intentional and correct.

**Suggestions:**
- Consider adding a README section that explicitly lists the supported ansible-core versions (2.21 and 2.22)

**Risk Assessment:** LOW — docs-only changes with a link gate

---

## 05-18

**Summary:** Writes the four mandatory Russian guides and cross-links them with the EN guides and the README.

**Strengths:**
- The cross-linking (EN ↔ RU at the top of each pair) is good for bilingual operators
- The acceptance greps for safety statements (`чувствител` in backup guide, `permissive` in troubleshooting) ensure critical warnings are not lost in translation
- Commands, paths, and variable names stay in English (project language rules)

**Concerns:**
- **LOW**: The plan says "written as Russian guides of the same content, not word-for-word copies". This is the correct approach — a translation should be idiomatic, not mechanical.
- **LOW**: The plan is Markdown-only, so it doesn't trigger lint CI. The local `bash scripts/check.sh` run (link gate) is the gate. This is correct.

**Suggestions:**
- None significant — this is a clean, well-scoped plan

**Risk Assessment:** LOW — docs-only changes

---

## Cross-Plan Observations

### Strengths of the Overall Phase Plan

1. **Dependency chain is correct**: Each plan builds on the previous ones, and the wave structure enforces the correct ordering. The `depends_on` fields are accurate.

2. **Verification strategy is layered**: Container tier for rendering/static checks, VM tier for behavior, local probes for defaults loading. This catches issues at the right level.

3. **Threat modeling is consistent**: The `T-05-SC` (third-party installs) threat is tracked across all plans, and no plan introduces unvetted dependencies.

4. **Security is defense-in-depth**: Webhook URL in `-K` config only, `no_log` + `diff: false` on all secret tasks, `check_no_log.py` gate with self-test decoys, gitleaks with self-test cases, placeholder rejection in asserts.

5. **Budget awareness**: The VM budget decisions (heavy ops on alma10 only, light ops on all legs) are pragmatic and well-documented.

### Concerns Across Plans

1. **Sequential chain length**: 18 waves, each waiting for CI, means the phase takes at least 18 CI cycles. If any plan fails, the chain stops. The plans are well-designed to minimize this risk, but the sequential nature is inherent to the dependency structure.

2. **`[ASSUMED]` items**: Several assumptions (A1-A14 in the RESEARCH) can only be proven on real EL10 VMs. The plans correctly identify these and design VM tests to prove them, but if an assumption fails, the executor must stop and adjust. The `## CHECKPOINT REACHED` protocol is the right approach.

3. **`pg_restore` flags**: The single biggest technical risk is the `pg_restore --clean --if-exists --no-owner -1` assumption (A8). If this fails on the Remnawave schema, the restore flow needs adjustment. A spike task before the main implementation would de-risk this.

4. **State file format**: The state file (`image-tags.yml` format 1) and archive format (format 1) are costly contracts (D-02, D-06). Future plans must maintain backward compatibility. The plans correctly identify this and document it.

### Suggestions for the Phase

1. **Add a spike task for `pg_restore`**: Before implementing the full restore flow (Plan 05-07), run a spike in the VM to verify the `pg_restore` flags work on the Remnawave 3.4.11 schema. This de-risks the highest-uncertainty item.

2. **Document the `remnawave-db.service` requirement**: The restore flow assumes the DB container is running during `pg_restore`. This should be explicitly documented in the restore playbook and the docs.

3. **Consider a `--check` mode for rollback**: A dry-run mode that shows what would be rolled back without actually doing it would improve operator confidence.

4. **Add ansible-core version to README**: The README should explicitly list the supported ansible-core versions (2.21 and 2.22) after Plan 05-15.

---

## Final Risk Summary

| Plan | Risk | Primary Concern |
|------|------|-----------------|
| 05-01 | LOW | CI matrix, well-scoped |
| 05-02 | LOW-MEDIUM | Webhook secret handling, multiple gates |
| 05-03 | MEDIUM | `pg_dump` auth assumption, archive format contract |
| 05-04 | LOW | Webhook sink, staleness check |
| 05-05 | LOW | Cert check, well-designed |
| 05-06 | LOW-MEDIUM | `expose_defaults` pattern, novel but validated |
| 05-07 | MEDIUM-HIGH | `pg_restore` flags assumption (A8) |
| 05-08 | MEDIUM | Inherits `pg_restore` risk |
| 05-09 | LOW-MEDIUM | Pin drift risk, acknowledged |
| 05-10 | LOW-MEDIUM | State file format contract |
| 05-11 | MEDIUM | Rollback logic complexity |
| 05-12 | MEDIUM | Key-session guard assumption (A1, A2) |
| 05-13 | LOW-MEDIUM | Multi-zone fail2ban limitation |
| 05-14 | LOW | dnf-automatic, well-scoped |
| 05-15 | LOW | Example inventory, well-scoped |
| 05-16 | LOW | Generator + drift gate |
| 05-17 | LOW | Docs only, link gate |
| 05-18 | LOW | Docs only, cross-links |

**Overall Phase Risk: MEDIUM** — The phase is well-designed with strong verification, but the `pg_restore` assumption and the key-session guard assumption are the primary technical risks that need VM proof. The sequential chain length is inherent to the dependency structure and mitigated by the thorough planning.

---

## Consensus Summary

Both reviewers read the repository and cited file:line evidence (OpenCode about 20 anchors, Qwen fewer); neither carries a discount marker. Both rate design quality high and overall execution risk MEDIUM / MEDIUM-HIGH. Neither raised a HIGH against a single plan except Qwen on 05-07 (pg_restore flags, A8), which the plan already carries as a flagged assumption with a fallback. OpenCode's one HIGH is cross-plan and about schedule (18-deep sequential chain); it is a deliberate, user-confirmed trade-off (push to main, cancel-in-progress CI).

Orchestrator source check (2026-12-01):
- CONFIRMED: `scripts/check_no_log.py:40` SECRET_FILE is `(\.env(\.j2)?|/secrets/.*)$` and does not match `{{ xvpn_backup_dir }}/.restore/...`, while 05-07-PLAN.md:57 claims the gate "covers /secrets/ and the staging path". Impact is limited (staging extraction is a `tar` command, the install target `xvpn_panel_secrets_file` is caught by SECRET_FILE_VAR), but the plan text overstates the gate.
- CONFIRMED: 05-13 defaults `xvpn_hardening_fail2ban_ignoreip` to `[]`, and no stand-vars change adds the Vagrant/libvirt host address.
- CONFIRMED: 05-03 describes the PGPASSWORD fallback only as a flagged assumption, not in the script template.
- CONFIRMED: 05-11 states the node-vm rollback cost (~12 min) but not the cumulative alma10 `vm` leg estimate.

### Agreed Strengths
- Refusals are proven non-destructive (sha256, InvocationID, marker, archive count unchanged); destructive operations carry confirm flags modelled on `xvpn_node_decommission_confirm`.
- Webhook URL secrecy: `curl -K` 0600 config, safe-alphabet message, check_no_log/gitleaks decoys proven load-bearing.
- `expose_defaults` + `public: true` keeps role-default precedence (inventory still wins); validated locally on 2.22.
- Deployed-vs-desired tag detection from rendered Quadlet files covers Phase 2-4 installs without a state file.
- Layered verification (container tier for rendering, enforcing VM for behaviour, local check-mode probes).

### Agreed Concerns
1. **pg_dump/pg_restore assumptions (05-03 A7, 05-07 A8)** — MEDIUM (Qwen HIGH on A8). Bake the PGPASSWORD-from-postgres.env fallback into the script template from the start; consider an early VM spike of `pg_restore --clean --if-exists --no-owner -1` against the 3.4.11 schema; state explicitly that `remnawave-db.service` stays running during restore.
2. **Sequential 18-wave chain and alma10 VM leg budget creep** — MEDIUM. Every plan touching `vm/ops/*` (05-03..05-11) should restate the cumulative alma10 leg estimate; 05-11 is the likely trigger for the 100-min checkpoint.
3. **SSH key-session guard assumptions (05-12 A1/A2)** — MEDIUM. Journal line format must be proven on every leg; Qwen suggests an explicit escape variable, OpenCode prefers keeping the guard strict.
4. **expose_defaults spec-less entry point (05-06)** — MEDIUM/LOW. Header comment naming the validation side effect; OpenCode suggests moving the "no spec entry" guard into `check.sh` so it outlives the phase.
5. **Pre-update dump failure UX (05-10)** — MEDIUM. Clear fail_msg when the DB container is stopped (start the Panel first / recovery path), check-mode behaviour of the state-file write stated explicitly.

### Single-reviewer concerns worth acting on (OpenCode, source-confirmed)
- 05-07: extend SECRET_FILE (or correct the plan's claim) for the `.restore` staging dir, with a decoy.
- 05-13: add the runner/libvirt host address to `xvpn_hardening_fail2ban_ignoreip` in vm/node-vm stand vars (CI self-ban risk, T-05-22).
- 05-09 / 05-17: document that image refs require an explicit registry host (breaking for inventories using `postgres:18.4` shorthand).
- 05-08: document the post-restore stand state handed to 05-10/05-11.
- 05-03: rotation test spacing of 1 s can collide on second-resolution filenames; use ≥2 s.
- 05-05: one bounded retry before "no TLS answer" after reboot.

### Divergent Views
- 05-12 escape hatch: Qwen wants `xvpn_hardening_ssh_assume_key_auth`; OpenCode wants the guard strict (only escape = disable the component). The plan currently follows OpenCode.
- Schedule: OpenCode rates the sequential chain HIGH and suggests parallel hardening plans; Qwen calls it inherent. Pushing directly to main with cancel-in-progress CI makes parallel waves unsafe, so the plan keeps them sequential (user decision).
- Rollback dry run: Qwen suggests a `--check` preview; OpenCode does not raise it.
