"""منتظر می‌ماند تا پیام تازه‌ای در inbox برسد، بعد برمی‌گردد تا agent فکر کند.

این همان «بودن در مرحلهٔ ۵» است: منتظر رویداد → بیدار → تصمیم → دوباره منتظر.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))


def count_lines(path):
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as f:
        return sum(1 for line in f if line.strip())


def mark_seen(workdir, n):
    with open(os.path.join(workdir, "inbox_seen.txt"), "w") as f:
        f.write(str(n))


def seen(workdir):
    p = os.path.join(workdir, "inbox_seen.txt")
    if not os.path.exists(p):
        return 0
    try:
        return int(open(p).read().strip() or 0)
    except Exception:
        return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="run")
    ap.add_argument("--max-wait", type=float, default=240)
    ap.add_argument("--poll", type=float, default=0.5)
    a = ap.parse_args()

    workdir = a.workdir if os.path.isabs(a.workdir) else os.path.join(BASE, a.workdir)
    inbox = os.path.join(workdir, "inbox.jsonl")

    start = time.time()
    while time.time() - start < a.max_wait:
        n = count_lines(inbox)
        if n > seen(workdir):
            rows = [json.loads(l) for l in open(inbox, encoding="utf-8") if l.strip()]
            new = rows[seen(workdir):]
            mark_seen(workdir, n)
            # قانون ۱۰: همه را بخوان، ولی فقط برای تگ‌شده‌ها بیدار شو
            actionable = [r for r in new if r.get("reply_expected", True)]
            for r in new:
                if r.get("reply_expected", True):
                    continue
                print(f"  [خواندم] {r.get('from','?')}: {r['text'][:300]}")
            if actionable:
                print(f"[WAKE] {len(actionable)} پیام خطاب به من پس از {time.time() - start:.2f}s انتظار")
                for r in actionable:
                    print(f"  · chat={r['chat_id']} · msg_id={r.get('message_id')} · "
                          f"addr={r.get('addressed')} · {r.get('ts', '')[11:19]}")
                    print(f"    {r['text']}")
                # بودجه را همین‌جا بیاور تا یک دور اضافهٔ cat clock.json لازم نباشد
                try:
                    c = json.load(open(os.path.join(workdir, "clock.json"), encoding="utf-8"))
                    print(f"  [بودجه] مانده {c['budget_left_min']:.0f} دقیقه · تیک {c['ticks']}")
                except Exception:
                    pass
                return 0
            print(f"[WAKE] فقط پیام‌های دیگران بود ({len(new)}) — خواندم، جواب نمی‌دهم")
        time.sleep(a.poll)

    print(f"[IDLE] {a.max_wait:.0f}s انتظار، پیام تازه‌ای نرسید — حلقه ادامه دارد")
    return 0


if __name__ == "__main__":
    sys.exit(main())
