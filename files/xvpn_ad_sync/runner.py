# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""One sync run: read both sides, reconcile once, execute through the apply or dry-run executor (D-13, SAFE-04)."""
from dataclasses import dataclass, field

from . import directory, reconcile
from .model import PanelState
from .panel import PanelError


@dataclass
class RunResult:
    mode: str
    plan: object
    outcomes: list = field(default_factory=list)
    warnings: tuple = ()


def _outcome(action, status, error=None):
    return {"kind": action.kind, "username": action.username, "user_id": action.user_id, "status": status, "error": error}


class DryRunExecutor(object):
    """Records what would happen; has no Panel client, so it cannot write."""

    def execute(self, action, panel_users_by_id):
        return _outcome(action, "planned")


class ApplyExecutor(object):
    def __init__(self, client):
        self.client = client

    def execute(self, action, panel_users_by_id):
        if action.kind != "create":
            raise NotImplementedError("action kind %s is executed by plan 08-06" % action.kind)
        try:
            user = self.client.create_user(action.payload)
        except PanelError as exc:
            return _outcome(action, "failed", str(exc))
        out = _outcome(action, "done")
        out["user_id"] = user.id
        return out


def read_state(cfg, source, client):
    return directory.collect(source, cfg), PanelState(client.read_users(), client.read_squads())


def run(cfg, source, client, now, dry_run=False):
    apply = bool(cfg.apply) and not dry_run
    ad_state, panel_state = read_state(cfg, source, client)
    users_by_id = dict((u.id, u) for u in panel_state.users)
    plan = reconcile.reconcile(ad_state, panel_state, now, cfg)
    executor = ApplyExecutor(client) if apply else DryRunExecutor()
    outcomes = [executor.execute(action, users_by_id) for action in plan.actions]
    return RunResult(mode="apply" if apply else "dry-run", plan=plan, outcomes=outcomes, warnings=ad_state.warnings)
