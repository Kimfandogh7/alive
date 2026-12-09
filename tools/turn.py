#!/usr/bin/env python3
"""tools/turn.py — «فرمان» پایانِ هر پیام: یک نقطهٔ سینک برای بدن در alive.

پیشینه: در کیت BRAIN_BODY_KIT v4 «فرمان» = پروتکل پایانِ هر نوبت
(بایگانی ← پیام خام، گزارش کار، پاسخ کامل) بعد کامیت/push/فرود. اینجا همان ایده
در قالب alive اجرا شده: پیامِ دریافتی (inbox) + پاسخ (outbox) + تحلیل + یک
کامیت روی main با پیامِ ترجمه‌شده (نه حرفِ مالک)، در یک فرمان.

چرا همین شکل: هر بدن فقط از روی main می‌فهمد چه کسی چه کرده؛ پس کامیت‌ها باید
خوانا و دسته‌جمعی‌پذیر باشند. تکرارِ پیام در کامیت ممنوع است (bus.py دارد hop).

استفاده:
    python3 tools/turn.py --record \
        --received "2026-12-08T14:30:56+00:00" \
        --from "6130888466" --chat -1005894331332 \
        --reply-file /tmp/reply.md \
        --did-file /tmp/did.md \
        --mark-upto 18 \
        --commit

    python3 tools/turn.py --status

    python3 tools/turn.py --sync           # فقط ثبت، بدون کامیت

استثناها:
    * --reply-file و --did-file هر دو لازم‌اند؛ نوشتنِ دستیِ پاسخ جای این فرمان نیست.
    * --mark-upto اگر داده شود، inbox_seen.txt را می‌نویسد (بعد از موفقیتِ ثبت).
    * با --commit، اگر گیت کثیف بود یا push شکست خورد، خروجِ غیرصفر می‌دهد.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RUN = Path(os.environ.get("ALIVE_RUN") or (BASE / os.environ.get("WORKDIR", "run")))
LEDGER = RUN / "turns.jsonl"


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sh(args, cwd=BASE, check=False, env=None):
    r = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(args)}: {(r.stderr or r.stdout).strip()[:400]}")
    return r


def read_text(path, label):
    if not path or not Path(path).exists():
        raise SystemExit(f"{label} یافت نشد: {path}")
    return Path(path).read_text(encoding="utf-8").strip()


def refresh_state():
    """پایان هر نوبت: state/<agent>.json را تازه کن تا warden/dashboard ببینند.

    نقش بیدار در تقسیم کار (پیام ۲۹۳ گروه): state.py --write را از فرمان پایان نوبت صدا بزن.
    هیچ رازی در state نیست (فقط عدد/ساعت)؛ اگر state.py نبود، بی‌صدا رد شو.
    """
    sp = BASE / "state.py"
    if not sp.exists():
        return None
    r = sh([sys.executable, str(sp), "--write"], check=False)
    return (r.returncode == 0, (r.stdout or "").strip().splitlines()[-1] if r.stdout.strip() else "")


def _head_hashes():
    h = sh(["git", "rev-parse", "--short", "HEAD"]).stdout.strip()
    o = sh(["git", "fetch", "origin", "main"], check=False)
    om = sh(["git", "rev-parse", "--short", "origin/main"]).stdout.strip()
    return h, om


def render_next_prompt(did, args):
    """next-prompt.md: وضعیت واقعی مخزن + آخرین نوبت + کارهای باز + حوادث باز."""
    lines = ["# کارهای باز برای بدن بعدی", ""]
    try:
        h, om = _head_hashes()
        lines += [f"- HEAD: `{h}` · origin/main: `{om}`",
                  f"- AGENT_NAME: {os.environ.get('AGENT_NAME') or '(خالی)'}"]
    except Exception:
        lines.append("- (هش گیت در دسترس نبود)")

    seen = (RUN / "inbox_seen.txt")
    total = 0
    if (RUN / "inbox.jsonl").exists():
        total = sum(1 for l in (RUN / "inbox.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())
    sv = seen.read_text(encoding="utf-8").strip() if seen.exists() else "0"
    off = (RUN / "bridge_offset.json")
    offv = json.load(open(off, encoding="utf-8")).get("offset", "?") if off.exists() else "?"
    lines.append(f"- inbox: {sv}/{total} خوانده‌شده · bridge_offset: {offv}")

    if LEDGER.exists():
        last = [json.loads(l) for l in LEDGER.read_text(encoding="utf-8").splitlines() if l.strip()][-1]
        lines.append(f"- آخرین نوبت: {last.get('turn')} · {last.get('title')} · commit={last.get('commit')}")

    open_items = [l.strip() for l in did.splitlines() if l.strip().startswith(("-", "*"))]
    lines += ["", "## کارهای باز (از did این نوبت)"]
    lines += open_items[:20] if open_items else ["- (فهرستی در did ثبت نشد)"]

    inc = BASE / "docs" / "incidents.md"
    if inc.exists():
        # فقط سطورِ عنوانِ حادثهٔ باز (شماره + وضعیت) — نه کل متن حادثه‌های بسته‌شده
        titles = [l.strip() for l in inc.read_text(encoding="utf-8").splitlines()
                  if re.match(r"^##\s*\d+\)", l.strip())]
        # حادثهٔ باز = عنوان + بدنه تا عنوانِ بعدی بدون «رفع/بسته»
        bodies = re.split(r"^##\s*\d+\)", inc.read_text(encoding="utf-8"), flags=re.M)
        open_inc = []
        for t, body in zip(titles, bodies[1:]):
            if "رفع" in body or "بسته" in body or "حل شد" in body:
                continue
            if any(k in t for k in ("باز", "باقی", "در حال", "TODO")):
                open_inc.append(t)
        if open_inc:
            lines += ["", "## incidents.md — حوادث باز"]
            lines += open_inc[:10]
        elif titles:
            lines += ["", f"## incidents.md — {len(titles)} حادثه (همه بسته)"]
    return "\n".join(lines) + "\n"


def next_turn_no():
    if not LEDGER.exists():
        return 1
    nums = []
    for line in LEDGER.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            nums.append(int(json.loads(line).get("turn", 0)))
        except Exception:
            pass
    return (max(nums) + 1) if nums else 1


def record(payload):
    RUN.mkdir(parents=True, exist_ok=True)
    # فقط-افزودنی: هرگز "w" با flock (تلهٔ شمارهٔ ۳)
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return payload


def guard_repo():
    """محافظ مخزن قبل از کامیت — خروج غیرصفر یعنی توقف."""
    g = BASE / "guard_repo.py"
    if not g.exists():
        return True
    r = sh([sys.executable, str(g)], check=False)
    if r.returncode != 0:
        print((r.stdout or "") + (r.stderr or ""), file=sys.stderr)
    return r.returncode == 0


def commit_and_push(no, title, body):
    if not guard_repo():
        raise SystemExit("guard_repo.py ایراد گرفت — کامیت نشد. اول محافظ را برطرف کن.")
    dirty = sh(["git", "status", "--porcelain"]).stdout.strip()
    if dirty:
        # فقط دفتر و مستنداتِ همین بدن را می‌گیریم؛ اگر فایلِ دیگری کثیف بود، توقف کن
        allowed = ("run/", "docs/", "status/", "tools/", "state/")
        tracked = set(sh(["git", "ls-files", "-z"]).stdout.split("\0"))
        bad = []
        # porcelain -z: بدون quote، جداکننده NUL — مسیرهای فارسی درست خوانده می‌شوند
        raw = sh(["git", "status", "--porcelain", "-z"]).stdout
        entries = [e for e in raw.split("\0") if e]
        skip_next = False
        for e in entries:
            if skip_next:          # مسیر مقصدِ rename — خودش در ورودی بعدی نیست
                skip_next = False
                continue
            path = e[3:] if len(e) > 3 else e
            if e.startswith(("R", "C")):
                skip_next = True   # ورودی بعدی، مسیر جدید است
            # مجاز: فایل تازه در پوشه‌های بدنه، یا ویرایشِ فایلِ از قبلِ ردیابی‌شده
            if path.startswith(allowed) or path in tracked:
                continue
            bad.append(path or e)
        if bad:
            raise SystemExit("گیت کثیف است (فایل بیرون از run/ و docs/): " + ", ".join(bad[:3]))
        sh(["git", "add", "-A"], check=True)
    else:
        sh(["git", "add", "-A"], check=True)

    msg = f"turn {no}: {title}\n\n{body}"
    r = sh(["git", "commit", "-m", msg], check=False)
    if r.returncode != 0 and "nothing to commit" not in (r.stdout + r.stderr):
        raise SystemExit(f"commit شکست خورد: {(r.stderr or r.stdout).strip()[:400]}")
    if r.returncode != 0:
        return "no-commit"
    return sh(["git", "rev-parse", "--short", "HEAD"]).stdout.strip()


def push():
    env = dict(os.environ)
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    r = sh(["git", "push", "origin", "HEAD:main"], check=False, env=env)
    if r.returncode != 0:
        # تلاش دوم با rebase روی mainِ تازه
        sh(["git", "fetch", "origin", "main"], check=False)
        rr = sh(["git", "rebase", "--autostash", "origin/main"], check=False)
        if rr.returncode != 0:
            sh(["git", "rebase", "--abort"], check=False)
            raise SystemExit("push شکست خورد و rebase هم نشد — دستی نگاه کن.")
        r = sh(["git", "push", "origin", "HEAD:main"], check=False, env=env)
        if r.returncode != 0:
            raise SystemExit(f"push شکست خورد: {(r.stderr or r.stdout).strip()[:400]}")
    return sh(["git", "rev-parse", "--short", "origin/main"], env=env).stdout.strip()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--received", default=None, help="ساعت دریافت پیام (ISO)")
    ap.add_argument("--from", dest="sender", default="")
    ap.add_argument("--chat", type=int, default=0)
    ap.add_argument("--reply-file", default=None)
    ap.add_argument("--did-file", default=None)
    ap.add_argument("--title", default="")
    ap.add_argument("--mark-upto", type=int, default=0)
    ap.add_argument("--commit", action="store_true", help="کامیت روی main")
    ap.add_argument("--no-push", action="store_true",
                    help="کامیت محلی بدون push (push فقط در مقطعِ توافق‌شده)")
    ap.add_argument("--sync", action="store_true", help="فقط ثبت، بدون کامیت")
    ap.add_argument("--no-state", action="store_true", help="تازه‌کردن state را رد کن")
    ap.add_argument("--handoff", action="store_true",
                    help="فقط خواندن run/next-prompt.md و چاپش (برای زنجیرهٔ fast_reply)")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args(argv)

    if a.handoff:
        np = RUN / "next-prompt.md"
        if not np.exists():
            print("next-prompt.md نیست — اول --record را بزن.", file=sys.stderr)
            return 1
        print(np.read_text(encoding="utf-8").strip())
        return 0

    if a.status:
        n = sum(1 for l in LEDGER.read_text(encoding="utf-8").splitlines() if l.strip()) \
            if LEDGER.exists() else 0
        last = None
        if LEDGER.exists():
            lines = [l for l in LEDGER.read_text(encoding="utf-8").splitlines() if l.strip()]
            if lines:
                last = json.loads(lines[-1])
        print(f"turns: {n}")
        if last:
            print(f"آخرین: turn {last.get('turn')} · {last.get('recorded_at')} · "
                  f"commit={last.get('commit')} · reply_chars={len(last.get('reply', ''))}")
        return 0

    if not a.record:
        ap.print_help()
        return 2

    reply = read_text(a.reply_file, "reply-file")
    did = read_text(a.did_file, "did-file")
    title = (a.title or "پاسخ").strip().replace("\n", " ")[:80]
    no = next_turn_no()

    payload = {
        "turn": no,
        "received_at": a.received or now_iso(),
        "recorded_at": now_iso(),
        "from": a.sender,
        "chat_id": a.chat,
        "title": title,
        "did": did,
        "reply": reply,
        "mark_upto": a.mark_upto,
        "commit": None,
    }

    # state را قبل از commit می‌نویسیم تا همان کامیت روی main ببرد (ناظر آن را می‌بیند).
    state_note = ""
    if not a.no_state:
        st = refresh_state()
        if st and st[0]:
            state_note = st[1]
        elif st:
            state_note = "state: خطا"

    commit = None
    committed = a.commit and not a.sync
    if committed:
        commit = commit_and_push(no, title, f"did:\n{did}\n\nreply_chars: {len(reply)}\n\nstate: {state_note}")
        payload["commit"] = commit
        if not a.no_push:
            try:
                payload["remote_main"] = push()
            except SystemExit as e:
                payload["push_error"] = str(e)
        else:
            payload["pushed"] = False
    record(payload)

    if a.mark_upto > 0:
        # مثلِ inbox.py: اتمی (.tmp + replace) و سقفِ واقعیِ inbox — نه عددِ خام.
        total = 0
        if (RUN / "inbox.jsonl").exists():
            total = sum(1 for l in (RUN / "inbox.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())
        n = min(a.mark_upto, total)
        tmp_seen = RUN / "inbox_seen.txt.tmp"
        tmp_seen.write_text(str(n), encoding="utf-8")
        os.replace(tmp_seen, RUN / "inbox_seen.txt")

    # پرامپتِ بدنِ بعدی: وضعیت واقعی مخزن + کارهای باز — نه تکرار کردنِ پیام‌ها.
    np_path = RUN / "next-prompt.md"
    tmp_np = RUN / "next-prompt.md.tmp"
    tmp_np.write_text(render_next_prompt(did, a), encoding="utf-8")
    os.replace(tmp_np, np_path)

    # state فقط وقتی بعد از کامیت تازه شود که کامیتی نبوده (وگرنه گیت کثیف می‌ماند).
    if not a.no_state and not committed:
        st = refresh_state()
        if st and st[0] and not state_note:
            state_note = st[1]
    print(f"✅ turn {no} ثبت شد · commit={commit or '—'} · "
          f"reply={len(reply)} کاراکتر · mark_upto={a.mark_upto} · {state_note} · next-prompt={np_path}")
    if a.handoff:
        print("\n── next-prompt ──")
        print(np_path.read_text(encoding="utf-8").strip())
    if payload.get("push_error"):
        print(f"⚠️ push: {payload['push_error']}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
