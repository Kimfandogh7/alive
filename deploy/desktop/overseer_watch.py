#!/usr/bin/env python3
"""overseer_watch.py — ناظر بیرونی سبک روی دسکتاپ (هشدار زمانِ واقعی + Keep working).

این اسکریپت روی دسکتاپِ همیشه-روشنِ سروش (یا هاستِ دارای دسترسی به CDP :9222 و تلگرام)
دو کارِ مشخص انجام می‌دهد که از داخل سندباکس‌های خوابیده ممکن نیست:
  ۱) اجرای `deploy/watch_check.py` با زمانِ واقعی برای هشدارِ ۱۰/۵/۲ دقیقه و کارت‌های یخ‌زده.
  ۲) بررسی تب‌های بازِ `arena.ai/agent` روی CDP (:9222):
     - اگر دکمهٔ «Keep working» باز شده باشد و `--click-keep-working` داده شود، کلیک می‌کند.
     - اگر صفحه به دیوار لاگین/کپچا بخورد، **هرگز دور نمی‌زند** و فقط لینک تب را به مالک خبر می‌دهد.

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


def inspect_cdp_tabs(click_keep_working=False, seen_walls=None):
    """بررسی تب‌های بازِ ارنا روی CDP بدون دست‌کاری کپچا."""
    seen_walls = seen_walls if seen_walls is not None else set()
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
              const hasTextarea = !!document.querySelector('textarea');
              const iframes = Array.from(document.querySelectorAll('iframe[src*="challenges.cloudflare.com"], iframe[src*="recaptcha/api2/anchor"], iframe[src*="recaptcha/enterprise/anchor"]'));
              const hasWall = iframes.some(f => {
                const r = f.getBoundingClientRect();
                return r.width > 40 && r.height > 20;
              });
              return {hasTextarea, hasKeep, hasWall};
            })()""") or {}
            if probe.get("hasKeep") and click_keep_working:
                agent_chat.keep_working(c)
            if probe.get("hasWall") and url not in seen_walls:
                seen_walls.add(url)
                alerts.append(f"🛑 نیاز به بررسی انسان (لاگین/کپچا) روی تب: {url}")
            c.ws.close()
        except Exception:
            continue
    return alerts, f"{len(arena_tabs)} تب ارنا بررسی شد"


def run_cycle(args, seen_walls):
    if args.pull:
        os.system(f"git -C {BASE} pull --ff-only --quiet")
    res = watch_check.evaluate(
        stale_min=args.stale_min,
        low_budget_min=args.low_budget_min,
        state_dir=str(BASE / "state"),
        dedup_path=str(RUN / "overseer_watch_dedup.json"),
    )
    tab_alerts, tab_note = inspect_cdp_tabs(
        click_keep_working=args.click_keep_working,
        seen_walls=seen_walls,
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
    ap.add_argument("--no-send", action="store_true")
    a = ap.parse_args()

    RUN.mkdir(parents=True, exist_ok=True)
    seen_walls = set()
    if a.once:
        return run_cycle(a, seen_walls)
    while True:
        try:
            run_cycle(a, seen_walls)
        except Exception as e:
            print(f"[overseer] خطا: {e}", flush=True)
        time.sleep(max(15, a.every))


if __name__ == "__main__":
    sys.exit(main())
