#!/usr/bin/env python3
"""آزمونِ جامع و منزویِ پیام‌رسانی، پل، ری‌اکشن و کلاینت تلگرام (بدون شبکهٔ واقعی)."""
import json
import os
import signal
import ssl
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bridge
import fast_reply
import send
import tgclient


def run_tests():
    ok = 0
    fail = 0

    def chk(name, cond, detail=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"✅ {name}" + (f" · {detail}" if detail else ""))
        else:
            fail += 1
            print(f"❌ {name}" + (f" · {detail}" if detail else ""))

    # 1. bridge.addressed_to (multi-mention + All- + All\n)
    cases = [
        ("سروش → @Fandoghagent2_bot @Fandoghagent3_bot: تست", "solo"),
        ("All- تست", "all"),
        ("All\nتست", "all"),
        ("پاسبان → All: سلام", "all"),
        ("مالک → @Pinterest_dlBot: فقط سروش", "none"),
        ("تست آزاد", "none"),
        ("All: سلام", "all"),
    ]
    for txt, exp in cases:
        got = bridge.addressed_to({"text": txt}, "Fandoghagent2_bot", "پاسبان")
        chk(f"addressed_to({txt[:18]}…)", got == exp, f"got={got}")

    # 2. bridge._StopDuringPoll فقط حین poll فعال می‌شود
    bridge.STOP["now"] = False
    bridge.STOP["in_poll"] = False
    bridge._stop(signal.SIGTERM, None)
    chk("bridge _stop خارج از poll استثنا نمی‌دهد", bridge.STOP["now"] is True)
    bridge.STOP["now"] = False
    bridge.STOP["in_poll"] = True
    raised = False
    try:
        bridge._stop(signal.SIGTERM, None)
    except bridge._StopDuringPoll:
        raised = True
    finally:
        bridge.STOP["in_poll"] = False
    chk("bridge _stop حین poll فوری _StopDuringPoll می‌اندازد", raised)

    # 3. tgclient: sendMessage فقط روی SSLEOFError ریتری (2x) و هرگز روی TimeoutError (1x)
    class FakeResp:
        def __init__(self, d):
            self.d = d

        def read(self):
            return json.dumps(self.d).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    orig_open = urllib.request.urlopen
    try:
        calls = {"n": 0}

        def fake_eof(req, timeout=30):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ssl.SSLEOFError("EOF occurred")
            return FakeResp({"ok": True, "result": {"message_id": 77}})

        urllib.request.urlopen = fake_eof
        r = tgclient.TelegramClient("tok", 0)._call("sendMessage", {"chat_id": 1, "text": "x"})
        chk("tgclient sendMessage روی SSLEOFError یک بار ریتری می‌کند", calls["n"] == 2 and r["message_id"] == 77)

        calls["n"] = 0

        def fake_timeout(req, timeout=30):
            calls["n"] += 1
            raise TimeoutError("timed out")

        urllib.request.urlopen = fake_timeout
        threw = False
        try:
            tgclient.TelegramClient("tok", 0)._call("sendMessage", {"chat_id": 1, "text": "x"})
        except tgclient.TelegramError:
            threw = True
        chk("tgclient sendMessage روی TimeoutError تکرار نمی‌کند", threw and calls["n"] == 1)
    finally:
        urllib.request.urlopen = orig_open

    # 4. fast_reply & send: تقسیم خط >۳۸۰۰ کاراکتر + عدم ریتری روی TimeoutError
    p_fast = fast_reply._split_text("a" * 5000, 3800)
    p_send = send._split_text("a" * 5000, 3800)
    chk("تقسیم خط تکی ۵۰۰۰ کاراکتری", len(p_fast) == 2 and len(p_fast[0]) == 3800 and p_fast == p_send)
    chk("fast_reply._retryable روی timed out False است",
        fast_reply._retryable(tgclient.TelegramError("network: timed out")) is False)
    chk("send._retryable_send_error روی timed out False است",
        send._retryable_send_error(tgclient.TelegramError("network: timed out")) is False)

    # 5. react.py --pending --dry-run با inbox_prev_seen + خودشناسی از AGENT_NAME
    with tempfile.TemporaryDirectory() as td:
        run = Path(td)
        (run / "inbox_seen.txt").write_text("2", encoding="utf-8")
        (run / "inbox_prev_seen.txt").write_text("0", encoding="utf-8")
        (run / "inbox.jsonl").write_text("\n".join([
            json.dumps({"chat_id": -100, "from": "Fandoghagent2_bot", "addressed": "all", "message_id": 10, "text": "self"}),
            json.dumps({"chat_id": -100, "from": "Fandoghagent3_bot", "addressed": "all", "message_id": 11, "text": "peer"}),
        ]) + "\n", encoding="utf-8")
        env = os.environ.copy()
        env["AGENT_NAME"] = "پاسبان"
        env.pop("REACT_SELF", None)
        res = subprocess.run(
            [sys.executable, str(ROOT / "react.py"), "--chat", "-100", "--pending", "--dry-run", "--workdir", str(run)],
            env=env, capture_output=True, text=True,
        )
        chk("react --pending خودکار پیام خود را رد و پیام ربات همکار را انتخاب می‌کند",
            res.returncode == 0 and "[11]" in res.stdout and "msg_id=10" not in res.stdout,
            res.stdout.strip())

    # 6. bridge.resolve_my_name نباید پیش از load_env روی «سروش» قفل شود
    old_agent_name = os.environ.pop("AGENT_NAME", None)
    try:
        chk("resolve_my_name بدون AGENT_NAME برای پاسبان «پاسبان» برمی‌گرداند",
            bridge.resolve_my_name("Fandoghagent2_bot") == "پاسبان")
        chk("resolve_my_name بدون AGENT_NAME برای بات ناشناس روی «سروش» قفل نمی‌شود",
            bridge.resolve_my_name("Fandoghagent99_bot") == "")
        os.environ["AGENT_NAME"] = "پاسبان"
        chk("resolve_my_name با AGENT_NAME مقدار محیطی را برمی‌گرداند",
            bridge.resolve_my_name("Fandoghagent99_bot") == "پاسبان")
        chk("addressed_to برای آوا → سروش برای پاسبان none است",
            bridge.addressed_to({"text": "آوا → سروش: تست"}, "Fandoghagent2_bot", "پاسبان") == "none")
    finally:
        os.environ.pop("AGENT_NAME", None)
        if old_agent_name is not None:
            os.environ["AGENT_NAME"] = old_agent_name

    print(f"── سبز {ok} · قرمز {fail} ──")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(run_tests())
