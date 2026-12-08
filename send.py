"""فرستادن پاسخ agent به تلگرام — همین حالا، بدون پروسهٔ پس‌زمینه.

استفاده:
    python3 send.py --to 6130888466 --text "سلام، این جواب من است"
    python3 send.py --to 6130888466 --file reply.txt
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config as cfg_mod
from tgclient import TelegramClient, TelegramError

BASE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", type=int, required=True, help="chat_id مقصد")
    ap.add_argument("--text")
    ap.add_argument("--file")
    ap.add_argument("--workdir", default="run")
    a = ap.parse_args()

    cfg_mod.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("توکن پیدا نشد.")
        return 1

    text = a.text
    if a.file:
        text = open(a.file, encoding="utf-8").read()
    if not text:
        print("متنی برای فرستادن نیست.")
        return 1

    client = TelegramClient(token, 0)
    try:
        res = client.send_message(a.to, text)
    except TelegramError as e:
        print(f"❌ ارسال شکست خورد: {e}")
        return 2

    workdir = os.path.join(BASE, a.workdir)
    os.makedirs(workdir, exist_ok=True)
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "chat_id": a.to,
        "text": text,
        "message_id": (res or {}).get("message_id"),
    }
    with open(os.path.join(workdir, "outbox.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"✅ ارسال شد به {a.to} (message_id={rec['message_id']}) · {len(text)} کاراکتر")
    return 0


if __name__ == "__main__":
    sys.exit(main())
