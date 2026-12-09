#!/usr/bin/env python3
"""clip.py — گذاشتنِ متن در کلیپ‌بورد X (بدون xclip) و چسباندن با Ctrl+V.

چرا: تایپِ مستقیم با xdotool روی صفحهٔ شلوغِ ارنا گاربل می‌شود و متنِ فارسی
(چندبایتی) هم اصلاً تایپ نمی‌شود. کلیپ‌بورد هر دو را حل می‌کند.

اجرا:
  python3 clip.py --file /tmp/x.txt            # فقط در کلیپ‌بورد می‌گذارد (تا Ctrl+C بعدی)
  python3 clip.py --file /tmp/x.txt --paste    # می‌گذارد و Ctrl+V می‌زند
  python3 clip.py --text "سلام" --paste
"""
import argparse
import os
import sys
import threading
import time

os.environ.setdefault("DISPLAY", ":99")

from Xlib import X, Xatom, display  # noqa: E402
from Xlib.protocol import event as xevent  # noqa: E402


def serve(text, seconds=25):
    d = display.Display()
    root = d.screen().root
    CLIPBOARD = d.intern_atom("CLIPBOARD")
    PRIMARY = Xatom.PRIMARY
    UTF8 = d.intern_atom("UTF8_STRING")
    TEXT = d.intern_atom("TEXT")
    TARGETS = d.intern_atom("TARGETS")
    TIMESTAMP = d.intern_atom("TIMESTAMP")
    raw = text.encode("utf-8")
    win = root.create_window(0, 0, 1, 1, 0, d.screen().root_depth,
                             X.InputOutput, X.CopyFromParent)
    win.set_selection_owner(CLIPBOARD, X.CurrentTime)
    win.set_selection_owner(PRIMARY, X.CurrentTime)
    d.flush()
    end = time.time() + seconds
    while time.time() < end:
        while d.pending_events():
            e = d.next_event()
            if e.type == X.SelectionRequest:
                prop = e.property if e.property != X.NONE else e.target
                req = (d.create_resource_object("window", e.requestor)
                       if isinstance(e.requestor, int) else e.requestor)
                if e.target == TARGETS:
                    req.change_property(prop, Xatom.ATOM, 32,
                                        [TARGETS, TIMESTAMP, UTF8, TEXT, Xatom.STRING])
                elif e.target == TIMESTAMP:
                    req.change_property(prop, Xatom.INTEGER, 32, [int(X.CurrentTime)])
                elif e.target in (UTF8, TEXT, Xatom.STRING):
                    req.change_property(prop, e.target, 8, raw)
                else:
                    prop = X.NONE
                ev = xevent.SelectionNotify(
                    time=e.time,
                    requestor=e.requestor,
                    selection=e.selection,
                    target=e.target,
                    property=prop,
                )
                req.send_event(ev, event_mask=0)
                d.flush()
            elif e.type == X.SelectionClear:
                return
        time.sleep(0.02)
    d.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--text")
    ap.add_argument("--paste", action="store_true")
    ap.add_argument("--hold", type=float, default=20)
    a = ap.parse_args()
    text = a.text if a.text is not None else open(a.file, encoding="utf-8").read()
    t = threading.Thread(target=serve, args=(text, a.hold), daemon=True)
    t.start()
    time.sleep(1.0)
    print(f"کلیپ‌بورد آماده · {len(text)} کاراکتر", flush=True)
    if a.paste:
        os.system("xdotool key --clearmodifiers ctrl+v")
        print("Ctrl+V زده شد", flush=True)
    t.join(timeout=a.hold + 1)


if __name__ == "__main__":
    sys.exit(main())
