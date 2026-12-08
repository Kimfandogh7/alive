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
    json.dump(d, open(STATE, "w"), ensure_ascii=False)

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
                txt = (f"⏳ فقط {label} دقیقه زمان مانده\n"
                       f"سپری‌شده: {c.get('session_elapsed_min', 0):.0f} دقیقه از ۱۲۰\n"
                       f"برای توقف تمیز آماده می‌شوم.")
                subprocess.run([sys.executable, os.path.join(BASE, "send.py"),
                                "--to", str(chat), "--text", txt], check=False)
                sent[key] = c["now_utc"]
                save_state(sent)
                print(f"[alerts] هشدار {label} دقیقه فرستاده شد", flush=True)
        if c.get("budget_done"):
            print("[alerts] بودجه تمام شد — خروج", flush=True); return 0
        time.sleep(5)

if __name__ == "__main__":
    sys.exit(main())
