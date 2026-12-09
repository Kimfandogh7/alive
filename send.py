"""فرستادن پاسخ agent به تلگرام — همین حالا، بدون پروسهٔ پس‌زمینه.

استفاده:
    python3 send.py --to 6130888466 --text "سلام، این جواب من است"
    python3 send.py --to 6130888466 --file reply.txt
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config as cfg_mod
from tgclient import TelegramClient, TelegramError

BASE = os.path.dirname(os.path.abspath(__file__))


def _split_text(text, limit=3800):
    if len(text) <= limit:
        return [text]
    parts, chunk = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            if chunk:
                parts.append(chunk)
                chunk = ""
            parts.append(line[:limit])
            line = line[limit:]
        if len(chunk) + len(line) > limit:
            if chunk:
                parts.append(chunk)
            chunk = ""
        chunk += line
    if chunk:
        parts.append(chunk)
    return parts


def _retryable_send_error(err):
    s = str(err).lower()
    return ("429:" in s) or ("unexpected_eof" in s) or ("ssleoferror" in s) or ("connectionreset" in s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", type=int, required=True, help="chat_id مقصد")
    ap.add_argument("--text")
    ap.add_argument("--file")
    ap.add_argument("--workdir", default=os.environ.get("ALIVE_RUN") or os.environ.get("WORKDIR") or "run")
    ap.add_argument("--md", choices=["html", "markdown"], help="قالب‌بندی تلگرام (برای کد بلوک و کپی‌شدن)")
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
    pmode = a.md.upper() if a.md else None
    # فقط خطاهای قبل از دریافت/نرخ (429 یا SSL EOF هندشیک) بازآزمون می‌شوند؛ روی TimeoutError
    # هرگز تکرار نمی‌شود تا پیام تکراری در گروه نرود.
    parts = _split_text(text, 3800) if len(text) > 3900 else [text]
    if len(parts) > 1:
        print(f"↪ تکه‌تکه می‌فرستم ({len(parts)} بخش)", flush=True)
    res, err = None, None
    for i, part in enumerate(parts, 1):
        res_part, err = None, None
        for attempt in range(3):
            try:
                res_part = client.send_message(a.to, part, parse_mode=pmode)
                break
            except TelegramError as e:
                err = e
                if not _retryable_send_error(e):
                    break
                print(f"… تلاش {attempt + 1} شکست: {e} — تلاش دوباره", flush=True)
                time.sleep(2 + attempt * 2)
        if res_part is None:
            res = None
            break
        res = res_part
        if len(parts) > 1:
            print(f"  ✅ بخش {i}/{len(parts)}", flush=True)
            time.sleep(1)

    if res is None:
        print(f"❌ ارسال شکست خورد: {err}")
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
