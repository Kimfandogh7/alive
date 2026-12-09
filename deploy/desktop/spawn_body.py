#!/usr/bin/env python3
"""spawn_body.py — ساخت تبِ جدید ارنا روی CDP (:9222) و راه‌اندازی یک‌ضربِ بدن از بستهٔ انتقال.

برای سرعت‌بخشیدن به انتقال بدن‌ها روی دسکتاپ:
  - به‌جای ctrl+l (که omnibox کروم ۱۵۳ را قفل می‌کند)، مستقیم از Target.createTarget روی CDP استفاده می‌کند.
  - پرامپتِ دقیق انتقال (`migrate.py --import <bundle> --apply`) را آماده و با Input.insertText ارسال می‌کند.
  - آدرس چت ساخته‌شده را در `overseer_tabs.json` ثبت می‌کند تا `overseer_watch.py` آن تب را بپاید.
  - اگر دیوار لاگین/کپچا دیده شود، دست نمی‌زند و متوقف می‌شود تا انسان تصمیم بگیرد.

مثال:
  python3 deploy/desktop/spawn_body.py --agent پاسبان --bundle state/bundles/pasban.json --dry-run
  python3 deploy/desktop/spawn_body.py --agent پاسبان --bundle state/bundles/pasban.json --send
"""

import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "deploy" / "desktop"))

CDP = os.environ.get("CDP_URL", "http://127.0.0.1:9222")
RUN = Path(os.environ.get("DESKTOP_RUN", "/home/user/run_desktop"))
TABS_FILE = RUN / "overseer_tabs.json"
REPO_URL = "https://github.com/Kimfandogh7/alive.git"


def build_bootstrap_prompt(agent_name, bundle_rel, env_note=""):
    return (
        f"سلام {agent_name} — انتقالِ بدن در تبِ جدیدِ پروژهٔ بقا.\n"
        f"۱) ابتدا ریپو را کلون کن و ساختار را آماده کن:\n"
        f"   git clone {REPO_URL} /home/user/alive && cd /home/user/alive\n"
        f"۲) بستهٔ انتقالت را اعمال کن:\n"
        f"   python3 tools/migrate.py --to run --import {bundle_rel} --apply\n"
        f"۳) پیش از بالاآوردنِ `bridge.py` حتماً مطمئن شو پلِ قبلیِ همین توکن متوقف شده (تا `409 Conflict` نگیری)،"
        f" توکن‌ها را فقط در `.env` (`chmod 600`) بگذار، سپس سرویس‌ها را بالا بیاور (`clock.py` بدون تغییرِ `budget_min` قبلی یا طبق دستور جدید، `bridge.py`، `alerts.py`، `dashboard.py`، `presence.py --update` روی کارت قبلی بدون ساخت کارتِ تکراری، `state.py --loop 60`، `warden.py`).\n"
        f"۴) `python3 acceptance.py` را چک کن، زنده بودنت را در گروه (`All → {agent_name}`) خبر بده و وارد `wait_for_message.py --max-wait 550 --poll 0.25` شو."
        + (f"\nنکته: {env_note}" if env_note else "")
    )


def register_tab(agent_name, url, bundle_rel):
    RUN.mkdir(parents=True, exist_ok=True)
    data = {}
    if TABS_FILE.exists():
        try:
            data = json.loads(TABS_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data[agent_name] = {
        "url": url,
        "bundle": bundle_rel,
        "registered_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    TABS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return TABS_FILE


def create_arena_tab(target_url="https://arena.ai/agent"):
    """ایجاد تب تازه مستقیم با CDP بدون بازکردن نوار آدرس کروم."""
    import agent_chat
    # برای Target.createTarget به webSocketDebuggerUrl سطح مرورگر یا صفحه نیاز داریم
    ver = json.loads(urllib.request.urlopen(f"{CDP}/json/version", timeout=5).read())
    ws_browser = ver.get("webSocketDebuggerUrl")
    if not ws_browser:
        # fallback: استفاده از متد HTTP /json/new
        req = urllib.request.Request(f"{CDP}/json/new?{target_url}", method="PUT")
        tab = json.loads(urllib.request.urlopen(req, timeout=8).read())
        return tab["webSocketDebuggerUrl"], tab.get("url", target_url)
    c = agent_chat.C(ws_browser)
    res = c.call("Target.createTarget", url=target_url)
    c.ws.close()
    tid = res.get("targetId")
    for _ in range(15):
        for t in agent_chat.tabs():
            if t.get("id") == tid and t.get("webSocketDebuggerUrl"):
                return t["webSocketDebuggerUrl"], t.get("url", target_url)
        time.sleep(0.5)
    raise SystemExit(f"تب ساخته شد ({tid}) ولی ws آماده نشد")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", required=True, help="نام ایجنت (مثلاً پاسبان، آوا، بیدار)")
    ap.add_argument("--bundle", required=True, help="مسیر نسبی بسته در ریپو (مثلاً state/bundles/pasban.json)")
    ap.add_argument("--exact", default=None, help="اگر تب از قبل باز است، بخشی از URL تب")
    ap.add_argument("--note", default="", help="یادداشت تکمیلی انتهای پرامپت")
    ap.add_argument("--wait-ready", type=float, default=20.0, help="حداکثر انتظار برای آماده شدن کادر ورودی")
    ap.add_argument("--send", action="store_true", help="پس از insertText کلید Enter هم بزند")
    ap.add_argument("--dry-run", action="store_true", help="فقط چاپ پرامپت بدون اتصال به CDP")
    a = ap.parse_args()

    prompt = build_bootstrap_prompt(a.agent, a.bundle, a.note)
    if a.dry_run:
        print("=== پرامپت آماده انتقال ===")
        print(prompt)
        return 0

    import agent_chat
    if a.exact:
        ws, url = agent_chat.pick("arena.ai", a.exact)
    else:
        ws, url = create_arena_tab("https://arena.ai/agent")
    print("تب هدف:", url, flush=True)

    c = agent_chat.C(ws)
    deadline = time.time() + a.wait_ready
    ready = False
    while time.time() < deadline:
        probe = c.js(r"""(() => {
          const ifr = document.querySelector('iframe[src*="challenges.cloudflare.com"], iframe[src*="recaptcha/api2/anchor"], iframe[src*="recaptcha/enterprise/anchor"]');
          if (ifr && ifr.getBoundingClientRect().width > 40) return 'wall';
          const btns = Array.from(document.querySelectorAll('button, a, div[role=button], span'));
          if (btns.some(e => e.getBoundingClientRect().width > 0 && /keep\s*working|ادامه\s*کار/i.test((e.innerText || '').trim()))) return 'keep';
          const ta = document.querySelector('textarea');
          return ta ? 'ready' : 'wait';
        })()""")
        if probe == "wall":
            c.ws.close()
            raise SystemExit(f"🛑 دیوار لاگین/کپچا روی تب {url} — اقدام انسان لازم است.")
        if probe == "keep":
            agent_chat.keep_working(c)
        if probe == "ready":
            ready = True
            break
        time.sleep(1.0)

    if not ready:
        c.ws.close()
        raise SystemExit(f"کادر ورودی روی {url} آماده نشد.")

    c.js("(()=>{const t=document.querySelector('textarea');if(t)t.focus();})()")
    c.call("Input.insertText", text=prompt)
    time.sleep(1.0)
    if a.send:
        c.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter",
               windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
        c.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter",
               windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
        time.sleep(4)
        url = c.js("location.href") or url
        agent_chat.keep_working(c)
    c.ws.close()
    reg = register_tab(a.agent, url, a.bundle)
    print(f"✅ پرامپت انتقال فرستاده شد · آدرس={url} · ثبت در {reg}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
