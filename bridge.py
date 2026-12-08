"""پل تلگرام → این گفت‌وگو.

فقط پیام‌ها را جمع می‌کند و در run/inbox.jsonl می‌نویسد.
هیچ پاسخی نمی‌دهد — پاسخ فقط از طرف agent (همین گفت‌وگو) می‌آید.
"""
import json
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config as cfg_mod
import poller_lock
from tgclient import TelegramClient, TelegramError

STOP = {"now": False}


def _stop(signum, frame):
    STOP["now"] = True
    print(f"\n[bridge] سیگنال {signum} — بستن نرم...", flush=True)


def extract_media(msg):
    """نوع و file_id ضمیمه را برمی‌گرداند."""
    if msg.get("photo"):
        best = max(msg["photo"], key=lambda p: p.get("file_size", 0))
        return "photo", best["file_id"], best.get("file_size", 0), ".jpg"
    for key, ext in (("video", ".mp4"), ("video_note", ".mp4"), ("animation", ".mp4"),
                     ("voice", ".ogg"), ("audio", ".mp3"), ("document", None)):
        obj = msg.get(key)
        if obj:
            name = obj.get("file_name")
            suffix = ("." + name.rsplit(".", 1)[-1]) if (ext is None and name and "." in name) else (ext or ".bin")
            return key, obj["file_id"], obj.get("file_size", 0), suffix
    return None, None, 0, None


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main(argv=None):
    cfg = cfg_mod.parse_args(argv)
    cfg.validate()
    os.makedirs(cfg.workdir, exist_ok=True)

    inbox_path = os.path.join(cfg.workdir, "inbox.jsonl")
    off_path = os.path.join(cfg.workdir, "bridge_offset.json")
    hb_path = os.path.join(cfg.workdir, "bridge_heartbeat.json")

    # لنگر جلسه: یک بار نوشته می‌شود و ری‌استارت آن را صفر نمی‌کند
    sess_path = os.path.join(cfg.workdir, "session.json")
    session = {"started_at": now_iso(), "budget_min": 120}
    if os.path.exists(sess_path):
        try:
            session.update(json.load(open(sess_path, encoding="utf-8")))
        except Exception:
            pass
    else:
        os.makedirs(cfg.workdir, exist_ok=True)
        with open(sess_path, "w", encoding="utf-8") as f:
            json.dump(session, f, ensure_ascii=False)

    offset = 0
    if os.path.exists(off_path):
        try:
            offset = int(json.load(open(off_path, encoding="utf-8")).get("offset", 0))
        except Exception:
            pass

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    poller_lock.acquire(cfg.workdir, "bridge")   # فقط یک poller مجاز است
    client = TelegramClient(cfg.token, cfg.poll_timeout)
    try:
        client.delete_webhook()
    except TelegramError as e:
        print(f"[bridge][warn] deleteWebhook: {e}", flush=True)

    allowed = set(cfg.allow_chat_ids)
    started = time.time()
    count = 0
    print(f"[bridge] شروع — offset={offset} · allowed={sorted(allowed)}", flush=True)

    while not STOP["now"]:
        try:
            updates = client.get_updates(offset=offset) or []
        except TelegramError as e:
            print(f"[bridge] خطای دریافت: {e}", flush=True)
            time.sleep(2)
            continue

        for u in updates:
            offset = u["update_id"] + 1
            msg = u.get("message") or {}
            text = msg.get("text") or msg.get("caption") or ""
            chat_id = (msg.get("chat") or {}).get("id")
            kind, file_id, fsize, suffix = extract_media(msg)
            if not text and not file_id:
                continue

            if allowed and chat_id not in allowed:
                print(f"[bridge] چت غیرمجاز {chat_id} نادیده گرفته شد", flush=True)
                continue

            media_path = None
            if file_id:
                try:
                    info = client.get_file(file_id)
                    remote = info.get("file_path") or ""
                    dest = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        cfg.workdir, "media", f"{u['update_id']}{suffix}")
                    size = client.download(remote, dest)
                    media_path = dest
                    print(f"[bridge] ⬇ {kind} ذخیره شد ({size // 1024} KB) → {dest}", flush=True)
                except TelegramError as e:
                    print(f"[bridge] خطای دانلود {kind}: {e}", flush=True)
                except Exception as e:
                    print(f"[bridge] خطای ذخیره {kind}: {type(e).__name__}: {e}", flush=True)

            rec = {
                "ts": now_iso(),
                "kind": kind or "text",
                "media_path": media_path,
                "update_id": u["update_id"],
                "chat_id": chat_id,
                "from": (msg.get("from") or {}).get("username") or "?",
                "text": text,
            }
            with open(inbox_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            count += 1
            print(f"[bridge] ← {chat_id}: {text[:80]}", flush=True)

        if updates:
            with open(off_path, "w", encoding="utf-8") as f:
                json.dump({"offset": offset}, f)

        from datetime import datetime
        sess_elapsed = (datetime.now(timezone.utc)
                        - datetime.fromisoformat(session["started_at"])).total_seconds()
        hb = {
            "pid": os.getpid(),
            "now": now_iso(),
            "uptime_s": round(time.time() - started, 1),
            "session_started_at": session["started_at"],
            "session_uptime_s": round(sess_elapsed, 1),
            "budget_left_s": round(session["budget_min"] * 60 - sess_elapsed, 1),
            "offset": offset,
            "collected": count,
            "phase": "stopped" if STOP["now"] else "polling",
        }
        tmp = hb_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(hb, f, ensure_ascii=False)
        os.replace(tmp, hb_path)

    with open(off_path, "w", encoding="utf-8") as f:
        json.dump({"offset": offset}, f)
    print(f"[bridge] پایان — {count} پیام جمع شد.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
