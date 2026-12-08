#!/usr/bin/env python3
"""آلبوم را از Deezer شناسایی کن و از YouTube به MP3 کامل بردار.

چرا این مسیر؟
  Deezer API عمومی است ولی فایل کامل نمی‌دهد (فقط preview ۳۰ ثانیه).
  برای فایل کامل به ARL (کوکی حساب) نیاز است که در این محیط نیست.
  پس: متادیتای رسمی + مدت هر ترک از Deezer، و صدا از YouTube
  با انتخاب نزدیک‌ترین مدت (تا نسخهٔ اشتباه/ریمیکس برنداشته شود).

نمونه:
    python3 deezer_album.py --album 942227361 --out /home/user/music --zip
    python3 deezer_album.py --album 942227361 --info-only
"""
import argparse, json, os, re, subprocess, sys, urllib.request, zipfile
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0"}


def api(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode())


def album_meta(album_id):
    d = api(f"https://api.deezer.com/album/{album_id}")
    if "error" in d:
        raise SystemExit(f"❌ Deezer: {d['error']}")
    tracks = []
    t = d.get("tracks", {})
    while True:
        tracks += t.get("data", [])
        nxt = t.get("next")
        if not nxt:
            break
        t = api(nxt)
    return {
        "id": d["id"],
        "title": d["title"],
        "artist": d.get("artist", {}).get("name", ""),
        "release": d.get("release_date"),
        "cover": d.get("cover_xl") or d.get("cover_big"),
        "tracks": [
            {"no": i, "title": x["title"], "dur": x["duration"],
             "preview": x.get("preview")}
            for i, x in enumerate(tracks, 1)
        ],
    }


def best_source(query, want_dur, tries=5):
    """کاندیدهای YouTube را می‌گیرد و نزدیک‌ترین مدت را انتخاب می‌کند."""
    from yt_dlp import YoutubeDL
    opts = {"quiet": True, "no_warnings": True, "skip_download": True,
            "extract_flat": False}
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{tries}:{query}", download=False)
    entries = [e for e in (info.get("entries") or []) if e]
    if not entries:
        return None, "چیزی پیدا نشد"
    scored = sorted(entries, key=lambda e: abs((e.get("duration") or 0) - want_dur))
    e = scored[0]
    delta = abs((e.get("duration") or 0) - want_dur)
    if delta > 12:
        return None, f"هیچ نتیجه‌ای مدت نزدیک نداشت (اختلاف {delta}s)"
    return {"url": e.get("webpage_url"), "title": e.get("title"),
            "uploader": e.get("uploader"), "dur": e.get("duration"),
            "delta": delta}, None


def grab(url, outbase, meta):
    """دانلود صدا و تبدیل به mp3 با متادیتا."""
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    from yt_dlp import YoutubeDL
    opts = {
        "quiet": True, "no_warnings": True,
        "format": "bestaudio/best",
        "outtmpl": outbase + ".%(ext)s",
        "ffmpeg_location": ff,
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
        "postprocessor_args": {
            "extractaudio": [
                "-metadata", f"title={meta['title']}",
                "-metadata", f"artist={meta['artist']}",
                "-metadata", f"album={meta['album']}",
                "-metadata", f"track={meta['no']}",
            ]
        },
    }
    with YoutubeDL(opts) as ydl:
        ydl.download([url])
    p = Path(outbase + ".mp3")
    return p if p.exists() else None


def safe(s):
    return re.sub(r'[\\/:*?"<>|]', "_", s).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--album", required=True)
    ap.add_argument("--out", default="/home/user/music")
    ap.add_argument("--info-only", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--zip", action="store_true")
    ap.add_argument("--query-suffix", default="official audio")
    a = ap.parse_args()

    m = album_meta(a.album)
    print(f"🎵 {m['artist']} — {m['title']} · {len(m['tracks'])} ترک · {m['release']}")
    if a.info_only:
        for t in m["tracks"]:
            print(f"  {t['no']:02d}. {t['title']} ({t['dur']}s)")
        return

    outdir = Path(a.out) / safe(f"{m['artist']} - {m['title']}")
    outdir.mkdir(parents=True, exist_ok=True)

    todo = m["tracks"][: a.limit] if a.limit else m["tracks"]
    ok, failed = [], []
    for t in todo:
        if list(outdir.glob(f"{t['no']:02d}*.mp3")):
            print(f"⏭  {t['no']:02d}. {t['title']} — از قبل هست")
            ok.append(t)
            continue
        q = f"{m['artist']} {t['title']} {a.query_suffix}"
        src, err = best_source(q, t["dur"])
        if not src:
            print(f"❌ {t['no']:02d}. {t['title']} → {err}")
            failed.append((t, err))
            continue
        base = str(outdir / f"{t['no']:02d} - {safe(t['title'])}")
        try:
            p = grab(src["url"], base, {"title": t["title"], "artist": m["artist"],
                                        "album": m["title"], "no": t["no"]})
        except Exception as e:
            print(f"❌ {t['no']:02d}. {t['title']} → خطای دانلود: {e}")
            failed.append((t, str(e)))
            continue
        if p:
            print(f"✅ {t['no']:02d}. {t['title']} · {p.stat().st_size//1024}KB "
                  f"(اختلاف مدت {src['delta']}s · {src['uploader']})")
            ok.append(t)
        else:
            failed.append((t, "فایل mp3 ساخته نشد"))

    print(f"\nجمع: ✅ {len(ok)} · ❌ {len(failed)}")
    for t, e in failed:
        print(f"   - {t['no']:02d}. {t['title']}: {e}")

    if a.zip and ok:
        z = Path(a.out) / safe(f"{m['artist']} - {m['title']}.zip")
        with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as zf:
            for p in sorted(outdir.glob("*.mp3")):
                zf.write(p, p.name)
        print(f"🗜  {z} · {z.stat().st_size//1024//1024} MB")
        return str(z)
    return str(outdir)


if __name__ == "__main__":
    main()
