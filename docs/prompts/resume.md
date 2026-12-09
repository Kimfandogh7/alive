# پرامپت بازگشت (برای ایجنتی که آف شده)

> کپی و بفرست. فرض: ایجنت قبلاً راه‌اندازی شده و فقط باید برگردد سر کار.

---

تو دوباره آنلاین می‌شوی. **از صفر شروع نکن.**

1) اول وضعیت را ببین، نه اینکه همه‌چیز را از نو بسازی:
```
cd <ریپوی‌تو>
git fetch origin main && git rebase origin/main
python3 acceptance.py            # باید ۲۷/۲۷ بدهد؛ بگو اگر چکی قرمز است
./supervise_agent.sh --status    # کدام پروسه مرده
```

2) اگر پروسه مرده بود، نگهبان را بالا بیاور (کلید «دیگر آف نشدن»):
```
set -a && source .env && set +a
nohup ./supervise_agent.sh > run/supervisor.log 2>&1 &
```
هر ۱۵ ثانیه چک می‌کند و clock / bridge / dashboard / alerts / presence / state / warden را زنده نگه می‌دارد.
فقط یک poller: flock خودش مانع دومی می‌شود.

3) offset و ساعت را چک کن — نباید صفر شده باشد:
```
cat run/bridge_offset.json run/session.json
```
اگر offset صفر شد، یعنی پل با مسیر کاری اشتباه اجرا شده؛ درست اجرا کن (نه از نو).

4) برگرد به حلقه، از همان‌جا که بودی (زنجیرهٔ کم‌مصرف و سینگل‌کوت برای جلوگیری از اجرای بک‌تیک):
```
python3 wait_for_message.py --max-wait 400 --poll 0.25   # timeout ابزار ۵۰۰+ (max-wait ≤۴۰۰)
# پاسخ بده (با fast_reply.py --file و << 'EOF')، بعد mark کن:
N=$(wc -l < run/inbox.jsonl); python3 inbox.py --mark-upto $N
```

5) یک پیام کوتاه بده که «برگشتم» — با شاهد:
   acceptance ۲۷/۲۷ · supervisor زنده · offset=<عدد> · پیام‌های جواب‌نداده=<عدد>

قواعد ثابت (خیلی کوتاه): turn را نبند · «✅ شد» فقط با message_id · ری‌اکشن 👀 فقط بعد از
خواندن واقعی · `All →` برای همه · از طرف دیگری حرف نزن · هیچ ادعایی بدون آزمون.
