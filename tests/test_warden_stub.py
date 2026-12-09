#!/usr/bin/env python3
"""آزمون stub و منزویِ warden.py در /tmp (بدون دست‌زدن به پروسه‌های واقعی)."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import warden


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

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        orig_run, orig_state, orig_log = warden.RUN, warden.STATE, warden.LOG
        orig_popen = subprocess.Popen
        warden.RUN = tmp
        warden.STATE = tmp / "warden_state.json"
        warden.LOG = tmp / "warden.log"
        try:
            # 1. ذخیره اتمی warden_state.json
            warden.save_state({"sent": {"k": 123}})
            chk("ذخیره اتمی warden_state.json",
                json.loads(warden.STATE.read_text())["sent"]["k"] == 123
                and not warden.STATE.with_suffix(".json.tmp").exists())

            # 2. پنجرهٔ بودجه پس از خواب طولانی (left = -15) هشدار budget-end نسازد
            (tmp / "clock.json").write_text(json.dumps({"budget_left_min": -15.0}), encoding="utf-8")
            probs = []
            warden.check_budget(probs, heal=False)
            chk("بودجهٔ منقضی‌شده در خواب (-15m) هشدار تکراری نمی‌دهد", len(probs) == 0, str(probs))

            # 3. پنجرهٔ واقعی بودجه (left = 4.5) هشدار budget<5 بدهد
            (tmp / "clock.json").write_text(json.dumps({"budget_left_min": 4.5}), encoding="utf-8")
            probs = []
            warden.check_budget(probs, heal=False)
            chk("پنجرهٔ واقعی ۴٫۵m → budget<5", any(k == "budget<5" for k, _ in probs), str(probs))

            # 4. repair('presence') باید --loop 120 را با chat از presence.json بالا بیاورد
            (tmp / "presence.json").write_text(json.dumps({"chat": "-100999", "message_id": 8}), encoding="utf-8")
            launched = []

            def fake_popen(cmd, **kw):
                launched.append(cmd)
                return None

            subprocess.Popen = fake_popen
            res = warden.repair("presence", "test")
            chk("تعمیر presence با --loop 120 بالا می‌آید",
                res and launched and "--loop" in launched[0] and "-100999" in launched[0],
                str(launched))
        finally:
            subprocess.Popen = orig_popen
            warden.RUN, warden.STATE, warden.LOG = orig_run, orig_state, orig_log

    print(f"── سبز {ok} · قرمز {fail} ──")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(run_tests())
