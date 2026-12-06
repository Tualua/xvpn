---
status: complete
phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
source: [03-VERIFICATION.md]
started: 2026-11-29T01:54:39Z
updated: 2026-11-29T04:43:34.023Z
---

## Current Test

[testing complete]

## Tests

### 1. Прогнать playbooks/node.yml на реальном хосте с публичным DNS-именем и xvpn_edge_acme_ca: production (или staging)
expected: Сертификат домена ноды выпускается настоящим Let's Encrypt, гейт (openssl s_client -verify_return_error по системным корням) проходит, 443 открывается, `curl https://<node-domain>` показывает заглушку с валидной цепочкой; клиентский конфиг из подписки Panel подключается и выходит в интернет
result: pass
reported: "Сертификат prod, клиент подключился, все работает (нода в панели появилась, сайт-заглушка открывается)"

## Summary

total: 1
passed: 1
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps
