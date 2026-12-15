# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Pure computation of the desired squads-mode node profiles (ADS-08).

Only the user arrays of xvpn-lan:* rules are ever computed, and only through the shared lan_rules functions.
Warnings and problems carry rule tags and squad names, never config content (D-15).
"""
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from . import rules


@dataclass(frozen=True)
class ProfileChange:
    uuid: str
    name: str
    current: Any
    desired: Any
    changed: bool
    added: Dict[str, List[str]]
    removed: Dict[str, List[str]]
    warnings: Tuple[str, ...] = ()
    problems: Tuple[str, ...] = ()


def lan_users(panel_users):
    return [{"id": u.id, "activeInternalSquads": [{"uuid": s} for s in sorted(u.squads)]} for u in panel_users]


def _lan_rules_of(lr, config):
    """Ordered (base tag, rule) pairs of every xvpn-lan:* rule."""
    result = []
    for rule in (config.get("routing") or {}).get("rules") or []:
        tag = lr.rule_tag_squad(rule.get("ruleTag"))
        if tag is not None:
            result.append((tag, rule))
    return result


def _ids(lr, rule):
    user = rule.get("user")
    if not isinstance(user, list):
        return []
    return [u for u in user if u != lr.SENTINEL]


def _ids_by_tag(lr, config):
    ids = {}
    for tag, rule in _lan_rules_of(lr, config):
        ids.setdefault(tag, _ids(lr, rule))
    return ids


def desired_profile(lr, config, users, squads):
    """Return (desired config, warnings), or (None, []) for a profile that is not in squads mode.

    users: lan_users output; squads: PanelState.squads (name -> Squad).
    """
    pairs = _lan_rules_of(lr, config)
    if not pairs:
        return None, []
    by_tag = {}
    for name, squad in squads.items():
        try:
            by_tag.setdefault(lr.squad_tag(name), []).append(squad)
        except ValueError:
            continue
    first = {}
    for tag, rule in pairs:
        first.setdefault(tag, rule)
    lists = {}
    warnings = []
    for tag in first:
        found = by_tag.get(tag, [])
        if len(found) == 1:
            lists.update(lr.lan_user_rules(users, {tag: found[0].uuid}))
        else:
            lists[tag] = _ids(lr, first[tag])
            warnings.append(
                "rule %s%s: squad is %s in the Panel, the current list is kept"
                % (lr.RULE_TAG_PREFIX, tag, "missing" if not found else "ambiguous")
            )
    desired = lr.apply_user_lists(config, lists)
    unique = set()
    for _tag, rule in _lan_rules_of(lr, desired):
        unique.update(_ids(lr, rule))
    if len(unique) > lr.MEMBER_CEILING:
        warnings.append("%d unique LAN members exceed the ceiling of %d" % (len(unique), lr.MEMBER_CEILING))
    return desired, warnings


def _unpack(profile):
    if isinstance(profile, dict):
        return profile["uuid"], profile.get("name", ""), profile["config"]
    return profile


def profile_changes(profiles, users, squads):
    """profiles: iterable of (uuid, name, config) or dicts with those keys; users: PanelState.users."""
    lr = rules.load()
    lan = lan_users(users)
    result = []
    for profile in profiles:
        uuid, name, config = _unpack(profile)
        desired, warnings = desired_profile(lr, config, lan, squads)
        if desired is None:
            continue
        old = _ids_by_tag(lr, config)
        new = _ids_by_tag(lr, desired)
        added = {}
        removed = {}
        for tag in new:
            key = lr.RULE_TAG_PREFIX + tag
            plus = sorted(set(new[tag]) - set(old.get(tag, [])), key=int)
            minus = sorted(set(old.get(tag, [])) - set(new[tag]), key=int)
            if plus:
                added[key] = plus
            if minus:
                removed[key] = minus
        result.append(
            ProfileChange(
                uuid=uuid,
                name=name,
                current=config,
                desired=desired,
                changed=lr.normalize(desired) != lr.normalize(config),
                added=added,
                removed=removed,
                warnings=tuple(warnings),
                problems=tuple(lr.invariant_problems(desired)),
            )
        )
    return result
