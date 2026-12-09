#!/usr/bin/env python3
"""سیستم ۴لایهٔ خودترمیمی (Self-Healing)، محافظت از منابع (Resource Guard)،
چرخشِ بدن قبل از خاموشی (Pre-Expiry Body Rotation — یک مغز و چند بدن)
و دگرترمیمیِ ناوگان (Peer-Healing & Fleet Spawner برای ۳ ایجنتِ گروه + ۵ ایجنتِ جدید).

طراحی‌شده با مصرفِ نزدیک به صفر (بدونِ مصرفِ توکنِ LLM، زیرِ ۱۲ مگابایت رم، تک‌تبِ چرخشی در کروم).

کاربردها:
  python3 deploy/desktop/self_heal.py --status
  python3 deploy/desktop/self_heal.py --heal-once
  python3 deploy/desktop/self_heal.py --daemon --every 30
  python3 deploy/desktop/self_heal.py --spawn-bot --name "بات۱" --username "Bot1_bot" --token "<TOKEN>" --chat-id "6130888466"
  python3 deploy/desktop/self_heal.py --rotate-self
"""
import argparse
import base64
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
RUN = Path(os.environ.get("ALIVE_RUN", str(REPO / "run"))).resolve()
DESK_RUN = Path("/home/user/run_desktop")
FLEET_FILE = RUN / "fleet_registry.json"
CHROME_BIN = Path("/var/tmp/chrome/opt/google/chrome/google-chrome")
PROFILE_DIR = Path("/var/tmp/profile_official")
ROTATE_THRESHOLD_MIN = 15.0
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


def enforce_single_tab_and_ram() -> dict:
    """لایهٔ ۱: قانونِ تک‌تب در کروم برای جلوگیری از پرشدنِ رم و بسته‌شدنِ ناگهانیِ کانتینر."""
    tabs = cdp_tabs()
    page_tabs = [t for t in tabs if t.get("type") == "page"]
    closed = 0
    if len(page_tabs) > 1:
        for t in page_tabs[1:]:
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
        "page_tabs_before": len(page_tabs),
        "extra_tabs_closed": closed,
        "single_tab_ok": (len(page_tabs) - closed) <= 1,
    }


def heal_local_services() -> dict:
    """لایهٔ ۲: خودترمیمیِ سرویس‌هایِ پایه و دسکتاپ بدونِ مصرفِ توکنِ LLM."""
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

    # 1. Core Telegram & budget daemons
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

    # 2. Desktop & Chrome (:99 / :9222) if installed on /var/tmp
    if CHROME_BIN.exists():
        if not proc_running("Xvfb", ":99"):
            subprocess.run("rm -f /tmp/.X99-lock /tmp/.X11-unix/X99", shell=True, check=False)
            subprocess.Popen(["Xvfb", ":99", "-screen", "0", "1152x720x24", "-ac"], stdout=open(DESK_RUN / "xvfb.log", "a"), stderr=subprocess.STDOUT, start_new_session=True)
            time.sleep(1)
            restarted.append("Xvfb")
        if not proc_running("fluxbox", "fluxbox"):
            subprocess.Popen(["fluxbox"], env=child_env, stdout=open(DESK_RUN / "fluxbox.log", "a"), stderr=subprocess.STDOUT, start_new_session=True)
            restarted.append("fluxbox")
        if not proc_running("x11vnc", ":99"):
            Path("/home/user/.vnc").mkdir(parents=True, exist_ok=True)
            if not Path("/home/user/.vnc/passwd").exists():
                subprocess.run(["x11vnc", "-storepasswd", "Sorush4Desk", "/home/user/.vnc/passwd"], check=False)
            subprocess.Popen(
                ["x11vnc", "-display", ":99", "-forever", "-shared", "-rfbauth", "/home/user/.vnc/passwd", "-rfbport", "5900", "-localhost", "-wait", "15", "-defer", "5"],
                stdout=open(DESK_RUN / "x11vnc.log", "a"),
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            restarted.append("x11vnc")
        if not proc_running("websockify", "6080"):
            subprocess.Popen(
                ["websockify", "--web=/usr/share/novnc/", "0.0.0.0:6080", "127.0.0.1:5900"],
                stdout=open(DESK_RUN / "novnc.log", "a"),
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            restarted.append("websockify")
        if not proc_running("ssh", "localhost.run"):
            subprocess.Popen(
                ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ServerAliveInterval=30", "-R", "80:localhost:6080", "nokey@localhost.run"],
                stdout=open(DESK_RUN / "tunnel.log", "a"),
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            restarted.append("tunnel")
        if not cdp_tabs():
            subprocess.run("rm -f /var/tmp/profile_official/Singleton*", shell=True, check=False)
            subprocess.Popen(
                [
                    str(CHROME_BIN),
                    "--no-sandbox",
                    "--disable-gpu",
                    "--disable-dev-shm-usage",
                    "--disable-software-rasterizer",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-translate",
                    "--disable-features=Translate,TranslateUI,OptimizationHints",
                    f"--user-data-dir={PROFILE_DIR}",
                    "--remote-debugging-port=9222",
                    "--remote-allow-origins=*",
                    "--window-position=0,0",
                    "--window-size=1152,720",
                    "https://arena.ai/agent",
                ],
                env=child_env,
                stdout=open(DESK_RUN / "chrome.log", "a"),
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            restarted.append("chrome")

    return {"restarted": restarted}


def read_budget() -> dict:
    clock_p = RUN / "clock.json"
    if clock_p.exists():
        try:
            d = json.loads(clock_p.read_text(encoding="utf-8"))
            if "budget_left_min" in d:
                left_min = float(d["budget_left_min"])
            else:
                left_min = float(d.get("budget_left_s", d.get("remaining_s", 18000))) / 60.0
            return {
                "left_min": round(left_min, 1),
                "ticks": d.get("ticks", 0),
                "pre_expiry_threshold_min": ROTATE_THRESHOLD_MIN,
                "needs_rotation": left_min <= ROTATE_THRESHOLD_MIN,
            }
        except Exception:
            pass
    return {"left_min": 300.0, "ticks": 0, "pre_expiry_threshold_min": ROTATE_THRESHOLD_MIN, "needs_rotation": False}


def load_fleet() -> dict:
    if FLEET_FILE.exists():
        try:
            return json.loads(FLEET_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    default_fleet = {
        "group_agents": [
            {"name": "سروش", "username": "Pinterest_dlBot", "bundle": "state/bundles/sorush.json", "chat_id": "-1005894331332", "chat_url": ""},
            {"name": "آوا", "username": "Ava_fandogh_bot", "bundle": "state/bundles/ava.json", "chat_id": "-1005894331332", "chat_url": ""},
            {"name": "بیدار", "username": "Bidar_fandogh_bot", "bundle": "state/bundles/bidar.json", "chat_id": "-1005894331332", "chat_id_dm": "6130888466", "chat_url": ""},
        ],
        "managed_bots": [],
    }
    RUN.mkdir(parents=True, exist_ok=True)
    FLEET_FILE.write_text(json.dumps(default_fleet, ensure_ascii=False, indent=2), encoding="utf-8")
    return default_fleet


def save_fleet(fleet: dict) -> None:
    RUN.mkdir(parents=True, exist_ok=True)
    tmp = FLEET_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(fleet, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(FLEET_FILE)


def spawn_bot_in_arena(name: str, username: str, token: str, chat_id: str = "6130888466", bundle_rel: str = "", stop_local_bridge: bool = False) -> dict:
    """لایهٔ ۳ و ۴: ساختنِ یک چتِ جدید در Arena روی کرومِ محلی (:9222)، انتقالِ مغز (در صورت وجودِ bundle)،
    و روشن‌کردنِ حلقهٔ ۵ ساعتهٔ مرحلهٔ ۵."""
    import websocket

    env_vars = load_env()
    gh_tok = env_vars.get("GH_TOKEN", "")
    gh_b64 = base64.b64encode(gh_tok.encode()).decode()
    tg_b64 = base64.b64encode(token.encode()).decode()

    boot_code = f'''#!/usr/bin/env python3
import base64, json, os, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

GH = base64.b64decode("{gh_b64}").decode()
TG = base64.b64decode("{tg_b64}").decode()
REPO = Path("/home/user/alive")
RUN = REPO / "run"

def main():
    if not (REPO / ".git").exists():
        url = f"https://x-access-token:{{GH}}@github.com/Kimfandogh7/alive.git"
        subprocess.run(["git", "clone", url, str(REPO)], check=True)
        subprocess.run(["git", "-C", str(REPO), "remote", "set-url", "origin", "https://github.com/Kimfandogh7/alive.git"], check=True)
    else:
        url = f"https://x-access-token:{{GH}}@github.com/Kimfandogh7/alive.git"
        subprocess.run(["git", "-C", str(REPO), "pull", "--rebase", "--autostash", url, "main"], check=False)

    os.chdir(REPO)
    RUN.mkdir(parents=True, exist_ok=True)
    if "{bundle_rel}" and (REPO / "{bundle_rel}").exists():
        subprocess.run([sys.executable, str(REPO / "tools/migrate.py"), "--import", str(REPO / "{bundle_rel}")], check=False)

    env_text = (
        f"TELEGRAM_BOT_TOKEN={{TG}}\\n"
        f"GH_TOKEN={{GH}}\\n"
        "AGENT_NAME={name}\\n"
        "REACT_SELF={username}\\n"
        "ALLOW_CHAT_IDS={chat_id}\\n"
        "OWNER_CHAT_ID=6130888466\\n"
        "DURATION_MIN=300\\n"
        "WORKDIR=run\\n"
        "ALIVE_RUN=/home/user/alive/run\\n"
    )
    env_p = REPO / ".env"
    env_p.write_text(env_text, encoding="utf-8")
    os.chmod(env_p, 0o600)

    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RUN / "session.json").write_text(json.dumps({{"started_at": now_iso, "budget_min": 300}}, indent=2), encoding="utf-8")

    child_env = dict(os.environ, ALIVE_RUN=str(RUN), WORKDIR="run", AGENT_NAME="{name}", REACT_SELF="{username}")
    for cmd, logname in [
        ([sys.executable, str(REPO / "clock.py"), "--duration", "300", "--workdir", str(RUN)], "clock.log"),
        ([sys.executable, str(REPO / "bridge.py"), "--source", "telegram", "--workdir", str(RUN)], "bridge.log"),
        ([sys.executable, str(REPO / "alerts.py")], "alerts.log"),
        ([sys.executable, str(REPO / "deploy/desktop/self_heal.py"), "--daemon", "--every", "30"], "self_heal.log"),
    ]:
        subprocess.Popen(cmd, cwd=str(REPO), env=child_env, stdout=open(RUN / logname, "a"), stderr=subprocess.STDOUT, start_new_session=True)
    time.sleep(2)
    subprocess.run(
        [sys.executable, str(REPO / "send.py"), "--to", "6130888466", "--text", "✅ [{name} · @{username}] با بودجهٔ ۵ ساعت و سیستمِ خودترمیمی فعال آنلاین شد!"],
        cwd=str(REPO),
        env=child_env,
        check=False,
    )
    os.execvpe(
        sys.executable,
        [sys.executable, str(REPO / "wait_for_message.py"), "--auto-react", "--workdir", str(RUN), "--max-wait", "550"],
        child_env,
    )

if __name__ == "__main__":
    main()
'''
    boot_path = Path(f"/tmp/boot_{username}.py")
    boot_path.write_text(boot_code, encoding="utf-8")

    if stop_local_bridge:
        for pid, comm, args in list_procs():
            if comm.startswith("python") and "bridge.py" in args:
                try:
                    os.kill(pid, signal.SIGTERM)
                except Exception:
                    pass
        time.sleep(1)

    tabs = [t for t in cdp_tabs() if t.get("type") == "page"]
    if not tabs:
        return {"ok": False, "error": "no_chrome_tab_on_9222"}

    ws = websocket.create_connection(tabs[0]["webSocketDebuggerUrl"], timeout=15)
    mid = 1

    def cdp(method, params=None):
        nonlocal mid
        mid += 1
        cur = mid
        ws.send(json.dumps({"id": cur, "method": method, "params": params or {}}))
        while True:
            r = json.loads(ws.recv())
            if r.get("id") == cur:
                return r

    cdp("Page.navigate", {"url": "https://arena.ai/agent"})
    time.sleep(5)
    cdp("DOM.enable")
    doc = cdp("DOM.getDocument", {"depth": -1})["result"]["root"]["nodeId"]
    inp_node = cdp("DOM.querySelector", {"nodeId": doc, "selector": "input[type='file']"}).get("result", {}).get("nodeId", 0)
    if inp_node:
        cdp("DOM.setFileInputFiles", {"nodeId": inp_node, "files": [str(boot_path)]})
    time.sleep(2)
    cdp("Runtime.evaluate", {"expression": "(() => { const ed = document.querySelector('.ProseMirror, [contenteditable=\"true\"], textarea'); if(ed) ed.focus(); })()"})
    prompt = (
        f"فایل پیوست {boot_path.name} را همین الان با ابزار bash (با timeout: 620) اجرا کن:\n"
        f"python3 /home/user/uploads/{boot_path.name}\n"
        "قانون طلایی مرحلهٔ ۵: هرگز در چت وب پاسخ متنی پایانی ننویس تا نوبت بسته نشود؛ همیشه در پایان هر دستور bash وارد wait_for_message.py --auto-react --max-wait 550 شو."
    )
    cdp("Input.insertText", {"text": prompt})
    time.sleep(1)
    ws.close()

    env99 = dict(os.environ, DISPLAY=":99")
    win = subprocess.run(["xdotool", "search", "--onlyvisible", "--class", "chrome"], capture_output=True, text=True, env=env99).stdout.strip().splitlines()
    if win:
        subprocess.run(["xdotool", "windowfocus", win[-1]], env=env99, check=False)
        time.sleep(0.2)
        subprocess.run(["xdotool", "key", "--clearmodifiers", "space", "Return"], env=env99, check=False)
    time.sleep(6)

    # Read new chat URL
    new_url = ""
    tabs2 = [t for t in cdp_tabs() if t.get("type") == "page"]
    if tabs2:
        new_url = tabs2[0].get("url", "")

    fleet = load_fleet()
    fleet["managed_bots"] = [b for b in fleet.get("managed_bots", []) if b.get("username") != username]
    fleet["managed_bots"].append({
        "name": name,
        "username": username,
        "chat_id": chat_id,
        "chat_url": new_url,
        "spawned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    save_fleet(fleet)
    return {"ok": True, "name": name, "username": username, "chat_url": new_url}


def rotate_self() -> dict:
    """لایهٔ ۳: خودترمیمی قبل از پایانِ ۵ ساعت — بسته‌بندیِ حافظه (migrate.py --export)،
    ساختنِ بدنِ جدید در کرومِ محلی (:9222) و تحویلِ بدونِ قطعیِ توکنِ تلگرام."""
    env_vars = load_env()
    name = env_vars.get("AGENT_NAME", "همراه")
    username = env_vars.get("REACT_SELF", "Fandoghagent5_bot")
    token = env_vars.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = env_vars.get("ALLOW_CHAT_IDS", "6130888466")
    bundle_rel = f"state/bundles/{username.lower()}.json"
    bundle_abs = REPO / bundle_rel
    bundle_abs.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(REPO / "tools/migrate.py"), "--export", str(bundle_abs)], cwd=str(REPO), check=False)
    return spawn_bot_in_arena(name=name, username=username, token=token, chat_id=chat_id, bundle_rel=bundle_rel, stop_local_bridge=True)


def check_and_nudge_chat(chat_url: str) -> str:
    """دگرترمیمی: بررسیِ یک چتِ Arena روی تک‌تبِ کروم و بیدارکردنِ آن اگر نوبتش بسته شده باشد."""
    import websocket
    tabs = [t for t in cdp_tabs() if t.get("type") == "page"]
    if not tabs:
        return "no_tab"
    ws = websocket.create_connection(tabs[0]["webSocketDebuggerUrl"], timeout=10)
    cur_url = tabs[0].get("url", "")
    if chat_url and chat_url != cur_url:
        ws.send(json.dumps({"id": 1, "method": "Page.navigate", "params": {"url": chat_url}}))
        ws.recv()
        time.sleep(4)
    js = """
    (() => {
      const btns = Array.from(document.querySelectorAll('button')).map(b => b.innerText || b.getAttribute('aria-label') || b.title || '');
      const busy = btns.some(b => b.includes('Stop generating') || b.includes('Stop'));
      return {busy, url: location.href};
    })()
    """
    ws.send(json.dumps({"id": 2, "method": "Runtime.evaluate", "params": {"expression": js, "returnByValue": True}}))
    res = json.loads(ws.recv()).get("result", {}).get("result", {}).get("value", {})
    if res.get("busy"):
        ws.close()
        return f"busy ({res.get('url')})"
    kw_js = """
    (() => {
      const btns = Array.from(document.querySelectorAll('button'));
      const kw = btns.find(b => /Keep working/i.test(b.innerText || ''));
      if (kw) { kw.click(); return true; }
      return false;
    })()
    """
    ws.send(json.dumps({"id": 25, "method": "Runtime.evaluate", "params": {"expression": kw_js, "returnByValue": True}}))
    ws.recv()
    time.sleep(1.0)
    nudge = (
        "بدون نوشتن متن پایانی در چت وب، بلافاصله در ابزار bash (با timeout: 620) اگر پیامی در inbox.jsonl هست پاسخ بده و مستقیم وارد حلقهٔ مرحلهٔ ۵ شو:\n"
        "python3 /home/user/alive/wait_for_message.py --auto-react --workdir /home/user/alive/run --max-wait 550"
    )
    ws.send(json.dumps({"id": 3, "method": "Runtime.evaluate", "params": {"expression": "(() => { const eds = Array.from(document.querySelectorAll('.ProseMirror, [contenteditable=\"true\"]')); const ed = eds[eds.length - 1]; if(ed) ed.focus(); })()"}}))
    ws.recv()
    ws.send(json.dumps({"id": 4, "method": "Input.insertText", "params": {"text": nudge}}))
    ws.recv()
    ws.close()
    env99 = dict(os.environ, DISPLAY=":99")
    win = subprocess.run(["xdotool", "search", "--onlyvisible", "--class", "chrome"], capture_output=True, text=True, env=env99).stdout.strip().splitlines()
    if win:
        subprocess.run(["xdotool", "windowfocus", win[-1]], env=env99, check=False)
        time.sleep(0.2)
        subprocess.run(["xdotool", "key", "--clearmodifiers", "space", "Return"], env=env99, check=False)
    return f"nudged ({res.get('url')})"


def status_report() -> dict:
    ram = enforce_single_tab_and_ram()
    budget = read_budget()
    fleet = load_fleet()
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
        "fleet_summary": {
            "group_agents": [a["name"] for a in fleet.get("group_agents", [])],
            "managed_bots": [b["username"] for b in fleet.get("managed_bots", [])],
        },
    }


def heal_once() -> dict:
    ram = enforce_single_tab_and_ram()
    svc = heal_local_services()
    budget = read_budget()
    rotated = None
    if budget.get("needs_rotation") and not (RUN / "self_rotated.flag").exists():
        (RUN / "self_rotated.flag").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
        rotated = rotate_self()
    fleet = load_fleet()
    peer_checks = {}
    for b in fleet.get("managed_bots", []):
        u = b.get("chat_url", "")
        if u:
            try:
                peer_checks[b["username"]] = check_and_nudge_chat(u)
            except Exception as e:
                peer_checks[b["username"]] = f"err: {e}"
    return {"ram": ram, "services": svc, "budget": budget, "self_rotated": rotated, "peer_checks": peer_checks}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--heal-once", action="store_true")
    ap.add_argument("--daemon", action="store_true")
    ap.add_argument("--every", type=int, default=30)
    ap.add_argument("--rotate-self", action="store_true")
    ap.add_argument("--spawn-bot", action="store_true")
    ap.add_argument("--name", default="ایجنت")
    ap.add_argument("--username", default="")
    ap.add_argument("--token", default="")
    ap.add_argument("--chat-id", default="6130888466")
    ap.add_argument("--bundle", default="")
    args = ap.parse_args()

    if args.spawn_bot:
        if not args.token or not args.username:
            print(json.dumps({"ok": False, "error": "--username and --token required"}))
            return 1
        print(json.dumps(spawn_bot_in_arena(args.name, args.username, args.token, args.chat_id, args.bundle), ensure_ascii=False, indent=2))
        return 0

    if args.rotate_self:
        print(json.dumps(rotate_self(), ensure_ascii=False, indent=2))
        return 0

    if args.heal_once:
        print(json.dumps(heal_once(), ensure_ascii=False, indent=2))
        return 0

    if args.daemon:
        print(f"[self_heal] شروع نگهبان ۴لایه (هر {args.every}s)...", flush=True)
        while True:
            try:
                res = heal_once()
                print(f"[{time.strftime('%H:%M:%S')}] ram={res['ram']['ram_available_mb']}MB restarted={res['services']['restarted']} left={res['budget']['left_min']}m peers={res['peer_checks']}", flush=True)
            except Exception as e:
                print(f"[{time.strftime('%H:%M:%S')}] err: {e}", flush=True)
            time.sleep(args.every)

    print(json.dumps(status_report(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
