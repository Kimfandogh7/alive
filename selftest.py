#!/usr/bin/env python3
"""selftest.py — آزمونِ «چت صفر» روی یک کلون تازه.

معنی چت صفر (از کیت): کلون تازه باید بدون هیچ اصلاح دستی سبز شود.
این اسکریپت آن را می‌سنجد و صریح می‌گوید چه چیزی SKIP است (نیاز به توکن/محیط زنده)
تا با سبزِ دروغین اشتباه نشود.

اجرا، در ریشهٔ کلون تازه:
    python3 selftest.py

خروج: ۰ = همهٔ چک‌های ممکن سبز · ۱ = ایراد
"""

import glob
import os
import py_compile
import subprocess
import sys

OK, BAD, SKIP = "✅", "❌", "⏭"
results = []


def add(kind, name, why=""):
    results.append((kind, name, why))


def run(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def main():
    # ۱) ساختار پایه
    must = ["README.md", "docs/incidents.md", "docs/staying-awake.md", "docs/group-protocol.md",
            "docs/prompts/perfect.md", "docs/agents.json", "docs/agents-registry.md"]
    missing = [f for f in must if not os.path.exists(f)]
    add(BAD if missing else OK, "ساختار مستندات", f"گم: {', '.join(missing)}" if missing else "")

    # ۲) همهٔ پایتون‌ها کامپایل شوند
    py = [p for p in glob.glob("**/*.py", recursive=True) if "/.git/" not in p]
    bad_compile = []
    for p in py:
        try:
            py_compile.compile(p, doraise=True, cfile="/tmp/_st.pyc")
        except Exception as e:
            bad_compile.append(f"{p}: {e}")
    add(BAD if bad_compile else OK, f"کامپایل {len(py)} فایل پایتون",
        "; ".join(bad_compile[:3]) if bad_compile else "")

    # ۳) اسکریپت‌های کلیدی پاسخ --help بدهند (یعنی import و argparse سالم است)
    tools = ["verify.py", "acceptance.py", "guard_repo.py", "wawa.py", "bus.py", "tools/turn.py"]
    dead = []
    for t in tools:
        if not os.path.exists(t):
            dead.append(f"{t} نیست")
            continue
        r = run(f"python3 {t} --help")
        if r.returncode != 0 and not r.stdout.strip():
            dead.append(f"{t}: --help شکست")
    add(BAD if dead else OK, f"{len(tools)} ابزار کلیدی", "; ".join(dead))

    # ۴) محافظ مخزن (نشت توکن / فایل ممنوع)
    if os.path.exists("guard_repo.py"):
        r = run("python3 guard_repo.py")
        add(OK if r.returncode == 0 else BAD, "محافظ مخزن (بدون نشت)",
            "" if r.returncode == 0 else r.stdout.strip().splitlines()[-2:])
    else:
        add(BAD, "محافظ مخزن", "guard_repo.py نیست")

    # ۵) WAWA خودش تست شود
    if os.path.exists("wawa.py"):
        open("/tmp/_w1.txt", "w").write("یک دو سه چهار\n")
        open("/tmp/_w2.txt", "w").write("یک دو سه\n")
        r1 = run("python3 wawa.py /tmp/_w1.txt /tmp/_w2.txt")
        r2 = run("python3 wawa.py /tmp/_w1.txt /tmp/_w1.txt")
        good = r1.returncode == 1 and r2.returncode == 0
        add(OK if good else BAD, "wawa.py خودآزمون")
    else:
        add(BAD, "wawa.py", "نیست")

    # ۶) دفتر فقط-افزودنی: هیچ چیز جز append ممنوع
    ledgers = ["docs/incidents.md", "docs/timeline.md"]
    truncated = [f for f in ledgers if os.path.exists(f) and os.path.getsize(f) < 200]
    add(BAD if truncated else OK, "دفترهای فقط-افزودنی",
        f"مشکوک به بریدن: {truncated}" if truncated else "")

    # ۷) آزمون‌های stub بدون شبکه در tests/test_*.py
    test_files = sorted(glob.glob("tests/test_*.py"))
    if test_files:
        bad_tests = []
        for tf in test_files:
            r = run(f"{sys.executable} {tf}")
            if r.returncode != 0:
                bad_tests.append(tf)
        add(BAD if bad_tests else OK, f"آزمون‌های stub ({len(test_files)} فایل)",
            f"شکست: {', '.join(bad_tests)}" if bad_tests else "")

    # ۸) SKIP ها — نیاز به محیط زنده
    add(SKIP, "verify.py / acceptance.py زنده", "نیاز به .env و توکن؛ در کلون تازه اجرا نمی‌شود")
    add(SKIP, "heartbeat پل", "نیاز به پروسهٔ bridge در حال اجرا")
    add(SKIP, "ارسال/ری‌اکشن تلگرام", "نیاز به TG_TOKEN")

    print("آزمون چت صفر — کلون تازه\n" + "─" * 34)
    for kind, name, why in results:
        print(f"{kind} {name}" + (f"  — {why}" if why else ""))
    bad = sum(1 for k, _, _ in results if k == BAD)
    skip = sum(1 for k, _, _ in results if k == SKIP)
    print("─" * 34)
    print(f"سبز: {len(results) - bad - skip} · قرمز: {bad} · رد‌شده: {skip}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
