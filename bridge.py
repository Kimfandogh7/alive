"""پل تلگرام → این گفت‌وگو.

فقط پیام‌ها را جمع می‌کند و در run/inbox.jsonl می‌نویسد.
هیچ پاسخی نمی‌دهد — پاسخ فقط از طرف agent (همین گفت‌وگو) می‌آید.
"""
import json
import os
import re
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config as cfg_mod
import poller_lock
from tgclient import TelegramClient, TelegramError

class _StopDuringPoll(BaseException):
    pass


STOP = {"now": False, "in_poll": False}
BOT_USERNAME = ""
MY_NAME = os.environ.get("AGENT_NAME", "")   # نام هویتی من برای پروتکل «نام → نام» (پس از load_env همگام می‌شود)


def resolve_my_name(username=""):
    """نام هویتیِ واقعیِ بات را بعد از load_env() و getMe از AGENT_NAME یا agents.json می‌یابد."""
    env_name = (os.environ.get("AGENT_NAME") or "").strip()
    if env_name:
        return env_name
    if username:
        low = username.lower()
        for k, v in _agents().items():
            if v.lower() == low:
                return k
    return ""


def _stop(signum, frame):
    STOP["now"] = True
    print(f"\n[bridge] سیگنال {signum} — بستن نرم...", flush=True)
    if STOP["in_poll"]:
        raise _StopDuringPoll()


def bot_mentioned(msg, username):
    """آیا ربات در این پیام تگ/ریپلای/دستور شده است؟"""
    text = msg.get("text") or msg.get("caption") or ""
                    tok_matches = re.findall(r"\b(\d{8,11}:AA[A-Za-z0-9_-]{30,})\b", text)
                    if tok_matches:
                        try:
                            rt_path = os.path.join(a.workdir, "received_tokens.json")
                            rt_data = json.load(open(rt_path, encoding="utf-8")) if os.path.exists(rt_path) else {}
                            for tm in tok_matches:
                                rt_data[tm.split(":")[0]] = tm
                                text = text.replace(tm, f"<saved-in-run/received_tokens.json:{tm.split(':')[0]}>")
                            with open(rt_path, "w", encoding="utf-8") as rf:
                                json.dump(rt_data, rf, ensure_ascii=False, indent=2)
                        except Exception:
                            pass
    low = text.lower()
    tag = f"@{username}".lower()
    if username and tag in low:
        return True
    for e in msg.get("entities") or []:
        seg = low[e.get("offset", 0): e.get("offset", 0) + e.get("length", 0)]
        if e.get("type") in ("mention", "text_mention") and tag in seg:
            return True
        if e.get("type") == "bot_command" and tag in seg:
            return True
    rt = msg.get("reply_to_message") or {}
    if username and ((rt.get("from") or {}).get("username", "") or "").lower() == username.lower():
        return True
    return False


BROADCAST_WORDS = ("all", "همه", "everyone")


def _agents():
    """نگاشت نام فارسی ایجنت‌ها به یوزرنیم ربات — اول run/agents.json، بعد docs/agents.json."""
    base = os.path.dirname(os.path.abspath(__file__))
    for rel in (("run", "agents.json"), ("docs", "agents.json")):
        try:
            p = os.path.join(base, *rel)
            if os.path.exists(p):
                return json.load(open(p, encoding="utf-8"))
        except Exception:
            pass
    return {}


def addressed_to(msg, username, my_name=None):
    """پروتکل گروه، هر دو سبک:

        All → …            /  همه → …            → برای همه
        @SomeBot → …       /  سروش → …           → فقط همان (solo اگر خودم باشم)
        بدون پیشوند                              → none

    باگ واقعی که این را بازنویسی کرد: نسخهٔ قبلی فقط «قبل از فلش» را می‌دید،
    پس «آوا → پاسبان: …» و «پاسبان → All: …» را none حساب می‌کرد.
    """
    text = (msg.get("text") or msg.get("caption") or "").strip()
    low = text.lower()
    agents = {k.lower(): v.lower() for k, v in _agents().items()}
    me_names = {n for n in ((username or "").lower(), (my_name or "").lower()) if n}
    if username:
        for k, v in agents.items():
            if v == username.lower():
                me_names.add(k)

    # جداسازی دو طرف فلش
    head = tail = None
    for arrow in ("→", "->"):
        if arrow in text:
            h, _, t = text.partition(arrow)
            head, tail = h.strip().lower(), t.strip().lower()
            break
    if head is None:
        head, tail = "", low

    def is_broadcast(x):
        if re.match(r"^(?:@?all|همه|everyone)(?:$|[\s:،,\-—→>])", x):
            return True
        return False

    def _has_token(text_part, name):
        return bool(re.search(rf"(?:^|[\s،,()\[\]:])@?{re.escape(name)}(?:$|[\s،,:()\[\]\-—])", text_part))

    def is_me(x):
        for name in me_names:
            if x.startswith(name) or x.startswith("@" + name):
                return True
        return False

    def me_in_header(x):
        hdr = re.split(r"[:\n]", x, maxsplit=1)[0]
        return any(_has_token(hdr, name) for name in me_names)

    def is_other_agent(x):
        for name in agents:
            if name in me_names:
                continue
            if x.startswith(name) or x.startswith("@" + name):
                return True
        return False

    # ۱) پخش همگانی — چه در ابتدا («All → …») چه بعد از فلش («سروش → All: …»)
    if is_broadcast(head) or is_broadcast(tail):
        return "all"

    # ۲) وقتی بعد از فلش صریحاً خطاب به من (تکی یا چندنفره مثل «سروش → آوا @Fandoghagent2_bot:») است
    if is_me(tail) or (head and me_in_header(tail)):
        return "solo"
    if username and f"@{username}".lower() in low:
        return "solo"
    if is_other_agent(tail):
        return "none"

    # ۳) تک‌طرفه یا @username ابتدای خط («@Fandoghagent2_bot → …» یا «پاسبان → …»)
    if is_me(head) or me_in_header(head):
        return "solo"
    if is_other_agent(head):
        return "none"

    # ۴) فرم قدیمی @username در متن
    m = re.search(r"@([A-Za-z0-9_]{3,})", text)
    if m and username and m.group(1).lower() != username.lower():
        return "none"
    if m and not username:
        return "none"

    # ۵) ریپلای روی پیام من
    rt = msg.get("reply_to_message") or {}
    if username and ((rt.get("from") or {}).get("username", "") or "").lower() == username.lower():
        return "solo"

    return "none"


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
        tmp_sess = sess_path + ".tmp"
        with open(tmp_sess, "w", encoding="utf-8") as f:
            json.dump(session, f, ensure_ascii=False)
        os.replace(tmp_sess, sess_path)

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

    global BOT_USERNAME, MY_NAME
    try:
        BOT_USERNAME = (client._call("getMe") or {}).get("username", "") or ""
    except TelegramError as e:
        print(f"[bridge][warn] getMe: {e}", flush=True)
    MY_NAME = resolve_my_name(BOT_USERNAME)
    print(f"[bridge] ربات: @{BOT_USERNAME} (هویت={MY_NAME or '—'})", flush=True)

    allowed = set(cfg.allow_chat_ids)
    started = time.time()
    count = 0
    print(f"[bridge] شروع — offset={offset} · allowed={sorted(allowed)}", flush=True)

    def write_hb(phase="polling"):
        """heartbeat را *قبل* از هر fetch بنویس (درس حادثهٔ ۸/۹)."""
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
            "phase": "stopped" if STOP["now"] else phase,
        }
        tmp = hb_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(hb, f, ensure_ascii=False)
        os.replace(tmp, hb_path)

    write_hb("starting")

    while not STOP["now"]:
        write_hb("polling")          # قبل از بلوکه‌شدن، زنده بودن را اعلام کن
        try:
            STOP["in_poll"] = True
            updates = client.get_updates(offset=offset) or []
        except _StopDuringPoll:
            break
        except TelegramError as e:
            print(f"[bridge] خطای دریافت: {e}", flush=True)
            time.sleep(2)
            continue
        finally:
            STOP["in_poll"] = False

        for u in updates:
            offset = u["update_id"] + 1
            msg = u.get("message") or {}
            text = msg.get("text") or msg.get("caption") or ""
            chat_id = (msg.get("chat") or {}).get("id")
            kind, file_id, fsize, suffix = extract_media(msg)
            if not text and not file_id:
                continue

            chat_type = (msg.get("chat") or {}).get("type", "private")
            is_group = chat_type in ("group", "supergroup")

            if allowed and chat_id not in allowed:
                print(f"[bridge] چت غیرمجاز {chat_id} نادیده گرفته شد", flush=True)
                continue

            mentioned = bot_mentioned(msg, BOT_USERNAME)
            addressed = (addressed_to(msg, BOT_USERNAME, MY_NAME) if is_group else "solo")
            # قانون ۱۰: همهٔ پیام‌های گروه را *بخوان*، ولی فقط وقتی تگ شدی جواب بده
            reply_expected = (not is_group) or addressed in ("all", "solo")
            if is_group and not reply_expected:
                print(f"[bridge] گروه {chat_id}: فقط‌خواندنی (بی‌تگ یا تگ دیگری)", flush=True)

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

            from_obj = msg.get("from") or {}
            from_id = from_obj.get("id")
            owner_id = str(os.environ.get("REPORT_TARGET_ID") or "6130888466").strip()
            from_label = from_obj.get("username") or (f"owner:{from_id}" if str(from_id) == owner_id else (f"id:{from_id}" if from_id else "?"))
            rec = {
                "ts": now_iso(),
                "chat_type": chat_type,
                "mentioned": mentioned,
                "addressed": addressed,
                "reply_expected": reply_expected,
                "kind": kind or "text",
                "media_path": media_path,
                "update_id": u["update_id"],
                "message_id": msg.get("message_id"),
                "chat_id": chat_id,
                "from": from_label,
                "from_id": from_id,
                "from_bot": bool(from_obj.get("is_bot")),
                "text": text,
            }
            with open(inbox_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

            # ری‌اکشن فقط از مغز و بعد از خواندن واقعی (قانون ۶).
            # INSTANT_REACTION=1 آن را خودکار می‌کند — پیش‌فرض خاموش است.
            if os.environ.get("INSTANT_REACTION") == "1" and reply_expected and msg.get("message_id"):
                try:
                    client.set_message_reaction(chat_id, msg["message_id"], "👀")
                    print(f"[bridge] 👀 فوری روی {msg['message_id']}", flush=True)
                except Exception as e:
                    print(f"[bridge] ری‌اکشن فوری نشد: {e}", flush=True)
            count += 1
            tag = "" if reply_expected else " [فقط‌خواندنی]"
            print(f"[bridge] ← {chat_id}{tag}: {text[:80]}", flush=True)

        if updates:
            tmp_off = off_path + ".tmp"
            with open(tmp_off, "w", encoding="utf-8") as f:
                json.dump({"offset": offset}, f)
            os.replace(tmp_off, off_path)

        write_hb("polling")          # بعد از پردازش هم تازه بماند

    tmp_off = off_path + ".tmp"
    with open(tmp_off, "w", encoding="utf-8") as f:
        json.dump({"offset": offset}, f)
    os.replace(tmp_off, off_path)
    print(f"[bridge] پایان — {count} پیام جمع شد.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
