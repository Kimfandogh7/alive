#!/usr/bin/env bash
# دسکتاپ گرافیکی داخل سندباکس — بدون root، بدون نصب سیستم‌عامل.
# Xvfb (صفحهٔ مجازی) + x11vnc (دسکتاپ) + noVNC (مرورگر) + Chromium گرافیکی.
# اجرا: bash deploy/desktop/start_desktop.sh [پورت_وب] [رمز_VNC]
set -euo pipefail
PORT="${1:-6080}"
PASS="${2:-sorush}"
DISPLAY_NUM=":99"
RES="${RES:-1280x900x24}"
RUNDIR="${RUNDIR:-/home/user/run_desktop}"
mkdir -p "$RUNDIR"

# ۱) صفحهٔ مجازی
if ! pgrep -f "Xvfb $DISPLAY_NUM" >/dev/null; then
  Xvfb "$DISPLAY_NUM" -screen 0 "$RES" >"$RUNDIR/xvfb.log" 2>&1 &
  sleep 2
fi
export DISPLAY="$DISPLAY_NUM"

# ۲) رمز VNC
mkdir -p ~/.vnc
x11vnc -storepasswd "$PASS" ~/.vnc/passwd >/dev/null 2>&1

# ۳) سرور VNC — فقط روی localhost
if ! pgrep -f "x11vnc -display $DISPLAY_NUM" >/dev/null; then
  x11vnc -display "$DISPLAY_NUM" -forever -shared -rfbauth ~/.vnc/passwd \
         -rfbport 5900 -localhost -noxdamage >"$RUNDIR/x11vnc.log" 2>&1 &
  sleep 2
fi

# ۴) noVNC روی ۰٫۰٫۰٫۰ تا پیش‌نمایشِ بیرونی کار کند
if ! pgrep -f "websockify.*$PORT" >/dev/null; then
  websockify --web=/usr/share/novnc "0.0.0.0:$PORT" 127.0.0.1:5900 >"$RUNDIR/websockify.log" 2>&1 &
  sleep 2
fi

# ۵) مرورگر گرافیکی (Chromium از playwright — بدون نیاز به root)
CHROME="$(ls -d /home/user/.cache/ms-playwright/chromium-*/chrome-linux*/chrome 2>/dev/null | head -1 || true)"
if [ -z "$CHROME" ]; then
  echo "❌ Chromium نیست. اول: pip install playwright && python3 -m playwright install chromium"
  exit 1
fi
if ! pgrep -f "chrome-linux.*/chrome --no-sandbox" >/dev/null; then
  "$CHROME" --no-sandbox --disable-gpu --window-position=0,0 --window-size=1280,860 \
      --no-first-run --no-default-browser-check \
      --user-data-dir="$RUNDIR/profile" about:blank >"$RUNDIR/chrome.log" 2>&1 &
  sleep 3
fi

echo "✅ دسکتاپ بالا آمد"
echo "   آدرس وب:   http://<میزبان>:$PORT/vnc.html?autoconnect=1"
echo "   رمز VNC:   $PASS"
echo "   بررسی:     ss -tln | grep -E '5900|$PORT'"
