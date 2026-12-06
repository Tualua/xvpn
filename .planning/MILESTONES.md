# Milestones

## v1.0 MVP (Shipped: 2026-12-06)

**Delivered:** Публичная Ansible-коллекция `xvpn.remnawave`: из inventory одной командой поднимаются Remnawave Panel за Traefik с защищённым входом и ноды с VLESS Reality self-steal, авто-регистрацией через Panel API и доверенным доступом в LAN, на Rocky/Alma/Oracle Linux 10 с SELinux enforcing и rootless Podman + Quadlet.

**Phases completed:** 5 phases, 62 plans (phases 1-5)
**Requirements:** 54/54 v1 requirements satisfied (audit `milestones/v1.0-MILESTONE-AUDIT.md`, status `tech_debt`, no blockers)
**Timeline:** 2026-11-23 → 2026-12-06 (14 days), 627 commits, git range `4f70ba7..2e249b2`
**Size:** 513 files changed, +72.7k lines; ~31.5k lines of YAML/Jinja/Python/shell outside `.planning/`
**Closeout type:** `override_closeout`

**Key accomplishments:**
- Reusable rootless edge role: Traefik v3.7.20 (file provider, ACME HTTP-01, path-free JSON access log) plus a loopback decoy nginx, a drop-in route interface and a HEAD-bound CI wait helper, proven in the container tier.
- One-command `playbooks/panel.yml` (preflight, common, podman_rootless, edge, panel) with the Panel-domain decoy and unlogged HTTP-redirect routers, run by the container tier, plus the mutation-tested QA-05 `check_acme_ca` guard.
- The enforcing-SELinux VM tier now converges `playbooks/panel.yml` with Pebble as the ACME CA and proves HTTPS on the Panel domain, strict SNI, :80 behaviour, the real client IP in the Traefik log, `acme.json` 0600, idempotence, reboot and zero AVC, in CI on alma10 and rocky10.
- Postgres 18.4, Valkey 9 and Remnawave backend 3.4.11 run as rootless rw-panel Quadlet units on the user-defined network `remnawave`, with the backend on 127.0.0.1:3000 only and secrets fed through 0600 env files; proven healthy in the enforcing Alma and Rocky VMs, idempotent and unchanged across reboot.
- Pinned gitleaks 8.30.1 scans every tracked file on every check.sh run and every push, with a sixteen-case executed self-test proving planted secrets still fail the gate.
- Subscription page 8.0.1 on its own domain over HTTPS, authenticated to the Panel with the bootstrap token, proven by an authenticated lookup of a probe user and by a wrong-token control that fails with HTTP 502.
- Every node now collects its own addresses (all interface IPv4, on-link IPv6 subnets capped at /64, xvpn_public_ip, loopback) with a stdlib filter and blocks them first in its Xray profile; the pinned Xray proves a non-private own address is blocked.
- The own block is now enforced by the module on the real Panel for every node and proven with a real Vision client on the enforcing VM stand (no test override), and every invalid LAN input fails before any change with the variable name.
- On the SELinux-enforcing node VM a real Reality Vision client reaches a LAN host (a network namespace behind the node) by IP and by name through the single 443 inbound, and every leak path (node itself, loopback, undeclared private, link-local, ULA, names resolving to them, a no-LAN node) is proven closed, with the stored-profile shape asserted on the real Panel in both states.
- Failure hooks from system and rw-panel user scope are proven to reach an HTTP receiver on the enforcing Panel VM with the URL absent from journal and ps, and an hourly system timer raises the same hook when the newest backup is older than 50 hours.
- One shared validator refuses floating, untagged and registry-less image refs in the panel, edge and node roles before anything is rendered, and the two floating defaults are pinned to exact tags with unchanged digests.
- Changing one pinned backend/Postgres/Valkey/subscription ref now dumps the Panel database first (even on a host with no backup directory or script), then records previous/current/predump in a root-only state file; edge and node record their refs without a dump; a Postgres major change is refused before anything changes.
- One confirmed `playbooks/rollback.yml` returns exactly the components an update changed (backend alone, backend and Traefik, or the node) to their previous pinned refs, restores the pre-update archive on the Panel without a second dump, and refuses without the flag or when nothing is left to roll back.
- Role hardening writes /etc/ssh/sshd_config.d/00-xvpn-hardening.conf through the LSR sshd role (keys only, PermitRootLogin prohibit-password, MaxAuthTries 3, LoginGraceTime 30) only after the sshd journal proves the current session logged in with a public key.
- Security-only dnf-automatic (apply yes, reboot never) with an OnFailure hook and a daily pending-reboot check, plus container proof that every hardening toggle off creates nothing.

### Verification Override

Known verification overrides: 0 newly acknowledged, 0 carried forward (open-artifact audit was clear).

All five phase VERIFICATION.md reports are `status: passed`, but GSD marks them `stale`: covered source files (CI workflows, `galaxy.yml`, role defaults, quick tasks 261205-7yk, 261206-fbp, 261206-klq) changed after the verifier ran. The verifier was not re-run; the user accepted the close on this evidence instead:

- Milestone audit of 2026-12-06 (after the last source changes except quick 261206-klq, which it records as resolved): 54/54 requirements, 5/5 phases, 19/20 integration, 6/6 flows.
- Real-server deployment of the final commit `2e249b2` (user-supplied, 2026-12-06), every run idempotent:
  - Panel host: `ok=728 changed=0 unreachable=0 failed=0 skipped=460`
  - Node host, run 1: `ok=458 changed=0 unreachable=0 failed=0 skipped=241`
  - Node host, run 2: `ok=443 changed=0 unreachable=0 failed=0 skipped=256`

### Known Gaps

No unchecked requirements. Tech debt accepted at close (details in the audit):

- 999.1 (backlog): WR-05, rollback state `previous`/`predump` overwritten on retry of a partially failed multi-image update.
- 999.2 (backlog): Phase 5 UAT test 1, real LE certificate plus `xvpn-cert-check` alert to a real webhook.
- API-02: node defaults hard-code the Panel API token path; overriding the Panel home root/user also requires overriding `xvpn_node_panel_api_token_file`.
- Open info review findings: Phase 2 IN-01, IN-02, IN-04 (IN-03 deferred); Phase 3 IN-01..IN-03; Phase 5 IN-04 deferred, WR-02 accepted.
- Production LE chain verified by human only (CI uses Pebble by design).
- node-vm oracle10: two one-off failures with unknown cause; failure diagnostics added (quick 261206-fbp).
- `molecule-vm` not yet a required check on `main`.
- DOC-02: `examples/inventory` is not run verbatim in CI (node-vm overrides domains and ACME CA).

---
