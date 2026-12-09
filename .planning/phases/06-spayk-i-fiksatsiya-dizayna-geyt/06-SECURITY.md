---
phase: "06"
slug: "spayk-i-fiksatsiya-dizayna-geyt"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-09"
---

# Phase 06 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.
> Scope: test-stand only (Molecule scenario `spike-v11`, shared helpers, workflow `molecule-spike-v11.yml`, committed evidence). No product role changed in this phase.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| workflow_dispatch inputs → runner shell | inputs typed by whoever can dispatch the workflow | version strings, part list, counts (untrusted) |
| Panel VM helper → Panel API (127.0.0.1:3000) | bootstrap API token, admin JWT, sync token | credentials (high) |
| VM files → public CI artifact / git evidence | results leave the ephemeral VMs and become public history | allowlisted measurements (must carry no secrets) |
| spike DNS stub → node Xray resolver | attacker-controlled DNS answers (rebinding) | DNS answers (untrusted) |
| client Xray → node Xray → LAN netns | the access-control boundary under test | client traffic |
| Panel → node (profile apply, user removal) | control path whose cost and semantics are measured | profile incl. Reality private key (medium) |
| spike drop-in → remnanode container | NET_ADMIN added only on the ephemeral VM | capability |
| admin JWT / sync token → Panel API | privilege of the future sync identity | token scopes |
| python-ldap → Samba DC over LDAPS | CA validation boundary inherited by Phase 8 | bind credentials (medium) |
| fixture container → VM kernel | Samba fixture runtime privileges | — |
| spike evidence → requirements of Phases 7–9 | a misread verdict becomes a false security requirement | design decisions |
| 1000 user credentials on the Panel VM | vlessUuids of load users in a client config | credentials (medium) |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-06-01 | Tampering | workflow inputs in `run:` | high | mitigate | inputs only via `env:` (`molecule-spike-v11.yml:58-63`), per-input regex validation step | closed |
| T-06-02 | Information Disclosure | results artifact, evidence/ | high | mitigate | `allowlist()` in `xvpn_spike_panel.py:45`; user files in `private/` never fetched; evidence grep `vlessUuid\|accessToken\|Bearer \|adminpass` = 0; residual VM addresses/spike ids accepted in plan | closed |
| T-06-03 | Information Disclosure | helper process arguments | medium | mitigate | `--token-file` (0600), `no_log: true` on token tasks | closed |
| T-06-04 | Elevation of Privilege | helper → non-loopback URL | low | mitigate | `is_loopback` guard (`xvpn_spike_panel.py:36`) | closed |
| T-06-29 | Repudiation | cross-series comparison run | medium | mitigate | `stand.panel_version_check` in every part JSON; authoritative run 48234518360 has `true` everywhere | closed |
| T-06-SC-01 | Tampering | package installs | high | mitigate | no registry packages; pinned action SHAs; Xray zip sha256 verified | closed |
| T-06-19 | Information Disclosure | admin password / JWT in helper args | medium | mitigate | `--password-file`, `--out` 0600, `no_log` | closed |
| T-06-20 | Information Disclosure | helper output files | high | mitigate | `allowlist()` unit-tested; evidence/02-c1 grep = 0 | closed |
| T-06-33 | Elevation of Privilege | numeric id reused for re-created username | high | mitigate | `recreated_username_new_id` hard-asserted, `true` (06-02-SUMMARY) | closed |
| T-06-SC-02 | Tampering | package installs | high | mitigate | stdlib-only helpers | closed |
| T-06-21 | Elevation of Privilege | rule order of assembled profile | high | mitigate | fixed order in `build_profile.yml`; live `rule_order_live` assert | closed |
| T-06-22 | Repudiation | permutation on identical order | medium | mitigate | shuffle rotation guard; `permutation_order_differs` recorded | closed |
| T-06-25 | Information Disclosure | profile holds Reality private key | medium | mitigate | 11× `no_log: true` in `build_profile.yml`; output 0600 in `private/` | closed |
| T-06-SC-03 | Tampering | package installs | high | mitigate | none installed | closed |
| T-06-05 | Elevation of Privilege | per-squad DIRECT under DNS rebinding | critical | mitigate | rebind-* and ip-own-node hard asserts; cache-on leg with `cacheon_profile_matches_shipped` | closed |
| T-06-06 | Elevation of Privilege | empty user list fails open | high | mitigate | sentinel squad (`xvpn:noone`) + `empty-user:lan-a` mutation control | closed |
| T-06-07 | Repudiation | false-green matrix | medium | mitigate | access-log outbound per positive; mutation control; polarity as data + jq gate | closed |
| T-06-32 | Repudiation | negative cell classification | high | mitigate | verdict only on observed block line; dial-block probe hard assert; rc never classified | closed |
| T-06-SC-04 | Tampering | package installs | high | mitigate | none installed | closed |
| T-06-09 | Denial of Service | Xray restart on user-list change | medium | accept | measured and decided (restart cost, 1000-user ceiling in PROJECT.md Key Decisions) | closed |
| T-06-26 | Information Disclosure | remnanode log read | low | mitigate | only two fixed line matches + timestamps recorded | closed |
| T-06-SC-05 | Tampering | package installs | high | mitigate | none installed | closed |
| T-06-08 | Elevation of Privilege | NET_ADMIN drop-in leaking into product | high | mitigate | drop-in only in `secondary.yml`, removed in `always`; `roles/` has 0 `AddCapability`/`cap-add` | closed |
| T-06-10 | Elevation of Privilege | disabled user keeps a live session | high | transfer | measured in both variants; user decision `accept-new-connections-refused` (06-FINDINGS, ADS-04 reworded, ADOP-07) | closed |
| T-06-SC-06 | Tampering | package installs | high | mitigate | none installed | closed |
| T-06-11 | Elevation of Privilege | sync token scope set | high | mitigate | expected set asserted vs live catalog; 403 negatives on /api/nodes, /api/tokens; `c10_token_decision: none` | closed |
| T-06-13 | Information Disclosure | admin JWT, password, sync token | high | mitigate | only in `/var/lib/xvpn-spike/private` (0600), `no_log`; evidence/07-c10 grep = 0 | closed |
| T-06-SC-07 | Tampering | package installs | high | mitigate | none installed | closed |
| T-06-12 | Spoofing | LDAPS server identity | high | mitigate | `OPT_X_TLS_DEMAND` (`xvpn_spike_ldap.py:112`); `ldaps_foreign_ca_refused: true` | closed |
| T-06-14 | Elevation of Privilege | Samba fixture runtime privileges | medium | mitigate → accepted | rootless failed (smbd panic); root podman chosen by user at checkpoint, no cap-add/privileged/label-disable, SELinux enforcing; `roles/` untouched — see AR-06-01 | closed |
| T-06-24 | Information Disclosure | Samba admin password | medium | mitigate | generated into `private/` 0600, `no_log`, read-only mount; `ps`/state notes masked with `replace(..., '***')` (`samba.yml:311-321`, review WR-03 fix 123e2ba) | closed |
| T-06-30 | Tampering | apt source of fixture image | medium | mitigate | `snapshot.debian.org` at fixed timestamp, signed-by `debian-archive-keyring` (`shared/samba-ad/Containerfile`); version pin recorded in samba.json | closed |
| T-06-SC-08 | Tampering | apt and dnf installs | high | mitigate | distro packages only, pinned samba via dated snapshot, python3-ldap from AppStream | closed |
| T-06-15 | Information Disclosure | evidence/09-full committed to git | high | mitigate | allowlisted JSON; grep gate = 0; gitleaks in `lint.yml` scans `.planning/` | closed |
| T-06-16 | Repudiation | FINDINGS claims without evidence | medium | mitigate | every verdict cites run URL + existing evidence path (dangling-path gate) | closed |
| T-06-SC-09 | Tampering | package installs | high | mitigate | none installed | closed |
| T-06-17 | Elevation of Privilege | ADS-04 wording vs disable behaviour | high | mitigate | fail-closed stop predicate fired `disable-live-session`; user decision recorded in FINDINGS and STATE | closed |
| T-06-18 | Tampering | silent pin bump / capability added | medium | mitigate | D-09 respected: no pin change, no capability in `roles/` | closed |
| T-06-SC-10 | Tampering | package installs | high | mitigate | none installed | closed |
| T-06-23 | Information Disclosure | load users' vlessUuids | medium | mitigate | client config and users file 0600 on VM; evidence/11-c7load grep = 0 | closed |
| T-06-27 | Repudiation | false-green load result | medium | mitigate | `load_1000_created_all` hard assert; `create-users` now exits 1 on partial create unless `--allow-partial` (review WR-01 fix d7f7d7a) | closed |
| T-06-31 | Information Disclosure | D-13 body-limit probe | medium | mitigate | probe records limit expression and env names only, never values | closed |
| T-06-28 | Denial of Service | Panel throttling during 1k create | low | accept | bounded retry with backoff; counters recorded | closed |
| T-06-SC-11 | Tampering | package installs | high | mitigate | none installed | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-06-01 | T-06-14 | Samba AD fixture runs under root podman on the ephemeral Panel VM (rootless provisioning panicked, run 48154988754). No `--cap-add`, no `--privileged`, no `SecurityLabelDisable`, SELinux enforcing; test-only, `roles/` and product units unaffected. Fixture password is throwaway. | user (checkpoint `samba-root-podman`, re-confirmed `accept-elevated-fixture`) | 2026-12-09 |
| AR-06-02 | T-06-09 | Xray restarts on every user-list change; cost measured, 1000-user ceiling recorded as a design decision. | user (06-10 design lock) | 2026-12-09 |
| AR-06-03 | T-06-10 | Panel disable does not tear an open VPN stream; new connections are refused. ADS-04 reworded to "cannot reconnect", limitation documented in ADOP-07. | user (`accept-new-conn-refused`) | 2026-12-09 |
| AR-06-04 | T-06-28 | Panel throttling during bulk create handled by bounded retry; persistent refusal fails the part. | plan 06-11 | 2026-12-09 |
| AR-06-05 | T-06-02 | Filtered access-log extracts keep ephemeral VM addresses and throwaway spike user ids (DSGN-01 evidence); no credentials. | plan 06-01 | 2026-12-09 |

*Accepted risks do not resurface in future audit runs.*

---

## Open Review Items (non-threat, tracked in 06-REVIEW-DISPOSITION.md)

- WR-02 (profile restore status not asserted) and WR-05 (log offset vs s6-log rotation) affect evidence reliability, not a security boundary; deferred to a plan with a VM run.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-09 | 46 | 46 | 0 | /gsd:secure-phase (L1 grep, orchestrator) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-09
