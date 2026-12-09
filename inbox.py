"""خواندن پیام‌های تازه برای agent. فقط نمایش — چیزی به تلگرام نمی‌فرستد.

استفاده:
    python3 inbox.py            # پیام‌های خوانده‌نشده
    python3 inbox.py --all      # همه
    python3 inbox.py --mark     # همه را خوانده‌شده علامت بزن
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg_mod

BASE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=os.environ.get("ALIVE_RUN") or os.environ.get("WORKDIR") or "run")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--mark", action="store_true")
    ap.add_argument("--mark-upto", type=int, default=None,
                   help="فقط تا این تعداد پیام را خوانده‌شده علامت بزن (پیش‌فرض: همه — باگ‌دار بود)")
    a = ap.parse_args()

    cfg_mod.load_env()
    workdir = os.path.join(BASE, a.workdir) if not os.path.isabs(a.workdir) else a.workdir
    inbox = os.path.join(workdir, "inbox.jsonl")
    seen_path = os.path.join(workdir, "inbox_seen.txt")

    if not os.path.exists(inbox):
        print("inbox خالی است — هنوز پیامی از تلگرام ثبت نشده.")
        return 0

    rows = [json.loads(line) for line in open(inbox, encoding="utf-8") if line.strip()]
    seen = 0
    if os.path.exists(seen_path):
        try:
            seen = int(open(seen_path).read().strip() or 0)
        except Exception:
            seen = 0

    show = rows if a.all else rows[seen:]
    if not show:
        print(f"پیام تازه‌ای نیست. (کل {len(rows)} پیام، همه خوانده‌شده)")
    else:
        print(f"── {len(show)} پیام تازه ──")
        for i, r in enumerate(show, 1):
            print(f"{i}. [{r['ts']}] chat={r['chat_id']}  {r['text']}")

    if a.mark_upto is not None:
        n = min(a.mark_upto, len(rows))
        tmp_s = seen_path + ".tmp"
        with open(tmp_s, "w", encoding="utf-8") as f:
            f.write(str(n))
        os.replace(tmp_s, seen_path)
        print(f"(علامت خورد تا {n} از {len(rows)} — بقیه برای پاسخ باقی می‌مانند)")
    elif a.mark:
        tmp_s = seen_path + ".tmp"
        with open(tmp_s, "w", encoding="utf-8") as f:
            f.write(str(len(rows)))
        os.replace(tmp_s, seen_path)
        print(f"(علامت خورد: {len(rows)} پیام خوانده‌شده)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
