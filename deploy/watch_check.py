#!/usr/bin/env python3
"""دیده‌بان بیرونی: state/*.json را می‌خواند و از بیرون هشدار می‌دهد.

قضیهٔ ۷۱۰: اگر کانتینر ایجنت بخوابد، `alerts.py` و `presence.py` درونش هم می‌خوابند —
پس کارت 🟢 می‌ماند و هشدار ۱۰/۵/۲ دقیقه بعد از بیداری به دروغ فرستاده می‌شود.
این ابزار از بیرون (GitHub Actions یا دسکتاپ همیشه-روشن) `true_left_min` را با ساعت
واقعی حساب می‌کند تا هم انقضای سشن و هم هشدار ۱۰/۵/۲ به موقع اعلام شوند.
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
from pathlib import Path

STALE_MIN = 120
LOW_BUDGET_MIN = 10
ALERT_THRESHOLDS = (10, 5, 2)

SERVICE_FILES = (
    "clock.py", "bridge.py", "dashboard.py", "alerts.py", "presence.py",
    "warden.py", "bus_mirror.py", "state.py", "inbox.py", "loop.py",
    "send.py", "fast_reply.py", "react.py", "tgclient.py", "supervise_agent.sh",
    "run.sh", "config.py", "thinker.py", "brain.py", "tools/turn.py",
)


def repo_head():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL,
            text=True, timeout=10,
        ).strip()
    except Exception:
        return ""


def changed_service_files(old, new):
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
        print("[skip] TELEGRAM_BOT_TOKEN/OWNER_CHAT_ID تنظیم نشده", file=sys.stderr)
        print(text)
        return False
    data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=20) as r:
        return 200 <= r.status < 300


def compute_true_left(d, now_dt):
    """محاسبهٔ بودجهٔ واقعی مانده از روی left_min و updated_utc."""
    left = d.get("left_min")
    upd = d.get("updated_utc", "")
    if not isinstance(left, (int, float)):
        return None, None
    try:
        age = (now_dt - datetime.fromisoformat(upd)).total_seconds() / 60.0
    except Exception:
        return float(left), None
    if d.get("status") == "online":
        return float(left) - max(0.0, age), age
    return float(left), age


def evaluate(stale_min=STALE_MIN, low_budget_min=LOW_BUDGET_MIN, state_dir="state",
             now_dt=None, dedup_path=None):
    now_dt = now_dt or datetime.now(timezone.utc)
    files = sorted(glob.glob(os.path.join(state_dir, "*.json")))
    dedup = {}
    if dedup_path and Path(dedup_path).exists():
        try:
            dedup = json.loads(Path(dedup_path).read_text(encoding="utf-8"))
        except Exception:
            dedup = {}

    head = repo_head()
    alerts, notes, items = [], [], []
    new_dedup = dict(dedup)

    def emit(key, msg):
        if dedup_path and dedup.get(key) == msg:
            return
        alerts.append(msg)
        new_dedup[key] = msg

    for f in files:
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception as e:
            alerts.append(f"⚠️ {f}: خواندنش نشد ({e})")
            continue
        name = d.get("agent", f)
        status = d.get("status", "?")
        online_since = d.get("online_since", "")
        true_left, age = compute_true_left(d, now_dt)
        items.append({
            "agent": name,
            "status": status,
            "online_since": online_since,
            "age_min": round(age, 1) if age is not None else None,
            "true_left_min": round(true_left, 1) if true_left is not None else None,
            "message_id": d.get("message_id"),
        })

        if status == "online":
            if age is not None and age > stale_min:
                emit(f"stale:{name}:{online_since}",
                     f"🔴 {name}: {age:.0f} دقیقه است وضعیتش تازه نشده (احتمال خواب کانتینر)")
            if true_left is not None:
                if true_left <= 0:
                    emit(f"expired:{name}:{online_since}",
                         f"🔴 {name}: زمان سشن {-true_left:.0f} دقیقه پیش تمام شده ولی وضعیت هنوز آنلاین است")
                else:
                    # نزدیک‌ترین آستانه ۱۰/۵/۲ یا low_budget_min
                    matched = [t for t in ALERT_THRESHOLDS if true_left <= t]
                    if matched:
                        bucket = matched[-1]
                        emit(f"budget:{name}:{online_since}:{bucket}",
                             f"⏳ {name}: حدود {true_left:.0f} دقیقه به پایان واقعی سشن مانده (آستانه {bucket}m)")
                    elif true_left <= low_budget_min:
                        emit(f"budget:{name}:{online_since}:low",
                             f"⏳ {name}: حدود {true_left:.0f} دقیقه بودجه مانده")
        elif status == "offline":
            emit(f"offline:{name}:{d.get('updated_utc', '')}",
                 f"⚫ {name}: خودش را آفلاین ثبت کرده")

        body_head = d.get("git_head") or ""
        if head and body_head and body_head != head:
            svc = changed_service_files(body_head, head)
            if svc:
                notes.append(
                    f"♻️ {name}: کدش {body_head} است ولی مخزن {head}"
                    f" ({len(svc)} فایل سرویس: {', '.join(svc[:3])}…)"
                )
            elif svc == []:
                notes.append(f"ℹ️ {name}: فقط مستندات عوض شده ({body_head}→{head})")

    if dedup_path:
        Path(dedup_path).parent.mkdir(parents=True, exist_ok=True)
        Path(dedup_path).write_text(json.dumps(new_dedup, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"utc": now_dt.isoformat(timespec="seconds"), "items": items, "alerts": alerts, "notes": notes}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stale-min", type=float, default=STALE_MIN)
    ap.add_argument("--low-budget-min", type=float, default=LOW_BUDGET_MIN)
    ap.add_argument("--state-dir", default="state")
    ap.add_argument("--state-file", default=None, help="فایل ذخیرهٔ هشدارهای ارسالی برای جلوگیری از تکرار")
    ap.add_argument("--json", action="store_true", help="خروجی JSON")
    ap.add_argument("--no-send", action="store_true", help="فقط چاپ، بدون ارسال تلگرام")
    a = ap.parse_args()

    res = evaluate(
        stale_min=a.stale_min,
        low_budget_min=a.low_budget_min,
        state_dir=a.state_dir,
        dedup_path=a.state_file,
    )
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    for n in res["notes"]:
        print(n)
    if res["alerts"]:
        msg = "🔔 دیده‌بان بیرونی\n" + "\n".join(res["alerts"])
        if a.no_send:
            print(msg)
        else:
            send(msg)
    else:
        print("✅ همهٔ بدن‌ها تازه و سالم")
    return 0


if __name__ == "__main__":
    sys.exit(main())
