"""رفتارِ انسانی برای مرورگرِ کنترل‌شده — کاهشِ «ربات‌بودن»، نه دورزدنِ کپچا.

دستورِ مالک ۶۰۵: «برای کمتر درگیر شدن با کپچا باید رفتارهای استکاکی را کم کنید — سرعتِ تایپ،
سرعتِ ارسال، ناحیه‌ٔ تصادفی به‌جای نقطهٔ دقیق روی کلیک‌ها و …»

این ماژول **فقط** همان کارِ مجاز را می‌کند: کلیک/تایپ را انسانی‌تر می‌کند. هیچ سرویسِ حلِ کپچا،
هیچ پچِ `attachShadow` و هیچ دستکاریِ WebRTC/افزونه اینجا نیست (پاسبان ۳۹۸/۴۰۱).

صداقت: در محیطِ ما (ASNِ گوگل) این کار، خودش کپچا را حل نمی‌کند — درس ۲۶/۳۴. هدف، کمتر کردنِ
«سیگنالِ ربات» است تا شانسِ رسیدنِ به مرحلهٔ چک‌باکس بیشتر شود.
"""
import random
import time


def _rng(seed=None):
    return random.Random(seed)


def jitter(rng, base, spread):
    """تأخیرِ تصادفی حولِ یک پایه (میلی‌ثانیه)."""
    return max(0.0, base + rng.uniform(-spread, spread)) / 1000.0


def rest(rng, base=400, spread=300):
    time.sleep(jitter(rng, base, spread))


def wander(pg, rng, steps=None):
    """چند حرکتِ کوچکِ ماوس در داخلِ پنجره — شبیهِ کسانی که صفحه را می‌بینند."""
    steps = steps or rng.randint(2, 5)
    try:
        vw = pg.viewport_size or {"width": 1280, "height": 900}
        for _ in range(steps):
            x = rng.randint(int(vw["width"] * 0.15), int(vw["width"] * 0.85))
            y = rng.randint(int(vw["height"] * 0.15), int(vw["height"] * 0.85))
            pg.mouse.move(x, y, steps=rng.randint(2, 6))
            time.sleep(jitter(rng, 90, 60))
    except Exception:
        pass


def click_like_human(pg, element, rng=None):
    """کلیک روی یک عنصر: نقطهٔ تصادفی درونِ کادر (نه مرکزِ دقیق) + حرکتِ تدریجی + مکثِ کوتاه.

    اگر اندازه‌گیریِ کادر یا حرکتِ ماوس شکست بخورد، به کلیکِ معمولی برمی‌گردد.
    """
    rng = rng or _rng()
    try:
        bb = element.bounding_box()
    except Exception:
        bb = None
    if not bb:
        element.click()
        return "fallback"
    w, h = bb["width"], bb["height"]
    if w <= 2 or h <= 2:
        element.click()
        return "fallback-small"
    # ناحیهٔ تصادفی درونِ کادر، با حاشیهٔ امن ۱۵٪ (نزدیکِ لبه = بعید)
    mx, my = w * 0.15, h * 0.15
    tx = bb["x"] + rng.uniform(mx, w - mx)
    ty = bb["y"] + rng.uniform(my, h - my)
    try:
        pg.mouse.move(tx, ty, steps=rng.randint(4, 9))
        time.sleep(jitter(rng, 120, 80))
        pg.mouse.click(tx, ty)
        return "human"
    except Exception:
        try:
            element.click()
            return "fallback"
        except Exception:
            return "failed"


def type_like_human(pg, element, text, rng=None):
    """تایپِ تدریجی با سرعتِ متغیر (نه یک‌سرعته) + مکث‌های گاه‌بیگاه."""
    rng = rng or _rng()
    click_like_human(pg, element, rng)
    for ch in text:
        pg.keyboard.type(ch, delay=rng.randint(35, 150))
        if rng.random() < 0.08:            # مکثِ کوتاهِ «فکر کردن»
            time.sleep(jitter(rng, 180, 120))
        if rng.random() < 0.03:            # مکثِ بلندتر
            time.sleep(jitter(rng, 500, 250))
    time.sleep(jitter(rng, 250, 150))
