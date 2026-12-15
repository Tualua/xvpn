# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""One sync run: read both sides, validate, reconcile once, execute through the apply or dry-run executor.

Order of a run (RESEARCH Pattern 2, SAFE-01, SAFE-04, D-13):

1. read everything: AD, Panel squads, Panel users, Panel profiles (any failure is a SyncAbort, nothing written);
2. validate the Panel preconditions (squads exist, base squads have inbounds);
3. one reconcile call, shared by apply and dry-run;
4. execute the plan in plan order (delete, rename, create, disable, enable, update);
5. profile step: users re-read, each changed squads-mode profile re-read right before its single PATCH.

``run`` never catches SyncAbort: every abort reaches the caller unmodified.
"""
from dataclasses import dataclass, field

from . import config, directory, profiles as profiles_mod, reconcile
from .model import PanelState, SyncAbort
from .panel import PanelError

# Keys of the D-16 report counters. Composition (the Phase 9 webhook contract):
#   conflicts: findings of kind conflict, foreign_marker, duplicate_guid, rename_blocked, lan_only,
#              panel_renamed and held_manual (a record or name that needs an operator's look);
#   errors:    findings of kind name_invalid, name_collision, payload_invalid and clock_skew, plus every failed write;
#   skipped_expired and expire_clamped findings are informational: they are counted nowhere (findings list only);
#   a marker_name update adds to no counter. Outcomes of a rename fallback count like top-level enable/update.
COUNTER_KEYS = (
    "created", "renamed", "disabled", "enabled", "deleted", "squads_changed", "expire_changed",
    "profiles_patched", "conflicts", "errors",
)
CONFLICT_KINDS = ("conflict", "foreign_marker", "duplicate_guid", "rename_blocked", "lan_only", "panel_renamed",
                  "held_manual")
ERROR_KINDS = ("name_invalid", "name_collision", "payload_invalid", "clock_skew")
FATAL_STATUSES = (401, 403)
FATAL_CODES = ("TIMEOUT", "CONNECTION")
NOT_FREED = "target name not freed"
FATAL_PROFILE_WARNING = "profiles were not updated because of a fatal stop"
PROJECTED_WARNING = "dry-run: profile ids of users to be created are projected; the Panel assigns the real ids on apply"


@dataclass
class RunResult:
    mode: str
    plan: object
    outcomes: list = field(default_factory=list)
    profiles: list = field(default_factory=list)
    warnings: tuple = ()
    counters: dict = field(default_factory=dict)
    exit_class: str = "ok"


def _outcome(action, status, error=None, detail=""):
    return {"kind": action.kind, "username": action.username, "user_id": action.user_id, "status": status,
            "error": error, "reason": action.reason, "why": action.detail, "detail": detail}


def _is_fatal(exc):
    return exc.status in FATAL_STATUSES or exc.code in FATAL_CODES


def _error_text(exc):
    return "%s %s" % (exc.status, exc.code)


class DryRunExecutor(object):
    """Records what would happen; has no Panel client, so it cannot write."""

    def execute(self, action, panel_users_by_id):
        return _outcome(action, "planned")


class ApplyExecutor(object):
    """Performs the actions against the Panel; failures are outcomes, never exceptions.

    A fatal error (401, 403, timeout, connection) stops all further writes. The run-local deletion ledger holds
    only user ids of successful outcomes of kind ``delete``: a rename's DELETE never frees its old name.
    """

    def __init__(self, client):
        self.client = client
        self.fatal = False
        self.deleted = set()
        self._names = None
        self._names_src = None

    # -- helpers ---------------------------------------------------------------------------------------------
    def _holder(self, username, own_id, panel_users_by_id):
        if self._names_src is not panel_users_by_id:
            names = {}
            for user in panel_users_by_id.values():
                names.setdefault(user.username.casefold(), []).append(user.id)
            self._names, self._names_src = names, panel_users_by_id
        for uid in self._names.get(username.casefold(), ()):
            if uid != own_id:
                return uid
        return None

    def _name_not_freed(self, action, panel_users_by_id):
        """Name guard shared by create and rename: the holder of the target name must be deleted in this run."""
        holder = self._holder(action.payload["username"], action.user_id, panel_users_by_id)
        return holder is not None and holder not in self.deleted

    def _fail(self, action, exc, detail=""):
        if _is_fatal(exc):
            self.fatal = True
        return _outcome(action, "failed", _error_text(exc), detail)

    def _skip(self, action, why, detail=""):
        return _outcome(action, "skipped", why, detail)

    # -- action kinds ----------------------------------------------------------------------------------------
    def _create(self, action, panel_users_by_id):
        if self._name_not_freed(action, panel_users_by_id):
            return self._skip(action, NOT_FREED)
        try:
            user = self.client.create_user(action.payload)
        except PanelError as exc:
            return self._fail(action, exc)
        out = _outcome(action, "done")
        out["user_id"] = user.id
        return out

    def _disable(self, action, panel_users_by_id):
        current = panel_users_by_id[action.user_id].status
        try:  # stamp first: a crash between the calls leaves ACTIVE with off=, which the next run converges
            self.client.update_user(action.user_id, {"description": action.payload["description"]})
        except PanelError as exc:
            return self._fail(action, exc)
        try:
            self.client.disable_user(action.user_id, current)
        except PanelError as exc:
            return self._fail(action, exc)
        return _outcome(action, "done")

    def _enable(self, action, panel_users_by_id, detail=""):
        current = panel_users_by_id[action.user_id].status
        try:  # enable first, then clear off=: a crash between leaves ACTIVE with off=, cleared by the next run
            self.client.enable_user(action.user_id, current)
        except PanelError as exc:
            return self._fail(action, exc, detail)
        try:
            self.client.update_user(action.user_id, action.payload)
        except PanelError as exc:
            return self._fail(action, exc, detail)
        return _outcome(action, "done", detail=detail)

    def _update(self, action, panel_users_by_id, detail=""):
        try:
            self.client.update_user(action.user_id, action.payload)
        except PanelError as exc:
            return self._fail(action, exc, detail)
        return _outcome(action, "done", detail=detail)

    def _delete(self, action, panel_users_by_id):
        try:
            self.client.delete_user(action.user_id)
        except PanelError as exc:
            return self._fail(action, exc)
        self.deleted.add(action.user_id)
        return _outcome(action, "done")

    def _fallback(self, action, panel_users_by_id):
        """The rename did not happen and the old record still exists: apply what the guid would get were it held."""
        out = []
        for sub in action.fallback:
            if self.fatal:
                out.append(_outcome(sub, "skipped", "fatal stop", "rename fallback"))
                continue
            if sub.kind == "enable":
                out.append(self._enable(sub, panel_users_by_id, "rename fallback"))
            else:
                out.append(self._update(sub, panel_users_by_id, "rename fallback"))
        return out

    def _rename(self, action, panel_users_by_id):
        if self._name_not_freed(action, panel_users_by_id):
            out = self._skip(action, NOT_FREED)
            out["fallback"] = self._fallback(action, panel_users_by_id)
            return out
        try:
            self.client.delete_user(action.user_id)  # D-18: the only DELETE that reconcile did not plan as such
        except PanelError as exc:
            out = self._fail(action, exc)
            if not self.fatal:
                out["fallback"] = self._fallback(action, panel_users_by_id)
            return out
        try:
            user = self.client.create_user(action.payload)
        except PanelError as exc:
            return self._fail(action, exc)
        out = _outcome(action, "done")
        out["user_id"] = user.id
        return out

    def execute(self, action, panel_users_by_id):
        """Returns the outcome dict of the action; a rename that applied its fallback carries them in ``fallback``."""
        if self.fatal:
            return _outcome(action, "skipped", "fatal stop")
        if action.kind not in ("create", "rename", "disable", "enable", "update", "delete"):
            raise ValueError("unknown action kind %s" % action.kind)
        return getattr(self, "_" + action.kind)(action, panel_users_by_id)


def read_state(cfg, source, client):
    """Read AD and the Panel; any Panel read failure is an abort before the first write (SAFE-01)."""
    ad_state = directory.collect(source, cfg)
    try:
        squads = client.read_squads()
        users = client.read_users()
        profile_list = client.read_profiles()
    except PanelError as exc:
        raise SyncAbort("panel", "cannot read the Panel: %s" % exc)
    return ad_state, PanelState(users, squads), profile_list


def validate(cfg, panel_state):
    """Pre-write validation of the Panel side (D-03, D-04); raises SyncAbort stage panel."""
    wanted = []
    for group in tuple(cfg.vpn_groups) + tuple(cfg.squad_groups):
        for name in group.squads:
            if name not in panel_state.squads and name not in wanted:
                wanted.append(name)
    if wanted:
        raise SyncAbort(
            "panel",
            "squads not found in the Panel: %s; the sync never creates squads; create them in the Panel first"
            % ", ".join(wanted),
        )
    empty = []
    for group in cfg.vpn_groups:
        for name in group.squads:
            if panel_state.squads[name].inbound_count == 0 and name not in empty:
                empty.append(name)
    if empty:
        raise SyncAbort(
            "panel",
            "squads without inbounds: %s; users of this squad could not connect to any node" % ", ".join(empty),
        )


def _profile_entry(change, status, error=None):
    return {"uuid": change.uuid, "name": change.name, "changed": change.changed, "status": status,
            "added": dict(change.added), "removed": dict(change.removed), "warnings": list(change.warnings),
            "problems": list(change.problems), "error": error}


def _profile_step(client, profile_list, users, squads, apply, warnings, state):
    """Returns the list of profile entries. state is a dict updated with 'failed' and 'fatal'."""
    entries = []
    for change in profiles_mod.profile_changes(profile_list, users, squads):
        for text in change.warnings:
            warnings.append("profile %s: %s" % (change.name, text))
        for text in change.problems:
            warnings.append("profile %s: %s" % (change.name, text))
        if not change.changed:
            entries.append(_profile_entry(change, "unchanged"))
        elif change.problems:
            entries.append(_profile_entry(change, "blocked"))
        elif not apply:
            entries.append(_profile_entry(change, "planned"))
        elif state["fatal"]:
            entries.append(_profile_entry(change, "skipped", "fatal stop"))
        else:
            entries.append(_patch_profile(client, change, users, squads, state))
    return entries


def _patch_profile(client, change, users, squads, state):
    try:
        fresh = [p for p in client.read_profiles() if p["uuid"] == change.uuid]
        if not fresh:
            return _profile_entry(change, "unchanged")
        again = profiles_mod.profile_changes(fresh, users, squads)
        if not again or not again[0].changed:
            return _profile_entry(again[0] if again else change, "unchanged")
        if again[0].problems:
            return _profile_entry(again[0], "blocked")
        client.patch_profile(again[0].uuid, again[0].desired)
    except PanelError as exc:
        state["failed"] = True
        if _is_fatal(exc):
            state["fatal"] = True
        return _profile_entry(change, "failed", _error_text(exc))
    return _profile_entry(again[0], "patched")


def _has_projected_ids(panel_state, entries):
    real = set(str(u.id) for u in panel_state.users)
    for entry in entries:
        for ids in list(entry["added"].values()) + list(entry["removed"].values()):
            if any(i not in real for i in ids):
                return True
    return False


def _counters(plan, outcomes, entries):
    counters = dict((k, 0) for k in COUNTER_KEYS)
    kinds = {"create": "created", "rename": "renamed", "disable": "disabled", "enable": "enabled", "delete": "deleted"}
    for out in outcomes:
        if out["status"] in ("done", "planned"):
            if out["kind"] in kinds:
                counters[kinds[out["kind"]]] += 1
            if out["kind"] in ("enable", "update"):
                why = out.get("why") or ""
                if "squads_changed" in why:
                    counters["squads_changed"] += 1
                if "expire_changed" in why or "expire_clamped" in why:
                    counters["expire_changed"] += 1
        elif out["status"] == "failed":
            counters["errors"] += 1
    for entry in entries:
        if entry["status"] in ("patched", "planned"):
            counters["profiles_patched"] += 1
        elif entry["status"] == "failed":
            counters["errors"] += 1
    for finding in plan.findings:
        if finding.kind in CONFLICT_KINDS:
            counters["conflicts"] += 1
        elif finding.kind in ERROR_KINDS:
            counters["errors"] += 1
    return counters


def run(cfg, source, client, now, dry_run=False):
    apply = bool(cfg.apply) and not dry_run
    ad_state, panel_state, profile_list = read_state(cfg, source, client)
    validate(cfg, panel_state)
    users_by_id = dict((u.id, u) for u in panel_state.users)
    plan = reconcile.reconcile(ad_state, panel_state, now, cfg)
    warnings = list(ad_state.warnings)
    outcomes = []
    state = {"failed": False, "fatal": False}
    if apply:
        executor = ApplyExecutor(client)
        for action in plan.actions:
            out = executor.execute(action, users_by_id)
            outcomes.append(out)
            outcomes.extend(out.pop("fallback", ()))
        state["fatal"] = executor.fatal
        if executor.fatal:
            warnings.append(FATAL_PROFILE_WARNING)
            entries = []
        else:
            try:
                users = client.read_users()
            except PanelError as exc:
                state["failed"] = True
                warnings.append("profiles were not updated: cannot re-read users (%s)" % _error_text(exc))
                entries = []
            else:
                entries = _profile_step(client, profile_list, users, panel_state.squads, True, warnings, state)
            if state["fatal"]:
                warnings.append(FATAL_PROFILE_WARNING)
    else:
        executor = DryRunExecutor()
        for action in plan.actions:
            outcomes.append(executor.execute(action, users_by_id))
        projected = reconcile.project(panel_state, plan, now)
        entries = _profile_step(client, profile_list, projected.users, panel_state.squads, False, warnings, state)
        if _has_projected_ids(panel_state, entries):
            warnings.append(PROJECTED_WARNING)
    failed = state["failed"] or any(o["status"] == "failed" for o in outcomes)
    return RunResult(
        mode="apply" if apply else "dry-run", plan=plan, outcomes=outcomes, profiles=entries,
        warnings=tuple(warnings), counters=_counters(plan, outcomes, entries),
        exit_class="write_errors" if failed else "ok",
    )


def open_source(cfg):
    """A connected LDAP source with the bind password read from its secret file (the CLI closes it)."""
    source = directory.LdapDirectory(cfg, config.read_secret(cfg.bind_password_file))
    source.connect()
    return source
