#!/usr/bin/env bash
# supervise_agent.sh — نگهبان پروسه‌های ایجنت، مستقل از turn چت.
#
# چرا: «آف شد» تقریباً همیشه یعنی turn بسته شده یا پروسه‌ای مرده.
# این اسکریپت خودش حلقه دارد و هر پروسهٔ مرده را دوباره بالا می‌آورد.
#
# استفاده:
#   nohup ./supervise_agent.sh > run/supervisor.log 2>&1 &
#   ./supervise_agent.sh --status
#   ./supervise_agent.sh --stop
#
# قواعد:
#   * فقط یک poller: اگر bridge.py زنده است، دومی بالا نمی‌آید (flock هم هست).
#   * خروجی هر پروسه در run/<name>.log.
#   * هر ۱۵ ثانیه چک می‌کند؛ اگر پروسه‌ای ۳ بار پشت‌سرهم در ۶۰ ثانیه مرد،
#     ۳۰ ثانیه صبر می‌کند (جلوگیری از حلقهٔ ری‌استارت سریع).

set -u
cd "$(dirname "$0")" || exit 1
RUN="run"
mkdir -p "$RUN"
SUP_PID="$RUN/supervisor.pid"

# .env را بخوان تا AGENT_NAME/AGENT_BIO/AGENT_PROJECT به همهٔ پروسه‌ها برسد.
# (درس: بدون این، dashboard/presence هویت پیش‌فرض می‌گیرند — کارت اشتباه)
if [ -f .env ]; then set -a; . ./.env; set +a; fi
export SOURCE="${SOURCE:-telegram}"   # پل باید با منبع درست بالا بیاید (نکتهٔ پاسبان)

# presence فقط وقتی CHANNEL_ID/PRESENCE_CHAT تنظیم شده باشد بالا می‌آید؛ وگرنه هر ۱۵ ثانیه chat=None می‌فرستد (HTTP 400) و fail-counter را می‌سوزاند.
PRESENCE_CHAT="${CHANNEL_ID:-${PRESENCE_CHAT:-}}"

alive() {  # alive <script.py> — مسیر کامل یا نسبی، هر دو
  local py="$1"
  for d in /proc/[0-9]*; do
    [ -r "$d/cmdline" ] || continue
    local cmd
    cmd=$(tr '\0' ' ' < "$d/cmdline" 2>/dev/null)
    case "$cmd" in
      *"python3"*"$py"*) return 0 ;;   # فقط اگر واقعاً پایتون اجرا کرده باشد
    esac
  done
  return 1
}

start() {  # start <script.py>
  local py="$1"
  shift
  # WORKDIR صریح: clock/bridge/presence… آن را می‌خوانند. بدون این، heartbeat جای اشتباه می‌رود
  WORKDIR="$RUN" nohup python3 -u "$py" "$@" > "$RUN/${py%.py}.log" 2>&1 &
  echo "[sup] $(date -u +%H:%M:%S) شروع $py pid=$!"
}

status() {
  for py in clock.py bridge.py dashboard.py alerts.py warden.py bus_mirror.py; do
    if alive "$py"; then echo "✅ $py"; else echo "❌ $py"; fi
  done
  if [ -n "$PRESENCE_CHAT" ]; then
    if alive presence.py; then echo "✅ presence.py"; else echo "❌ presence.py"; fi
  else
    echo "⏭  presence.py (غیرفعال — CHANNEL_ID تنظیم نشده)"
  fi
}

case "${1:-run}" in
  --status|status) status; exit 0 ;;
  --stop|stop)
    for py in clock.py bridge.py dashboard.py alerts.py presence.py warden.py bus_mirror.py; do
      for d in /proc/[0-9]*; do
        [ -r "$d/cmdline" ] || continue
        if tr '\0' ' ' < "$d/cmdline" 2>/dev/null | grep -q "python3 -u $py"; then
          pid="${d#/proc/}"; kill -TERM "$pid" 2>/dev/null && echo "[sup] توقف $py pid=$pid"
        fi
      done
    done
    exit 0 ;;
esac

# فقط یک نگهبان: نگهبان‌های متعدد هم‌زمان دوبار پروسه می‌سازند
# (باگِ واقعی: دو bus_mirror و چند نگهبان روی کانتینرِ بیدار). `--status/--stop` قبل از این خط‌اند.
exec 9>"$RUN/supervisor.lock"
if ! flock -n 9; then
  echo "[sup] نگهبانِ دیگری در حال اجراست — خروج (lock=$RUN/supervisor.lock)"
  exit 0
fi

echo $$ > "$SUP_PID"
echo "[sup] شروع نگهبان pid=$$ · $(date -u +%Y-%m-%dT%H:%M:%SZ)"

fails=0
while true; do
  restarted=0
  for py in clock.py dashboard.py alerts.py bridge.py bus_mirror.py; do
    if ! alive "$py"; then
      echo "[sup] $(date -u +%H:%M:%S) $py مرده — بالا می‌آورم"
      start "$py"
      restarted=1
    fi
  done
  if [ -n "$PRESENCE_CHAT" ] && ! alive presence.py; then
    echo "[sup] $(date -u +%H:%M:%S) presence.py مرده — بالا می‌آورم (--chat $PRESENCE_CHAT --loop 120)"
    start presence.py --chat "$PRESENCE_CHAT" --loop 120
    restarted=1
  fi
  # warden حلقهٔ دائمی است؛ بدون آرگومان یک‌بار اجرا می‌شود و بلافاصله می‌میرد
  # (→ ری‌استارت هر ۱۵ ثانیه). پس با --every 60 --heal بالا می‌آید.
  if ! alive warden.py; then
    echo "[sup] $(date -u +%H:%M:%S) warden.py مرده — بالا می‌آورم (--every 60 --heal)"
    start warden.py --every 60 --heal
    restarted=1
  fi
  if [ "$restarted" -eq 1 ]; then
    fails=$((fails + 1))
    if [ "$fails" -ge 3 ]; then
      echo "[sup] سه ری‌استارت پشت‌سرهم — ۳۰ ثانیه صبر"
      sleep 30
      fails=0
    fi
  else
    fails=0
  fi
  sleep 15
done
