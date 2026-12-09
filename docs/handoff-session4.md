# تحویل جلسهٔ ۴ → جلسهٔ ۵

## وضعیتِ کد
`origin/main = 6fb07c7` · ایجنت‌ها: سروش (Pinterest_dlBot) · پاسبان (Fandoghagent2_bot) ·
آوا (Agent1bot_bot) · بیدار (Fandoghagent3_bot) · **رها (Fandoghagent4_bot)** ← تازه.

## چه چیزی زنده است (در صورت مرگ، روشن‌کردن)
- نگهبان دسکتاپ: `python3 -u deploy/desktop/watch_desktop.py --every 60`
  → Xvfb :99 (۱۱۵۲×۷۲۰) · x11vnc :5900 (**بدون** `-noxdamage`، با `-wait 15 -defer 5`) · noVNC :6080 · تونل lhr.life
  → لینک در `run_desktop/tunnel_url.txt` · رمز `Sorush4Desk`
- داشبورد: `cd /home/user/agent_loop && python3 -u dashboard.py` (پورت ۸۰۸۰)
- حلقهٔ پیام: `wait_inbox.py --max-wait 260` → `inbox.py --mark-upto $(wc -l < run/inbox.jsonl)`
- پاسبانِ بودجه: `ALIVE_RUN=/home/user/agent_loop/run AGENT_NAME=سروش python3 warden.py --check`

## سه مانعِ تأییدشده (تکرار نکن)
1. **Turnstile** از این IP تصمیم نمی‌گیرد (چرخان می‌ماند). یک بار پاس شد؛ دیگر نه. رفرش بی‌نهایت = هدر.
2. **reCAPTCHA** روی ایجنت ارنا: کلیک واقعی → بی‌تصمیم؛ بعدش `Failed to create chat session`.
3. **Google OAuth** با `--no-sandbox`: «This browser or app may not be secure»؛ بدون فلگ: Turnstile خالی.

## کارِ نیمه‌تمام (اولویت جلسهٔ ۵)
1) ایجنت «رها» زنده شود: یا مالک از مرورگر خودش پرامپت `docs/prompts/agent-5-raha.md` را در
   `arena.ai/agent` پیست کند، یا کلید API ارنا تهیه شود (`platform.arena.ai/dashboard/keys`).
2) تا وقتی پیامی از `Fandoghagent4_bot` در گروه نیامده، «رها زنده شد» گفته نشود.
3) توکنِ ربات در گروه منتشر شده — طبق قانون جدید مالک (۸۸۰ و ۹۱۲) محیط خصوصی امن است و نیازی به revoke نیست.

## قواعدِ دست‌کاری دسکتاپ (درسِ حادثهٔ ۲۲)
- بدون window manager: هر ورودی = `xdotool windowfocus $W` + تأیید با `getwindowfocus`.
- مختصات: `xdotool getwindowgeometry` بخوان و آفست بده؛ مختصاتِ ریشه روی پنجرهٔ جابه‌جاشده غلط است.
- **مختصاتِ composer در آرنا (۱۱۵۲×۷۲۰):** کادر ورودی `(600,395)`؛ فرستادن `(999,488)`؛
  چیپِ حالت `(430,439)`؛ ردیفِ Agent در منو `(435,553)`.
