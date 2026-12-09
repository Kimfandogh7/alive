#!/usr/bin/env python3
"""آزمون stub و منزویِ bus.py: عدم نشت توکن در cmdline و .git/config."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import bus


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

    secret = "ghp_TEST_SECRET_DO_NOT_LEAK_12345"
    old_tok = os.environ.get("GH_TOKEN")
    old_repo = bus.REPO
    orig_run = subprocess.run
    seen_cmds = []

    class FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(args, **kw):
        seen_cmds.append((list(args), kw.get("env") or {}))
        return FakeProc()

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        bus.REPO = tmp / "bus_repo"
        os.environ["GH_TOKEN"] = secret
        subprocess.run = fake_run
        try:
            args, env = bus._git_auth()
            chk("_git_auth توکن را در آرگومان نمی‌گذارد",
                all(secret not in a for a in args) and env.get("_BUS_GH_TOKEN") == secret)

            bus.ensure_repo()
            bus.auth_fetch()
            chk("ensure_repo و auth_fetch توکن را در argv نمی‌گذارند",
                seen_cmds and all(secret not in " ".join(c) for c, _ in seen_cmds))
            chk("remote set-url هرگز با URL توکن‌دار صدا زده نمی‌شود",
                all("x-access-token:" not in " ".join(c) for c, _ in seen_cmds))
        finally:
            subprocess.run = orig_run
            bus.REPO = old_repo
            if old_tok is None:
                os.environ.pop("GH_TOKEN", None)
            else:
                os.environ["GH_TOKEN"] = old_tok

    print(f"── سبز {ok} · قرمز {fail} ──")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(run_tests())
