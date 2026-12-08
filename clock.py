"""ساعت مستقل — از پل و از حلقه جدا است.

کارش سه چیز است:
۱) زمان واقعی و بودجهٔ ۲ ساعت را دقیق نگه می‌دارد (لنگر پایدار)
۲) «فریز» محیط را اندازه می‌گیرد: اختلاف ساعت دیواری با ساعت یکنوا
۳) heartbeat جدا می‌نویسد تا هرگز با heartbeat پل قاطی نشود

هیچ ارتباطی با تلگرام ندارد؛ اگر پل بمیرد، این همچنان می‌شمارد.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
WORKDIR = os.path.join(BASE, os.environ.get("WORKDIR", "run"))
CLOCK = os.path.join(WORKDIR, "clock.json")
GAPS = os.path.join(WORKDIR, "clock_gaps.jsonl")
SESSION = os.path.join(WORKDIR, "session.json")

INTERVAL = 2.0
FREEZE_THRESHOLD = 5.0


def session_anchor():
    os.makedirs(WORKDIR, exist_ok=True)
    if os.path.exists(SESSION):
        try:
            return json.load(open(SESSION, encoding="utf-8"))
        except Exception:
            pass
    data = {"started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "budget_min": 120}
    with open(SESSION, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return data


def write_atomic(path, payload):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp, path)


def main():
    sess = session_anchor()
    start_wall = datetime.fromisoformat(sess["started_at"])
    budget = sess.get("budget_min", 120) * 60

    ticks = 0
    total_freeze = 0.0
    freezes = 0
    prev_mono = prev_wall = None

    print(f"[clock] شروع · لنگر={sess['started_at']} · بودجه {sess.get('budget_min', 120)} دقیقه", flush=True)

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
                with open(GAPS, "a", encoding="utf-8") as f:
                    f.write(json.dumps({
                        "ts": wall.isoformat(timespec="seconds"),
                        "freeze_s": round(drift, 1),
                    }, ensure_ascii=False) + "\n")
                print(f"[clock] ⏸ فریز {drift:.1f}s تشخیص داده شد", flush=True)

        elapsed = (wall - start_wall).total_seconds()
        left = budget - elapsed
        write_atomic(CLOCK, {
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
            print("[clock] بودجهٔ ۲ ساعت تمام شد — توقف.", flush=True)
            return 0

        prev_mono, prev_wall = mono, wall
        ticks += 1
        time.sleep(INTERVAL)


if __name__ == "__main__":
    sys.exit(main())
