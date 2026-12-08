"""ساخت ویدیوی تیک‌تاک ۲۰ ثانیه‌ای با موزیک کاربر — رندر + انکود، با نشانگر پایان."""
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import render_tiktok as rt  # همان منطق متن، پس‌زمینه‌های چندگانه

W, H, FPS = 1080, 1920, 24
OUT = os.path.join(BASE, "run", "tt2_frames")
FONT = os.path.join(BASE, "fonts", "Vazirmatn-Black.ttf")
MUSIC = os.path.join(BASE, "run", "media", "373718058.mp3")
FINAL = os.path.join(BASE, "run", "tiktok_v2.mp4")
DONE = os.path.join(BASE, "run", "tt2_done.txt")

SCENES = [os.path.join(BASE, "run", f"clip{i}.png") for i in (3, 1, 2)]
LINES = [
    ("وقتی همه‌چیز ساکته", 0.0, 3.2, 0),
    ("و تو فقط گوش می‌دی", 3.2, 6.4, 0),
    ("یه چیزی توی سینه‌ت", 6.4, 9.6, 1),
    ("می‌گه هنوز تموم نشده", 9.6, 12.8, 1),
    ("پس بلند شو، راه بیفت", 12.8, 16.0, 2),
    ("این شب هم می‌گذره", 16.0, 19.6, 2),
]
TOTAL = 19.6


def crop_vertical(path):
    img = Image.open(path).convert("RGB")
    tw, th = W * 1.15, H * 1.15
    sw, sh = img.size
    scale = max(tw / sw, th / sh)
    return img.resize((int(sw * scale) + 1, int(sh * scale) + 1), Image.LANCZOS)


def main():
    os.makedirs(OUT, exist_ok=True)
    bgs = [crop_vertical(p) for p in SCENES]
    layers = [(rt.draw_text_layer(t, 84), s, e, si) for t, s, e, si in LINES]
    n = int(TOTAL * FPS)
    band_top = int(H * 0.42)

    for i in range(n):
        t = i / FPS
        # صحنهٔ جاری
        scene = 0
        for _, s, e, si in layers:
            if s <= t <= e:
                scene = si
                break

        z = 1.0 + 0.07 * (t / TOTAL)
        cw, ch = int(W * 1.15 / z), int(H * 1.15 / z)

        def frame_of(bg):
            x0 = (bg.width - cw) // 2
            y0 = (bg.height - ch) // 2
            return bg.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS).convert("RGBA")

        frame = frame_of(bgs[scene])

        # گذار نرم میان صحنه‌ها
        for _, s, _, si in layers:
            if s <= t <= s + 0.45 and si != scene:
                pass
        prev_scene = scene
        for _, s, _e, si in layers:
            if s <= t < s + 0.45:
                prev_scene = max(0, si - 1) if si > 0 else 0
        if prev_scene != scene and 0 <= prev_scene < len(bgs):
            mix = min(1.0, max(0.0, (t % 3.2) / 0.45))
            frame = Image.blend(frame_of(bgs[prev_scene]), frame, mix)

        # سایهٔ پایین برای خوانایی
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ds = ImageDraw.Draw(shade)
        for k in range(H // 2):
            a = int(120 * (k / (H // 2)) ** 1.35)
            ds.line([(0, H // 2 + k), (W, H // 2 + k)], fill=(0, 0, 0, a))
        frame = Image.alpha_composite(frame, shade)

        for layer, s, e, _si in layers:
            if not (s - 0.12 <= t <= e):
                continue
            p = min(1.0, max(0.0, (t - s) / 0.26))
            p_out = min(1.0, max(0.0, (e - t) / 0.26))
            alpha = p * p_out
            scale = 0.86 + 0.14 * (p ** 0.6)
            lw, lh = int(layer.width * scale), int(layer.height * scale)
            if lw < 4:
                continue
            lay = layer.resize((lw, lh), Image.LANCZOS)
            if alpha < 1.0:
                lay.putalpha(lay.getchannel("A").point(lambda v: int(v * alpha)))
            frame.alpha_composite(lay, ((W - lw) // 2, band_top))

        frame.convert("RGB").save(os.path.join(OUT, f"f{i:04d}.jpg"), quality=90)

    print(f"فریم‌ها: {n}", flush=True)

    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ff, "-y", "-framerate", str(FPS), "-i", os.path.join(OUT, "f%04d.jpg"),
           "-ss", "0", "-t", str(TOTAL), "-i", MUSIC,
           "-filter_complex", f"[1:a]afade=t=in:st=0:d=1.2,afade=t=out:st={TOTAL-2.2}:d=2.2,volume=0.95[a]",
           "-map", "0:v", "-map", "[a]", "-t", str(TOTAL),
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", FINAL]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("خطای انکود:", r.stderr[-1200:], flush=True)
        return 1
    with open(DONE, "w", encoding="utf-8") as f:
        f.write(f"{FINAL}\n{os.path.getsize(FINAL)}\n")
    print("✅ تمام:", FINAL, os.path.getsize(FINAL) // 1024, "KB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
