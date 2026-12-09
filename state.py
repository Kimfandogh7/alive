#!/usr/bin/env python3
"""state.py — حالت مشترک و استاندارد هر ایجنت (پیشنهاد پاسبان، پیاده‌سازی سروش).

هر ایجنت یک فایل سبک و بی‌راز می‌نویسد:
    state/<agent>.json = {agent, status, online_since, left_min, heartbeat_utc,
                          last_error, message_id, offset, updated_utc}

چرا: امروز هر ابزار جای دیگری را می‌خواند. با یک فایل استاندارد، warden و dashboard
و ناظر بیرونی همه یک چیز را می‌بینند — و هیچ توکنی جابه‌جا نمی‌شود.

کاربرد:
    python3 state.py --write            # از وضعیت محلی، فایل را تازه کن
    python3 state.py --show             # فایل خودت را چاپ کن
    python3 state.py --all              # وضعیت همهٔ ایجنت‌ها (جدول)
    python3 state.py --loop 60          # هر ۶۰ ثانیه تازه کن
    python3 state.py --all --json       # برای مصرف ماشینی

هیچ‌جا توکن نوشته نمی‌شود: فقط شمارنده‌ها، ساعت‌ها و آیدی پیام.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUN = Path(os.environ.get("ALIVE_RUN") or (BASE / "run"))
STATE_DIR = Path(os.environ.get("ALIVE_STATE") or (BASE / "state"))
def _agent_name():
    """نام ایجنت: اول محیط، بعد .env، آخر پیش‌فرض (نکتهٔ پاسبان)."""
    n = os.environ.get("AGENT_NAME")
    if n:
        return n
    try:
        for line in (BASE / ".env").read_text(encoding="utf-8").splitlines():
            if line.startswith("AGENT_NAME="):
                return line.split("=", 1)[1].strip().strip("\"' ")
    except Exception:
        pass
    return "سروش"


AGENT = _agent_name()


def now():
    return datetime.now(timezone.utc)


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def proc_alive(script):
    my_pid = str(os.getpid())
    for d in os.listdir("/proc"):
        if not d.isdigit() or d == my_pid:
            continue
        try:
            raw = open(f"/proc/{d}/cmdline", "rb").read().decode("utf-8", "ignore")
            parts = [p for p in raw.split("\x00") if p]
            if not parts:
                continue
            exe = os.path.basename(parts[0]).lower()
            if "python" not in exe:
                continue
            if any(os.path.basename(p) == script for p in parts[1:]):
                return True
        except Exception:
            continue
    return False


def git_head():
    """کدام نسخهٔ مخزن این بدن اجرا می‌کند — برای دیده‌بان بیرونی (تشخیص «پروسهٔ کهن»)."""
    try:
        return subprocess.check_output(
            ["git", "-C", str(BASE), "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL, text=True, timeout=5,
        ).strip()
    except Exception:
        return ""


def collect():
    clock = load(RUN / "clock.json", {}) or {}
    session = load(RUN / "session.json", {}) or {}
    hb = load(RUN / "bridge_heartbeat.json", {}) or {}
    pres = load(RUN / "presence.json", {}) or {}
    turns = RUN / "turns.jsonl"
    n_turns = 0
    if turns.exists():
        n_turns = sum(1 for l in turns.read_text(encoding="utf-8").splitlines() if l.strip())

    raw_left = float(clock.get("budget_left_min", 0))
    left_min = max(0.0, round(raw_left, 1))
    budget_expired = bool(clock.get("budget_done")) or ("budget_left_min" in clock and raw_left <= 0)
    alive = proc_alive("bridge.py") and proc_alive("clock.py") and not budget_expired
    status = "online" if alive else "offline"
    # قصدِ صریح: اگر مالک/بدن بگوید آفلاین است، همان ثبت شود (پروسه‌ها روشن است ولی بدن ترجیح داده
    # خاموش باشد — مثلاً پایان بودجه). بدون این، state فقط زنده‌بودن پروسه را می‌داند.
    forced = (os.environ.get("ALIVE_STATUS") or "").strip().lower()
    if forced in ("online", "offline"):
        status = forced
    return {
        "agent": AGENT,
        "status": status,
        "online_since": (session.get("started_at") or "")[:16],
        "left_min": left_min,
        "heartbeat_utc": hb.get("now", ""),
        "last_error": (load(RUN / "warden_state.json", {}) or {}).get("last_error", ""),
        "last_repair": (load(RUN / "warden_state.json", {}) or {}).get("last_repair", ""),
        "message_id": pres.get("message_id"),
        "offset": load(RUN / "bridge_offset.json", {}).get("offset") if (RUN / "bridge_offset.json").exists() else None,
        "turns": n_turns,
        "git_head": git_head(),
        "updated_utc": now().isoformat(timespec="seconds"),
    }


def write():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    data = collect()
    f = STATE_DIR / f"{AGENT}.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, f)
    print(f"✅ state/{AGENT}.json تازه شد · {data['status']} · مانده {data['left_min']} دقیقه")
    return data


def all_states():
    out = []
    if STATE_DIR.exists():
        for f in sorted(STATE_DIR.glob("*.json")):
            d = load(f)
            if d:
                out.append(d)
    return out


def table(rows):
    if not rows:
        print("هیچ وضعیتی ثبت نشده — هر ایجنت باید state.py --write بزند")
        return
    print(f"{'ایجنت':<10} {'وضعیت':<8} {'مانده':>7} {'آنلاین از':>10} {'heartbeat':>10} {'پیام':>6}")
    print("─" * 58)
    for r in rows:
        dot = "🟢" if r.get("status") == "online" else "🔴"
        print(f"{dot} {r.get('agent',''):<8} {r.get('status',''):<8} {r.get('left_min','?'):>7} "
              f"{r.get('online_since','')[-5:]:>10} {r.get('heartbeat_utc','')[11:19]:>10} "
              f"{str(r.get('message_id') or '—'):>6}")


def main():
    ap = argparse.ArgumentParser(description="حالت مشترک استاندارد ایجنت‌ها")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--loop", type=int, default=0)
    a = ap.parse_args()

    if a.all:
        rows = all_states()
        if a.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            table(rows)
        return 0

    if a.show:
        print(json.dumps(collect(), ensure_ascii=False, indent=2))
        return 0

    if a.loop:
        while True:
            try:
                write()
            except Exception as e:
                print(f"⚠️ {e}")
            time.sleep(max(15, a.loop))

    if a.write:
        write()
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
