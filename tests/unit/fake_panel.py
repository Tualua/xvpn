# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Stdlib fake Remnawave Panel for the module unit tests."""
import copy
import json
import re
import secrets
import threading
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


ALL_MUTATIONS = ("clients_cleanup", "server_names", "outbounds_required", "sorted_keys")


def _reorder(obj):
    """Postgres JSONB and sortXrayConfig return keys in another order: reverse them recursively."""
    if isinstance(obj, dict):
        return dict((k, _reorder(obj[k])) for k in reversed(list(obj)))
    if isinstance(obj, list):
        return [_reorder(v) for v in obj]
    return obj


class FakePanel(object):
    def __init__(self):
        self.resources = {"nodes": [], "config_profiles": [], "internal_squads": [], "hosts": []}
        # node status: isConnected turns true on the Nth GET /api/nodes/{uuid} (None: never)
        self.connect_after = 1
        self.node_status_message = "connection refused"
        self.node_gets = {}
        self.delete_polls = 1
        # Start jobs of a node, faithful to 3.4.11 (start-node.processor.ts, start-all-nodes-by-profile.processor.ts,
        # nodes-queues.service.ts) and node 3.4.6 (xray.service.ts startXray); one status GET is one tick:
        # - POST /api/nodes/{uuid}/actions/restart adds a START_NODE-<uuid> job. BullMQ keeps one job per jobId while it
        #   is queued or active, so a request while one exists is a no-op (merged when queued, dropped when active).
        # - A queued job starts on the next GET: it sets isConnecting and reads the profile NOW (snapshot), then keeps
        #   running for restart_polls more GETs.
        # - A config PATCH of a profile starts a profile job on every node of the profile at once (no isConnecting
        #   check upstream). While another job of the node runs, the node answers 'Request already in progress' and
        #   the profile job ends without applying anything.
        # - Every job ends by writing isConnected (restart_results for START_NODE jobs, default True), a fresh
        #   lastStatusChange and isConnecting=false, even while another job of the node is still running. A started
        #   job records the profile it read in applied; job_log keeps the order of requests, starts and ends.
        self.restart_polls = 1
        self.profile_job_polls = 0
        self.restart_results = []
        self.restart_requests = []
        self.applied = {}
        self.job_log = []
        self._start_jobs = {}
        self._profile_jobs = {}
        self._stamp = 0
        self._delete_seen = {}
        # Server-side transformations of config profiles, switchable per test. Faithful to 3.4.11: create only
        # sorts (config-profile.service.ts:146), update additionally cleans clients, splits serverNames and
        # requires outbounds (config-profile.service.ts:274-276).
        self.mutations = set(ALL_MUTATIONS)
        # an extra transformation the module does not know (read-back warning test)
        self.extra_transform = False
        # drops privateKey from stored inbounds (profile edited in the UI)
        self.strip_private_key = False
        self.requests = []
        self.meta_requests = []
        # users/stream: ascending id keyset pages; cap below the requested size, hooks for broken pagination
        self.users = []
        self.users_page_size = None
        self.users_cursor_param = "cursor"
        self.users_break = None  # "repeat_cursor" | "no_cursor"
        self.users_cursor_prefix = ""  # opaque cursor text before the id, e.g. "a+b/=&#" (must be URL-encoded)
        self.panel_version = "3.4.11"
        self._errors = []
        self._fail_on = []
        self._retry = []
        self.hang = False
        self.server = None
        self.thread = None

    def seed_profile(self, name, config):
        """Store a profile as the UI would: no mutation at all."""
        profile = {"uuid": str(uuid.uuid4()), "name": name, "config": copy.deepcopy(config)}
        self.resources["config_profiles"].append(profile)
        return profile

    def _public_profile(self, profile):
        config = copy.deepcopy(profile["config"])
        if self.strip_private_key:
            for inbound in config.get("inbounds") or []:
                ((inbound.get("streamSettings") or {}).get("realitySettings") or {}).pop("privateKey", None)
        if "sorted_keys" in self.mutations:
            config = _reorder(config)
        inbounds = [
            {"uuid": uuid.uuid5(uuid.UUID(profile["uuid"]), i["tag"]).hex, "profileUuid": profile["uuid"], "tag": i["tag"]}
            for i in profile["config"].get("inbounds") or []
        ]
        return {"uuid": profile["uuid"], "name": profile["name"], "config": config, "inbounds": inbounds, "nodes": []}

    def _update_mutations(self, config):
        config = copy.deepcopy(config)
        for inbound in config.get("inbounds") or []:
            if "clients_cleanup" in self.mutations and inbound.get("protocol") in ("vless", "trojan", "shadowsocks", "hysteria"):
                inbound.setdefault("settings", {})["clients"] = []
            names = ((inbound.get("streamSettings") or {}).get("realitySettings") or {}).get("serverNames")
            if "server_names" in self.mutations and inbound.get("protocol") == "vless" and names:
                out = []
                for name in names:
                    for part in name.split(","):
                        if part.strip() not in out:
                            out.append(part.strip())
                inbound["streamSettings"]["realitySettings"]["serverNames"] = out
            if self.extra_transform:
                inbound.setdefault("sniffing", {})["metadataOnly"] = False
        return config

    def _profiles_request(self, command, path, body):
        profiles = self.resources["config_profiles"]
        if command == "GET" and path == "/api/config-profiles":
            return 200, {"response": {"total": len(profiles), "configProfiles": [self._public_profile(p) for p in profiles]}}
        if command == "POST" and path == "/api/config-profiles":
            if any(p["name"] == body["name"] for p in profiles):
                return 409, {"errorCode": "A114", "message": "Config profile name already exists"}
            profile = self.seed_profile(body["name"], body["config"])
            if self.extra_transform:
                profile["config"] = self._update_mutations(profile["config"])
            return 200, {"response": self._public_profile(profile)}
        if command == "PATCH" and path == "/api/config-profiles":
            profile = next((p for p in profiles if p["uuid"] == body["uuid"]), None)
            if profile is None:
                return 404, {"errorCode": "A062", "message": "Config profile not found"}
            if "outbounds_required" in self.mutations and not body["config"].get("outbounds"):
                return 500, {"errorCode": "A061", "message": "Config validation error"}
            profile["config"] = self._update_mutations(body["config"])
            for node in self.resources["nodes"]:
                if (node.get("configProfile") or {}).get("activeConfigProfileUuid") == profile["uuid"]:
                    self._start_profile_job(node)
            return 200, {"response": self._public_profile(profile)}
        if command == "DELETE" and path.startswith("/api/config-profiles/"):
            key = path.rsplit("/", 1)[1]
            self.resources["config_profiles"] = [p for p in profiles if p["uuid"] != key]
            return 200, {"response": True}
        return None

    def seed_squad(self, name, inbound_uuids=(), squad_uuid=None):
        squad = {"uuid": squad_uuid or str(uuid.uuid4()), "name": name, "inbounds": [{"uuid": u} for u in inbound_uuids]}
        self.resources["internal_squads"].append(squad)
        return squad

    def seed_user(self, id, username, status="ACTIVE", squad_uuids=(), tag=None, description=None, expire_at=None,
                  short_uuid=None):
        squads = self.resources["internal_squads"]
        active = [{"uuid": u, "name": next((s["name"] for s in squads if s["uuid"] == u), "")} for u in squad_uuids]
        short = short_uuid or secrets.token_hex(8)
        user = {
            "id": id, "uuid": str(uuid.uuid4()), "username": username, "status": status,
            "activeInternalSquads": active, "tag": tag, "description": description,
            "expireAt": expire_at or "2099-12-31T00:00:00.000Z", "shortUuid": short,
            "subscriptionUrl": "https://sub.example.test/" + short,
        }
        self.users.append(user)
        return user

    def set_members_count(self, name, n):
        next(s for s in self.resources["internal_squads"] if s["name"] == name)["info"] = {"membersCount": n}

    def _create_user(self, body):
        body = body or {}
        username = body.get("username")
        if not isinstance(username, str) or not re.match(r"^[a-zA-Z0-9_-]+$", username) or not 3 <= len(username) <= 36:
            return 400, {"errorCode": "A001", "message": "Validation failed: username"}
        tag = body.get("tag")
        if tag is not None and (not isinstance(tag, str) or not re.match(r"^[A-Z0-9_]+$", tag) or len(tag) > 16):
            return 400, {"errorCode": "A001", "message": "Validation failed: tag"}
        expire_at = body.get("expireAt")
        if not isinstance(expire_at, str) or not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$", expire_at):
            return 400, {"errorCode": "A001", "message": "Validation failed: expireAt"}
        if any(isinstance(u["username"], str) and u["username"].lower() == username.lower() for u in self.users):
            return 409, {"errorCode": "A032", "message": "User username already exists"}
        squad_uuids = body.get("activeInternalSquads") or []
        new_id = max([u["id"] for u in self.users if isinstance(u["id"], int)] or [0]) + 1
        user = self.seed_user(
            new_id, username, squad_uuids=squad_uuids, tag=tag, description=body.get("description"), expire_at=expire_at,
        )
        return 200, {"response": copy.deepcopy(user)}

    def _patch_user(self, body):
        """PATCH /api/users, faithful to 3.4.11 (users.service.ts updateUser, update-user.command.ts)."""
        user = next((u for u in self.users if u["id"] == body.get("id")), None)
        if user is None:
            return 404, {"errorCode": "A063", "message": "User not found"}
        if "expireAt" in body:
            expire = body["expireAt"]
            if not isinstance(expire, str) or not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$", expire):
                return 400, {"errorCode": "A001", "message": "Validation failed: expireAt"}
            parsed = datetime.strptime(expire[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            if parsed <= datetime.now(timezone.utc):
                return 400, {"errorCode": "A033", "message": "Expiration date cannot be in the past"}
        squads = None
        if "activeInternalSquads" in body:
            known = dict((s["uuid"], s["name"]) for s in self.resources["internal_squads"])
            if any(u not in known for u in body["activeInternalSquads"]):
                return 400, {"errorCode": "A101", "message": "Internal squad not found"}
            squads = [{"uuid": u, "name": known[u]} for u in body["activeInternalSquads"]]
        # status: only ACTIVE <- non-ACTIVE and DISABLED <- ACTIVE move (F1); EXPIRED + future expireAt -> ACTIVE (F4)
        wanted = body.get("status")
        if wanted == "ACTIVE" and user["status"] != "ACTIVE":
            user["status"] = "ACTIVE"
        elif wanted == "DISABLED" and user["status"] == "ACTIVE":
            user["status"] = "DISABLED"
        elif wanted is None and "expireAt" in body and user["status"] == "EXPIRED":
            user["status"] = "ACTIVE"
        if "expireAt" in body:
            user["expireAt"] = body["expireAt"]
        if squads is not None:
            user["activeInternalSquads"] = squads
        if "description" in body:
            user["description"] = body["description"]
        return 200, {"response": copy.deepcopy(user)}

    def _users_request(self, command, path, body):
        if command == "POST" and path == "/api/users":
            return self._create_user(body)
        if command == "PATCH" and path == "/api/users":
            return self._patch_user(body or {})
        match = re.match(r"^/api/users/(\d+)(/actions/(enable|disable))?$", path)
        if match:
            user = next((u for u in self.users if u["id"] == int(match.group(1))), None)
            if user is None:
                return 404, {"errorCode": "A063", "message": "User not found"}
            if command == "POST" and match.group(3) == "disable":
                if user["status"] == "DISABLED":
                    return 400, {"errorCode": "A036", "message": "USER_ALREADY_DISABLED"}
                user["status"] = "DISABLED"
                return 200, {"response": copy.deepcopy(user)}
            if command == "POST" and match.group(3) == "enable":
                if user["status"] == "ACTIVE":
                    return 400, {"errorCode": "A037", "message": "USER_ALREADY_ENABLED"}
                user["status"] = "ACTIVE"
                return 200, {"response": copy.deepcopy(user)}
            if command == "DELETE" and not match.group(2):
                self.users = [u for u in self.users if u is not user]
                return 200, {"response": {"isDeleted": True}}
        if not (command == "GET" and path.startswith("/api/users/stream")):
            if path.startswith("/api/users"):  # 3.4.11 has no such user route: never a silent 200
                return 404, {"errorCode": "A404", "message": "Cannot %s %s" % (command, path)}
            return None
        query = parse_qs(urlparse(path).query)
        size = int(query.get("size", ["250"])[0])
        if self.users_page_size:
            size = min(size, self.users_page_size)
        after = -1
        if self.users_cursor_param in query:
            raw_cursor = query[self.users_cursor_param][0]
            if not raw_cursor.startswith(self.users_cursor_prefix):
                return 400, {"message": "bad cursor %r" % raw_cursor}
            after = int(raw_cursor[len(self.users_cursor_prefix):])
        # `tag` filter: test convenience only (full user objects); the sync's read_users never sends it
        tag = query.get("tag", [None])[0]
        pool = [u for u in self.users if tag is None or u.get("tag") == tag]
        ordered = sorted(pool, key=lambda u: u["id"] if isinstance(u["id"], int) else 0)
        rest = [u for u in ordered if (u["id"] if isinstance(u["id"], int) else 0) > after]
        page = rest[:size]
        more = len(rest) > size
        cursor = self.users_cursor_prefix + str(page[-1]["id"]) if page and more else None
        if self.users_break == "repeat_cursor":
            more, cursor = True, "1"
        elif self.users_break == "no_cursor":
            more, cursor = True, None
        return 200, {"response": {"users": copy.deepcopy(page), "nextCursor": cursor, "hasMore": more}}

    def seed_node(self, name, address, profile_uuid, inbound_uuids, port=2222, country="XX"):
        node = {
            "uuid": str(uuid.uuid4()), "name": name, "address": address, "port": port, "countryCode": country,
            "isConnected": False, "isConnecting": False, "isDisabled": False, "lastStatusMessage": None,
            "lastStatusChange": None,
            "configProfile": {"activeConfigProfileUuid": profile_uuid, "activeInbounds": [{"uuid": u} for u in inbound_uuids]},
        }
        self.resources["nodes"].append(node)
        return node

    def seed_host(self, remark, address, profile_uuid, inbound_uuid, port=443, sni=None, fingerprint="chrome"):
        host = {
            "uuid": str(uuid.uuid4()), "remark": remark, "address": address, "port": port,
            "sni": sni or address, "fingerprint": fingerprint, "securityLayer": "DEFAULT",
            "inbound": {"configProfileUuid": profile_uuid, "configProfileInboundUuid": inbound_uuid},
        }
        self.resources["hosts"].append(host)
        return host

    def _hosts_request(self, command, path, body):
        hosts = self.resources["hosts"]
        if path == "/api/hosts" and command == "GET":
            return 200, {"response": copy.deepcopy(hosts)}
        if path == "/api/hosts" and command == "POST":
            if "inbound" not in (body or {}):
                return 200, {"response": {}}
            ib = body["inbound"]
            host = self.seed_host(
                body["remark"], body["address"], ib["configProfileUuid"], ib["configProfileInboundUuid"],
                body.get("port"), body.get("sni"), body.get("fingerprint"),
            )
            return 200, {"response": copy.deepcopy(host)}
        if path == "/api/hosts" and command == "PATCH":
            host = next((h for h in hosts if h["uuid"] == body["uuid"]), None)
            if host is None:
                return 404, {"errorCode": "A029", "message": "Host not found"}
            for key, value in body.items():
                if key != "uuid":
                    host[key] = value
            return 200, {"response": copy.deepcopy(host)}
        if path.startswith("/api/hosts/") and command == "DELETE":
            key = path.rsplit("/", 1)[1]
            if not any(h["uuid"] == key for h in hosts):
                return 404, {"errorCode": "A029", "message": "Host not found"}
            self.resources["hosts"] = [h for h in hosts if h["uuid"] != key]
            return 200, {"response": {"isDeleted": True}}
        return None

    def inbound_uuid(self, profile_name, tag):
        profile = next(p for p in self.resources["config_profiles"] if p["name"] == profile_name)
        return uuid.uuid5(uuid.UUID(profile["uuid"]), tag).hex

    def _squads_request(self, command, path, body):
        squads = self.resources["internal_squads"]
        if path != "/api/internal-squads":
            return None
        if command == "GET":
            return 200, {"response": {"total": len(squads), "internalSquads": copy.deepcopy(squads)}}
        if command == "POST":
            if any(s["name"] == body["name"] for s in squads):
                return 409, {"errorCode": "A100", "message": "Internal squad name already exists"}
            squad = self.seed_squad(body["name"], body["inbounds"])
            return 200, {"response": copy.deepcopy(squad)}
        if command == "PATCH":
            squad = next((s for s in squads if s["uuid"] == body["uuid"]), None)
            if squad is None:
                return 404, {"errorCode": "A099", "message": "Internal squad not found"}
            if "inbounds" in body:  # cleanInbounds + createInbounds: full replace
                squad["inbounds"] = [{"uuid": u} for u in body["inbounds"]]
            return 200, {"response": copy.deepcopy(squad)}
        return None

    def _config_of(self, node):
        cp = (node.get("configProfile") or {}).get("activeConfigProfileUuid")
        profile = next((x for x in self.resources["config_profiles"] if x["uuid"] == cp), None)
        return copy.deepcopy(profile["config"]) if profile else None

    def _busy(self, key):
        job = self._start_jobs.get(key)
        return bool(self._profile_jobs.get(key)) or (job is not None and job["state"] == "active")

    def start_job(self, node, polls, source="in-flight"):
        """A START_NODE job that already set isConnecting and read the profile as it is now (e.g. remnanode restart)."""
        self._start_jobs[node["uuid"]] = {"state": "active", "polls": polls, "snapshot": self._config_of(node), "source": source}
        node["isConnecting"] = True
        self.job_log.append(("started", source))

    def _start_profile_job(self, node):
        key = node["uuid"]
        job = {"polls": self.profile_job_polls, "snapshot": self._config_of(node), "source": "profile",
               "rejected": self._busy(key)}
        self._profile_jobs.setdefault(key, []).append(job)
        node["isConnecting"] = True
        self.job_log.append(("started", "profile"))

    def _finish(self, node, job):
        key = node["uuid"]
        if job.get("rejected"):
            started = False
        else:
            started = self.restart_results.pop(0) if (job["source"] == "restart" and self.restart_results) else True
        self._stamp += 1
        node.update(isConnecting=False, isConnected=started,
                    lastStatusChange="2026-11-30T04:20:%02d.000Z" % self._stamp,
                    lastStatusMessage=None if started else "Request already in progress")
        if started:
            self.applied[key] = job["snapshot"]
        self.job_log.append(("finished", job["source"], self._stamp, started))

    def _tick(self, node):
        """One status GET: start a queued job, count running jobs down, end those that are due. True if any job ran."""
        key = node["uuid"]
        start = self._start_jobs.get(key)
        if start is not None and start["state"] == "queued":
            start.update(state="active", snapshot=self._config_of(node))
            node["isConnecting"] = True
            self.job_log.append(("started", start["source"]))
        running = ([start] if start is not None else []) + list(self._profile_jobs.get(key, []))
        if not running:
            return False
        for job in running:
            if job["polls"] > 0:
                job["polls"] -= 1
                continue
            if job is start:
                del self._start_jobs[key]
            else:
                self._profile_jobs[key].remove(job)
            self._finish(node, job)
        return True

    def _nodes_request(self, command, path, body):
        nodes = self.resources["nodes"]
        if path == "/api/nodes" and command == "GET":
            out = []
            for n in nodes:
                if n.get("isNeedToBeDeleted"):
                    seen = self._delete_seen.get(n["uuid"], 0) + 1
                    self._delete_seen[n["uuid"]] = seen
                    if seen > self.delete_polls:
                        continue
                out.append(copy.deepcopy(n))
            self.resources["nodes"] = [n for n in nodes if not (n.get("isNeedToBeDeleted") and self._delete_seen.get(n["uuid"], 0) > self.delete_polls)]
            return 200, {"response": out}
        if path == "/api/nodes" and command == "POST" and "configProfile" not in (body or {}):
            return 200, {"response": {}}  # client tests post arbitrary bodies
        if path == "/api/nodes" and command == "POST":
            if any(n["address"] == body["address"] for n in nodes):
                return 409, {"errorCode": "A034", "message": "Node address already exists"}
            node = self.seed_node(
                body["name"], body["address"], body["configProfile"]["activeConfigProfileUuid"],
                body["configProfile"]["activeInbounds"], body.get("port") or 2222, body.get("countryCode", "XX"),
            )
            return 200, {"response": copy.deepcopy(node)}
        if path == "/api/nodes" and command == "PATCH":
            node = next((n for n in nodes if n["uuid"] == body["uuid"]), None)
            if node is None:
                return 404, {"errorCode": "A011", "message": "Node not found"}
            for key in ("address", "port", "countryCode"):
                if key in body:
                    node[key] = body[key]
            if "configProfile" in body:
                cp = body["configProfile"]
                node["configProfile"] = {
                    "activeConfigProfileUuid": cp["activeConfigProfileUuid"],
                    "activeInbounds": [{"uuid": u} for u in cp["activeInbounds"]],
                }
            return 200, {"response": copy.deepcopy(node)}
        if path.startswith("/api/nodes/") and path.endswith("/actions/restart") and command == "POST":
            key = path.split("/")[3]
            node = next((n for n in nodes if n["uuid"] == key), None)
            if node is None:
                return 404, {"errorCode": "A011", "message": "Node not found"}
            self.restart_requests.append(copy.deepcopy(body))
            existing = self._start_jobs.get(key)
            if existing is None:
                self._start_jobs[key] = {"state": "queued", "polls": self.restart_polls, "snapshot": None, "source": "restart"}
                self.job_log.append(("restart", "queued"))
            else:  # jobId START_NODE-<uuid> exists: the Panel answers eventSent and adds nothing
                self.job_log.append(("restart", "merged" if existing["state"] == "queued" else "dropped"))
            return 200, {"response": {"eventSent": True}}
        if path.startswith("/api/nodes/"):
            key = path.rsplit("/", 1)[1]
            node = next((n for n in nodes if n["uuid"] == key), None)
            if node is None:
                return 404, {"errorCode": "A011", "message": "Node not found"}
            if command == "DELETE":
                node["isNeedToBeDeleted"] = True
                return 200, {"response": True}
            if command == "GET":
                count = self.node_gets.get(key, 0) + 1
                self.node_gets[key] = count
                if self._tick(node):
                    return 200, {"response": copy.deepcopy(node)}
                if self.connect_after is not None and count >= self.connect_after:
                    node["isConnected"] = True
                else:
                    node["lastStatusMessage"] = self.node_status_message
                return 200, {"response": copy.deepcopy(node)}
        return None

    def fail_next(self, status, code, message):
        self._errors.append((status, code, message))

    def fail_on(self, method, path_prefix, status, code="A000", message="injected", times=1):
        """Fail the next `times` requests matching method and path prefix; unrelated requests pass untouched.

        Unlike fail_next it consumes only MATCHING requests. When it and retry_status both apply to one GET, fail_on wins.
        """
        self._fail_on.append({"method": method, "prefix": path_prefix, "status": status, "code": code,
                              "message": message, "times": times})

    def retry_status(self, n, status, retry_after=None):
        """Answer the next n GET requests of any path with `status` (optional Retry-After); meant for retry tests."""
        self._retry.append({"n": n, "status": status, "retry_after": retry_after})

    @property
    def url(self):
        return "http://127.0.0.1:%d" % self.server.server_address[1]

    def __enter__(self):
        panel = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, status, payload, headers=None):
                raw = json.dumps(payload).encode()
                self.send_response(status)
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _handle(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length)) if length else None
                if panel.hang:
                    threading.Event().wait(8)
                    return
                entry = {"method": self.command, "path": self.path, "headers": dict(self.headers), "json": body}
                if self.path == "/api/system/metadata":
                    panel.meta_requests.append(entry)
                    return self._send(200, {"response": {"version": panel.panel_version}})
                panel.requests.append(entry)
                for rule in list(panel._fail_on):
                    if rule["method"] == self.command and self.path.startswith(rule["prefix"]):
                        rule["times"] -= 1
                        if rule["times"] <= 0:
                            panel._fail_on.remove(rule)
                        return self._send(rule["status"], {"errorCode": rule["code"], "message": rule["message"]})
                if self.command == "GET" and panel._retry:
                    rule = panel._retry[0]
                    rule["n"] -= 1
                    if rule["n"] <= 0:
                        panel._retry.pop(0)
                    extra = {"Retry-After": str(rule["retry_after"])} if rule["retry_after"] is not None else None
                    return self._send(rule["status"], {"errorCode": "A000", "message": "injected"}, extra)
                if panel._errors:
                    status, code, message = panel._errors.pop(0)
                    return self._send(status, {"errorCode": code, "message": message})
                if self.command == "GET" and self.path == "/api/keygen":
                    return self._send(200, {"response": {"secretKey": secrets.token_hex(24)}})
                if self.command == "GET" and self.path == "/api/system/tools/x25519/generate":
                    return self._send(200, {"response": {"keypairs": [
                        {"publicKey": "pub" + secrets.token_hex(8), "privateKey": "key" + secrets.token_hex(20)}
                        for _ in range(30)]}})
                handled = panel._profiles_request(self.command, self.path, body)
                if handled:
                    return self._send(*handled)
                for extra in (panel._users_request, panel._squads_request, panel._nodes_request, panel._hosts_request):
                    handled = extra(self.command, self.path, body)
                    if handled:
                        return self._send(*handled)
                return self._send(200, {"response": {}})

            do_GET = do_POST = do_PATCH = do_DELETE = _handle

        # bound (and listening) before the serving thread starts: no readiness race
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
