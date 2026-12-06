# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v1.0 — MVP

**Shipped:** 2026-12-06
**Phases:** 5 | **Plans:** 62 | **Sessions:** not tracked

### What Was Built
- Rootless foundation: preflight, dedicated users with linger/subuid, ports 80/443 via sysctl, Quadlet units that survive reboot with SELinux enforcing and zero AVC.
- Panel role: backend 3.4.11 + Postgres 18.4 + Valkey 9 behind Traefik v3.7.20 with Let's Encrypt (HTTP-01), cookie/secret-path admin gate, subscription page on its own domain.
- Node role: remnanode 3.4.6 with Reality self-steal to Traefik on 127.0.0.1:8443, decoy site, auto-registration through own `remnawave_*` Panel API modules.
- Trusted LAN access on the single 443 inbound, with own-address and private-range blocking proven by e2e negatives.
- Operations and hardening: backups/restore, pinned-tag updates with pre-update dump and rollback, failure and certificate alerts, SSH/fail2ban/dnf-automatic; docs in EN and RU.

### What Worked
- Building the test bed first (Phase 1: container tier + enforcing-SELinux VM tier) let every later phase prove its claims in CI, not by assertion.
- Pebble as the ACME CA in CI gave real HTTP-01 flows without touching Let's Encrypt rate limits.
- Own Panel API modules with a stdlib fake Panel kept the API contract testable offline and caught version drift early.
- Spikes before commitments (self-steal on Traefik, LAN DNS shape B) settled the risky design questions before planning.
- Executed negative cases (guards, gitleaks self-test, LAN leak matrix) turned security claims into regressions that fail CI.

### What Was Inefficient
- Long CI waits dominated plan duration (VM tiers routinely 2-5 h per plan in Phases 3-5).
- Late source changes (CI, defaults, quick tasks) made all phase verifications `stale`, so the milestone closed as an override instead of a verified close.
- Review findings arrived in waves after each phase and spilled into many quick tasks (21 by close).
- One-off node-vm oracle10 failures stayed unexplained; diagnostics were added only at the end (quick 261206-fbp).
- SUMMARY frontmatter `requirements-completed` drifted from the VERIFICATION evidence and had to be reconciled manually in the audit.

### Patterns Established
- Every user input is validated before any host change, and every failure message starts with the variable name.
- Secrets live in 0600 env files on the owning host; `no_log` plus a static gate (`check_no_log`) and gitleaks on every push.
- Image refs are always exact pinned tags; a shared validator refuses floating or registry-less refs.
- Generate-once secrets with divergence/lost/placeholder guards.
- Verify helpers shared across Molecule scenarios under `extensions/molecule/shared`.

### Key Lessons
1. Re-run the verifier (or plan a final "freeze + verify" step) after the last source change, so the milestone can close as verified.
2. Add CI failure diagnostics (journal, sockets, firewall, AVC) to VM tiers from the start, not after flaky failures.
3. Keep SUMMARY frontmatter requirement lists in sync with VERIFICATION, or generate them, to avoid audit reconciliation.
4. A real deploy to production hosts with `changed=0` is strong close-out evidence; make it a planned gate, not an afterthought.

### Cost Observations
- Model mix: not tracked
- Sessions: not tracked
- Notable: CI wall-clock time, not model time, was the main cost driver; 627 commits in 14 days.

---

## Cross-Milestone Trends

### Process Evolution

| Milestone | Sessions | Phases | Key Change |
|-----------|----------|--------|------------|
| v1.0 | not tracked | 5 | Test bed first; coarse vertical phases; spikes before risky designs |

### Cumulative Quality

| Milestone | Tests | Coverage | Zero-Dep Additions |
|-----------|-------|----------|-------------------|
| v1.0 | Molecule container/VM/node-VM tiers on Alma/Rocky/Oracle 10, module unit tests, gitleaks self-test | not measured | own `remnawave_*` modules (stdlib only) |

### Top Lessons (Verified Across Milestones)

1. (Needs a second milestone to cross-validate.)
