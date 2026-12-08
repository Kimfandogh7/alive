"""گام «فکر کردن». خروجی همیشه یک دیکشنری است:

    {"tool": {"name": ..., "args": {...}} | None, "reply": str | None}

- tool  → می‌خواهد ابزار اجرا شود (فاز تصمیم مرحلهٔ ۵)
- reply → متن نهایی برای کاربر
"""
import json
import os
import urllib.request

import tools as tools_mod

_HERE = os.path.dirname(os.path.abspath(__file__))
PERSONA_CANDIDATES = [
    os.path.join(_HERE, "persona.md"),
    os.path.join(_HERE, "docs", "identity.md"),
]
PERSONA_PATH = next((p for p in PERSONA_CANDIDATES if os.path.exists(p)), PERSONA_CANDIDATES[0])


def persona():
    """هویت زندهٔ ایجنت — از فایل، تا ویرایش بدون کد ممکن باشد."""
    try:
        return open(PERSONA_PATH, encoding="utf-8").read()
    except Exception:
        return ""


class StubThinker:
    """آفلاین، بدون کلید API — برای تست خودِ هارنس."""

    name = "stub"

    def think(self, events):
        # مرحلهٔ بعد از ابزار: نتیجه را به پاسخ تبدیل کن (وگرنه حلقه ابزار را تکرار می‌کند)
        if events and events[-1]["role"] == "tool_result":
            return {"tool": None, "reply": events[-1]["content"]}

        last = [e for e in events if e["role"] == "user"][-1]["content"].strip()
        low = last.lower()

        if low in ("/start", "start"):
            return {"tool": None, "reply": (
                "سلام 👋 این یک ربات آزمایشی در حلقهٔ پایدار است.\n"
                "دستورها:\n/time\n/calc 2*(3+4)\n/note متن\n/notes\n/echo متن\n/help"
            )}
        if low in ("/help", "help", "راهنما"):
            return {"tool": None, "reply": "دستورها:\n/time\n/calc 2*(3+4)\n/note متن\n/notes\n/echo متن"}
        if low.startswith("/calc"):
            return {"tool": {"name": "calc", "args": {"expr": last[5:].strip()}}, "reply": None}
        if low.startswith("/time"):
            return {"tool": {"name": "now", "args": {}}, "reply": None}
        if low.startswith("/notes"):
            return {"tool": {"name": "read_notes", "args": {"limit": 5}}, "reply": None}
        if low.startswith("/note"):
            return {"tool": {"name": "save_note", "args": {"text": last[5:].strip()}}, "reply": None}
        if low.startswith("/echo"):
            return {"tool": None, "reply": last[5:].strip()}
        if any(w in last for w in ("سلام", "درود", "hi", "hello")):
            return {"tool": None, "reply": "سلام 👋 حلقه زنده است. /help"}
        return {"tool": None, "reply": (
            f"پیامت رسید ({len(last)} کاراکتر) — ولی مغز فعلاً stub است و «فکر» نمی‌کند.\n"
            "برای تست واقعی: /calc 2*(3+4) یا /time یا /note یک یادداشت"
        )}


SYSTEM = """تو یک دستیار هوشمند هستی که از طریق تلگرام با کاربر حرف می‌زنی.
لحن: صمیمی، مستقیم، کوتاه. فارسی جواب بده مگر اینکه کاربر انگلیسی بنویسد.
حدس نزن — اگر چیزی را نمی‌دانی، بگو.

هر بار فقط یک شیء JSON برمی‌گردانی، بدون هیچ متن اضافه و بدون ```:

{"tool": {"name": "<نام ابزار>", "args": {...}}, "reply": null}
یا
{"tool": null, "reply": "<پاسخ تو>"}

قواعد:
- اگر در events یک [نتیجهٔ ابزار] هست، از آن استفاده کن و پاسخ نهایی بده؛ ابزار را دوباره صدا نزن.
- فقط وقتی ابزار صدا بزن، که واقعاً لازم است. سؤال ساده جواب متنی دارد.
- هیچ‌وقت ادعا نکن کاری را انجام دادی که ابزارش را صدا نزده‌ای.
- پاسخ تلگرامی باشد: کوتاه، بدون مارک‌داون سنگین.

ابزارهای موجود:
{catalog}
"""


class ApiThinker:
    """اتصال به هر endpoint سازگار با OpenAI (OpenAI / OpenRouter / local vLLM ...)."""

    name = "api"

    def __init__(self, base, key, model, timeout=60):
        self.base = base.rstrip("/")
        self.key = key
        self.model = model
        self.timeout = timeout

    def think(self, events):
        system = (persona() + "\n\n" + SYSTEM.format(catalog=tools_mod.describe())).strip()
        messages = [{"role": "system", "content": system}]
        for e in events[-20:]:
            if e["role"] == "user":
                messages.append({"role": "user", "content": e["content"]})
            elif e["role"] == "tool_result":
                messages.append({"role": "user", "content": f"[نتیجهٔ ابزار]\n{e['content']}"})
            else:
                messages.append({"role": "assistant", "content": e["content"]})

        body = json.dumps({"model": self.model, "messages": messages, "temperature": 0.2}).encode()
        req = urllib.request.Request(
            f"{self.base}/chat/completions", data=body, method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            payload = json.loads(r.read().decode())
        text = payload["choices"][0]["message"]["content"].strip()
        return _parse(text)


def _parse(text):
    """JSON را از پاسخ مدل بیرون می‌کشد؛ اگر نشد، کل متن را پاسخ می‌گیرد."""
    candidate = text
    if "```" in candidate:
        parts = candidate.split("```")
        candidate = max(parts, key=len).removeprefix("json").strip()
    try:
        obj = json.loads(candidate)
        if isinstance(obj, dict) and ("tool" in obj or "reply" in obj):
            return {"tool": obj.get("tool"), "reply": obj.get("reply")}
    except Exception:
        pass
    return {"tool": None, "reply": text}


def make(cfg):
    if cfg.thinker == "api":
        return ApiThinker(cfg.api_base, cfg.api_key, cfg.model)
    return StubThinker()
