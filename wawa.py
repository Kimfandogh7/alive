#!/usr/bin/env python3
"""wawa.py — جاروی کلمه‌به‌کلمه (WAWA): اثبات صفر-گم‌شدگی قبل از هر حذف/بازنویسی.

چرا: امروز دو ضرر واقعی از بازنویسی کور آمد — .env که GH_TOKEN را گم کرد،
و فایلی که توکنش پاک شد ولی باید مطمئن شویم چیز دیگری گم نشده.
قاعدهٔ کیت: هیچ حذفی بدون اثبات کلمه‌به‌کلمه.

کاربرد:
    # ۱) دو فایل را مقایسه کن
    python3 wawa.py old.md new.md

    # ۲) نسخهٔ گیت را با فایل کاری مقایسه کن (قبل از commit)
    python3 wawa.py --git HEAD docs/incidents.md

    # ۳) فقط کلمه‌های گم‌شده را ببین
    python3 wawa.py --quiet old.md new.md

خروج: ۰ = هیچ کلمه‌ای گم نشده (افزودن آزاد) · ۱ = کلمه گم شده
"""

import re
import subprocess
import sys
from collections import Counter


def words(text):
    return Counter(re.findall(r"\S+", text))


def read(p):
    try:
        return open(p, encoding="utf-8").read()
    except FileNotFoundError:
        return ""


def main(argv):
    args = [a for a in argv[1:]]
    quiet = "--quiet" in args
    git_mode = "--git" in args
    pos = [a for a in args if not a.startswith("--")]

    if git_mode:
        if len(pos) < 2:
            print("استفاده: wawa.py --git <rev> <file>")
            return 2
        rev, path = pos[0], pos[1]
        old = subprocess.run(["git", "show", f"{rev}:{path}"],
                             capture_output=True, text=True).stdout
        new = read(path)
        label_old, label_new = f"{rev}:{path}", path
    else:
        if len(pos) < 2:
            print("استفاده: wawa.py <old> <new>")
            return 2
        label_old, label_new = pos[0], pos[1]
        old, new = read(label_old), read(label_new)

    wo, wn = words(old), words(new)
    lost, added = wo - wn, wn - wo
    n_lost, n_added = sum(lost.values()), sum(added.values())

    if not quiet:
        print(f"قدیم: {label_old} ({sum(wo.values())} کلمه)")
        print(f"جدید: {label_new} ({sum(wn.values())} کلمه)")
        print(f"افزوده: {n_added} · حذف‌شده: {n_lost}")

    if n_lost:
        print(f"\n❌ {n_lost} کلمه گم شد — حذف بی‌اثبات ممنوع:")
        for w, c in list(lost.items())[:25]:
            print(f"   -{c}× {w}")
        if len(lost) > 25:
            print(f"   … و {len(lost) - 25} مورد دیگر")
        return 1

    if not quiet:
        print("\n✅ هیچ کلمه‌ای گم نشده (افزودن مجاز)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
