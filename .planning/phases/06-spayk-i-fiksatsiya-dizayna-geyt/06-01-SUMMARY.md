---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
plan: 01
subsystem: testing
tags: [molecule, vagrant-libvirt, github-actions, xray, remnawave, spike]
status: complete

requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: v1.0 collection, node-vm two-VM stand, shared test helpers
provides:
  - manual-only molecule-spike-v11 workflow and spike-v11 Molecule scenario (two AlmaLinux 10 VMs, SELinux enforcing)
  - part dispatcher that always writes per-part JSON (record first, assert last)
  - tracer subset of the Panel API helper and the Xray access-log parser
  - c1 evidence: the Xray client email is the numeric Panel user id
affects: [06-02, 06-03, 06-04, 06-05, 06-06, 06-07, 06-08, 06-09, 06-10, 06-11]

actuals:
  tokens: 13400
  tasks: 2
  commits: 3
plan_head_before: 4e737afff86eb446f9e653314c0d3839cfeee87e
plan_head_after: 9218071a77ae804766056f18d3e9e82994e9d088

tech-stack:
  added: []
  patterns:
    - "part contract: set_fact into xvpn_spike_result.asserts/measurements first, ansible.builtin.assert last"
    - "spike-owned copy of the node plays with play-level module_defaults, guarded by a drift check against playbooks/node.yml"
    - "one client Xray with N SOCKS inbounds / N VLESS outbounds, config JSON rendered by a Jinja loop"

key-files:
  created:
    - .github/workflows/molecule-spike-v11.yml
    - extensions/molecule/spike-v11/molecule.yml
    - extensions/molecule/spike-v11/prepare.yml
    - extensions/molecule/spike-v11/converge.yml
    - extensions/molecule/spike-v11/vars/spike.yml
    - extensions/molecule/spike-v11/verify.yml
    - extensions/molecule/spike-v11/collect.yml
    - extensions/molecule/spike-v11/tasks/part.yml
    - extensions/molecule/spike-v11/tasks/client.yml
    - extensions/molecule/spike-v11/tasks/c1.yml
    - extensions/molecule/shared/files/xvpn_spike_panel.py
    - extensions/molecule/shared/files/xvpn_spike_accesslog.py
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/01-c1/run.json
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/01-c1/panel/c1.json
    - .planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/01-c1/panel/c1-access.log
  modified: []

key-decisions:
  - "D-07 branch: email = id (the assumption holds); no fallback and no stop-point; plans 04-06 build user lists from the numeric id"
  - "Idempotence and side_effect stages are left out of the spike test_sequence on purpose (a second converge would restore the v1.0 profile mid-measurement)"
  - "SOCKS-port wait in client.yml is one ss listener check for any number of roles (plan allowed wait_for for small lists)"

patterns-established:
  - "c1.json contract: asserts.email_is_id, measurements.access_lines_matched, measurements.email_key (only with >= 1 matched line)"
  - "Results leave a VM only from the top level of /var/lib/xvpn-spike; private/ (user files with vless uuids) never does"

requirements-completed: [DSGN-01]

coverage:
  - id: D1
    description: "workflow_dispatch-only spike workflow plus spike-v11 scenario converging the v1.0 collection and running parts, results artifact uploaded always"
    requirement: DSGN-01
    verification:
      - kind: integration
        ref: "gh run 48098210071 (molecule-spike-v11, parts=c1): conclusion success, artifact spike-v11-results-48098210071-1"
        status: pass
  - id: D2
    description: "c1 part records the client email key of a fresh Panel user from the node access log before its hard assert"
    requirement: DSGN-01
    verification:
      - kind: integration
        ref: "evidence/01-c1/panel/c1.json: status passed, email_key id, access_lines_matched 1"
        status: pass
---

# Phase 6 Plan 01: Spike scenario and c1 tracer Summary

**Manual-only `spike-v11` Molecule scenario on the two-VM node-vm stand with a part dispatcher, and the first live result: Xray logs the numeric Panel user id as the client `email` (c1 green on the first dispatch).**

## Performance

- **Tasks:** 2 (Task 1 auto, Task 2 tracer)
- **Commits:** 3 (2 feature commits, 1 evidence commit)
- **Live run:** https://github.com/Tualua/xvpn/actions/runs/48098210071 (workflow `molecule-spike-v11`, `parts=c1`, backend 3.4.11, node 3.4.6, head 607f656): green on the first try; the Molecule step took about 9 minutes, the job about 26 minutes (11 minutes of it are the runner-side libvirt/Vagrant install).

## Accomplishments

- `.github/workflows/molecule-spike-v11.yml`: `workflow_dispatch` only (D-02), per-input validation through `env:`, version inputs defaulting to 3.4.11 / 3.4.6 (D-06), results artifact uploaded with `if: always()`, VMs destroyed with `if: always()`.
- Scenario `extensions/molecule/spike-v11/`: node-vm prepare imported unchanged, v1.0 Panel playbook imported unchanged, a drift-checked copy of the two node plays that adds play-level `module_defaults` for `panel_version_check` (five module FQCN keys, false only for a backend outside series 3.4), part dispatcher with c1 always first, harness checks (c1 present when later parts need it, `tasks/{part}.yml` exists), JSON per part written in `always`.
- c1 result: `email_key = id`, `access_lines_matched = 1`, `email_is_id = true`, `email_is_not_username = true`; the access line shows `[vless-reality-node >> DIRECT] email: 2` for the freshly created user. The DSGN-01 assumption holds, so D-07 needs neither the username fallback nor the stop-point.
- Helpers: `xvpn_spike_panel.py` (loopback-only, token from a file, `call` and `create-users`) and `xvpn_spike_accesslog.py` (TAI64N-aware `parse_line`). RESEARCH assumption A3 (s6-log format, `tail` in the node image) is confirmed by the live run: the line carried no TAI64N prefix and `podman exec remnanode tail` worked.

## c1 branch

email_key is `id`: no decision was needed, so no `c1_decision` line is written (plan 10 reads it only for the `other` branch).

## Deviations from Plan

### Auto-fixed Issues

None - plan executed as written. Small implementation choices inside the plan's freedom: the client config JSON is rendered by a Jinja loop inside `copy: content:` (robust against Ansible's template-result typing), and the SOCKS-port wait is a single `ss` listener check.

### Out-of-scope discoveries (not fixed, logged)

- The `lint` workflow of the pushed head is red: the gitleaks step flags `.planning/research/FEATURES.md:11` (already red on main before this plan, run on 1c20670) and `.planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-PATTERNS.md:323` (a planning-document example with `xvpn_notify_webhook_url`). ansible-lint, yamllint, argument specs, examples and the 217 unit tests of the same job passed. Both files are outside this plan; see `deferred-items.md`.

## Known Stubs

None.

## Threat Flags

None. No new endpoints or trust boundaries beyond the plan's threat model; the committed evidence contains no tokens, vlessUuid or subscription identifiers (grep count 0). The access-log extract keeps the ephemeral VM address and the numeric id of a throwaway spike user (accepted residual, T-06-02).

## Self-Check: PASSED

- Files: workflow, 9 scenario files and 2 helpers FOUND; evidence `run.json`, `panel/c1.json`, `panel/c1-access.log` FOUND.
- Commits: 464c686, 607f656, 9218071 are ancestors of HEAD.
- Verify: ansible-lint production profile passes on all spike files; node-play drift check prints ok; the c1 jq gate passes (id branch: passed part on a green run); `git diff acfe378 HEAD` over roles/, plugins/, playbooks/, extensions/molecule/node-vm, extensions/molecule/vm is empty.
