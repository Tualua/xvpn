---
phase: "03"
slug: "noda-s-reality-self-steal-i-avto-registratsiey"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-11-29"
---

# Phase 03 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Internet -> node :443 (Xray Reality) | clients and active probers; non-Reality TLS falls through to the decoy | SNI, TLS ClientHello, VLESS traffic |
| Internet -> node :80 (Traefik) | ACME HTTP-01 and scanners | HTTP requests, Host header |
| Xray -> Traefik 127.0.0.1:8443 | loopback-only self-steal target, never opened in firewalld | TLS to the node's own domain |
| Panel host -> node :2222 | node API, reachable from Panel source IPs only (rich rule) | SECRET_KEY-authenticated node API |
| Ansible on Panel host -> backend 127.0.0.1:3000 | collection modules run via delegate_to; token never leaves the Panel host | API token, Reality keys, SECRET_KEY (secret) |
| Node host filesystem | node.env / runtime.env 0600 rw-node | SECRET_KEY (secret) |
| Client -> node egress | public clients must not reach node loopback/LAN | destination addresses |
| Inventory -> templates / rules | domain, brand, Panel sources, profile override are operator input | strings rendered into Traefik rules, HTML, firewalld |
| CI -> external binaries | Xray, Pebble, Vagrant boxes, actions | pinned by sha256 / commit |

---

## Threat Register

Evidence (file:line) for every row is in the 2026-11-29 audit (gsd-security-auditor, verdict SECURED).

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-03-01 | Tampering | xvpn_node_domain -> Traefik Host() | high | mitigate | strict FQDN regex, roles/node/tasks/main.yml | closed |
| T-03-02 | Info Disclosure | websecure entrypoint exposure | high | mitigate | 127.0.0.1:8443 only; exact firewalld port set verified | closed |
| T-03-03 | DoS | CI against production LE | medium | mitigate | staging/Pebble; QA-05 check in scripts/check.sh | closed |
| T-03-04 | Tampering | Xray/Pebble binaries in gate | medium | mitigate | fetch_pinned sha256 (cached files too) | closed |
| T-03-05 | Info Disclosure | gate Reality keys in repo | medium | mitigate | runtime generation; gitleaks | closed |
| T-03-06 | Info Disclosure | sniStrict regression | high | mitigate | sniStrict in 00-edge.yml.j2; selfsteal gate on every push + break input | closed |
| T-03-07 | Info Disclosure | identical decoys link nodes | medium | mitigate | rendezvous template selection; distinct assets | closed |
| T-03-08 | Info Disclosure | external CDN/fonts | medium | mitigate | no absolute URLs in decoy templates | closed |
| T-03-09 | Tampering | brand HTML injection | low | mitigate | `\| e` on every use; escape case | closed |
| T-03-10 | Info Disclosure | 404 reveals stack | medium | mitigate | decoy nginx 404 page; strict decoy | closed |
| T-03-11 | Info Disclosure | SECRET_KEY in logs/diff/files | high | mitigate | no_log, diff: false, 0600; check_no_log.py | closed |
| T-03-12 | Info Disclosure | API token over plain http | high | mitigate | client refuses non-loopback http | closed |
| T-03-13 | Info Disclosure | API token copied to controller | high | mitigate | delegate_to Panel host, token file read there | closed |
| T-03-14 | EoP | remnanode capabilities / SELinux | high | mitigate | no caps/SecurityLabelDisable; CapAdd==0 + container_t on VM | closed |
| T-03-15 | EoP | node API 2222 exposed | high | mitigate | per-source rich rule; negative connect from controller | closed |
| T-03-16 | Info Disclosure | 443 before decoy cert | medium | mitigate | 443 opened only after cert gate | closed |
| T-03-17 | Tampering | rich-rule source injection | medium | mitigate | anchored IPv4/CIDR regex | closed |
| T-03-18 | Info Disclosure | Reality privateKey in output | high | mitigate | redacted diff and invocation | closed |
| T-03-19 | DoS | key rotation on re-run/drift/override | high | mitigate | stored keys preserved; checksum checks on VM | closed |
| T-03-20 | DoS | PATCH storm | medium | mitigate | Panel mutations pre-applied; normalized compare; read-back warning | closed |
| T-03-21 | Tampering | override injects arbitrary Xray config | low | accept | see Accepted Risks; compensated by T-03-37/T-03-40 | closed |
| T-03-22 | DoS | foreign inbounds dropped from squad | high | mitigate | union PATCH; VM case | closed |
| T-03-23 | DoS | unbounded connected wait | low | mitigate | retries x delay (30 x 5) | closed |
| T-03-24 | Tampering | duplicate node / hijacked address | medium | mitigate | name key; address collision fails before POST | closed |
| T-03-25 | EoP | client reaches node loopback/LAN | high | mitigate | BLOCK rule over private CIDRs; client-private-node/-lan negatives (see note 1) | closed |
| T-03-26 | Info Disclosure | test user left in shared Panel | low | accept | see Accepted Risks | closed |
| T-03-27 | Tampering | Xray client binary in VM tier | medium | mitigate | get_url with sha256 | closed |
| T-03-28 | Info Disclosure | default cert / Traefik 404 to scanners | high | mitigate | scanner matrix from Panel VM | closed |
| T-03-29 | DoS | accidental decommission | high | mitigate | confirm flag asserted before any change; README warning | closed |
| T-03-30 | Info Disclosure | orphaned hosts / live SECRET_KEY | medium | mitigate | ordered Panel removal; env files removed | closed |
| T-03-31 | Tampering | check mode writes to Panel | medium | mitigate | check-mode guards in all modules; nested check run | closed |
| T-03-32 | Info Disclosure | symlink in operator decoy dir | low | mitigate | only regular files copied | closed |
| T-03-33 | Info Disclosure | token in error text | medium | mitigate | errors built from status/code/message only | closed |
| T-03-34 | DoS | VM stand hits production LE | medium | mitigate | Pebble custom CA; QA-05 | closed |
| T-03-35 | Info Disclosure | loopback TLS reachable remotely | high | mitigate | negative connect from Panel VM; ss shows 127.0.0.1:8443 only | closed |
| T-03-36 | EoP | AVC worked around by relaxing SELinux | high | mitigate | no booleans/semanage/caps in roles; zero-AVC checks, 3 platforms | closed |
| T-03-37 | Tampering | keys/shortIds via override | high | mitigate | key fields stripped from declaration | closed |
| T-03-38 | DoS | silent SECRET_KEY re-issue | medium | mitigate | guarded keygen; refusal when node exists | closed |
| T-03-39 | EoP | registration without cert gate | high | mitigate | register only when gate passed; mismatch assert | closed |
| T-03-40 | EoP | override drops BLOCK / re-points Reality | medium | mitigate | enforce_declared before any write | closed |
| T-03-41 | Tampering | poisoned CI binary cache | low | mitigate | sha256 before use; pinned actions/cache | closed |
| T-03-42 | Tampering | malformed SECRET_KEY injects env lines | low | mitigate | single-line base64 check | closed |
| T-03-43 | Info Disclosure | token/private key in check/diff output | high | mitigate | asserted absent from nested check JSON | closed |
| T-03-44 | DoS | decommission removes operator rule | low | mitigate | exact-shape regex; foreign rule survives | closed |
| T-03-45 | Tampering | duplicate/hijacked host entry | medium | mitigate | keyed on profile; ambiguity fails without write | closed |
| T-03-46 | Tampering | API contract drift | medium | mitigate | metadata version read before first write | closed |
| T-03-SC | Tampering | supply chain | high | mitigate | images, binaries, actions and boxes pinned | closed |

*Status: open · closed · open — below high threshold (non-blocking)*

**Note 1 (T-03-25, IPv4-mapped IPv6 and domain destinations):** `::ffff:0:0/96` is not in `xvpn_node_blocked_cidrs` because Xray 26.11.9 rejects it in routing ip (Plan 03-10). Code review CR-01 found the BLOCK rule was bypassable through domain destinations (routing `domainStrategy` AsIs). Fixed in bd7994a: `routing.domainStrategy: IPIfNonMatch` plus `sniffing.routeOnly: true`, enforced by `enforce_declared`. The selfsteal gate now asserts `-> BLOCK` in the Xray log for `localhost` and `[::ffff:127.0.0.1]` (not relying on the test sink `finalRules`); node-vm adds `client-private-domain`. Residual: DNS rebinding between the routing lookup and the freedom dial (IN-01, open, non-blocking).

### Unregistered observations (non-blocking)

- ~~shortIds not redacted in diff~~ — fixed in ef7a916 (WR-03).
- ~~Address-collision refusal only on create~~ — fixed in e253a42 (WR-02).
- Stale node API 2222 rich rules of former Panel sources are now removed (WR-04, 23e71c4), strengthening T-03-15.
- The Panel VM has a zero-AVC check before client traffic but not after it (test stand only).

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-03-01 | T-03-21 | `xvpn_node_profile_override` is operator-controlled inventory input by design (D-04); keys are stripped and the BLOCK rule plus Reality target/serverNames are enforced; README documents the override limits | plan 03-11 threat model | 2026-11-29 |
| AR-03-02 | T-03-26 | the Molecule test user and its link exist only in throwaway VMs; link handling is no_log; no role or module creates users | plan 03-15 threat model | 2026-11-29 |

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-29 | 47 | 47 | 0 | gsd-security-auditor (opus) |
| 2026-11-29 | 47 | 47 | 0 | orchestrator, after code-review fixes CR-01/WR-01..04 (CI green at 23e71c4) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-29
