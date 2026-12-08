#!/usr/bin/env bash
# اجرا/ری‌استارت حلقه. بدون .env هم با منبع fake بالا می‌آید.
set -uo pipefail
cd "$(dirname "$0")"

if [ -f .env ]; then set -a; . ./.env; set +a; fi

MODE="${1:-fake}"

if [ "$MODE" = "telegram" ]; then
  [ -z "${TELEGRAM_BOT_TOKEN:-}" ] && { echo "TELEGRAM_BOT_TOKEN خالی است."; exit 1; }
  [ -z "${ALLOW_CHAT_IDS:-}" ]    && { echo "ALLOW_CHAT_IDS خالی است."; exit 1; }
  exec python3 loop.py --source telegram --live
else
  exec python3 loop.py --source fake --duration "${DURATION_MIN:-120}"
fi
