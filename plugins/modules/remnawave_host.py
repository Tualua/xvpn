#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: remnawave_host
short_description: Manage the single client entry (host) of a Remnawave node
version_added: "0.1.0"
description:
  - The Panel has no unique constraint on hosts, so the module keys the host on the node config profile. The host
    of the node is the host whose inbound belongs to O(config_profile).
  - Exactly one such host is updated in place (so renaming O(remark) never creates a second one). None is created.
    Several are disambiguated by O(remark); without a match the module fails and writes nothing.
  - With O(state=absent) every host bound to the profile is deleted (when the profile no longer exists, the
    unbound host with the same O(remark)).
extends_documentation_fragment:
  - xvpn.remnawave.remnawave
options:
  remark:
    description: Host remark (1 to 100 characters).
    type: str
    required: true
  address:
    description: Address clients connect to. Required for V(present).
    type: str
  port:
    description: Port clients connect to.
    type: int
    default: 443
  sni:
    description: SNI sent by clients. Defaults to O(address).
    type: str
  fingerprint:
    description: TLS client fingerprint.
    type: str
    default: chrome
  config_profile:
    description: Config profile name that identifies the node. Required.
    type: str
    required: true
  inbound_tag:
    description: Inbound tag of the profile the host is bound to. Required for V(present).
    type: str
  state:
    description: V(present) reconciles the host, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
author:
  - xvpn.remnawave contributors
"""

EXAMPLES = r"""
- name: Client entry of the node
  xvpn.remnawave.remnawave_host:
    api_token_file: /home/remnawave/secrets/api_token
    remark: node-1
    address: node1.example.com
    config_profile: node-1
    inbound_tag: vless-reality-node-1
"""

RETURN = r"""
uuid:
  description: UUID of the host (empty when absent or would be created in check mode).
  returned: always
  type: str
changed:
  description: True exactly when a create, update or delete was sent (or would be, in check mode).
  returned: always
  type: bool
diff:
  description: Before and after text of the managed fields.
  returned: always
  type: dict
"""

import json

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.xvpn.remnawave.plugins.module_utils.remnawave import (
    RemnawaveClient,
    common_argument_spec,
    resolve_profile,
)


def _managed(host):
    inbound = host.get("inbound") or {}
    return {
        "remark": host.get("remark"),
        "address": host.get("address"),
        "port": host.get("port"),
        "sni": host.get("sni"),
        "fingerprint": host.get("fingerprint"),
        "inbound": {
            "configProfileUuid": inbound.get("configProfileUuid"),
            "configProfileInboundUuid": inbound.get("configProfileInboundUuid"),
        },
    }


def _text(obj):
    return json.dumps(obj, indent=2, sort_keys=True) if obj else ""


def main():
    spec = common_argument_spec()
    spec.update(
        remark=dict(type="str", required=True),
        address=dict(type="str"),
        port=dict(type="int", default=443),
        sni=dict(type="str"),
        fingerprint=dict(type="str", default="chrome"),
        config_profile=dict(type="str", required=True),
        inbound_tag=dict(type="str"),
        state=dict(type="str", default="present", choices=["present", "absent"]),
    )
    module = AnsibleModule(
        argument_spec=spec,
        supports_check_mode=True,
        required_if=[("state", "present", ["address", "inbound_tag"])],
    )
    p = module.params
    if not 1 <= len(p["remark"]) <= 100:
        module.fail_json(msg="remark must be 1 to 100 characters")
    client = RemnawaveClient(module)
    hosts = client.get("/api/hosts") or []
    profile_uuid, tag_map = resolve_profile(client, p["config_profile"])

    if profile_uuid is not None:
        candidates = [h for h in hosts if (h.get("inbound") or {}).get("configProfileUuid") == profile_uuid]
    else:
        candidates = [h for h in hosts if h.get("remark") == p["remark"] and not (h.get("inbound") or {}).get("configProfileUuid")]

    if p["state"] == "absent":
        if not candidates:
            module.exit_json(changed=False, uuid="", diff={"before": "", "after": ""})
        diff = {"before": "\n".join(_text(_managed(h)) for h in candidates), "after": ""}
        if not module.check_mode:
            for host in candidates:
                client.delete("/api/hosts/%s" % host["uuid"])
        module.exit_json(changed=True, uuid=candidates[0]["uuid"], diff=diff)

    if profile_uuid is None and not module.check_mode:
        module.fail_json(msg="config profile %s does not exist" % p["config_profile"])
    if profile_uuid is not None and p["inbound_tag"] not in tag_map:
        module.fail_json(msg="config profile %s has no inbound %s" % (p["config_profile"], p["inbound_tag"]))
    desired = {
        "remark": p["remark"],
        "address": p["address"].strip(),
        "port": p["port"],
        "sni": (p["sni"] or p["address"]).strip(),
        "fingerprint": p["fingerprint"],
        "inbound": {
            "configProfileUuid": profile_uuid or "<created on apply>",
            "configProfileInboundUuid": tag_map.get(p["inbound_tag"]) or "<created on apply>",
        },
    }

    host = None
    if len(candidates) == 1:
        host = candidates[0]
    elif len(candidates) > 1:
        matches = [h for h in candidates if h.get("remark") == p["remark"]]
        if len(matches) != 1:
            module.fail_json(
                msg="several hosts are bound to profile %s; remove the extra ones in the Panel" % p["config_profile"]
            )
        host = matches[0]

    diff = {"before": _text(_managed(host)) if host else "", "after": _text(desired)}
    if host is None:
        if not module.check_mode:
            body = dict(desired)
            body["securityLayer"] = "DEFAULT"
            host = client.post("/api/hosts", body) or {}
        module.exit_json(changed=True, uuid=(host or {}).get("uuid", ""), diff=diff)

    current = _managed(host)
    if current == desired:
        module.exit_json(changed=False, uuid=host["uuid"], diff=diff)
    if not module.check_mode:
        body = {"uuid": host["uuid"]}
        for key in desired:
            if current[key] != desired[key]:
                body[key] = desired[key]
        client.patch("/api/hosts", body)
    module.exit_json(changed=True, uuid=host["uuid"], diff=diff)


if __name__ == "__main__":
    main()
