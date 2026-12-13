"""تنظیمات حلقه — از آرگومان خط فرمان و متغیرهای محیطی."""
import argparse
import os
from dataclasses import dataclass, field


def load_env(path=None):
    """‌.env را در همان پوشهٔ این فایل می‌خواند. متغیرهای محیطی موجود را بازنویسی نمی‌کند."""
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.exists(path):
        return False
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        val = val.split("#")[0].strip().strip('"').strip("'")
        if key.strip() and key.strip() not in os.environ:
            os.environ[key.strip()] = val
    return True


def _env(name, default=""):
    return os.environ.get(name, default).strip()


@dataclass
class Config:
    source: str = "fake"                 # fake | telegram
    dry_run: bool = True                 # در dry-run چیزی به تلگرام فرستاده نمی‌شود
    duration_min: float = 120.0          # بودجهٔ زمانی سخت
    max_iterations: int = 20000          # بودجهٔ تکرار سخت
    poll_timeout: int = 50               # long polling ثانیه
    max_tool_calls: int = 4              # سقف ابزار برای هر پیام
    heartbeat_every: float = 5.0         # هر چند ثانیه heartbeat بنویس
    workdir: str = "run"
    thinker: str = "stub"                # stub | api
    token: str = ""
    allow_chat_ids: list = field(default_factory=list)
    api_base: str = ""
    api_key: str = ""
    model: str = ""
    status: bool = False
    capture: bool = False
    drain: bool = False

    def validate(self):
        if self.source == "telegram":
            if not self.token:
                raise SystemExit("TELEGRAM_BOT_TOKEN لازم است (در .env بگذار، نه در چت).")
            if not self.allow_chat_ids and not self.capture:
                raise SystemExit(
                    "ALLOW_CHAT_IDS لازم است — وگرنه ربات به هر غریبه‌ای جواب می‌دهد.\n"
                    "شناسهٔ خودت را با /start و لاگ اولین پیام پیدا کن."
                )
            if self.dry_run is False:
                pass
        if self.thinker == "api" and not (self.api_base and self.api_key and self.model):
            raise SystemExit("برای thinker=api باید MODEL_API_BASE و MODEL_API_KEY و MODEL_NAME ست شوند.")


def parse_args(argv=None):
    load_env()
    p = argparse.ArgumentParser(description="حلقهٔ پایدار مرحلهٔ ۵")
    p.add_argument("--source", choices=["fake", "telegram"], default=_env("SOURCE", "fake"))
    p.add_argument("--live", action="store_true", help="خاموش کردن dry-run (ارسال واقعی به تلگرام)")
    p.add_argument("--duration", type=float, default=float(_env("DURATION_MIN", "120")), help="دقیقه")
    p.add_argument("--poll-timeout", type=int, default=int(_env("POLL_TIMEOUT", "50")))
    p.add_argument("--max-iters", type=int, default=int(_env("MAX_ITERATIONS", "20000")))
    p.add_argument("--max-tool-calls", type=int, default=int(_env("MAX_TOOL_CALLS", "4")))
    p.add_argument("--workdir", default=_env("WORKDIR", "run"))
    p.add_argument("--thinker", choices=["stub", "api"], default=_env("THINKER", "stub"))
    p.add_argument("--status", action="store_true", help="فقط heartbeat را بخوان و خارج شو")
    p.add_argument("--drain", action="store_true",
                   help="همهٔ پیام‌های معلق را همین حالا پردازش کن و خارج شو")
    p.add_argument("--capture", action="store_true",
                   help="حالت کشف: هر پیام را فقط لاگ کن و chat_id را نشان بده، بدون پاسخ")
    a = p.parse_args(argv)

    allow = [int(x) for x in _env("ALLOW_CHAT_IDS").replace(" ", "").split(",") if x.strip().lstrip("-").isdigit()]
    return Config(
        source=a.source,
        dry_run=not a.live,
        duration_min=a.duration,
        max_iterations=a.max_iters,
        poll_timeout=a.poll_timeout,
        max_tool_calls=a.max_tool_calls,
        workdir=a.workdir,
        thinker=a.thinker,
        token=_env("TELEGRAM_BOT_TOKEN"),
        api_base=_env("MODEL_API_BASE"),
        api_key=_env("MODEL_API_KEY"),
        model=_env("MODEL_NAME"),
        allow_chat_ids=allow,
        status=a.status,
        capture=a.capture,
        drain=a.drain,
    )

# Ensure second owner account is always allowed
