"""آزمونِ stub برای presence.py — بدونِ هیچ تماس به کارتِ واقعیِ چنل.

هرگز `presence.jsonِ` واقعی را لمس نمی‌کند؛ فقط از `ALIVE_RUN` در یک پوشهٔ
موقت استفاده می‌کند. اجرا: `python3 tests/test_presence_stub.py`

پوشش:
  • یکتاکاریِ ALIVE_RUN (اگر فایل آنجا نباشد، به runِ واقعی سقوط نکند)
  • بودجهٔ منفی → «مانده 0 دقیقه» (نه «-۲»)
  • بودجهٔ تهی/منقضی → کارت 🔴 و آفلاین
  • خطِ آفلاین دارای UTC
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
results = []


def run_case(name, clock, session, checks):
    d = Path(tempfile.mkdtemp(prefix="presence_stub_"))
    if clock is not None:
        (d / "clock.json").write_text(json.dumps(clock), encoding="utf-8")
    if session is not None:
        (d / "session.json").write_text(json.dumps(session), encoding="utf-8")
    env = {**os.environ, "ALIVE_RUN": str(d), "AGENT_NAME": "بیدار",
           "TELEGRAM_BOT_TOKEN": "stub"}
    code = (
        "import json,sys;"
        "sys.path.insert(0,%r);"
        "import presence as p;"
        "print(json.dumps({'budget':p.budget_line(),'online':p.is_online(),"
        "'render':p.render()}, ensure_ascii=False))" % str(REPO)
    )
    out = subprocess.run([sys.executable, "-c", code], env=env,
                         capture_output=True, text=True)
    if out.returncode != 0:
        results.append((name, False, f"اجرا نشد: {out.stderr[:200]}"))
        return
    got = json.loads(out.stdout.strip().splitlines()[-1])
    for desc, ok in checks(got):
        results.append((f"{name} · {desc}", ok, json.dumps(got, ensure_ascii=False)[:200]))


run_case("یکتاکاریِ ALIVE_RUN", None, None, lambda g: [
    ("بودجه نامعلوم (نه سقوط به runِ واقعی)", g["budget"] == "⏳ بودجه: نامعلوم"),
])

run_case("بودجهٔ منفی", {"budget_left_min": -2.3, "budget_done": True},
         {"started_at": "2026-12-09T11:01:16+00:00", "budget_min": 300},
         lambda g: [
             ("مانده 0 دقیقه", g["budget"] == "⏳ مانده 0 دقیقه"),
             ("آفلاین", g["online"] is False),
             ("کارت 🔴", "🔴" in g["render"]),
             ("خطِ آفلاین دارای UTC", "UTC" in g["render"]),
         ])

run_case("بودجهٔ مثبت", {"budget_left_min": 5.0, "budget_done": False},
         {"started_at": "2026-12-09T11:01:16+00:00", "budget_min": 300},
         lambda g: [
             ("مانده 5 دقیقه", g["budget"] == "⏳ مانده 5 دقیقه"),
         ])

print("── نتایج ──")
bad = 0
for name, ok, detail in results:
    print(("✅" if ok else "❌"), name)
    if not ok:
        bad += 1
        print("     ", detail)
print(f"── سبز {len(results)-bad} · قرمز {bad} ──")
sys.exit(1 if bad else 0)
