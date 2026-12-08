"""ساخت ویدیوی عمودی تیک‌تاک با «نوشته»‌های متحرک فارسی."""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 24
BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "run", "tt_frames")
FONT = os.path.join(BASE, "fonts", "Vazirmatn-Black.ttf")
BG = os.path.join(BASE, "run", "clip3.png")

LINES = [
    ("یه شب، یه خیابون، یه آدم", 0.0, 2.4),
    ("که فقط می‌خواست شنیده بشه", 2.4, 4.6),
    ("و یه جمله که هیچ‌وقت نگفت", 4.6, 6.8),
    ("حالا من می‌گمش", 6.8, 9.4),
]
TOTAL = 9.4


def shape(text):
    # PIL با raqm خودش شکل‌دهی و RTL را انجام می‌دهد — پیش‌پردازش، متن را خراب می‌کند.
    return text


def make_bg():
    """برش عمودی ۹:۱۶ با تیره‌سازی ملایم."""
    img = Image.open(BG).convert("RGB")
    tw, th = W * 1.15, H * 1.15
    sw, sh = img.size
    scale = max(tw / sw, th / sh)
    img = img.resize((int(sw * scale) + 1, int(sh * scale) + 1), Image.LANCZOS)
    return img


def draw_text_layer(text, font_size):
    """لایهٔ شفاف متن با دور سیاه و سایه."""
    font = ImageFont.truetype(FONT, font_size)
    txt = shape(text)
    tmp = Image.new("RGBA", (W, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    # شکستن خط اگر طولانی بود
    words = txt.split(" ")
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if d.textlength(trial, font=font) > W - 140 and cur:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    lines.append(cur)

    lh = int(font_size * 1.45)
    total_h = lh * len(lines)
    layer = Image.new("RGBA", (W, total_h + 60), (0, 0, 0, 0))
    dl = ImageDraw.Draw(layer)
    y = 30
    stroke = max(4, int(font_size * 0.09))
    for ln in lines:
        # سایهٔ نرم
        dl.text((W / 2 + 4, y + 6), ln, font=font, fill=(0, 0, 0, 120), anchor="mm",
                direction="rtl", language="fa", stroke_width=stroke + 2, stroke_fill=(0, 0, 0, 120))
        # دور سیاه برای خوانایی روی هر پس‌زمینه‌ای
        dl.text((W / 2, y), ln, font=font, fill=(255, 255, 255, 255), anchor="mm",
                direction="rtl", language="fa", stroke_width=stroke + 2, stroke_fill=(0, 0, 0, 240))
        y += lh
    return layer


def main():
    os.makedirs(OUT, exist_ok=True)
    bg = make_bg()
    layers = [(draw_text_layer(t, 86), s, e) for t, s, e in LINES]
    n = int(TOTAL * FPS)
    band_top = int(H * 0.40)   # متن در یک‌سوم پایین‌تر از مرکز

    for i in range(n):
        t = i / FPS
        # زوم آرام پس‌زمینه
        z = 1.0 + 0.06 * (t / TOTAL)
        cw, ch = int(W * 1.15 / z), int(H * 1.15 / z)
        x0 = (bg.width - cw) // 2
        y0 = (bg.height - ch) // 2
        frame = bg.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS).convert("RGBA")

        # تیره‌سازی تدریجی پایین کادر برای خوانایی
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ds = ImageDraw.Draw(shade)
        for k in range(H // 2):
            a = int(110 * (k / (H // 2)) ** 1.4)
            ds.line([(0, H // 2 + k), (W, H // 2 + k)], fill=(0, 0, 0, a))
        frame = Image.alpha_composite(frame, shade)

        for layer, s, e in layers:
            if not (s - 0.12 <= t <= e):
                continue
            p = min(1.0, max(0.0, (t - s) / 0.28))          # ورود
            p_out = min(1.0, max(0.0, (e - t) / 0.28))      # خروج
            alpha = p * p_out
            scale = 0.86 + 0.14 * (p ** 0.6)
            lw, lh = int(layer.width * scale), int(layer.height * scale)
            if lw < 4 or lh < 4:
                continue
            lay = layer.resize((lw, lh), Image.LANCZOS)
            if alpha < 1.0:
                a = lay.getchannel("A").point(lambda v: int(v * alpha))
                lay.putalpha(a)
            frame.alpha_composite(lay, ((W - lw) // 2, band_top))

        frame.convert("RGB").save(os.path.join(OUT, f"f{i:04d}.jpg"), quality=92)

    print(f"✅ {n} فریم ساخته شد در {OUT}")


if __name__ == "__main__":
    main()
