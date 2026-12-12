#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: remnawave_lan_squad_members
short_description: Read LAN squad membership from the Remnawave Panel
version_added: "0.2.0"
description:
  - Read-only. Resolves the squads declared in O(lan_squads) in the Panel, reads every Panel user and returns, for
    every declared squad, the numerically sorted user ids (decimal strings) of its members. Members of every user
    status are included.
  - Fails when a declared squad does not exist in the Panel. The collection never creates LAN squads; the operator
    owns the squads and their membership in the Panel.
extends_documentation_fragment:
  - xvpn.remnawave.remnawave
options:
  lan_squads:
    description: The raw C(xvpn_lan_squads) map, squad name to a list of subnets (CIDR string or C({cidr, ports})).
    type: dict
    required: true
  node_squads:
    description: Names of the squads that give access to the node (C(xvpn_node_squads)). Used for the node access report.
    type: list
    elements: str
    default: []
  node_name:
    description: Node name used in warnings.
    type: str
    default: ""
  return_report:
    description:
      - Add the per-user effective access report to the result.
      - The report holds usernames; call the module with C(no_log) when this is true.
    type: bool
    default: false
notes:
  - Check mode is native, the module only issues GET requests and C(changed) is always false.
  - Users are read through the keyset endpoint C(GET /api/users/stream). More than 200000 users fail the module
    (pagination guard) instead of silently truncating the list.
  - The cross-check against the Panel C(info.membersCount) of a squad warns only when the Panel returns that field;
    on a Panel that does not return it the check never fires.
author:
  - xvpn.remnawave contributors
"""

EXAMPLES = r"""
- name: Read the members of the declared LAN squads
  xvpn.remnawave.remnawave_lan_squad_members:
    api_token_file: /home/remnawave/secrets/api_token
    lan_squads:
      lan-a:
        - 10.77.0.0/24
        - {cidr: 10.78.0.0/24, ports: "22,443"}
    node_squads: [Default-Squad]
    node_name: node1
  register: lan_members
"""

RETURN = r"""
changed:
  description: Always false, the module is read-only.
  returned: always
  type: bool
squad_users:
  description: Squad name to the numerically sorted member ids (decimal strings).
  returned: always
  type: dict
summary:
  description: Per squad entries (cidr, ports), member count, empty flag and the count of members without node access. No usernames.
  returned: always
  type: dict
warnings:
  description: Warnings of the run (also emitted through module.warn).
  returned: always
  type: list
  elements: str
report:
  description: Per-user effective access (holds usernames).
  returned: when O(return_report) is true
  type: dict
"""

import math

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.six.moves.urllib.parse import quote
from ansible_collections.xvpn.remnawave.plugins.module_utils.lan_rules import (
    MEMBER_CEILING,
    declaration_warnings,
    effective_access,
    lan_user_rules,
    normalize_squads,
)
from ansible_collections.xvpn.remnawave.plugins.module_utils.remnawave import (
    RemnawaveClient,
    common_argument_spec,
)

# Query key of the keyset cursor: GetUsersStreamCommand.RequestQuerySchema.cursor in
# remnawave/backend libs/contract/commands/users/get-users-stream.command.ts at tag 3.4.11
# (pass the previous nextCursor; omit on the first request).
USERS_STREAM_CURSOR_PARAM = "cursor"
PAGE_SIZE = 1000
TOTAL_GUARD = 200000
MAX_PAGES = int(math.ceil(TOTAL_GUARD / float(PAGE_SIZE))) + 2


def read_users(module, client):
    users = {}
    seen_cursors = set()
    cursor = None
    pages = 0
    while True:
        pages += 1
        if pages > MAX_PAGES:
            module.fail_json(
                msg="Panel contract: users/stream returned more than %d pages (more than %d users); "
                "refusing to truncate" % (MAX_PAGES - 2, TOTAL_GUARD)
            )
        path = "/api/users/stream?size=%d" % PAGE_SIZE
        if cursor is not None:
            path += "&%s=%s" % (USERS_STREAM_CURSOR_PARAM, quote(cursor, safe=""))
        data = client.get(path) or {}
        for user in data.get("users") or []:
            uid = user.get("id") if isinstance(user, dict) else None
            if isinstance(uid, bool) or not isinstance(uid, int):
                module.fail_json(msg="Panel contract: users/stream returned a user without a numeric id")
            if not isinstance(user.get("activeInternalSquads"), list):
                module.fail_json(msg="Panel contract: users/stream returned a user without activeInternalSquads")
            users[uid] = user
        if not data.get("hasMore"):
            break
        nxt = data.get("nextCursor")
        if nxt is None or nxt == "":
            module.fail_json(msg="Panel contract: users/stream says hasMore but returned no nextCursor")
        nxt = str(nxt)
        if nxt in seen_cursors:
            module.fail_json(msg="Panel contract: users/stream repeated the cursor %s" % nxt)
        seen_cursors.add(nxt)
        cursor = nxt
    return [users[k] for k in sorted(users)]


def main():
    spec = common_argument_spec()
    spec.update(
        lan_squads=dict(type="dict", required=True),
        node_squads=dict(type="list", elements="str", default=[]),
        node_name=dict(type="str", default=""),
        return_report=dict(type="bool", default=False),
    )
    module = AnsibleModule(argument_spec=spec, supports_check_mode=True)
    p = module.params
    client = RemnawaveClient(module)

    try:
        squads = normalize_squads(p["lan_squads"])
    except ValueError as exc:
        module.fail_json(msg="xvpn_lan_squads: %s" % exc)

    data = client.get("/api/internal-squads") or {}
    panel_squads = dict((s.get("name"), s) for s in data.get("internalSquads") or [] if isinstance(s, dict))
    missing = [s["name"] for s in squads if s["name"] not in panel_squads]
    if missing:
        module.fail_json(
            msg="xvpn_lan_squads: squad %s does not exist in the Panel; create it in the Panel first "
            "(the role never creates LAN squads)" % ", ".join("'%s'" % m for m in missing)
        )
    squad_uuids = dict((s["name"], panel_squads[s["name"]]["uuid"]) for s in squads)
    node_squad_uuids = [panel_squads[n]["uuid"] for n in p["node_squads"] if n in panel_squads]
    # The role creates a missing non-default node squad later (register.yml), so on a first run it does not exist yet.
    absent_node_squads = [n for n in p["node_squads"] if n not in panel_squads]

    users = read_users(module, client)
    squad_users = lan_user_rules(users, squad_uuids)
    access = effective_access(users, squads, squad_uuids, node_squad_uuids)
    orphans = dict((r["id"], r["node_access"]) for r in access["users"])

    warnings = []
    node = p["node_name"]
    unique = set()
    summary = {}
    for squad in squads:
        name = squad["name"]
        ids = squad_users[name]
        unique.update(ids)
        without = sum(1 for i in ids if not orphans.get(int(i), False))
        summary[name] = {
            "entries": [{"cidr": e["cidr"], "ports": e["ports"]} for e in squad["entries"]],
            "members": len(ids),
            "empty": not ids,
            "without_node_access": without,
        }
        if not ids:
            warnings.append("xvpn_lan_squads: squad '%s' has no members" % name)
        info = panel_squads[name].get("info")
        count = info.get("membersCount") if isinstance(info, dict) else None
        if isinstance(count, int) and not isinstance(count, bool) and count != len(ids):
            warnings.append(
                "xvpn_lan_squads: squad '%s' has %d members by the user list but the Panel reports %d"
                % (name, len(ids), count)
            )
    if all(not squad_users[s["name"]] for s in squads):
        warnings.append(
            "xvpn_lan_squads: all declared squads are empty, LAN is reachable by nobody on node %s" % node
        )
    no_access = sorted(i for i in unique if not orphans.get(int(i), False))
    if absent_node_squads:
        warnings.append(
            "xvpn_node_squads: squad %s does not exist in the Panel yet (the role creates it at registration; "
            "check the name for a typo); LAN members cannot be checked for access to node %s until then"
            % (", ".join("'%s'" % n for n in absent_node_squads), node)
        )
    elif no_access:
        warnings.append(
            "xvpn_lan_squads: %d LAN member(s) are in no squad of xvpn_node_squads and have no access to node %s"
            % (len(no_access), node)
        )
    warnings.extend(declaration_warnings(squads))
    if len(unique) > MEMBER_CEILING:
        warnings.append(
            "xvpn_lan_squads: %d unique LAN members exceed the ceiling of %d" % (len(unique), MEMBER_CEILING)
        )
    for text in warnings:
        module.warn(text)

    result = dict(changed=False, squad_users=squad_users, summary=summary, warnings=warnings)
    if p["return_report"]:
        report = dict(access)
        report["node"] = node
        report["warnings"] = warnings
        result["report"] = report
    module.exit_json(**result)


if __name__ == "__main__":
    main()
