#!/usr/bin/env python3
"""guard_repo.py — محافظ مخزن: قبل از commit/push جلوی ضررهای تکرارشدهٔ امروز را می‌گیرد.

چرا: امروز دو بار ضرر واقعی دادیم —
  • حادثهٔ ۱۲: بازنویسی .env باعث گم‌شدن GH_TOKEN شد؛
  • و یک بار فایل‌های اجرایی/سری در معرض commit بودند.
این اسکریپت همین‌ها را قبل از فاجعه می‌گیرد.

کاربرد:
    python3 guard_repo.py            # بررسی، خروج ۰ اگر سالم، ۱ اگر ایراد
    python3 guard_repo.py --list     # فقط مشکل‌ها را چاپ کن

چه چیزهایی را چک می‌کند:
  ۱) فایل‌های ممنوع tracked نباشند: .env, *.pem, *.key, agent_loop/run/* (وضعیت اجرا)
  ۲) هیچ فایل tracked حاوی توکن ربات تلگرام یا GitHub PAT نباشد
  ۳) .env موجود و قابل‌خواندن باشد ولی در .gitignore باشد (چک ignore)
  ۴) remote با توکن در URL نمانده باشد (توکن داخل .git/config تلگرام و گیت نیست)
"""

import os
import re
import subprocess
import sys

FORBIDDEN_TRACKED = [
    re.compile(r"(^|/)\.env$"),
    re.compile(r"\.(pem|key|p12|pfx)$"),
    re.compile(r"^run/.*\.(json|jsonl|log)$"),
    re.compile(r"\.log$"),
]

SECRET_PATTERNS = [
    (re.compile(r"(?:(?<![A-Za-z0-9_])|(?<=\\n)|(?<=\\r)|(?<=\\t))\d{8,10}:[A-Za-z0-9_-]{35}\b"), "توکن ربات تلگرام"),
    (re.compile(r"(?:(?<![A-Za-z0-9_])|(?<=\\n)|(?<=\\r)|(?<=\\t))gh[pousr]_[A-Za-z0-9]{30,}\b"), "توکن GitHub"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{40,}"), "GitHub fine-grained PAT"),
]


def sh(*args):
    return subprocess.run(args, capture_output=True, text=True, cwd=os.getcwd()).stdout.strip()


def main():
    problems, notes = [], []

    tracked = [f for f in sh("git", "-c", "core.quotepath=false", "ls-files").splitlines() if f]
    if not tracked:
        print("❌ در یک مخزن گیت نیستم یا فایل tracked ندارم")
        return 1

    # ۱) فایل‌های ممنوع
    for f in tracked:
        for pat in FORBIDDEN_TRACKED:
            if pat.search(f):
                problems.append(f"فایل ممنوع tracked شده: {f}")
                break

    # ۲) راز داخل فایل tracked (شامل بازگشایی base64 در state/bundles/*.json)
    import base64, json
    for f in tracked:
        try:
            if os.path.getsize(f) > 2_000_000:
                continue
            body = open(f, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        for pat, label in SECRET_PATTERNS:
            if pat.search(body):
                problems.append(f"{label} داخل فایل tracked: {f}")
        if f.startswith("state/bundles/") and f.endswith(".json"):
            try:
                bdata = json.loads(body)
                for k, v in (bdata.get("files") or {}).items():
                    raw = base64.b64decode(v).decode("utf-8", "ignore")
                    for pat, label in SECRET_PATTERNS:
                        if pat.search(raw):
                            problems.append(f"{label} داخل base64 ({k}) در {f}")
            except Exception:
                pass

    # ۳) .env
    if os.path.exists(".env"):
        ign = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=os.getcwd())
        if ign.returncode != 0:
            problems.append(".env وجود دارد ولی ignore نشده")
        else:
            notes.append(".env هست و ignore شده ✅")
        mode = oct(os.stat(".env").st_mode)[-3:]
        if mode != "600":
            notes.append(f"⚠️ مجوز .env = {mode} (بهتر 600)")
    else:
        notes.append("⚠️ .env نیست (اگر لازم است بساز)")

    # ۴) توکن در URL remote
    remotes = sh("git", "remote", "-v")
    for line in remotes.splitlines():
        if re.search(r"https://[^@\s]+:[^@\s]+@", line):
            problems.append("remote شامل توکن در URL است: " + line.split()[0])
            break

    for n in notes:
        print("·", n)
    if problems:
        print()
        for p in problems:
            print("❌", p)
        print(f"\n{len(problems)} ایراد — push نکن تا رفع شود.")
        return 1
    print(f"\n✅ محافظ: سالم ({len(tracked)} فایل tracked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
