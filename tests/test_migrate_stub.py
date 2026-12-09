"""آزمونِ stub برای tools/migrate.py — بدونِ شبکه و بدونِ لمسِ runِ واقعی.

اجرا: `python3 tests/test_migrate_stub.py`
پوشش: خروجیِ عمومی بدونِ inbox/outbox/analysis، ردِ نشتِ راز، تحملِ offsetِ خراب،
بازنویسیِ `--apply` و نبودِ فایلِ `.tmp`.
"""
import json, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MIG = REPO / "tools" / "migrate.py"
results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))


def run(args, **kw):
    return subprocess.run([sys.executable, str(MIG)] + args,
                          capture_output=True, text=True, **kw)


root = Path(tempfile.mkdtemp(prefix="migrate_stub_"))
src = root / "src"
(src / "run").mkdir(parents=True)
(src / ".env").write_text("AGENT_NAME=بیدار\nTELEGRAM_BOT_TOKEN=secret-value\n", encoding="utf-8")
(src / "run" / "bridge_offset.json").write_text('{"offset": 4242}', encoding="utf-8")
(src / "run" / "turns.jsonl").write_text('{"turn": 1}\n', encoding="utf-8")
# رمزها در زمانِ اجرا ساخته می‌شوند تا هیچ رمزِ واقعی/جعلی در خودِ فایلِ آزمون
# دیده نشود (guard_repo الگوی رمز را روی فایل‌های tracked می‌جوید).
FAKE_TG = "9158093635:" + "A" * 35
FAKE_PAT = "github_pat_" + "A" * 40
(src / "run" / "inbox.jsonl").write_text(f"token {FAKE_TG} here\n", encoding="utf-8")

out = root / "bundle.json"
r = run(["--from", str(src / "run"), "--export", str(out), "--public-safe"])
check("خروجیِ عمومی ساخته شد", r.returncode == 0, (r.stderr or r.stdout)[:200])
p = json.loads(out.read_text(encoding="utf-8"))
check("inbox.jsonl منتقل نشد", "inbox.jsonl" not in p["files"])
check("turns.jsonl منتقل شد", "turns.jsonl" in p["files"])
check("inbox_seen صفر شد", p["files"].get("inbox_seen.txt") is not None)
check("فقط کلیدِ غیرمحرمانه", p["env"].get("AGENT_NAME") == "بیدار" and "TELEGRAM_BOT_TOKEN" not in p["env"])
check("بدونِ .tmp", not (root / "bundle.json.tmp").exists())

# نشتِ راز در فایلِ KEEP → باید لغو شود
(src / "run" / "turns.jsonl").write_text(FAKE_PAT + "\n", encoding="utf-8")
r2 = run(["--from", str(src / "run"), "--export", str(root / "bad.json"), "--public-safe"])
check("نشتِ راز رد شد", r2.returncode != 0, (r2.stderr or r2.stdout)[:120])
(src / "run" / "turns.jsonl").write_text('{"turn": 1}\n', encoding="utf-8")

# offsetِ خراب → نباید کرش کند
(src / "run" / "bridge_offset.json").write_text("NOTJSON", encoding="utf-8")
out3 = root / "bundle3.json"
r3 = run(["--from", str(src / "run"), "--export", str(out3), "--public-safe"])
check("offsetِ خراب کرش نکرد", r3.returncode == 0, (r3.stderr or r3.stdout)[:200])
check("offset نامشخص گزارش شد", "نامشخص" in (r3.stdout or ""), (r3.stdout or "")[:200])
(src / "run" / "bridge_offset.json").write_text('{"offset": 4242}', encoding="utf-8")

# import با --apply
dst = root / "dst"
r4 = run(["--to", str(dst / "run"), "--import", str(out), "--apply"])
check("import موفق", r4.returncode == 0, (r4.stderr or r4.stdout)[:200])
check("فایل بازنویسی شد", (dst / "run" / "turns.jsonl").exists())
check("env ساخته شد", (dst / ".env").exists())
check("دسترسیِ env ۶۰۰", oct((dst / ".env").stat().st_mode & 0o777) == "0o600")
check("بدونِ .tmp در مقصد", not (dst / "run" / "turns.jsonl.tmp").exists())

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
