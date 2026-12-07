#!/usr/bin/env bash
# Smoke check of a deployed showroom: the project list and one chat turn.
#
# Usage: scripts/smoke.sh BASE_URL
# Prints one OK or FAIL line per check and exits 1 if any check fails.
# The chat check passes with the OpenAI agent and with the fallback agent (AGENT not set):
# both stream the same events.
set -euo pipefail

base_url="${1:?usage: scripts/smoke.sh BASE_URL}"
base_url="${base_url%/}"
projects="$(mktemp)"
chat="$(mktemp)"
trap 'rm -f "$projects" "$chat"' EXIT
failed=0

# report CHECK yes|no DETAIL
report() {
  if [ "$2" = yes ]; then
    echo "OK   $1 ($3)"
  else
    echo "FAIL $1 ($3)"
    failed=1
  fi
}

# 1. GET /api/projects: HTTP 200 and a JSON list that starts with a project object.
status="$(curl -sS -o "$projects" -w '%{http_code}' --max-time 30 "$base_url/api/projects" || true)"
if [ "$status" = 200 ] && grep -Eq '^[[:space:]]*\[[[:space:]]*\{' "$projects"; then
  report "GET /api/projects" yes "HTTP 200, JSON list with at least 1 project"
else
  report "GET /api/projects" no "HTTP ${status:-none}, body starts: $(head -c 80 "$projects")"
fi

# 2. POST /api/chat: the event stream has "event: done" and no "event: error" within 60 s.
status="$(curl -sS -N -o "$chat" -w '%{http_code}' --max-time 60 \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Show me the finance projects"}]}' \
  "$base_url/api/chat" || true)"
if grep -q '^event: error' "$chat"; then
  report "POST /api/chat" no "HTTP ${status:-none}, the stream has event: error"
elif [ "$status" = 200 ] && grep -q '^event: done' "$chat"; then
  report "POST /api/chat" yes "HTTP 200, $(grep -c '^event: ' "$chat") events, event: done"
else
  report "POST /api/chat" no "HTTP ${status:-none}, no event: done within 60 s"
fi

exit "$failed"
