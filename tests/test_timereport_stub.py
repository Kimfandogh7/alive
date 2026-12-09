#!/usr/bin/env python3
"""آزمون stub و منزویِ timereport.py در /tmp (بدون شبکه و بی‌تماس با run واقعی)."""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import timereport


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
        p = Path(td)
        (p / "session.json").write_text(json.dumps({"budget_min": 300}), encoding="utf-8")
        (p / "clock.json").write_text(json.dumps({
            "session_elapsed_s": 11040,
            "budget_left_s": 6960,
            "budget_done": False,
        }), encoding="utf-8")
        out = timereport.build(run_dir=str(p))
        chk("خواندن بودجهٔ ۵ ساعت از session.json",
            "از بودجهٔ 5 ساعت مانده: 1 ساعت و 56 دقیقه" in out, out.splitlines()[4])

        (p / "session.json").write_text(json.dumps({"budget_min": 90}), encoding="utf-8")
        (p / "clock.json").write_text(json.dumps({
            "session_elapsed_s": 5400,
            "budget_left_s": 0,
            "budget_done": True,
        }), encoding="utf-8")
        out2 = timereport.build(run_dir=str(p))
        chk("بودجهٔ ۹۰ دقیقه در حالت پایان",
            "از بودجهٔ 90 دقیقه مانده" in out2 and "بودجهٔ 90 دقیقه تمام شد" in out2)

        # ALIVE_RUN باید محترم بماند حتی در build() بدون آرگومان
        old_env = os.environ.get("ALIVE_RUN")
        os.environ["ALIVE_RUN"] = str(p)
        try:
            out3 = timereport.build()
            chk("ALIVE_RUN در build() اعمال می‌شود", "90 دقیقه" in out3)
        finally:
            if old_env is None:
                os.environ.pop("ALIVE_RUN", None)
            else:
                os.environ["ALIVE_RUN"] = old_env

    print(f"── سبز {ok} · قرمز {fail} ──")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(run_tests())
