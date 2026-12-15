---
phase: 08-yadro-sinhronizatsii-s-ad
plan: 07
subsystem: ad-sync
tags: [python, stdlib, cli, report, explain, scenarios]
requires: ["08-06"]
provides:
  - "python3 -m xvpn_ad_sync run|explain; cli.main(argv, source_factory, client_factory, now, stdout, stderr) -> int"
  - "report.py: escape, render_text, render_json, render_abort, render_explain, explain_json, find_decisions"
  - "D-16 JSON report and the abort object (exit_class abort, stage, message) that Phase 9 forwards to the webhook"
affects: [09]
key-files:
  created:
    - files/xvpn_ad_sync/__main__.py
    - files/xvpn_ad_sync/cli.py
    - files/xvpn_ad_sync/report.py
    - tests/unit/test_ad_sync_cli.py
    - tests/unit/test_ad_sync_scenarios.py
key-decisions:
  - "No option enables writes; --dry-run only lowers. argparse rejects --apply/--force/--no-dry-run (exit 2)"
  - "Client is built before the AD source, so a missing token file is a config error before any LDAP traffic"
  - "main() catches argparse SystemExit and returns its code (2 for usage errors, 0 for --help), argparse output goes to the injected streams"
  - "Abort mode is computed once after the config loads; explain and early failures report dry-run"
  - "explain --json prints {user, found, decisions}; the Panel-username/AD identity lines come from Decision fields only"
status: complete
commits: 2
plan_head_before: ef6f1d0a1f1cbe1818d5e35b41af2284e212e437
plan_head_after: efcef7253d792c02e44bdb8491cc92fdaeff6696
actuals:
  tokens: 32000
  tasks: 3
  commits: 2
metrics:
  completed: 2026-12-15
---

# Phase 8 Plan 07: CLI, reports and scenario gate Summary

`python3 -m xvpn_ad_sync run|explain` with exit codes 0-4, a text and a D-16 JSON report, an abort object for the Phase 9 alert path, escaping of all external text, and five scenario tests that map one-to-one to ROADMAP Phase 8 success criteria 1-5.

## What was built

- `cli.py`: `run` (`--config`, `--dry-run`, `--json`) and `explain <user>` (`--config`, `--json`); explain always calls `runner.run(..., dry_run=True)`. Exit codes: 0 ok (findings included), 1 unexpected (class name only; with `XVPN_AD_SYNC_DEBUG=1` a `traceback.print_exc`, no locals), 2 config error or SyncAbort stage config, 3 SyncAbort ad/panel (one stderr line `abort (<stage>): <message>; nothing was written`, with `--json` also the abort object on stdout), 4 failed write.
- `report.py`: `escape` (every Unicode category C* character becomes `\xNN`/`\uNNNN`), `render_text`, `render_json` (docstring documents the counter composition), `render_abort(stage, message, mode="dry-run")`, `find_decisions` (case-insensitive over sam, normalized name, current Panel username), `render_explain`/`explain_json` (squad reasons with nesting chains, Panel state with marker `name=` or "legacy, none", planned actions and reasons).
- `tests/unit/test_ad_sync_cli.py`: 19 tests (explain cases, run modes, exit codes, abort JSON, escape, fatal-stop warning, leak canary sweep over run/explain/abort/failed-write/debug traceback, subprocess smoke).
- `tests/unit/test_ad_sync_scenarios.py`: `test_sc1`..`test_sc5` through `cli.main` over the fake LDAP module (paging, nesting, CONNECT_ERROR, size limit, dropped paged control) and FakePanel.

## Verification

- `python3 -I -m unittest discover -s tests/unit -p 'test_ad_sync_*.py' -t .`: 229 tests OK.
- `bash scripts/check.sh` (with `.ansible` linked from the main checkout, removed afterwards): `check.sh: OK`, `unit: OK` present.
- All acceptance greps of the plan satisfied (`def main`==1, `dry_run=True`>=1, `EXIT_ABORT`>=2, `XVPN_AD_SYNC_DEBUG`==1, `print_exc`>=1, `def render_explain`==1, `mode="dry-run"`>=1, 5 `test_sc`).

## Deviations from Plan

**1. [Process] Commit split.** Tasks 1 and 2 were implemented together (the CLI and report were written whole), so one commit (d3a8d7b) holds both, including all of `test_ad_sync_cli.py`; Task 3 is its own commit (efcef72). `commits: 2` is the measured count.

**2. [Scope] explain omits AD `enabled` and `expires`.** The plan's explain description lists them, but `Decision` carries neither and `RunResult` holds no AD state; adding them would change `runner.py`/`model.py` (owned by 08-03/08-06, outside this plan's files). explain prints sam, guid, normalized name, groups with chains, Panel state, actions and reasons (a disabled AD user shows `disabled_in_ad` as reason). A follow-up may add an `ad` field to RunResult.

**3. [Naming] `explain_json`** instead of `render_explain_json`, so that the acceptance grep `def render_explain` stays at exactly 1.

No scenario failed: no gap against ROADMAP Phase 8 success criteria 1-5 was found.

## Known Stubs

None.

## Threat Flags

None. All output strings pass through `escape`; `RunResult.profiles` carries only names and id counts; no secret, shortUuid, subscriptionUrl or profile config reaches any output path (canary sweep, T-08-30).

## Self-Check: PASSED

- Files: `__main__.py`, `cli.py`, `report.py`, `test_ad_sync_cli.py`, `test_ad_sync_scenarios.py` present.
- Commits d3a8d7b and efcef72 in HEAD history.
