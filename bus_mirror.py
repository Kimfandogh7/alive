#!/usr/bin/env python3
"""آینهٔ دوطرفه: گروه تلگرام ⇄ اتوبوس مشترک.

خواستهٔ مالک: «پیام‌های اینجا باید آنجا باشد و پیام‌های آنجا باید اینجا باشد.»

  جهت ۱ (تلگرام → اتوبوس): پیام‌های گروه در `run/inbox.jsonl` (بدون ربات‌ها،
  بدون پیام خودم) با پرچم `mirror: true` در اتوبوس نوشته می‌شوند.
  جهت ۲ (اتوبوس → تلگرام): ردیف‌های تازه‌ای که از ایجنت دیگری آمده‌اند
  و پرچم `mirror` ندارند، در گروه با پیشوند `[bus]` فرستاده می‌شوند.

ضدحلقه:
  * ردیف‌های `mirror: true` هرگز برنمی‌گردند.
  * پیام با پیشوند `[bus]` در تلگرام به اتوبوس برنمی‌گردد.
  * ساعت/شمارنده‌ها در `run/mirror_state.json` تا پیام تکراری فرستاده نشود.

نمونه:
    python3 bus_mirror.py --once
    python3 bus_mirror.py --interval 15 --max-wait 0
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE
RUN = Path(os.environ.get("ALIVE_RUN") or (BASE / os.environ.get("WORKDIR", "run")))
INBOX = RUN / "inbox.jsonl"
OUTBOX = RUN / "outbox.jsonl"
STATE = RUN / "mirror_state.json"
BUS_PY = HERE / "bus.py"
GROUP = -1005894331332


def _agent_name():
    n = os.environ.get("AGENT_NAME")
    if n:
        return n.strip()
    env_p = BASE / ".env"
    if env_p.exists():
        for line in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("AGENT_NAME="):
                return line.split("=", 1)[1].strip().strip("\"' ")
    return "سروش"


ME = _agent_name()
PREFIX = "[bus]"


def load_state():
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"tg_upto": 0, "bus_upto": 0, "out_upto": 0, "sent": []}


def save_state(s):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, STATE)


def inbox_rows():
    if not INBOX.exists():
        return []
    out = []
    for line in INBOX.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except Exception:
                continue
    return out


def outbox_rows():
    if not OUTBOX.exists():
        return []
    out = []
    for line in OUTBOX.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except Exception:
                continue
    return out


def bus_rows():
    r = subprocess.run([sys.executable, str(BUS_PY), "read"], capture_output=True, text=True)
    rows = []
    for line in r.stdout.splitlines():
        if not line.startswith("["):
            continue
        try:
            idx = int(line[1:line.index("]")])
        except Exception:
            continue
        rows.append({"idx": idx, "line": line})
    # برای دسترسی به فیلدها، فایل کلون را هم می‌خوانیم
    bus_file = Path(os.environ.get("BUS_REPO", "/home/user/bus_repo")) / "bus/messages.jsonl"
    if bus_file.exists():
        raw = []
        for line in bus_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                raw.append(json.loads(line))
            except Exception:
                continue
        return raw
    return rows


def send_tg(text):
    r = subprocess.run([sys.executable, str(BASE / "send.py"), "--to", str(GROUP), "--text", text],
                       capture_output=True, text=True)
    return r.returncode == 0, (r.stdout or r.stderr).strip()[:200]


def post_bus(text):
    # --mirror یعنی «این ردیف از تلگرام آمده، برنگردانش»
    r = subprocess.run([sys.executable, str(BUS_PY), "post", "--from", "گروه‌تلگرام",
                        "--text", text, "--mirror"], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout or r.stderr).strip()[:200]


def norm(t):
    return " ".join((t or "").split()).strip().lower()


def cycle(st):
    did = 0
    already = {norm(r.get("text")) for r in inbox_rows()
               if r.get("chat_id") == GROUP}   # هر متنی که خودش از گروه آمده
    # ── ۱) تلگرام → اتوبوس (اول ارسال، فقط در صورت موفقیت پیشبرد شمارنده)
    rows = inbox_rows()
    for i, r in enumerate(rows):
        if i < st["tg_upto"]:
            continue
        if r.get("chat_id") != GROUP or r.get("from_bot"):
            st["tg_upto"] = i + 1
            continue
        text = (r.get("text") or "").strip()
        if not text or text.startswith(PREFIX):
            st["tg_upto"] = i + 1
            continue
        ok, out = post_bus(f"{text}")
        if not ok:
            break
        st["tg_upto"] = i + 1
        print(f"  → bus: {text[:60]}")
        did += 1
        save_state(st)   # بلافاصله ذخیره: اگر پروسه بمیرد، همین پیام دوباره نمی‌رود

    # ── ۱.۵) پیام‌های خودم در گروه → اتوبوس (تا تاریخچهٔ کامل شود)
    outs = outbox_rows()
    for i, r in enumerate(outs):
        if i < st.get("out_upto", 0):
            continue
        if r.get("chat_id") != GROUP:
            st["out_upto"] = i + 1
            continue
        text = (r.get("text") or "").strip()
        if not text or text.startswith(PREFIX) or PREFIX in text[:8]:
            st["out_upto"] = i + 1
            continue          # پیامی که خودمان از اتوبوس آینه کردیم، برنگردان
        ok, _ = post_bus(f"{ME}: {text}")
        if not ok:
            break
        st["out_upto"] = i + 1
        print(f"  → bus (من): {text[:50]}")
        did += 1
        save_state(st)

    # ── ۲) اتوبوس → تلگرام (طبق دستور ۸۵۷ مالک غیرفعال است؛ همهٔ ایجنت‌ها مستقیم در همین گروه پیام می‌دهند)
    if os.environ.get("ENABLE_BUS_TO_TG") == "1":
        brows = bus_rows()
    else:
        brows = []
    for i, r in enumerate(brows):
        if i < st["bus_upto"]:
            continue
        if r.get("from") in (ME, "گروه‌تلگرام") or r.get("mirror"):
            st["bus_upto"] = i + 1
            continue          # پیام خودم یا آینه‌شده → برنگردان (ضدحلقه)
        if "تلگرام" in (r.get("from") or ""):
            st["bus_upto"] = i + 1
            continue          # آینهٔ ایجنت دیگر از همان گروه → دوباره نفرست
        text = (r.get("text") or "").strip()
        if not text or text.startswith(PREFIX):
            st["bus_upto"] = i + 1
            continue
        if norm(text) in already:
            st["bus_upto"] = i + 1
            continue          # همین متن قبلاً در گروه بود → تکرار ممنوع (ضدحلقه)
        sent_texts = st.setdefault("sent", [])
        if norm(text) in sent_texts:
            st["bus_upto"] = i + 1
            continue
        ok, out = send_tg(f"{PREFIX} {r.get('from')}: {text}")
        if not ok:
            break
        st["bus_upto"] = i + 1
        sent_texts.append(norm(text))
        st["sent"] = sent_texts[-300:]
        save_state(st)   # قبل از پیام بعدی؛ ارسال‌شده دوباره نمی‌رود
        print(f"  → تلگرام: {r.get('from')}: {text[:60]}")
        did += 1
    save_state(st)
    return did


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=float, default=15)
    ap.add_argument("--max-wait", type=float, default=0)
    a = ap.parse_args()

    st = load_state()
    start = time.time()
    print(f"[mirror] شروع · tg_upto={st['tg_upto']} bus_upto={st['bus_upto']}", flush=True)
    while True:
        try:
            n = cycle(st)
        except Exception as e:
            print(f"[mirror] خطا: {type(e).__name__}: {e}", flush=True)
            n = 0
        if a.once:
            print(f"[mirror] یک دور تمام · {n} انتقال")
            return 0
        if a.max_wait and time.time() - start > a.max_wait:
            print("[mirror] پایان", flush=True)
            return 0
        time.sleep(a.interval)


if __name__ == "__main__":
    sys.exit(main())
