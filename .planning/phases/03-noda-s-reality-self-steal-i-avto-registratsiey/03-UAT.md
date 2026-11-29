---
status: testing
phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
source: [03-VERIFICATION.md]
started: 2026-11-29T01:54:39Z
updated: 2026-11-29T01:54:39Z
---

## Current Test

number: 1
name: Прогнать playbooks/node.yml на реальном хосте с публичным DNS-именем и xvpn_edge_acme_ca: production (или staging)
expected: |
  Сертификат домена ноды выпускается настоящим Let's Encrypt, гейт (openssl s_client -verify_return_error по системным корням) проходит, 443 открывается, `curl https://<node-domain>` показывает заглушку с валидной цепочкой; клиентский конфиг из подписки Panel подключается и выходит в интернет
awaiting: user response

## Tests

### 1. Прогнать playbooks/node.yml на реальном хосте с публичным DNS-именем и xvpn_edge_acme_ca: production (или staging)
expected: Сертификат домена ноды выпускается настоящим Let's Encrypt, гейт (openssl s_client -verify_return_error по системным корням) проходит, 443 открывается, `curl https://<node-domain>` показывает заглушку с валидной цепочкой; клиентский конфиг из подписки Panel подключается и выходит в интернет
result: [pending]

## Summary

total: 1
passed: 0
issues: 0
pending: 1
skipped: 0
blocked: 0

## Gaps
