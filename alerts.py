"""هشدار بودجه — ۱۰، ۵ و ۲ دقیقهٔ آخر، یک بار هر کدام.

قانون گروه ۷: هر ایجنت موظف است قبل از تمام شدن زمانش هشدار بدهد.
"""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as cfg_mod

BASE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(BASE, os.environ.get("WORKDIR", "run"))
STATE = os.path.join(RUN, "alerts_sent.json")
THRESHOLDS = [(600, "۱۰"), (300, "۵"), (120, "۲")]

def load_state():
    if os.path.exists(STATE):
        try: return json.load(open(STATE))
        except Exception: pass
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
            time.sleep(5); continue
        left = c.get("budget_left_s", 1e9)
        for secs, label in THRESHOLDS:
            key = str(secs)
            if left <= secs and key not in sent:
                txt = format_alert(c, label)
                # الگوی «اول صدا زدن، بعد نوشتن»: فقط اگر ارسال موفق بود علامت بزن.
                # وگرنه یک EOF گذرای تلگرام هشدار را برای همیشه «فرستاده‌شده» می‌کند و دیگر تکرار نمی‌شود.
                rc = subprocess.run([sys.executable, os.path.join(BASE, "send.py"),
                                     "--to", str(chat), "--text", txt], check=False).returncode
                if rc == 0:
                    sent[key] = c["now_utc"]
                    save_state(sent)
                    print(f"[alerts] هشدار {label} دقیقه فرستاده شد", flush=True)
                else:
                    print(f"[alerts] هشدار {label} دقیقه فرستاده نشد (rc={rc}) — تلاش دوباره", flush=True)
        if c.get("budget_done"):
            print("[alerts] بودجه تمام شد — خروج", flush=True); return 0
        time.sleep(5)

if __name__ == "__main__":
    sys.exit(main())
