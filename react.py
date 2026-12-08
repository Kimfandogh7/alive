"""ریاکشن روی پیام — قانون «فقط وقتی خواندم».

استفاده:
    python3 react.py --chat <id> --msg <message_id> [--emoji 👀]
    python3 react.py --last --chat <id>          # آخرین پیام آن چت
"""
import argparse, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg_mod
from tgclient import TelegramClient, TelegramError

ap = argparse.ArgumentParser()
ap.add_argument("--chat", type=int, required=True)
ap.add_argument("--msg", type=int)
ap.add_argument("--last", action="store_true")
ap.add_argument("--emoji", default="👀")
ap.add_argument("--workdir", default="run")
a = ap.parse_args()

if a.last or not a.msg:
    rows = [json.loads(l) for l in open(os.path.join(a.workdir, "inbox.jsonl"), encoding="utf-8") if l.strip()]
    mine = [r for r in rows if r.get("chat_id") == a.chat]
    if not mine:
        print("پیامی از این چت نیست"); sys.exit(1)
    a.msg = mine[-1].get("message_id")
    if not a.msg:
        print("این پیام message_id ندارد (پل قدیمی بود؟)"); sys.exit(1)

cfg_mod.load_env()
token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
try:
    TelegramClient(token, 0).set_message_reaction(a.chat, a.msg, a.emoji)
    print(f"✅ ریاکشن {a.emoji} روی پیام {a.msg} در {a.chat}")
except TelegramError as e:
    print(f"❌ {e}"); sys.exit(2)
