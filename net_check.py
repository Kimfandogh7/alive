"""بررسی سلامت اتصال: اعتبار توکن، پیام‌های معلق، chat_id ها. توکن را چاپ نمی‌کند."""
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tgclient import TelegramClient, TelegramError  # noqa: E402


def load_env(path=".env"):
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.split("#")[0].strip())


def main():
    load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("توکن در .env نیست.")
        return 1

    print(f"طول توکن: {len(token)} | فرمت: {'✅' if ':' in token else '❌'}")

    c = TelegramClient(token, poll_timeout=0)
    try:
        me = c._call("getMe")
        print(f"ربات: @{me.get('username')} (id={me.get('id')}, نام={me.get('first_name')})")
        print(f"وضعیت webhook: ", end="")
        info = c._call("getWebhookInfo")
        print(f"url={info.get('url') or '(خالی — خوب است)'} · pending={info.get('pending_update_count')}")
    except TelegramError as e:
        print(f"❌ getMe شکست خورد: {e}")
        return 2

    try:
        updates = c.get_updates(offset=0) or []
    except TelegramError as e:
        print(f"❌ getUpdates شکست خورد: {e}")
        return 3

    if not updates:
        print("پیام معلقی نیست. یک /start به ربات بده و دوباره اجرا کن.")
        return 0

    seen = {}
    for u in updates:
        msg = u.get("message") or {}
        chat = msg.get("chat") or {}
        seen.setdefault(chat.get("id"), []).append((msg.get("text") or "")[:40])
    print(f"\n{len(updates)} پیام معلق از {len(seen)} چت:")
    for cid, texts in seen.items():
        print(f"  chat_id={cid}  ({len(texts)} پیام)  نمونه: {texts[-1]!r}")
    print(f"\nحداکثر update_id: {max(u['update_id'] for u in updates)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
