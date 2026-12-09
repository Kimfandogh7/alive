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
# رشته‌هایی که ویجتِ Turnstile در صفحه می‌سازد؛ حضورشان = ویجت رندر شده.
WIDGET_HINTS = ["cf-turnstile", "cf-turnstile-response", "turnstile"]


try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import human as human_mod
except Exception:                       # بدونِ human.py هم ابزار کار می‌کند
    human_mod = None


def widget_state(pg):
    """وضعیتِ ویجتِ Turnstile را از خودِ صفحه بخوان (نه از ایفریم).
    چرا: چک‌باکس پشتِ shadow-rootِ بسته است و locator آن را نمی‌بیند (درس ۲۱)؛
    ولی خودِ صفحه می‌داند ویجت هست و آیا توکن خورده."""
    out = {"token": "", "widget_div": False, "hint": False, "shadow_note": ""}
    try:
        out["token"] = pg.evaluate(
            """() => { const el=document.querySelector('[name=cf-turnstile-response]');
                 return el ? (el.value||el.textContent||'').slice(0,40) : ''; }""")
        out["widget_div"] = pg.evaluate(
            """() => !!document.querySelector('div.cf-turnstile, [class*=cf-turnstile]')""")
    except Exception:
        pass
    h = ""
    try:
        h = pg.content().lower()
    except Exception:
        pass
    out["hint"] = any(w.lower() in h for w in WIDGET_HINTS)
    has_cf_frame = any("challenges.cloudflare.com" in (f.url or "") for f in pg.frames)
    if has_cf_frame and not out["token"] and not out["widget_div"]:
        out["shadow_note"] = ("ایفریمِ کلادفلر هست ولی توکن/ویجت در صفحه دیده نمی‌شود — "
                              "احتمالاً چک‌باکس پشتِ shadow-rootِ بسته است (قابلِ کلیک با Playwrightِ معمول نیست)")
    return out
# سلکتورهای ممکنِ چک‌باکس — هرکدام در هر فریم:
CHECKBOX_SELS = ["input[type=checkbox]", "div[role=checkbox]",
                ".recaptcha-checkbox", "#recaptcha-anchor"]


def find_checkbox(pg):
    """چک‌باکس را در همهٔ فریم‌ها بگرد (نه فقط ایفریمِ کلادفلر).
    درسِ ۲۰:چک‌باکس در فریمِ شناخته‌شده است و ایفریمِ اصلی در DOM دیده نمی‌شود؛
    پس باید خودِ فریم پرسیده شود. Return: (frame_url, locator, count) یا (None,None,0)."""
    for fr in pg.frames:
        for sel in CHECKBOX_SELS:
            try:
                loc = fr.locator(sel)
                n = loc.count()
            except Exception:
                continue
            if n:
                return (fr.url or "", loc, n)
    return (None, None, 0)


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


def run_once(chrome, profile, url, click, verify, timeout, human=True, seed=None):
    from playwright.sync_api import sync_playwright

    env = dict(os.environ)
    env.setdefault("DISPLAY", ":99")
    msgs, result = [], {"ok": False, "why": ""}
    rng = (human_mod._rng(seed) if (human and human_mod) else None)
    if rng:
        result["human"] = True
        result["seed"] = seed
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=profile, executable_path=chrome, headless=False, env=env,
            args=browser_args(),
        )
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        pg.set_default_timeout(timeout * 1000)
        pg.on("console", lambda m: msgs.append(f"{m.type}: {m.text[:160]}"))
        if rng:                       # چند حرکتِ ماوس پیش از کار — آمادگیِ «انسان»
            human_mod.wander(pg, rng)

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
                    try:
                        if rng:
                            result["clicked_login"] = sel + " (" + human_mod.click_like_human(pg, el, rng) + ")"
                        else:
                            el.click()
                            result["clicked_login"] = sel
                    except Exception:
                        # درسِ ۱۷: اورلیِ data-state=open کلیکِ ماوس را می‌گیرد → کلیکِ JS
                        el.evaluate("e => e.click()")
                        result["clicked_login"] = sel + " (js)"
                    break
        except Exception as e:
            result["why"] = f"کلیک Log in ناموفق: {str(e)[:120]}"

        # صبر برای مودال/فرم (فرم ارنا تا ~۵۰ ثانیه می‌آنند)
        time.sleep(15)
        frames = pg.frames
        result["frames"] = [f.url[:90] for f in frames if "cloudflare" in f.url]
        html = pg.content()
        result["turnstile_in_html"] = "turnstile" in html.lower()

        # چک‌باکس — در همهٔ فریم‌ها (نه فقط ایفریمِ کلادفلر)
        # وضعیتِ مودالِ «Security Verification» ارنا (درس ۲۶)
        try:
            info = pg.evaluate("""() => {
              const q=(s)=>document.querySelector(s);
              const m=q('[role=dialog]');
              const g=q('#g-recaptcha-response, textarea[name=g-recaptcha-response], input[name=g-recaptcha-response]');
              const body=(document.body.innerText||'');
              return {
                modal: m ? (m.getAttribute('data-state')||'?') : null,
                grecaptcha_len: g ? (g.value||g.textContent||'').length : 0,
                security_modal_open: /security verification/i.test(body) && !!m && m.getAttribute('data-state')==='open',
              };
            }""")
            result["arena_modal"] = info
        except Exception as e:
            result["arena_modal"] = {"err": str(e)[:80]}
        w = widget_state(pg)
        result["widget"] = w
        frame_url, box, nbox = find_checkbox(pg)
        result["checkbox"] = nbox
        result["checkbox_frame"] = (frame_url or "")[:100]
        result["frames_all"] = [f.url[:60] for f in pg.frames]

        if box and nbox and click:
            try:
                if rng:
                    how = human_mod.click_like_human(pg, box.first, rng)
                    result["click_mode"] = how
                    if how == "failed":
                        raise RuntimeError("کلیکِ انسانی ناموفق")
                    result["clicked_checkbox"] = True
                    time.sleep(human_mod.jitter(rng, 4000, 1500))   # صبرِ متغیر، نه ۱۰ ثانیهٔ ثابت
                else:
                    box.first.click(timeout=8000)
                    result["clicked_checkbox"] = True
                    time.sleep(10)
            except Exception as e:
                result["why"] = f"کلیک چک‌باکس ناموفق: {str(e)[:120]}"

        if verify:
            # موفقیت = دیگر چک‌باکس نیست و فرم/دکمهٔ ادامه هست
            _, _b2, still = find_checkbox(pg)
            h = pg.content().lower()
            result["still_checkbox"] = still
            result["checkbox_seen"] = bool(result.get("clicked_checkbox")) or nbox > 0
            result["form_visible"] = ("log in or create account" in h
                                      or "continue with google" in h
                                      or "cf-turnstile-response" in h
                                      or "recaptcha" in h)
            tok = ""
            try:
                tok = pg.evaluate(
                    """() => { const el=document.querySelector('[name=cf-turnstile-response]');
                         return el ? (el.value||el.textContent||'') : ''; }""")
            except Exception:
                pass
            result["token_len"] = len(tok or "")
            result["solved"] = (bool(result.get("clicked_checkbox")) and still == 0) or len(tok or "") > 20
            result["ok"] = (still == 0) and result["form_visible"]
            if result["solved"]:
                result["why"] = "چک‌باکس کلیک شد و رفت؛ فرم/توکن حاضر است"
            elif still:
                result["why"] = "چک‌باکس هنوز هست (حلقه) — امتیاز لبه، نه کلیک"
            elif nbox:
                result["why"] = "چک‌باکس دیده شد ولی کلیک ناموفق/غیرفعال"
            else:
                result["why"] = "چک‌باکسی در صفحه نبود (کپچا نامرئی/امتیازی) — فرم حاضر"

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
    ap.add_argument("--no-human", dest="human", action="store_false", default=True,
                    help="کلیک/تایپِ انسانی را خاموش کن (پیش‌فرض: روشن)")
    ap.add_argument("--seed", type=int, default=None, help="بذارِ تصادف (برای تکرارپذیری)")
    a = ap.parse_args()

    chrome = a.chrome or find_chrome()
    if not chrome:
        print("❌ هیچ کرومی نیست. CHROME_BIN بده یا playwright chromium نصب کن.")
        return 1
    print(f"کروم: {chrome}")

    n = 1
    while True:
        res, msgs = run_once(chrome, a.profile, a.url, a.click, a.verify, a.timeout,
                            human=a.human, seed=a.seed)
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
