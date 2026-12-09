"""پاسخ سریع در یک پروسه: ریاکشن (موازی) + ارسال پیام (با بازآزمون SSL و --file) + علامت‌زدن inbox."""
import argparse
import concurrent.futures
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


def _retryable(err):
    """فقط خطاهایی که پیام را تکراری نمی‌کنند: هندشیکِ ناقص (پیش از پاسخ) و 429."""
    s = str(err)
    return ("429" in s) or ("SSLEOF" in s) or ("ConnectionReset" in s) or ("EOF" in s)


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


def send_with_retry(client, chat_id, text):
    parts = _split_text(text, 3800) if len(text) > 3900 else [text]

    res = None
    for part in parts:
        err = None
        for attempt in range(3):
            try:
                res = client.send_message(chat_id, part)
                err = None
                break
            except TelegramError as e:
                err = e
                # قانونِ هم‌زایِ tgclient: روی Timeout ریتری نکن، چون پیام شاید رسیده باشد
                # و تکرارش پیامِ دوباره می‌سازد. فقط هندشیکِ ناقص/429 قابلِ تکرار است.
                if not _retryable(e):
                    raise
                time.sleep(1 + attempt)
        if err is not None:
            raise err
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", type=int, required=True)
    ap.add_argument("--text")
    ap.add_argument("--file")
    ap.add_argument("--react-msg", type=int, nargs="*", default=[])
    ap.add_argument("--emoji", default="👀")
    ap.add_argument("--mark-upto", type=int, default=0)
    ap.add_argument("--workdir", default=os.environ.get("ALIVE_RUN") or os.environ.get("WORKDIR") or "run")
    a = ap.parse_args()

    text = a.text
    if a.file:
        text = Path(a.file).read_text(encoding="utf-8")
    if not text:
        print("متنی برای فرستادن نیست.")
        return 1

    cfg_mod.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("توکن پیدا نشد.")
        return 1

    client = TelegramClient(token, 0)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        react_futs = [
            (mid, ex.submit(client.set_message_reaction, a.to, mid, a.emoji))
            for mid in a.react_msg
        ]
        send_fut = ex.submit(send_with_retry, client, a.to, text)
        res = send_fut.result()
        succeeded_reacts = []
        for mid, fut in react_futs:
            try:
                fut.result()
                succeeded_reacts.append(mid)
                print(f"✅ ریاکشن {a.emoji} روی {mid}")
            except Exception as e:
                print(f"⚠️ ریاکشن {mid}: {e}")

    workdir = os.path.join(BASE, a.workdir)
    os.makedirs(workdir, exist_ok=True)
    # ثبت پیام‌های ریاکشن‌شده در reacted.json تا react.py --pending تکراری نزند
    if succeeded_reacts:
        reacted_path = os.path.join(workdir, "reacted.json")
        try:
            reacted = json.loads(open(reacted_path, encoding="utf-8").read()) if os.path.exists(reacted_path) else {}
        except Exception:
            reacted = {}
        for mid in succeeded_reacts:
            reacted[f"{a.to}:{mid}"] = a.emoji
        tmp_r = reacted_path + ".tmp"
        with open(tmp_r, "w", encoding="utf-8") as rf:
            json.dump(reacted, rf, ensure_ascii=False)
        os.replace(tmp_r, reacted_path)
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "chat_id": a.to,
        "text": text,
        "message_id": (res or {}).get("message_id"),
    }
    with open(os.path.join(workdir, "outbox.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"✅ ارسال شد به {a.to} (message_id={rec['message_id']}) · {len(text)} کاراکتر")

    if a.mark_upto > 0:
        seen_path = os.path.join(workdir, "inbox_seen.txt")
        inbox_path = os.path.join(workdir, "inbox.jsonl")
        target = a.mark_upto
        if os.path.exists(inbox_path):
            try:
                total = sum(1 for l in open(inbox_path, encoding="utf-8") if l.strip())
                target = min(target, total)
            except Exception:
                pass
        if os.path.exists(seen_path):
            try:
                cur = int(open(seen_path, encoding="utf-8").read().strip() or 0)
                target = max(cur, target)
            except Exception:
                pass
        tmp_s = seen_path + ".tmp"
        with open(tmp_s, "w", encoding="utf-8") as f:
            f.write(str(target))
        os.replace(tmp_s, seen_path)
        print(f"✅ علامت خورد تا {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
