#!/usr/bin/env bash
# supervisor: حلقه را زنده نگه می‌دارد. اگر پروسه بمیرد، از offset ادامه می‌دهد.
set -uo pipefail
cd "$(dirname "$0")"

if [ -f .env ]; then set -a; . ./.env; set +a; fi

MAX_RESTARTS="${MAX_RESTARTS:-100}"
n=0
while [ "$n" -lt "$MAX_RESTARTS" ]; do
  n=$((n + 1))
  echo "[supervisor] تلاش $n از $MAX_RESTARTS — $(date -u +%FT%TZ)" >&2
  python3 -u loop.py --source telegram --live --workdir "${WORKDIR:-run}"
  code=$?
  echo "[supervisor] حلقه با کد $code خارج شد — ۳ ثانیه بعد دوباره" >&2
  sleep 3
done
echo "[supervisor] سقف ری‌استارت ($MAX_RESTARTS) تمام شد." >&2
