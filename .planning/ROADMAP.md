# Roadmap: xvpn.remnawave

## Milestones

- ✅ **v1.0 MVP** — Phases 1-5 (shipped 2026-12-06) — [archive](milestones/v1.0-ROADMAP.md)

## Phases

<details>
<summary>✅ v1.0 MVP (Phases 1-5) — SHIPPED 2026-12-06</summary>

- [x] Phase 1: Rootless-фундамент и тестовый стенд (12/12 plans) — completed 2026-11-25
- [x] Phase 2: Panel за Traefik с защищённым входом (12/12 plans) — completed 2026-11-28
- [x] Phase 3: Нода с Reality self-steal и авто-регистрацией (16/16 plans) — completed 2026-11-29
- [x] Phase 4: Доступ в LAN для доверенного squad'а (4/4 plans) — completed 2026-11-29
- [x] Phase 5: Эксплуатация, hardening и готовность к публикации (18/18 plans) — completed 2026-12-05

</details>

## Backlog

### Phase 999.1: Откат после повторного прогона частично упавшего обновления (WR-05) (BACKLOG)

**Goal:** [Captured for future planning] Повтор `panel.yml` после частично упавшего обновления нескольких образов Panel не должен перезаписывать `previous`/`predump` в `image-tags.yml`, иначе `rollback.yml` вернёт на новый backend и дамп после миграции. Источник: Phase 5 code review WR-05 (`.planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-REVIEW.md`).

- Код: `roles/podman_rootless/tasks/image_state.yml:61-64`, `roles/backup/tasks/pre_update.yml:24-39`.
- Сценарий: поднять backend+subscription, прогон падает после перерисовки unit backend и миграции БД; повтор записывает `previous={backend: новый, ...}` и новый predump после миграции. Обновление одного образа не затронуто.
- Исправление: не трогать `previous`/`predump`, пока обновление не завершено (или сливать `previous` по ключам только при `deployed[k] == current[k]`); не снимать новый дамп-источник отката при повторе; задокументировать «первый дамп обновления — источник отката» в `docs/en` и `docs/ru` `backup-restore-upgrade.md`.
- Тест: VM-кейс — обновление двух образов, принудительный сбой после первого unit, повтор, откат, проверка исходных тегов и первого дампа.

**Requirements:** TBD
**Plans:** 0 plans

Plans:
- [ ] TBD (promote with /gsd:review-backlog when ready)

### Phase 999.2: Follow-up — Phase 05 deferred UAT follow-up: Test 1 (BACKLOG)

**Goal:** Resolve the UAT checkpoint deferred during Phase 05 verification
**Source phase:** 05
**Deferred at:** 2026-12-05 during /gsd:verify-work 05 session completion
**Follow-ups:**
- [ ] Test 1: хука пока нет, тест нужно отложить (deferred 2026-12-05) — реальный сертификат Let's Encrypt на реальном DNS (Panel и нода) и доставка оповещения `xvpn-cert-check` на реальный webhook (`xvpn_notify_webhook_url`) при временно поднятом `xvpn_notify_cert_warn_days`; см. `05-UAT.md`.

**Requirements:** TBD
**Plans:** 0 plans

Plans:
- [ ] TBD (promote with /gsd:review-backlog when ready)
