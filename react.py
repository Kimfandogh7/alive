"""ریاکشن روی پیام — قانون «فقط وقتی خواندم».

استفاده:
    python3 react.py --chat <id> --msg <message_id> [<id2> ...] [--emoji 👀]
    python3 react.py --chat <id> --msg-id <message_id>
    python3 react.py --last --chat <id>          # آخرین پیام آن چت
    python3 react.py --pending --chat <id>       # چاپ و ریاکشن روی پیام‌های All/solo خوانده‌نشدهٔ ثبت‌نشده
    python3 react.py --last --chat <id> --dry-run  # فقط پیش‌نمایش، بدونِ ارسال

نکات:
  * `--msg` چند عدد می‌پذیرد.
  * اگر ریاکشنِ یک پیام با 400 شکست بخورد (پیامِ قدیمی/حذف‌شده)، برنامه متوقف
    نمی‌شود؛ بقیه اجرا و در پایان کدِ خروج ۲ می‌شود.
  * ریاکشن‌هایِ موفق در `run/reacted.json` ثبت می‌شود تا `--pending` تکرار نزند.
"""
import argparse, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg_mod
from tgclient import TelegramClient, TelegramError


def load_reacted(workdir):
    p = os.path.join(workdir, "reacted.json")
    if os.path.exists(p):
        try:
            return json.loads(open(p, encoding="utf-8").read())
        except Exception:
            pass
    return {}


def save_reacted(workdir, data):
    os.makedirs(workdir, exist_ok=True)
    p = os.path.join(workdir, "reacted.json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chat", type=int, required=True)
    ap.add_argument("--msg", "--msg-id", dest="msgs", type=int, nargs="+", default=[])
    ap.add_argument("--last", action="store_true")
    ap.add_argument("--pending", action="store_true", help="ریاکشن فقط روی پیام‌های خوانده‌نشدهٔ All/solo که هنوز ریاکشن نخورده‌اند")
    ap.add_argument("--emoji", default="👀")
    ap.add_argument("--workdir", default=os.environ.get("ALIVE_RUN") or os.environ.get("WORKDIR") or "run")
    ap.add_argument("--dry-run", action="store_true", help="فقط پیش‌نمایش، بدونِ ارسال")
    a = ap.parse_args()

    msgs = list(a.msgs or [])
    if a.pending:
        seen_n = 0
        sp = os.path.join(a.workdir, "inbox_seen.txt")
        if os.path.exists(sp):
            try:
                seen_n = int(open(sp, encoding="utf-8").read().strip() or 0)
            except Exception:
                seen_n = 0
        reacted = load_reacted(a.workdir)
        # قانون ۲.۵ پروتکل: «All →» همه ریاکشن می‌زنند، «@ربات →» فقط همان ربات.
        # پس ریاکشنِ ربات‌های دیگر نباید رد شود؛ فقط پیامِ خودِ ما رد شود (REACT_SELF + docs/agents.json).
        cfg_mod.load_env()
        self_names = {s.strip().lstrip("@").lower() for s in os.environ.get("REACT_SELF", "").split(",") if s.strip()}
        ag_path = Path(__file__).resolve().parent / "docs" / "agents.json"
        me_agent = os.environ.get("AGENT_NAME", "").strip()
        if ag_path.exists() and me_agent:
            try:
                ag = json.loads(ag_path.read_text(encoding="utf-8"))
                if ag.get(me_agent):
                    self_names.add(str(ag[me_agent]).strip().lstrip("@").lower())
            except Exception:
                pass
        rows = [json.loads(l) for l in open(os.path.join(a.workdir, "inbox.jsonl"), encoding="utf-8") if l.strip()]
        if seen_n >= len(rows):
            psp = os.path.join(a.workdir, "inbox_prev_seen.txt")
            if os.path.exists(psp):
                try:
                    seen_n = int(open(psp, encoding="utf-8").read().strip() or 0)
                except Exception:
                    seen_n = max(0, len(rows) - 5)
            else:
                seen_n = max(0, len(rows) - 5)
        for idx, r in enumerate(rows, 1):
            if idx <= seen_n or r.get("chat_id") != a.chat:
                continue
            sender = (r.get("from") or "").strip().lstrip("@").lower()
            if sender and sender in self_names:
                continue
            if r.get("addressed") not in ("all", "solo"):
                continue
            mid = r.get("message_id")
            if mid and f"{a.chat}:{mid}" not in reacted:
                print(f"  [خوانده شد #{idx} msg_id={mid}] {r.get('text', '')[:120].replace(chr(10), ' ')}")
                msgs.append(mid)
    elif a.last or not msgs:
        rows = [json.loads(l) for l in open(os.path.join(a.workdir, "inbox.jsonl"), encoding="utf-8") if l.strip()]
        mine = [r for r in rows if r.get("chat_id") == a.chat]
        if not mine:
            print("پیامی از این چت نیست")
            return 1
        mid = mine[-1].get("message_id")
        if not mid:
            print("این پیام message_id ندارد (پل قدیمی بود؟)")
            return 1
        msgs = [mid]

    if not msgs:
        print("پیام تازه‌ای برای ریاکشن نیست.")
        return 0

    if a.dry_run:
        print(f"🔎 dry-run: ریاکشن {a.emoji} روی {msgs} در {a.chat}")
        return 0

    cfg_mod.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    cli = TelegramClient(token, 0)
    reacted = load_reacted(a.workdir)
    ok_count = 0
    for mid in msgs:
        key = f"{a.chat}:{mid}"
        try:
            cli.set_message_reaction(a.chat, mid, a.emoji)
            reacted[key] = a.emoji
            ok_count += 1
            print(f"✅ ریاکشن {a.emoji} روی پیام {mid} در {a.chat}")
        except TelegramError as e:
            print(f"❌ پیام {mid}: {e}")
    save_reacted(a.workdir, reacted)
    print(f"جمع: {ok_count} موفق · {len(msgs) - ok_count} ناموفق")
    return 0 if ok_count == len(msgs) else 2


if __name__ == "__main__":
    sys.exit(main())
