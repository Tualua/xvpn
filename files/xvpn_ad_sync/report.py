# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Text and JSON reports of a run and the explain view (ADOP-05, D-14, D-15, D-16).

Nothing here can print a secret by construction: the model holds no shortUuid, subscriptionUrl or profile config, and
the profile entries of a RunResult carry only names and id counts. Every string that originates in AD or in the Panel
goes through ``escape`` so that control characters cannot reach a terminal or a log line (RESEARCH Pitfall 8).
"""
import json
import unicodedata

from .runner import COUNTER_KEYS

NOT_FOUND = "not found: %s (not returned by the AD read, no Panel user)"


def escape(text):
    """Every control or format character (Unicode category C*) becomes \\xNN, \\uNNNN or \\UNNNNNNNN."""
    out = []
    for char in str(text):
        if unicodedata.category(char).startswith("C"):
            code = ord(char)
            if code <= 0xFF:
                out.append("\\x%02x" % code)
            elif code <= 0xFFFF:
                out.append("\\u%04x" % code)
            else:
                out.append("\\U%08x" % code)
        else:
            out.append(char)
    return "".join(out)


def _opt(value):
    return None if value is None else escape(value)


# -- run report ------------------------------------------------------------------------------------------------
def _action_dict(out):
    return {
        "kind": escape(out["kind"]), "username": _opt(out["username"]), "user_id": out["user_id"],
        "status": escape(out["status"]), "error": _opt(out.get("error")), "reason": _opt(out.get("reason")),
        "why": _opt(out.get("why")), "detail": _opt(out.get("detail")),
    }


def _finding_dict(finding):
    return {"kind": escape(finding.kind), "guid": _opt(finding.guid), "username": _opt(finding.username),
            "detail": _opt(finding.detail)}


def _profile_dict(entry):
    return {
        "uuid": escape(entry["uuid"]), "name": escape(entry["name"]), "changed": bool(entry["changed"]),
        "status": escape(entry["status"]), "error": _opt(entry.get("error")),
        "added": dict((escape(k), len(v)) for k, v in sorted(entry["added"].items())),
        "removed": dict((escape(k), len(v)) for k, v in sorted(entry["removed"].items())),
    }


def _report_dict(result):
    counters = dict((key, int(result.counters.get(key, 0))) for key in COUNTER_KEYS)
    return {
        "mode": escape(result.mode),
        "exit_class": escape(result.exit_class),
        "counters": counters,
        "actions": [_action_dict(o) for o in result.outcomes],
        "findings": [_finding_dict(f) for f in result.plan.findings],
        "profiles": [_profile_dict(p) for p in result.profiles],
        "warnings": [escape(w) for w in result.warnings],
    }


def render_json(result):
    """The D-16 report as one JSON object (sorted keys).

    Keys: mode (apply | dry-run), exit_class (ok | write_errors; an abort uses ``render_abort``), counters, actions,
    findings, profiles, warnings. Counter composition (the Phase 9 webhook contract, copied from runner.COUNTER_KEYS):

    - created, renamed, disabled, enabled, deleted: actions with status done (apply) or planned (dry-run);
    - squads_changed, expire_changed: enable/update actions whose reasons name them (expire_clamped counts as
      expire_changed);
    - profiles_patched: profiles patched (apply) or planned to be patched (dry-run);
    - conflicts: findings conflict, foreign_marker, duplicate_guid, rename_blocked, lan_only, panel_renamed and
      held_manual (panel_renamed and held_manual are included);
    - errors: findings name_invalid, name_collision, payload_invalid and clock_skew, plus every failed write
      (clock_skew is included);
    - skipped_expired and expire_clamped findings are informational: they are listed in findings only.
    """
    return json.dumps(_report_dict(result), sort_keys=True)


def render_abort(stage, message, mode="dry-run"):
    """The JSON object of an abort before writes (exit_class abort): D-16 keys with zero counters plus stage, message."""
    data = {
        "mode": escape(mode),
        "exit_class": "abort",
        "counters": dict((key, 0) for key in COUNTER_KEYS),
        "actions": [], "findings": [], "profiles": [], "warnings": [],
        "stage": escape(stage),
        "message": escape(message),
    }
    return json.dumps(data, sort_keys=True)


def _counts(mapping):
    return " ".join("%s +%d -%d" % (escape(k), a, r) for k, a, r in mapping)


def render_text(result):
    report = _report_dict(result)
    lines = ["mode: %s" % report["mode"], "exit class: %s" % report["exit_class"]]
    lines.append("counters: " + " ".join("%s=%d" % (k, report["counters"][k]) for k in COUNTER_KEYS))
    lines.append("actions:" + ("" if report["actions"] else " none"))
    for act in report["actions"]:
        line = "  [%s] %s %s" % (act["status"], act["kind"], act["username"])
        if act["user_id"] is not None:
            line += " (id %s)" % act["user_id"]
        if act["reason"]:
            line += " reason=%s" % act["reason"]
        if act["why"] and act["why"] != act["reason"]:
            line += " (%s)" % act["why"]
        if act["detail"]:
            line += " [%s]" % act["detail"]
        if act["error"]:
            line += " error=%s" % act["error"]
        lines.append(line)
    lines.append("findings:" + ("" if report["findings"] else " none"))
    for find in report["findings"]:
        line = "  %s" % find["kind"]
        if find["username"]:
            line += " %s" % find["username"]
        if find["guid"]:
            line += " guid=%s" % find["guid"]
        if find["detail"]:
            line += ": %s" % find["detail"]
        lines.append(line)
    lines.append("profiles:" + ("" if report["profiles"] else " none"))
    for prof in report["profiles"]:
        tags = sorted(set(prof["added"]) | set(prof["removed"]))
        change = _counts((t, prof["added"].get(t, 0), prof["removed"].get(t, 0)) for t in tags)
        line = "  %s: %s" % (prof["name"], prof["status"])
        if change:
            line += "; " + change
        if prof["error"]:
            line += " error=%s" % prof["error"]
        lines.append(line)
    lines.append("warnings:" + ("" if report["warnings"] else " none"))
    for text in report["warnings"]:
        lines.append("  " + text)
    return "\n".join(lines) + "\n"


# -- explain ---------------------------------------------------------------------------------------------------
def find_decisions(result, user):
    """Decisions whose AD name, normalized Panel name or current Panel username equals ``user`` (case-insensitive)."""
    wanted = str(user).casefold()
    found = []
    for decision in result.plan.decisions:
        names = (decision.sam, decision.username, decision.panel_username)
        if any(n is not None and n.casefold() == wanted for n in names):
            found.append(decision)
    return found


def _why_dict(decision):
    out = {}
    for squad, groups in sorted((decision.squads_why or {}).items()):
        out[escape(squad)] = [{"group": escape(dn), "chain": [escape(c) for c in chain]} for dn, chain in groups]
    return out


def _decision_dict(decision):
    return {
        "key": escape(decision.key), "sam": _opt(decision.sam), "username": _opt(decision.username),
        "panel_username": _opt(decision.panel_username), "panel_id": decision.panel_id,
        "state": escape(decision.state), "squads": _why_dict(decision),
        "actions": [{"kind": escape(a.kind), "username": escape(a.username), "user_id": a.user_id,
                     "reason": escape(a.reason), "detail": escape(a.detail)} for a in decision.actions],
        "reasons": [escape(r) for r in decision.reasons],
    }


def explain_dict(result, user):
    decisions = find_decisions(result, user)
    return {"user": escape(user), "found": bool(decisions), "decisions": [_decision_dict(d) for d in decisions]}


def explain_json(result, user):
    return json.dumps(explain_dict(result, user), sort_keys=True)


def render_explain(result, user):
    data = explain_dict(result, user)
    if not data["found"]:
        return NOT_FOUND % escape(user) + "\n"
    lines = []
    for dec in data["decisions"]:
        lines.append("user: %s" % (dec["sam"] or dec["username"] or dec["key"]))
        if not dec["key"].startswith("panel:"):
            ident = "  AD: sam=%s guid=%s" % (dec["sam"], dec["key"])
            ident += " panel name=%s" % dec["username"] if dec["username"] else ""
            lines.append(ident)
        if dec["panel_username"] is not None:
            lines.append("  Panel username: %s" % dec["panel_username"])
        if dec["panel_id"] is not None:
            lines.append("  Panel: %s" % dec["state"])
        else:
            lines.append("  state: %s" % dec["state"])
        if dec["squads"]:
            lines.append("  squads granted by:")
            for squad, groups in sorted(dec["squads"].items()):
                for grp in groups:
                    chain = " -> ".join(grp["chain"]) if grp["chain"] else grp["group"]
                    lines.append("    %s: group %s via %s" % (squad, grp["group"], chain))
        else:
            lines.append("  squads granted by: none")
        if dec["actions"]:
            lines.append("  next run would:")
            for act in dec["actions"]:
                line = "    %s %s" % (act["kind"], act["username"])
                if act["user_id"] is not None:
                    line += " (id %s)" % act["user_id"]
                line += " reason=%s" % act["reason"]
                if act["detail"]:
                    line += " [%s]" % act["detail"]
                lines.append(line)
        else:
            lines.append("  next run would: no action")
        if dec["reasons"]:
            lines.append("  reasons:")
            for text in dec["reasons"]:
                lines.append("    " + text)
    return "\n".join(lines) + "\n"
