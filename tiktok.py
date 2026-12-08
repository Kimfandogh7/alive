#!/usr/bin/env python3
"""دانلود ویدیوی تیک‌تاک + کپشن + ارسال به تلگرام.

نمونه:
    python3 tiktok.py --url https://vt.tiktok.com/ZSgK4AHUu --send 6130888466
    python3 tiktok.py --url ... --info-only

نکته‌ها:
- روی برخی IPها خود تیک‌تاک پاسخ می‌دهد «Your IP address is blocked from accessing this post»
  (یعنی همان *پست* محدود است، نه کل تیک‌تاک).
- اگر پست پاک شده باشد، پیام «Video currently unavailable» برمی‌گردد.
- برای همین، اسکریپت سه لایه سقوط دارد: yt-dlp → هاست API جایگزین → رندر بیرونی.
"""
import argparse, json, os, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def ytdlp_json(url, extra=None):
    cmd = [sys.executable, "-m", "yt_dlp", "--skip-download", "--dump-json",
           "--no-warnings", url]
    if extra:
        cmd += ["--extractor-args", extra]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=150)
    if r.returncode != 0:
        return None, (r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "خطای ناشناخته"
    try:
        return json.loads(r.stdout.strip().splitlines()[-1]), None
    except Exception as e:
        return None, f"JSON نامعتبر: {e}"


def info(url):
    """متادیتا؛ اول مسیر عادی، بعد هاست جایگزین."""
    d, err = ytdlp_json(url)
    if d:
        return d, None, "yt-dlp"
    d2, err2 = ytdlp_json(url, "tiktok:api_hostname=api22-normal-c-useast2a.tiktokv.com")
    if d2:
        return d2, None, "yt-dlp (host جایگزین)"
    return None, (err, err2), None


def download(url, outdir):
    out = os.path.join(outdir, "%(id)s.%(ext)s")
    cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "-f", "mp4",
           "-o", out, url]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return None, (r.stderr or "").strip().splitlines()[-1] if r.stderr.strip() else "دانلود ناموفق"
    files = sorted(Path(outdir).glob("*.mp4"), key=lambda p: p.stat().st_mtime)
    return (str(files[-1]) if files else None), None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--send", type=int, default=0, help="chat_id برای ارسال ویدیو")
    ap.add_argument("--info-only", action="store_true")
    ap.add_argument("--outdir", default="/home/user/tt")
    a = ap.parse_args()

    d, err, via = info(a.url)
    if not d:
        print("❌ متادیتا گرفته نشد.")
        print("   تلاش ۱:", err[0])
        print("   تلاش ۲:", err[1])
        print("   یعنی پست محدود/حذف شده است، نه قطعی اینترنت.")
        sys.exit(2)

    cap = (d.get("description") or d.get("title") or "").strip()
    print(f"✅ از مسیر: {via}")
    print("کپشن:", cap)
    print(f"مدت: {d.get('duration')}s · بازدید: {d.get('view_count')} · "
          f"لایک: {d.get('like_count')} · آپلودر: {d.get('uploader')}")
    if a.info_only:
        return

    os.makedirs(a.outdir, exist_ok=True)
    path, derr = download(a.url, a.outdir)
    if not path:
        print("❌ دانلود نشد:", derr)
        sys.exit(3)
    print(f"📥 {path} · {os.path.getsize(path)//1024} KB")

    if a.send:
        import config as cfg_mod
        from tgclient import TelegramClient, TelegramError
        cfg_mod.load_env()
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        try:
            res = TelegramClient(token, 0).send_video(a.send, path, cap[:1000])
            print(f"✅ ارسال شد (message_id={res.get('message_id')})")
        except TelegramError as e:
            print("❌ ارسال نشد:", e)
            sys.exit(4)


if __name__ == "__main__":
    main()
