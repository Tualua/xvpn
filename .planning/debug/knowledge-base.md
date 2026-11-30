# GSD Debug Knowledge Base

Resolved debug sessions. Used by `gsd-debugger` to surface known-pattern hypotheses at the start of new investigations.

---

## flaky-panel-secrets-ci — set_fact + until never re-draws random passwords, rare CI failures
- **Date:** 2026-11-27
- **Error patterns:** draw passwords, attempts 50, exhausted retries, FAILED - RETRYING, flaky, intermittent, negative case not recorded, xvpn_negative_rejected, panel-divergent-secret, lookup password, until, set_fact
- **Root cause(s):** roles/panel/tasks/secrets.yml drew passwords with set_fact + loop + until/retries; set_fact templates its arguments once per item, so every retry re-checked the first draw. A first draw missing a character class (~0.8% per role run) exhausted all retries; in the container verify this pre-empted the D-10 assert, so the rescue of panel-divergent-secret (keyed on 'app_secret' + 'rotation') correctly did not record it
- **Fix:** rejection sampling inside one template (Jinja loop over up to 64 fresh lookup('password') candidates, first with lower+upper+digit wins), failed_when on the class regex instead of until/retries
- **Files changed:** roles/panel/tasks/secrets.yml, scripts/check_until_set_fact.py, scripts/check.sh
- **Why not caught:** no gate existed for this class; review accepted until/retries as a re-draw loop, and the ~0.8% per-run failure rate is below what single CI runs expose
- **Recurrence guard:** scripts/check_until_set_fact.py (run by scripts/check.sh) fails on any role task combining set_fact with until; KB pattern: "retries exhaust in well under a second" means the retried value is frozen
---


## node-profile-apply-not-awaited — node role returned before the node applied a changed profile, LAN stayed reachable
- **Date:** 2026-11-30
- **Error patterns:** client-private-lan-off, client-private-lan-name-off, xvpn-lan-host-ok, private destination answered through the public inbound, LAN off, stale profile, isConnected, wait_connected, intermittent, oracle10, molecule-node-vm
- **Root cause(s):** remnawave_node treated isConnected as proof that the node runs the current profile; Panel 3.4.11 applies profile/node changes through async start jobs and never resets isConnected, and a start job that read the pre-change profile can finish last (the later job rejected by the node as 'Request already in progress'), so the role returned while the node kept the old config indefinitely
- **Fix:** remnawave_node wait_applied: wait for in-flight start jobs to settle, record lastStatusChange, POST /api/nodes/{uuid}/actions/restart {forceRestart:false}, wait until lastStatusChange moves with isConnecting=false and isConnected=true (re-request on rejection, fail with diagnostics on timeout); the role enables it only when the profile changed
- **Files changed:** plugins/modules/remnawave_node.py, roles/node/tasks/register.yml, roles/node/meta/argument_specs.yml, tests/unit/fake_panel.py, tests/unit/test_node.py, extensions/molecule/node-vm/verify.yml
- **Why not caught:** the fake Panel applied changes synchronously, and a single green VM run hid a race that fails about 1 in 6 platform runs; isConnected looked like a sufficient readiness signal
- **Recurrence guard:** unit tests for stale isConnected, in-flight jobs and rejected starts against a fake Panel that models 3.4.11 async start jobs; KB pattern: "Panel accepted the change but clients still see the old routing" means the apply was not awaited
---
