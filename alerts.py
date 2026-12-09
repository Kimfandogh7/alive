"""هشدار بودجه — ۱۰، ۵ و ۲ دقیقهٔ آخر، یک بار هر کدام.

قانون گروه ۷: هر ایجنت موظف است قبل از تمام شدن زمانش هشدار بدهد.
اگر سندباکس در خواب بوده و بودجه قبلاً منقضی شده (`left <= 0` یا `budget_done`)،
هشدارهای دیرهنگام ۱۰/۵/۲ دقیقه بعد از بیداری به دروغ ارسال نمی‌شوند.
"""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as cfg_mod

BASE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(BASE, os.environ.get("ALIVE_RUN") or os.environ.get("WORKDIR") or "run")
STATE = os.path.join(RUN, "alerts_sent.json")
THRESHOLDS = [(600, "۱۰"), (300, "۵"), (120, "۲")]


def load_state():
    if os.path.exists(STATE):
        try:
            return json.load(open(STATE, encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_state(d):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, STATE)


def budget_minutes(clock_data=None):
    sess_path = os.path.join(RUN, "session.json")
    if os.path.exists(sess_path):
        try:
            b = json.load(open(sess_path, encoding="utf-8")).get("budget_min")
            if b:
                return float(b)
        except Exception:
            pass
    if clock_data and clock_data.get("budget_min"):
        return float(clock_data["budget_min"])
    try:
        return float(os.environ.get("DURATION_MIN") or 120)
    except Exception:
        return 120.0


def format_alert(clock_data, label):
    bmin = budget_minutes(clock_data)
    return (f"⏳ فقط {label} دقیقه زمان مانده\n"
            f"سپری‌شده: {clock_data.get('session_elapsed_min', 0):.0f} دقیقه از {bmin:.0f}\n"
            f"برای توقف تمیز آماده می‌شوم.")


def main():
    cfg_mod.load_env()
    chat = int(os.environ.get("ALLOW_CHAT_IDS", "0").split(",")[0])
    sent = load_state()
    print(f"[alerts] شروع · مقصد {chat} · ارسال‌شده‌ها: {list(sent)}", flush=True)
    while True:
        try:
            c = json.load(open(os.path.join(RUN, "clock.json"), encoding="utf-8"))
        except Exception:
            time.sleep(5)
            continue
        left = c.get("budget_left_s", 1e9)
        sess_id = c.get("session_started_at", "")
        if sess_id and sent.get("_session") != sess_id:
            sent = {"_session": sess_id}
            save_state(sent)
            print(f"[alerts] سشن تازه تشخیص داده شد ({sess_id}) — ریست وضعیت هشدارها", flush=True)
        if c.get("budget_done") or left <= 0:
            print(f"[alerts] بودجه تمام یا در خواب منقضی شده (left={left:.1f}s) — بدون هشدار دیرهنگام؛ خروج", flush=True)
            return 0
        due = [(secs, label) for secs, label in THRESHOLDS if 0 < left <= secs and str(secs) not in sent]
        if due:
            # فقط کوچک‌ترین آستانهٔ متناسب با زمان واقعی مانده فرستاده شود؛ آستانه‌های ردشده علامت بخورند تا رگباری نشوند.
            target_secs, target_label = due[-1]
            txt = format_alert(c, target_label)
            # الگوی «اول صدا زدن، بعد نوشتن»: فقط اگر ارسال موفق بود علامت بزن.
            # وگرنه یک EOF گذرای تلگرام هشدار را برای همیشه «فرستاده‌شده» می‌کند و دیگر تکرار نمی‌شود.
            rc = subprocess.run([sys.executable, os.path.join(BASE, "send.py"),
                                 "--to", str(chat), "--workdir", RUN, "--text", txt], check=False).returncode
            if rc == 0:
                for secs, _ in due:
                    sent[str(secs)] = c["now_utc"] if secs == target_secs else f"skipped:{c['now_utc']}"
                save_state(sent)
                print(f"[alerts] هشدار {target_label} دقیقه فرستاده شد", flush=True)
            else:
                print(f"[alerts] هشدار {target_label} دقیقه فرستاده نشد (rc={rc}) — تلاش دوباره", flush=True)
        time.sleep(5)


if __name__ == "__main__":
    sys.exit(main())
