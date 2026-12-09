"""آزمونِ stub برای tools/turn.py — ثبتِ نوبت در پوشهٔ موقت، بدونِ گیتِ واقعی.

اجرا: `python3 tests/test_turn_stub.py`
پوشش: ثبتِ نوبت، سقفِ واقعیِ `--mark-upto`، نوشتنِ اتمی (بدونِ فایلِ `.tmp`).
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))


d = Path(tempfile.mkdtemp(prefix="turn_stub_"))
(d / "inbox.jsonl").write_text("\n".join(
    json.dumps({"message_id": i, "text": f"m{i}"}) for i in (1, 2, 3)) + "\n", encoding="utf-8")
(d / "reply.md").write_text("سلام", encoding="utf-8")
(d / "did.md").write_text("- کارِ باز\n", encoding="utf-8")

env = {**os.environ, "WORKDIR": str(d)}
r = subprocess.run(
    [sys.executable, str(REPO / "tools" / "turn.py"), "--record", "--sync", "--no-state",
     "--received", "2026-12-09T14:20:00+00:00", "--from", "test", "--chat", "123",
     "--reply-file", str(d / "reply.md"), "--did-file", str(d / "did.md"),
     "--title", "تست", "--mark-upto", "99"],
    cwd=str(REPO), env=env, capture_output=True, text=True)

check("ثبت موفق", r.returncode == 0, (r.stderr or r.stdout)[:200])
ledger = d / "turns.jsonl"
check("turns.jsonl ساخته شد", ledger.exists())
if ledger.exists():
    row = json.loads(ledger.read_text(encoding="utf-8").strip().splitlines()[-1])
    check("شمارهٔ نوبت ۱", row.get("turn") == 1)
    check("عنوان ثبت شد", row.get("title") == "تست")

seen = d / "inbox_seen.txt"
check("inbox_seen ساخته شد", seen.exists())
if seen.exists():
    # سقفِ واقعی: inbox سه پیام دارد، پس 99 باید به ۳ برسد
    check("سقفِ واقعی (۳ نه ۹۹)", seen.read_text(encoding="utf-8").strip() == "3",
          seen.read_text(encoding="utf-8"))

check("بدونِ فایلِ .tmp", not (d / "inbox_seen.txt.tmp").exists()
      and not (d / "next-prompt.md.tmp").exists())
check("next-prompt ساخته شد", (d / "next-prompt.md").exists())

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
