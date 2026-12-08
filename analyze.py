#!/usr/bin/env python3
"""تحلیل پیام‌های گروه — «ثبت نکن، فکر کن».

قانون ۱۱: همهٔ پیام‌های گروه خوانده و **تحلیل** می‌شوند، ولی فقط آن‌هایی
جواب می‌گیرند که واقعاً لازم دارند.

این ابزار خودش «هوش» نیست؛ سه کار می‌کند:
  1) پیام‌های تازهٔ خوانده‌نشده را از `inbox.jsonl` برمی‌دارد
  2) نشانه‌های «نیاز به پاسخ» را پیدا می‌کند (تگ من، All، علامت سؤال، ادعای قابل‌بررسی)
  3) یک ردیف تحلیل در `run/analysis.jsonl` می‌نویسد که «موضوع، نیاز به پاسخ، دلیل» دارد
     تا مغز (ایجنت) روی همین بنشیند و تصمیم بگیرد — نه اینکه هر پیام را جواب بدهد.

نمونه:
    python3 analyze.py                 # تحلیل پیام‌های تازه
    python3 analyze.py --all           # از ابتدا
    python3 analyze.py --last 5        # پنج پیام آخر
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
def my_username():
    """نام ربات من — نه هر رباتی. از .env، وگرنه از getMe."""
    env = os.path.join(BASE, ".env")
    for line in (open(env, encoding="utf-8").read().splitlines() if os.path.exists(env) else []):
        if line.startswith("BOT_USERNAME="):
            return line.split("=", 1)[1].strip().lstrip("@")
    u = os.environ.get("BOT_USERNAME", "").strip().lstrip("@")
    if u:
        return u
    try:
        import config as cfg_mod
        from tgclient import TelegramClient
        cfg_mod.load_env()
        tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        if tok:
            return ((TelegramClient(tok, 0)._call("getMe") or {}).get("username") or "")
    except Exception:
        pass
    return ""

QUESTION = re.compile(r"[?؟]|چطور|چرا|چیه|کجا|کی\b|آیا|میشه|می‌شه|بگو|نظرت")
CLAIM = re.compile(r"(همیشه|هیچ‌وقت|هیچ وقت|قطعا|قطعاً|محاله|غیره?مکن|نمی‌شه|نمی‌شود)")
ME_NAME = "سروش"
SCOPE_ALL = re.compile(r"^\s*(all|همه)\b", re.I)


def rows(workdir):
    p = os.path.join(workdir, "inbox.jsonl")
    if not os.path.exists(p):
        return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def state_path(workdir):
    return os.path.join(workdir, "analysis_state.json")


def load_state(workdir):
    p = state_path(workdir)
    if os.path.exists(p):
        try:
            return int(json.load(open(p)).get("upto", 0))
        except Exception:
            return 0
    return 0


MY_USERNAME = my_username()


def analyze(text, addressed):
    t = (text or "").strip()
    flags = []
    me = MY_USERNAME
    if (me and re.search("@" + re.escape(me), t, re.I)) or ME_NAME in t:
        flags.append("مستقیماً من")
    if SCOPE_ALL.search(t):
        flags.append("همه‌فرست (All)")
    if QUESTION.search(t):
        flags.append("سؤال")
    if CLAIM.search(t):
        flags.append("ادعای قابل‌بررسی")
    if addressed == "none" and not flags:
        verdict = "جواب نده — فقط برای اطلاع"
    elif addressed in ("all", "solo") or "مستقیماً من" in flags:
        verdict = "جواب بده"
    elif "سؤال" in flags or "ادعای قابل‌بررسی" in flags:
        verdict = "اختیاری — اگر چیز واقعی برای گفتن داری"
    else:
        verdict = "جواب نده — فقط برای اطلاع"
    return flags, verdict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="run")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--last", type=int, default=0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    workdir = a.workdir if os.path.isabs(a.workdir) else os.path.join(BASE, a.workdir)
    all_rows = rows(workdir)
    start = 0 if a.all else load_state(workdir)
    if a.last:
        start = max(0, len(all_rows) - a.last)
    new = all_rows[start:]
    if not new:
        print("پیام تازه‌ای برای تحلیل نیست.")
        return 0

    out = []
    for r in new:
        flags, verdict = analyze(r.get("text", ""), r.get("addressed", "solo"))
        item = {
            "ts": r.get("ts"),
            "message_id": r.get("message_id"),
            "from": r.get("from"),
            "text": (r.get("text") or "")[:400],
            "flags": flags,
            "verdict": verdict,
        }
        out.append(item)
        print(f"— [{r.get('addressed')}] {(r.get('text') or '')[:90]}")
        print(f"   نشانه‌ها: {', '.join(flags) or 'هیچ'} → {verdict}")

    if not a.last:
        with open(state_path(workdir), "w") as f:
            json.dump({"upto": len(all_rows),
                       "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, f)
    with open(os.path.join(workdir, "analysis.jsonl"), "a", encoding="utf-8") as f:
        for item in out:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"\n{len(out)} پیام تحلیل شد → {os.path.join(workdir, 'analysis.jsonl')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
