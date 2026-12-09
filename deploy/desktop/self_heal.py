#!/usr/bin/env python3
"""نگهبانِ سلامتِ سرویس‌هایِ محلی و بهینه‌سازیِ مصرفِ منابع (RAM / تک‌تبِ کروم)
در چارچوبِ بودجهٔ مشخصِ ۵ ساعته (۳۰۰ دقیقه) با توقفِ قطعی پس از پایانِ بودجه.

کاربردها:
  python3 deploy/desktop/self_heal.py --status
  python3 deploy/desktop/self_heal.py --heal-once
  python3 deploy/desktop/self_heal.py --daemon --every 30
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
RUN = Path(os.environ.get("ALIVE_RUN", str(REPO / "run"))).resolve()
DESK_RUN = Path("/home/user/run_desktop")
CHROME_BIN = Path("/var/tmp/chrome/opt/google/chrome/google-chrome")
PROFILE_DIR = Path("/var/tmp/profile_official")
MIN_FREE_RAM_MB = 380


def load_env() -> dict:
    env = {}
    env_p = REPO / ".env"
    if env_p.exists():
        for line in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("\"' ")
    return env


def mem_available_mb() -> int:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except Exception:
        pass
    return 1024


def list_procs() -> list[tuple[int, str, str]]:
    out = subprocess.run(["ps", "-eo", "pid,comm,args"], capture_output=True, text=True).stdout
    res = []
    my_pid = os.getpid()
    for line in out.splitlines()[1:]:
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit():
            pid = int(parts[0])
            if pid != my_pid:
                res.append((pid, parts[1], parts[2]))
    return res


def proc_running(comm_prefix: str, arg_substr: str) -> bool:
    for _, comm, args in list_procs():
        if comm.startswith(comm_prefix) and arg_substr in args:
            return True
    return False


def cdp_tabs() -> list[dict]:
    try:
        raw = urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=3).read()
        return json.loads(raw)
    except Exception:
        return []


def read_budget() -> dict:
    clock_p = RUN / "clock.json"
    if clock_p.exists():
        try:
            d = json.loads(clock_p.read_text(encoding="utf-8"))
            left_min = float(d.get("budget_left_min", 300.0))
            done = bool(d.get("budget_done", False)) or left_min <= 0.0
            return {
                "left_min": round(max(0.0, left_min), 1),
                "ticks": d.get("ticks", 0),
                "budget_done": done,
            }
        except Exception:
            pass
    return {"left_min": 300.0, "ticks": 0, "budget_done": False}


def enforce_ram_hygiene() -> dict:
    """بستنِ تب‌هایِ اضافیِ کروم و پاک‌سازیِ کشِ موقت برای جلوگیری از پرشدنِ رم."""
    tabs = cdp_tabs()
    page_tabs = [t for t in tabs if t.get("type") == "page"]
    closed = 0
    if len(page_tabs) > 2:
        for t in page_tabs[:-2]:
            tid = t.get("id")
            if tid:
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:9222/json/close/{tid}", timeout=2).read()
                    closed += 1
                except Exception:
                    pass
    ram_mb = mem_available_mb()
    if ram_mb < MIN_FREE_RAM_MB:
        subprocess.run("rm -rf /tmp/chrome_crash* /var/tmp/profile_official/Default/Cache/* 2>/dev/null", shell=True, check=False)
    return {
        "ram_available_mb": ram_mb,
        "page_tabs_count": len(page_tabs) - closed,
        "extra_tabs_closed": closed,
    }


def heal_local_services() -> dict:
    """بررسی و راه‌اندازیِ مجددِ سرویس‌هایِ محلیِ کرش‌کرده تا پیش از پایانِ بودجهٔ ۵ ساعته."""
    budget = read_budget()
    if budget.get("budget_done"):
        return {"restarted": [], "note": "budget_finished_hard_stop"}

    RUN.mkdir(parents=True, exist_ok=True)
    DESK_RUN.mkdir(parents=True, exist_ok=True)
    env_vars = load_env()
    child_env = dict(
        os.environ,
        ALIVE_RUN=str(RUN),
        WORKDIR="run",
        AGENT_NAME=env_vars.get("AGENT_NAME", "همراه"),
        REACT_SELF=env_vars.get("REACT_SELF", ""),
        DISPLAY=":99",
    )
    restarted = []

    for name, cmd, match in [
        ("clock", [sys.executable, str(REPO / "clock.py"), "--duration", env_vars.get("DURATION_MIN", "300"), "--workdir", str(RUN)], "clock.py"),
        ("bridge", [sys.executable, str(REPO / "bridge.py"), "--source", "telegram", "--workdir", str(RUN)], "bridge.py"),
        ("alerts", [sys.executable, str(REPO / "alerts.py")], "alerts.py"),
    ]:
        if not proc_running("python", match):
            subprocess.Popen(
                cmd,
                cwd=str(REPO),
                env=child_env,
                stdout=open(RUN / f"{name}.log", "a"),
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            restarted.append(name)

    return {"restarted": restarted}


def status_report() -> dict:
    ram = enforce_ram_hygiene()
    budget = read_budget()
    services = {
        "bridge": proc_running("python", "bridge.py"),
        "clock": proc_running("python", "clock.py"),
        "alerts": proc_running("python", "alerts.py"),
        "xvfb": proc_running("Xvfb", ":99"),
        "x11vnc": proc_running("x11vnc", ":99"),
        "novnc": proc_running("websockify", "6080"),
        "chrome_cdp": len(cdp_tabs()) > 0,
        "self_heal_daemon": proc_running("python", "self_heal.py --daemon"),
    }
    return {
        "ok": True,
        "resource_guard": ram,
        "services": services,
        "budget": budget,
    }


def heal_once() -> dict:
    ram = enforce_ram_hygiene()
    svc = heal_local_services()
    budget = read_budget()
    return {"ram": ram, "services": svc, "budget": budget}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--heal-once", action="store_true")
    ap.add_argument("--daemon", action="store_true")
    ap.add_argument("--every", type=int, default=30)
    args = ap.parse_args()

    if args.heal_once:
        print(json.dumps(heal_once(), ensure_ascii=False, indent=2))
        return 0

    if args.daemon:
        print(f"[self_heal] شروع پایش سلامت سرویس‌های محلی و رم (هر {args.every}s، سقف ۵ ساعت)...", flush=True)
        while True:
            res = heal_once()
            if res["budget"].get("budget_done"):
                print("[self_heal] بودجهٔ ۵ ساعته به پایان رسید؛ توقف کامل.", flush=True)
                return 0
            print(f"[{time.strftime('%H:%M:%S')}] ram={res['ram']['ram_available_mb']}MB restarted={res['services']['restarted']} left={res['budget']['left_min']}m", flush=True)
            time.sleep(args.every)

    print(json.dumps(status_report(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
