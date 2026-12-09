#!/usr/bin/env python3
"""آزمون منزوی (بدون شبکه و بدون دست‌زدن به run واقعی) برای:
- wait_for_message.py (به‌روزرسانی اتمی inbox_seen.txt و inbox_prev_seen.txt)
- react.py --pending --dry-run (یافتن پیام‌های تازه حتی پس از پیشروی inbox_seen توسط wait_for_message)
- send.py (_retryable_send_error: عدم تکرار روی TimeoutError، تکرار روی SSLEOFError/429)
- guard_repo.py (تشخیص توکن بعد از \\n در رشته‌های JSON بدون نوشتن توکن واقعی در کد)
- state.py (صفر شدن left_min و تبدیل وضعیت به offline پس از انقضای بودجه)
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

OK, BAD = 0, 0


def check(name, cond, detail=""):
    global OK, BAD
    if cond:
        OK += 1
        print(f"✅ {name}" + (f" · {detail}" if detail else ""))
    else:
        BAD += 1
        print(f"❌ {name}" + (f" · {detail}" if detail else ""))


def main():
    import guard_repo
    import send
    import state

    # ۱) عدم ریتری روی TimeoutError در send.py
    check(
        "send.py عدم ریتری روی Timeout",
        not send._retryable_send_error("network: The read operation timed out")
        and send._retryable_send_error("network: [SSL: UNEXPECTED_EOF_WHILE_READING]")
        and send._retryable_send_error("429: rate limited"),
    )

    # ۲) تشخیص توکن پس از \n در JSON توسط guard_repo.py (ساخت پویا در حافظه)
    dyn_tok = "1234567890:" + ("A" * 35)
    fake_json = '{"msg": "line1\\n' + dyn_tok + '"}'
    matched = any(p.search(fake_json) for p, _ in guard_repo.SECRET_PATTERNS)
    check("guard_repo تشخیص توکن بعد از \\n در JSON", matched)

    # ۳) state.py روی بودجهٔ منفی: left_min=0.0 و status=offline
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        (td_path / "clock.json").write_text(
            json.dumps({"budget_left_min": -8.4, "budget_done": True}), encoding="utf-8"
        )
        old_run = state.RUN
        try:
            state.RUN = td_path
            st = state.collect()
            check(
                "state.py بودجهٔ منقضی‌شده → left_min=0.0 و offline",
                st["left_min"] == 0.0 and st["status"] == "offline",
                f"left_min={st['left_min']} status={st['status']}",
            )
        finally:
            state.RUN = old_run

    # ۳.۵) bus_mirror.py الگوی «اول ارسال، بعد علامت»: اگر post_bus شکست بخورد tg_upto جلو نمی‌رود
    import bus_mirror
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        (td_path / "inbox.jsonl").write_text(
            json.dumps({"chat_id": bus_mirror.GROUP, "from_bot": False, "text": "تست آینه"}) + "\n",
            encoding="utf-8",
        )
        old_in, old_out, old_st, old_post, old_brows = (
            bus_mirror.INBOX, bus_mirror.OUTBOX, bus_mirror.STATE, bus_mirror.post_bus, bus_mirror.bus_rows
        )
        try:
            bus_mirror.INBOX = td_path / "inbox.jsonl"
            bus_mirror.OUTBOX = td_path / "outbox.jsonl"
            bus_mirror.STATE = td_path / "mirror_state.json"
            bus_mirror.bus_rows = lambda: []
            bus_mirror.post_bus = lambda txt: (False, "net err")
            st_m = {"tg_upto": 0, "bus_upto": 0, "out_upto": 0, "sent": []}
            bus_mirror.cycle(st_m)
            check("bus_mirror در شکست ارسال، tg_upto را جلو نمی‌برد (۰ می‌ماند)", st_m["tg_upto"] == 0)
            bus_mirror.post_bus = lambda txt: (True, "ok")
            bus_mirror.cycle(st_m)
            check("bus_mirror پس از ارسال موفق، tg_upto=1 می‌شود", st_m["tg_upto"] == 1)
        finally:
            bus_mirror.INBOX, bus_mirror.OUTBOX, bus_mirror.STATE = old_in, old_out, old_st
            bus_mirror.post_bus, bus_mirror.bus_rows = old_post, old_brows

    # ۴) چرخهٔ wait_for_message -> react.py --pending --dry-run در پوشهٔ موقت
    with tempfile.TemporaryDirectory() as td:
        inbox = os.path.join(td, "inbox.jsonl")
        rows = [
            {"chat_id": -100999, "message_id": 101, "from": "owner", "from_bot": False,
             "addressed": "all", "reply_expected": True, "text": "All - سلام", "ts": "2026-12-09T14:00:00+00:00"},
            {"chat_id": -100999, "message_id": 102, "from": "Pinterest_dlBot", "from_bot": True,
             "addressed": "all", "reply_expected": True, "text": "سروش → All: تست", "ts": "2026-12-09T14:00:05+00:00"},
        ]
        with open(inbox, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

        env = dict(os.environ, ALIVE_RUN=td, AGENT_NAME="سروش", REACT_SELF="Pinterest_dlBot")
        r_wait = subprocess.run(
            [sys.executable, str(ROOT / "wait_for_message.py"), "--workdir", td, "--max-wait", "2"],
            capture_output=True, text=True, env=env,
        )
        check("خروج فوری wait_for_message با [WAKE]", r_wait.returncode == 0 and "[WAKE]" in r_wait.stdout)
        check(
            "ذخیرهٔ inbox_seen=2 و inbox_prev_seen=0",
            Path(td, "inbox_seen.txt").read_text().strip() == "2"
            and Path(td, "inbox_prev_seen.txt").read_text().strip() == "0",
        )

        r_react = subprocess.run(
            [sys.executable, str(ROOT / "react.py"), "--pending", "--chat", "-100999", "--workdir", td, "--dry-run"],
            capture_output=True, text=True, env=env,
        )
        check(
            "react.py --pending پس از wait_for_message فقط پیام ۱۰۱ را می‌گیرد و پیام خودمان (۱۰۲) را رد می‌کند",
            r_react.returncode == 0 and "[101]" in r_react.stdout and "102" not in r_react.stdout,
            r_react.stdout.strip().splitlines()[-1] if r_react.stdout.strip() else "",
        )

    print(f"── سبز {OK} · قرمز {BAD} ──")
    return 0 if BAD == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
