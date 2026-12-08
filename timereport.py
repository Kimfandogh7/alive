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
RUN = os.path.join(BASE, os.environ.get("WORKDIR", "run"))


def load(name, default=None):
    p = os.path.join(RUN, name)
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


def count(name):
    p = os.path.join(RUN, name)
    return sum(1 for line in open(p, encoding="utf-8") if line.strip()) if os.path.exists(p) else 0


def build():
    clock = load("clock.json", {})
    hb = load("bridge_heartbeat.json", {})
    now = datetime.now(timezone.utc)

    t = now.astimezone(ZoneInfo("Asia/Tehran"))
    j = now.astimezone(ZoneInfo("Africa/Johannesburg"))

    elapsed = clock.get("session_elapsed_s", 0)
    left = clock.get("budget_left_s", 0)
    pid = hb.get("pid")
    alive = bool(pid) and os.path.exists(f"/proc/{pid}")
    seen = 0
    try:
        seen = int(open(os.path.join(RUN, "inbox_seen.txt")).read().strip() or 0)
    except Exception:
        pass
    total = count("inbox.jsonl")

    # بودجهٔ واقعی از elapsed+left — نه عدد ثابت «۲ ساعت» (باگ واقعی: جلسهٔ ۵ ساعته
    # گزارش می‌شد «از بودجهٔ ۲ ساعت مانده ۱ ساعت و ۵۸ دقیقه»).
    budget_total = elapsed + left

    lines = [
        f"🕒 تهران: {t:%H:%M:%S}  ({t:%Y-%m-%d})",
        f"🌍 UTC: {now:%H:%M:%S}   ·  ژوهانزبورگ: {j:%H:%M:%S}",
        "",
        f"⏱ زنده بوده‌ام: {hm(elapsed)}",
        f"⏳ از بودجهٔ {hm(budget_total)} مانده: {hm(left)}",
        "",
        f"🔌 پل تلگرام: {'زنده' if alive else 'خاموش'} (pid {pid or '—'})",
        f"📥 پیام‌ها: {total} دریافتی · {seen} پاسخ‌داده‌شده · {max(0, total - seen)} در صف",
        f"📤 ارسالی: {count('outbox.jsonl')}",
    ]
    if clock.get("freezes_detected"):
        lines.append(f"⏸ فریزهای شناسایی‌شده: {clock['freezes_detected']} بار "
                     f"({clock.get('total_freeze_s', 0):.0f} ثانیه)")
    if clock.get("budget_done"):
        lines.append(f"\n🏁 بودجهٔ {hm(budget_total)} تمام شد — این آخرین گزارش من است.")
    return "\n".join(lines)




def latency_report(workdir="run"):
    """فاصلهٔ «رسیدن پیام» تا «ارسال پاسخ» برای هر پاسخ — عدد واقعی، نه حس."""
    import json
    from datetime import datetime, timezone
    import os
    inbox = os.path.join(workdir, "inbox.jsonl")
    outbox = os.path.join(workdir, "outbox.jsonl")
    if not (os.path.exists(inbox) and os.path.exists(outbox)):
        return []
    ins = [json.loads(l) for l in open(inbox, encoding="utf-8") if l.strip()]
    outs = [json.loads(l) for l in open(outbox, encoding="utf-8") if l.strip()]
    def t(x):
        return datetime.fromisoformat(x["ts"].replace("Z", "+00:00"))
    res = []
    for o in outs:
        prior = [i for i in ins if t(i) <= t(o) and i.get("chat_id") == o.get("chat_id")]
        if not prior:
            continue
        wait = (t(o) - t(prior[-1])).total_seconds()
        res.append(round(wait, 1))
    return res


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
