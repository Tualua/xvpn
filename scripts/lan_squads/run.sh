#!/usr/bin/env bash
# Squad LAN render gate (LSQ-05): renders the production node profile template for every case of
# scripts/lan_squads/render.yml and compares the raw text byte for byte with scripts/lan_squads/golden/<case>.raw.json,
# so a template change that alters an old branch fails. Output: "lan_squads: OK (<n> cases)" or a "FAIL <case id>"
# line and exit 1. No podman and no Xray: pure template rendering.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
export ANSIBLE_COLLECTIONS_PATH="${ANSIBLE_COLLECTIONS_PATH:-$ROOT/.ansible/collections}"

command -v ansible-playbook >/dev/null 2>&1 || { echo "ansible-playbook is required but is not on PATH" >&2; exit 1; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

LOG="$WORK/play.log"
if ! ANSIBLE_NOCOLOR=1 ansible-playbook -i localhost, scripts/lan_squads/render.yml -e "xvpn_lan_squads_work=$WORK" >"$LOG" 2>&1; then
  grep -ohE 'FAIL [A-Za-z0-9_.-]+' "$LOG" | sort -u || true
  if ! grep -q 'FAIL ' "$LOG"; then
    tail -n 40 "$LOG" >&2
    echo "FAIL render"
  fi
  exit 1
fi

cases="$(find "$WORK" -maxdepth 1 -name '*.ok' | wc -l)"
echo "lan_squads: OK (${cases} cases)"

if ! ANSIBLE_NOCOLOR=1 ansible-playbook -i localhost, scripts/lan_squads/validate_smoke.yml >"$WORK/validate.log" 2>&1; then
  tail -n 40 "$WORK/validate.log" >&2
  echo "FAIL validate_smoke"
  exit 1
fi
grep -h 'validate_smoke: OK' "$WORK/validate.log" | sed 's/^[^v]*//; s/"$//'
