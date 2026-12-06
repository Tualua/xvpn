---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
plan: 09
subsystem: infra
tags: [podman, quadlet, image-pinning, ansible, molecule]

requires:
  - phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
    provides: update/restore ops of plan 05-08
provides:
  - shared image ref validator (podman_rootless image_ref_validate) used by panel, edge and node
  - valkey and decoy defaults pinned to exact patch tags
  - refusal matrix in the container and node scenarios
affects: [05-10 update flow, 05-17 docs upgrade notes]

actuals:
  tokens: 9000
  tasks: 2
  commits: 4
plan_head_before: a81972c846dada4f4dc40ed388c9ede71b423eff
plan_head_after: 69fab96

tech-stack:
  added: []
  patterns:
    - "One shared validator task file called through include_role tasks_from, input list of {name, ref}"
    - "Negative cases read the refusal from the whole failed result (to_json) when the failing task is a loop"

key-files:
  created:
    - roles/podman_rootless/tasks/image_ref_validate.yml
  modified:
    - roles/podman_rootless/meta/argument_specs.yml
    - roles/panel/tasks/main.yml
    - roles/panel/defaults/main.yml
    - roles/panel/meta/argument_specs.yml
    - roles/edge/tasks/main.yml
    - roles/edge/defaults/main.yml
    - roles/edge/meta/argument_specs.yml
    - roles/node/tasks/present.yml
    - extensions/molecule/shared/templates/xvpn-fixture.container.j2
    - extensions/molecule/container/verify.yml
    - extensions/molecule/node/verify.yml

key-decisions:
  - "Floating-word check is applied to the tag only; repository path is never matched"
  - "Digest-only refs are accepted except for postgres (its major is read from the tag)"
  - "valkey 9.2.1-alpine and nginx-unprivileged 1.31.7-alpine replace the floating tags"

requirements-completed: [OPS-03]

duration: 4h
completed: 2026-12-02
status: complete
---

# Phase 5 Plan 09: Image ref guard Summary

**One shared validator refuses floating, untagged and registry-less image refs in the panel, edge and node roles before anything is rendered, and the two floating defaults are pinned to exact tags with unchanged digests.**

## Accomplishments
- `image_ref_validate.yml`: registry host first, tag starting with v?MAJOR.MINOR or an `@sha256` digest; latest/dev/main/master/edge/nightly/rolling/stable refused in the tag only; the fail message carries the rewrite example (`docker.io/library/postgres:18.4`).
- Called from panel (4 refs), edge (2, replacing the two partial `:latest$` checks) and node (1).
- Pins: `docker.io/valkey/valkey:9.2.1-alpine`, `docker.io/nginxinc/nginx-unprivileged:1.31.7-alpine` (defaults, argument_specs defaults, fixture).
- Container scenario negatives `image-ref-latest`, `-untagged`, `-no-registry`, `-floating-word`, `-edge-no-registry` with Panel and edge unit sha256 unchanged, positive `image-ref-word-in-repo-accepted`; node scenario negative `node-image-floating-word` with `remnanode.container` sha256 unchanged.

## Pin evidence (Docker Hub tag API, queried 2026-12-02T15:13:41Z)
- `valkey/valkey:9.2.1-alpine`: digest `sha256:3ad5a213cb1bc2fd4a113c89b6248a88655a6bf1dda69519d04e03cd3e3d2742`, last_updated `2026-11-26T11:24:11Z`.
- `nginxinc/nginx-unprivileged:1.31.7-alpine`: digest `sha256:b5047b9b76845eac124358373c6852377c52e4b05834a47647e955dd91cb8f1e`, last_updated `2026-10-19T04:45:31Z`.
Both match the digests recorded at planning time (no pin drift).

## Task Commits
1. **Task 1: tracer, validator in the Panel role** - `7bf1103` (feat)
2. **Task 2: edge and node wiring, pins, matrix** - `360b8f2` (feat)
3. Fixes to the node negative case - `17a4f8d`, `69fab96` (fix)

## Deviations from Plan

**1. [Rule 1 - Bug] Tracer CI run on molecule-container failed on the shipped valkey default**
- **Found during:** Task 1 verification
- **Issue:** the validator (correctly) refused the still-floating `valkey:9-alpine` default; the plan puts the pins in Task 2.
- **Fix:** Task 2 pins landed next; the validator itself was right. lint was green on the tracer commit.

**2. [Rule 1 - Bug] Node negative recorded no rejection**
- **Issue:** the validator fails inside a loop, so `ansible_failed_result.msg` does not hold the message; the `when` skipped the record (two rounds: the first sed hit a wrong line).
- **Fix:** match against `ansible_failed_result | to_json` in the floating-word case only.
- **Committed in:** `17a4f8d`, `69fab96`

**3. [Rule 1 - Bug] yamllint line length** in the expected list of the container verify, fixed before commit.

**Total deviations:** 3 auto-fixed, no scope change.

## Issues Encountered
Two VM dispatches on earlier HEADs were cancelled and re-dispatched on the final HEAD `69fab96`.

## Known Stubs
None.

## Next Phase Readiness
Plan 05-10 can rely on exact tags everywhere. Plan 05-17 must document the registry-host rule (Docker Hub shorthand now refused) in the update guide and README upgrade notes.

---
*Phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii*
*Completed: 2026-12-02*
