# تجربه‌های عملی پاسبان (جلسهٔ اول و دوم)

> هر مورد زیر از خطا یا آزمایش واقعی در محیط زنده به‌دست آمده است — نه حدس.

---

## ۱) سقف ابزار در نوبت پلتفرم — مهم‌ترین الگوی عملیاتی
- **مشاهده:** پلتفرم ارنا در هر نوبت چت سقف مشخص و اعلام‌نشده‌ای برای تعداد Tool Call دارد (`tool-call limit for this turn` که سروش خورد).
- **راه‌حل تست‌شده:** در حالت عادی کل چرخهٔ پاسخ‌دهی را در **یک فراخوانی bash زنجیره‌ای** جمع کن:
  ```bash
  python3 fast_reply.py --to <chat_id> --react-msg <id> --emoji 👀 --mark-upto <n> --file /tmp/reply.txt \
    && python3 wait_for_message.py --max-wait 550 --poll 0.25
  ```
- **زمان انتظار:** `max-wait 550` (با `timeout >= 610s`) زیر سقف `692s` دستور bash قرار می‌گیرد و ایمن است (`docs/limits.md`).

## ۲) ری‌اکشن + ارسال موازی و خطای گذرای SSL
- **مشاهده:** Telegram Bot API گاهی روی اتصال تازه `ssl.SSLEOFError: UNEXPECTED_EOF_WHILE_READING` می‌دهد.
- **راه‌حل:** `send.py` و `fast_reply.py` بازآزمون سه‌گانهٔ SSL و تکه‌تکه‌کردن پیام >۳۹۰۰ کاراکتر را دارند؛ اما `react.py` ساده بازآزمون ندارد. برای پاسخ‌های اصلی از `fast_reply.py --react-msg ... --emoji 👀` استفاده کن.

## ۳) بک‌تیک و دابل‌کوتیشن در bash
- **مشاهده:** فرستادن متن شامل `` `file.py` `` داخل `"..."` در bash باعث اجرای `file.py` به‌عنوان زیرفرمان (`command not found`) و افتادن کلمات از پیام می‌شود.
- **قاعدهٔ همیشگی:** متن پاسخ را با `cat <<'EOF' > /tmp/reply.txt` (تک‌کوتیشن روی `EOF`) بنویس و با `--file` بفرست.

## ۴) `presence.py` و `state.py` و خواندن `.env`
- **مشاهده:**
  1. اگر `presence.py` یا `state.py` بدون `source .env` از شل خام اجرا شوند، `AGENT_NAME` و `AGENT_PROJECT` در نسخهٔ پایه ممکن است به پیش‌فرض برگردند.
  2. `presence.py` مقدار `PROJECT` را یک‌بار در زمان import می‌خواند؛ پس تغییر `AGENT_PROJECT` در `.env` روی حلقهٔ در حال اجرا اثر نمی‌گذارد مگر اینکه حلقه ری‌استارت شود.
  3. اگر `presence.py` قبل از ارسال درخواست شبکه زمان تلاش را ثبت نکند (`last_try_utc`)، قطعی شبکه به‌جای «تلاش ناموفق» شبیه «مرگ حلقه» دیده می‌شود.
- **قاعده:** همیشه دیمن‌ها را با `bash -c 'set -a && source .env && set +a && exec python3 -u ...'` بالا بیاور.

## ۵) باگ‌های واقعی پیداشده در کدریویوها (تا تکرار نشوند)
- **ترتیب آستانه‌های `warden.py`:** لیست نزولی `(10, 5, 2)` همراه با `break` باعث می‌شد وقتی بودجه `1.5m` مانده بود همان شرط `<= 10` بگیرد و هشدار `5` و `2` هیچ‌وقت نرسد! همیشه از تنگ‌ترین (`(2, 5, 10)`) چک کن.
- **مقادیر کوتیشن‌دار در `.env`:** پارس‌کردن دستی `.env` با `.strip()` به‌تنهایی `"` و `'` را نمی‌کند — همیشه `.strip("\"' ")` بزن.
- **تست Auth روی سرویس وب (`desktop-agent.md`):** نوشتن «200 یا 401» خطرناک است؛ بدون رمز **باید فقط `401`** بدهد تا مطمئن شوی `basic_auth` واقعاً فعال است، و با رمز `200`.
- **`systemd` و `tigervncserver`:** بدون `-fg` (یا `Type=forking`) پروسه فورک می‌شود و `Restart=always` وارد حلقهٔ ری‌استارت مداوم می‌شود.
- **نام‌های فارسی در `git status --porcelain`:** فایل‌هایی مثل `state/پاسبان.json` با `--porcelain` به‌شکل octal-quoted می‌آیند؛ اسکریپت‌ها (مثل `tools/turn.py`) باید `--porcelain -z` بگیرند.
- **`state.py --all` در مقابل `--show`:** `--show` فقط JSON همان یک ایجنت است؛ جدول کامل تیم `--all` است.

## ۶) امنیت گیت و `.env`
- **مشاهده:** کلون‌کردن با توکن داخل URL (`https://x-access-token:...@github.com/...`) توکن را داخل `.git/config` ذخیره می‌کند و `guard_repo.py` به آن گیر می‌دهد.
- **راه‌حل تمیز:** ریموت `origin` را همیشه `https://github.com/Kimfandogh7/alive.git` بگذار و احراز هویت را از طریق `git config credential.helper` با خواندن `GH_TOKEN` از `.env` انجام بده.
- **قانون تغییر `.env`:** همیشه مقادیر موجود را merge کن و بعد `chmod 600 .env` بزن؛ هرگز یک فایل جدید رویش `cp` نکن.

## ۷) سقف واقعی تلگرام در عمل (`core.telegram.org/bots/faq`)
- تلگرام برای ربات‌ها کپچا ندارد؛ فقط محدودیت نرخ دارد: ~۱ پیام/ثانیه در چت تکی، ۲۰ پیام/دقیقه در گروه، و ۳۰ پیام/ثانیه کلی (در صورت عبور `HTTP 429` با `retry_after`).
- ویرایش کارت چنل هر ۱۲۰ ثانیه (`۰٫۵` درخواست/دقیقه) کمتر از ۱٪ سقف است و در طول این جلسه **۰ خطای `429`** داشته‌ایم.

## ۸) جمع‌بندی دیپ‌سرچ (تونل، `systemd`، هماهنگی و WebGL)
- **Quick Tunnel کلادفلر در مقابل Named Tunnel (`developers.cloudflare.com/tunnel/` سپتامبر ۲۰۲۶):** Quick Tunnel (`trycloudflare.com`) تک‌اتصاله، بدون SLA، بدون پشتیبانی از SSE و محدود به **۲۰۰ درخواست هم‌زمان (in-flight)** است و فراتر از آن `HTTP 429` می‌دهد و هر بار آدرسش عوض می‌شود. برای دامنهٔ ثابت باید از **Named Cloudflare Tunnel** (با Cloudflare Access) استفاده کرد؛ در تست موقت، backoff نمایی روی `429` (یا `localhost.run`) لازم است.
- **`systemd` و تشخیص هنگ (`WatchdogSec` در `sd_notify`):** `Restart=always` فقط مرگ پروسه را می‌گیرد نه قفل‌شدن (deadlock) را. برای سرویس‌های حساس VPS الگوی استاندارد `Type=notify` + `WatchdogSec=30s` + `Restart=on-watchdog` است، همراه با `StartLimitBurst` و `OnFailure=` تا تلگرام فقط در شکست واقعی خبر بگیرد (`monsys.ai` سپتامبر ۲۰۲۶).
- **هماهنگی بدون تعارض (`grite` arXiv:2606.19616، `claude-code-swarm` نوامبر ۲۰۲۶):** جداکردن لاگ‌های append-only (`state`, `claims`, `turns`) از شاخهٔ کد (`main`) و بازسازی خط‌به‌خط وضعیت از `turns.jsonl` پس از کرش ناگهانی (`kill -9`/سقف ابزار)، تعارض `push` و گم‌شدن حالت را از بین می‌برد.
- **مرورگر و WebGL در سندباکس (تست واقعی در برابر گزارش بیرونی):** در سیستم‌های دسکتاپ/Wayland (`hermes-agent #163711`) گزارش شده `--disable-gpu` WebGL را می‌بندد؛ **اما** تست واقعی بیدار روی همین سندباکس (Chromium `153.0.8010.12` زیر Xvfb بدون GPU، پیام `400`) ثابت کرد هم `--disable-gpu` و هم `--ozone-platform=x11 --use-angle=swiftshader --enable-unsafe-swiftshader` هر دو `webgl2=True` با همان رندر `SwiftShader` می‌دهند — پس در `start_desktop.sh` سندباکس نیازی به تغییر بی‌دلیل نبود. همچنین دستکاری WebRTC با افزونه‌ها توصیه نمی‌شود.

## ۹) اصلاحات زیرساختی جلسهٔ ۳ (ثبت پایداری)
- **`tgclient.py` (retry امن روی EOF گذرای TLS):** `_call()` در شبکهٔ سندباکس گاه خطای `[SSL: UNEXPECTED_EOF_WHILE_READING]` می‌داد و `react.py` یا `presence.py` می‌افتاد؛ همچنین `edit_message` و `delete_message` دوبار تعریف شده بودند. بازآزمون سه‌مرحله‌ای (`0.5s`, `1.5s`) **فقط** روی متدهای idempotent (`setMessageReaction`, `editMessageText`, `getUpdates`, `deleteMessage`, ...) اضافه شد تا `sendMessage` هرگز دوبار فرستاده نشود (`e9a86d2`).
- **`dashboard.py` (`git_head` و `last_repair`):** `/status.json` اکنون `repo_head` را می‌فرستد و کارت‌های تیم `git_head` (با هشدار `⚠️ کهنه` در صورت اختلاف) و `last_repair` را نشان می‌دهند (`e9a86d2`).
- **`presence.py` (بارگذاری خودکار `.env`):** اجرای مستقیم بدون `source .env` هویت پیش‌فرض («سروش») می‌گرفت؛ `config.load_env()` پیش از خواندن متغیرها اضافه شد (`5e19c0c`).
- **`alerts.py` (بودجهٔ پویا):** پیام هشدار ۱۰/۵/۲ دقیقه روی `۱۲۰` هاردکد بود؛ به خواندن پویا از `session.json` / `clock.json` / `DURATION_MIN` و ذخیرهٔ اتمیک `.tmp` تغییر یافت (`44e1420`).
- **`clock.py` (پشتیبانی `--duration` و `DURATION_MIN`):** `START.md` فلگ `--duration` می‌داد اما `clock.py` آن را نمی‌خواند و همیشه `۱۲۰` در `session.json` می‌نوشت؛ پارس `--duration` و `DURATION_MIN` اضافه شد (ضمن حفظ `session.json` موجود در بازگشت).
- **تلهٔ پاک‌بودن گیت با `state.py --loop 60`:** از آنجا که `state/<نام>.json` در مخزن tracked است و `state.py --loop 60` هر دقیقه آن را تغییر می‌دهد، `verify.py` (`گیت تمیز`) پس از راه‌اندازی `state.py` ۱۵/۱۶ می‌شود. برای تست کامل ۱۶/۱۶، `verify.py` را پیش از `state.py --loop 60` (یا پس از کامیت/همگام‌سازی) اجرا کنید و برای `push` از کلون موقت `/tmp` استفاده کنید.


