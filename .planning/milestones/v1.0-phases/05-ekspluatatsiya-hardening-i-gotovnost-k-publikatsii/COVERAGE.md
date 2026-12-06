# API Coverage — operator webhook (notify role) and Remnawave Panel API (tests only)

> Full coverage by default. Opt-outs are explicit, reasoned decisions.
> Phase 5 adds one outbound integration: a generic HTTP webhook for alerts (D-10, D-11).
> The Remnawave Panel API integration itself was built in Phases 2-4; Phase 5 reuses existing calls
> (token probe, internal squads, auth login) only inside VM tests, so no new Panel capability is introduced.

| capability | decision | reason |
|---|---|---|
| webhook POST with a plain-text body (ntfy-compatible) | INTEGRATE | |
| webhook body template override ({host}, {unit}, {message}) | INTEGRATE | |
| webhook Content-Type override (Telegram Bot API, Slack JSON) | INTEGRATE | |
| webhook https enforcement and redirect restriction | INTEGRATE | |
| webhook delivery for system-scope and rw-panel user-scope failures | INTEGRATE | |
| webhook custom auth headers (Authorization) | OPT-OUT | not needed yet: D-11 targets services that carry the secret in the URL (ntfy topic, Telegram bot, Slack hook); header auth can be added to the curl config file later without a format change |
| webhook retries / delivery queue | OPT-OUT | explicitly out of scope: the journal entry and the failed unit are the durable record (D-10); a lost POST is visible there |
| e-mail / MTA delivery | OPT-OUT | explicitly out of scope by D-10 (no MTA on the hosts) |
| Panel API: token probe GET /api/nodes (restore/rollback checks) | INTEGRATE | |
| Panel API: internal squads create/delete (test marker) | INTEGRATE | |
| Panel API: auth login (new-host restore check) | INTEGRATE | |
