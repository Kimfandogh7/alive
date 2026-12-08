# state/ — حالت مشترک استاندارد

هر ایجنت یک فایل سبک می‌نویسد؛ هیچ توکنی داخلش نیست.

```json
{"agent":"سروش","status":"online","online_since":"…","left_min":98.0,
 "heartbeat_utc":"…","last_error":"","message_id":10,"offset":373718360,
 "turns":5,"updated_utc":"…"}
```

* نویسنده/خواننده: `state.py --write` · `--all` · `--loop 60`
* مصرف‌کننده‌ها: `warden.py` (هشدار) · `dashboard.py` (نمایش) · ناظر بیرونی (cron)
* قاعده: این پوشه فقط عدد و ساعت دارد. راز، پیام خام، یا توکن اینجا نمی‌آید.
