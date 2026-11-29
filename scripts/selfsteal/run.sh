#!/usr/bin/env bash
# Self-steal regression gate (STEAL-01, STEAL-03, NODE-03): renders the production edge and node templates, runs the
# pinned Traefik and decoy images, Pebble and a pinned native Xray (Reality server plus a real Vision client) and
# executes the case matrix. Output: "selfsteal: OK (<n> cases)" or "FAIL <case id>" lines and exit 1.
# Rootful podman on a CI runner; SELinux is not enforced there, so this proves protocol and routing semantics only.
# No-LAN leg: the role template without the sink override must block an own non-private address (LAN-03).
# LAN leg: the role template in LAN mode (names incl. *.local, own/loopback/undeclared blocked, DNS-DIRECT pinned).
# Hook: XVPN_SELFSTEAL_BREAK=sni-strict removes sniStrict from the rendered copy to prove the matrix fails.
# Cache: XVPN_SELFSTEAL_CACHE_DIR holds downloads by sha256; a cached file is used only after its sha256 verified.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

for tool in podman curl openssl python3 ansible-playbook sha256sum ss tar; do
  command -v "$tool" >/dev/null 2>&1 || { echo "$tool is required but is not on PATH" >&2; exit 1; }
done

for port in 8080 8443 4443 10808 14000 15000 8053 8055 18080 18090 18091 18092 18093 18094 18095; do
  if [ -n "$(ss -H -ltn "sport = :${port}")" ]; then
    echo "FAIL port-preflight ${port}"
    exit 1
  fi
done

BREAK="${XVPN_SELFSTEAL_BREAK:-}"
case "$BREAK" in
  "" | sni-strict) ;;
  *) echo "unknown XVPN_SELFSTEAL_BREAK value" >&2; exit 1 ;;
esac

WORK="$(mktemp -d)"
TRAEFIK_C="xvpn-selfsteal-traefik"
DECOY_C="xvpn-selfsteal-decoy"
PIDS=()
cleanup() {
  podman rm -f "$TRAEFIK_C" "$DECOY_C" >/dev/null 2>&1 || true
  local pid
  for pid in "${PIDS[@]:-}"; do
    [ -n "$pid" ] && kill "$pid" >/dev/null 2>&1 || true
  done
  rm -rf "$WORK"
}
trap cleanup EXIT

DOMAIN=node.test
TRAEFIK_IMAGE="$(sed -n 's/^xvpn_edge_traefik_image:[[:space:]]*//p' roles/edge/defaults/main.yml)"
[ -n "$TRAEFIK_IMAGE" ] || { echo "FAIL traefik-image-pin"; exit 1; }
DECOY_IMAGE="$(sed -n 's/^xvpn_edge_decoy_image:[[:space:]]*//p' roles/edge/defaults/main.yml)"
[ -n "$DECOY_IMAGE" ] || { echo "FAIL decoy-image-pin"; exit 1; }

# 1. Pinned downloads: sha256 verified, also for a cached file.
CACHE="${XVPN_SELFSTEAL_CACHE_DIR:-}"
PEBBLE_URL=https://github.com/letsencrypt/pebble/releases/download/v2.10.3
CERT_URL=https://raw.githubusercontent.com/letsencrypt/pebble/v2.10.3/test/certs
XRAY_URL=https://github.com/XTLS/Xray-core/releases/download/v26.11.9/Xray-linux-64.zip
mkdir -p "$WORK/dl" "$WORK/pebble/certs/localhost" "$WORK/acme" "$WORK/ca" "$WORK/xray"
fetch_pinned() { # <url> <dest> <sha256>
  local url="$1" dest="$2" sha="$3"
  if [ -n "$CACHE" ] && [ -f "$CACHE/$sha" ] && echo "$sha  $CACHE/$sha" | sha256sum -c --quiet - >/dev/null 2>&1; then
    cp "$CACHE/$sha" "$dest"
    return 0
  fi
  curl -fsSL --retry 5 --retry-all-errors --retry-delay 2 -o "$dest" "$url"
  echo "$sha  $dest" | sha256sum -c --quiet - || { echo "FAIL download-sha256 $url"; exit 1; }
  if [ -n "$CACHE" ]; then
    mkdir -p "$CACHE"
    cp "$dest" "$CACHE/$sha"
  fi
}
fetch_pinned "$PEBBLE_URL/pebble-linux-amd64.tar.gz" "$WORK/dl/pebble.tar.gz" 7e33cf3e426b67e9e647c44e8cc91683caa8ab331f7a99e5e27fcee291c4c7e2
fetch_pinned "$PEBBLE_URL/pebble-challtestsrv-linux-amd64.tar.gz" "$WORK/dl/challtestsrv.tar.gz" 00b2c5ef525cd8ad56cda898a7cac6169a10b0fd3f2a7456fe0cec92e7b36cb6
fetch_pinned "$CERT_URL/pebble.minica.pem" "$WORK/pebble/certs/pebble.minica.pem" 0c502e52627ff7de972c7e9e065640103b4589b4e2d23d3fcf21bef1e3c8c67c
fetch_pinned "$CERT_URL/localhost/cert.pem" "$WORK/pebble/certs/localhost/cert.pem" c87fb918d9bac8db11aa54493b5f0cf6e0725a3fe73f617d1c64737e1ab4caf9
fetch_pinned "$CERT_URL/localhost/key.pem" "$WORK/pebble/certs/localhost/key.pem" 0977979255b0e0721c17335c056b627f66a43cf56e5a52f3cda81fb111ecf00e
fetch_pinned "$XRAY_URL" "$WORK/dl/xray.zip" b651f7e1d9966ee2c1b1ee1bf8b52c72771824d3065dce96bbc8bcc19ed95f82
tar -xzf "$WORK/dl/pebble.tar.gz" -C "$WORK/dl"
tar -xzf "$WORK/dl/challtestsrv.tar.gz" -C "$WORK/dl"
python3 -I -m zipfile -e "$WORK/dl/xray.zip" "$WORK/xray"
XRAY="$WORK/xray/xray"
chmod +x "$WORK/dl/pebble-linux-amd64/linux/amd64/pebble" \
  "$WORK/dl/pebble-challtestsrv-linux-amd64/linux/amd64/pebble-challtestsrv" "$XRAY"
cp "$WORK/pebble/certs/pebble.minica.pem" "$WORK/ca/ca.pem"

# 2. Pebble and challtestsrv.
cat >"$WORK/pebble/config.json" <<JSON
{"pebble": {"listenAddress": "127.0.0.1:14000", "managementListenAddress": "127.0.0.1:15000",
  "certificate": "$WORK/pebble/certs/localhost/cert.pem", "privateKey": "$WORK/pebble/certs/localhost/key.pem",
  "httpPort": 8080, "tlsPort": 5001, "ocspResponderURL": "", "externalAccountBindingRequired": false}}
JSON
"$WORK/dl/pebble-challtestsrv-linux-amd64/linux/amd64/pebble-challtestsrv" -http01 "" -https01 "" -tlsalpn01 "" -doh "" \
  -dnsserver 127.0.0.1:8053 -management 127.0.0.1:8055 -defaultIPv4 127.0.0.1 -defaultIPv6 "" >"$WORK/challtestsrv.log" 2>&1 &
PIDS+=("$!")
PEBBLE_VA_NOSLEEP=1 PEBBLE_WFE_NONCEREJECT=0 "$WORK/dl/pebble-linux-amd64/linux/amd64/pebble" \
  -config "$WORK/pebble/config.json" -dnsserver 127.0.0.1:8053 >"$WORK/pebble.log" 2>&1 &
PIDS+=("$!")
for _ in $(seq 1 60); do
  curl -fsS --cacert "$WORK/pebble/certs/pebble.minica.pem" https://127.0.0.1:15000/roots/0 -o "$WORK/issuer-root.pem" 2>/dev/null && break
  sleep 1
done
if [ ! -s "$WORK/issuer-root.pem" ]; then
  for f in pebble.log challtestsrv.log; do echo "--- $f"; tail -n 20 "$WORK/$f" || true; done
  echo "FAIL pebble-root"
  exit 1
fi

# 3. Render the production templates.
ansible-playbook -i localhost, scripts/selfsteal/render.yml -e "xvpn_selfsteal_work=$WORK/r" >"$WORK/render.log" 2>&1 \
  || { cat "$WORK/render.log"; echo "FAIL render"; exit 1; }
R="$WORK/r"
if [ "$BREAK" = "sni-strict" ]; then
  echo "notice: XVPN_SELFSTEAL_BREAK=sni-strict active, expect FAIL foreign-sni"
  grep -q 'sniStrict: true' "$R/dynamic/00-edge.yml" || { echo "sniStrict not found in the rendered copy"; exit 1; }
  sed -i '/sniStrict: true/d' "$R/dynamic/00-edge.yml"
fi

# 4. Decoy and Traefik.
podman run -d --name "$DECOY_C" -p 127.0.0.1:18080:8080 --log-driver k8s-file \
  -v "$R/edge-home/decoy/site:/usr/share/nginx/html:ro" -v "$R/decoy/conf.d:/etc/nginx/conf.d:ro" \
  "$DECOY_IMAGE" >/dev/null
start_traefik() {
  podman rm -f "$TRAEFIK_C" >/dev/null 2>&1 || true
  podman run -d --name "$TRAEFIK_C" --network host --log-driver k8s-file \
    -v "$R/static:/etc/traefik/static:ro" -v "$R/dynamic:/etc/traefik/dynamic:ro" \
    -v "$WORK/acme:/acme" -v "$WORK/ca:/etc/traefik/ca:ro" \
    -e LEGO_CA_CERTIFICATES=/etc/traefik/ca/ca.pem \
    "$TRAEFIK_IMAGE" --configFile=/etc/traefik/static/traefik.yml >/dev/null
}
start_traefik

# 5. Keys and Xray: generated at runtime, never committed.
KEYS="$("$XRAY" x25519)"
PRIV="$(sed -n 's/^[Pp]rivate[ ]*[Kk]ey:[[:space:]]*//p' <<<"$KEYS" | head -n1)"
PUB="$(sed -n 's/^Password[^:]*:[[:space:]]*//p' <<<"$KEYS" | head -n1)"
[ -n "$PUB" ] || PUB="$(sed -n 's/^[Pp]ublic[ ]*[Kk]ey:[[:space:]]*//p' <<<"$KEYS" | head -n1)"
[ -n "$PRIV" ] && [ -n "$PUB" ] || { echo "FAIL keygen"; exit 1; }
UUID="$(python3 -c 'import uuid;print(uuid.uuid4())')"
SID="$(openssl rand -hex 8)"
export PRIV PUB UUID SID WORK

write_server() { # <xver> [profile file under $WORK/r, default profile.json] [force-dnsdirect, TEST ONLY]
  XVER="$1" PROFILE="${2:-profile.json}" FORCE="${3:-}" python3 - <<'PY'
import json, os, sys

# The declared production profile (roles/node/templates/config-profile.json.j2 plus the shared test sink override,
# rendered to profile.json by render.yml) gets only what the Panel would add: the listen address and a test port,
# the Reality keys, and the client with flow xtls-rprx-vision.
cfg = json.load(open(os.environ["WORK"] + "/r/" + os.environ["PROFILE"]))
inbound = cfg["inbounds"][0]
inbound["listen"] = "127.0.0.1"
inbound["port"] = 4443
inbound["settings"]["clients"] = [{"id": os.environ["UUID"], "flow": "xtls-rprx-vision"}]
reality = inbound["streamSettings"]["realitySettings"]
reality["xver"] = int(os.environ["XVER"])
reality["privateKey"] = os.environ["PRIV"]
reality["shortIds"] = [os.environ["SID"]]
dns = cfg.get("dns") or {}
if dns.get("servers"):
    # Test copy only: the stubs listen on 15353 (the role renders 53), so the dns servers and the DNS-DIRECT allow rule
    # follow it, and the debug log shows the Xray DNS order lines the cases read.
    cfg["log"]["loglevel"] = "debug"
    for server in dns["servers"]:
        if isinstance(server, dict):
            server["port"] = 15353
    for outbound in cfg["outbounds"]:
        if outbound.get("tag") == "DNS-DIRECT":
            outbound["settings"]["finalRules"][0]["port"] = "15353"
    if os.environ["FORCE"] == "force-dnsdirect":
        # TEST ONLY, never in a role template: sends client traffic to the stub upstream and to loopback into
        # DNS-DIRECT after the dns-tag rule, which proves the DNS-DIRECT pin (finalRules) blocks everything but DNS.
        cfg["routing"]["rules"].insert(
            1, {"type": "field", "ip": ["127.9.0.99/32", "127.0.0.1/32"], "outboundTag": "DNS-DIRECT"}
        )
    allow = [o for o in cfg["outbounds"] if o.get("tag") == "DNS-DIRECT"][0]["settings"]["finalRules"][0]
    if allow["port"] != "15353" or any(isinstance(x, dict) and x["port"] != 15353 for x in dns["servers"]):
        print("FAIL dnsdirect-port-rewrite")
        sys.exit(1)
json.dump(cfg, open(os.environ["WORK"] + "/xs.json", "w"))
PY
}
python3 - <<'PY'
import json, os

cfg = {
    "log": {"loglevel": "warning"},
    "inbounds": [{"listen": "127.0.0.1", "port": 10808, "protocol": "socks", "settings": {"udp": False}}],
    "outbounds": [{
        "protocol": "vless",
        "settings": {"vnext": [{"address": "127.0.0.1", "port": 4443, "users": [
            {"id": os.environ["UUID"], "encryption": "none", "flow": "xtls-rprx-vision"}]}]},
        "streamSettings": {"network": "tcp", "security": "reality", "realitySettings": {
            "serverName": "node.test", "fingerprint": "chrome", "publicKey": os.environ["PUB"],
            "shortId": os.environ["SID"], "spiderX": "/"}},
    }],
}
json.dump(cfg, open(os.environ["WORK"] + "/xc.json", "w"))
PY
wait_port() { # <port>
  for _ in $(seq 1 30); do
    (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null && return 0
    sleep 1
  done
  return 1
}
XS_PID=""
start_server() {
  [ -z "$XS_PID" ] || { kill "$XS_PID" >/dev/null 2>&1 || true; wait "$XS_PID" 2>/dev/null || true; }
  "$XRAY" run -c "$WORK/xs.json" >>"$WORK/xs.log" 2>&1 &
  XS_PID="$!"
  PIDS+=("$XS_PID")
  wait_port 4443 || { tail -n 20 "$WORK/xs.log"; echo "FAIL xray-server"; exit 1; }
}
write_server 0
start_server
"$XRAY" run -c "$WORK/xc.json" >"$WORK/xc.log" 2>&1 &
PIDS+=("$!")
wait_port 10808 || { tail -n 20 "$WORK/xc.log"; echo "FAIL xray-client"; exit 1; }

# 6. Certificate wait while Xray holds the Reality port (HTTP-01 does not need the TLS port).
cert_probe() {
  echo | openssl s_client -connect 127.0.0.1:8443 -servername "$DOMAIN" -CAfile "$WORK/issuer-root.pem" \
    -verify_return_error -verify_hostname "$DOMAIN" 2>&1 | grep -q 'Verify return code: 0 (ok)'
}
ready=0
for _ in $(seq 1 60); do
  if cert_probe; then ready=1; break; fi
  sleep 2
done
if [ "$ready" -ne 1 ]; then
  podman logs "$TRAEFIK_C" 2>&1 | tail -40 || true
  echo "FAIL cert-issue"
  exit 1
fi

# 7. Loopback sinks.
mkdir -p "$WORK/sink-ok" "$WORK/sink-forbidden"
printf 'xvpn-selfsteal-sink-ok' >"$WORK/sink-ok/marker"
printf 'xvpn-selfsteal-sink-forbidden' >"$WORK/sink-forbidden/marker"
python3 -m http.server 18090 --bind 127.0.0.1 -d "$WORK/sink-ok" >"$WORK/sink-ok.log" 2>&1 &
PIDS+=("$!")
python3 -m http.server 18091 --bind 127.0.0.1 -d "$WORK/sink-forbidden" >"$WORK/sink-forbidden.log" 2>&1 &
PIDS+=("$!")
# undeclared private address for the no-LAN leg
mkdir -p "$WORK/sink-nolan"
printf 'xvpn-selfsteal-sink-forbidden' >"$WORK/sink-nolan/marker"
python3 -m http.server 18094 --bind 127.7.0.5 -d "$WORK/sink-nolan" >"$WORK/sink-nolan.log" 2>&1 &
PIDS+=("$!")
wait_port 18090 && wait_port 18091 || { echo "FAIL sinks"; exit 1; }

# LAN leg fixtures: a LAN host (127.9.0.2), a forbidden marker on the node's own LAN address (127.9.0.10), a forbidden
# marker on the stub upstream address (127.9.0.99:18095, its request log must stay empty) and four UDP DNS stubs on 15353.
mkdir -p "$WORK/lan-ok" "$WORK/lan-own" "$WORK/lan-upstream"
printf 'xvpn-lan-host-ok' >"$WORK/lan-ok/marker"
printf 'xvpn-selfsteal-sink-forbidden' >"$WORK/lan-own/marker"
printf 'xvpn-selfsteal-sink-forbidden' >"$WORK/lan-upstream/marker"
python3 -m http.server 18092 --bind 127.9.0.2 -d "$WORK/lan-ok" >"$WORK/lan-ok.log" 2>&1 &
PIDS+=("$!")
python3 -m http.server 18093 --bind 127.9.0.10 -d "$WORK/lan-own" >"$WORK/lan-own.log" 2>&1 &
PIDS+=("$!")
python3 -m http.server 18095 --bind 127.9.0.99 -d "$WORK/lan-upstream" >"$WORK/upstream-http.log" 2>&1 &
PIDS+=("$!")
STUB="extensions/molecule/shared/files/xvpn_lan_dns.py"
STUB_NAMES=()
STUB_PIDS=()
start_stub() { # <name> <listen address> <record args...>
  local name="$1" addr="$2"
  shift 2
  python3 -I "$STUB" --listen "$addr" --port 15353 --log "$WORK/dns-$name.log" "$@" &
  STUB_NAMES+=("$name@$addr")
  STUB_PIDS+=("$!")
  PIDS+=("$!")
}
start_stub corp 127.9.0.53 --record fileserver.corp.test=127.9.0.2 --record own.corp.test=127.9.0.10 --record priv.corp.test=127.7.0.5
start_stub lab 127.9.0.54 --record app.lab.test=127.9.0.2
start_stub local 127.9.0.55 --record files.corp.local=127.9.0.2 --record other.corp.local=127.9.0.2
LOCAL_STUB_PID="${STUB_PIDS[2]}"
# decoys on the upstream stub: internal names the upstream must never be asked for
start_stub upstream 127.9.0.99 --record outside.example.test=198.51.100.77 --record files.corp.local=127.9.0.2 \
  --record other.corp.local=127.9.0.2

# 8. Cases.
FAILED=()
CASES=0
fail() { echo "FAIL $1"; FAILED+=("$1"); }
sclient() { # <args...>; the handshake output, never hangs
  timeout 20 openssl s_client "$@" </dev/null 2>&1 || true
}
via_client() { # <url>
  curl -sS --max-time 15 --socks5-hostname 127.0.0.1:10808 "$1" 2>&1 || true
}

CASES=$((CASES + 1))
code="$(curl -sS --max-time 20 --resolve "$DOMAIN:4443:127.0.0.1" --cacert "$WORK/issuer-root.pem" -o /dev/null \
  -w '%{http_code} %{http_version}' "https://$DOMAIN:4443/" 2>&1 || true)"
out="$(sclient -connect 127.0.0.1:4443 -servername "$DOMAIN" -alpn h2 -CAfile "$WORK/issuer-root.pem")"
if [ "$code" = "200 2" ] && grep -q 'TLSv1.3' <<<"$out" && grep -q 'ALPN protocol: h2' <<<"$out" \
  && grep -q 'Verify return code: 0 (ok)' <<<"$out"; then
  echo "ok valid-sni"
else
  fail valid-sni
  echo "http: $code"; echo "$out" | tail -n 25
fi

# The decoy through Reality: the rendered site of the production decoy tasks and its own strict 404.
CASES=$((CASES + 1))
code="$(curl -sS --max-time 20 --resolve "$DOMAIN:4443:127.0.0.1" --cacert "$WORK/issuer-root.pem" \
  -o "$WORK/decoy-body" -w '%{http_code}' "https://$DOMAIN:4443/" 2>&1 || true)"
if [ "$code" = "200" ] && cmp -s "$WORK/decoy-body" "$R/edge-home/decoy/site/index.html"; then
  echo "ok decoy-template"
else
  fail decoy-template
  echo "http: $code"; head -c 600 "$WORK/decoy-body" || true
fi

CASES=$((CASES + 1))
code="$(curl -sS --max-time 20 --resolve "$DOMAIN:4443:127.0.0.1" --cacert "$WORK/issuer-root.pem" \
  -o "$WORK/decoy-404" -w '%{http_code}' "https://$DOMAIN:4443/no-such-page" 2>&1 || true)"
if [ "$code" = "404" ] && cmp -s "$WORK/decoy-404" "$R/edge-home/decoy/site/404.html" \
  && ! grep -q '404 page not found' "$WORK/decoy-404" && ! grep -qi 'nginx' "$WORK/decoy-404"; then
  echo "ok decoy-404"
else
  fail decoy-404
  echo "http: $code"; head -c 600 "$WORK/decoy-404" || true
fi

# A handshake that leaks nothing: an alert or no certificate, never the Traefik default certificate or its 404.
no_leak() { # <id> <output>
  if { grep -q 'alert number 112' <<<"$2" || grep -q 'no peer certificate available' <<<"$2"; } \
    && ! grep -q 'TRAEFIK DEFAULT CERT' <<<"$2" && ! grep -q '404 page not found' <<<"$2"; then
    echo "ok $1"
  else
    fail "$1"
    echo "$2" | tail -n 25
  fi
}
e2e_ok() { [ "$(via_client http://127.0.0.1:18090/marker)" = "xvpn-selfsteal-sink-ok" ]; }
# retry the client request until it succeeds (restarts need a moment)
e2e_wait() {
  local _
  for _ in $(seq 1 15); do
    e2e_ok && return 0
    sleep 2
  done
  return 1
}

CASES=$((CASES + 1))
out="$(sclient -connect 127.0.0.1:8443 -servername "$DOMAIN" -CAfile "$WORK/issuer-root.pem" -verify_hostname "$DOMAIN")"
out2="$(sclient -connect 127.0.0.1:8443 -servername evil.invalid)"
if grep -q 'Verify return code: 0 (ok)' <<<"$out" && ! grep -q 'TRAEFIK DEFAULT CERT' <<<"$out2" \
  && { grep -q 'alert number 112' <<<"$out2" || grep -q 'no peer certificate available' <<<"$out2"; }; then
  echo "ok direct-loopback"
else
  fail direct-loopback
  echo "$out" | tail -n 15; echo "$out2" | tail -n 15
fi

CASES=$((CASES + 1))
no_leak foreign-sni "$(sclient -connect 127.0.0.1:4443 -servername evil.invalid)"
CASES=$((CASES + 1))
no_leak no-sni "$(sclient -connect 127.0.0.1:4443 -noservername)"

CASES=$((CASES + 1))
got="$(via_client http://127.0.0.1:18090/marker)"
if [ "$got" = "xvpn-selfsteal-sink-ok" ]; then
  echo "ok client-e2e"
else
  fail client-e2e
  echo "got: $got"; tail -n 20 "$WORK/xs.log" "$WORK/xc.log"
fi

CASES=$((CASES + 1))
got="$(via_client http://127.0.0.1:18091/marker)"
sleep 1
# the production profile routes private destinations to BLOCK (blackhole) before the freedom finalRules apply
if ! grep -q 'xvpn-selfsteal-sink-forbidden' <<<"$got" && grep -Eq 'tcp:127\.0\.0\.1:18091 \[[^]]*-> BLOCK\]' "$WORK/xs.log"; then
  echo "ok client-private-blocked"
else
  fail client-private-blocked
  echo "got: $got"; tail -n 20 "$WORK/xs.log"
fi

# Domain and IPv4-mapped destinations that resolve to a private address must hit the BLOCK rule too (routing
# domainStrategy IPIfNonMatch). Only log lines written after the request count, and the sink must not answer.
blocked_dest() { # <case> <url> <log-regex>
  local name="$1" url="$2" re="$3" before got
  CASES=$((CASES + 1))
  before="$(wc -l <"$WORK/xs.log")"
  got="$(via_client "$url")"
  sleep 1
  if ! grep -Eq 'xvpn-selfsteal-sink-forbidden|xvpn-lan-host-ok' <<<"$got" && tail -n "+$((before + 1))" "$WORK/xs.log" | grep -Eq "$re"; then
    echo "ok $name"
  else
    fail "$name"
    echo "got: $got"; tail -n 20 "$WORK/xs.log"
  fi
}
blocked_dest client-private-domain http://localhost:18091/marker 'tcp:localhost:18091 \[[^]]*-> BLOCK\]'
blocked_dest client-private-mapped http://[::ffff:127.0.0.1]:18091/marker 'tcp:[^ ]*18091 \[[^]]*-> BLOCK\]'

CASES=$((CASES + 1))
podman stop -t 2 "$TRAEFIK_C" >/dev/null
down_ok=0
e2e_ok || down_ok=1
start_traefik
ready=0
for _ in $(seq 1 30); do
  if cert_probe; then ready=1; break; fi
  sleep 2
done
if [ "$down_ok" -eq 1 ] && [ "$ready" -eq 1 ] && e2e_wait; then
  echo "ok traefik-down"
else
  fail traefik-down
  echo "failed while down: $down_ok (1 = ok), cert back: $ready"
fi

# No-LAN leg (LAN-03): the role template without the sink override. The own address 198.51.100.10 is not private, so
# without the own rule it would go to DIRECT; the undeclared private address stays blocked.
write_server 0 profile-nolan.json
start_server
blocked_dest nolan-own-public http://198.51.100.10:18094/marker 'tcp:198\.51\.100\.10:18094 \[[^]]*-> BLOCK\]'
blocked_dest nolan-private http://127.7.0.5:18094/marker 'tcp:127\.7\.0\.5:18094 \[[^]]*-> BLOCK\]'

# LAN leg (LAN-01..03, D-06): the role template in LAN mode, no override. 127.9.0.0/24 is the declared LAN.
lan_ok() { [ "$(via_client http://127.9.0.2:18092/marker)" = "xvpn-lan-host-ok" ]; }
lan_wait() {
  local _
  for _ in $(seq 1 15); do
    lan_ok && return 0
    sleep 2
  done
  return 1
}
lan_case() { # <case> <url>: the LAN marker must come back through the client
  local got
  CASES=$((CASES + 1))
  got="$(via_client "$2")"
  if [ "$got" = "xvpn-lan-host-ok" ]; then
    echo "ok $1"
  else
    fail "$1"
    echo "got: $got"; tail -n 20 "$WORK/xs.log"
  fi
}
stubs_alive() {
  local i
  for i in "${!STUB_PIDS[@]}"; do
    kill -0 "${STUB_PIDS[$i]}" 2>/dev/null || { echo "FAIL lan-stubs ${STUB_NAMES[$i]}"; exit 1; }
  done
}
write_server 0 profile-lan.json
start_server
lan_wait || { tail -n 30 "$WORK/xs.log"; echo "FAIL lan-ip"; exit 1; }
stubs_alive
lan_case lan-ip http://127.9.0.2:18092/marker
lan_case lan-name http://fileserver.corp.test:18092/marker
lan_case lan-name-second-group http://app.lab.test:18092/marker
lan_case lan-local-name http://files.corp.local:18092/marker
blocked_dest lan-own-in-lan http://127.9.0.10:18093/marker 'tcp:127\.9\.0\.10:18093 \[[^]]*-> BLOCK\]'
blocked_dest lan-loopback http://127.0.0.1:18091/marker 'tcp:127\.0\.0\.1:18091 \[[^]]*-> BLOCK\]'
blocked_dest lan-undeclared http://127.7.0.5:18094/marker 'tcp:127\.7\.0\.5:18094 \[[^]]*-> BLOCK\]'
blocked_dest lan-domain-own http://own.corp.test:18093/marker 'tcp:own\.corp\.test:18093 \[[^]]*-> BLOCK\]'
blocked_dest lan-domain-undeclared http://priv.corp.test:18094/marker 'tcp:priv\.corp\.test:18094 \[[^]]*-> BLOCK\]'

# A name outside every LAN domain is resolved by the upstream stub only (curl's connect outcome to the TEST-NET address
# differs between runners and is not asserted). The stub sits on loopback, so this also proves that a loopback upstream
# passes DNS-DIRECT.
CASES=$((CASES + 1))
got="$(via_client http://outside.example.test:18092/marker)"
sleep 1
if ! grep -q 'xvpn-lan-host-ok' <<<"$got" && grep -qx 'outside.example.test' "$WORK/dns-upstream.log"; then
  echo "ok lan-upstream-public"
else
  fail lan-upstream-public
  echo "got: $got"; cat "$WORK/dns-upstream.log" || true
fi

# D-06: with the corp.local server down, a corp.local name fails, Xray lists only that server for it and the upstream
# never sees a corp.local query.
CASES=$((CASES + 1))
kill "$LOCAL_STUB_PID" >/dev/null 2>&1 || true
wait "$LOCAL_STUB_PID" 2>/dev/null || true
before="$(wc -l <"$WORK/xs.log")"
got="$(via_client http://other.corp.local:18092/marker)"
sleep 1
if ! grep -q 'xvpn-lan-host-ok' <<<"$got" \
  && tail -n "+$((before + 1))" "$WORK/xs.log" | grep -Eq 'other\.corp\.local will use DNS in order: \[UDP:127\.9\.0\.55:15353\]$' \
  && ! grep -Eq 'corp\.local$' "$WORK/dns-upstream.log"; then
  echo "ok lan-local-down"
else
  fail lan-local-down
  echo "got: $got"; grep 'other.corp.local' "$WORK/xs.log" | tail -n 5; cat "$WORK/dns-upstream.log" || true
fi

# LAN stubs see only their own domains, and no internal name ever reached the upstream.
CASES=$((CASES + 1))
if [ -s "$WORK/dns-corp.log" ] && [ -s "$WORK/dns-lab.log" ] && [ -s "$WORK/dns-local.log" ] \
  && ! grep -Evq '(^|\.)corp\.test$' "$WORK/dns-corp.log" && ! grep -Evq '(^|\.)lab\.test$' "$WORK/dns-lab.log" \
  && ! grep -Evq '(^|\.)corp\.local$' "$WORK/dns-local.log" \
  && ! grep -Eq '(^|\.)(corp\.test|lab\.test|corp\.local)$' "$WORK/dns-upstream.log"; then
  echo "ok lan-dns-only-internal"
else
  fail lan-dns-only-internal
  for f in corp lab local upstream; do echo "--- dns-$f.log"; cat "$WORK/dns-$f.log" || true; done
fi

# DNS-DIRECT pin: a gate-only rule (TEST ONLY) forces client traffic to the upstream stub address and to loopback into
# DNS-DIRECT; its finalRules allow only DNS to the DNS set, so nothing connects, while DNS through it still works.
CASES=$((CASES + 1))
write_server 0 profile-lan.json force-dnsdirect
start_server
lan_wait || { tail -n 30 "$WORK/xs.log"; echo "FAIL lan-ip"; exit 1; }
before="$(wc -l <"$WORK/xs.log")"
got1="$(via_client http://127.9.0.99:18095/marker)"
got2="$(via_client http://127.0.0.1:18091/marker)"
got3="$(via_client http://fileserver.corp.test:18092/marker)"
sleep 1
if ! grep -q 'xvpn-selfsteal-sink-forbidden' <<<"$got1$got2" && ! grep -q 'GET ' "$WORK/upstream-http.log" \
  && [ "$got3" = "xvpn-lan-host-ok" ] \
  && tail -n "+$((before + 1))" "$WORK/xs.log" | grep -Eq 'tcp:127\.9\.0\.99:18095 \[[^]]*-> DNS-DIRECT\]'; then
  echo "ok dnsdirect-pinned"
else
  fail dnsdirect-pinned
  echo "got: $got1 | $got2 | $got3"; cat "$WORK/upstream-http.log" || true; tail -n 20 "$WORK/xs.log"
fi

write_server 0
start_server
e2e_wait || fail nolan-restore

# xver pairing: only the rendered copy under $WORK changes, never a role template.
CASES=$((CASES + 1))
write_server 1
start_server
if e2e_ok; then
  fail xver1-mismatch
else
  echo "ok xver1-mismatch"
fi

CASES=$((CASES + 1))
python3 - "$R/static/traefik.yml" <<'PY'
import sys

path = sys.argv[1]
text = open(path).read()
old = '    address: "127.0.0.1:8443"\n'
if old not in text:
    sys.exit("websecure address line not found in the rendered copy")
new = old + "    proxyProtocol:\n      trustedIPs:\n        - 127.0.0.1/32\n"
open(path, "w").write(text.replace(old, new, 1))
PY
start_traefik
code="000"
if e2e_wait; then
  code="$(curl -sS --max-time 20 --resolve "$DOMAIN:4443:127.0.0.1" --cacert "$WORK/issuer-root.pem" -o /dev/null \
    -w '%{http_code}' "https://$DOMAIN:4443/" 2>&1 || true)"
fi
if [ "$code" = "200" ]; then
  echo "ok xver1-proxyprotocol"
else
  fail xver1-proxyprotocol
  echo "http: $code"; podman logs "$TRAEFIK_C" 2>&1 | tail -n 15; tail -n 15 "$WORK/xs.log"
fi

if [ "${#FAILED[@]}" -gt 0 ]; then
  echo "selfsteal: ${#FAILED[@]} case(s) failed: ${FAILED[*]}"
  exit 1
fi
echo "selfsteal: OK ($CASES cases)"
