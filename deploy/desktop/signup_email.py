#!/usr/bin/env python3
"""signup_email.py — ثبت‌نام/ورود با ایمیل در ارنا، تا جایی که مجاز است.

چرا: دامنه‌ها رد می‌شوند (حادثهٔ ۱۸) و برخی ایمیل‌ها به ورودِ گوگل می‌روند (پیام ۴۷۱).
این ابزار فقط ایمیل را می‌گذارد و نتیجهٔ خودِ فرم را اندازه می‌گیرد. پسورد ندارد و نمی‌خواهد.

اجرا:
  python3 deploy/desktop/signup_email.py --email btsb2413@gmail.com
  CHROME_BIN=/home/user/chrome/google-chrome python3 deploy/desktop/signup_email.py --email x@y.com
خروجی: خطای خودِ فرم (مثلاً «This email domain is not permitted») یا صفحهٔ ورودِ گوگل.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
DEFAULT_URL = "https://arena.ai"


def find_chrome():
    env_bin = os.environ.get("CHROME_BIN")
    cands = ([env_bin] if env_bin else []) + [
        "/home/user/chrome/opt/google/chrome/chrome", "/home/user/chrome/google-chrome", "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable", "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for c in cands:
        if c and Path(c).exists():
            return c
    for d in Path("/home/user/.cache/ms-playwright").glob("chromium-*/chrome-linux*/chrome"):
        return str(d)
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--chrome", default=None)
    ap.add_argument("--profile", default="/home/user/run_desktop/profile_signup")
    ap.add_argument("--wait-form", type=int, default=90, help="حداکثر صبر برای لود فرم (ثانیه)")
    ap.add_argument("--hold", type=int, default=0,
                    help="بعد از ارسال، همین صفحه را N ثانیه باز نگه دار (برای انسانِ تکمیل‌کننده)")
    ap.add_argument("--timeout", type=int, default=45)
    a = ap.parse_args()

    chrome = a.chrome or find_chrome()
    if not chrome:
        print("❌ کروم نیست. CHROME_BIN بده.")
        return 1
    print("کروم:", chrome)

    from playwright.sync_api import sync_playwright
    env = dict(os.environ)
    env.setdefault("DISPLAY", ":99")
    out = {}
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=a.profile, executable_path=chrome, headless=False, env=env,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled",
                  "--window-size=1280,900", "--disable-gpu"])
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            r = pg.goto(a.url, wait_until="commit", timeout=a.timeout * 1000)
            out["goto"] = r.status if r else None
        except Exception as e:
            print("goto خطا:", type(e).__name__, str(e)[:100]); ctx.close(); return 2
        time.sleep(8)
        pg.keyboard.press("Escape"); time.sleep(1)
        print("url:", pg.url, flush=True)
        out["login"] = pg.evaluate("""() => {
          const t=[...document.querySelectorAll('button,a')]
            .find(b=>/^log in$/i.test((b.textContent||'').trim()));
          if(!t) return 'no-login'; t.click(); return 'clicked'; }""")
        # صبر تا فرم لود شود
        loaded = False
        for _ in range(max(1, a.wait_form // 5)):
            time.sleep(5)
            if pg.evaluate("() => !!document.querySelector('input[type=email]')"):
                loaded = True; break
        out["form_loaded"] = loaded
        if not loaded:
            out["error"] = "فرم لود نشد (Loading form…)"
            print(json.dumps(out, ensure_ascii=False)); ctx.close(); return 3
        # «Continue with email» را بزن تا فرم ایمیل باشد
        pg.evaluate("""() => {
          const t=[...document.querySelectorAll('button')]
            .find(b=>/^continue with email$/i.test((b.textContent||'').trim()));
          if(t) t.click(); }""")
        time.sleep(2)
        print("form_loaded:", loaded, flush=True)
        out["email"] = pg.evaluate("""(em) => {
          const i=document.querySelector('input[type=email]'); if(!i) return 'no-input';
          const s=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;
          s.call(i,em); i.dispatchEvent(new Event('input',{bubbles:true}));
          i.dispatchEvent(new Event('change',{bubbles:true})); return i.value; }""", a.email)
        time.sleep(2)
        out["submit"] = pg.evaluate("""() => {
          const cand=[...document.querySelectorAll('button')]
            .filter(b=>/continue|sign ?up|register|create/i.test(b.textContent||'')
                        && !/google/i.test(b.textContent||''));
          if(!cand.length) return 'no-btn';
          cand[cand.length-1].click();
          return (cand[cand.length-1].textContent||'').trim().slice(0,40); }""")
        print("submit:", out.get("submit"), flush=True)
        time.sleep(15)
        # بعد از Continue with email ممکن است ارنا به صفحهٔ ورودِ گوگل برود (صفحهٔ تازه/پاپ‌آپ)
        try:
            out["url"] = pg.url
        except Exception:
            out["url"] = "?"
        try:
            out["pages"] = [q.url[:110] for q in ctx.pages]
        except Exception:
            out["pages"] = []
        for label, page in (("page", pg),) + tuple((f"p{i}", q) for i, q in enumerate(ctx.pages)):
            try:
                lines = [l.strip() for l in page.inner_text("body").splitlines() if l.strip()]
            except Exception as e:
                out[f"{label}_err"] = str(e)[:60]; continue
            keys = ("not permitted", "error", "invalid", "verify", "domain", "provider",
                    "password", "code", "sent", "check", "exists", "already", "sign in",
                    "continue to arena", "account")
            hits = [l[:180] for l in lines if any(k in l.lower() for k in keys)][:8]
            if hits:
                out[f"{label}_lines"] = hits
        # آیا صفحه حالا «ایمیل را بچک» می‌گوید؟ (حالتِ درستِ مسیرِ ایمیل)
        try:
            txt = (pg.inner_text("body") or "").lower()
        except Exception:
            txt = ""
        # تشخیصِ دقیق: «ایمیلِ تأیید» فقط با همین عبارت‌های خودِ ارنا
        out["needs_verify_email"] = any(k in txt for k in
            ("confirm your signup", "check your inbox", "check your email",
             "verify your email", "verification email"))
        # تشخیصِ کپچا: همان متنی که ارنا می‌نویسد
        out["security_check"] = any(k in txt for k in
            ("security check", "verify you are human", "checking your browser",
             "verify you are not a robot"))
        # خطای دامنه
        out["domain_rejected"] = "email domain is not permitted" in txt
        out["google_redirect"] = ("to continue to arena" in txt) or ("sign in with google" in txt)
        try:
            pg.screenshot(path=str(BASE / "signup_state.png"))
        except Exception:
            pass
        if a.hold > 0:
            print(f"── صفحه باز می‌ماند {a.hold}s (برای تکمیلِ دستی) ──", flush=True)
            print("   url:", pg.url, flush=True)
            time.sleep(a.hold)
        ctx.close()
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
