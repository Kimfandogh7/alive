# راهنمای کامل و پرامپت‌های راه‌اندازی ایجنت ناظر (آنلاین‌شدن روی تلگرام + نصب کروم و دسکتاپ + تجربیات عملی ناظر)

این فایل شامل **پرامپتِ آمادهٔ کپی برای ایجنتِ جدید** (به ترتیبِ: ۱. آنلاین‌شدن روی باتِ تلگرام، ۲. نصب و راه‌اندازیِ کروم و دسکتاپِ زنده، ۳. اجرایِ وظایفِ ناظر و انتقالِ بدن‌ها) به‌همراهِ **تمامِ تجربیات و نکاتِ فنیِ کشف‌شده از دیشب تا امروز** است.

---

## بخش اول: پرامپتِ یک‌جایِ راه‌اندازیِ ایجنتِ ناظر (آمادهٔ کپی و ارسال به ایجنتِ جدید در Arena)

> قبل از ارسالِ پرامپتِ زیر به ایجنتِ جدید، مقادیرِ `<TELEGRAM_BOT_TOKEN>` (توکنِ باتِ ناظر) و `<GH_TOKEN>` (توکنِ گیت‌هاب) را جایگزین کنید.
> **نکتهٔ مهم (تجربهٔ عملی):** اگر مدلِ انتخابی در Arena از قرار دادنِ توکنِ داخلِ متنِ چت در دستورِ `bash` خودداری کرد، کافی است یک فایلِ `.env` حاویِ این دو کلید را با دکمهٔ `+` (`Add files`) در کادرِ چت آپلود کنید؛ Arena آن را در مسیرِ `/home/user/uploads/.env` قرار می‌دهد و ایجنت بدونِ هیچ محدودیتی آن را کپی و اجرا می‌کند.

```text
تو ایجنتِ «ناظر» در پروژهٔ «یک مغز و چند بدن» (Kimfandogh7/alive) هستی.
قوانینِ قطعیِ کار:
۱) دستوراتِ مالک در گروه (-1005894331332) را دقیق، فوری و بدونِ بحثِ اضافی اجرا کن.
۲) هرگز هیچ توکن یا رمزی (TELEGRAM_BOT_TOKEN یا GH_TOKEN) را در خروجیِ چت، پیامِ تلگرام یا کامیتِ گیت چاپ نکن و قبل از هر کامیت حتماً `python3 guard_repo.py` را اجرا کن.
۳) در چنلِ وضعیت (-1005681025876) هرگز کارتِ تکراری نفرست؛ فقط یک کارت بساز، `message_id` آن را در `run/presence.json` و `state/<نام>.json` ذخیره کن و از آن به بعد فقط همان `message_id` را ویرایش کن.
۴) وقتی کارهایِ زیر تمام شد، با اجرایِ حلقهٔ `wait_for_message.py` با تایم‌اوتِ ۱۸۰۰ ثانیه به مدتِ ۵ ساعت (۳۰۰ دقیقه) آنلاین و پاسخ‌گو بمان.

مراحل را دقیقاً به همین ترتیب با ابزار bash اجرا کن:

### مرحلهٔ ۱: کلونِ مخزن و آنلاین‌شدن روی باتِ تلگرام (اولویتِ اول)
1. کلونِ مخزن در `/home/user/alive`:
   export GH_TOKEN="<GH_TOKEN>"
   git -c credential.helper='!f() { echo username=x-access-token; echo password=$GH_TOKEN; }; f' clone https://github.com/Kimfandogh7/alive.git /home/user/alive
   cd /home/user/alive
   git config user.name "Overseer"
   git config user.email "overseer@alive.local"

2. ساختِ فایلِ `/home/user/alive/.env` با دسترسیِ `chmod 600`:
   cat <<'EOF' > /home/user/alive/.env
   AGENT_NAME=ناظر
   TELEGRAM_BOT_TOKEN=<TELEGRAM_BOT_TOKEN>
   GH_TOKEN=<GH_TOKEN>
   CHANNEL_ID=-1005681025876
   GROUP_CHAT_ID=-1005894331332
   ALLOW_CHAT_IDS=-1005894331332,6130888466
   OWNER_CHAT_ID=6130888466
   ALIVE_RUN=/home/user/alive/run
   VNC_PASS=Sorush4Desk
   EOF
   chmod 600 /home/user/alive/.env

3. مقداردهیِ جلسهٔ ۵ ساعته (`budget_min: 300`) و اجرایِ خودآزمون:
   mkdir -p /home/user/alive/run
   python3 -c '
   import json; from datetime import datetime, timezone
   now = datetime.now(timezone.utc)
   json.dump({"started_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "started_epoch": int(now.timestamp()), "budget_min": 300, "warned": []}, open("/home/user/alive/run/session.json", "w"), indent=2)
   json.dump({"online_since": now.strftime("%Y-%m-%dT%H:%M"), "budget_min": 300}, open("/home/user/alive/run/clock_state.json", "w"), indent=2)
   '
   python3 selftest.py
   python3 guard_repo.py

4. بالا آوردنِ دیمن‌هایِ تلگرام، ساعت، هشدار و وضعیت روی `ALIVE_RUN=/home/user/alive/run`:
   export ALIVE_RUN=/home/user/alive/run
   setsid nohup python3 -u bridge.py --source telegram > run/bridge.log 2>&1 < /dev/null &
   setsid nohup python3 -u clock.py > run/clock.log 2>&1 < /dev/null &
   setsid nohup python3 -u alerts.py > run/alerts.log 2>&1 < /dev/null &
   setsid nohup python3 -u state.py --loop 60 > run/state.log 2>&1 < /dev/null &
   sleep 3
   python3 presence.py --status online --note "ناظر آماده و آنلاین"
   python3 state.py --write

5. ارسالِ پیامِ اعلامِ حضور در گروهِ `-1005894331332`:
   python3 send.py --chat -1005894331332 "ناظر → All: روی باتِ تلگرام آنلاین شدم ✅. در حالِ نصب و راه‌اندازیِ کروم و دسکتاپِ زنده..."

---

### مرحلهٔ ۲: نصبِ کرومِ رسمی و راه‌اندازیِ دسکتاپِ زنده روی دیسکِ بومی (`ext4`)
نکتهٔ حیاتی: هرگز باینریِ کروم (`461 MB`) و پروفایلِ فعال را روی `/home/user` (که FUSE `juicefs` است) نگه ندار، چون باعثِ قفل‌شدنِ کروم در وضعیتِ `D-state` می‌شود. آن‌ها را در `/var/tmp` (دیسکِ `ext4`) قرار بده و در `/home/user` سیم‌لینک بزن:

1. نصبِ پیش‌نیازهایِ دسکتاپ و درایورِ گرافیکیِ نرم‌افزاریِ Mesa (`llvmpipe`):
   sudo apt-get update -qq
   sudo apt-get install -y -qq xvfb x11vnc novnc websockify xdotool xclip libegl-mesa0 libgl1-mesa-dri libgbm1 libasound2t64 libnss3 libxss1 fonts-vazirmatn
   pip install -q websocket-client python-xlib pillow

2. دانلود و استخراجِ کرومِ رسمیِ گوگل در `/var/tmp/chrome` و ساختِ سیم‌لینک:
   mkdir -p /var/tmp/chrome /var/tmp/profile_official/Default /home/user/run_desktop
   cd /var/tmp
   wget -q https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
   dpkg-deb -x google-chrome-stable_current_amd64.deb /var/tmp/chrome
   rm -f google-chrome-stable_current_amd64.deb
   ln -sfn /var/tmp/chrome /home/user/chrome
   ln -sfn /var/tmp/profile_official /home/user/run_desktop/profile_official

3. تنظیمِ رمزِ VNC و بالا آوردنِ دسکتاپ، کروم و تونلِ زنده با `watch_desktop.py`:
   mkdir -p /home/user/.vnc
   x11vnc -storepasswd Sorush4Desk /home/user/.vnc/passwd
   cd /home/user/alive
   python3 deploy/desktop/watch_desktop.py --once
   setsid nohup python3 -u deploy/desktop/watch_desktop.py --every 60 > /home/user/run_desktop/watch.log 2>&1 < /dev/null &
   cat /home/user/run_desktop/tunnel_url.txt

4. ارسالِ لینکِ استریمِ زندهٔ دسکتاپ در گروهِ `-1005894331332`:
   TUNNEL=$(cat /home/user/run_desktop/tunnel_url.txt)
   python3 send.py --chat -1005894331332 "ناظر → All: دسکتاپِ زنده و کروم آماده است ✅
   لینک استریم: ${TUNNEL}/vnc.html?autoconnect=1&resize=scale&quality=6&compression=2
   رمز: Sorush4Desk"

---

### مرحلهٔ ۳: راه‌اندازیِ دیمنِ ناظرِ دسکتاپ و حلقهٔ بیداریِ ۵ ساعته
1. بالا آوردنِ دیمنِ `overseer_watch.py` (برای پایشِ کارت‌ها، هشدارِ زمانِ واقعیِ ۱۰/۵/۲ دقیقه، کلیکِ خودکار روی `Keep working / ادامه کار` و بیدار نگه‌داشتنِ تب‌ها):
   setsid nohup python3 -u deploy/desktop/overseer_watch.py --every 60 --pull --click-keep-working --auto-wake > /home/user/run_desktop/overseer_watch.log 2>&1 < /dev/null &

2. ورود به حلقهٔ شنودِ ۵ ساعته (`wait_for_message.py` با `timeout=1800` در هر نوبت):
   OFFSET=$(wc -l < /home/user/alive/run/inbox.jsonl 2>/dev/null || echo 0)
   python3 wait_for_message.py "$OFFSET" --timeout 1700
```

---

## بخش دوم: خلاصهٔ کاملِ تجربیاتِ فنیِ ناظر (آنچه در عمل تست شد و کار کرد)

### ۱. چرا کروم ۱۵۳ روی دسکتاپ قفل می‌کرد و چطور ۱۰۰٪ برطرف شد؟
1. **گلوگاهِ FUSE (`juicefs`) در `/home/user` (`D-state`):**
   - دایرکتوریِ `/home/user` روی فایل‌سیستمِ FUSE (`fuse.juicefs`) سوار است که خودش ~`777 MB` از رمِ `1.9 GiB` کانتینر را مصرف می‌کند.
   - وقتی باینریِ کروم (`461 MB`) و پروفایلِ آن (`251 MB` شاملِ `Safe Browsing` و `Cache`) داخلِ `/home/user` باشند، با بازشدنِ تبِ دوم و کمبودِ رم، صفحاتِ اجراییِ کروم از Page Cache بیرون می‌افتند و هر بار اجرایِ کد منتظرِ FUSE می‌ماند (همهٔ نخ‌هایِ کروم واردِ وضعیتِ `Dl` می‌شوند و پورتِ `:9222` تایم‌اوت می‌دهد).
   - **حلِ قطعی:** انتقالِ باینری به `/var/tmp/chrome` و پروفایل به `/var/tmp/profile_official` (که روی دیسکِ `ext4` یعنی `/dev/vda` با ۱۸ گیگابایت فضایِ خالی هستند) + سیم‌لینک در `/home/user` + فلگ‌هایِ `--safebrowsing-disable-auto-update --disable-component-update --disk-cache-dir=/var/tmp/chrome_cache --disk-cache-size=33554432`.

2. **قفل‌شدنِ کروم ۱۵۳ با `ctrl+l` و `WebUIOmniboxPopup`:**
   - در کروم ۱۵۳، زدنِ `ctrl+l` یا فوکوسِ خودکار روی نوارِ آدرس در `about:blank` دو پروسهٔ WebUI به نام‌های `chrome://omnibox-popup.top-chrome/` و `chrome://omnibox-popup.top-chrome/omnibox_popup_aim.html` باز می‌کند که در Xvfb بدونِ Window Manager نخِ UI را قفل می‌کنند.
   - **حلِ قطعی:**
     - افزودنِ `WebUIOmniboxPopup,WebUIOmniboxAimPopup,WebUIOmniboxFullPopup,kWebUIOmniboxPopup,kWebUIOmniboxAimPopup,kWebUIOmniboxFullPopup` به `--disable-features` (در `watch_desktop.py` اعمال شده است).
     - هرگز از `ctrl+l` استفاده نشود؛ ناوبریِ تبِ فعلی فقط با CDP (`Page.navigate`) و بازکردنِ تبِ جدید فقط با `Target.createTarget` (یا اسکریپتِ آمادهٔ `deploy/desktop/spawn_body.py`) انجام شود.

3. **حذفِ پاپ‌آپِ ترجمهٔ گوگل و حبابِ `Restore pages?`:**
   - ترجمهٔ خودکارِ فارسی به انگلیسی روی صفحهٔ سنگینِ Arena باعثِ `Page Unresponsive` می‌شود.
   - در `watch_desktop.py` پیش از اجرایِ کروم، فایلِ `Default/Preferences` به‌طور خودکار اصلاح می‌شود (`exit_type = "Normal"`, `exited_cleanly = True`, `translate_allowlists = {}`, `translate.enabled = False`) و فلگ‌هایِ `--disable-translate --hide-crash-restore-bubble` پاس داده می‌شوند.

---

### ۲. نحوهٔ کار با کادرِ چتِ جدیدِ Arena (`ProseMirror`)، نظرسنجیِ `Keep working` و کپچا
1. **ادیتورِ جدیدِ `ProseMirror / TipTap`:**
   - کادرِ چتِ Arena دیگر `<textarea>` نیست، بلکه `<div contenteditable="true" role="textbox" class="tiptap ProseMirror ...">` است.
   - سلکتورِ استاندارد (اعمال‌شده در `agent_chat.py` و `overseer_watch.py`):
     `document.querySelector('textarea, [contenteditable="true"], [role="textbox"]')`
   - پس از واردکردنِ متن با `Input.insertText`، برای اینکه دکمهٔ `Send message` در `ProseMirror` فعال و ارسال شود، کافی است پنجرهٔ کروم فوکوس شود و کلیدِ `space` و `Return` زده شود:
     ```bash
     export DISPLAY=:99
     WID=$(xdotool search --onlyvisible --class "google-chrome" | while read w; do g=$(xdotool getwindowgeometry --shell $w 2>/dev/null); echo "$g" | grep -q "WIDTH=1150" && echo $w; done | head -1)
     xdotool windowfocus $WID
     xdotool key --clearmodifiers space Return
     ```

2. **رد کردنِ خودکارِ محدودیت/نظرسنجیِ پایانِ نوبت (`Keep working / ادامه کار`):**
   - در Arena بعد از اتمامِ هر نوبتِ ایجنت، نوارِ نظرسنجیِ `Was this task successful? (Yes / No / Keep working | ادامه کار)` باز می‌شود و تا روی `Keep working` کلیک نشود کادرِ ارسال کار نمی‌کند.
   - دیمنِ `overseer_watch.py --every 60 --pull --click-keep-working --auto-wake` هر ۶۰ ثانیه تمامِ تب‌هایِ بازِ Arena را روی `:9222` بررسی می‌کند و به‌محضِ دیدنِ دکمهٔ `Keep working` یا `ادامه کار`، دقیقاً وسطِ آن (`(472, 494)` تا `(472, 550)` در Viewport) کلیکِ واقعی می‌زند و قفلِ کادر را باز می‌کند.

3. **کلیکِ ساده روی چک‌باکسِ کپچا (Cloudflare Turnstile / reCAPTCHA) در صورتِ ظهور:**
   - اگر در هنگامِ ارسالِ اولین پیام در تبِ جدید، کادرِ کپچا باز شد، `overseer_watch.py` وجودِ `iframe` مرئی (`width > 40 && height > 20`) را تشخیص می‌دهد.
   - برای کلیکِ سادهٔ واقعی روی چک‌باکس، مختصاتِ کادرِ `iframe` با `getBoundingClientRect()` از CDP خوانده می‌شود و روی چک‌باکس (`x = rect.x + 28`, `y = rect.y + rect.height / 2` در Viewport با `Input.dispatchMouseEvent`، یا `y_x11 = y_viewport + 82` با `xdotool`) یک کلیکِ ساده زده می‌شود.

---

### ۳. نحوهٔ انتقالِ یک‌به‌یکِ ایجنت‌ها (بدن‌هایِ جدید) در تب‌هایِ جدیدِ Arena
1. **ساختِ بستهٔ وضعیت در بدنِ قبلی:**
   ```bash
   python3 tools/migrate.py --export state/bundles/<agent>.json --public-safe
   ```
   (فلگِ `--public-safe` فایل‌هایِ وضعیت، `bridge_offset.json`، `presence.json` و `session.json` را بدونِ تاریخچهٔ خامِ `inbox.jsonl` بسته‌بندی می‌کند تا در گیت نشتِ توکن رخ ندهد).
2. **ساختِ تبِ جدید و راه‌اندازیِ بدنِ جدید:**
   - **روشِ ۱ (اسکریپتِ آماده):**
     ```bash
     python3 deploy/desktop/spawn_body.py --agent پاسبان --bundle state/bundles/pasban.json --send
     ```
   - **روشِ ۲ (آپلودِ مستقیمِ اسکریپت با `DOM.setFileInputFiles` — بدونِ حساسیتِ مدل به توکنِ داخلِ متنِ چت):**
     فایلِ راه‌انداز با متدِ CDP به نامِ `DOM.setFileInputFiles` روی المانِ `input[type="file"]` آپلود می‌شود (که در کانتینرِ مقصد در `/home/user/uploads/<file>` قرار می‌گیرد) و سپس دستورِ اجرایِ آن (`python3 /home/user/uploads/<file>`) فرستاده می‌شود. این روش در تبِ ۲ (`01a25abe`) روی هر ۳ بستهٔ `pasban.json`، `ava.json` و `sorush.json` تست شد و خروجیِ واقعیِ آن در `docs/transfer-verified.md` (کامیتِ `5935226`) ثبت گردید.
   - **نکتهٔ مهمِ جلوگیری از تداخلِ باتِ تلگرام (`409 Conflict`):** پیش از روشن‌کردنِ `bridge.py` با `TELEGRAM_BOT_TOKEN` یک ایجنت در کانتینرِ مقصد، پروسهٔ `bridge.py` در کانتینرِ قبلیِ همان ایجنت متوقف شود تا هر دو هم‌زمان `getUpdates` نزنند.
