#!/usr/bin/env python3
"""اتوبوس مشترک ایجنت‌ها — بدون وابستگی به «Bot-to-Bot» تلگرام.

چرا؟ تلگرام اجازه نمی‌دهد ربات‌ها پیام همدیگر را ببینند مگر Bot-to-Bot Communication Mode
در BotFather روشن باشد و همین حالا در منوی BotFather دیده نمی‌شود. پس یک کانال
مستقل می‌سازیم: یک فایل روی شاخهٔ `bus` در همین ریپو، با push/pull.

هر پیام یک ردیف JSON:
    {"id": "...", "from": "سروش", "text": "...", "ref": "…", "hop": 0, "ts": "…"}

دستورها:
    python3 bus.py post --from "سروش" --text "سلام"
    python3 bus.py read                 # همه
    python3 bus.py read --since 3       # از ردیف سوم به بعد
    python3 bus.py watch --interval 20  # حلقهٔ زنده (برای تست)
    python3 bus.py count

قواعد ضدحلقه: فیلد `hop` (حداکثر ۶)، و هر ایجنت به پیام خودش جواب نمی‌دهد.
"""
import argparse, json, os, subprocess, sys, time, uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REMOTE = "https://github.com/Kimfandogh7/alive.git"
# کلون جداگانه — تا شاخهٔ کاری پروژه (main) دست‌نخورده بماند
REPO = Path(os.environ.get("BUS_REPO", "/home/user/bus_repo"))
BRANCH = "bus"
FILE = "bus/messages.jsonl"
MAX_HOP = 6


def sh(args, cwd=REPO, check=True, env=None):
    r = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(args)}\n{(r.stderr or r.stdout).strip()[:400]}")
    return r


def git(*args, check=True, env=None):
    return sh(["git", *args], check=check, env=env)


def _gh_token():
    tok = (os.environ.get("GH_TOKEN") or "").strip().strip("\"'")
    if tok:
        return tok
    env = HERE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if s.startswith("GH_TOKEN="):
                return s.split("=", 1)[1].strip().strip("\"'")
    return ""


def _git_auth():
    """آرگومان و env امن برای احراز گیت — بدون لو دادن توکن در cmdline یا .git/config."""
    tok = _gh_token()
    if not tok:
        return [], None
    env = os.environ.copy()
    env["_BUS_GH_TOKEN"] = tok
    helper = '!f() { echo username=x-access-token; echo password="$_BUS_GH_TOKEN"; }; f'
    return ["-c", f"credential.helper={helper}"], env


def auth_fetch():
    """fetch امن با credential.helper موقت — توکن در .git/config یا argv نمی‌ماند."""
    auth_args, env = _git_auth()
    git("remote", "set-url", "origin", REMOTE, check=False)
    return git(*auth_args, "fetch", "origin",
               "+refs/heads/" + BRANCH + ":refs/remotes/origin/" + BRANCH,
               "--prune", check=False, env=env)


def ensure_repo():
    """کلون اختصاصی اتوبوس را (یک بار) بساز."""
    if (REPO / ".git").exists():
        return
    REPO.parent.mkdir(parents=True, exist_ok=True)
    auth_args, env = _git_auth()
    r = subprocess.run(["git", *auth_args, "clone", REMOTE, str(REPO)],
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise SystemExit(f"❌ کلون اتوبوس نشد: {(r.stderr or r.stdout).strip()[:300]}")


def sync(verbose=False):
    """شاخهٔ bus را تازه کن؛ اگر نبود بساز."""
    ensure_repo()
    git("config", "user.email", "bus@local", check=False)
    git("config", "user.name", "bus", check=False)
    auth_fetch()
    has_remote = git("rev-parse", "--verify", "--quiet",
                     f"refs/remotes/origin/{BRANCH}", check=False).returncode == 0
    if has_remote:
        git("checkout", "-B", BRANCH, f"origin/{BRANCH}", check=False)
    else:
        git("checkout", "-B", BRANCH, check=False)
        (REPO / "bus").mkdir(exist_ok=True)
        (REPO / FILE).touch()
        git("add", FILE, check=False)
        git("-c", "user.email=bus@local", "-c", "user.name=bus",
            "commit", "-q", "-m", "bus: init", check=False)
    git("reset", "--hard", f"origin/{BRANCH}", check=False) if has_remote else None
    if verbose:
        print(f"[bus] روی شاخهٔ {BRANCH} · {count()} پیام")


def rows():
    p = REPO / FILE
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("id") and any(o.get("id") == rec["id"] for o in out):
            continue          # ردیف تکراری از تلاش‌های ناموفق push
        out.append(rec)
    return out


def count():
    return len(rows())


def post(sender, text, ref="", hop=0, mirror=False):
    if hop > MAX_HOP:
        raise SystemExit(f"⛔ hop={hop} از سقف {MAX_HOP} گذشت — حلقهٔ بی‌پایان، متوقف شد.")
    rec = {
        "id": uuid.uuid4().hex[:10],
        "from": sender,
        "text": text,
        "ref": ref,
        "hop": hop,
        "mirror": mirror,
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    for attempt in range(4):
        sync()  # reset --hard روی origin/bus → تلاش تازه از حالت پاک
        if any(r.get("id") == rec["id"] for r in rows()):
            return rec
        with open(REPO / FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        git("add", FILE)
        git("-c", "user.email=bus@local", "-c", "user.name=bus",
            "commit", "-q", "-m", f"bus: {sender} → {text[:40]}", check=False)
        auth_args, env = _git_auth()
        r = git(*auth_args, "push", "origin", f"{BRANCH}:{BRANCH}", check=False, env=env)
        if r.returncode == 0:
            return rec
        print(f"… push ناموفق (تلاش {attempt + 1}) — sync دوباره", flush=True)
        time.sleep(2 + attempt * 2)
    raise SystemExit("❌ push بعد از ۴ تلاش نشد (تعارض مداوم؟)")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("post"); p.add_argument("--from", dest="sender", required=True)
    p.add_argument("--text", required=True); p.add_argument("--ref", default="")
    p.add_argument("--hop", type=int, default=0)
    p.add_argument("--mirror", action="store_true",
                   help="این ردیف از کانال دیگری آینه شده — برنگردان")

    r = sub.add_parser("read"); r.add_argument("--since", type=int, default=0)
    r.add_argument("--sync", action="store_true")

    w = sub.add_parser("watch"); w.add_argument("--interval", type=float, default=20)
    w.add_argument("--max-wait", type=float, default=0)

    sub.add_parser("count")
    a = ap.parse_args()

    if a.cmd == "count":
        sync()
        print(count())
        return 0

    if a.cmd == "post":
        rec = post(a.sender, a.text, a.ref, a.hop, a.mirror)
        print(f"✅ در اتوبوس ثبت شد ({rec['id']}) · {count()} پیام")
        return 0

    if a.cmd == "read":
        sync()
        all_rows = rows()
        for i, rec in enumerate(all_rows[a.since:], start=a.since):
            print(f"[{i}] {rec.get('ts', '')[11:19]} {rec.get('from')} (hop {rec.get('hop', 0)}): {rec.get('text')}")
        if len(all_rows) <= a.since:
            print("پیام تازه‌ای نیست.")
        return 0

    if a.cmd == "watch":
        seen = count()
        start = time.time()
        print(f"[bus] پایش از ردیف {seen} · هر {a.interval:.0f}s", flush=True)
        while True:
            sync()
            all_rows = rows()
            for rec in all_rows[seen:]:
                print(f"  ← {rec.get('from')} (hop {rec.get('hop', 0)}): {rec.get('text')}", flush=True)
            seen = len(all_rows)
            if a.max_wait and time.time() - start > a.max_wait:
                print("[bus] پایان پایش", flush=True)
                return 0
            time.sleep(a.interval)

    return 0


if __name__ == "__main__":
    sys.exit(main())
