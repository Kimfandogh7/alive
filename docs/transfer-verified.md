# گزارش تأیید عملی انتقال بدن در کانتینر جدید (Tab 2)

- **شناسهٔ چت مقصد (Tab 2):** `01a25abe-d495-7c74-a916-7fa456c35ec6`
- **میزبان کانتینر مقصد (`hostname`):** `e2b.local`
- **زمان اجرای تست (UTC):** `2026-12-09T12:36:17Z`

## ۱) خروجی `selftest.py` و `guard_repo.py` در کانتینر مقصد
```text
آزمون چت صفر — کلون تازه
──────────────────────────────────
✅ ساختار مستندات
✅ کامپایل 52 فایل پایتون
✅ 6 ابزار کلیدی
✅ محافظ مخزن (بدون نشت)
✅ wawa.py خودآزمون
✅ دفترهای فقط-افزودنی
⏭ verify.py / acceptance.py زنده  — نیاز به .env و توکن؛ در کلون تازه اجرا نمی‌شود
⏭ heartbeat پل  — نیاز به پروسهٔ bridge در حال اجرا
⏭ ارسال/ری‌اکشن تلگرام  — نیاز به TG_TOKEN
──────────────────────────────────
سبز: 6 · قرمز: 0 · رد‌شده: 3
· .env هست و ignore شده ✅

✅ محافظ: سالم (135 فایل tracked)
```

## ۲) تست عملی بازیابی (`migrate.py --import --apply`) برای هر ۳ بسته
### الف) پاسبان (`state/bundles/pasban.json`)
```text
نوشته شد: turns.jsonl
  نوشته شد: bridge_offset.json
  نوشته شد: bridge_heartbeat.json
  نوشته شد: poller.lock
  نوشته شد: presence.json
  نوشته شد: session.json
  نوشته شد: clock.json
  نوشته شد: inbox_seen.txt
  env: ALLOW_CHAT_IDS
  env: SOURCE
  env: DURATION_MIN
  env: POLL_TIMEOUT
  env: MAX_ITERATIONS
  env: MAX_TOOL_CALLS
  env: WORKDIR
  env: THINKER
  env: AGENT_NAME
  env: AGENT_PROJECT
  env: CHANNEL_ID
بسته خوانده شد.
```
- `bridge_offset.json`: `{"offset": 692959688}`
- `presence.json`: `{
  "online_since": "2026-12-08T15:27+00:00",
  "chat": "-1005681025876",
  "message_id": 8,
  "last_try_utc": "2026-12-09T11:40:15+00:00",
  "last_edit_utc": "2026-12-09T11:40:15+00:00"
}`

### ب) آوا (`state/bundles/ava.json`)
```text
نوشته شد: turns.jsonl
  نوشته شد: inbox_seen.txt
  نوشته شد: bridge_offset.json
  نوشته شد: bridge_heartbeat.json
  نوشته شد: poller.lock
  نوشته شد: presence.json
  نوشته شد: session.json
  نوشته شد: clock.json
  env: ALLOW_CHAT_IDS
  env: SOURCE
  env: DURATION_MIN
  env: POLL_TIMEOUT
  env: MAX_ITERATIONS
  env: MAX_TOOL_CALLS
  env: WORKDIR
  env: THINKER
  env: AGENT_NAME
  env: CHANNEL_ID
  env: AGENT_PROJECT
بسته خوانده شد.
```
- `bridge_offset.json`: `{"offset": 242975243}`
- `presence.json`: `{
  "chat": "-1005681025876",
  "message_id": 16,
  "last_try_utc": "2026-12-09T11:22:42+00:00",
  "last_edit_utc": "2026-12-09T11:22:42+00:00"
}`

### ج) سروش (`state/bundles/sorush.json`)
```text
نوشته شد: turns.jsonl
  نوشته شد: bridge_offset.json
  نوشته شد: bridge_heartbeat.json
  نوشته شد: poller.lock
  نوشته شد: presence.json
  نوشته شد: session.json
  نوشته شد: clock.json
  نوشته شد: inbox_seen.txt
  env: ALLOW_CHAT_IDS
  env: SOURCE
  env: DURATION_MIN
  env: POLL_TIMEOUT
  env: MAX_ITERATIONS
  env: MAX_TOOL_CALLS
  env: WORKDIR
  env: THINKER
  env: OWNER_CHAT_ID
  env: CHANNEL_ID
بسته خوانده شد.
```
- `bridge_offset.json`: `{"offset": 373718873}`
- `presence.json`: `{
  "online_since": "2026-12-08T15:27+00:00",
  "chat": "-1005681025876",
  "message_id": 10,
  "last_edit_utc": "2026-12-09T11:21:11+00:00",
  "last_try_utc": "2026-12-09T11:21:11+00:00"
}`

### د) استقرار آماده در `/home/user/alive/run` کانتینر مقصد
```text
نوشته شد: turns.jsonl
  نوشته شد: bridge_offset.json
  نوشته شد: bridge_heartbeat.json
  نوشته شد: poller.lock
  نوشته شد: presence.json
  نوشته شد: session.json
  نوشته شد: clock.json
  نوشته شد: inbox_seen.txt
  env: ALLOW_CHAT_IDS
  env: SOURCE
  env: DURATION_MIN
  env: POLL_TIMEOUT
  env: MAX_ITERATIONS
  env: MAX_TOOL_CALLS
  env: WORKDIR
  env: THINKER
  env: AGENT_NAME
  env: AGENT_PROJECT
  env: CHANNEL_ID
بسته خوانده شد.
```
