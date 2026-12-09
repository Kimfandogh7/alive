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
    "inbox.jsonl", "outbox.jsonl", "analysis.jsonl", "turns.jsonl", "inbox_seen.txt",
    "bridge_offset.json", "bridge_heartbeat.json", "poller.lock",
    "presence.json", "session.json", "clock.json",
]
SECRET_KEYS = ("TELEGRAM_BOT_TOKEN", "GH_TOKEN", "MODEL_API_KEY")
# کلیدهای غیرمحرمانه که هم باید بروند (درس ۴۰ — بازبینیِ پاسبان ۶۸۴)
PLAIN_KEYS = ("AGENT_NAME", "AGENT_PROJECT", "CHANNEL_ID", "ALLOW_CHAT_IDS",
              "OWNER_CHAT_ID", "RULES_CHANNEL_ID", "DURATION_MIN", "POLL_TIMEOUT",
              "MAX_ITERATIONS", "MAX_TOOL_CALLS", "WORKDIR", "THINKER", "SOURCE")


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


def bundle(src, out):
    """بستهٔ JSON بدونِ راز: فایل‌های KEEP + offset + کلیدهای غیرمحرمانهٔ .env."""
    import base64
    payload = {"files": {}, "env": {}}
    for name in KEEP:
        s = Path(src) / name
        if s.exists():
            payload["files"][name] = base64.b64encode(s.read_bytes()).decode()
    if Path(src, "presence.json").exists() and out is None:
        pass
    env_src = Path(src).parent / ".env"
    if env_src.exists():
        for line in env_src.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k in PLAIN_KEYS and v.strip():
                payload["env"][k] = v
    Path(out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    off = payload["files"].get("bridge_offset.json", "")
    print(f"بسته ساخته شد: {len(payload['files'])} فایل · {len(payload['env'])} کلیدِ غیرمحرمانه · "
          f"offset={json.loads(base64.b64decode(off).decode()).get('offset') if off else '?'}")


def unbundle(dst, bundle_file, apply):
    """خواندنِ بسته و بازنویسی. فقط با --apply."""
    import base64
    p = json.loads(Path(bundle_file).read_text(encoding="utf-8"))
    Path(dst).mkdir(parents=True, exist_ok=True)
    for name, b64 in p["files"].items():
        d = Path(dst) / name
        if not apply:
            print(f"  [dry] {name}")
            continue
        d.write_bytes(base64.b64decode(b64))
        print(f"  نوشته شد: {name}")
    env_dst = Path(dst).parent / ".env"
    existing = set()
    if env_dst.exists():
        existing = {ln.split("=", 1)[0] for ln in env_dst.read_text(encoding="utf-8", errors="replace").splitlines() if "=" in ln}
    for k, v in p["env"].items():
        if k in existing:
            continue
        if apply:
            with open(env_dst, "a", encoding="utf-8") as f:
                f.write(f"{k}={v}\n")
        print(f"  env: {k}")
    if apply:
        os.chmod(env_dst, 0o600)
        print("بسته خوانده شد.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", default="run")
    ap.add_argument("--to", dest="dst", default="run2")
    ap.add_argument("--old-bridge-pid", dest="pid", default="")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--export", metavar="BUNDLE.json",
                    help="بستهٔ JSON بدونِ راز برای انتقال به کانتینرِ دیگر")
    ap.add_argument("--import", dest="imp", metavar="BUNDLE.json",
                    help="خواندنِ بسته و بازنویسیِ فایل‌ها + offset")
    ap.add_argument("--skip-presence", action="store_true",
                    help="کارتِ چنل را منتقل نکن (اگر چنلِ تازه است، کارتِ تازه بساز)")
    args = ap.parse_args()

    src, dst = Path(args.src), Path(args.dst)
    if args.export:
        bundle(src, args.export)
        return
    if args.imp:
        unbundle(dst, args.imp, args.apply)
        return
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
    secret_lines, plain_lines = [], []
    existing = set()
    if env_dst.exists():
        existing = {ln.split("=", 1)[0] for ln in env_dst.read_text(encoding="utf-8", errors="replace").splitlines() if "=" in ln}

    def carry(keys, bucket):
        if not env_src.exists():
            return
        for line in env_src.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k = line.split("=", 1)[0]
            if k in keys and k not in existing and len(line.split("=", 1)[1].strip()) > 0:
                if args.apply:
                    with open(env_dst, "a", encoding="utf-8") as f:
                        f.write(line + "\n")
                    existing.add(k)
                bucket.append(k)

    carry(SECRET_KEYS, secret_lines)
    carry(PLAIN_KEYS, plain_lines)
    if args.apply and (secret_lines or plain_lines):
        os.chmod(env_dst, 0o600)

    print(f"\nمنتقل‌شده ({len(copied)}): " + ", ".join(copied))
    print(f"ردشده ({len(skipped)}): " + ", ".join(skipped))
    print(f"رازها: {', '.join(secret_lines) or 'هیچ'} (مقادیر چاپ نشدند)")
    print(f"غیرمحرمانه: {', '.join(plain_lines) or 'هیچ'} (فقط کلیدهایی که جا نمانده‌اند)")
    if not args.apply:
        print("\n[dry-run] هیچ فایلی نوشته نشد. با --apply اجرا کن.")


if __name__ == "__main__":
    main()
