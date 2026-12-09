"""چک جامع سیستم — هر چک مستقل و تکرارپذیر.

استفاده:
    python3 verify.py            # یک دور
    python3 verify.py --rounds 5 # پنج دور و مقایسه
"""
import argparse
import ast
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))

def _run_dir():
    """پوشهٔ وضعیت زنده — قابل تغییر با SORUSH_RUN یا --run-dir."""
    candidates = [
        os.environ.get("SORUSH_RUN"),
        os.path.join(BASE, "run"),
        os.path.join(os.path.dirname(BASE), "agent_loop", "run"),
    ]
    for c in candidates:
        if c and os.path.exists(os.path.join(c, "clock.json")):
            return c
    return candidates[1]


RUN = _run_dir()
sys.path.insert(0, BASE)
os.chdir(BASE)

RESULTS = []


def check(name, fn):
    t0 = time.time()
    try:
        ok, detail = fn()
    except Exception as e:
        ok, detail = False, f"{type(e).__name__}: {e}"
    RESULTS.append({"name": name, "ok": bool(ok), "detail": str(detail)[:120],
                    "ms": round((time.time() - t0) * 1000)})
    return ok


# ---------- چک‌ها ----------

def c_syntax():
    bad = []
    for f in glob.glob("*.py"):
        try:
            ast.parse(open(f, encoding="utf-8").read())
        except SyntaxError as e:
            bad.append(f"{f}:{e.lineno}")
    return not bad, f"{len(glob.glob('*.py'))} فایل" if not bad else ", ".join(bad)


def c_identity():
    import thinker
    text = thinker.persona()
    ok = len(text) > 500 and "سروش" in text
    return ok, f"{len(text)} کاراکتر"


def c_no_secrets():
    pat = re.compile(r"\b\d{9,10}:[A-Za-z0-9_-]{30,}\b|\bgh[pous]_[A-Za-z0-9]{30,}\b")
    hits = []
    for f in glob.glob("**/*", recursive=True):
        if f.startswith(".git/") or not os.path.isfile(f):
            continue
        # run/ مصرفی و gitignore شده است و لاگِ خامِ پیام‌های گروه را نگه می‌دارد؛
        # اگر مالک رمزی در گروه بفرستد، همان‌جا می‌نشیند. نشتِ واقعی فقط در فایل‌های
        # tracked (guard_repo.py) و تاریخچهٔ گیت معنا دارد، پس run/ از این اسکن مستثنا است.
        if f.startswith("run/"):
            continue
        if f.endswith((".pyc", ".mp3", ".mp4", ".png", ".jpg", ".ogg")):
            continue
        try:
            if pat.search(open(f, encoding="utf-8", errors="ignore").read()):
                hits.append(f)
        except Exception:
            pass
    hist = subprocess.run(["git", "log", "-p", "--all"], capture_output=True, text=True)
    if pat.search(hist.stdout or ""):
        hits.append("git-history")
    return not hits, "پاک" if not hits else ", ".join(hits)


def c_doc_links():
    missing = []
    for md in glob.glob("*.md") + glob.glob("docs/*.md"):
        src = open(md, encoding="utf-8").read()
        for link in re.findall(r"\]\(([^)#]+\.md)\)", src):
            target = os.path.normpath(os.path.join(os.path.dirname(md), link))
            if not os.path.exists(target):
                missing.append(f"{md}→{link}")
    return not missing, "همه معتبر" if not missing else ", ".join(missing)


def c_env_ignored():
    tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout
    bad = [l for l in tracked.split() if l == ".env" or l.startswith("run/")]
    return not bad, ".env و run/ ردیابی نمی‌شوند" if not bad else str(bad)


def c_lock():
    import poller_lock
    with tempfile.TemporaryDirectory() as td:
        poller_lock.acquire(td)
        env = dict(os.environ, PYTHONPATH=BASE)
        r = subprocess.run([sys.executable, "-c",
                            "import poller_lock,sys;poller_lock.acquire(sys.argv[1])", td],
                           capture_output=True, text=True, env=env)
        poller_lock.release()
        return r.returncode == 3, "دومی رد شد (exit=3)" if r.returncode == 3 else f"exit={r.returncode}"


def c_tools():
    import tools
    ok1, r1 = tools.run("calc", {"expr": "2*(3+4)"}, "/tmp")
    ok2, _ = tools.run("now", {}, "/tmp")
    ok3, r3 = tools.run("nope", {}, "/tmp")
    good = ok1 and r1 == "14" and ok2 and not ok3
    return good, f"calc={r1}, ناشناخته={'رد شد' if not ok3 else 'قبول شد!'}"


def c_loop_smoke():
    with tempfile.TemporaryDirectory() as td:
        r = subprocess.run([sys.executable, "loop.py", "--source", "fake",
                            "--duration", "0.05", "--workdir", td],
                           capture_output=True, text=True, timeout=60)
        ok = r.returncode == 0 and '"reason": "budget_time"' in r.stdout
        return ok, "حلقه بالا آمد و با بودجه بست" if ok else r.stderr[-100:]


def c_clock_fresh():
    p = os.path.join(RUN, "clock.json")
    if not os.path.exists(p):
        return False, "clock.json نیست (clock.py اجرا نشده)"
    d = json.load(open(p, encoding="utf-8"))
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(d["now_utc"])).total_seconds()
    # بودجه از session.json خوانده می‌شود؛ اگر فایلِ لنگر نبود، از خودِ clock.json
    # (elapsed + left) برداشت می‌کنیم — نه عدد ثابت ۷۲۰۰ که با جلسات ۳۰۰ دقیقه‌ای نمی‌سازد.
    budget = d["session_elapsed_s"] + d["budget_left_s"]
    sp = os.path.join(RUN, "session.json")
    if os.path.exists(sp):
        try:
            budget = float(json.load(open(sp, encoding="utf-8")).get("budget_min", 120)) * 60
        except Exception:
            pass
    total = d["session_elapsed_s"] + d["budget_left_s"]
    consistent = abs(total - budget) <= 3
    return age < 15 and consistent, (f"عمر={age:.0f}s · جمع={total:.0f}s در برابر بودجهٔ {budget:.0f}s "
                                     f"{'✅' if consistent else '❌'}")


def c_bridge_fresh():
    p = os.path.join(RUN, "bridge_heartbeat.json")
    if not os.path.exists(p):
        return False, "heartbeat نیست"
    d = json.load(open(p, encoding="utf-8"))
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(d["now"])).total_seconds()
    alive = os.path.exists(f"/proc/{d['pid']}")
    return age < 70 and alive, f"عمر={age:.0f}s · pid {d['pid']} {'زنده' if alive else 'مرده'}"


def c_inbox_consistency():
    inbox = os.path.join(RUN, "inbox.jsonl")
    if not os.path.exists(inbox):
        return True, "inbox هنوز خالی"
    total = sum(1 for _ in open(inbox, encoding="utf-8"))
    seen_p = os.path.join(RUN, "inbox_seen.txt")
    seen = int(open(seen_p).read().strip() or 0) if os.path.exists(seen_p) else 0
    return seen <= total, f"seen={seen} ≤ total={total}"


def c_ffmpeg():
    import imageio_ffmpeg
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    r = subprocess.run([exe, "-version"], capture_output=True, text=True)
    return r.returncode == 0 and "ffmpeg" in r.stdout.lower(), os.path.basename(exe)


def c_pil_raqm():
    from PIL import features
    has = features.check("raqm")
    return has, "raqm موجود است" if has else "raqm نیست → متن فارسی خراب می‌شود"


def c_tgclient():
    import tgclient
    need = ["send_message", "send_photo", "send_audio", "send_video", "get_file",
            "download", "typing", "get_updates"]
    have = [m for m in need if hasattr(tgclient.TelegramClient, m)]
    return len(have) == len(need), f"{len(have)}/{len(need)} متد"


def c_git_clean():
    r = subprocess.run(["git", "-c", "core.quotepath=false", "status", "--porcelain"], capture_output=True, text=True)
    lines = [
        l for l in r.stdout.splitlines()
        if l.strip() and not re.match(r"^\s*M\s+state/[^/]+\.json$", l)
    ]
    return len(lines) == 0, "پاک" if not lines else " ".join(lines)[:80]


def c_deploy_files():
    need = ["Dockerfile", "agent-loop.service", "supervise.sh", "publish.sh"]
    missing = [f for f in need if not os.path.exists(f)]
    return not missing, "همه هست" if not missing else f"گم‌شده: {missing}"


CHECKS = [
    ("سینتکس پایتون", c_syntax),
    ("هویت", c_identity),
    ("نبود راز", c_no_secrets),
    ("لینک اسناد", c_doc_links),
    (".env و run/ ردیابی نشوند", c_env_ignored),
    ("قفل انحصاری", c_lock),
    ("ابزارها", c_tools),
    ("اجرای حلقه", c_loop_smoke),
    ("تازگی ساعت", c_clock_fresh),
    ("تازگی پل", c_bridge_fresh),
    ("سازگاری inbox", c_inbox_consistency),
    ("ffmpeg", c_ffmpeg),
    ("raqm (متن فارسی)", c_pil_raqm),
    ("کلاینت تلگرام", c_tgclient),
    ("فایل‌های استقرار", c_deploy_files),
    ("گیت تمیز", c_git_clean),
]


def one_round(i, verbose=True):
    RESULTS.clear()
    for name, fn in CHECKS:
        check(name, fn)
    ok = sum(1 for r in RESULTS if r["ok"])
    total = len(RESULTS)
    if verbose:
        print(f"── دور {i} (run: {os.path.basename(RUN)}) ──")
        for r in RESULTS:
            print(f"  {'✅' if r['ok'] else '❌'} {r['name']:<26} {r['detail']}")
    return ok, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=1)
    a = ap.parse_args()

    if a.rounds == 1:
        ok, total = one_round(1)
        print(f"\nنتیجه: {ok}/{total} قبول")
        return 0 if ok == total else 1

    summary, failures = [], {}
    for i in range(1, a.rounds + 1):
        ok, total = one_round(i)
        summary.append(f"{ok}/{total}")
        for r in RESULTS:
            if not r["ok"]:
                failures.setdefault(r["name"], []).append(i)

    print("── خلاصه ──")
    print("دورها: " + " · ".join(summary))
    if failures:
        print("\nشکست‌های تکرارشده:")
        for name, rounds in failures.items():
            print(f"  ❌ {name}: دور {rounds}")
        return 1
    print("\n✅ همهٔ چک‌ها در همهٔ دورها قبول — پایداری تأیید شد.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
