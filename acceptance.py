#!/usr/bin/env python3
"""acceptance.py — «آیا این ایجنت جدید سالم است؟» با یک دستور.

برای ایجنتی که تازه راه افتاده. هر چک مستقل است و در پایان می‌گوید دقیقاً چه چیزی ناقص است.

    python3 acceptance.py
    python3 acceptance.py --json
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUN = Path(os.environ.get("SORUSH_RUN", BASE / "run"))
results = []


def check(name, fn, hint=""):
    try:
        ok, detail = fn()
    except Exception as e:
        ok, detail = False, f"{type(e).__name__}: {e}"
    results.append({"name": name, "ok": bool(ok), "detail": str(detail), "hint": hint})
    print(f"{'✅' if ok else '❌'} {name:<28} {detail}")


def rd(name, default=None):
    p = RUN / name
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


def jl(name):
    p = RUN / name
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def c_env():
    envf = BASE / ".env"
    if not envf.exists():
        return False, ".env نیست"
    txt = envf.read_text()
    tok = re.search(r"^TELEGRAM_BOT_TOKEN=(\S+)$", txt, re.M)
    allow = re.search(r"^ALLOW_CHAT_IDS=(\S+)$", txt, re.M)
    if not tok:
        return False, "TELEGRAM_BOT_TOKEN خالی یا نیست"
    if not allow:
        return False, "ALLOW_CHAT_IDS خالی است"
    return True, f"توکن ✓ ({len(tok.group(1))} کاراکتر) · {len(allow.group(1).split(','))} چت مجاز"


def c_git_identity():
    r = subprocess.run(["git", "config", "user.email"], cwd=str(BASE), capture_output=True, text=True)
    r2 = subprocess.run(["git", "config", "user.name"], cwd=str(BASE), capture_output=True, text=True)
    if not r.stdout.strip() or not r2.stdout.strip():
        return False, "user.email/user.name ست نشده → rebase و push می‌شکند"
    return True, f"{r2.stdout.strip()} <{r.stdout.strip()}>"


def c_proc(script):
    me = os.getpid()
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == me:
            continue
        try:
            parts = [p for p in open(f"/proc/{pid}/cmdline", "rb").read().decode(errors="ignore").split("\x00") if p]
        except Exception:
            continue
        if any(p == script for p in parts):
            return True, f"زنده (pid {pid})"
    return False, "اجرا نشده"


def c_clock():
    d = rd("clock.json")
    if not d:
        return False, "run/clock.json نیست"
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(d["now_utc"])).total_seconds()
    if age > 15:
        return False, f"کهنه است ({age:.0f}s) — clock.py مرده"
    return True, f"عمر {age:.0f}s · مانده {d['budget_left_min']:.0f} دقیقه"


def c_budget_matches():
    s = rd("session.json", {})
    c = rd("clock.json", {})
    if not s or not c:
        return False, "session.json یا clock.json نیست"
    want = float(s.get("budget_min", 120)) * 60
    got = c["session_elapsed_s"] + c["budget_left_s"]
    return abs(got - want) <= 3, f"{got:.0f}s در برابر {want:.0f}s"


def c_bridge_heartbeat():
    d = rd("bridge_heartbeat.json")
    if not d:
        return False, "heartbeat نیست"
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(d["now"])).total_seconds()
    return age < 90, f"heartbeat {age:.0f}s پیش · offset {d.get('offset')}"


def c_offset_file():
    d = rd("bridge_offset.json")
    if not d or not d.get("offset"):
        return False, "bridge_offset.json نیست یا صفر است (پیام تکراری می‌گیری)"
    return True, f"offset={d['offset']}"


def c_single_poller():
    n, pids = 0, []
    me = os.getpid()
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == me:
            continue
        try:
            parts = [p for p in open(f"/proc/{pid}/cmdline", "rb").read().decode(errors="ignore").split("\x00") if p]
        except Exception:
            continue
        if "bridge.py" in parts and any(p.endswith("python3") for p in parts[:1]):
            n += 1
            pids.append(pid)
    return n == 1, f"{n} poller {pids if n != 1 else ''}"


def c_poll_setting():
    src = (BASE / "wait_for_message.py").read_text(encoding="utf-8")
    m = re.search(r'"--poll"[^\n]*default=([\d.]+)', src)
    if not m:
        return False, "پارامتر --poll در کد پیدا نشد"
    v = float(m.group(1))
    return v <= 1.0, f"poll پیش‌فرض {v}s"


def c_react_ready():
    r = subprocess.run([sys.executable, "-c",
                        "import sys;sys.path.insert(0,'%s');from tgclient import TelegramClient as T;"
                        "print(hasattr(T,'set_message_reaction'))" % BASE],
                       capture_output=True, text=True)
    return "True" in r.stdout, "set_message_reaction موجود" if "True" in r.stdout else "متد ری‌اکشن نیست"


def c_inbox_seen():
    n = len(jl("inbox.jsonl"))
    p = RUN / "inbox_seen.txt"
    seen = int(p.read_text().strip() or 0) if p.exists() else 0
    return seen <= n, f"seen={seen} ≤ total={n}"


def c_alerts():
    p = RUN / "alerts.log"
    if not p.exists():
        return False, "alerts.log نیست — هشدار ۱۰/۵/۲ اجرا نشده"
    return True, p.read_text(encoding="utf-8").strip().splitlines()[0][:70]


def c_bus():
    r = subprocess.run([sys.executable, str(BASE / "bus.py"), "count"],
                       capture_output=True, text=True, timeout=90)
    if r.returncode != 0:
        return False, (r.stderr or r.stdout).strip()[:80]
    return True, f"{r.stdout.strip()} پیام روی اتوبوس"


def c_identity():
    files = list((BASE / "docs").glob("identity*.md"))
    return len(files) >= 1, f"{len(files)} فایل هویت: " + ", ".join(f.name for f in files)


def c_docs():
    need = ["README.md", "docs/staying-awake.md", "docs/group-protocol.md",
            "docs/incidents.md", "docs/bus.md", "docs/prompts/perfect.md"]
    missing = [f for f in need if not (BASE / f).exists()]
    return not missing, "همه هست" if not missing else f"ناقص: {missing}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    print(f"acceptance.py — {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n")
    check(".env و توکن", c_env, "cp .env.example .env و توکن را پر کن")
    check("هویت git", c_git_identity, "git config user.email / user.name")
    check("اسناد لازم", c_docs, "ریپو را کامل کلون کن")
    check("فایل هویت شخصی", c_identity, "docs/identity-<نام‌تو>.md بساز")
    for s in ("clock.py", "dashboard.py", "alerts.py"):
        check(f"پروسهٔ {s}", lambda s=s: c_proc(s), f"nohup python3 -u {s} &")
    check("تازگی ساعت", c_clock, "clock.py را بالا بیاور")
    check("هم‌خوانی بودجه", c_budget_matches, "session.json را دستکاری نکن")
    check("تک‌پلر (flock)", c_single_poller, "یکی از pollerها را ببند")
    check("heartbeat پل", c_bridge_heartbeat, "bridge.py را با nohup بالا بیاور")
    check("offset پایدار", c_offset_file, "offset باید ذخیره شود، نه صفر")
    check("poll ≤ ۱ ثانیه", c_poll_setting, "--poll پیش‌فرض را کم کن")
    check("ری‌اکشن آماده", c_react_ready, "set_message_reaction در tgclient")
    check("سازگاری inbox", c_inbox_seen, "mark-upto را بعد از پاسخ بزن")
    check("هشدار بودجه", c_alerts, "alerts.py را اجرا کن")
    check("اتوبوس", c_bus, "bus.py post/read را تست کن")

    ok = sum(1 for r in results if r["ok"])
    total = len(results)
    print(f"\n── {ok}/{total} ──")
    for r in results:
        if not r["ok"]:
            print(f"  ❌ {r['name']}: {r['detail']}   ← {r['hint']}")
    if ok == total:
        print("✅ این ایجنت از نظر زیرساخت سالم است.")
    if a.json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
