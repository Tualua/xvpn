---
status: testing
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
source: [05-VERIFICATION.md]
started: 2026-12-03T06:52:06Z
updated: 2026-12-03T06:52:06Z
---

## Current Test

number: 1
name: Выпуск реального сертификата Let's Encrypt на реальном DNS (Panel и нода), затем проверка оповещения xvpn-cert-check на реальном webhook
expected: |
  Сертификат выпускается по HTTP-01; при искусственно заниженном пороге дней приходит webhook-оповещение
awaiting: user response

## Tests

### 1. Выпуск реального сертификата Let's Encrypt на реальном DNS (Panel и нода), затем проверка оповещения xvpn-cert-check на реальном webhook
expected: Сертификат выпускается по HTTP-01; при искусственно заниженном пороге дней приходит webhook-оповещение
result: [pending]

### 2. Внешний пользователь проходит README / docs/en/quickstart.md (и docs/ru/quickstart.md) с нуля на двух чистых Rocky/Alma 10 хостах
expected: Panel + 1 LAN-нода поднимаются по примеру inventory; второй прогон даёт changed=0
result: [pending]

## Summary

total: 2
passed: 0
issues: 0
pending: 2
skipped: 0
blocked: 0

## Gaps
