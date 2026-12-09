"""آزمونِ stub برای نوشتنِ اتمیِ session.json در clock.py و bridge.py.

بدونِ شبکه و بدونِ لمسِ runِ واقعی؛ فقط یک پوشهٔ موقت.
اجرا: `python3 tests/test_session_stub.py`
"""
import json, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
import clock  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))


d = Path(tempfile.mkdtemp(prefix="session_stub_"))

# ۱) ساختِ تازه
s = clock.session_anchor(str(d), 300)
check("ساختِ session.json", (d / "session.json").exists())
check("قابلِ خواندنِ JSON", s.get("budget_min") == 300, json.dumps(s, ensure_ascii=False))
check("بدونِ فایلِ .tmp", not (d / "session.json.tmp").exists())

# ۲) idem‌پوتان: اجرایِ دوم لنگرِ قبلی را بازنمی‌سازد
s2 = clock.session_anchor(str(d), 300)
check("یک‌بار نوشته می‌شود (idem‌پوتان)", s2.get("started_at") == s.get("started_at"))

# ۳) فایلِ ناقص/۰بایت → بازیافت، نه کرش
(d / "session.json").write_text("", encoding="utf-8")
s3 = clock.session_anchor(str(d), 120)
ok = False
try:
    ok = json.loads((d / "session.json").read_text(encoding="utf-8")).get("budget_min") == 120
except Exception:
    ok = False
check("بازیافتِ session.jsonِ ناقص", ok)

# ۴) write_atomic هیچ‌وقت فایلِ .tmp باقی نمی‌گذارد
clock.write_atomic(str(d / "x.json"), {"a": 1})
check("write_atomic تمیز", (d / "x.json").exists() and not (d / "x.json.tmp").exists())

print("── نتایج ──")
bad = 0
for name, ok, detail in results:
    print(("✅" if ok else "❌"), name)
    if not ok:
        bad += 1
        if detail:
            print("     ", detail)
print(f"── سبز {len(results)-bad} · قرمز {bad} ──")
sys.exit(1 if bad else 0)
