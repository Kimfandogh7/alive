#!/usr/bin/env python3
"""دیده‌بان بیرونی: state/*.json را می‌خواند و اگر ایجنتی خاموش/نزدیک‌پایان بود هشدار می‌دهد.

در GitHub Actions اجرا می‌شود (بدون دسترسی به سندباکس) — پس فقط «می‌بیند و خبر می‌دهد».
تعمیر واقعی از بیرون فقط وقتی ممکن است که بدن‌ها روی سرور خودت اجرا شوند (deploy/README.md).
"""

import argparse
import glob
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

# آستانهٔ «تازگی وضعیت» باید با ریتمِ push نوبت‌ها تنظیم شود، نه با ریتم دقیقه‌ای.
# بدن‌ها روی هر پیام push نمی‌کنند (فقط در ميل‌ستون) — آستانهٔ ۱۵ دقیقه هشدار کاذب می‌داد
# (نظر پاسبان ۴۰۵). پس پیش‌فرض ۱۲۰ دقیقه است و با --stale-min قابل تنظیم.
STALE_MIN = 120
LOW_BUDGET_MIN = 10

# فایل‌های «سرویس»: اگر بین نسخهٔ بدن و HEAD فقط این‌ها عوض شده باشند، ری‌استارت لازم است.
# عوض‌شدن فقط `docs/*.md` هیچ ری‌استارتی نمی‌خواهد (نظر پاسبان ۴۰۵).
SERVICE_FILES = (
    "clock.py", "bridge.py", "dashboard.py", "alerts.py", "presence.py",
    "warden.py", "bus_mirror.py", "state.py", "inbox.py", "loop.py",
    "send.py", "fast_reply.py", "react.py", "tgclient.py", "supervise_agent.sh",
    "run.sh", "config.py", "thinker.py", "brain.py", "tools/turn.py",
)


def repo_head():
    """نسخهٔ مخزنی که این دیده‌بان روی آن است (در Actions = origin/main)."""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL,
            text=True, timeout=10,
        ).strip()
    except Exception:
        return ""


def changed_service_files(old, new):
    """فایل‌های سرویسی که بین دو نسخه عوض شده‌اند؛ None یعنی از دست رفت (مثلاً تاریخچه ناقص)."""
    try:
        out = subprocess.check_output(
            ["git", "diff", "--name-only", f"{old}..{new}"],
            stderr=subprocess.DEVNULL, text=True, timeout=30,
        )
    except Exception:
        return None
    return [l.strip() for l in out.splitlines()
            if l.strip() in SERVICE_FILES or l.strip().startswith("tools/")]


def send(text):
    token, chat = os.environ.get("TG"), os.environ.get("CHAT")
    if not token or not chat:
        print("[skip] TELEGRAM_BOT_TOKEN/OWNER_CHAT_ID تنظیم نشده")
        print(text)
        return
    data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=20) as r:
        print("sent:", r.status)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stale-min", type=float, default=STALE_MIN)
    ap.add_argument("--low-budget-min", type=float, default=LOW_BUDGET_MIN)
    a = ap.parse_args()

    files = glob.glob("state/*.json")
    if not files:
        print("state/*.json نیست — هنوز ایجنتی --write نزده")
        return 0

    head = repo_head()
    alerts, notes = [], []
    for f in files:
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception as e:
            alerts.append(f"⚠️ {f}: خواندنش نشد ({e})")
            continue
        name = d.get("agent", f)
        left = d.get("left_min")
        upd = d.get("updated_utc", "")
        try:
            age = (datetime.now(timezone.utc)
                   - datetime.fromisoformat(upd)).total_seconds() / 60
        except Exception:
            age = None

        if age is not None and age > a.stale_min:
            alerts.append(f"🔴 {name}: {age:.0f} دقیقه است وضعیتش تازه نشده")
        if isinstance(left, (int, float)) and left <= a.low_budget_min:
            alerts.append(f"⏳ {name}: {left:.0f} دقیقه بودجه مانده")
        if d.get("status") == "offline":
            alerts.append(f"⚫ {name}: خودش را آفلاین ثبت کرده")
        # «پروسهٔ کهن» از بیرون: بدن نسخهٔ قدیمی‌تری از مخزن را اجرا می‌کند —
        # ولی فقط اگر فایل‌های سرویس عوض شده باشند، نه با هر کامیتِ مستنداتی.
        body_head = d.get("git_head") or ""
        if head and body_head and body_head != head:
            svc = changed_service_files(body_head, head)
            if svc:
                alerts.append(
                    f"♻️ {name}: کدش {body_head} است ولی مخزن {head} — پروسهٔ کهن"
                    f" ({len(svc)} فایل سرویس عوض شده: {', '.join(svc[:3])}…)"
                )
            elif svc == []:
                notes.append(
                    f"ℹ️ {name}: فقط مستندات عوض شده ({body_head}→{head}) — ری‌استارت لازم نیست"
                )

    for n in notes:
        print(n)
    if alerts:
        send("🔔 دیده‌بان بیرونی\n" + "\n".join(alerts))
    else:
        print("✅ همهٔ بدن‌ها تازه و سالم")
    return 0


if __name__ == "__main__":
    sys.exit(main())
