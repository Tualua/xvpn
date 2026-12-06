---
status: complete
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
source: [05-VERIFICATION.md]
started: 2026-12-03T06:52:06Z
updated: 2026-12-05T14:13:46.730Z
---

## Current Test

[testing complete]

## Tests

### 1. Выпуск реального сертификата Let's Encrypt на реальном DNS (Panel и нода), затем проверка оповещения xvpn-cert-check на реальном webhook
expected: Сертификат выпускается по HTTP-01; при искусственно заниженном пороге дней приходит webhook-оповещение
result: skipped
reason: "Deferred follow-up: хука пока нет, тест нужно отложить"

### 2. Внешний пользователь проходит README / docs/en/quickstart.md (и docs/ru/quickstart.md) с нуля на двух чистых Rocky/Alma 10 хостах
expected: Panel + 1 LAN-нода поднимаются по примеру inventory; второй прогон даёт changed=0
result: pass
note: "User accepted (2026-12-05): real Panel host already deployed earlier; update run ok=754 changed=46 failed=0, second run ok=728 changed=0 failed=0. Clean-host install and the node were not exercised manually (covered by CI converge/idempotence on example values)."

## Summary

total: 2
passed: 1
issues: 0
pending: 0
skipped: 1
blocked: 0

## Deferred Follow-Ups

- test: 1
  idea: "хука пока нет, тест нужно отложить"
  deferred_at: 2026-12-05

## Gaps
