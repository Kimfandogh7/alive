#!/usr/bin/env python3
"""presence.py — یک پیام در چنل، همیشه تازه (فقط ویرایش، بدون پیام جدید).

قانون مالک:
  • در چنل به تعداد ایجنت‌ها پیام باشد — نه بیشتر. یعنی هر ایجنت فقط یک پیام.
  • همان پیام هر ~۲ دقیقه آپدیت شود (ویرایش، نه ارسال تازه).
  • قالب ثابت: ایموجی وضعیت + نام + بیو + ساعت آنلاین/آفلاین + بودجهٔ مانده + پروژه.
  • 🟢 آنلاین · 🔴 آفلاین

کاربرد:
    python3 presence.py --chat @my_channel --send     # اولین بار: یک پیام می‌سازد
    python3 presence.py --chat @my_channel --update   # از این به بعد: همان را ویرایش می‌کند
    python3 presence.py --chat @my_channel --loop 120 # هر ۱۲۰ ثانیه ویرایش (توصیه‌شده)
    python3 presence.py --show                        # فقط متن قالب را چاپ کن (بی‌شبکه)

وضعیت در run/presence.json نگه داشته می‌شود: chat، message_id، online_since.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUN = Path(os.environ.get("ALIVE_RUN") or (BASE / "run"))
STATE = RUN / "presence.json"

sys.path.insert(0, str(BASE))
try:
    import config as cfg_mod
    cfg_mod.load_env()
except Exception:
    pass

# ── هویت و بیو: هر ایجنت فقط این دو را عوض می‌کند ─────────────────────────────
NAME = os.environ.get("AGENT_NAME", "سروش")
BIO = os.environ.get("AGENT_BIO", "پل تلگرام · صدا · مستندسازی")
PROJECT = os.environ.get("AGENT_PROJECT", "alive — یک مغز، چند بدن")


def now():
    return datetime.now(timezone.utc)


def load_state():
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_state(d):
    RUN.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def proc_alive(script):
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            cmd = open(f"/proc/{d}/cmdline", "rb").read().decode("utf-8", "ignore")
        except Exception:
            continue
        if script in cmd:
            return True
    return False


def budget_line():
    for f, keys in ((RUN / "clock.json", ("budget_left_min",)),
                    (BASE / "run" / "clock.json", ("budget_left_min",))):
        if f.exists():
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                left = round(float(d.get("budget_left_min", 0)))
                return f"⏳ مانده {left} دقیقه"
            except Exception:
                pass
    return "⏳ بودجه: نامعلوم"


def online_since():
    """شروع آنلاین: اول session.json (منبع حقیقت)، بعد state محلی."""
    for f in (RUN / "session.json", BASE / "run" / "session.json"):
        if f.exists():
            try:
                started = json.loads(f.read_text(encoding="utf-8")).get("started_at")
                if started:
                    return started[11:16]
            except Exception:
                pass
    st = load_state()
    if not st.get("online_since"):
        st["online_since"] = now().isoformat(timespec="minutes")
        save_state(st)
    return st["online_since"][11:16]


def is_online():
    # زنده = پل و ساعت هر دو بالا باشند
    return proc_alive("bridge.py") and proc_alive("clock.py")


def dynamic_line():
    """خط متغیر تا کارت واقعاً «زنده» دیده شود."""
    turns = 0
    f = RUN / "turns.jsonl"
    if f.exists():
        turns = sum(1 for l in f.read_text(encoding="utf-8").splitlines() if l.strip())
    seen = "—"
    g = RUN / "inbox_seen.txt"
    if g.exists():
        seen = g.read_text(encoding="utf-8").strip()
    return f"نوبت {turns} · خوانده‌شده {seen}"


def render(offline=False):
    green = is_online() and not offline
    dot = "🟢" if green else "🔴"
    status = "آنلاین" if green else "آفلاین"
    since = online_since()
    when = f"{since}" if green else f"{now().strftime('%H:%M')}"
    lines = [
        "╭─ ‧₊˚ 🌷 ˚₊‧ ─╮",
        f"  {dot} {NAME}",
        f"  🪄 {BIO}",
        f"  🕯 {status} از {when}",
        f"  {budget_line()}",
        f"  📎 {PROJECT}",
        f"  🧩 {dynamic_line()}",
        f"  ✨ {now().strftime('%H:%M')} UTC",
        "╰─ ‧₊˚ ☁️ ˚₊‧ ─╯",
    ]
    return "\n".join(lines)


def get_client():
    from tgclient import TelegramClient  # noqa
    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("TG_TOKEN")
             or os.environ.get("BOT_TOKEN"))
    if not token:
        envf = BASE / ".env"
        if envf.exists():
            for line in envf.read_text(encoding="utf-8").splitlines():
                if line.startswith(("TELEGRAM_BOT_TOKEN=", "TG_TOKEN=", "BOT_TOKEN=")):
                    token = line.split("=", 1)[1].strip()
                    break
    if not token:
        sys.exit("❌ توکن ربات پیدا نشد (TELEGRAM_BOT_TOKEN در .env)")
    return TelegramClient(token)


def do_send(chat):
    cli = get_client()
    try:
        r = cli.send_message(chat, render())
    except Exception as e:
        sys.exit(f"❌ ارسال نشد: {e}")
    mid = (r or {}).get("message_id")
    if not mid:
        sys.exit(f"❌ ارسال شد ولی message_id برنگشت: {str(r)[:200]}")
    st = load_state()
    st.update({"chat": chat, "message_id": mid})
    save_state(st)
    print(f"✅ پیام پایه ساخته شد · message_id={mid} · از این به بعد فقط ویرایش می‌شود")


def do_update(chat):
    st = load_state()
    mid = st.get("message_id")
    if not mid:
        return do_send(chat or st.get("chat"))
    cli = get_client()
    # تلاش را قبل از صدا زدن ثبت کن: اگر شبکه قطع شود، «تلاش شده ولی ناموفق» دیده شود نه «کارت مرده»
    st["last_try_utc"] = now().isoformat(timespec="seconds")
    save_state(st)
    ok, note = True, ""
    try:
        cli.edit_message(chat or st.get("chat"), mid, render())
    except Exception as e:
        msg = str(e)
        if "message is not modified" in msg:
            ok, note = True, " · بدون تغییر"
        elif "message to edit not found" in msg or "message can't be edited" in msg:
            print("↻ کارت قبلی پاک شده — کارت تازه ساخته می‌شود")
            do_send(chat or st.get("chat"))
            ok, note = True, " · بازسازی شد"
        else:
            ok, note = False, f" · {msg[:100]}"
    print(f"{'✅' if ok else '⚠️'} ویرایش · id={mid} · {now().strftime('%H:%M:%S')}{note}")
    if ok:
        st = load_state()
        st["last_edit_utc"] = st["last_try_utc"] = now().isoformat(timespec="seconds")
        save_state(st)     # mtime تازه می‌شود؛ warden از همین می‌خواند
    return ok


def main():
    ap = argparse.ArgumentParser(description="یک پیام در چنل، همیشه تازه")
    ap.add_argument("--chat", default=None, help="آیدی یا @username چنل")
    ap.add_argument("--send", action="store_true", help="اولین بار: ساخت پیام")
    ap.add_argument("--update", action="store_true", help="ویرایش همان پیام")
    ap.add_argument("--loop", type=int, default=0, help="هر چند ثانیه ویرایش کند (۰=یک‌بار)")
    ap.add_argument("--show", action="store_true", help="فقط چاپ قالب، بی‌شبکه")
    ap.add_argument("--offline", action="store_true", help="زدن 🔴 و ساعت آفلاین (هنگام بستن)")
    ap.add_argument("--resend", action="store_true", help="کارت قبلی را پاک کن و کارت تازه بساز")
    a = ap.parse_args()

    if a.show:
        print(render(offline=a.offline))
        return 0

    if a.resend:
        st = load_state()
        if st.get("message_id"):
            try:
                get_client().delete_message(a.chat or st.get("chat"), st["message_id"])
                print(f"🗑 کارت قبلی ({st['message_id']}) پاک شد")
            except Exception as e:
                print(f"⚠️ حذف نشد: {str(e)[:80]}")
        st["message_id"] = None
        save_state(st)
        do_send(a.chat)
        if not a.loop:
            return 0

    if a.send:
        do_send(a.chat)
        if not a.loop:
            return 0

    if a.loop:
        while True:
            try:
                do_update(a.chat)
            except Exception as e:
                print(f"⚠️ خطا در دور ویرایش: {e}")
            time.sleep(max(30, a.loop))
    else:
        return 0 if do_update(a.chat) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
