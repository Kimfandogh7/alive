#!/usr/bin/env python3
"""agent_chat.py — فرستادنِ یک متن به کادرِ ایجنتِ ارنا از طریق CDP.

چرا CDP و نه xdotool: تایپِ ۳۰۰۰ کاراکتری با xdotool در بدونِ window-manager گاربل می‌شود.
Input.insertText همان اثری را دارد که تایپِ کاربر (رویدادِ input واقعی) — هیچ محافظی دور زده نمی‌شود.

اجرا:
  python3 deploy/desktop/agent_chat.py --file /tmp/prompt.txt
  python3 deploy/desktop/agent_chat.py --file x.txt --url https://arena.ai/agent
"""
import argparse
import json
import sys
import time

import websocket

CDP = "http://127.0.0.1:9222"


def pick(url_part="arena.ai/agent"):
    import urllib.request
    data = json.loads(urllib.request.urlopen(f"{CDP}/json/list", timeout=8).read())
    for t in data:
        if t.get("type") == "page" and url_part in t.get("url", ""):
            return t["webSocketDebuggerUrl"], t["url"]
    raise SystemExit(f"صفحه‌ای با «{url_part}» پیدا نشد.")


class C:
    def __init__(self, ws):
        self.ws = websocket.create_connection(ws, timeout=45, suppress_origin=True)
        self.i = 0

    def call(self, method, **params):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.i:
                if "error" in msg:
                    raise SystemExit(f"CDP error: {msg['error']}")
                return msg.get("result", {})

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True,
                      awaitPromise=True)
        return r.get("result", {}).get("value")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--url", default="https://arena.ai/agent")
    ap.add_argument("--send", action="store_true", help="بعد از تایپ، Enter بزن")
    ap.add_argument("--wait", type=float, default=6)
    a = ap.parse_args()
    text = open(a.file, encoding="utf-8").read()
    ws, url = pick(a.url.replace("https://", ""))
    print("صفحه:", url, flush=True)
    c = C(ws)
    # Page.enable و Runtime.enable لازم نیستند و روی صفحهٔ شلوغ پاسخ نمی‌دهند.
    # فوکوس روی کادر ورودی
    ok = c.js("""(()=>{const t=document.querySelector('textarea');if(!t)return 'no-textarea';
        t.focus();return 'focused';})()""")
    print("فوکوس:", ok, flush=True)
    if ok != "focused":
        sys.exit(2)
    c.call("Input.insertText", text=text)
    time.sleep(a.wait)
    n = c.js("""(()=>{const t=document.querySelector('textarea');return t?t.value.length:-1;})()""")
    print("طولِ متن در کادر:", n, "· متنِ ورودی:", len(text), flush=True)
    if a.send:
        c.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter",
               windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
        c.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter",
               windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
        print("Enter زده شد.", flush=True)
        time.sleep(4)
        print("آدرس بعد از ارسال:", c.js("location.href"), flush=True)


if __name__ == "__main__":
    main()
