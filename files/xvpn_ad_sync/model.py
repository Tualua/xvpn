# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Data model shared by every layer of the sync program (frozen interface of the wave-2 plans)."""
from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, Optional, Tuple


class SyncAbort(Exception):
    """The run cannot continue; stage is one of config, ad, panel."""

    def __init__(self, stage, message):
        Exception.__init__(self, "%s: %s" % (stage, message))
        self.stage = stage
        self.message = message


class ConfigError(ValueError):
    """The JSON config or a secret file is invalid."""


@dataclass(frozen=True)
class AdUser:
    guid: str
    sam: str
    dn: str
    dn_key: str
    enabled: bool
    expires: Any  # aware datetime or None (never)


@dataclass(frozen=True)
class AdState:
    users: Dict[str, AdUser]
    vpn: Dict[str, FrozenSet[str]]
    lan: Dict[str, FrozenSet[str]]
    chains: Dict[Tuple[str, str], Tuple[str, ...]]
    groups: Dict[str, str]
    warnings: Tuple[str, ...] = ()


@dataclass(frozen=True)
class Squad:
    uuid: str
    name: str
    inbound_count: int


@dataclass(frozen=True)
class PanelUser:
    """A Panel user as the sync sees it.

    shortUuid and subscriptionUrl are deliberately absent (D-15): they never enter the program, so they cannot leak.
    """

    id: int
    username: str
    status: str
    expire_at: Any  # aware datetime
    description: Optional[str]
    tag: Optional[str]
    squads: FrozenSet[str]


@dataclass(frozen=True)
class PanelState:
    users: Tuple[PanelUser, ...]
    squads: Dict[str, Squad]


@dataclass(frozen=True)
class Action:
    """kind: create, rename, disable, enable, update, delete. fallback is filled by plan 08-03 on rename."""

    kind: str
    username: str
    guid: Optional[str] = None
    user_id: Optional[int] = None
    payload: Optional[dict] = None
    reason: str = ""
    detail: str = ""
    fallback: tuple = ()


@dataclass(frozen=True)
class Finding:
    kind: str
    guid: Optional[str] = None
    username: Optional[str] = None
    detail: str = ""


@dataclass(frozen=True)
class Decision:
    key: str
    sam: Optional[str] = None
    username: Optional[str] = None
    panel_id: Optional[int] = None
    squads_why: Any = None
    state: str = ""
    actions: tuple = ()
    reasons: tuple = ()
    panel_username: Optional[str] = None  # the record's current Panel username (D-20: an admin may have edited it)


@dataclass(frozen=True)
class Plan:
    actions: tuple = ()
    findings: tuple = ()
    decisions: tuple = ()
