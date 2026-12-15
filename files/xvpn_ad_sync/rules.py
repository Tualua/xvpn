# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Loader of the shared lan_rules.py (LSQ-06, ADS-08): one function for the playbook and the sync, no copy in files/."""
import importlib.util
from pathlib import Path

from .model import SyncAbort

CANDIDATES = (
    Path(__file__).resolve().parent / "lan_rules.py",
    Path(__file__).resolve().parents[2] / "plugins" / "module_utils" / "lan_rules.py",
)

_cache = {}


def load():
    """Return the lan_rules module, loaded by path from the first existing candidate (cached per path)."""
    for path in CANDIDATES:
        if path.is_file():
            key = str(path)
            if key not in _cache:
                spec = importlib.util.spec_from_file_location("xvpn_ad_sync_lan_rules", path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                _cache[key] = module
            return _cache[key]
    raise SyncAbort("config", "lan_rules.py not found next to the sync package or in plugins/module_utils")
