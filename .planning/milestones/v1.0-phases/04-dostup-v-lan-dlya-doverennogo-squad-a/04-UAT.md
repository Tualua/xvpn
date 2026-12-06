---
status: complete
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
source: [04-01-SUMMARY.md, 04-02-SUMMARY.md, 04-03-SUMMARY.md, 04-04-SUMMARY.md, 04-VERIFICATION.md]
started: 2026-11-30T04:24:57Z
updated: 2026-11-30T07:41:57.182Z
---

## Current Test

[testing complete]

## Tests

### 1. Own addresses of every node are computed from facts and blocked first in the profile
expected: Own addresses of every node are computed from facts and blocked first in the profile
result: pass
source: automated
coverage_id: 04-01/D1

### 2. LAN profile keeps one inbound on 443; own BLOCK, LAN DIRECT, blocked BLOCK in order; DIRECT UseIP with finalRules [block own, allow LAN]
expected: LAN profile keeps one inbound on 443; own BLOCK, LAN DIRECT, blocked BLOCK in order; DIRECT UseIP with finalRules [block own, allow LAN]
result: pass
source: automated
coverage_id: 04-02/D1

### 3. Names under a declared LAN-DNS domain (*.local included) never leave their declared servers
expected: Names under a declared LAN-DNS domain (*.local included) never leave their declared servers
result: pass
source: automated
coverage_id: 04-02/D2

### 4. DNS-DIRECT carries only DNS to the declared DNS set on :53; the module pins that shape
expected: DNS-DIRECT carries only DNS to the declared DNS set on :53; the module pins that shape
result: pass
source: automated
coverage_id: 04-02/D3

### 5. The module enforces the own BLOCK on the real Panel for every node; a real client of a no-LAN node cannot reach the node's primary IPv4 or the public-looking address 198.51.100.20
expected: The module enforces the own BLOCK on the real Panel for every node; a real client of a no-LAN node cannot reach the node's primary IPv4 or the public-looking address 198.51.100.20
result: pass
source: automated
coverage_id: 04-03/D1

### 6. Invalid LAN CIDRs and DNS groups fail before any change naming the variable (public, supernet, host bits, loopback, IPv6, overlap, DNS outside LAN, own address, matcher, without LAN)
expected: Invalid LAN CIDRs and DNS groups fail before any change naming the variable (public, supernet, host bits, loopback, IPv6, overlap, DNS outside LAN, own address, matcher, without LAN)
result: pass
source: automated
coverage_id: 04-03/D2

### 7. Early A1 probe: container_t TCP to a non-standard port and UDP DNS to :53 on a non-loopback node address succeed with zero AVC
expected: Early A1 probe: container_t TCP to a non-standard port and UDP DNS to :53 on a non-loopback node address succeed with zero AVC
result: pass
source: automated
coverage_id: 04-03/D3

### 8. A real Reality Vision client reaches the LAN host marker through the node by IP (10.77.0.2) and by name (fileserver.corp.test through the LAN DNS) on the SELinux-enforcing VM stand
expected: A real Reality Vision client reaches the LAN host marker through the node by IP (10.77.0.2) and by name (fileserver.corp.test through the LAN DNS) on the SELinux-enforcing VM stand
result: pass
source: automated
coverage_id: 04-04/D1

### 9. With LAN on, no leak: node primary IPv4, 198.51.100.20, own IPv6 fd00:77::1, node LAN IP 10.77.0.1, loopback and the loopback sink, undeclared private, link-local, ULA, and names resolving to own or undeclared addresses are all refused; the LAN listener and the node sshd never logged a request from the negatives
expected: With LAN on, no leak: node primary IPv4, 198.51.100.20, own IPv6 fd00:77::1, node LAN IP 10.77.0.1, loopback and the loopback sink, undeclared private, link-local, ULA, and names resolving to own or undeclared addresses are all refused; the LAN listener and the node sshd never logged a request from the negatives
result: pass
source: automated
coverage_id: 04-04/D2

### 10. LAN-off leg: the no-LAN shape (own BLOCK, no dns) is stored in the real Panel, 10.77.0.2 and the resolvable name fileserver.corp.test stay unreachable, own addresses stay blocked, the LAN host receives zero requests
expected: LAN-off leg: the no-LAN shape (own BLOCK, no dns) is stored in the real Panel, 10.77.0.2 and the resolvable name fileserver.corp.test stay unreachable, own addresses stay blocked, the LAN host receives zero requests
result: pass
source: automated
coverage_id: 04-04/D3

### 11. Stored LAN-on profile in the Panel matches the contract (rule order dns-tag, own, LAN, blocked; DIRECT UseIP finalRules; dns tag xvpn-dns; DNS-DIRECT pinned to the DNS set on :53); an override that puts the LAN rule before the own BLOCK is refused
expected: Stored LAN-on profile in the Panel matches the contract (rule order dns-tag, own, LAN, blocked; DIRECT UseIP finalRules; dns tag xvpn-dns; DNS-DIRECT pinned to the DNS set on :53); an override that puts the LAN rule before the own BLOCK is refused
result: pass
source: automated
coverage_id: 04-04/D4

### 12. Idempotence with LAN on (changed=0) and zero AVC after the LAN traffic; the DNS stub query log holds only names under corp.test
expected: Idempotence with LAN on (changed=0) and zero AVC after the LAN traffic; the DNS stub query log holds only names under corp.test
result: pass
source: automated
coverage_id: 04-04/D5

### 13. README описывает доступ в LAN понятно для оператора
expected: В README.md (разделы «Own addresses of the node», «LAN access», «Troubleshooting LAN access», заметка об обновлении) без чтения кода понятно, как объявить LAN-подсети и LAN-DNS, что имена под объявленным доменом (включая *.local) резолвятся только объявленными серверами, откуда берутся upstream-резолверы, что DNS-путь Xray ходит только к объявленным серверам на :53, что собственные адреса ноды заблокированы на любой ноде, что первое обновление делает один PATCH и рестарт Xray, что LAN в v1 только IPv4 и чем рискован CGNAT 100.64.0.0/10.
result: pass
coverage_id: 04-04/D6

### 14. CI зелёный на текущем дереве после ревью-фиксов
expected: После push 8 локальных коммитов ревью-фиксов (51506de..ee61003) прогоны molecule-container (сценарий node), molecule-node-vm, selfsteal, lint и gate завершаются success; в сценарии node все негативы node-lan-* (включая заузенные подстроки в extensions/molecule/node/verify.yml и добавленный override xvpn_node_dns_upstreams_resolved) попадают в xvpn_negative_rejected.
result: pass
evidence: "Confirmed by the user 2026-11-30. On 4564c50 (all review fixes plus the node apply-wait fix): molecule-node-vm 46361630754, 46366010990, 46370088053 success on alma10/oracle10/rocky10; lint 46361611321, gate 46361611278, selfsteal 46361611241, molecule-container 46361611225 success. The nightly failure 46349308992 on 11b6711 was a role race, fixed in 4564c50 (.planning/debug/resolved/node-profile-apply-not-awaited.md)."

## Summary

total: 14
passed: 14
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps

[none yet]
