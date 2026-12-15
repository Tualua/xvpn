# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Strict JSON config of the sync program (D-02, D-04, D-13, D-16). Secrets are paths, never values."""
import json
import os
from dataclasses import dataclass
from urllib.parse import urlparse

from .model import ConfigError
from .names import normalize_dn

TOP_KEYS = ("ldap", "panel", "vpn_groups", "squad_groups", "delete_after_days", "apply")
LDAP_KEYS = ("uri", "ca_file", "bind_dn", "bind_password_file", "base_dn", "user_search_base", "page_size", "timeout")
PANEL_KEYS = ("url", "token_file", "ca_file", "timeout")


@dataclass(frozen=True)
class GroupMap:
    dn: str
    key: str
    squads: tuple


@dataclass(frozen=True)
class SyncConfig:
    ldap_uri: str
    ldap_ca_file: str
    bind_dn: str
    bind_password_file: str
    base_dn: str
    user_search_base: str
    page_size: int
    ldap_timeout: int
    panel_url: str
    panel_token_file: str
    panel_ca_file: object
    panel_timeout: int
    vpn_groups: tuple
    squad_groups: tuple
    delete_after_days: int
    apply: bool


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _section(data, name, allowed):
    section = data.get(name)
    if not isinstance(section, dict):
        raise ConfigError("config: %s must be an object" % name)
    for key in section:
        if key not in allowed:
            raise ConfigError("config: unknown key %s.%s" % (name, key))
    return section


def _string(section, prefix, key, required=True, default=None):
    if key not in section:
        if required:
            raise ConfigError("config: %s.%s is required" % (prefix, key))
        return default
    value = section[key]
    if not isinstance(value, str) or not value.strip():
        raise ConfigError("config: %s.%s must be a non-empty string" % (prefix, key))
    return value


def _ranged(section, prefix, key, default, low, high):
    if key not in section:
        return default
    value = section[key]
    if not _is_int(value) or not low <= value <= high:
        raise ConfigError("config: %s.%s must be an integer from %d to %d" % (prefix, key, low, high))
    return value


def _dn(text, where):
    try:
        return normalize_dn(text)
    except ValueError as exc:
        raise ConfigError("config: %s is not a valid DN: %s" % (where, exc))


def _group_map(value, name, required):
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise ConfigError("config: %s must be an object mapping group DN to a list of squad names" % name)
    if required and not value:
        raise ConfigError("config: %s must not be empty" % name)
    out, seen = [], {}
    for dn, squads in value.items():
        key = _dn(dn, "%s key %r" % (name, dn))
        if key in seen:
            raise ConfigError("config: %s lists the same group twice: %r and %r" % (name, seen[key], dn))
        seen[key] = dn
        if not isinstance(squads, list) or not squads:
            raise ConfigError("config: %s[%r] must be a non-empty list of squad names" % (name, dn))
        for squad in squads:
            if not isinstance(squad, str) or not squad.strip():
                raise ConfigError("config: %s[%r] holds an empty or non-string squad name" % (name, dn))
        if len(set(squads)) != len(squads):
            raise ConfigError("config: %s[%r] lists a squad twice" % (name, dn))
        out.append(GroupMap(dn, key, tuple(squads)))
    return tuple(out)


def parse_config(data):
    if not isinstance(data, dict):
        raise ConfigError("config: the top level must be an object")
    for key in data:
        if key not in TOP_KEYS:
            raise ConfigError("config: unknown key %s" % key)
    ldap = _section(data, "ldap", LDAP_KEYS)
    panel = _section(data, "panel", PANEL_KEYS)
    uri = _string(ldap, "ldap", "uri")
    if not uri.startswith("ldaps://"):
        raise ConfigError("config: ldap.uri must start with ldaps://")
    base_dn = _string(ldap, "ldap", "base_dn")
    _dn(base_dn, "ldap.base_dn")
    search_base = _string(ldap, "ldap", "user_search_base", required=False, default=base_dn)
    _dn(search_base, "ldap.user_search_base")
    bind_dn = _string(ldap, "ldap", "bind_dn")
    url = _string(panel, "panel", "url")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ConfigError("config: panel.url must be an http(s) URL")
    panel_ca = _string(panel, "panel", "ca_file", required=False, default=None)
    if panel_ca is not None and parsed.scheme != "https":
        raise ConfigError("config: panel.ca_file needs an https panel.url")
    delete_after = data.get("delete_after_days", 30)
    if not _is_int(delete_after) or delete_after < 0:
        raise ConfigError("config: delete_after_days must be a non-negative integer")
    apply = data.get("apply", False)
    if not isinstance(apply, bool):
        raise ConfigError("config: apply must be true or false")
    return SyncConfig(
        ldap_uri=uri,
        ldap_ca_file=_string(ldap, "ldap", "ca_file"),
        bind_dn=bind_dn,
        bind_password_file=_string(ldap, "ldap", "bind_password_file"),
        base_dn=base_dn,
        user_search_base=search_base,
        page_size=_ranged(ldap, "ldap", "page_size", 500, 1, 1000),
        ldap_timeout=_ranged(ldap, "ldap", "timeout", 30, 1, 300),
        panel_url=url,
        panel_token_file=_string(panel, "panel", "token_file"),
        panel_ca_file=panel_ca,
        panel_timeout=_ranged(panel, "panel", "timeout", 30, 1, 300),
        vpn_groups=_group_map(data.get("vpn_groups"), "vpn_groups", True),
        squad_groups=_group_map(data.get("squad_groups"), "squad_groups", False),
        delete_after_days=delete_after,
        apply=apply,
    )


def load_config(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ConfigError("config: %s is not valid JSON (line %d, column %d)" % (path, exc.lineno, exc.colno))
    except (IOError, OSError, UnicodeDecodeError):
        raise ConfigError("config: cannot read %s" % path)
    return parse_config(data)


def read_secret(path):
    """Stripped content of a secret file; the error names the path and never the content (D-16)."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            value = handle.read().strip()
    except (IOError, OSError, UnicodeDecodeError):
        value = ""
    if not value:
        raise ConfigError("config: secret file %s is empty or unreadable" % path)
    return value


def secret_file_warnings(cfg):
    warnings = []
    for path in (cfg.bind_password_file, cfg.panel_token_file):
        try:
            mode = os.stat(path).st_mode
        except OSError:
            continue
        if mode & 0o077:
            warnings.append("secret file %s is accessible by group or others (mode %o)" % (path, mode & 0o777))
    return tuple(warnings)
