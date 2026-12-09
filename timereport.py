"""گزارش زمان و زنده بودن — اعداد همیشه زنده، نه از پیش نوشته.

این اسکریپت هیچ متن آماده‌ای ندارد؛ هر بار از run/clock.json و run/bridge_* می‌خواند
و خروجی را همان لحظه می‌سازد.

استفاده:
    python3 timereport.py              # چاپ
    python3 timereport.py --send       # ساخت و ارسال به مالک
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BASE = os.path.dirname(os.path.abspath(__file__))


def _run_dir():
    w = os.environ.get("ALIVE_RUN") or os.environ.get("WORKDIR") or "run"
    return w if os.path.isabs(w) else os.path.join(BASE, w)


RUN = _run_dir()


def load(name, default=None, run_dir=None):
    p = os.path.join(run_dir or _run_dir(), name)
    if not os.path.exists(p):
        return default
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def hm(seconds):
    m, s = divmod(int(max(0, seconds)), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h} ساعت و {m} دقیقه"
    return f"{m} دقیقه و {s} ثانیه"


def _budget_min(clock, sess):
    for src in (sess, clock):
        if isinstance(src, dict) and src.get("budget_min"):
            try:
                return float(src["budget_min"])
            except Exception:
                pass
    try:
        return float(os.environ.get("DURATION_MIN") or 120)
    except Exception:
        return 120.0


def _budget_label(bmin):
    m = int(round(bmin))
    if m > 0 and m % 60 == 0:
        return f"{m // 60} ساعت"
    return f"{m} دقیقه"


def _pid_is_bridge(pid):
    if not pid:
        return False
    p = f"/proc/{pid}/cmdline"
    if not os.path.exists(p):
        return False
    try:
        cmd = open(p, "rb").read().decode("utf-8", "ignore")
        return "bridge.py" in cmd
    except Exception:
        return False


def count(name, run_dir=None):
    p = os.path.join(run_dir or _run_dir(), name)
    return sum(1 for line in open(p, encoding="utf-8") if line.strip()) if os.path.exists(p) else 0


def build(run_dir=None):
    rd = run_dir or _run_dir()
    clock = load("clock.json", {}, run_dir=rd)
    sess = load("session.json", {}, run_dir=rd)
    hb = load("bridge_heartbeat.json", {}, run_dir=rd)
    now = datetime.now(timezone.utc)

    t = now.astimezone(ZoneInfo("Asia/Tehran"))
    j = now.astimezone(ZoneInfo("Africa/Johannesburg"))

    elapsed = clock.get("session_elapsed_s", 0)
    left = clock.get("budget_left_s", 0)
    b_label = _budget_label(_budget_min(clock, sess))
    pid = hb.get("pid")
    alive = _pid_is_bridge(pid)
    seen = 0
    try:
        seen = int(open(os.path.join(rd, "inbox_seen.txt"), encoding="utf-8").read().strip() or 0)
    except Exception:
        pass
    total = count("inbox.jsonl", run_dir=rd)

    lines = [
        f"🕒 تهران: {t:%H:%M:%S}  ({t:%Y-%m-%d})",
        f"🌍 UTC: {now:%H:%M:%S}   ·  ژوهانزبورگ: {j:%H:%M:%S}",
        "",
        f"⏱ زنده بوده‌ام: {hm(elapsed)}",
        f"⏳ از بودجهٔ {b_label} مانده: {hm(left)}",
        "",
        f"🔌 پل تلگرام: {'زنده' if alive else 'خاموش'} (pid {pid or '—'})",
        f"📥 پیام‌ها: {total} دریافتی · {seen} پاسخ‌داده‌شده · {max(0, total - seen)} در صف",
        f"📤 ارسالی: {count('outbox.jsonl', run_dir=rd)}",
    ]
    if clock.get("freezes_detected"):
        lines.append(f"⏸ فریزهای شناسایی‌شده: {clock['freezes_detected']} بار "
                     f"({clock.get('total_freeze_s', 0):.0f} ثانیه)")
    if clock.get("budget_done"):
        lines.append(f"\n🏁 بودجهٔ {b_label} تمام شد — این آخرین گزارش من است.")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--to", type=int)
    a = ap.parse_args()

    text = build()
    if a.send:
        import config as cfg_mod
        cfg_mod.load_env()
        chat = a.to or (cfg_mod.parse_args(["--status"]).allow_chat_ids or [None])[0]
        if not chat:
            chat = int(os.environ.get("ALLOW_CHAT_IDS", "0").split(",")[0])
        subprocess.run([sys.executable, os.path.join(BASE, "send.py"),
                        "--to", str(chat), "--text", text], check=True)
        return 0
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
