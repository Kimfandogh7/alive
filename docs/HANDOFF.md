# تحویل جلسه — وضعیت واقعی (به‌روز: جلسهٔ ۳، لنگر ۱۷:۴۱:۵۲ UTC، بودجه ۳۰۰ دقیقه)

## چه چیزی همین حالا زنده است
| چیز | فرمان/مسیر | شاهد |
|---|---|---|
| ۷ پروسهٔ سروش | `./supervise_agent.sh --status` | ۷/۷ ✅ |
| warden | `warden.py --every 60 --heal` (pid ~467149) | «همه‌چیز سالم» |
| state loop | `state.py --loop 60` | state/سروش.json تازه |
| داشبورد | `http://127.0.0.1:8100` | HTTP 200 |
| دسکتاپ گرافیکی | `deploy/desktop/start_desktop.sh` | Xvfb :99 + x11vnc + noVNC:6080 |
| مرورگر | Chromium (playwright) با پروفایل `/home/user/run_desktop/profile` | لاگین گوگل انجام شد |
| تونل دسکتاپ | cloudflared quick tunnel → 6080 | از بیرون 200 |
| وب‌کیبورد | `deploy/desktop/keyboard_server.py` :6081 + تونل localhost.run | «تایپ شد» |

## لینک‌ها (موقت — با ری‌استارت سندباکس عوض می‌شوند)
* دسکتاپ: `https://grams-terrorism-problems-jamie.trycloudflare.com/vnc.html?autoconnect=1&resize=scale&quality=1&compression=9`
* کیبورد: `https://36e7345f1d0750.app.lhr.life`
* رمز VNC: در `.env` بگذار (`VNC_PASS`)، پیش‌فرض `Sorush4Desk`

## کارهایی که باید در جلسهٔ بعد اول انجام شود
1. تونل تازه ساختن (هر دو) — دستورها در `deploy/desktop/README.md`
2. `python3 -m playwright install chromium` بعد از هر ری‌استارت سندباکس (کش ذخیره نمی‌شود)
3. ثبت‌نام ارنا با `meow7meow@atomicmail.io` — نیاز به لینک تأیید ایمیل (مالک باید تأیید کند)
4. `MODEL_API_KEY` برای `brain.py` (مغز بیرون از چت) هنوز از مالک نیامده
5. پیشنهاد باز: warden «پروسهٔ کهن» را هم تشخیص دهد (درس ۱۷:۲۰)

## دستاورد قابل تکیه
مالک با مرورگر خودش داخل دسکتاپِ سندباکس به حساب گوگلش لاگین کرد و Arena باز شد.
هیچ کپچایی دور زده نشد؛ لاگین انسانی بود، فقط صفحه در دسترس گذاشته شد.

## به‌روزرسانی جلسهٔ ۳ (۱۷:۴۵ UTC)
* clock تازه: `WORKDIR=/home/user/agent_loop/run python3 -u clock.py` → بودجه ۳۰۰ دقیقه از ۱۷:۴۱:۵۲
  (نکته: clock.py از `WORKDIR` می‌خواند نه `ALIVE_RUN`؛ مسیر مطلق بده)
* تونل‌های تازه (quick tunnel کلادفلر فعلاً 429/تایم‌اوت می‌دهد → از localhost.run استفاده شد):
  - دسکتاپ: `https://a48b48a71d7f12.app.lhr.life/vnc.html`
  - کیبورد: `https://de0ceb4178624c.app.lhr.life`
* پیش‌نمایش پلتفرم روی پورت ۶۰۸۰ هم کار می‌کند (بدون تونل) — سریع‌ترین راه دیدن صفحه
