"""قفل انحصاری poller — جلوگیری از پروسهٔ دوم که getUpdates را می‌بلعد (خطای 409).

نصب: هر پروسه‌ای که می‌خواهد getUpdates بزند، اول acquire() کند.
قفل با flock است، پس اگر پروسه بی‌سر و صدا بمیرد، کرنل خودش آزادش می‌کند.
"""
import fcntl
import os
import sys

_handle = None


def acquire(workdir="run", label="poller"):
    global _handle
    path = os.path.join(workdir, "poller.lock")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    h = open(path, "a+", encoding="utf-8")
    try:
        fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        h.seek(0)          # حالت a+ موقعیت را انتهای فایل می‌گذارد
        other = h.read().strip() or "?"
        h.close()
        print(f"⛔ یک poller دیگر فعال است (pid={other}). "
              f"دو getUpdates هم‌زمان = خطای 409 و پاسخ‌های تکراری.\n"
              f"   اول او را ببند، بعد این را اجرا کن.", file=sys.stderr)
        sys.exit(3)
    h.seek(0)
    h.truncate()
    h.write(str(os.getpid()))
    h.flush()
    _handle = h
    return path


def release():
    global _handle
    if _handle:
        try:
            fcntl.flock(_handle, fcntl.LOCK_UN)
            _handle.close()
        except Exception:
            pass
        _handle = None
