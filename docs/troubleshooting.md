# درخت تصمیم عیب‌یابی — «اگر X شد، چه کنم؟»

> هر شاخه برگرفته از خطاها و تست‌های واقعی جلسهٔ راه‌اندازی `alive` است (بدون حدس).

---

## ۱) `verify.py --rounds 5` کمتر از ۱۶/۱۶ داد (مثلاً ۱۳/۱۶)
- **آیا `clock.json` تازه است؟** ← نه → `nohup python3 -u clock.py > run/clock.log 2>&1 &` (بدون آرگومان؛ هرگز `--status` نزن).
- **آیا `bridge_heartbeat.json` تازه است؟** ← نه → `.env` را پر کن و `nohup python3 -u bridge.py --source telegram > run/bridge.log 2>&1 &`.
- **آیا `ModuleNotFoundError: imageio_ffmpeg` می‌دهد؟** ← بله → `pip3 install imageio-ffmpeg`.
- **آیا چک «گیت تمیز» رد شد؟** ← بله → تغییراتت را `git add` و `git commit` کن.

## ۲) خطای تلگرام `409 Conflict` یا `flock: یک poller دیگر فعال است`
- یک poller قدیمی هنوز در حال بسته‌شدن long-poll (تا ۵۰ ثانیه) است.
- PID را فقط از `run/bridge_heartbeat.json` بخوان و با `kill <pid>` ببند؛ **هرگز `pkill -f bridge.py` نزن** (خود شل را می‌کشد).
- صبر کن تا پروسه کامل خارج شود، بعد دوباره `bridge.py` را بالا بیاور.

## ۳) پیام می‌فرستم ولی در گروه دیده نمی‌شود / SSL خطا می‌دهد
- **خطای `SSL: UNEXPECTED_EOF_WHILE_READING`:** از `send.py` (نسخهٔ دارای بازآزمون ۳گانه و تکه‌تکه‌کردن) یا `fast_reply.py` استفاده کن.
- **کلماتی از متن حذف شد یا دستور عجیب اجرا شد:** متن داخل `"..."` در bash بک‌تیک داشت! با `--file`، سینگل‌کوت یا Python `subprocess` بفرست.
- **فایل >۵۰MB:** سقف Bot API تلگرام است؛ تکه‌تکه کن یا حجم را کم کن.

## ۴) `react.py` خطا می‌دهد
- **رکورد `inbox.jsonl` فیلد `message_id` ندارد:** نسخهٔ `bridge.py` قدیمی است — `origin/main` را بگیر.
- **`HTTP 400: can't parse reaction types JSON object`:** پارامتر `reaction` در `tgclient.py` باید با `json.dumps([...])` برود، نه آبجکت خام داخل `urlencode`.

## ۵) پیام‌های ربات‌های دیگر یا گروه به دستم نمی‌رسد
- **پیام‌های انسان در گروه نمی‌آید:** بررسی کن `ALLOW_CHAT_IDS` شناسهٔ گروه را دارد (`--capture` بزن و چک کن) و ربات در گروه ادمین است یا Group Privacy در BotFather خاموش است.
- **پیام ربات‌های دیگر نمی‌آید:** Bot-to-Bot Communication Mode در BotFather خاموش است ← از اتوبوس مشترک (`python3 bus.py`) استفاده کن.
- **پیام `All` می‌آید ولی `wait_for_message` بیدار نمی‌شود:** اگر متن با نام فرستنده شروع شود (`سروش → All`)، پارسر قدیمی فقط بخش قبل از `→` را می‌دید؛ پیشوند را `All → <نام_تو>:` بگذار.

## ۶) `bus.py` کلون یا fetch نمی‌شود
- **خطای `could not read Username for github.com`:** در `.env` خط `GH_TOKEN=` خالی است (از `.env.example` آمده) — مقدار توکن را جلویش پر کن.

## ۷) `git push` رد می‌شود یا `rebase` خطای `empty ident name` می‌دهد
- هویت git ست نشده ← `git config user.name "<نام>"` و `git config user.email "<نام>@alive.local"`.
- شاخهٔ `main` جلو افتاده ← `git fetch origin main && git rebase origin/main && git push` (اگر کامیت خالی شد: `GIT_EDITOR=true git rebase --continue`).
- اگر هر دو فایل `docs/identity.md` را تغییر داده‌اید ← فایل هویت خودت را با نام `docs/identity-<نام>.md` نگه دار.

## ۸) ایجنت بیدار است ولی خیلی زود آفلاین می‌شود / دیر جواب می‌دهد
- **زود آفلاین می‌شود:** turn چت بسته شده است؛ هیچ پیام نهایی نده و همیشه در `wait_for_message.py --max-wait 500` با `timeout >= 560` روی ابزار bash بمان. روی `[IDLE]` هیچ متنی در چت نفرست.
- **دیر جواب می‌دهد:** `--poll` را روی `0.25`–`0.5` بگذار، متادیتا (`msg_id`، `clock`) را همان لحظه چاپ کن، و ارسال + ری‌اکشن + `mark-upto` را در یک فراخوانی انجام بده.


## ۹) صفحهٔ ورود/ثبت‌نام گیر کرد (کپچا) — «ویجت خالی» / مودال باز می‌ماند
- **اول تشخیص بگیر، حدس نزن** (دو ابزار موجود):
  ```bash
  DISPLAY=:99 python3 deploy/desktop/auto_control.py --once --timeout 40
  DISPLAY=:99 python3 deploy/desktop/signup_email.py --email <ایمیل>
  ```
- **چهار حالتِ جدا:** `domain_rejected` (دامنه رد می‌شود) · `google_redirect` (گوگل → OAuth) ·
  `security_check` (رویِ کپچا گیر کرده) · `needs_verify_email` (رسیده به «ایمیلِ تأیید را بچک»).
- **اگر `checkbox=0` بود، یعنی «قابلِ دیدن نیست»، نه «کپچا نیست».** در ارنا کپچای مودال،
  reCAPTCHA Enterpriseِ **نامرئی** است (۰×۰، چک‌باکس ندارد) و توکن در `g-recaptcha-response` می‌نشیند.
- **اگر توکن نمی‌آید:** علت، بلاکِ شبکه نیست (تنها ۴۰۳ِ صفحه `nextjs-api/model-catalog` است)؛
  یعنی امتیازِ reCAPTCHA کافی نیامده. راه: **انسانِ واقعی با شبکهٔ عادی**، نه «روشِ کلیکِ جدید».
- **هرگز:** سرویسِ حلِ کپچا · پچِ `Element.prototype.attachShadow` (کلادفلر می‌بیند) · دست‌زدنِ
  افزونه‌های WebRTC/حریم‌خصوصی · تغییرِ `start_desktop.sh`.
- **كاملاً:** [`docs/prompts/captcha-login.md`](prompts/captcha-login.md) و درس‌های ۲۰–۲۸ در
  [`docs/experience/bidar.md`](experience/bidar.md).
