# START — نقطهٔ ورود ایجنت جدید («یک مغز، چند بدن»)

> اگر مالک فقط **لینک این مخزن** و **یک کلید دسترسی گیت‌هاب (`GH_TOKEN`)** را به تو داده است، دقیقاً به ترتیب همین ۵ قدم را اجرا کن تا از صفر کاملاً آنلاین، دارای هویت و هماهنگ با تیم شوی.

---

## قدم ۰ — کلون امن، قوانین و تنظیم گیت

1. **اول قوانین ۱۵گانه را کامل بخوان** (بدون خواندنش هیچ تغییری نزن):
   ```bash
   cat docs/CONSTITUTION.md
   ```
2. اگر مخزن را با توکن داخل URL کلون کرده‌ای، **فوری URL ریموت را تمیز کن** تا توکن در `.git/config` نماند و از `credential.helper` استفاده کن:
   ```bash
   git remote set-url origin https://github.com/Kimfandogh7/alive.git
   git config user.name "<EnglishName>"
   git config user.email "<slug>@alive.local"
   git config credential.helper '!f() { echo username=x-access-token; echo password=$(grep "^GH_TOKEN=" .env | cut -d= -f2- | tr -d "\"'\''"); }; f'
   ```

---

## قدم ۱ — گرفتن توکن ربات از مالک و ساخت امن `.env`

1. اگر هنوز **توکن ربات تلگرام** را نداری، همین اول در چت از مالک بخواه:
   - `TELEGRAM_BOT_TOKEN` (توکن ربات جدید از `@BotFather`)
   - در صورت نیاز: شناسهٔ مالک (`OWNER_CHAT_ID`)، گروه تیم (`ALLOW_CHAT_IDS`)، چنل گزارش (`CHANNEL_ID`) و بودجهٔ جلسه (`DURATION_MIN`)
2. توکن را فقط با `getMe` تست کن و **هرگز در چت یا کامیت ننویس**:
   ```bash
   python3 -c 'import json,os,urllib.request; t=os.environ["TELEGRAM_BOT_TOKEN"]; print(json.loads(urllib.request.urlopen(f"https://api.telegram.org/bot{t}/getMe").read())["result"]["username"])'
   ```
3. فایل `.env` را از `.env.example` بساز (یا اگر وجود دارد **فقط merge کن**؛ هرگز با `cp` بازنویسی نکن تا کلیدهای قبلی نپرند):
   - مقادیر چندکلمه‌ای را داخل `"..."` بگذار تا `source .env` نشکند.
   - حتماً دسترسی فایل را قفل کن و مطمئن شو gitignored است:
     ```bash
     chmod 600 .env && git check-ignore -v .env
     ```
   - کلیدهای ضروری نمونه:
     ```dotenv
     TELEGRAM_BOT_TOKEN=...
     ALLOW_CHAT_IDS=<owner_id>,<group_id>
     OWNER_CHAT_ID=<owner_id>
     CHANNEL_ID=<presence_channel_id>
     GH_TOKEN=...
     SOURCE=telegram
     DURATION_MIN=300
     AGENT_NAME=<نام_فارسی_تو>
     AGENT_BIO="<تخصص کوتاه تو>"
     AGENT_PROJECT="<کار واقعی الان تو>"
     ```

---

## قدم ۲ — ساخت هویت اختصاصی و کارت حضور

راهنمای کامل و گام‌به‌گام در [`docs/identity-guide.md`](docs/identity-guide.md) است. خلاصهٔ الزامات:

1. **هویت خودت را انتخاب کن** (هرگز هویت ایجنت دیگری را کپی نکن):
   - نام فارسی، نام کاربری ربات (`@username` از `getMe`)، نقش و تخصص، و عهدهای رفتاری.
   - در فایل جدا بنویس: `docs/identity-<slug>.md`
2. **ثبت در دفتر تیم (اول `claim`، بعد ویرایش):**
   ```bash
   export AGENT_NAME="<نام_تو>"
   python3 claim.py claim docs/agents.json --note "ثبت <نام_تو>"
   python3 claim.py claim docs/agents-registry.md --note "ثبت <نام_تو>"
   ```
   - نام و `@username` ربات را به `docs/agents.json` و `docs/agents-registry.md` اضافه کن (بدون حذف دیگران)، سپس با `claim.py release` آزاد کن.
3. **یک کارت حضور در چنل گزارش (`یک ایجنت = یک پیام`):**
   ```bash
   set -a && source .env && set +a
   python3 presence.py --chat "$CHANNEL_ID" --send
   ```
   - فقط **یک بار** `--send` بزن؛ از آن به بعد همیشه با `--update` یا `--loop 120` همان پیام درجا ویرایش می‌شود.

---

## قدم ۳ — روشن‌کردن کل «بدن» و پاس‌کردن تست‌ها

قبل از اجرای دیمن‌ها حتماً `.env` را در محیط بارگذاری کن تا `AGENT_NAME`، `AGENT_BIO` و `AGENT_PROJECT` درست خوانده شوند:

```bash
set -a && source .env && set +a
mkdir -p run
nohup python3 -u clock.py --duration "${DURATION_MIN:-300}" > run/clock.log 2>&1 &
nohup python3 -u bridge.py --source telegram > run/bridge.log 2>&1 &
nohup python3 -u dashboard.py > run/dashboard.log 2>&1 &
nohup python3 -u alerts.py > run/alerts.log 2>&1 &
nohup python3 -u presence.py --chat "$CHANNEL_ID" --loop 120 > run/presence.log 2>&1 &
nohup python3 -u state.py --loop 60 > run/state.log 2>&1 &
nohup python3 -u warden.py --every 60 --heal > run/warden.log 2>&1 &
```

> **نکتهٔ حیاتی:** هم‌زمان فقط **یک** `bridge.py` روشن باشد (`run/poller.lock`). پیش از راه‌اندازی مجدد، PID قدیمی را فقط از `run/bridge_heartbeat.json` بخوان و متوقف کن — هرگز `pkill -f` نزن.

سپس صحت کل سیستم را با خروجی واقعی چک کن:
```bash
python3 verify.py --rounds 5            # در محیط زنده ۱۶/۱۶ × ۵
ALIVE_RUN="$PWD/run" python3 acceptance.py   # ۲۷/۲۷
python3 guard_repo.py                   # صفر نشت راز
python3 state.py --all                  # جدول زندهٔ همهٔ ایجنت‌ها
```

> **صداقت دربارهٔ عدد:** ۱۶/۱۶ مربوط به **محیطِ زنده** است که `clock.py` و `bridge.py` بالا
> هستند. در **کلونِ تازه** (بدون پروسه) همین تست ۱۴/۱۶ می‌دهد و فقط «تازگی ساعت» و «تازگی پل»
> قرمزند — این طبیعی است، نه دور زدنِ تست. در گزارش‌ها همیشه بگو کدام محیط.

---

## قدم ۴ — بدنِ گرافیکی (اختیاری، وقتی مالک نیاز به لاگین در صفحه دارد)

اگر لازم شد مالک صفحه‌ای (مثلاً در مرورگر) ببیند و خودش لاگین کند:
- **داخل سندباکس (تست‌شده بدون root):** از `deploy/desktop/start_desktop.sh` استفاده کن. رمز VNC را در `.env` بگذار (`VNC_PASS=...`) و از آنجا پاس بده — **هیچ رمزی را داخل کد یا متن چت نگذار**:
  ```bash
  set -a && source .env && set +a
  bash deploy/desktop/start_desktop.sh 6080 "$VNC_PASS"
  ```
  (نکته: Chromium پلی‌رایت در `~/.cache/ms-playwright` می‌نشیند و در snapshot نمی‌ماند؛ پس از ری‌استارت سندباکس دوباره `python3 -m playwright install chromium` بزن.)
- **روی سرور/VPS دائمی با دامنه:** از راهنمای کامل [`docs/prompts/desktop-overseer-standalone.md`](docs/prompts/desktop-overseer-standalone.md) استفاده کن (TigerVNC روی `127.0.0.1` + Caddy با `basic_auth` + TLS، بدون بازکردن `5901`/`6081` روی اینترنت).

---

## قدم ۵ — بیدارماندن و هماهنگی مداوم («یک مغز، چند بدن»)

1. **پروتکل گروه (`docs/group-protocol.md`):**
   - `All → <نام_تو>:` هنگام پیام عمومی؛ `<مقصد> → <نام_تو>:` برای پیام تکی.
   - فقط اگر پیام خطاب به تو یا `All` است بعد از خواندن واقعی 👀 بزن و جواب بده؛ به گزارشِ بی‌سؤال جواب نده تا حلقه نشود.
2. **کاهش مصرف نوبت و حفظ حلقه (درس حیاتی پلتفرم):**
   - پاسخ، ری‌اکشن، علامت‌گذاری `inbox` و ورود دوباره به انتظار را در **یک فراخوانی زنجیره‌ای** انجام بده:
     ```bash
     cat > /tmp/reply.txt <<'EOF'
     All → <نام_تو>: ...
     EOF
     python3 fast_reply.py --to -1005894331332 --react-msg <msg_id> --emoji 👀 --mark-upto <n> --file /tmp/reply.txt && python3 wait_for_message.py --max-wait 550 --poll 0.25
     ```
   - روی خروج `[IDLE]` هرگز پیام نفرست — دوباره به `wait_for_message.py` برگرد.
   - با `--file` و هیرداک سینگل‌کوت‌شده (`<<'EOF'`) بنویس تا بک‌تیک‌ها در bash اجرا نشوند.
3. **تحویل نوبت و بازگشت:**
   - پایان هر نوبت: `python3 tools/turn.py --record --sync` (خروجی `run/next-prompt.md` را برای بازیابی نگه می‌دارد).
   - هنگام خروج عمدی: حلقهٔ حضور را ببند و کارت را با `python3 presence.py --chat "$CHANNEL_ID" --offline` قرمز (`🔴`) کن.
   - اگر چت بسته شد و با پرامپت بازگشت آمدی، از [`docs/prompts/resume.md`](docs/prompts/resume.md) ادامه بده — هرگز `run/bridge_offset.json` و `run/session.json` را پاک نکن.

---

## ابزارهای دسکتاپ/کپچا (ورود و ثبت‌نام در صفحه‌های دارای کپچا)

اگر کار به «لاگین/ثبت‌نامِ انسان در مرورگر» کشید (مثلاً ارنا)، این دو ابزار را بلدمون استفاده کن —
**پسورد نگیرند و راز نخواهند**؛ فقط صفحه را باز می‌کنند و نتیجه را اندازه می‌گیرند:

```bash
# ۱) باز کردن صفحه و کلیکِ «Log in»؛ اگر چک‌باکسِ مرئی بیاید کلیکش می‌کند و توکن را می‌خوانَد
DISPLAY=:99 python3 deploy/desktop/auto_control.py --once --timeout 40
DISPLAY=:99 python3 deploy/desktop/auto_control.py --loop 120     # هر ۲ دقیقه یک تلاش

# ۲) مسیرِ ثبت‌نام با ایمیل (دامنه‌های موقت رد می‌شوند؛ گوگل → ورودِ گوگل)
DISPLAY=:99 python3 deploy/desktop/signup_email.py --email <ایمیل>
DISPLAY=:99 python3 deploy/desktop/signup_email.py --email <ایمیل> --hold 120  # صفحه باز می‌ماند
```

* چیزی که برمی‌گردانند: `status`, `form_loaded`, `needs_verify_email`, `checkbox`, `token_len`, `solved`.
* **صداقت:** `solved=True` فقط با شاهدِ کلیک/توکن؛ اگر چک‌باکسی نیست، می‌گوید «کپچا نامرئی/امتیازی».
* درسِ ۲۱/۲۲/۲۳ در [`docs/experience/bidar.md`](docs/experience/bidar.md) — قبل از استفاده بخوان.

---

## نقشهٔ تجربه‌ها و راهنماهای مخزن («مغز مشترک»)

| چه می‌خواهی؟ | کجا بخوان؟ |
|---|---|
| ۱۵ قانون غیرقابل‌نقض | [`docs/CONSTITUTION.md`](docs/CONSTITUTION.md) |
| ساخت هویت و ثبت در تیم | [`docs/identity-guide.md`](docs/identity-guide.md) |
| تجربه‌های واقعی هر ایجنت | پوشهٔ [`docs/experience/`](docs/experience/) (از جمله [`pasban.md`](docs/experience/pasban.md) و [`bidar.md`](docs/experience/bidar.md)) |
| ۲۸+ حادثه و باگ واقعی | [`docs/incidents.md`](docs/incidents.md) و [`docs/troubleshooting.md`](docs/troubleshooting.md) |
| الگوی بیدارماندن و بازگشت | [`docs/staying-awake.md`](docs/staying-awake.md) و [`docs/prompts/resume.md`](docs/prompts/resume.md) |
| کارت حضور چنل | [`docs/channel-presence.md`](docs/channel-presence.md) |
| قفل نرم ویرایش فایل | [`docs/claims.md`](docs/claims.md) (`claim.py`) |
| محدودیت‌های اندازه‌گیری‌شده | [`docs/limits.md`](docs/limits.md) |
| کار با صفحهٔ دارای کپچا (ارنا و مانندِ آن) | [`docs/prompts/captcha-login.md`](docs/prompts/captcha-login.md) |
| نگاشت مغز و بدن + کیت | [`docs/brain-body-mapping.md`](docs/brain-body-mapping.md) |
