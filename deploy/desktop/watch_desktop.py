#!/usr/bin/env python3
"""نگهبان دسکتاپ: اگر Xvfb/x11vnc/noVNC/مرورگر مرد، برمی‌گرداند؛ اگر تونل مرد، تونل تازه می‌سازد
و لینک تازه را به مالک در تلگرام می‌فرستد. حلقهٔ واقعی، نه شبیه‌سازی.

اجرا: python3 -u deploy/desktop/watch_desktop.py --every 120
"""
import argparse
import json
import os
import re
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RUN = Path(os.environ.get("DESKTOP_RUN", "/home/user/run_desktop"))
RUN.mkdir(parents=True, exist_ok=True)
URLFILE = RUN / "tunnel_url.txt"
# اول کروم رسمی گوگل (سیگنال‌های طبیعی‌تر برای کلادفلر)، بعد نسخهٔ playwright
CHROME_CANDIDATES = [
    "/home/user/chrome/opt/google/chrome/chrome",
    "/home/user/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome",
]
CHROME = next((c for c in CHROME_CANDIDATES if Path(c).exists()), CHROME_CANDIDATES[-1])
PORT = os.environ.get("DESKTOP_PORT", "6080")
VNC_PORT = "5900"
PASS = os.environ.get("VNC_PASS", "Sorush4Desk")


def log(msg):
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def pgrep(pat):
    r = subprocess.run(["pgrep", "-f", pat], capture_output=True, text=True)
    return [int(x) for x in r.stdout.split()]


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)


def ensure_xvfb():
    if pgrep(r"Xvfb :99"):
        return
    log("Xvfb مرده — بالا می‌آورم")
    subprocess.Popen("setsid nohup Xvfb :99 -screen 0 1152x720x24 > %s/xvfb.log 2>&1 &" % RUN,
                     shell=True)
    time.sleep(2)


def ensure_x11vnc():
    if pgrep("x11vnc -display :99"):
        return
    log("x11vnc مرده — بالا می‌آورم")
    subprocess.Popen(
        # سرعت: ‎-noxdamage حذف شد (کل صفحه را می‌فرستاد = کند). فقط گزینه‌هایی که
        # -threads/-speeds در این نسخهٔ x11vnc «unrecognized» بودند، پس استفاده نمی‌شوند.
        f"setsid nohup x11vnc -display :99 -forever -shared -rfbauth /home/user/.vnc/passwd "
        f"-rfbport {VNC_PORT} -localhost -noxdamage "
        f"> {RUN}/x11vnc.log 2>&1 &", shell=True)
    time.sleep(3)


def ensure_websockify():
    r = sh(f"ss -tln | grep ':{PORT} '")
    if r.stdout.strip():
        return
    log(f"websockify روی {PORT} نیست — بالا می‌آورم")
    subprocess.Popen(
        f"setsid nohup websockify --web=/usr/share/novnc 0.0.0.0:{PORT} 127.0.0.1:{VNC_PORT} "
        f"> {RUN}/websockify.log 2>&1 &", shell=True)
    time.sleep(2)


def ensure_chrome():
    """مرورگرِ دسکتاپ: فقط کروم رسمی گوگل + پروفایل تازهٔ اختصاصی.

    درس حادثهٔ ۱۴: اگر کرومِ playwright (Chrome for Testing) هم‌زمان زنده باشد،
    قفلِ پروفایل باعث می‌شود ویجتِ Turnstile هرگز رندر نشود و صفحه «Loading...» بماند.
    پس اول آن را می‌کشیم و بعد کروم رسمی را با پروفایل تازه بالا می‌آوریم.
    """
    official = CHROME_CANDIDATES[0]
    if Path(official).exists():
        # کروم آزمایشی نباید روی نمایشگر بماند
        if pgrep("ms-playwright/chromium"):
            log("کروم playwright زنده بود — می‌کشم تا قفل پروفایل آزاد شود")
            sh("pkill -9 -f 'ms-playwright/chromium-[0-9]*/chrome-linux64/chrom[e]'")
            time.sleep(2)
        if pgrep("opt/google/chrome/chrome"):
            return
        use, prof = official, "/var/tmp/profile_real"
    else:
        if pgrep("chrome-linux64/chrome") or pgrep("opt/google/chrome/chrome"):
            return
        use, prof = CHROME, f"{RUN}/profile"
    if not Path(use).exists():
        log("مرورگری نیست — `python3 -m playwright install chromium` لازم است")
        return
    Path(prof).mkdir(parents=True, exist_ok=True)
    for _sf in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        _sp = Path(prof) / _sf
        if _sp.is_symlink() or _sp.exists():
            try:
                _sp.unlink()
            except Exception:
                pass
    pref = Path(prof) / "Default" / "Preferences"
    if pref.exists():
        try:
            d = json.loads(pref.read_text(encoding="utf-8"))
            d.setdefault("profile", {})["exit_type"] = "Normal"
            d["profile"]["exited_cleanly"] = True
            d["translate_allowlists"] = {}
            d["translate"] = {"enabled": False}
            pref.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    log(f"مرورگر مرده — بالا می‌آورم ({use})")
    subprocess.Popen(
        f"setsid nohup env HOME=/var/tmp/chrome_home DISPLAY=:99 LP_NUM_THREADS=2 {use} --no-sandbox --no-zygote --disable-dev-shm-usage "
        f"--no-first-run --no-default-browser-check --disable-session-crashed-bubble --hide-crash-restore-bubble "
        f"--safebrowsing-disable-auto-update --disable-component-update --disk-cache-dir=/var/tmp/chrome_cache --disk-cache-size=33554432 "
        f"--window-position=0,0 --window-size=1150,690 --force-device-scale-factor=1 "
        f"--disable-translate --disable-features=CalculateNativeWinOcclusion,Translate,TranslateUI,OptimizationHints,WebUIOmniboxPopup,WebUIOmniboxAimPopup,WebUIOmniboxFullPopup,kWebUIOmniboxPopup,kWebUIOmniboxAimPopup,kWebUIOmniboxFullPopup "
        f"--remote-debugging-port=9222 --remote-allow-origins=* "
        # Mesa llvmpipe (libegl-mesa0 + libgl1-mesa-dri) بدون تداخل SwiftShader + بدون GPU compositing سنگین
        f"--ozone-platform=x11 --use-gl=angle --use-angle=gl-egl --ignore-gpu-blocklist --disable-gpu-compositing "
        f"--enable-features=WebRtcHideLocalIpsWithMdns "
        f"--user-data-dir={prof} about:blank > {RUN}/chrome.log 2>&1 &", shell=True)
    time.sleep(4)


def tunnel_alive(url):
    if not url:
        return False
    try:
        req = urllib.request.Request(url.rstrip("/") + "/vnc.html", method="GET")
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status == 200
    except Exception:                                    # noqa: BLE001
        return False


def new_tunnel():
    log("تونل تازه می‌سازم (localhost.run)")
    p = subprocess.Popen(
        ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
         "-o", "ServerAliveInterval=30", "-R", f"80:localhost:{PORT}", "nokey@localhost.run"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        preexec_fn=os.setsid)
    url, deadline = None, time.time() + 45
    while time.time() < deadline:
        line = p.stdout.readline()
        if not line:
            time.sleep(0.5)
            continue
        m = re.search(r"https://[a-z0-9]+\.(?:app\.lhr\.life|lhr\.life)", line)
        if m:
            url = m.group(0)
            break
    if not url:
        log("تونل ساخته نشد")
        return None
    URLFILE.write_text(url + "\n")
    log(f"تونل تازه: {url}")
    return url


def notify(text):
    """به مالک در تلگرام خبر بده (اگر توکن موجود بود)."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat = os.environ.get("OWNER_CHAT_ID", "")
    if not (token and chat):
        env = Path("/home/user/agent_loop/.env")
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                if line.startswith("TELEGRAM_BOT_TOKEN=") and not token:
                    token = line.split("=", 1)[1].strip()
                if line.startswith("OWNER_CHAT_ID=") and not chat:
                    chat = line.split("=", 1)[1].strip()
    if not (token and chat):
        return False
    data = json.dumps({"chat_id": chat, "text": text}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=data,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read()).get("ok", False)
    except Exception:                                     # noqa: BLE001
        return False


FAILS = RUN / "tunnel_fail_count.txt"


def cycle(report=False):
    ensure_xvfb()
    ensure_x11vnc()
    ensure_websockify()
    ensure_chrome()
    old = URLFILE.read_text().strip() if URLFILE.exists() else ""
    if tunnel_alive(old):
        FAILS.write_text("0")
        return old, False
    # مهم: localhost.run در لحظهٔ بازشدن، موقتاً 502 می‌دهد. یک شکست کافی نیست
    # برای ساختن تونل تازه؛ وگرنه هر ۲ دقیقه لینک عوض می‌شود و مالک دنبال لینک می‌دود.
    try:
        n = int(FAILS.read_text().strip() or "0") + 1
    except Exception:                                     # noqa: BLE001
        n = 2
    FAILS.write_text(str(n))
    if n < 3:
        log(f"تونل یک بار جواب نداد (شکست {n}/۳) — تونل عوض نمی‌کنم")
        return old, False
    FAILS.write_text("0")
    url = new_tunnel()
    if url:
        msg = (f"🖥 دسکتاپ آماده است\n{url}/vnc.html?autoconnect=1&resize=scale&quality=6&compression=2\n"
               f"🔑 رمز: {PASS}")
        sent = notify(msg)
        return url, sent
    return old, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=120)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    log(f"نگهبان دسکتاپ · هر {a.every}s · پورت {PORT}")
    while True:
        try:
            url, sent = cycle()
            log(f"دسکتاپ {'✅' if url else '❌'} {url} {'· لینک به مالک رفت' if sent else ''}")
        except Exception as e:                            # noqa: BLE001
            log(f"خطا: {type(e).__name__}: {str(e)[:120]}")
        if a.once:
            break
        time.sleep(a.every)


if __name__ == "__main__":
    main()
