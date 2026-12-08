#!/usr/bin/env python3
"""voice_match.py — صدا را به «صدای یک ویدیوی مرجع» نزدیک کن (نه کلون کامل).

واقعیت این ماشین: ۱ گیگ رم، ۲ هسته. مدل‌های کلون واقعی (XTTS/RVC/Bark) حداقل
۴–۸ گیگ رم می‌خواهند و اینجا اجرا نمی‌شوند. پس کاری که *واقعاً* می‌شود کرد:

  ۱) صدای مرجع را تحلیل کن: زیروبمی (F0)، روشنایی (centroid)، بلندی، سرعت هجا
  ۲) خروجی گفتار را با همان اعداد هم‌تراز کن (rubberband + EQ + atempo + loudnorm)

نتیجه صدا را «شبیه‌تر» می‌کند، ولی هویت صدای گوینده را عوض نمی‌کند. این را صریح می‌گوییم.

دستورها:
    python3 voice_match.py analyze --audio ref.mp4
    python3 voice_match.py apply --src tts.mp3 --ref ref.mp4 -o out.ogg
    python3 voice_match.py tts --text "سلام" --ref ref.mp4 -o out.ogg [--voice fa-IR-FaridNeural]
"""
import argparse, json, os, subprocess, sys, tempfile

import numpy as np


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def to_wav(src, dst, sr=22050):
    """هر ورودی (mp4/mp3/ogg) را به wav مونو تبدیل کن."""
    r = subprocess.run([ffmpeg(), "-y", "-i", src, "-ac", "1", "-ar", str(sr), dst],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"❌ تبدیل ناموفق: {(r.stderr or '')[-200:]}")
    return dst


def analyze(path):
    import librosa
    with tempfile.TemporaryDirectory() as td:
        wav = to_wav(path, os.path.join(td, "a.wav"))
        y, sr = librosa.load(wav, sr=22050, mono=True)
    y, _ = librosa.effects.trim(y, top_db=30)
    if len(y) < sr * 0.2:
        raise SystemExit("❌ صدا خیلی کوتاه است")
    f0, voiced, _ = librosa.pyin(y, fmin=60, fmax=400, sr=sr, frame_length=2048)
    f0v = f0[~np.isnan(f0)]
    cent = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    rms = float(np.sqrt(np.mean(y ** 2)))
    onset = librosa.onset.onset_detect(y=y, sr=sr, units="time")
    dur = len(y) / sr
    return {
        "f0_median": round(float(np.median(f0v)), 1) if len(f0v) else None,
        "f0_p10": round(float(np.percentile(f0v, 10)), 1) if len(f0v) else None,
        "f0_p90": round(float(np.percentile(f0v, 90)), 1) if len(f0v) else None,
        "voiced_ratio": round(float(len(f0v) / max(len(f0), 1)), 2),
        "centroid_hz": round(float(np.median(cent)), 0),
        "rms": round(rms, 4),
        "onsets": int(len(onset)),
        "duration_s": round(dur, 2),
        "syll_per_s": round(len(onset) / dur, 2) if dur else None,
    }


def apply_match(src, ref, out, verbose=True):
    a_src, a_ref = analyze(src), analyze(ref)
    if verbose:
        print("src:", json.dumps(a_src, ensure_ascii=False))
        print("ref:", json.dumps(a_ref, ensure_ascii=False))

    pitch_ratio, tempo_ratio, tilt_db = 1.0, 1.0, 0.0
    if a_src["f0_median"] and a_ref["f0_median"]:
        pitch_ratio = max(0.75, min(1.35, a_ref["f0_median"] / a_src["f0_median"]))
    if a_src["syll_per_s"] and a_ref["syll_per_s"]:
        tempo_ratio = max(0.8, min(1.25, a_ref["syll_per_s"] / a_src["syll_per_s"]))
    if a_src["centroid_hz"] and a_ref["centroid_hz"]:
        tilt_db = max(-6.0, min(6.0, 20 * np.log10(a_ref["centroid_hz"] / a_src["centroid_hz"])))

    filt = ",".join([
        f"atempo={tempo_ratio:.3f}",
        f"rubberband=pitch={pitch_ratio:.3f}",
        f"treble=g={tilt_db:.2f}",
        "loudnorm=I=-16:TP=-2:LRA=11",
    ])
    if verbose:
        print(f"اعمال: pitch×{pitch_ratio:.2f} · tempo×{tempo_ratio:.2f} · treble {tilt_db:+.1f}dB")

    r = subprocess.run([ffmpeg(), "-y", "-i", src, "-af", filt,
                        "-c:a", "libopus", "-b:a", "48k", "-ac", "1", out],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"❌ پردازش ناموفق: {(r.stderr or '')[-300:]}")
    a_out = analyze(out)
    if verbose:
        print("out:", json.dumps(a_out, ensure_ascii=False))
        for k in ("f0_median", "centroid_hz", "syll_per_s"):
            print(f"  {k}: {a_src.get(k)} → {a_out.get(k)} (هدف {a_ref.get(k)})")
    return {"src": a_src, "ref": a_ref, "out": a_out,
            "applied": {"pitch": round(pitch_ratio, 3), "tempo": round(tempo_ratio, 3),
                        "treble_db": round(float(tilt_db), 2)}}


def tts_edge(text, out_mp3, voice="fa-IR-FaridNeural", rate="+0%", pitch="+0Hz"):
    import asyncio, edge_tts

    async def go():
        c = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
        await c.save(out_mp3)

    asyncio.run(go())
    return out_mp3


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    a1 = sub.add_parser("analyze"); a1.add_argument("--audio", required=True)
    a2 = sub.add_parser("apply")
    a2.add_argument("--src", required=True); a2.add_argument("--ref", required=True)
    a2.add_argument("-o", "--out", required=True); a2.add_argument("--json", action="store_true")
    a3 = sub.add_parser("tts")
    a3.add_argument("--text", required=True); a3.add_argument("--ref", required=True)
    a3.add_argument("-o", "--out", required=True)
    a3.add_argument("--voice", default="fa-IR-FaridNeural")
    a3.add_argument("--rate", default="+0%"); a3.add_argument("--pitch", default="+0Hz")
    a = ap.parse_args()

    if a.cmd == "analyze":
        print(json.dumps(analyze(a.audio), ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "apply":
        res = apply_match(a.src, a.ref, a.out, verbose=not a.json)
        if a.json:
            print(json.dumps(res, ensure_ascii=False))
        return 0
    if a.cmd == "tts":
        with tempfile.TemporaryDirectory() as td:
            mp3 = os.path.join(td, "t.mp3")
            tts_edge(a.text, mp3, a.voice, a.rate, a.pitch)
            apply_match(mp3, a.ref, a.out)
        print(f"✅ {a.out}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
