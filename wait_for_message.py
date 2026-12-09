"""منتظر می‌ماند تا پیام تازه‌ای در inbox برسد، بعد برمی‌گردد تا agent فکر کند.

این همان «بودن در مرحلهٔ ۵» است: منتظر رویداد → بیدار → تصمیم → دوباره منتظر.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
import time
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)


def _self_usernames():
    names = {s.strip().lstrip("@").lower() for s in os.environ.get("REACT_SELF", "").split(",") if s.strip()}
    me_agent = os.environ.get("AGENT_NAME", "").strip()
    for candidate in (os.path.join(BASE, "agents.json"), os.path.join(BASE, "docs", "agents.json")):
        if os.path.exists(candidate) and me_agent:
            try:
                ag = json.loads(open(candidate, encoding="utf-8").read())
                val = ag.get(me_agent)
                if isinstance(val, dict):
                    val = val.get("bot") or val.get("username")
                if val:
                    names.add(str(val).strip().lstrip("@").lower())
            except Exception:
                pass
    return names


def auto_react_awake(workdir, rows):
    """وقتی wait_for_message در نوبتِ فعالِ Arena بیدار است و پیام را واقعاً می‌خواند،
    روی پیام‌های خطاب به ایجنت یا پیام‌های مالک ری‌اکشن 👀 می‌زند و در reacted.json ثبت می‌کند."""
    try:
        import config as cfg_mod
        import react as react_mod
        from tgclient import TelegramClient
        cfg_mod.load_env()
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            return
        self_names = _self_usernames()
        reacted = react_mod.load_reacted(workdir)
        targets = []
        seen_keys = set()
        for r in rows:
            chat_id = r.get("chat_id")
            msg_id = r.get("message_id")
            if not chat_id or not msg_id:
                continue
            sender = (r.get("from") or "").strip().lstrip("@").lower()
            if sender and sender in self_names:
                continue
            if r.get("reply_expected", False) or r.get("addressed") in ("all", "solo"):
                k = f"{chat_id}:{msg_id}"
                if k not in reacted and k not in seen_keys:
                    seen_keys.add(k)
                    targets.append((chat_id, msg_id, k))
        if not targets:
            return
        targets = targets[-3:]

        def _one(item):
            cid, mid, key = item
            try:
                TelegramClient(token, 0).set_message_reaction(cid, mid, "👀")
                return (key, mid, True, "")
            except Exception as e:
                return (key, mid, False, str(e))

        with ThreadPoolExecutor(max_workers=min(4, len(targets))) as ex:
            res = list(ex.map(_one, targets))
        out = []
        for key, mid, ok, err in res:
            if ok:
                reacted[key] = "👀"
                out.append(f"{mid}✅")
            else:
                out.append(f"{mid}❌({err[:40]})")
        react_mod.save_reacted(workdir, reacted)
        print(f"  [ری‌اکشن خودکار 👀 در نوبت فعال] {' · '.join(out)}", flush=True)
    except Exception as e:
        print(f"  [خطای ری‌اکشن خودکار] {e}", flush=True)


def count_lines(path):
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as f:
        return sum(1 for line in f if line.strip())


def _write_atomic(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def mark_seen(workdir, n, prev_n=None):
    if prev_n is not None:
        _write_atomic(os.path.join(workdir, "inbox_prev_seen.txt"), str(prev_n))
    _write_atomic(os.path.join(workdir, "inbox_seen.txt"), str(n))


def seen(workdir):
    p = os.path.join(workdir, "inbox_seen.txt")
    if not os.path.exists(p):
        return 0
    try:
        return int(open(p).read().strip() or 0)
    except Exception:
        return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=os.environ.get("ALIVE_RUN") or os.environ.get("WORKDIR") or "run")
    ap.add_argument("--max-wait", type=float, default=240)
    ap.add_argument("--poll", type=float, default=0.5)
    ap.add_argument("--auto-react", action="store_true", help="ری‌اکشن اختیاری 👀 هنگام بیدارشدن در نوبت فعال")
    ap.add_argument("--no-react", action="store_true", help="سازگاری با قبل")
    ap.add_argument("--no-mark-seen", action="store_true", help="عدم به‌روزرسانی خودکار inbox_seen هنگام بیدارشدن")
    a = ap.parse_args()

    workdir = a.workdir if os.path.isabs(a.workdir) else os.path.join(BASE, a.workdir)
    inbox = os.path.join(workdir, "inbox.jsonl")

    start = time.time()
    while time.time() - start < a.max_wait:
        n = count_lines(inbox)
        prev_n = seen(workdir)
        if n > prev_n:
            rows = [json.loads(l) for l in open(inbox, encoding="utf-8") if l.strip()]
            new = rows[prev_n:]
            # قانون ۱۰: همه را بخوان، ولی فقط برای تگ‌شده‌ها بیدار شو
            actionable = [r for r in new if r.get("reply_expected", True)]
            for r in new:
                if r.get("reply_expected", True):
                    continue
                print(f"  [خواندم] {r.get('from','?')}: {r['text'][:300]}")
            if actionable:
                if not a.no_mark_seen:
                    mark_seen(workdir, n, prev_n=prev_n)
                if a.auto_react and not a.no_react:
                    auto_react_awake(workdir, new)
                print(f"[WAKE] {len(actionable)} پیام خطاب به من پس از {time.time() - start:.2f}s انتظار")
                for r in actionable:
                    print(f"  · chat={r['chat_id']} · msg_id={r.get('message_id')} · "
                          f"addr={r.get('addressed')} · {r.get('ts', '')[11:19]}")
                    print(f"    {r['text']}")
                # بودجه را همین‌جا بیاور تا یک دور اضافهٔ cat clock.json لازم نباشد
                try:
                    c = json.load(open(os.path.join(workdir, "clock.json"), encoding="utf-8"))
                    print(f"  [بودجه] مانده {c['budget_left_min']:.0f} دقیقه · تیک {c['ticks']}")
                except Exception:
                    pass
                return 0
            mark_seen(workdir, n, prev_n=prev_n)
            print(f"[WAKE] فقط پیام‌های دیگران بود ({len(new)}) — خواندم، جواب نمی‌دهم")
        time.sleep(a.poll)

    print(f"[IDLE] {a.max_wait:.0f}s انتظار، پیام تازه‌ای نرسید — حلقه ادامه دارد")
    return 0


if __name__ == "__main__":
    sys.exit(main())
