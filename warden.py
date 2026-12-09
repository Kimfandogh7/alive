#!/usr/bin/env python3
"""warden.py — ناظر همیشه‌بیدار: می‌بیند، خبر می‌دهد، پروسهٔ مرده را بالا می‌آورد.

ناظر لازم نیست فکر کند؛ لازم است نگذارد چیزی بی‌خبر بمیرد.

چه چیزهایی را می‌سنجد (هر ۳۰ ثانیه):
  ۱) بودجه: ۱۰ / ۵ / ۲ دقیقه — همان قانون مالک
  ۲) heartbeat پل: اگر از ۹۰ ثانیه کهنه‌تر شد → هشدار (+ بالا آوردن با --heal)
  ۳) کارت چنل: اگر بیش از ۵ دقیقه ویرایش نشده → هشدار
  ۴) ادعای کهنه: ادعای claim.py که >۳۰ دقیقه باز مانده
  ۵) اتمام بودجه: پیام پایانی یک‌بار

کاربرد:
    python3 warden.py --check                    # یک بار بررسی (برای تست)
    python3 warden.py --every 30                 # حلقهٔ دائمی
    python3 warden.py --every 30 --heal          # + بالا آوردن پروسهٔ مرده
    python3 warden.py --check --quiet            # فقط ایرادها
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
STATE = RUN / "warden_state.json"
LOG = RUN / "warden.log"

OWNER = os.environ.get("OWNER_CHAT_ID", "6130888466")
REPEAT_AFTER = 600          # یک هشدار تکراری زودتر از ۱۰ دقیقه دوباره فرستاده نشود
BUDGET_STEPS = (10, 5, 2)


def now():
    return datetime.now(timezone.utc)


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_state(st):
    RUN.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)


def age_s(path):
    p = Path(path)
    if not p.exists():
        return None
    return (time.time() - p.stat().st_mtime)


def log(line):
    RUN.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{now().isoformat(timespec='seconds')} {line}\n")


def notify(text, key, quiet=False):
    """پیام به مالک، با ضدتکرار بر اساس کلید.

    درس ۲۸ (باگِ واقعیِ پیداشده): نباید *پیش از* ارسال «فرستاده‌شده» را علامت زد، چون یک
    SSL EOF یا گیر کردنِ تلگرام باعث می‌شد هشدارِ بودجهٔ ۵/۲ دقیقه برای همیشه گم شود. حالا
    فقط وقتی `send` موفق باشد علامت می‌زنیم؛ وگرنه بارِ بعد دوباره تلاش می‌کند.
    """
    st = load(STATE, {}) or {}
    sent = st.get("sent", {})
    last = sent.get(key, 0)
    if time.time() - last < REPEAT_AFTER:
        log(f"skip(anti-repeat) {key}")
        return False

    ok = False
    if not quiet:
        try:
            sys.path.insert(0, str(BASE))
            from tgclient import TelegramClient  # noqa
            token = os.environ.get("TELEGRAM_BOT_TOKEN")
            if not token:
                for line in (BASE / ".env").read_text(encoding="utf-8").splitlines():
                    if line.startswith("TELEGRAM_BOT_TOKEN="):
                        token = line.split("=", 1)[1].strip().strip("\"' ")
                        break
            res = TelegramClient(token).send_message(OWNER, text)
            # `_call` خودِ result را برمی‌گرداند و در خطا استثنا می‌دهد؛ ولی برای احتیاط:
            # اگر result خالی/نامعتبر بود، نگهش نمی‌داریم تا هشدارِ بودجه گم نشود.
            ok = bool(res and (res.get("message_id") if isinstance(res, dict) else True))
            log(f"notify {key}: {'ok' if ok else 'no-result'} — {text[:60]}")
        except Exception as e:
            ok = False
            log(f"notify FAILED {key}: {e}")

    if ok:
        st["sent"] = sent
        st["sent"][key] = time.time()
        save_state(st)
    elif quiet:
        log(f"(quiet) {text[:80]}")
    return ok




# ── تعمیر (دستور مالک: «ناظر باید تعمیرکننده و روشن‌نگه‌دارنده باشد») ──────────
REPAIR_WINDOW = 600          # در هر ۱۰ دقیقه حداکثر ۲ تعمیر از هر نوع
REPAIR_MAX = 2


def _repair_allowed(kind):
    st = load(STATE, {}) or {}
    rep = st.get("repairs", {})
    now_ts = time.time()
    hist = [t for t in rep.get(kind, []) if now_ts - t < REPAIR_WINDOW]
    if len(hist) >= REPAIR_MAX:
        log(f"repair {kind}: سقف ۱۰ دقیقه پر است — دست نگه داشتم")
        return False
    hist.append(now_ts)
    rep[kind] = hist
    st["repairs"] = rep
    save_state(st)
    return True


def repair(kind, why):
    """تلاش برای تعمیر؛ خروجی: True اگر کاری کرد."""
    if not _repair_allowed(kind):
        return False
    log(f"repair {kind}: {why}")
    stamp = now().isoformat(timespec="seconds")
    st = load(STATE, {}) or {}
    # تعمیر ≠ خطا: هر کدام فیلد خودش را دارد تا ناظر خطای واقعی را خطا نبیند
    st.setdefault("last_error", "")
    st["last_repair"] = f"{stamp} · {why}"
    st["last_repair_at"] = stamp
    save_state(st)

    if kind in ("clock.py", "bridge.py", "dashboard.py", "alerts.py"):
        sup = BASE / "supervise_agent.sh"
        if proc_alive("supervise_agent.sh"):
            log("repair: نگهبان از قبل زنده است — دومی بالا نمی‌آورم")
            return True
        if sup.exists():
            env = {**os.environ, "SOURCE": os.environ.get("SOURCE", "telegram")}
            subprocess.Popen(["bash", str(sup)], start_new_session=True, env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    if kind == "stuck-bridge":
        hb = load(RUN / "bridge_heartbeat.json", {}) or {}
        pid = hb.get("pid")
        if pid:
            try:
                os.kill(int(pid), 15)          # SIGTERM؛ supervisor دوباره بالا می‌آورد
                log(f"repair stuck-bridge: SIGTERM به pid {pid}")
                time.sleep(3)
            except Exception as e:
                log(f"repair stuck-bridge: kill ناموفق {e}")
        if not proc_alive("supervise_agent.sh"):
            sup = BASE / "supervise_agent.sh"
            if sup.exists():
                env = {**os.environ, "SOURCE": os.environ.get("SOURCE", "telegram")}
                subprocess.Popen(["bash", str(sup)], start_new_session=True, env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    if kind == "presence":
        pr = BASE / "presence.py"
        if pr.exists():
            pres = load(RUN / "presence.json", {}) or {}
            chat = pres.get("chat") or os.environ.get("CHANNEL_ID", "")
            env = {**os.environ, "ALIVE_RUN": str(RUN), "AGENT_NAME": AGENTNAME()}
            for k in ("AGENT_BIO", "AGENT_PROJECT"):
                if os.environ.get(k):
                    env[k] = os.environ[k]
            cmd = [sys.executable, "-u", str(pr)]
            if chat:
                cmd += ["--chat", str(chat), "--loop", "120"]
            else:
                cmd += ["--send"]
            subprocess.Popen(cmd, start_new_session=True,
                             env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    if kind.startswith("stale-"):
        # پروسهٔ کهن: اول بکشش (SIGTERM)، بعد بگذار تازه بالا بیاید.
        script = kind[len("stale-"):]
        pid = _proc_pid(script)
        if pid:
            try:
                os.kill(int(pid), 15)
                log(f"repair {kind}: SIGTERM به pid {pid}")
                time.sleep(2)
            except Exception as e:
                log(f"repair {kind}: kill ناموفق {e}")
                return False
        if script in SUPERVISED:
            if not proc_alive("supervise_agent.sh"):
                sup = BASE / "supervise_agent.sh"
                if sup.exists():
                    env = {**os.environ, "SOURCE": os.environ.get("SOURCE", "telegram")}
                    subprocess.Popen(["bash", str(sup)], start_new_session=True, env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        if kind == "stale-card-resend":
            pres = load(RUN / "presence.json", {}) or {}
            chat = pres.get("chat")
            if not chat:
                log("repair stale-card-resend: chat در presence.json نیست")
                return False
            env = {**os.environ, "ALIVE_RUN": str(RUN)}
            for k in ("AGENT_NAME", "AGENT_BIO", "AGENT_PROJECT"):
                if os.environ.get(k):
                    env[k] = os.environ[k]
            subprocess.Popen([sys.executable, str(BASE / "presence.py"),
                              "--chat", str(chat), "--send"],
                             start_new_session=True, env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            log("repair stale-card-resend: presence.py --send فراخوانی شد (همان کارت ویرایش می‌شود)")
            return True
        if script == "presence.py":
            pres = load(RUN / "presence.json", {}) or {}
            chat = pres.get("chat")
            if not chat:
                log(f"repair {kind}: chat در presence.json نیست — دستی بالا بیاور")
                return False
            env = {**os.environ, "ALIVE_RUN": str(RUN)}
            for k in ("AGENT_NAME", "AGENT_BIO", "AGENT_PROJECT"):
                if os.environ.get(k):
                    env[k] = os.environ[k]
            subprocess.Popen(["python3", "-u", str(BASE / "presence.py"),
                              "--chat", str(chat), "--loop", "120"],
                             start_new_session=True, env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        log(f"repair {kind}: {script} توسط نگهبان پوشش داده نمی‌شود — دستی ری‌استارت کن")
        return False
    return False


def check_budget(problems, heal):
    clock = load(RUN / "clock.json")
    if not clock:
        problems.append(("clock.json نیست", "ساعت بالا نیست"))
        return
    c_age = age_s(RUN / "clock.json")
    if c_age is not None and c_age > 60:
        return
    left = float(clock.get("budget_left_min", 0))
    # فقط وقتی بودجه مثبت است و در پنجرهٔ واقعی همان پله هستیم هشدار بده (نه بعد از خواب طولانی)
    if left > 0:
        for step in sorted(BUDGET_STEPS):
            if left <= step and left >= step - 3.0:
                problems.append((f"budget<{step}",
                                 f"⏳ بودجه: {left:.1f} دقیقه مانده — کمتر از {step}"))
                break
    elif left >= -3.0:
        problems.append(("budget-end", "⛔ بودجه تمام شد — حلقه باید بسته شود"))


def check_heartbeat(problems, heal):
    hb = load(RUN / "bridge_heartbeat.json")
    if not hb:
        problems.append(("no-heartbeat", "🫀 heartbeat پل نیست — پل بالا نیست"))
        return
    try:
        ts = datetime.fromisoformat(hb["now"])
        age = (now() - ts).total_seconds()
    except Exception:
        age = None
    if age is not None and age > 90:
        problems.append(("stale-heartbeat", f"🫀 heartbeat {age:.0f} ثانیه کهنه است (پل گیر کرده)"))
        if heal and age > 120 and proc_alive("bridge.py"):
            repair("stuck-bridge", f"heartbeat {age:.0f}s کهنه ولی پروسه زنده — ری‌استارت")


def check_card(problems, heal):
    pres = load(RUN / "presence.json")
    if not pres or not pres.get("message_id"):
        return  # اختیاری
    # mtime خودِ state به‌روزترین نشانه است (لاگ ممکن است نباشد یا بافر شود)
    a = age_s(RUN / "presence.json")
    # دستورِ مالک ۶۳۸: «اگر بعد از دو دقیقه تغییری ایجاد نشد، اول چت را چک کن؛ اگر بسته بود دوباره
    # روشن کن.» پس آستانهٔ هشدار ۱۵۰ ثانیه است؛ و اگر ۳۰۰ ثانیه بگذرد (کارت باز هم تازه نشده)
    # یعنی پیام حذف/بسته شده — کارت را دوباره می‌فرستیم.
    if a and a > 150:
        problems.append(("stale-card", f"🖼 کارت چنل {a/60:.1f} دقیقه تازه نشده (آستانهٔ ۲ دقیقه)"))
    if a and a > 300 and heal:
        repair("stale-card-resend", "کارت چنل بیش از ۵ دقیقه تازه نشده — همان کارت را ویرایش می‌کنم")
    if not any("presence.py" in _cmd(p) for p in os.listdir("/proc") if p.isdigit()):
        problems.append(("no-presence", "🖼 حلقهٔ presence.py اجرا نمی‌شود"))
        if heal:
            repair("presence", "حلقهٔ حضور خاموش بود — دوباره راه انداختم")


def check_claims(problems, heal):
    f = BASE / "docs" / "claims.jsonl"
    if not f.exists():
        return
    cutoff = now().timestamp() - 30 * 60
    latest = {}
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        latest[(r.get("agent"), r.get("path"))] = r
    stale = [r for r in latest.values()
             if not r.get("released") and now().timestamp() - _ts(r.get("ts")) > 1800]
    for r in stale:
        problems.append((f"stale-claim:{r.get('path')}",
                         f"🔒 ادعای کهنه: {r.get('agent')} روی {r.get('path')} (>۳۰ دقیقه)"))


def _ts(s):
    try:
        return datetime.fromisoformat(s).timestamp()
    except Exception:
        return 0


# ── پروسهٔ کهن (درس واقعی جلسهٔ ۲: کد عوض شده ولی پروسه را ری‌استارت نکرده‌ایم) ──
# supervise_agent.sh فقط پروسهٔ *مرده* را برمی‌گرداند. پروسهٔ *کهن* زنده به نظر می‌رسد
# ولی کد قدیمی را اجرا می‌کند — بدتر از مردن، چون بی‌صدا کارِ اشتباه می‌کند.
# شاهد: dashboard.py از ۱۴:۴۰ اجرا می‌شد و فقط یک ایجنت را نشان می‌داد (۱۶:۰۳ کدش عوض شده بود).
STALE_SCRIPTS = ("presence.py", "dashboard.py", "bus_mirror.py",
                "clock.py", "bridge.py", "alerts.py")
SUPERVISED = ("clock.py", "bridge.py", "dashboard.py", "alerts.py")


def _proc_pid(script):
    """PID پروسه‌ای که این اسکریپت را اجرا می‌کند (اولین تطابق).

    دقیق: باید یک آرگومانِ جدا با پایتون باشد، وگرنه bash که اسم اسکریپت را در
    دستورش دارد (مثل خود اسکریپت نگهبان) اشتباهی انتخاب می‌شود.
    """
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        parts = [p for p in _cmd(d).split("\x00") if p]
        if not any("python" in p for p in parts):
            continue
        if any(p == script or p.endswith("/" + script) for p in parts):
            return d
    return None


def _proc_start(pid):
    """زمان شروع پروسه (epoch) از /proc/<pid>/stat — بدون وابستگی به ps."""
    try:
        raw = open(f"/proc/{pid}/stat", "rb").read().decode("utf-8", "ignore")
        rest = raw.rsplit(")", 1)[1].split()      # بعد از comm که ممکن است فاصله دارد
        start_ticks = int(rest[19])              # field 22 = starttime
        hz = os.sysconf("SC_CLK_TCK")
        with open("/proc/stat", encoding="utf-8") as f:
            btime = next(int(l.split()[1]) for l in f if l.startswith("btime "))
        return btime + start_ticks / hz
    except Exception:
        return None


def check_stale(problems, heal):
    for script in STALE_SCRIPTS:
        f = BASE / script
        if not f.exists():
            continue
        pid = _proc_pid(script)
        if not pid:
            continue
        started = _proc_start(pid)
        if started is None:
            continue
        code_mt = f.stat().st_mtime
        if code_mt > started + 1:                # کد بعد از شروع پروسه عوض شده
            hm = datetime.fromtimestamp(code_mt, timezone.utc).strftime("%H:%M")
            problems.append((f"stale-{script}",
                             f"♻️ {script} کهن است — کد ساعت {hm}، ولی پروسه از "
                             f"{(time.time() - started) / 60:.0f} دقیقهٔ پیش"))
            if heal:
                repair(f"stale-{script}", f"{script} کهن بود (کد {hm}) — ری‌استارت")


def check_processes(problems, heal):
    for script in ("clock.py", "bridge.py"):
        if _proc_pid(script) is None:
            problems.append((f"dead-{script}", f"💀 {script} مرده است"))
            if heal:
                repair(script, f"{script} مرده بود — بالا آوردم")


def AGENTNAME():
    return os.environ.get("AGENT_NAME", "سروش")


def proc_alive(script):
    """آیا پروسه‌ای با این نام در حال اجراست؟"""
    for d in os.listdir("/proc"):
        if d.isdigit() and script in _cmd(d):
            return True
    return False


def _cmd(pid):
    try:
        return open(f"/proc/{pid}/cmdline", "rb").read().decode("utf-8", "ignore")
    except Exception:
        return ""


def run_once(quiet=False, heal=False):
    problems = []
    check_budget(problems, heal)
    check_heartbeat(problems, heal)
    check_card(problems, heal)
    check_claims(problems, heal)
    check_processes(problems, heal)
    check_stale(problems, heal)

    if not quiet:
        clock = load(RUN / "clock.json", {}) or {}
        print(f"warden — {now().strftime('%H:%M:%S')} UTC · بودجه {clock.get('budget_left_min', '?')}")

    for key, text in problems:
        notify(f"🔔 {text}", key, quiet=quiet)
        print(f"  ⚠️ {text}")

    if not problems and not quiet:
        print("  ✅ همه‌چیز سالم")
    return len(problems)


def main():
    ap = argparse.ArgumentParser(description="ناظر همیشه‌بیدار")
    ap.add_argument("--check", action="store_true", help="یک بار بررسی")
    ap.add_argument("--every", type=int, default=0, help="هر چند ثانیه (۰=یک‌بار)")
    ap.add_argument("--heal", action="store_true", help="پروسهٔ مرده را بالا بیاور")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    if a.every:
        while True:
            try:
                run_once(quiet=a.quiet, heal=a.heal)
            except Exception as e:
                log(f"loop error: {e}")
            time.sleep(max(10, a.every))
    return 0 if run_once(quiet=a.quiet, heal=a.heal) >= 0 else 1


if __name__ == "__main__":
    sys.exit(main())
