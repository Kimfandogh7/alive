#!/usr/bin/env python3
"""thinker.py — مغزِ بیرون از چت: پاسخ‌دادن بدون نیاز به باز بودن turn.

مسئله‌ای که حل می‌کند:
  امروز «فکر کردن» داخل turn چت اتفاق می‌افتد؛ اگر turn بسته شود، بدن زنده است ولی کسی جواب نمی‌دهد.
  این فایل همان کار را با یک API مدل (OpenAI-compatible) بیرون از چت انجام می‌دهد:
  پیام را از صف می‌خواند → به مدل می‌دهد → جواب را در تلگرام می‌فرستد → mark می‌زند.

⚠️ پیش‌نیاز: MODEL_API_KEY در .env. بدون کلید، فقط --dry-run کار می‌کند.

کاربرد:
    python3 thinker.py --dry-run            # هیچ API‌ای صدا زده نمی‌شود؛ فقط نشان می‌دهد چه می‌فرستاد
    python3 thinker.py --once               # یک پیام را پردازش کن و تمام
    python3 thinker.py --loop 5             # حلقهٔ دائمی (هر ۵ ثانیه صف را ببین)
"""

import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUN = Path(os.environ.get("ALIVE_RUN") or (BASE / "run"))
sys.path.insert(0, str(BASE))

SYSTEM_PROMPT_FILE = BASE / "docs" / "prompts" / "perfect-short.txt"


def env(key, default=""):
    v = os.environ.get(key)
    if v:
        return v
    try:
        for line in (BASE / ".env").read_text(encoding="utf-8").splitlines():
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip().strip("\"' ")
    except Exception:
        pass
    return default


def system_prompt():
    try:
        return SYSTEM_PROMPT_FILE.read_text(encoding="utf-8").strip()[:4000]
    except Exception:
        return "تو یک ایجنت فارسی‌زبان هستی. کوتاه، دقیق و بدون ادعای بی‌شاهد جواب بده."


def load_ledger(name):
    f = RUN / name
    if not f.exists():
        return []
    rows = []
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return rows


def seen_count():
    f = RUN / "inbox_seen.txt"
    try:
        return int(f.read_text().strip() or 0)
    except Exception:
        return 0


def pending():
    """پیام‌هایی که هنوز جواب نگرفته‌اند."""
    rows = load_ledger("inbox.jsonl")
    done = seen_count()
    return [(i, r) for i, r in enumerate(rows, start=1) if i > done]


def ask_model(messages, base, key, model, timeout=60):
    """فراخوانی یک API سازگار با OpenAI."""
    url = base.rstrip("/") + "/chat/completions"
    data = json.dumps({"model": model, "messages": messages, "temperature": 0.4}).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {key}",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        payload = json.loads(r.read().decode())
    return payload["choices"][0]["message"]["content"].strip()


def compose(item):
    """پیام + زمینهٔ کوتاه (بدون توکن، بدون راز)."""
    row = item
    text = row.get("text") or "(بدون متن)"
    sender = row.get("from_name") or row.get("from_id") or "?"
    chat = row.get("chat_id")
    ctx = [
        {"role": "system", "content": system_prompt()},
        {"role": "system", "content": f"فرستنده: {sender} · چت: {chat} · زمان: {datetime.now(timezone.utc).isoformat(timespec='minutes')}"},
        {"role": "user", "content": text[:3000]},
    ]
    return ctx


def main():
    ap = argparse.ArgumentParser(description="مغز بیرون از چت")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--loop", type=int, default=0)
    a = ap.parse_args()

    base = env("MODEL_API_BASE")
    key = env("MODEL_API_KEY")
    model = env("MODEL_NAME")
    items = pending()

    if not items:
        print("صف خالی است — چیزی برای فکر کردن نیست")
        return 0

    if a.dry_run:
        idx, row = items[0]
        ctx = compose(row)
        print(f"[dry-run] {len(items)} پیام در صف · اولین پیام (خط {idx})")
        print(f"  فرستنده: {row.get('from_name') or row.get('from_id')}")
        print(f"  متن: {(row.get('text') or '')[:120]}")
        print(f"  مدل: {model or '(MODEL_NAME خالی)'} · base: {base or '(خالی)'} · کلید: {'دارد' if key else 'ندارد'}")
        print(f"  طول system prompt: {len(ctx[0]['content'])} کاراکتر")
        if not key:
            print("\n⚠️ بدون MODEL_API_KEY فقط همین پیش‌نمایش ممکن است.")
        return 0

    if not (base and key and model):
        print("❌ MODEL_API_BASE / MODEL_API_KEY / MODEL_NAME در .env لازم است.")
        return 1

    def one_pass():
        got = pending()
        if not got:
            return 0
        idx, row = got[0]
        reply = ask_model(compose(row), base, key, model)
        from tgclient import TelegramClient  # noqa
        tok = env("TELEGRAM_BOT_TOKEN")
        TelegramClient(tok).send_message(row.get("chat_id"), reply[:4000])
        (RUN / "inbox_seen.txt").write_text(str(idx), encoding="utf-8")
        with open(RUN / "thinker.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(),
                                "chat_id": row.get("chat_id"), "chars": len(reply)},
                               ensure_ascii=False) + "\n")
        print(f"✅ پاسخ رفت ({len(reply)} کاراکتر) · mark={idx}")
        return 1

    if a.loop:
        while True:
            try:
                one_pass()
            except Exception as e:
                print(f"⚠️ {e}")
            time.sleep(max(2, a.loop))
    one_pass()
    return 0


if __name__ == "__main__":
    sys.exit(main())
