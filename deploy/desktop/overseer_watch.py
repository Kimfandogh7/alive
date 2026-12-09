#!/usr/bin/env python3
"""overseer_watch.py — ناظر بیرونی سبک روی دسکتاپ (هشدار زمانِ واقعی + Keep working + پایش تب بدن‌ها).

این اسکریپت روی دسکتاپِ همیشه-روشنِ سروش (یا هاستِ دارای دسترسی به CDP :9222 و تلگرام)
سه کار مشخص انجام می‌دهد که از داخل سندباکس‌های خوابیده ممکن نیست:
  ۱) اجرای `deploy/watch_check.py` با زمانِ واقعی برای هشدارِ ۱۰/۵/۲ دقیقه و کارت‌های یخ‌زده.
  ۲) بررسی تب‌های بازِ `arena.ai/agent` روی CDP (:9222):
     - اگر دکمهٔ «Keep working / ادامه کار» باز شده باشد و `--click-keep-working` داده شود، کلیک می‌کند.
     - اگر صفحه به دیوار لاگین/کپچا بخورد، **هرگز دور نمی‌زند** و فقط لینک تب را به مالک خبر می‌دهد.
  ۳) پایش تب‌های ثبت‌شده در `overseer_tabs.json` (ساخته‌شده توسط `spawn_body.py`):
     - اگر تب ثبت‌شده از اجرا بیفتد (idle > `--idle-wake-sec`)، هشدار می‌دهد و با `--auto-wake` یک پیام ادامه می‌فرستد.

اجرا:
  python3 -u deploy/desktop/overseer_watch.py --once --no-send
  python3 -u deploy/desktop/overseer_watch.py --every 60 --pull --click-keep-working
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
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "deploy"))
sys.path.insert(0, str(BASE / "deploy" / "desktop"))

import config as cfg_mod  # noqa: E402
import watch_check  # noqa: E402

CDP = os.environ.get("CDP_URL", "http://127.0.0.1:9222")
RUN = Path(os.environ.get("DESKTOP_RUN", "/home/user/run_desktop"))
TABS_FILE = RUN / "overseer_tabs.json"


def load_registered_tabs():
    if not TABS_FILE.exists():
        return {}
    try:
        return json.loads(TABS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def inspect_cdp_tabs(click_keep_working=False, seen_walls=None, auto_wake=False,
                     idle_wake_sec=180, wake_cooldown=600, tab_state=None):
    """بررسی تب‌های بازِ ارنا روی CDP بدون دست‌کاری کپچا."""
    seen_walls = seen_walls if seen_walls is not None else set()
    tab_state = tab_state if tab_state is not None else {}
    alerts = []
    try:
        tabs = json.loads(urllib.request.urlopen(f"{CDP}/json/list", timeout=5).read())
    except Exception as e:
        return [], f"CDP در دسترس نیست ({e})"

    arena_tabs = [t for t in tabs if t.get("type") == "page" and "arena.ai" in t.get("url", "")]
    if not arena_tabs:
        return [], "هیچ تب arena.ai باز نیست"

    try:
        import agent_chat  # noqa: E402
    except Exception as e:
        return [], f"agent_chat بارگذاری نشد ({e})"

    reg = load_registered_tabs()
    reg_by_url = {v.get("url"): name for name, v in reg.items() if v.get("url")}
    now_ts = time.time()

    for t in arena_tabs:
        url = t.get("url", "")
        ws_url = t.get("webSocketDebuggerUrl")
        if not ws_url:
            continue
        try:
            c = agent_chat.C(ws_url)
            probe = c.js(r"""(() => {
              const btns = Array.from(document.querySelectorAll('button, a, div[role=button], span'));
              const hasKeep = btns.some(e => {
                const t = (e.innerText || '').trim();
                const r = e.getBoundingClientRect();
                return r.width > 0 && t.length < 40 && /keep\s*working|ادامه\s*کار/i.test(t);
              });
              const hasStop = btns.some(e => {
                const r = e.getBoundingClientRect();
                const lbl = (e.getAttribute('aria-label') || e.getAttribute('title') || e.innerText || '').trim();
                return r.width > 0 && (/stop|توقف/i.test(lbl) || !!e.querySelector('rect'));
              });
              const ta = document.querySelector('textarea, [contenteditable="true"], [role="textbox"]');
              const hasTextarea = !!ta && !ta.disabled;
              const iframes = Array.from(document.querySelectorAll('iframe[src*="challenges.cloudflare.com"], iframe[src*="recaptcha/api2/anchor"], iframe[src*="recaptcha/enterprise/anchor"]'));
              const hasWall = iframes.some(f => {
                const r = f.getBoundingClientRect();
                return r.width > 40 && r.height > 20;
              });
              return {hasTextarea, hasKeep, hasWall, hasStop};
            })()""") or {}
            if probe.get("hasKeep") and click_keep_working:
                agent_chat.keep_working(c)
            if probe.get("hasWall") and url not in seen_walls:
                seen_walls.add(url)
                alerts.append(f"🛑 نیاز به بررسی انسان (لاگین/کپچا) روی تب: {url}")

            agent_label = reg_by_url.get(url)
            if agent_label:
                st = tab_state.setdefault(url, {"idle_since": None, "last_wake": 0.0})
                if probe.get("hasTextarea") and not probe.get("hasStop") and not probe.get("hasWall"):
                    if st["idle_since"] is None:
                        st["idle_since"] = now_ts
                    idle_for = now_ts - st["idle_since"]
                    if idle_for >= idle_wake_sec and (now_ts - st["last_wake"]) >= wake_cooldown:
                        st["last_wake"] = now_ts
                        if auto_wake:
                            c.js("(()=>{const t=document.querySelector('textarea');if(t)t.focus();})()")
                            c.call("Input.insertText", text="ادامه بده — حلقهٔ wait_for_message را نگه دار و وضعیتت را بگو.")
                            c.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter",
                                   windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
                            c.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter",
                                   windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
                            alerts.append(f"🔄 تب {agent_label} ({idle_for:.0f}s بیکار) خودکار بیدار شد: {url}")
                        else:
                            alerts.append(f"⏸ تب {agent_label} از اجرا ایستاده ({idle_for:.0f}s): {url}")
                else:
                    st["idle_since"] = None
            c.ws.close()
        except Exception:
            continue
    return alerts, f"{len(arena_tabs)} تب ارنا ({len(reg_by_url)} ثبت‌شده) بررسی شد"


def run_cycle(args, seen_walls, tab_state):
    if args.pull:
        os.system(
            f"git -C {BASE} -c credential.helper='!f() {{ echo username=x-access-token; echo password=$GH_TOKEN; }}; f' "
            f"pull --ff-only --quiet 2>/dev/null || true"
        )
    res = watch_check.evaluate(
        stale_min=args.stale_min,
        low_budget_min=args.low_budget_min,
        state_dir=str(BASE / "state"),
        dedup_path=str(RUN / "overseer_watch_dedup.json"),
    )
    tab_alerts, tab_note = inspect_cdp_tabs(
        click_keep_working=args.click_keep_working,
        seen_walls=seen_walls,
        auto_wake=args.auto_wake,
        idle_wake_sec=args.idle_wake_sec,
        wake_cooldown=args.wake_cooldown,
        tab_state=tab_state,
    )
    all_alerts = res["alerts"] + tab_alerts
    stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(f"[{stamp}] tabs: {tab_note} · alerts: {len(all_alerts)}", flush=True)
    if all_alerts:
        msg = "🛡 ناظر بیرونی\n" + "\n".join(all_alerts)
        if args.no_send:
            print(msg, flush=True)
        else:
            watch_check.send(msg)
    return 0


def main():
    cfg_mod.load_env()
    if not os.environ.get("TG") and os.environ.get("TELEGRAM_BOT_TOKEN"):
        os.environ["TG"] = os.environ["TELEGRAM_BOT_TOKEN"]
    if not os.environ.get("CHAT"):
        owner = os.environ.get("OWNER_CHAT_ID") or os.environ.get("ALLOW_CHAT_IDS", "").split(",")[0]
        if owner:
            os.environ["CHAT"] = owner

    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--every", type=int, default=60)
    ap.add_argument("--stale-min", type=float, default=120)
    ap.add_argument("--low-budget-min", type=float, default=10)
    ap.add_argument("--pull", action="store_true")
    ap.add_argument("--click-keep-working", action="store_true")
    ap.add_argument("--auto-wake", action="store_true", help="بیدارکردن خودکار تبِ ثبت‌شده در صورت توقف")
    ap.add_argument("--idle-wake-sec", type=float, default=180)
    ap.add_argument("--wake-cooldown", type=float, default=600)
    ap.add_argument("--no-send", action="store_true")
    a = ap.parse_args()

    RUN.mkdir(parents=True, exist_ok=True)
    seen_walls = set()
    tab_state = {}
    if a.once:
        return run_cycle(a, seen_walls, tab_state)
    while True:
        try:
            run_cycle(a, seen_walls, tab_state)
        except Exception as e:
            print(f"[overseer] خطا: {e}", flush=True)
        time.sleep(max(15, a.every))


if __name__ == "__main__":
    sys.exit(main())
