"""تست تشخیص بی‌پیشرفتی — سه پاسخ یکسان پشت‌سرهم باید حلقه را بایستاند."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
import loop


class DeadThinker:
    """همیشه یک جواب می‌دهد — دقیقاً همان چیزی که باید «stalled» تشخیص داده شود."""
    name = "dead"

    def think(self, events):
        return {"tool": None, "reply": "همان جواب قبلی"}


def main():
    workdir = "run_test"
    os.makedirs(workdir, exist_ok=True)
    cfg = config.Config(dry_run=True, workdir=workdir, max_tool_calls=2)
    ctx = {
        "cfg": cfg,
        "state": {"offset": 0, "messages": 0, "replies": 0, "tool_calls": 0},
        "thinker": DeadThinker(),
        "logpath": os.path.join(workdir, "loop.jsonl"),
        "client": None,
        "recent": __import__("collections").defaultdict(lambda: __import__("collections").deque(maxlen=3)),
        "stop_reason": None,
    }
    for i in range(3):
        loop.handle_message({"chat_id": 7, "text": f"پیام {i}"}, ctx)
        print(f"دور {i+1}: STOP={loop.STOP['now']} reason={ctx['stop_reason']}")

    assert loop.STOP["now"] is True, "حلقه نباید زنده بماند"
    assert ctx["stop_reason"] == "no_progress", ctx["stop_reason"]
    print("✅ تست پاس شد — حلقهٔ بی‌پیشرفت خودش ایستاد.")


if __name__ == "__main__":
    main()
