# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Command line of the AD sync: ``run`` and ``explain <user>`` (ADOP-05, SAFE-04, D-13..D-16).

There is no option that enables writes: only the config key ``apply`` does, and ``--dry-run`` can only lower a run to
a dry-run. ``explain`` is always a dry-run and sends GET requests only.

Exit codes: 0 success (findings included), 1 unexpected exception, 2 config error, 3 abort before any write (stage ad
or panel), 4 at least one failed write.
"""
import argparse
import contextlib
import os
import sys
import traceback
from datetime import datetime, timezone

from . import config, panel, report, runner
from .model import ConfigError, SyncAbort

EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_CONFIG = 2
EXIT_ABORT = 3
EXIT_WRITE = 4
DEBUG_ENV = "XVPN_AD_SYNC_DEBUG"


def build_parser():
    parser = argparse.ArgumentParser(prog="xvpn_ad_sync", description="Synchronise AD users into the Remnawave Panel.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", allow_abbrev=False, help="reconcile AD and the Panel (writes only if the config says apply)")
    run.add_argument("--config", required=True, help="path of the JSON config")
    run.add_argument("--dry-run", action="store_true", help="never write, even if the config says apply true")
    run.add_argument("--json", action="store_true", help="print the report as one JSON object")
    explain = sub.add_parser("explain", allow_abbrev=False, help="show why a user has its squads and what the next run does")
    explain.add_argument("user", help="sAMAccountName or Panel username")
    explain.add_argument("--config", required=True, help="path of the JSON config")
    explain.add_argument("--json", action="store_true", help="print the answer as one JSON object")
    return parser


def _default_client(cfg):
    return panel.PanelClient(cfg.panel_url, config.read_secret(cfg.panel_token_file), timeout=cfg.panel_timeout,
                             ca_file=cfg.panel_ca_file)


def _resolve_now(now):
    if now is None:
        return datetime.now(timezone.utc)
    return now() if callable(now) else now


def _line(stream, text):
    stream.write(text + "\n")


def _abort(exc, args, mode, out, err):
    _line(err, "abort (%s): %s; nothing was written" % (report.escape(exc.stage), report.escape(exc.message)))
    if args.json:
        _line(out, report.render_abort(exc.stage, exc.message, mode))
    return EXIT_ABORT


def _execute(args, cfg, source, client, now, out):
    if args.command == "explain":
        result = runner.run(cfg, source, client, now, dry_run=True)
        if args.json:
            _line(out, report.explain_json(result, args.user))
        else:
            out.write(report.render_explain(result, args.user))
        return EXIT_OK
    result = runner.run(cfg, source, client, now, dry_run=args.dry_run)
    if args.json:
        _line(out, report.render_json(result))
    else:
        out.write(report.render_text(result))
    return EXIT_WRITE if result.exit_class == "write_errors" else EXIT_OK


def main(argv=None, source_factory=None, client_factory=None, now=None, stdout=None, stderr=None):
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    parser = build_parser()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else EXIT_CONFIG
    mode = "dry-run"
    source = None
    try:
        cfg = config.load_config(args.config)
        if args.command == "run" and cfg.apply and not args.dry_run:
            mode = "apply"
        client = (client_factory or _default_client)(cfg)
        source = (source_factory or runner.open_source)(cfg)
        return _execute(args, cfg, source, client, _resolve_now(now), out)
    except ConfigError as exc:
        _line(err, report.escape(exc))
        return EXIT_CONFIG
    except SyncAbort as exc:
        if exc.stage == "config":
            _line(err, report.escape(exc.message))
            return EXIT_CONFIG
        return _abort(exc, args, mode, out, err)
    except Exception as exc:  # noqa: BLE001 - the last line of defence: class name only, no message, no locals
        _line(err, "unexpected error: %s" % report.escape(type(exc).__name__))
        if os.environ.get(DEBUG_ENV) == "1":
            traceback.print_exc(file=err)
        return EXIT_UNEXPECTED
    finally:
        close = getattr(source, "close", None)
        if close is not None:
            try:
                close()
            except Exception:  # noqa: BLE001 - closing must never mask the result
                pass
