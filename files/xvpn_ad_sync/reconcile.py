# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Pure reconcile core: AD state + Panel state -> Plan. No I/O and no clock (``now`` is an argument).

Evaluation order for one guid (D-05, D-06, D-18, D-20):

1. ownership (tag AD_SYNC and strict marker; foreign markers and duplicate guids are excluded);
2. the D-05 freeze (invalid or colliding AD name of a present user: the existing record is left as it is);
3. lifecycle (leaver: disable, term delete; returning user: enable; held_manual);
4. naming (marker name= against the AD name: marker_name update, panel_renamed, rename or held rename);
5. squads and expireAt alignment, merged into one PATCH per record.
"""
from dataclasses import replace
from datetime import timedelta, timezone

from .model import Action, Decision, Finding, Plan, PanelState, PanelUser
from .names import (
    AD_SYNC_TAG,
    FAR_FUTURE,
    USERNAME_RE,
    format_marker,
    panel_iso,
    panel_username,
    parse_marker,
    parse_panel_iso,
)

CLAMP = timedelta(seconds=60)
KIND_ORDER = ("delete", "rename", "create", "disable", "enable", "update")
DISABLED = "DISABLED"


def _sec(dt):
    """Whole-second UTC instant: the precision of everything the Panel stores."""
    return dt.astimezone(timezone.utc).replace(microsecond=0)


def _group_squads(cfg):
    by_key = {}
    for group in tuple(cfg.vpn_groups) + tuple(cfg.squad_groups):
        by_key.setdefault(group.key, set()).update(group.squads)
    return by_key


def managed_squads(cfg, squads):
    """Uuids of every squad named in vpn_groups or squad_groups; unknown names contribute nothing."""
    names = set()
    for group in tuple(cfg.vpn_groups) + tuple(cfg.squad_groups):
        names.update(group.squads)
    return set(squads[name].uuid for name in names if name in squads)


def desired_squads(guid, ad, cfg, squads):
    """Sorted squad uuids of a user: union of the squads of all its VPN and LAN groups (D-04)."""
    by_key = _group_squads(cfg)
    names = set()
    for key in set(ad.vpn.get(guid, ())) | set(ad.lan.get(guid, ())):
        names.update(by_key.get(key, ()))
    return sorted(squads[name].uuid for name in names if name in squads)


def post_payload_problems(payload, now, known_squad_uuids):
    """The POST gate: names of the payload fields the Panel would refuse or that break the sync's own invariants."""
    bad = []
    username = payload.get("username")
    if not isinstance(username, str) or not USERNAME_RE.fullmatch(username):
        bad.append("username")
    if payload.get("tag") != AD_SYNC_TAG:
        bad.append("tag")
    marker = parse_marker(payload.get("description"))
    if marker is None or marker.off is not None or marker.name is None or marker.name != username:
        bad.append("description")
    try:
        later = _sec(parse_panel_iso(payload.get("expireAt"))) > _sec(now)
    except (ValueError, TypeError):
        later = False
    if not later:
        bad.append("expireAt")
    squads = payload.get("activeInternalSquads")
    if not isinstance(squads, (list, tuple)) or any(s not in known_squad_uuids for s in squads):
        bad.append("activeInternalSquads")
    return tuple(bad)


class _Ctx(object):
    def __init__(self, ad, panel, now, cfg):
        self.ad, self.panel, self.now, self.cfg = ad, panel, now, cfg
        self.now_s = _sec(now)
        self.managed = managed_squads(cfg, panel.squads)
        self.known = set(s.uuid for s in panel.squads.values())

    def desired(self, guid):
        return set(desired_squads(guid, self.ad, self.cfg, self.panel.squads))

    def align_expire(self, ad_user, cur):
        """E1-E3 for an existing record: (iso or None, expire_clamped or None)."""
        want = ad_user.expires or FAR_FUTURE
        if _sec(want) > self.now_s:
            return (panel_iso(want) if _sec(want) != _sec(cur) else None), None
        if _sec(cur) > self.now_s + CLAMP:
            return panel_iso(self.now_s + CLAMP), "expire_clamped"
        return None, None

    def rename_expire(self, ad_user, cur):
        """expireAt of a rename POST: always strictly later than now at whole-second precision."""
        want = ad_user.expires or FAR_FUTURE
        if _sec(want) > self.now_s:
            return panel_iso(want), None
        if self.now_s < _sec(cur) <= self.now_s + CLAMP:
            return panel_iso(cur), None
        return panel_iso(self.now_s + CLAMP), "expire_clamped"


def _held_guid_actions(ctx, rec, marker, ad_user, name_target):
    """The per-guid actions on the record's current id (enable or update, merged into one PATCH).

    The same helper builds the plan actions of a held rename and the `fallback` of an emitted one, so a
    reconcile-held rename and an executor-skipped rename write the same thing (ADS-05, D-06, D-18).
    Returns (actions, findings).
    """
    guid = marker.guid
    payload, reasons, findings = {}, [], []
    if marker.off is not None and rec.status != DISABLED:
        reasons.append("stale_off")
    if name_target != marker.name:
        reasons.append("marker_name")
    if marker.off is not None or name_target != marker.name:
        payload["description"] = format_marker(guid, name_target)
    squads = (set(rec.squads) - ctx.managed) | ctx.desired(guid)
    if squads != set(rec.squads):
        payload["activeInternalSquads"] = sorted(squads)
        reasons.append("squads_changed")
    expire, clamp = ctx.align_expire(ad_user, rec.expire_at)
    if expire is not None:
        payload["expireAt"] = expire
        reasons.append("expire_clamped" if clamp else "expire_changed")
        if clamp:
            findings.append(Finding("expire_clamped", guid=guid, username=rec.username,
                                    detail="AD account expired, Panel expireAt moved to now + 60 s"))
    if rec.status == DISABLED:
        payload["description"] = format_marker(guid, name_target)
        reasons.insert(0, "returned")
        kind = "enable"
    elif payload:
        kind = "update"
    else:
        return (), ()
    return (Action(kind, rec.username, guid=guid, user_id=rec.id, payload=payload, reason=reasons[0],
                   detail=",".join(reasons)),), tuple(findings)


def _rename_decision(ctx, rec, marker, ad_user, expected, holder, freed):
    """Decide the naming of one present, owned, unfrozen, not held_manual record (D-18, D-20).

    Truth table (marker name= is the only trigger, the Panel username never is):

    marker name=   Panel username      target name        result
    -------------  ------------------  -----------------  --------------------------------------------------
    None (legacy)  any                 any                ("marker_name", None): update writes name=expected
    == expected    == marker name      -                  ("none", None)
    == expected    != marker name      -                  ("panel_renamed", None): finding, username untouched
    != expected    equals expected     -                  ("marker_name", None): update, no DELETE (casefold)
                   (casefold)
    != expected    other               held by a record   ("held", finding rename_blocked): holder id named
                                       not deleted here
    != expected    other               free, payload      ("held", finding payload_invalid): gate failed
                                       fails the POST gate
    != expected    other               free, gate ok      ("rename", payload): DELETE old id + POST new

    A target name is free only when no Panel user holds it (casefold) or its holder is removed by a
    term_expired delete of the same plan (`freed`); a rename never frees a name. The rename payload carries
    the full target state of the guid; its expireAt is always strictly later than now at whole seconds:
    the AD value when later than now, otherwise the old Panel value only if it lies in (now, now + 60 s] at
    whole seconds (an old value at now + 0.5 s serializes to now and is replaced), else now + 60 s with an
    expire_clamped finding.

    Returns (verdict, data) where data is the payload for "rename", a Finding for "held", else None.
    """
    guid = marker.guid
    if marker.name is None:
        return "marker_name", None
    if marker.name == expected:
        return ("none", None) if rec.username == marker.name else ("panel_renamed", None)
    if rec.username.casefold() == expected:
        return "marker_name", None
    if holder is not None and holder.id not in freed:
        return "held", Finding("rename_blocked", guid=guid, username=expected,
                               detail="target name held by Panel user id %s" % holder.id)
    expire, clamp = ctx.rename_expire(ad_user, rec.expire_at)
    payload = {
        "username": expected,
        "expireAt": expire,
        "tag": AD_SYNC_TAG,
        "description": format_marker(guid, expected),
        "activeInternalSquads": sorted((set(rec.squads) - ctx.managed) | ctx.desired(guid)),
    }
    problems = post_payload_problems(payload, ctx.now, ctx.known)
    if problems:
        return "held", Finding("payload_invalid", guid=guid, username=expected,
                               detail="rename payload fails the POST gate: %s" % ", ".join(problems))
    clamp_finding = None
    if clamp:
        clamp_finding = Finding("expire_clamped", guid=guid, username=expected,
                                detail="AD account expired, new record expireAt set to now + 60 s")
    return "rename", (payload, clamp_finding)


def _state_text(rec, marker, ctx):
    by_uuid = dict((s.uuid, s.name) for s in ctx.panel.squads.values())
    names = sorted(by_uuid.get(u, u) for u in rec.squads)
    return "id=%s status=%s tag=%s squads=%s name=%s off=%s" % (
        rec.id, rec.status, rec.tag, ",".join(names) or "none",
        (marker.name if marker.name is not None else "legacy, none"),
        (marker.off.strftime("%Y-%m-%dT%H:%M:%SZ") if marker.off else "none"))


def reconcile(ad, panel, now, cfg):
    ctx = _Ctx(ad, panel, now, cfg)
    actions, findings = [], []
    notes = {}  # panel id -> list of text, for Decisions of Panel-only users

    # --- ownership -----------------------------------------------------------------------------
    users = sorted(panel.users, key=lambda u: u.id)
    by_name, owned, markers, foreign = {}, {}, {}, set()
    for user in users:
        by_name.setdefault(user.username.casefold(), []).append(user)
        if user.tag != AD_SYNC_TAG:
            continue
        marker = parse_marker(user.description)
        if marker is None:
            foreign.add(user.id)
            findings.append(Finding("foreign_marker", username=user.username,
                                    detail="Panel user id %s has the AD_SYNC tag but no valid marker" % user.id))
            notes.setdefault(user.id, []).append("foreign_marker: AD_SYNC tag without a valid marker")
            continue
        markers[user.id] = marker
        owned.setdefault(marker.guid, []).append(user)
    dup = set(g for g, recs in owned.items() if len(recs) > 1)
    for guid in sorted(dup):
        ids = ",".join(str(r.id) for r in owned[guid])
        findings.append(Finding("duplicate_guid", guid=guid, username=owned[guid][0].username,
                                detail="several AD_SYNC records carry this guid: ids %s" % ids))

    def holder_of(name):
        found = by_name.get(name.casefold())
        return found[0] if found else None

    # --- AD side: present users, expected names, freeze ------------------------------------------
    present = set(g for g in ad.vpn if g in ad.users and ad.users[g].enabled)
    expected, by_expected = {}, {}
    for guid in sorted(present):
        name = panel_username(ad.users[guid].sam)
        expected[guid] = name
        if name is not None:
            by_expected.setdefault(name, []).append(guid)
    frozen = set()
    for guid in sorted(present):
        name = expected[guid]
        if name is None:
            frozen.add(guid)
            findings.append(Finding("name_invalid", guid=guid, username=None, detail=ad.users[guid].sam))
        elif len(by_expected[name]) > 1:
            frozen.add(guid)
            findings.append(Finding("name_collision", guid=guid, username=name,
                                    detail="claimed by %d AD users" % len(by_expected[name])))
    for guid in sorted(ad.lan):
        user = ad.users.get(guid)
        if guid not in ad.vpn and user is not None and user.enabled and guid not in owned:
            findings.append(Finding("lan_only", guid=guid, username=panel_username(user.sam),
                                    detail="member of a LAN group without any VPN group"))

    # --- lifecycle of records whose guid is not present --------------------------------------------
    deletes, freed = {}, set()
    for guid in sorted(owned):
        if guid in dup or guid in present:
            continue
        rec = owned[guid][0]
        marker = markers[rec.id]
        ad_user = ad.users.get(guid)
        if rec.status != DISABLED:
            reason = "disabled_in_ad" if ad_user is not None and not ad_user.enabled else "left_groups"
            actions.append(Action("disable", rec.username, guid=guid, user_id=rec.id,
                                  payload={"description": format_marker(guid, marker.name, now)},
                                  reason=reason, detail="status %s, off stamped" % rec.status))
        elif marker.off is None:
            findings.append(Finding("held_manual", guid=guid, username=rec.username,
                                    detail="disabled in the Panel without off=, left alone"))
        elif marker.off > now:
            findings.append(Finding("clock_skew", guid=guid, username=rec.username,
                                    detail="off= lies in the future, no delete"))
        elif cfg.delete_after_days > 0 and now >= marker.off + timedelta(days=cfg.delete_after_days):
            deletes[guid] = Action("delete", rec.username, guid=guid, user_id=rec.id, reason="term_expired",
                                   detail="disabled since %s" % marker.off.strftime("%Y-%m-%dT%H:%M:%SZ"))
            freed.add(rec.id)
    actions.extend(deletes.values())

    # --- present users ------------------------------------------------------------------------------
    for guid in sorted(present):
        if guid in dup or guid in frozen:
            continue
        ad_user = ad.users[guid]
        name = expected[guid]
        recs = owned.get(guid)
        if not recs:
            _create(ctx, guid, ad_user, name, holder_of(name), freed, actions, findings, notes, markers)
            continue
        rec, marker = recs[0], markers[recs[0].id]
        if rec.status == DISABLED and marker.off is None:
            findings.append(Finding("held_manual", guid=guid, username=rec.username,
                                    detail="disabled in the Panel without off=, left alone"))
            continue
        verdict, data = _rename_decision(ctx, rec, marker, ad_user, name, holder_of(name), freed)
        if verdict == "panel_renamed":
            findings.append(Finding("panel_renamed", guid=guid, username=rec.username,
                                    detail="Panel user id %s is named %s, marker name= is %s" % (rec.id, rec.username, marker.name)))
        if verdict == "rename":
            payload, clamp_finding = data
            held, _ = _held_guid_actions(ctx, rec, marker, ad_user, marker.name)
            actions.append(Action("rename", name, guid=guid, user_id=rec.id, payload=payload,
                                  reason="renamed_in_ad", detail="%s -> %s" % (rec.username, name), fallback=held))
            if clamp_finding is not None:
                findings.append(clamp_finding)
            continue
        if verdict == "held":
            findings.append(data)
            holder = holder_of(name)
            if data.kind == "rename_blocked" and holder is not None and holder.id not in markers:
                notes.setdefault(holder.id, []).append("blocks the rename of guid %s to %s" % (guid, name))
            name_target = marker.name
        elif verdict == "marker_name":
            name_target = name
        else:
            name_target = marker.name
        held_actions, held_findings = _held_guid_actions(ctx, rec, marker, ad_user, name_target)
        actions.extend(held_actions)
        findings.extend(held_findings)

    actions.sort(key=lambda a: (KIND_ORDER.index(a.kind), a.username, a.user_id or 0))
    findings.sort(key=lambda f: (f.kind, f.guid or "", f.username or "", f.detail))
    decisions = _decisions(ctx, owned, markers, dup, present, expected, actions, findings, notes)
    return Plan(actions=tuple(actions), findings=tuple(findings), decisions=decisions)


def _create(ctx, guid, ad_user, name, holder, freed, actions, findings, notes, markers):
    if holder is not None and holder.id not in freed:
        detail = "name held by Panel user id %s" % holder.id
        if holder.id in markers:
            detail += " (owned by guid %s)" % markers[holder.id].guid
        else:
            notes.setdefault(holder.id, []).append("blocks the creation for AD user %s" % ad_user.sam)
        findings.append(Finding("conflict", guid=guid, username=name, detail=detail))
        return
    expire = panel_iso(ad_user.expires or FAR_FUTURE)
    if _sec(parse_panel_iso(expire)) <= ctx.now_s:
        findings.append(Finding("skipped_expired", guid=guid, username=name, detail="AD account already expired"))
        return
    payload = {
        "username": name,
        "expireAt": expire,
        "tag": AD_SYNC_TAG,
        "description": format_marker(guid, name),
        "activeInternalSquads": desired_squads(guid, ctx.ad, ctx.cfg, ctx.panel.squads),
    }
    problems = post_payload_problems(payload, ctx.now, ctx.known)
    if problems:
        findings.append(Finding("payload_invalid", guid=guid, username=name,
                                detail="create payload fails the POST gate: %s" % ", ".join(problems)))
        return
    actions.append(Action("create", name, guid=guid, payload=payload, reason="in_vpn_group"))


def _squads_why(ctx, guid):
    why = {}
    for group in tuple(ctx.cfg.vpn_groups) + tuple(ctx.cfg.squad_groups):
        if group.key in ctx.ad.vpn.get(guid, ()) or group.key in ctx.ad.lan.get(guid, ()):
            chain = tuple(ctx.ad.chains.get((guid, group.key), ()))
            for squad in group.squads:
                why.setdefault(squad, []).append((group.dn, chain))
    return dict((k, tuple(v)) for k, v in why.items())


def _decisions(ctx, owned, markers, dup, present, expected, actions, findings, notes):
    out = {}
    by_guid_actions, by_guid_findings = {}, {}
    for action in actions:
        by_guid_actions.setdefault(action.guid, []).append(action)
    for finding in findings:
        by_guid_findings.setdefault(finding.guid, []).append(finding)
    configured = set(ctx.ad.vpn) | set(ctx.ad.lan)
    for guid in sorted(set(ctx.ad.users) | set(owned)):
        ad_user = ctx.ad.users.get(guid)
        recs = owned.get(guid, [])
        acts = tuple(by_guid_actions.get(guid, ()))
        reasons = tuple(a.reason for a in acts) + tuple("%s: %s" % (f.kind, f.detail) for f in by_guid_findings.get(guid, ()))
        if recs:
            rec = recs[0]
            state = _state_text(rec, markers[rec.id], ctx) if len(recs) == 1 else "duplicate records: ids %s" % ",".join(str(r.id) for r in recs)
            panel_id, panel_name = rec.id, rec.username
        elif guid not in configured:
            state, panel_id, panel_name = "outside configured groups, no action", None, None
        else:
            state, panel_id, panel_name = "absent", None, None
        out[guid] = Decision(
            key=guid,
            sam=ad_user.sam if ad_user is not None else None,
            username=expected.get(guid) or (panel_username(ad_user.sam) if ad_user is not None else None) or panel_name,
            panel_id=panel_id,
            squads_why=_squads_why(ctx, guid) if guid in present else {},
            state=state,
            actions=acts,
            reasons=reasons,
            panel_username=panel_name,
        )
    for user in sorted(ctx.panel.users, key=lambda u: u.id):
        if user.id in markers or user.id not in notes:
            continue
        out["panel:%d" % user.id] = Decision(
            key="panel:%d" % user.id, username=user.username, panel_id=user.id, squads_why={},
            state="id=%s status=%s tag=%s" % (user.id, user.status, user.tag),
            reasons=tuple(notes[user.id]), panel_username=user.username)
    return tuple(out[k] for k in sorted(out))


def project(panel, plan, now):
    """Post-apply projection of a plan onto a PanelState (idempotence checks, dry-run profiles).

    `fallback` is ignored: the projection assumes every rename lands.
    """
    users = dict((u.id, u) for u in panel.users)
    next_id = max(users) + 1 if users else 1
    for action in plan.actions:
        payload = action.payload or {}
        if action.kind == "delete":
            users.pop(action.user_id, None)
        elif action.kind in ("create", "rename"):
            if action.kind == "rename":
                users.pop(action.user_id, None)
            users[next_id] = PanelUser(
                id=next_id, username=payload["username"], status="ACTIVE",
                expire_at=parse_panel_iso(payload["expireAt"]), description=payload["description"],
                tag=payload["tag"], squads=frozenset(payload["activeInternalSquads"]))
            next_id += 1
        else:
            old = users.get(action.user_id)
            if old is None:
                continue
            changes = {}
            if "description" in payload:
                changes["description"] = payload["description"]
            if "activeInternalSquads" in payload:
                changes["squads"] = frozenset(payload["activeInternalSquads"])
            if "expireAt" in payload:
                changes["expire_at"] = parse_panel_iso(payload["expireAt"])
            if action.kind == "disable":
                changes["status"] = DISABLED
            elif action.kind == "enable":
                changes["status"] = "ACTIVE"
            users[old.id] = replace(old, **changes)
    return PanelState(users=tuple(users[k] for k in sorted(users)), squads=panel.squads)
