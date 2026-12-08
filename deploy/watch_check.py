#!/usr/bin/env python3
"""دیده‌بان بیرونی: state/*.json را می‌خواند و اگر ایجنتی خاموش/نزدیک‌پایان بود هشدار می‌دهد.

در GitHub Actions اجرا می‌شود (بدون دسترسی به سندباکس) — پس فقط «می‌بیند و خبر می‌دهد».
تعمیر واقعی از بیرون فقط وقتی ممکن است که بدن‌ها روی سرور خودت اجرا شوند (deploy/README.md).
"""

import glob
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

STALE_MIN = 15        # heartbeat قدیمی‌تر از این = مشکوک
LOW_BUDGET_MIN = 10


def repo_head():
    """نسخهٔ مخزنی که این دیده‌بان روی آن است (در Actions = origin/main)."""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL,
            text=True, timeout=10,
        ).strip()
    except Exception:
        return ""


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
    files = glob.glob("state/*.json")
    if not files:
        print("state/*.json نیست — هنوز ایجنتی --write نزده")
        return 0

    head = repo_head()
    alerts = []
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

        if age is not None and age > STALE_MIN:
            alerts.append(f"🔴 {name}: {age:.0f} دقیقه است وضعیتش تازه نشده")
        if isinstance(left, (int, float)) and left <= LOW_BUDGET_MIN:
            alerts.append(f"⏳ {name}: {left:.0f} دقیقه بودجه مانده")
        if d.get("status") == "offline":
            alerts.append(f"⚫ {name}: خودش را آفلاین ثبت کرده")
        # «پروسهٔ کهن» از بیرون: بدن نسخهٔ قدیمی‌تری از مخزن را اجرا می‌کند
        body_head = d.get("git_head") or ""
        if head and body_head and body_head != head:
            alerts.append(
                f"♻️ {name}: کدش {body_head} است ولی مخزن {head} — پروسهٔ کهن"
                " (ری‌استارت کن تا کد تازه بگیرد)"
            )

    if alerts:
        send("🔔 دیده‌بان بیرونی\n" + "\n".join(alerts))
    else:
        print("✅ همهٔ بدن‌ها تازه و سالم")
    return 0


if __name__ == "__main__":
    sys.exit(main())
