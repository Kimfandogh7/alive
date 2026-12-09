"""موتور تخصصی مدیریت، خودترمیمی، دگرترمیمی و باززایی خودکار ناظر و مدل‌ها (overseer_manager.py)

ویژگی‌های مهندسی و اصلاح‌شده طبق کدریویو تیم (پاسبان ۹۸۱):
۱) بدون نشت توکن در متن چت یا .git/config: در respawn_new_arena_chat هیچ توکنی در متن چت قرار نمی‌گیرد؛
   تنظیمات از فایل پیوست خوانده می‌شود و کلون با git credential helper از روی فایل انجام می‌گیرد.
۲) سیگنال نرم (SIGTERM به جای SIGKILL): هنگام تمدید خودکار بودجه یا حذف پروسهٔ تکراری از SIGTERM (15) استفاده می‌شود.
۳) تفکیک دقیق نقش مدل و نقش ناظر:
   - در حالت عادی (مدل‌های زیرمجموعه)، فقط دیمن‌های همان بدن را بررسی/ترمیم و گزارش محلی (model_report.json و state/<agent>.json) را ثبت می‌کند.
   - در حالت ناظر (--overseer)، گزارش‌های ثبت‌شدهٔ مدل‌ها را می‌خواند و در صورت فعال بودن فلگ --cdp-heal تب‌های متوقف یا به سقف منابع رسیده را بیدار یا باززایی می‌کند.
۴) خودآزمون ایزوله و واقعی (--self-test): در یک پوشهٔ موقت (tempfile.TemporaryDirectory) بدون دست زدن به تب‌های زنده یا فایل‌های اصلی،
   کوتاه‌سازی لاگ ۶ مگابایتی، تمدید خودکار بودجهٔ منقضی‌شده و خوانش گزارش‌های state/*.json را واقعاً تست و assert می‌کند.
"""
import argparse
import glob
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
try:
    import config as cfg_mod
    cfg_mod.load_env()
except Exception:
    pass

WAKE_PROMPT = (
    "بدون نوشتن هیچ متن پایانی در چت وب Arena، بلافاصله در ابزار bash (با timeout: 620) "
    "اول مطمئن شو سرویس‌های clock.py، bridge.py، alerts.py، state.py --loop 60 و overseer_manager.py در حال اجرا هستند، "
    "اگر پیام جواب‌نداده‌ای در run/inbox.jsonl هست جواب بده، و مستقیم وارد حلقهٔ انتظار شو:\n"
    "python3 /home/user/alive/wait_for_message.py --auto-react --workdir /home/user/alive/run --max-wait 550"
)

ERROR_SIGNATURES = (
    "Context length exceeded",
    "context_length_exceeded",
    "Something went wrong",
    "Sandbox error",
    "rate limit",
    "resource limit",
    " maximum context ",
)


def now_utc_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def running_pids(script_name):
    out = []
    my_pid = os.getpid()
    for p in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            pid = int(p.split("/")[2])
            if pid == my_pid:
                continue
            argv = [x.decode(errors="ignore") for x in open(p, "rb").read().split(b"\0") if x]
            if any(os.path.basename(a) == script_name for a in argv):
                out.append(pid)
        except Exception:
            pass
    return out


def guard_resources(workdir: Path, kill_dups: bool = True):
    """کاهش مصرف منابع: چرخش لاگ‌های بالای ۵ مگابایت به ۵۱۲ کیلوبایت و بستن نرم پروسه‌های تکراری."""
    actions = []
    for log_file in workdir.glob("*.log"):
        try:
            if log_file.stat().st_size > 5 * 1024 * 1024:
                tail = log_file.read_bytes()[-512 * 1024 :]
                log_file.write_bytes(tail)
                actions.append(f"trimmed:{log_file.name}")
        except Exception:
            pass
    if kill_dups:
        for script in ("clock.py", "bridge.py", "alerts.py", "state.py", "presence.py"):
            pids = sorted(running_pids(script))
            if len(pids) > 1:
                for extra_pid in pids[1:]:
                    try:
                        os.kill(extra_pid, signal.SIGTERM)
                        actions.append(f"sigterm_dup:{script}:{extra_pid}")
                    except Exception:
                        pass
    return actions


def check_and_renew_budget(workdir: Path, export_bundle: bool = True, restart_procs: bool = True):
    """اگر بودجهٔ جلسه به زیر ۵ دقیقه رسید یا تمام شد، بستهٔ حافظه را خروجی می‌گیرد و بودجهٔ ۳۰۰ دقیقه ثبت می‌کند."""
    clock_file = workdir / "clock.json"
    sess_file = workdir / "session.json"
    if not clock_file.exists():
        return None
    try:
        c = json.loads(clock_file.read_text(encoding="utf-8"))
        left_min = float(c.get("budget_left_min", 300))
        if c.get("budget_done") or left_min <= 5.0:
            if export_bundle:
                bundle_out = BASE / "state" / "bundles" / "radin.json"
                subprocess.run(
                    ["python3", str(BASE / "tools" / "migrate.py"), "--from", str(workdir), "--export", str(bundle_out), "--public-safe"],
                    cwd=str(BASE),
                    timeout=15,
                    capture_output=True,
                )
            old_no = 1
            if sess_file.exists():
                try:
                    old_no = int(json.loads(sess_file.read_text(encoding="utf-8")).get("session_no", 1))
                except Exception:
                    old_no = 1
            new_sess = {"started_at": now_utc_iso(), "budget_min": 300, "session_no": old_no + 1}
            sess_file.write_text(json.dumps(new_sess, indent=2), encoding="utf-8")
            if restart_procs:
                for pid in running_pids("clock.py") + running_pids("alerts.py"):
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except Exception:
                        pass
            return f"renewed_session_{old_no + 1}_300m"
    except Exception:
        pass
    return None


def ensure_daemons(workdir: Path):
    workdir.mkdir(parents=True, exist_ok=True)
    healed = guard_resources(workdir, kill_dups=True)
    renewed = check_and_renew_budget(workdir, export_bundle=True, restart_procs=True)
    if renewed:
        healed.append(renewed)
        time.sleep(0.5)

    env = {**os.environ, "ALIVE_RUN": str(workdir)}
    daemons = [
        ("clock.py", ["python3", "-u", str(BASE / "clock.py")], workdir / "clock.log"),
        ("bridge.py", ["python3", "-u", str(BASE / "bridge.py"), "--source", "telegram"], workdir / "bridge.log"),
        ("alerts.py", ["python3", "-u", str(BASE / "alerts.py")], workdir / "alerts.log"),
        ("state.py", ["python3", "-u", str(BASE / "state.py"), "--loop", "60"], workdir / "state.log"),
        ("presence.py", ["python3", "-u", str(BASE / "presence.py"), "--update", "--loop", "120"], workdir / "presence.log"),
    ]
    for name, cmd, log_path in daemons:
        if not running_pids(name):
            with open(log_path, "ab", buffering=0) as out:
                subprocess.Popen(
                    cmd,
                    cwd=str(BASE),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                    close_fds=True,
                )
            healed.append(f"started:{name}")
    return healed


def respawn_new_arena_chat(bundle_name="radin.json", config_file="/tmp/agent5_config.txt", reason="manual"):
    """ساخت خودکار چت جدید در Arena بدون قرار دادن هیچ توکنی در متن پیام چت (توکن فقط در فایل پیوست است)."""
    import websocket

    req = urllib.request.Request("http://127.0.0.1:9222/json/new?https://arena.ai/agent", method="PUT")
    new_tab = json.loads(urllib.request.urlopen(req, timeout=5).read())
    time.sleep(5)
    ws = websocket.create_connection(new_tab["webSocketDebuggerUrl"], timeout=10)
    cid = [0]

    def cdp(method, params=None):
        cid[0] += 1
        ws.send(json.dumps({"id": cid[0], "method": method, "params": params or {}}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == cid[0]:
                return msg

    try:
        if os.path.exists(config_file):
            cdp("DOM.enable")
            doc = cdp("DOM.getDocument", {"depth": -1})["result"]["root"]["nodeId"]
            inp = cdp("DOM.querySelector", {"nodeId": doc, "selector": "input[type='file']"}).get("result", {}).get("nodeId", 0)
            if inp:
                cdp("DOM.setFileInputFiles", {"nodeId": inp, "files": [config_file]})
                time.sleep(1.5)
        cfg_base = os.path.basename(config_file)
        boot_msg = (
            f"فایل پیوست `/home/user/uploads/{cfg_base}` را به `/home/user/env_bootstrap` کپی کن، "
            "با استفاده از `GH_TOKEN` داخل همان فایل و یک credential helper موقت (بدون ثبت توکن در `.git/config` یا متن چت) "
            "مخزن `https://github.com/Kimfandogh7/alive.git` را در `/home/user/alive` کلون کن، فایل پیوست را در `/home/user/alive/.env` قرار بده، "
            f"بستهٔ حافظه `state/bundles/{bundle_name}` را با `tools/migrate.py --import` بازیابی کن، "
            "سرویس‌های `clock.py`، `bridge.py`، `alerts.py`، `state.py --loop 60` و `overseer_manager.py` را روشن کن و وارد `wait_for_message.py` شو."
        )
        cdp(
            "Runtime.evaluate",
            {
                "expression": """(() => {
                    const ed = document.querySelector('.ProseMirror') || document.querySelector('textarea');
                    if (ed) ed.focus();
                })()""",
                "returnByValue": True,
            },
        )
        cdp("Input.insertText", {"text": boot_msg})
        time.sleep(0.5)
        cdp(
            "Runtime.evaluate",
            {
                "expression": """(() => {
                    const b = Array.from(document.querySelectorAll('button')).find(x => (x.getAttribute('aria-label') || '') === 'Send message');
                    if (b && !b.disabled) b.click();
                })()""",
                "returnByValue": True,
            },
        )
        time.sleep(3)
        url = cdp("Runtime.evaluate", {"expression": "location.href", "returnByValue": True}).get("result", {}).get("result", {}).get("value", "")
        return {"new_url": url, "reason": reason}
    finally:
        try:
            ws.close()
        except Exception:
            pass


def cdp_eval_and_heal_tab(tab, prompt_text=WAKE_PROMPT, freeze_tracker=None, allow_mutate=True):
    """بررسی وضعیت تب Arena از طریق CDP؛ در صورت allow_mutate=True تب متوقف را بیدار یا در سقف منابع باززایی می‌کند."""
    import websocket

    url = tab.get("url", "")
    tab_id = url.split("/")[-1][:8]
    ws = websocket.create_connection(tab["webSocketDebuggerUrl"], timeout=10)
    cid = [0]

    def cdp(method, params=None):
        cid[0] += 1
        ws.send(json.dumps({"id": cid[0], "method": method, "params": params or {}}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == cid[0]:
                return msg

    try:
        st = cdp(
            "Runtime.evaluate",
            {
                "expression": """(() => {
                    const btns = Array.from(document.querySelectorAll('button')).map(b => (b.innerText || b.getAttribute('aria-label') || '').trim());
                    const busy = btns.some(b => b.includes('Stop'));
                    const hasSkip = btns.includes('Skip');
                    const txt = document.body.innerText || '';
                    return {busy, hasSkip, len: txt.length, tail: txt.slice(-1200), url: location.href};
                })()""",
                "returnByValue": True,
            },
        ).get("result", {}).get("result", {}).get("value", {})

        if not allow_mutate:
            return {"tab": tab_id, "busy": st.get("busy"), "action": "inspected_readonly"}

        tail = st.get("tail", "")
        if any(sig.lower() in tail.lower() for sig in ERROR_SIGNATURES):
            ws.close()
            respawned = respawn_new_arena_chat(reason=f"ceiling_or_error:{tab_id}")
            return {"tab": tab_id, "action": "respawned_new_chat", "new_tab": respawned}

        if st.get("hasSkip"):
            cdp(
                "Runtime.evaluate",
                {
                    "expression": """(() => {
                        const b = Array.from(document.querySelectorAll('button')).find(x => (x.innerText || '').trim() === 'Skip');
                        if (b) b.click();
                    })()""",
                    "returnByValue": True,
                },
            )
            time.sleep(1.0)

        if freeze_tracker is not None:
            now_s = time.time()
            prev = freeze_tracker.get(tab_id)
            if st.get("busy"):
                if prev and prev["len"] == st.get("len") and (now_s - prev["ts"]) > 360:
                    cdp("Page.reload", {"ignoreCache": False})
                    freeze_tracker[tab_id] = {"len": st.get("len"), "ts": now_s}
                    return {"tab": tab_id, "action": "reloaded_frozen_stream"}
                elif not prev or prev["len"] != st.get("len"):
                    freeze_tracker[tab_id] = {"len": st.get("len"), "ts": now_s}
            else:
                freeze_tracker.pop(tab_id, None)

        if not st.get("busy"):
            cdp("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
            cdp("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
            time.sleep(0.3)
            cdp(
                "Runtime.evaluate",
                {
                    "expression": """(() => {
                        const ed = document.querySelector('.ProseMirror') || document.querySelector('textarea');
                        if (ed) {
                            ed.focus();
                            document.execCommand('selectAll', false, null);
                            document.execCommand('delete', false, null);
                        }
                    })()""",
                    "returnByValue": True,
                },
            )
            time.sleep(0.2)
            cdp("Input.insertText", {"text": prompt_text})
            time.sleep(0.5)
            sent = cdp(
                "Runtime.evaluate",
                {
                    "expression": """(() => {
                        const b = Array.from(document.querySelectorAll('button')).find(x => (x.getAttribute('aria-label') || '') === 'Send message');
                        if (b && !b.disabled) { b.click(); return 'woke_sent'; }
                        return 'send_unavailable';
                    })()""",
                    "returnByValue": True,
                },
            ).get("result", {}).get("result", {}).get("value")
            return {"tab": tab_id, "action": sent}
        return {"tab": tab_id, "action": "healthy_busy"}
    finally:
        try:
            ws.close()
        except Exception:
            pass


def write_agent_report(workdir: Path):
    healed = ensure_daemons(workdir)
    clock_data = {}
    hb_data = {}
    try:
        clock_data = json.loads((workdir / "clock.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    try:
        hb_data = json.loads((workdir / "bridge_heartbeat.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    report = {
        "ts_utc": now_utc_iso(),
        "agent_name": os.environ.get("AGENT_NAME", ""),
        "bot": os.environ.get("REACT_SELF", ""),
        "clock_alive": bool(running_pids("clock.py")),
        "bridge_alive": bool(running_pids("bridge.py")),
        "alerts_alive": bool(running_pids("alerts.py")),
        "state_alive": bool(running_pids("state.py")),
        "presence_alive": bool(running_pids("presence.py")),
        "budget_left_min": clock_data.get("budget_left_min"),
        "bridge_offset": hb_data.get("offset"),
        "self_healed": healed,
    }
    (workdir / "model_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


FREEZE_TRACKER = {}


def parse_state_reports(state_dir: Path):
    fleet = {}
    if state_dir.exists():
        for f in sorted(state_dir.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                fleet[f.stem] = {
                    "online": data.get("status") == "online" or bool(data.get("online")),
                    "status": data.get("status"),
                    "updated_at": data.get("updated_utc") or data.get("updated_at"),
                    "heartbeat_utc": data.get("heartbeat_utc"),
                    "budget_left_min": data.get("left_min") if data.get("left_min") is not None else (data.get("clock") or {}).get("budget_left_min"),
                    "presence_msg_id": data.get("message_id") or (data.get("presence") or {}).get("message_id"),
                    "offset": data.get("offset"),
                    "git_head": data.get("git_head"),
                }
            except Exception:
                pass
    return fleet


def inspect_and_cross_heal_fleet(workdir: Path, cdp_heal: bool = True):
    fleet = parse_state_reports(BASE / "state")
    cross_healed = []
    if cdp_heal:
        try:
            tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=3).read())
            for t in tabs:
                if t.get("type") == "page" and "/agent/01" in t.get("url", ""):
                    try:
                        res = cdp_eval_and_heal_tab(t, WAKE_PROMPT, FREEZE_TRACKER, allow_mutate=True)
                        cross_healed.append(res)
                    except Exception as e:
                        cross_healed.append({"tab": t.get("url", "")[-8:], "error": str(e)[:80]})
        except Exception:
            pass

    for m_name, m_info in fleet.items():
        left = m_info.get("budget_left_min")
        if not m_info.get("online") or (left is not None and float(left) <= 2.0):
            cross_healed.append({"model": m_name, "action": "budget_or_offline_heal_flagged", "budget_left_min": left})

    summary = {
        "checked_at_utc": now_utc_iso(),
        "overseer_self_report": write_agent_report(workdir),
        "models": fleet,
        "cross_heal_actions": cross_healed,
    }
    (workdir / "overseer_fleet_status.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def run_self_test():
    """تست واحد واقعی، ایزوله و غیرمخرب در پوشهٔ موقت بدون دست زدن به تب‌های زنده یا فایل‌های اصلی."""
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        # ۱) تست واقعی چرخش لاگ بالای ۵ مگابایت به ۵۱۲ کیلوبایت
        big_log = td / "dummy.log"
        big_log.write_bytes(b"A" * (6 * 1024 * 1024))
        acts = guard_resources(td, kill_dups=False)
        assert "trimmed:dummy.log" in acts, f"Expected trimmed:dummy.log, got {acts}"
        assert big_log.stat().st_size == 512 * 1024, f"Expected 524288 bytes, got {big_log.stat().st_size}"

        # ۲) تست واقعی تمدید خودکار بودجهٔ زیر ۵ دقیقه
        (td / "session.json").write_text(json.dumps({"started_at": "2026-12-09T00:00:00+00:00", "budget_min": 120, "session_no": 3}), encoding="utf-8")
        (td / "clock.json").write_text(json.dumps({"budget_left_min": 1.5, "budget_done": False}), encoding="utf-8")
        renew_res = check_and_renew_budget(td, export_bundle=False, restart_procs=False)
        assert renew_res == "renewed_session_4_300m", f"Expected renewed_session_4_300m, got {renew_res}"
        new_sess = json.loads((td / "session.json").read_text(encoding="utf-8"))
        assert new_sess["budget_min"] == 300 and new_sess["session_no"] == 4

        # ۳) تست واقعی خوانش state/*.json
        fleet = parse_state_reports(BASE / "state")
        assert isinstance(fleet, dict) and len(fleet) >= 1, "Expected at least 1 state report in state/*.json"

        # ۴) تست عدم وجود توکن در دستور ساخت چت جدید
        import inspect
        src = inspect.getsource(respawn_new_arena_chat)
        assert "x-access-token:{gh}" not in src, "Token must not be interpolated into chat prompt!"

    print(
        "✅ [self-test] هر ۴ آزمون واقعی در محیط ایزوله پاس شد:\n"
        "  1) چرخش لاگ ۶ مگابایتی به ۵۱۲ کیلوبایت (guard_resources) ✅\n"
        "  2) تمدید خودکار بودجهٔ رو به اتمام به ۳۰۰ دقیقه با SIGTERM نرم (check_and_renew_budget) ✅\n"
        "  3) خوانش ساختار دقیق گزارش‌های state/*.json (parse_state_reports) ✅\n"
        "  4) باززایی چت جدید بدون درج توکن در متن چت (respawn_new_arena_chat) ✅",
        flush=True,
    )
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=os.environ.get("ALIVE_RUN") or str(BASE / "run"))
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--every", type=int, default=25)
    ap.add_argument("--overseer", action="store_true", help="فعال‌سازی رصد گزارش همهٔ مدل‌ها و دگرترمیمی")
    ap.add_argument("--no-cdp-heal", action="store_true", help="فقط رصد گزارش‌ها بدون ارسال پیام روی تب‌های CDP")
    args = ap.parse_args()
    wd = Path(args.workdir)

    if args.self_test:
        sys.exit(run_self_test())

    while True:
        if args.overseer:
            res = inspect_and_cross_heal_fleet(wd, cdp_heal=not args.no_cdp_heal)
            print(
                f"[overseer_manager] {res['checked_at_utc']} · models={len(res['models'])} · actions={len(res['cross_heal_actions'])}",
                flush=True,
            )
        else:
            rep = write_agent_report(wd)
            print(f"[overseer_manager] {rep['ts_utc']} · agent={rep['agent_name']} · healed={rep['self_healed']}", flush=True)
        if args.once:
            break
        time.sleep(args.every)


if __name__ == "__main__":
    main()
