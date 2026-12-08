import argparse, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg_mod
from tgclient import TelegramClient, TelegramError
ap = argparse.ArgumentParser()
ap.add_argument("--to", type=int, required=True)
ap.add_argument("--file", required=True)
ap.add_argument("--caption", default="")
ap.add_argument("--voice", action="store_true")
a = ap.parse_args()
cfg_mod.load_env()
token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
try:
    res = TelegramClient(token, 0).send_audio(a.to, a.file, a.caption, as_voice=a.voice)
    print(f"✅ صدا فرستاده شد (message_id={res.get('message_id')}) · {os.path.getsize(a.file)} بایت")
except TelegramError as e:
    print(f"❌ {e}"); sys.exit(2)
