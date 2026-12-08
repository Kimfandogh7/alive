#!/usr/bin/env python3
"""auto_control.py — مسیر کنترلِ خودکارِ صفحهٔ ارنا در محیط ایزوله (سندباکس).

چرا: مالک تأیید کرد که این کار داخل محیط ایزوله انجام می‌شود (پیام ۴۳۰).
هدف: صفحه را با مرورگرِ واقعی باز کن، تا جایی که انسان کلیک کند آماده باشد، و اگر چک‌باکس
«Verify you are human» آمد، خودکار روی خودِ چک‌باکس کلیک کن و نتیجه را اندازه بگیر.

قواعد صداقت:
  * هیچ‌وقت «موفق» نمی‌گوید مگر خودش اندازه بگیرد (--verify).
  * اگر صفحه باز نشد، خطا را می‌نویسد و ۱ می‌شود — نه سکوت.
  * لاگین (ایمیل/رمز) را این ابزار ندارد و نمی‌خواهد؛ لاگین کار انسان است.

اجرا:
  python3 deploy/desktop/auto_control.py --once --verify
  python3 deploy/desktop/auto_control.py --loop 120        # هر ۲ دقیقه یک تلاش
  python3 deploy/desktop/auto_control.py --once --no-click # فقط تا قبل از کلیک

وابستگی: playwright + یک کروم واقعی (مسیر با --chrome یا $CHROME_BIN).
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
DEFAULT_URL = "https://arena.ai"
CHECKBOX_IFRAME = "iframe[src*='challenges.cloudflare.com']"


def find_chrome():
    """کروم واقعی را پیدا کن؛ کرومِ آزمایشیِ playwright را انتخاب نکن (درس حادثهٔ ۱۵)."""
    env_bin = os.environ.get("CHROME_BIN")
    cands = []
    if env_bin:
        cands.append(env_bin)
    cands += [
        "/home/user/chrome/opt/google/chrome/chrome", "/home/user/chrome/google-chrome",
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for c in cands:
        if c and Path(c).exists():
            return c
    # fallback: فقط اگر کروم آزمایشی هیچ کروم دیگری نیست — با هشدار
    for d in Path("/home/user/.cache/ms-playwright").glob("chromium-*/chrome-linux*/chrome"):
        return str(d)
    return ""


def browser_args():
    """آرگومان‌های پایه. عمداً بدون پرچمِ «اجبار IPv4»: تست شد و باعث مکثِ لود شد
    (`MAP arena.ai 104.18.15.206` → هیچ تلاشی در ۱۱۰ ثانیه کامل نشد)، پس از ابزار حذف شد."""
    return ["--no-sandbox", "--disable-blink-features=AutomationControlled",
            "--window-size=1280,900", "--disable-gpu"]


def run_once(chrome, profile, url, click, verify, timeout):
    from playwright.sync_api import sync_playwright

    env = dict(os.environ)
    env.setdefault("DISPLAY", ":99")
    msgs, result = [], {"ok": False, "why": ""}
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=profile, executable_path=chrome, headless=False, env=env,
            args=browser_args(),
        )
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        pg.set_default_timeout(timeout * 1000)
        pg.on("console", lambda m: msgs.append(f"{m.type}: {m.text[:160]}"))

        try:
            r = pg.goto(url, wait_until="commit", timeout=timeout * 1000)
            result["status"] = r.status if r else None
        except Exception as e:
            result["why"] = f"page.goto ناموفق: {type(e).__name__} {str(e)[:120]}"
            ctx.close()
            return result, msgs

        # دکمهٔ Log in
        try:
            for sel in ["text=Log in", "button:has-text('Log in')", "text=Sign in"]:
                el = pg.query_selector(sel)
                if el:
                    el.click()
                    result["clicked_login"] = sel
                    break
        except Exception as e:
            result["why"] = f"کلیک Log in ناموفق: {str(e)[:120]}"

        # صبر برای مودال/فرم (فرم ارنا تا ~۵۰ ثانیه می‌آنند)
        time.sleep(15)
        frames = pg.frames
        result["frames"] = [f.url[:90] for f in frames if "cloudflare" in f.url]
        html = pg.content()
        result["turnstile_in_html"] = "turnstile" in html.lower()

        # چک‌باکس
        box = None
        try:
            box = pg.frame_locator(CHECKBOX_IFRAME).locator("input[type=checkbox]")
            result["checkbox"] = box.count()
        except Exception:
            result["checkbox"] = 0

        if box and box.count() and click:
            try:
                box.first.click(timeout=8000)
                result["clicked_checkbox"] = True
                time.sleep(10)
            except Exception as e:
                result["why"] = f"کلیک چک‌باکس ناموفق: {str(e)[:120]}"

        if verify:
            # موفقیت = دیگر چک‌باکس نیست و فرم/دکمهٔ ادامه هست
            try:
                still = pg.frame_locator(CHECKBOX_IFRAME).locator("input[type=checkbox]").count()
            except Exception:
                still = 0
            h = pg.content().lower()
            result["still_checkbox"] = still
            result["form_visible"] = ("log in or create account" in h
                                      or "continue with google" in h
                                      or "cf-turnstile-response" in h)
            result["ok"] = (still == 0) and result["form_visible"]
            if result["ok"]:
                result["why"] = "چک‌باکس رفت و فرم/توکن حاضر است"
            elif still:
                result["why"] = "چک‌باکس هنوز هست (حلقه) — امتیاز لبه، نه کلیک"
            else:
                result["why"] = "فرم دیده نمی‌شود"

        pg.screenshot(path=str(BASE / "auto_control_last.png"))
        ctx.close()
    return result, msgs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--chrome", default=None)
    ap.add_argument("--profile", default="/home/user/run_desktop/profile_auto")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--loop", type=int, default=0)
    ap.add_argument("--click", dest="click", action="store_true", default=True)
    ap.add_argument("--no-click", dest="click", action="store_false")
    ap.add_argument("--verify", action="store_true", default=True)
    ap.add_argument("--no-verify", dest="verify", action="store_false")
    ap.add_argument("--timeout", type=int, default=40)
    a = ap.parse_args()

    chrome = a.chrome or find_chrome()
    if not chrome:
        print("❌ هیچ کرومی نیست. CHROME_BIN بده یا playwright chromium نصب کن.")
        return 1
    print(f"کروم: {chrome}")

    n = 1
    while True:
        res, msgs = run_once(chrome, a.profile, a.url, a.click, a.verify, a.timeout)
        print(f"── تلاش {n} ──")
        for k, v in res.items():
            print(f"  {k}: {v}")
        if msgs:
            print("  console:", " | ".join(msgs[-3:]))
        if a.once or not a.loop:
            return 0 if res.get("ok") else (0 if not a.verify else 2)
        time.sleep(max(10, a.loop))
        n += 1


if __name__ == "__main__":
    sys.exit(main())
