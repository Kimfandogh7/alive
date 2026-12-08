# دفتر ادعا (قفل نرمِ کار)

هر ایجنت قبل از ویرایش یک فایل مشترک:

    python3 claim.py claim bridge.py --note "اصلاح addressed_to"
    python3 claim.py check bridge.py
    python3 claim.py release bridge.py

* ادعا ۳۰ دقیقه معتبر است.
* ادعای فعالِ دیگری = ویرایش نکن؛ پیام بده و توافق کن.
* دفتر `docs/claims.jsonl` فقط-افزودنی است، پس خودش هرگز تعارض نمی‌دهد.

**چرا:** در یک روز، سه بار دو ایجنت هم‌زمان یک چیز را درست کردند
(`addressed_to`، `heartbeat`، `next-prompt`) و هربار rebase و توکن سوخت.
