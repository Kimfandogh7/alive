#!/usr/bin/env python3
"""
حلقهٔ پایدارِ مرحلهٔ ۵

    دریافت پیام → فکر → تصمیم (ابزار؟) → اجرا → دوباره فکر → پاسخ → تکرار

ویژگی‌ها: بودجهٔ زمانی/تکرار، heartbeat، چک‌پوینت offset، تشخیص بی‌پیشرفتی،
خاموشی نرم با SIGTERM/SIGINT.
"""
import hashlib
import json
import os
import signal
import sys
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config as cfg_mod
import poller_lock
import thinker as thinker_mod
import tools as tools_mod
from tgclient import TelegramClient, TelegramError

STOP = {"now": False}
SECRETS = []


def redact(value):
    """هر ردی از توکن را از لاگ حذف می‌کند — تور ایمنی، نه جایگزین امنیت."""
    text = str(value)
    for sec in SECRETS:
        if sec and sec in text:
            text = text.replace(sec, "<TOKEN_REDACTED>")
    return text


def _sigterm(signum, frame):
    STOP["now"] = True
    print(f"\n[sigterm] سیگنال {signum} — بستن نرم...", flush=True)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(path, **fields):
    rec = {"ts": now_iso(), **{k: redact(v) for k, v in fields.items()}}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


class Heartbeat:
    def __init__(self, path, started):
        self.path = path
        self.started = started
        self.last = 0.0

    def write(self, every, **counters):
        t = time.time()
        if t - self.last < every:
            return
        self.last = t
        payload = {
            "pid": os.getpid(),
            "started_at": datetime.fromtimestamp(self.started, timezone.utc).isoformat(timespec="seconds"),
            "now": now_iso(),
            "uptime_s": round(t - self.started, 1),
            "phase": "polling",
            **counters,
        }
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        os.replace(tmp, self.path)
        return payload


class FakeSource:
    """پیام‌های شبیه‌سازی‌شده برای تست بدون تلگرام."""

    LINES = [
        "سلام", "/help", "/time", "/calc 2*(3+4)", "/note جلسه ساعت ۱۰",
        "/calc (17*3)-11", "/notes", "/echo حلقه هنوز زنده است", "تست",
    ]

    def __init__(self, interval=4.0, chat_id=1):
        self.interval = interval
        self.chat_id = chat_id
        self.n = 0
        self.next_at = time.time()

    def fetch(self):
        wait = self.next_at - time.time()
        if wait > 0:
            time.sleep(min(wait, 1.0))
            return []
        text = self.LINES[self.n % len(self.LINES)]
        self.n += 1
        self.next_at = time.time() + self.interval
        return [{"update_id": self.n, "chat_id": self.chat_id, "text": text}]


class TelegramSource:
    def __init__(self, client, state, allow):
        self.client = client
        self.state = state
        self.allow = allow

    def fetch(self):
        try:
            updates = self.client.get_updates(offset=self.state["offset"]) or []
        except TelegramError as e:
            return [{"error": str(e)}]
        out = []
        for u in updates:
            self.state["offset"] = u["update_id"] + 1
            msg = u.get("message") or {}
            text = msg.get("text")
            if not text:
                continue
            chat_id = (msg.get("chat") or {}).get("id")
            if chat_id not in self.allow:
                out.append({"chat_id": chat_id, "text": text, "blocked": True})
                continue
            out.append({"update_id": u["update_id"], "chat_id": chat_id, "text": text})
        return out


def handle_message(msg, ctx):
    cfg, state, thinker, logpath = ctx["cfg"], ctx["state"], ctx["thinker"], ctx["logpath"]

    if msg.get("blocked"):
        log(logpath, event="blocked_chat", chat_id=msg.get("chat_id"))
        return "blocked"

    chat_id, text = msg["chat_id"], msg["text"]
    log(logpath, event="inbound", chat_id=chat_id, text=text[:500])

    if cfg.capture:
        print(f"[capture] chat_id = {chat_id} — این را در ALLOW_CHAT_IDS بگذار", flush=True)
        log(logpath, event="capture", chat_id=chat_id)
        return "captured"
    prev = ctx["history"].get(str(chat_id), [])
    events = list(prev[-10:]) + [{"role": "user", "content": text}]

    if not cfg.dry_run and ctx.get("client"):
        try:
            ctx["client"].typing(chat_id)
        except Exception:
            pass

    reply = None
    for step in range(cfg.max_tool_calls + 1):
        try:
            decision = thinker.think(events)
        except Exception as e:
            log(logpath, event="think_error", error=f"{type(e).__name__}: {e}")
            reply = f"⚠️ خطا در فکر کردن: {type(e).__name__}"
            break

        tool = decision.get("tool")
        if tool and step < cfg.max_tool_calls:
            name = (tool or {}).get("name")
            ok, result = tools_mod.run(name, (tool or {}).get("args") or {}, cfg.workdir)
            state["tool_calls"] += 1
            log(logpath, event="tool", name=name, ok=ok, result=str(result)[:300])
            events.append({"role": "tool_result", "content": str(result)[:3000]})
            if not ok:
                reply = f"ابزار {name} شکست خورد: {result}"
                break
            continue

        reply = decision.get("reply") or "(بدون پاسخ)"
        break

    reply = reply or "(بدون پاسخ)"

    if cfg.dry_run:
        log(logpath, event="reply_dry_run", chat_id=chat_id, reply=reply[:1000])
        print(f"[dry-run → {chat_id}] {reply}", flush=True)
    else:
        try:
            ctx["client"].send_message(chat_id, reply)
            log(logpath, event="reply_sent", chat_id=chat_id, reply=reply[:1000])
        except TelegramError as e:
            log(logpath, event="send_error", error=str(e))

    # ذخیرهٔ حافظهٔ کوتاه‌مدت تا پاسخ‌ها به هم مربوط بمانند
    h = ctx["history"].setdefault(str(chat_id), [])
    h.append({"role": "user", "content": text})
    h.append({"role": "assistant", "content": reply})
    del h[:-20]
    try:
        with open(ctx["hist_path"], "w", encoding="utf-8") as f:
            json.dump(ctx["history"], f, ensure_ascii=False)
    except Exception:
        pass

    state["messages"] += 1
    state["replies"] += 1

    # --- تشخیص بی‌پیشرفتی: یکسان بودن پاسخ‌های پیاپی ---
    window = ctx["recent"][chat_id]
    window.append(hashlib.sha1(reply.strip().encode()).hexdigest()[:10])
    if len(window) == window.maxlen and len(set(window)) == 1:
        log(logpath, event="stalled", chat_id=chat_id, reply=reply[:200])
        print("[stalled] سه پاسخ یکسان پشت‌سرهم — حلقه می‌ایستد.", flush=True)
        ctx["stop_reason"] = "no_progress"
        STOP["now"] = True
    return reply


def print_status(cfg):
    hb_path = os.path.join(cfg.workdir, "heartbeat.json")
    if not os.path.exists(hb_path):
        print("هنوز heartbeatی نوشته نشده.")
        return 0
    hb = json.load(open(hb_path, encoding="utf-8"))
    print(json.dumps(hb, ensure_ascii=False, indent=2))
    alive = os.path.exists(f"/proc/{hb.get('pid', '')}")
    print(f"\nپروسهٔ {hb.get('pid')} الان زنده است؟ {'بله' if alive else 'نه (heartbeat قدیمی)'}")
    return 0


def main(argv=None):
    cfg = cfg_mod.parse_args(argv)
    if cfg.status:                       # قبل از validate: heartbeat را باید بتوان بی‌توکن خواند
        os.makedirs(cfg.workdir, exist_ok=True)
        return print_status(cfg)
    cfg.validate()
    os.makedirs(cfg.workdir, exist_ok=True)

    hb_path = os.path.join(cfg.workdir, "heartbeat.json")
    state_path = os.path.join(cfg.workdir, "state.json")
    logpath = os.path.join(cfg.workdir, "loop.jsonl")


    signal.signal(signal.SIGTERM, _sigterm)
    signal.signal(signal.SIGINT, _sigterm)

    state = {"offset": 0, "messages": 0, "replies": 0, "tool_calls": 0}
    if os.path.exists(state_path):
        try:
            state.update(json.load(open(state_path, encoding="utf-8")))
            print(f"[resume] از offset={state['offset']}", flush=True)
        except Exception:
            pass

    if cfg.source == "telegram":
        poller_lock.acquire(cfg.workdir, "loop")
    client = TelegramClient(cfg.token, 0 if cfg.drain else cfg.poll_timeout) if cfg.token else None
    if cfg.source == "telegram" and client:
        try:
            client.delete_webhook()
        except TelegramError as e:
            print(f"[warn] deleteWebhook: {e}", flush=True)
        source = TelegramSource(client, state, set(cfg.allow_chat_ids))
    else:
        source = FakeSource()

    if cfg.token:
        SECRETS.append(cfg.token)

    thinker = thinker_mod.make(cfg)
    hist_path = os.path.join(cfg.workdir, "history.json")
    history = {}
    if os.path.exists(hist_path):
        try:
            history = json.load(open(hist_path, encoding="utf-8"))
        except Exception:
            history = {}

    ctx = {"cfg": cfg, "state": state, "thinker": thinker, "logpath": logpath,
           "history": history, "hist_path": hist_path,
           "client": client, "recent": defaultdict(lambda: deque(maxlen=3)),
           "stop_reason": None}

    started = time.time()
    deadline = started + cfg.duration_min * 60
    hb = Heartbeat(hb_path, started)

    if cfg.drain:
        batch = source.fetch()
        print(f"[drain] {len(batch)} پیام معلق", flush=True)
        for msg in batch:
            if "error" in msg:
                print(f"[drain] خطا: {msg['error']}", flush=True)
                continue
            handle_message(msg, ctx)
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False)
        log(logpath, event="drain", count=len(batch), messages=state["messages"])
        print(f"[drain] تمام. offset={state['offset']} — {state['messages']} پیام", flush=True)
        return 0

    print(f"[start] source={cfg.source} thinker={thinker.name} dry_run={cfg.dry_run} "
          f"بودجه={cfg.duration_min} دقیقه", flush=True)
    log(logpath, event="start", source=cfg.source, thinker=thinker.name,
        dry_run=cfg.dry_run, duration_min=cfg.duration_min, pid=os.getpid())

    iterations = 0
    reason = "unknown"
    while not STOP["now"]:
        if time.time() >= deadline:
            reason = "budget_time"
            break
        if iterations >= cfg.max_iterations:
            reason = "budget_iterations"
            break

        iterations += 1
        hb.write(cfg.heartbeat_every, iterations=iterations, messages=state["messages"],
                 tool_calls=state["tool_calls"], offset=state["offset"])

        batch = source.fetch()

        for msg in batch:
            if STOP["now"]:
                break
            if "error" in msg:
                log(logpath, event="fetch_error", error=msg["error"])
                time.sleep(2)
                continue
            handle_message(msg, ctx)
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False)

        if cfg.source == "fake" and not batch:
            continue

    stop_reason = ctx["stop_reason"] or ("signal" if STOP["now"] else reason)
    hb.write(0, iterations=iterations, messages=state["messages"],
             tool_calls=state["tool_calls"], offset=state["offset"], phase="stopped")
    summary = {
        "stopped_at": now_iso(),
        "reason": stop_reason,
        "uptime_s": round(time.time() - started, 1),
        "iterations": iterations,
        "messages": state["messages"],
        "tool_calls": state["tool_calls"],
        "offset": state["offset"],
    }
    log(logpath, event="stop", **summary)
    print(f"[stop] {json.dumps(summary, ensure_ascii=False)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
