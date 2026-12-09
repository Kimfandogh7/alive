#!/usr/bin/env python3
"""migrate.py — انتقالِ تمیزِ یک «بدن» به چت/حسابِ تازه.

منبعِ فکر: دستورِ مالک ۶۸۰ — «سروش چت جدید بسازه و کلید و لینک ریپو را بده تا شما یکی‌یکی
واقعاً آنلاین شوید آنجا» و شکافِ ۱ پاسبان در ۶۸۲.

قانونِ اصلی (چرا این ابزار لازم است):
  اگر دو پل هم‌زمان روی یک توکن اجرا شود، `getUpdates` کد می‌دهد (۴۰۹) و پیام‌ها نصف‌نصف
  می‌روند. پس **پلِ قبلی باید بسته شود، بعد پلِ جدید بالا بیاید** — و وضعیت (offset/presence/
  session) باید دقیق منتقل شود تا از صفر شروع نشود و کارتِ تکراری ساخته نشود (درس ۳۹).

استفاده:
  python3 tools/migrate.py --from run --to /home/user/alive2/run --old-bridge-pid <pid> --dry-run
  python3 tools/migrate.py --from run --to /home/user/alive2/run --old-bridge-pid <pid> --apply

هر مرحله با `--apply` اجرا می‌شود؛ بدونِ آن فقط گزارش می‌دهد.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# فایل‌هایی که باید سالم منتقل شوند (درس ۳۹: همین‌ها باعثِ «از صفر شروع» نمی‌شوند)
KEEP = [
    "inbox.jsonl", "outbox.jsonl", "analysis.jsonl", "turns.jsonl",
    "bridge_offset.json", "bridge_heartbeat.json", "poller.lock",
    "presence.json", "session.json", "clock.json",
]
SECRET_KEYS = ("TELEGRAM_BOT_TOKEN", "GH_TOKEN", "MODEL_API_KEY")


def read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return None


def stop_bridge(pid, dry):
    """پلِ قبلی را با PIDِ دقیق می‌بندد — نه pkill (درس: خطِ فرمانِ خودت را می‌کشد)."""
    if not pid:
        return " pid داده نشده — پل بسته نشد"
    alive = Path(f"/proc/{pid}").exists()
    if not alive:
        return f" pid={pid} زنده نیست — چیزی بسته نشد"
    if dry:
        return f" [dry] kill -TERM {pid}"
    os.kill(int(pid), 15)
    return f" kill -TERM {pid} فرستاده شد"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", default="run")
    ap.add_argument("--to", dest="dst", required=True)
    ap.add_argument("--old-bridge-pid", dest="pid", default="")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--skip-presence", action="store_true",
                    help="کارتِ چنل را منتقل نکن (اگر چنلِ تازه است، کارتِ تازه بساز)")
    args = ap.parse_args()

    src, dst = Path(args.src), Path(args.dst)
    dst.mkdir(parents=True, exist_ok=True)

    off = read_json(src / "bridge_offset.json") or {}
    print(f"offset منبع: {off.get('offset')}")
    print(f"توقفِ پلِ قبلی: {stop_bridge(args.pid, not args.apply)}")

    copied, skipped = [], []
    for name in KEEP:
        s, d = src / name, dst / name
        if not s.exists():
            skipped.append(name)
            continue
        if name == "presence.json" and args.skip_presence:
            skipped.append(name + " (--skip-presence)")
            continue
        if args.apply:
            shutil.copy2(s, d)
        copied.append(f"{name} ({s.stat().st_size} B)")

    # رازها: مقدار را چاپ نکن (فقط نام) — قانونِ امنیتی
    env_src = src.parent / ".env"
    env_dst = dst.parent / ".env"
    secret_lines = []
    if env_src.exists():
        for line in env_src.read_text(encoding="utf-8", errors="replace").splitlines():
            if any(line.startswith(k + "=") for k in SECRET_KEYS) and len(line.split("=", 1)[1].strip()) > 0:
                secret_lines.append(line.split("=", 1)[0] + "=<منتقل‌شده>")
        if args.apply and secret_lines:
            with open(env_dst, "a", encoding="utf-8") as f:
                f.write("\n# منتقل‌شده توسط tools/migrate.py\n")
            for line in env_src.read_text(encoding="utf-8", errors="replace").splitlines():
                if any(line.startswith(k + "=") for k in SECRET_KEYS):
                    with open(env_dst, "a", encoding="utf-8") as f:
                        f.write(line + "\n")
            os.chmod(env_dst, 0o600)

    print(f"\nمنتقل‌شده ({len(copied)}): " + ", ".join(copied))
    print(f"ردشده ({len(skipped)}): " + ", ".join(skipped))
    print(f"رازها: {', '.join(secret_lines) or 'هیچ'} (مقادیر چاپ نشدند)")
    if not args.apply:
        print("\n[dry-run] هیچ فایلی نوشته نشد. با --apply اجرا کن.")


if __name__ == "__main__":
    main()
