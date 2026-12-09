"""ساعت مستقل — از پل و از حلقه جدا است.

کارش سه چیز است:
۱) زمان واقعی و بودجهٔ جلسه را دقیق نگه می‌دارد (لنگر پایدار در session.json)
۲) «فریز» محیط را اندازه می‌گیرد: اختلاف ساعت دیواری با ساعت یکنوا
۳) heartbeat جدا می‌نویسد تا هرگز با heartbeat پل قاطی نشود

هیچ ارتباطی با تلگرام ندارد؛ اگر پل بمیرد، این همچنان می‌شمارد.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
try:
    import config as cfg_mod
    cfg_mod.load_env()
except Exception:
    pass

INTERVAL = 2.0
FREEZE_THRESHOLD = 5.0


def resolve_budget_min(cli_duration=None):
    if cli_duration is not None and cli_duration > 0:
        return float(cli_duration)
    try:
        env_dur = float(os.environ.get("DURATION_MIN") or 0)
        if env_dur > 0:
            return env_dur
    except Exception:
        pass
    return 120.0


def session_anchor(workdir, budget_min=120.0):
    os.makedirs(workdir, exist_ok=True)
    sess_path = os.path.join(workdir, "session.json")
    if os.path.exists(sess_path):
        try:
            return json.load(open(sess_path, encoding="utf-8"))
        except Exception:
            pass
    data = {
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "budget_min": int(budget_min) if float(budget_min).is_integer() else float(budget_min),
    }
    # نوشتنِ اتمی: اگر SIGTERM وسطِ نوشتن بخورد، session.json نباید ۰ بایت شود
    # (وگرنه لنگرِ بودجه گم می‌شود و کارت/هشدار دوباره «۰ دقیقه» می‌گویند).
    write_atomic(sess_path, data)
    return data


def write_atomic(path, payload):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration", type=float, default=None, help="بودجهٔ جلسه به دقیقه (پشتیبان: DURATION_MIN یا ۱۲۰)")
    ap.add_argument("--workdir", default=None, help="مسیر پوشهٔ run (پیش‌فرض: WORKDIR یا run)")
    a = ap.parse_args(argv)

    workdir = a.workdir or os.path.join(BASE, os.environ.get("WORKDIR", "run"))
    clock_path = os.path.join(workdir, "clock.json")
    gaps_path = os.path.join(workdir, "clock_gaps.jsonl")

    req_budget = resolve_budget_min(a.duration)
    sess = session_anchor(workdir, req_budget)
    start_wall = datetime.fromisoformat(sess["started_at"])
    budget_min = float(sess.get("budget_min", req_budget))
    budget = budget_min * 60

    ticks = 0
    total_freeze = 0.0
    freezes = 0
    prev_mono = prev_wall = None

    print(f"[clock] شروع · لنگر={sess['started_at']} · بودجه {budget_min:g} دقیقه", flush=True)

    while True:
        mono = time.monotonic()
        wall = datetime.now(timezone.utc)

        if prev_mono is not None:
            d_mono = mono - prev_mono
            d_wall = (wall - prev_wall).total_seconds()
            # ساعت یکنوا در فریز هم می‌ایستد؛ اختلافِ زیاد یعنی ساعت دیواری جلو رفته
            drift = d_wall - d_mono
            if drift > FREEZE_THRESHOLD:
                freezes += 1
                total_freeze += drift
                with open(gaps_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps({
                        "ts": wall.isoformat(timespec="seconds"),
                        "freeze_s": round(drift, 1),
                    }, ensure_ascii=False) + "\n")
                print(f"[clock] ⏸ فریز {drift:.1f}s تشخیص داده شد", flush=True)

        elapsed = (wall - start_wall).total_seconds()
        left = budget - elapsed
        write_atomic(clock_path, {
            "pid": os.getpid(),
            "now_utc": wall.isoformat(timespec="seconds"),
            "session_started_at": sess["started_at"],
            "session_elapsed_s": round(elapsed, 1),
            "session_elapsed_min": round(elapsed / 60, 1),
            "budget_left_s": round(left, 1),
            "budget_left_min": round(left / 60, 1),
            "budget_done": left <= 0,
            "ticks": ticks,
            "freezes_detected": freezes,
            "total_freeze_s": round(total_freeze, 1),
        })

        if left <= 0:
            print(f"[clock] بودجهٔ {budget_min:g} دقیقه تمام شد — ثبت وضعیت آفلاین روی کارت و توقف.", flush=True)
            try:
                import subprocess
                subprocess.run(
                    [sys.executable, os.path.join(BASE, "presence.py"), "--offline", "--update"],
                    env={**os.environ, "ALIVE_RUN": workdir},
                    timeout=15,
                    check=False,
                )
            except Exception as e:
                print(f"[clock] خطا در آفلاین‌کردن کارت: {e}", flush=True)
            return 0

        prev_mono, prev_wall = mono, wall
        ticks += 1
        time.sleep(INTERVAL)


if __name__ == "__main__":
    sys.exit(main())
