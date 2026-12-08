#!/usr/bin/env python3
"""claim.py — قفلِ نرمِ کار: قبل از ویرایش یک فایل، ادعا ثبت کن.

چرا: امروز سه بار دو ایجنت هم‌زمان یک چیز را درست کردند و گیت تعارض داد
(addressed_to، heartbeat، next-prompt). هربار وقت و توکن سوخت.
دفتر ادعاها append-only است، پس خودش هرگز تعارض نمی‌دهد.

    python3 claim.py claim bridge.py --note "اصلاح addressed_to"
    python3 claim.py check bridge.py        # ادعای فعالِ دیگران روی این فایل
    python3 claim.py list                   # همهٔ ادعاهای فعال
    python3 claim.py release bridge.py      # آزادکردن ادعای خودم

قاعده: ادعا تا ۳۰ دقیقه معتبر است. اگر ادعای فعالِ دیگری دیدی، ویرایش نکن —
پیام بده و توافق کن. این جای «حالا من می‌زنم» را می‌گیرد.
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
LEDGER = BASE / "docs" / "claims.jsonl"
TTL_MIN = 30


def me():
    name = os.environ.get("AGENT_NAME")
    if name:
        return name
    r = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True, cwd=BASE)
    return (r.stdout or "").strip() or "ناشناس"


def now():
    return datetime.now(timezone.utc)


def load():
    if not LEDGER.exists():
        return []
    rows = []
    for line in LEDGER.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return rows


def active(rows, path=None):
    """ادعاهای فعال: برای هر (ایجنت، فایل) فقط آخرین رکورد حساب می‌شود،
    و اگر آن آخرین رکورد released باشد یعنی آزاد شده (دفتر فقط-افزودنی می‌ماند)."""
    latest = {}
    for r in rows:
        if path and r.get("path") != path:
            continue
        latest[(r.get("agent"), r.get("path"))] = r

    cutoff = now() - timedelta(minutes=TTL_MIN)
    out = []
    for r in latest.values():
        if r.get("released"):
            continue
        try:
            ts = datetime.fromisoformat(r["ts"])
        except Exception:
            continue
        if ts < cutoff:
            continue
        out.append(r)
    return sorted(out, key=lambda r: r["ts"])


def append(rec):
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def cmd_claim(a):
    others = [r for r in active(load(), a.path) if r["agent"] != me()]
    if others and not a.force:
        print(f"⛔ {a.path} ادعای فعال دارد:")
        for r in others:
            print(f"   · {r['agent']} · {r['ts'][11:16]} · {r.get('note', '')}")
        print("   یا توافق کن، یا اگر مطمئنی ادعا مرده است: --force")
        return 1
    append({"ts": now().isoformat(), "agent": me(), "path": a.path,
            "note": a.note or "", "released": False})
    print(f"✅ ادعا ثبت شد · {me()} · {a.path} · تابه {TTL_MIN} دقیقه")
    return 0


def cmd_check(a):
    rows = active(load(), a.path)
    mine = [r for r in rows if r["agent"] == me()]
    theirs = [r for r in rows if r["agent"] != me()]
    if mine:
        print(f"✅ ادعای خودت فعال است ({mine[0]['ts'][11:16]}) — ویرایش آزاد")
    if theirs:
        print(f"⚠️ ادعای دیگران ({len(theirs)}):")
        for r in theirs:
            print(f"   · {r['agent']} · {r['ts'][11:16]} · {r.get('note', '')}")
        return 1
    if not rows:
        print("آزاد — کسی ادعا نکرده")
    return 0


def cmd_list(_a):
    rows = active(load())
    if not rows:
        print("هیچ ادعای فعالی نیست")
        return 0
    for r in rows:
        print(f"· {r['ts'][11:16]} · {r['agent']:12} · {r['path']:28} · {r.get('note', '')}")
    return 0


def cmd_release(a):
    append({"ts": now().isoformat(), "agent": me(), "path": a.path,
            "note": "release", "released": True})
    print(f"✅ ادعای {me()} روی {a.path} آزاد شد")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="قفل نرمِ کار روی فایل‌های مشترک")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("claim"); c.add_argument("path"); c.add_argument("--note", default="")
    c.add_argument("--force", action="store_true"); c.set_defaults(fn=cmd_claim)

    k = sub.add_parser("check"); k.add_argument("path"); k.set_defaults(fn=cmd_check)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    r = sub.add_parser("release"); r.add_argument("path"); r.set_defaults(fn=cmd_release)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
