#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: remnawave_node
short_description: Register a Remnawave node in the Panel and wait until it is connected
version_added: "0.1.0"
description:
  - Creates, updates or deletes a node (key is O(name)) and binds it to a config profile and inbounds.
  - A node whose name is new but whose requested O(address) equals the Panel C(address) field of another node
    is refused before any write (the Panel keeps addresses unique). The comparison is a string comparison
    (stripped, case-insensitive); DNS is never resolved.
  - With O(wait_connected) the module polls the node until the Panel reports it connected, bounded by
    O(wait_retries) times O(wait_delay) seconds. Waiting never sets C(changed).
  - C(isConnected) does not prove that the node runs the current profile: the Panel pushes a changed profile or
    node binding to the node asynchronously and leaves C(isConnected) as it was. When the module changed the node,
    with O(wait_applied), or while the O(apply_pending_file) marker exists, it therefore re-syncs the node after the
    connected wait (see O(wait_applied)).
  - Panel 3.4.11 exposes no field that proves which profile revision a node runs (C(lastStatusChange) is written
    when a start job ends, after it read the profile, so a job that read the old profile and ended after the
    profile change carries a newer stamp than the profile's C(updatedAt)). A re-sync that an interrupted run left
    unconfirmed is therefore tracked by the O(apply_pending_file) marker on the host that runs the module.
extends_documentation_fragment:
  - xvpn.remnawave.remnawave
options:
  name:
    description: Node name (3 to 30 characters).
    type: str
    required: true
  address:
    description: Address the Panel connects to. Required for V(present).
    type: str
  port:
    description: Node API port.
    type: int
    default: 2222
  country_code:
    description: Two-letter country code.
    type: str
    default: XX
  config_profile:
    description: Config profile name. Required for V(present).
    type: str
  inbound_tags:
    description: Inbound tags of the profile that the node serves.
    type: list
    elements: str
    default: []
  state:
    description: V(present) reconciles the node, V(absent) deletes it and waits until it is gone.
    type: str
    choices: [present, absent]
    default: present
  wait_connected:
    description: Wait until the node is connected. Ignored in check mode.
    type: bool
    default: false
  wait_applied:
    description:
      - The config profile of the node was changed by an earlier task (or the caller wants the node re-synced).
        After the connected wait the module waits until no start job of the node is in flight
        (C(isConnecting) false, C(isConnected) true), records C(lastStatusChange), requests
        C(POST /api/nodes/{uuid}/actions/restart) with C(forceRestart=false) and waits until a start job finished
        after that request (C(lastStatusChange) moved, C(isConnecting) false) with the node connected. The start job
        reads the profile after the request, and the node restarts Xray only when the config hash differs.
      - Implied when the module itself created or updated the node and while the O(apply_pending_file) marker exists.
        Only used together with O(wait_connected); ignored in check mode. Never sets C(changed) by itself.
    type: bool
    default: false
  apply_pending_file:
    description:
      - Pending-apply marker of this node on the host that runs the module (the same path is given to
        M(xvpn.remnawave.remnawave_config_profile), which creates it before it writes the profile).
      - The module creates it before it creates or patches the node. While it exists the module re-syncs the node as
        with O(wait_applied) and removes it only after that re-sync was confirmed; then C(changed) is true, because
        the module completed a pending apply (it removed the marker and the start may have restarted Xray). Without a
        marker an unchanged node sends no restart and reports C(changed=false).
      - In check mode the marker is kept and its presence reports C(changed) (the apply would be completed), whatever
        O(wait_connected) is. With O(wait_connected) false outside check mode the module completes nothing: it keeps
        the marker, sends no re-sync, and the marker alone does not set C(changed). V(absent) removes it. Empty
        disables the marker.
    type: path
  wait_retries:
    description:
      - Maximum number of status polls (per wait phase). At least 3 with O(wait_connected): a re-sync spends one poll
        to see the node settled (and request the start) and needs further polls, after O(wait_delay), to observe the
        start job running and ending; a smaller budget would fail a changed run by construction.
    type: int
    default: 30
  wait_delay:
    description: Seconds between polls.
    type: int
    default: 5
author:
  - xvpn.remnawave contributors
"""

EXAMPLES = r"""
- name: Register the node
  xvpn.remnawave.remnawave_node:
    api_token_file: /home/remnawave/secrets/api_token
    name: node-1
    address: node1.example.com
    config_profile: node-1
    inbound_tags: [vless-reality-node-1]
    wait_connected: true
"""

RETURN = r"""
uuid:
  description: UUID of the node (empty when absent or would be created in check mode).
  returned: always
  type: str
is_connected:
  description: Connection state seen by the Panel at the last read.
  returned: always
  type: bool
changed:
  description: >-
    True exactly when a create, update or delete was sent (or would be, in check mode), or when a pending apply of an
    earlier run (O(apply_pending_file)) was completed (only with O(wait_connected)) or would be, in check mode.
  returned: always
  type: bool
diff:
  description: Before and after text of the managed fields.
  returned: always
  type: dict
"""

import json
import time

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.xvpn.remnawave.plugins.module_utils.remnawave import (
    RemnawaveClient,
    apply_pending,
    clear_apply_pending,
    common_argument_spec,
    find_by,
    mark_apply_pending,
    resolve_profile,
)


def _same_address(a, b):
    return (a or "").strip().lower() == (b or "").strip().lower()


def _managed(node):
    cfg = node.get("configProfile") or {}
    return {
        "address": node.get("address"),
        "port": node.get("port"),
        "countryCode": node.get("countryCode"),
        "activeConfigProfileUuid": cfg.get("activeConfigProfileUuid"),
        "activeInbounds": sorted(i.get("uuid") if isinstance(i, dict) else i for i in cfg.get("activeInbounds") or []),
    }


def _text(obj):
    return json.dumps(obj, indent=2, sort_keys=True) if obj else ""


def wait_connected(module, client, node):
    p = module.params
    retries, delay = max(p["wait_retries"], 1), max(p["wait_delay"], 0)
    last = node
    for attempt in range(retries):
        last = client.get("/api/nodes/%s" % node["uuid"]) or {}
        if last.get("isConnected"):
            return last
        if attempt < retries - 1:
            time.sleep(delay)
    module.fail_json(
        msg="node %s not connected after %s x %s s (isConnecting=%s, isDisabled=%s, lastStatusMessage=%s): "
        "check the rich rule for the Panel IP on port %s (it admits only xvpn_node_panel_sources, IPv4 only; "
        "when the Panel is behind NAT set xvpn_node_panel_sources to the address it connects from), "
        "remnanode.service on the node and node.env (a lost key is re-issued only with -e xvpn_node_rekey=true)"
        % (p["name"], retries, delay, last.get("isConnecting"), last.get("isDisabled"), last.get("lastStatusMessage"), p["port"]),
        uuid=node["uuid"],
        is_connected=False,
    )


_UNSET = object()
MIN_WAIT_RETRIES = 3


def wait_applied(module, client, node):
    """Re-sync the node and wait until a start job that read the current profile has finished.

    Panel 3.4.11 (config-profile.service.ts updateConfigProfile, nodes.service.ts updateNode) only enqueues the
    start jobs; each job sets isConnecting, reads the profile, calls startXray on the node and then writes
    isConnected, lastStatusChange and isConnecting=false. A job that read the profile before the change can still
    finish last and leave the old config running, so the module waits for in-flight jobs to settle and then asks
    for one more start whose completion it observes through lastStatusChange.
    """
    p = module.params
    retries, delay = max(p["wait_retries"], 1), max(p["wait_delay"], 0)
    path = "/api/nodes/%s" % node["uuid"]
    baseline = _UNSET
    last = node
    for attempt in range(retries):
        last = client.get(path) or {}
        connecting, connected, stamp = last.get("isConnecting"), last.get("isConnected"), last.get("lastStatusChange")
        if baseline is _UNSET:
            if connected and not connecting:
                baseline = stamp
                client.post(path + "/actions/restart", {"forceRestart": False})
        elif not connecting:
            if stamp != baseline:
                if connected:
                    return last
                # the start job finished without a running node (e.g. the node answered 'Request already in
                # progress' to an overlapping job): settle again and ask once more
                baseline = _UNSET
            else:
                # not picked up yet or merged into a queued start job of the node (same jobId): asking again is harmless
                client.post(path + "/actions/restart", {"forceRestart": False})
        if attempt < retries - 1:
            time.sleep(delay)
    module.fail_json(
        msg="node %s did not confirm the current config profile after %s x %s s (restart requested=%s, isConnected=%s, "
        "isConnecting=%s, lastStatusChange=%s, lastStatusMessage=%s): the Panel did not finish a start of the node after "
        "the change; check remnanode.service on the node and the Panel logs (StartNodeProcessor)"
        % (p["name"], retries, delay, baseline is not _UNSET, last.get("isConnected"), last.get("isConnecting"),
           last.get("lastStatusChange"), last.get("lastStatusMessage")),
        uuid=node["uuid"],
        is_connected=bool(last.get("isConnected")),
    )


def _mark(module):
    path = module.params["apply_pending_file"]
    if path:
        try:
            mark_apply_pending(path, {"node": module.params["name"], "reason": "node write"})
        except OSError as exc:
            module.fail_json(msg="cannot write the pending-apply marker %s: %s" % (path, exc))


def _clear(module):
    path = module.params["apply_pending_file"]
    if not path:
        return False
    try:
        return clear_apply_pending(path)
    except OSError as exc:
        module.fail_json(msg="cannot remove the pending-apply marker %s: %s" % (path, exc))


def wait_gone(module, client, uuid):
    p = module.params
    retries, delay = max(p["wait_retries"], 1), max(p["wait_delay"], 0)
    for attempt in range(retries):
        nodes = client.get("/api/nodes") or []
        left = find_by(nodes, "uuid", uuid)
        if left is None:
            return
        if attempt < retries - 1:
            time.sleep(delay)
    module.fail_json(
        msg="node %s still listed by the Panel after %s x %s s (isNeedToBeDeleted=%s, isConnected=%s)"
        % (p["name"], retries, delay, left.get("isNeedToBeDeleted"), left.get("isConnected"))
    )


def main():
    spec = common_argument_spec()
    spec.update(
        name=dict(type="str", required=True),
        address=dict(type="str"),
        port=dict(type="int", default=2222),
        country_code=dict(type="str", default="XX"),
        config_profile=dict(type="str"),
        inbound_tags=dict(type="list", elements="str", default=[]),
        state=dict(type="str", default="present", choices=["present", "absent"]),
        wait_connected=dict(type="bool", default=False),
        wait_applied=dict(type="bool", default=False),
        apply_pending_file=dict(type="path"),
        wait_retries=dict(type="int", default=30),
        wait_delay=dict(type="int", default=5),
    )
    module = AnsibleModule(
        argument_spec=spec,
        supports_check_mode=True,
        required_if=[("state", "present", ["address", "config_profile"])],
    )
    p = module.params
    # Checked before any request: a re-sync (settle poll, restart request, confirming polls) cannot fit fewer polls.
    if p["wait_connected"] and p["wait_retries"] < MIN_WAIT_RETRIES:
        module.fail_json(
            msg="wait_retries must be at least %d with wait_connected (got %d): one poll sees the node settled and "
            "requests the start, the next ones observe the start job; raise xvpn_node_connect_retries"
            % (MIN_WAIT_RETRIES, p["wait_retries"])
        )
    if p["wait_delay"] < 0:
        module.fail_json(msg="wait_delay must not be negative (got %d)" % p["wait_delay"])
    client = RemnawaveClient(module)
    nodes = client.get("/api/nodes") or []
    node = find_by(nodes, "name", p["name"])

    pending = apply_pending(p["apply_pending_file"])

    if p["state"] == "absent":
        if node is None:
            removed = pending and (module.check_mode or _clear(module))
            module.exit_json(changed=bool(removed), uuid="", is_connected=False, diff={"before": "", "after": ""})
        diff = {"before": _text(_managed(node)), "after": ""}
        if not module.check_mode:
            client.delete("/api/nodes/%s" % node["uuid"])
            wait_gone(module, client, node["uuid"])
            _clear(module)
        module.exit_json(changed=True, uuid=node["uuid"], is_connected=False, diff=diff)

    profile_uuid, tag_map = resolve_profile(client, p["config_profile"])
    if profile_uuid is None and not module.check_mode:
        module.fail_json(msg="config profile %s does not exist" % p["config_profile"])
    unknown = [t for t in p["inbound_tags"] if t not in tag_map]
    if profile_uuid is not None and unknown:
        module.fail_json(msg="config profile %s has no inbound(s) %s" % (p["config_profile"], ", ".join(unknown)))
    desired = {
        "address": p["address"].strip(),
        "port": p["port"],
        "countryCode": p["country_code"].upper(),
        "activeConfigProfileUuid": profile_uuid,
        "activeInbounds": sorted(tag_map[t] for t in p["inbound_tags"] if t in tag_map),
    }
    if profile_uuid is None:
        desired["activeConfigProfileUuid"] = "<created on apply>"
    diff = {"before": _text(_managed(node)) if node else "", "after": _text(desired)}

    # Refused before any write, on create and on an address change of an existing node alike.
    if node is None or not _same_address(node.get("address"), p["address"]):
        for other in nodes:
            if node is not None and other.get("uuid") == node.get("uuid"):
                continue
            if _same_address(other.get("address"), p["address"]):
                module.fail_json(
                    msg="another Panel node already uses address %s; set xvpn_node_address or remove that node"
                    % p["address"].strip()
                )

    if node is None:
        if module.check_mode:
            module.exit_json(changed=True, uuid="", is_connected=False, diff=diff)
        _mark(module)
        body = {
            "name": p["name"],
            "address": desired["address"],
            "port": desired["port"],
            "countryCode": desired["countryCode"],
            "configProfile": {
                "activeConfigProfileUuid": profile_uuid,
                "activeInbounds": desired["activeInbounds"],
            },
        }
        node = client.post("/api/nodes", body) or {}
        changed = True
    else:
        current = _managed(node)
        changed = current != desired
        if changed and not module.check_mode:
            body = {"uuid": node["uuid"]}
            for key in ("address", "port", "countryCode"):
                if current[key] != desired[key]:
                    body[key] = desired[key]
            if (current["activeConfigProfileUuid"], current["activeInbounds"]) != (
                desired["activeConfigProfileUuid"],
                desired["activeInbounds"],
            ):
                body["configProfile"] = {
                    "activeConfigProfileUuid": profile_uuid,
                    "activeInbounds": desired["activeInbounds"],
                }
            _mark(module)
            client.patch("/api/nodes", body)

    connected = bool(node.get("isConnected"))
    if p["wait_connected"] and not module.check_mode:
        node = wait_connected(module, client, node)
        connected = True
        if p["wait_applied"] or changed or pending:
            node = wait_applied(module, client, node)
            # only a confirmed re-sync clears the marker; a failed wait above kept it for the next run
            _clear(module)
    # A pending apply of an earlier run that this run completed (or would complete, in check mode) is a change.
    # Without wait_connected outside check mode nothing is completed: the marker stays and does not set changed.
    completes = pending and (module.check_mode or p["wait_connected"])
    module.exit_json(changed=changed or completes, uuid=node.get("uuid", ""), is_connected=connected, diff=diff)


if __name__ == "__main__":
    main()
