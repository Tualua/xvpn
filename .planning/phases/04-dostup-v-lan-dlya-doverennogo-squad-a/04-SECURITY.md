---
phase: "04"
slug: "dostup-v-lan-dlya-doverennogo-squad-a"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-11-30"
---

# Phase 04 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

Register authored at plan time (`<threat_model>` blocks of 04-01..04-04-PLAN.md). Audited by
`gsd-security-auditor` at ASVS level 1, `block_on: high`. Verdict: **SECURED**, 22/22 closed.

**Evidence scope.** CI runs cited below were confirmed with `gh run view`: 46305432516
(molecule-node-vm, `11b6711`), 46288077655 (node-vm, `3aa3203`), 46288765899 (molecule-container,
`f020b09`), 46286243802 (selfsteal, `536bceb`). The post-review fix commits (`51506de`, `031baaf`,
`048ba9c`, `86fc5ff`, `ce529e2`, `dd334f8`, `fc528e3`, `ee61003`) were not pushed at audit time, so
no CI run covers them; they are marked "code, no CI". They only tighten mitigations already proven
in CI. Unit tests pass locally on the audited tree.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| VPN client -> node Xray (inbound 443) | Untrusted client chooses destinations (IP or domain, sniffed Host/SNI), including the node's own addresses | Client traffic towards LAN, node and private ranges |
| Node facts -> own-address set | Host facts decide which addresses are protected | Interface addresses, `xvpn_public_ip` |
| Operator inventory/override -> declared profile | Trusted but error-prone CIDR/domain/server input and wholesale list overrides | LAN CIDRs, LAN DNS domains and servers, profile override |
| Node Xray DNS -> LAN DNS servers / resolv.conf upstreams | Names leave the node only to declared servers, via DNS-DIRECT | Internal and public DNS names |
| VPN client -> node Xray -> LAN | Untrusted client traffic reaching a real LAN namespace | Client traffic to declared LAN hosts |
| Test stand -> production role | Stand fixtures must not alter what the role renders | Molecule vars, overrides |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-04-01 | Elevation of Privilege | Client pivots to node services via the node's LAN IP, public IP or loopback | high | mitigate | Own BLOCK first client rule and first DIRECT finalRule on every node: `roles/node/templates/config-profile.json.j2:78,80,94`; enforced by `plugins/modules/remnawave_config_profile.py:282-308`; gate `nolan-own-public` (`scripts/selfsteal/run.sh:422`); VM negatives `extensions/molecule/shared/verify_client.yml:263-277`. CI: selfsteal `536bceb`, node-vm 46288077655, 46305432516 | closed |
| T-04-05 | Denial of Service | Own rule PATCHes every profile on upgrade; a non-deterministic own list would restart on every run | medium | accept / mitigate | Accepted part: see Accepted Risks Log. Mitigated part: /64 cap `plugins/filter/node_lan.py:46,79`, sort/dedup `:105-106`, unit tests `test_slaac_rotation_changes_nothing`, `test_fact_order_is_irrelevant`, golden comparison `scripts/selfsteal/render.yml:102-109`, idempotence `changed=0` in run 46305432516 | closed |
| T-04-07 | Elevation of Privilege | A node address missing from the own set, or an empty set rendered silently | high | mitigate | All IPv4 /32, whole loopback, on-link IPv6 /64 plus uncovered /128, `xvpn_public_ip`: `plugins/filter/node_lan.py:57-106`; `mandatory` in `config-profile.json.j2:22`; filter fails without facts `node_lan.py:58-62`; NOTICE `roles/node/tasks/lan.yml:135-140`; unit tests `tests/unit/test_node_lan.py:47-137`; container assert `extensions/molecule/node/verify.yml:944-948` (run 46288765899). IN-02 error handling (`ee61003`): code, no CI | closed |
| T-04-15 | Elevation of Privilege | Client of a no-LAN node reaches node services through its public interface IP | high | mitigate | Own BLOCK without LAN: `config-profile.json.j2:80,94`; golden `scripts/selfsteal/profile-nolan.golden.json` + assert `render.yml:102-109`; gate `nolan-own-public`; VM cases `client-private-node-default`, `-node-public` (run 46288077655) | closed |
| T-04-SC | Tampering | Third-party installs (phase-wide shared ID) | high | mitigate | No change to `galaxy.yml` or requirements files in the phase; filter and DNS stub import stdlib only (`extensions/molecule/shared/files/xvpn_lan_dns.py:13-16`); no new URLs or dnf/pip installs; Xray zip still sha256-checked (`extensions/molecule/node-vm/prepare.yml:63-67`, `scripts/selfsteal/run.sh:58-65`) | closed |
| T-04-02 | Tampering | Domain resolving to an own/undeclared private address, sniffed Host spoof | high | mitigate | `IPIfNonMatch` `config-profile.json.j2:88`, `routeOnly` `:73`, DIRECT `UseIP` + finalRules `:78`; enforced by `remnawave_config_profile.py:330-351,510-525`; gate `lan-domain-own`, `lan-domain-undeclared` (`run.sh:463-464`) | closed |
| T-04-03 | Tampering | Override drops/reorders the own block, widens the LAN rule or breaks finalRules/dns guards | high | mitigate | `enforce_declared` before any Panel write: `remnawave_config_profile.py:679-694` (writes at `:723-726`); checks `:286-332,354-474`; unit tests `tests/unit/test_config_profile.py:554-778`; VM case `profile-override-lan-before-own` (run 46305432516) | closed |
| T-04-04 | Information Disclosure | Internal names leak to a non-LAN resolver, or public names reach internal DNS | medium | mitigate | No `localhost`, upstreams without domains, `skipFallback`, `disableFallbackIfMatch`: `config-profile.json.j2:43,49,55`; enforced by `remnawave_config_profile.py:361-366,377-384,398-436`; gate `lan-local-down`, `lan-dns-only-internal` (`run.sh:490,502`); VM check `extensions/molecule/node-vm/verify.yml:757-772` | closed |
| T-04-17 | Elevation of Privilege | The dns-tag route becomes reachable for client traffic | high | mitigate | dns rule matches only `inboundTag [xvpn-dns]` with no other matcher: `remnawave_config_profile.py:265-271,460-468`; no client rule may target DNS-DIRECT `:443-444`; unit tests `test_client_rule_targeting_dns_direct_fails`, `test_dns_tag_rule_with_ip_matcher_fails`. WR-02 (`031baaf`): assert `roles/node/tasks/main.yml:54`, inbound check `remnawave_config_profile.py:367-372`, `test_inbound_with_dns_tag_fails` — code, no CI | closed |
| T-04-18 | Elevation of Privilege | DNS-DIRECT used as a path to own/private addresses or non-DNS ports | high | mitigate | DNS-DIRECT pinned: allow the DNS set on :53 tcp+udp, then block all (`config-profile.json.j2:83`); enforced by `remnawave_config_profile.py:385-394,446-474`; unit tests `test_dns_direct_redirect_fails`, `_allow_with_non_dns_ip_fails`, `_allow_port_22_fails`, `_without_block_all_fails`; gate `dnsdirect-pinned` (`run.sh:515-524`) | closed |
| T-04-19 | Elevation of Privilege | LAN branch rendered from unvalidated inputs or by a direct template render | high | mitigate | `xvpn_node_lan_validated` read through `mandatory`: `config-profile.json.j2:25-28`; set only after the assert `roles/node/tasks/lan.yml:119-133`; refusal assert `render.yml:192-209`; marker absent from defaults, argument_specs, vars and README | closed |
| T-04-06 | Elevation of Privilege | A public range or supernet declared as LAN | high | mitigate | Containment in `xvpn_node_blocked_cidrs`, overlap with loopback/unspecified/link-local rejected: `node_lan.py:125-155`; assert before any change `lan.yml:119-128`; cases `node-lan-cidr-public`, `-supernet`, `-loopback`, `-overlap` (`extensions/molecule/node/verify.yml:688-818`); unit tests. WR-03 (169.254.0.0/16) and IN-04 (case substring): code, no CI. CGNAT 100.64.0.0/10 allowed deliberately, documented in `README.md:210` | closed |
| T-04-08 | Tampering | `domain:`/`regexp:`/`geosite:` matcher injection through `xvpn_node_lan_dns` | medium | mitigate | Bare-domain regex `node_lan.py:123,193-197`; template adds `domain:` itself (`config-profile.json.j2:38`); case `node-lan-dns-domain-matcher` (`node/verify.yml:868-890`); unit tests | closed |
| T-04-09 | Denial of Service | LAN DNS server outside the LAN or on the node | low | mitigate | Server inside a LAN CIDR and not own: `node_lan.py:213-216`; cases `node-lan-dns-outside-lan`, `-own-address` (`node/verify.yml:820-866`) | closed |
| T-04-10 | Denial of Service | IPv6 privacy / DHCP address churn re-PATCHes the profile and restarts the node | low | accept | See Accepted Risks Log | closed |
| T-04-16 | Elevation of Privilege | A test-only override on the VM stand hides a missing own rule | medium | mitigate | No override in node-vm (`extensions/molecule/node-vm/vars/node-vm.yml:25-26`); `required_own_cidrs` passed on the real Panel (`roles/node/tasks/register.yml:33`); VM negatives (run 46288077655) | closed |
| T-04-20 | Elevation of Privilege | An AVC on the LAN path tempts a policy relaxation | medium | mitigate | Early A1 probe with ausearch and stop-on-AVC assert: `extensions/molecule/node-vm/side_effect.yml:1353-1531`; no `seboolean`/`setenforce`/`semodule`/`SecurityLabelDisable` in the phase diff; run 46288077655: 0 AVC records | closed |
| T-04-11 | Elevation of Privilege | Client reaches node sshd/services on the real stack | high | mitigate | VM negatives `client-private-node-lan-ip`, `-node-default`, `-node-public`, `-node-ula-own`, `-loopback-sink`, `-domain-own`, LAN on and off (`shared/verify_client.yml:263-277`); 16 negatives rc 52 on alma10/rocky10/oracle10 (run 46305432516); zero sshd entries `node-vm/verify.yml:390-456` | closed |
| T-04-12 | Information Disclosure | Undeclared private, link-local or ULA destinations reachable, also via names | high | mitigate | Cases `client-private-undeclared`, `-linklocal`, `-ula`, `-domain-undeclared`, LAN-off cases (`verify_client.yml:271-277`); listener journal after the cursor `node-vm/verify.yml:427-456,662-671`; run 46305432516 | closed |
| T-04-13 | Repudiation | A vacuous negative makes the matrix prove nothing | medium | mitigate | LAN-off `/etc/hosts` entry and in-container resolution assert (`node-vm/verify.yml:484-574`); stored-profile shape in both states (`shared/verify_node_panel.yml:56-129`); no stand override | closed |
| T-04-14 | Elevation of Privilege | An AVC from LAN traffic tempts a policy relaxation | medium | mitigate | Zero-AVC window after LAN traffic: `node-vm/verify.yml:747-775`; run 46305432516 | closed |
| T-04-21 | Repudiation | LAN-off or undeclared negatives pass vacuously | medium | mitigate | remnanode restart after the hosts edit and its removal (`node-vm/verify.yml:487-494,724-731`); netns/veth preflight and listener liveness (`node-vm/prepare.yml:436-471`, `verify.yml:576-614`); non-empty cursor asserts (`verify.yml:344-349,401-404,628-633`) | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-04-01 | T-04-05 | One profile PATCH and one Xray restart per node on upgrade, and one re-PATCH on a real address/prefix change. Documented in `README.md:186,252` and 04-01-SUMMARY.md. | Plan-time disposition, recorded in 04-01-PLAN.md as a user decision (no separate D-xx entry in 04-CONTEXT.md) | 2026-11-29 |
| AR-04-02 | T-04-10 | DHCP / IPv6 privacy address churn re-PATCHes the profile and restarts the node. README recommends static addresses (`README.md:180-181`); NOTICE in `roles/node/tasks/lan.yml:110-115`. | Plan-time disposition in 04-03-PLAN.md (04-CONTEXT.md "Claude's Discretion": address drift and idempotence) | 2026-11-29 |

*Accepted risks do not resurface in future audit runs.*

Related deliberate decision, not a registered threat: CGNAT 100.64.0.0/10 stays an allowed LAN
range (pinned by `test_cgnat_stays_allowed`, risk documented in `README.md:210`, argument_specs
and defaults; review finding IN-03).

---

## Auditor Observations (non-blocking, outside the register)

1. **`remnawave_config_profile` guard gap on a node without LAN DNS.** A rule with
   `inboundTag [xvpn-dns]` is always excluded from the client-rule list
   (`plugins/modules/remnawave_config_profile.py:284`), while the checks for inbounds carrying the
   `xvpn-dns` tag and for the DNS-DIRECT pin run only when `required_dns` is non-empty (`:367`,
   `:446`). On a node without LAN DNS, an operator override that deliberately adds a second
   inbound tagged `xvpn-dns`, a rule `inboundTag [xvpn-dns] -> DNS-DIRECT` before the own BLOCK and
   an unpinned outbound would pass the module and bypass the own BLOCK. The source is the trusted
   operator, so T-04-03 and T-04-17 stay closed. Backlog candidate: check the inbound tag and
   refuse a dns rule when `required_dns` is empty.
   **Closed 2026-11-30 by quick task 261130-fwi** (`fcd8061`): with `required_dns` empty the module refuses any inbound tagged `xvpn-dns`, any rule whose inboundTag contains it, any rule targeting `DNS-DIRECT` and any `DNS-DIRECT` outbound, before any Panel write; unit tests `test_nodns_*` (mutation-checked).
2. **Fixes without CI.** WR-02, WR-03, WR-04 and IN-01..IN-04 exist in code and pass local unit
   tests only. The changed molecule cases `node-lan-*` (WR-04, IN-04) can be confirmed only by a
   `molecule-container` run after a push.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-30 | 22 | 22 | 0 | gsd-security-auditor (ASVS L1, block_on: high) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-30
