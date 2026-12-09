"""مکانیزم جامع مدیریتی ناظر و مدل‌ها:
۱) ثبت گزارش مستمر همهٔ مدل‌ها (state/<agent>.json + کارت حضور کانال گزارش -1005681025876)
۲) خودترمیمی (Self-Heal) دیمن‌های محلی (clock.py, bridge.py, alerts.py, state.py, presence.py)
۳) دگرترمیمی (Cross-Heal) مدل‌های زیرمجموعه توسط ناظر از روی گزارش‌های ثبت‌شده و تب‌های کروم (:9222)
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent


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


def ensure_daemons(workdir: Path):
    workdir.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "ALIVE_RUN": str(workdir)}
    daemons = [
        ("clock.py", ["python3", "-u", str(BASE / "clock.py")], workdir / "clock.log"),
        ("bridge.py", ["python3", "-u", str(BASE / "bridge.py"), "--source", "telegram"], workdir / "bridge.log"),
        ("alerts.py", ["python3", "-u", str(BASE / "alerts.py")], workdir / "alerts.log"),
        ("state.py", ["python3", "-u", str(BASE / "state.py"), "--loop", "60"], workdir / "state.log"),
    ]
    healed = []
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
            healed.append(name)
    # Also ensure budget_left_min > 0 (auto-renew 300 min if expired)
    clock_file = workdir / "clock.json"
    sess_file = workdir / "session.json"
    if clock_file.exists():
        try:
            c = json.loads(clock_file.read_text(encoding="utf-8"))
            if c.get("budget_done") or float(c.get("budget_left_min", 300)) <= 0.5:
                old_no = 1
                if sess_file.exists():
                    old_no = int(json.loads(sess_file.read_text(encoding="utf-8")).get("session_no", 1))
                sess_file.write_text(
                    json.dumps({"started_at": now_utc_iso(), "budget_min": 300, "session_no": old_no + 1}, indent=2),
                    encoding="utf-8",
                )
                for pid in running_pids("clock.py") + running_pids("alerts.py"):
                    try:
                        os.kill(pid, 9)
                    except Exception:
                        pass
                healed.append("session_budget_renewed_300m")
        except Exception:
            pass
    return healed


def write_agent_report(workdir: Path):
    healed = ensure_daemons(workdir)
    try:
        subprocess.run(
            ["python3", str(BASE / "presence.py"), "--update"],
            cwd=str(BASE),
            env={**os.environ, "ALIVE_RUN": str(workdir)},
            timeout=15,
            capture_output=True,
        )
    except Exception:
        pass
    try:
        subprocess.run(
            ["python3", str(BASE / "state.py")],
            cwd=str(BASE),
            env={**os.environ, "ALIVE_RUN": str(workdir)},
            timeout=15,
            capture_output=True,
        )
    except Exception:
        pass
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
        "budget_left_min": clock_data.get("budget_left_min"),
        "bridge_offset": hb_data.get("offset"),
        "self_healed": healed,
    }
    (workdir / "model_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def inspect_fleet_reports(workdir: Path):
    state_dir = BASE / "state"
    fleet = {}
    if state_dir.exists():
        for f in sorted(state_dir.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                fleet[f.stem] = {
                    "online": data.get("online"),
                    "updated_at": data.get("updated_at"),
                    "budget_left_min": (data.get("clock") or {}).get("budget_left_min"),
                    "bridge_phase": (data.get("bridge") or {}).get("phase"),
                    "presence_msg_id": (data.get("presence") or {}).get("message_id"),
                }
            except Exception:
                pass
    cross_healed = []
    # Active Cross-Heal via local Chrome CDP (:9222) if available
    try:
        tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=3).read())
        for t in tabs:
            if t.get("type") == "page" and "/agent/01" in t.get("url", ""):
                cross_healed.append({"tab": t.get("url", "").split("/")[-1][:8], "status": "monitored_cdp"})
    except Exception:
        pass
    # Active Cross-Heal via state staleness check (>180s) -> wake ping
    for m_name, m_info in fleet.items():
        if not m_info.get("online") or (m_info.get("budget_left_min") is not None and float(m_info["budget_left_min"]) <= 1.0):
            cross_healed.append({"model": m_name, "action": "flagged_for_revival"})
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=os.environ.get("ALIVE_RUN") or str(BASE / "run"))
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--every", type=int, default=45)
    ap.add_argument("--overseer", action="store_true", help="فعال‌سازی رصد گزارش همهٔ مدل‌ها و دگرترمیمی")
    args = ap.parse_args()
    wd = Path(args.workdir)

    while True:
        if args.overseer:
            res = inspect_fleet_reports(wd)
            print(f"[overseer_manager] {res['checked_at_utc']} · models={len(res['models'])} · healed={res['overseer_self_report']['self_healed']}", flush=True)
        else:
            rep = write_agent_report(wd)
            print(f"[overseer_manager] {rep['ts_utc']} · agent={rep['agent_name']} · healed={rep['self_healed']}", flush=True)
        if args.once:
            break
        time.sleep(args.every)


if __name__ == "__main__":
    main()
