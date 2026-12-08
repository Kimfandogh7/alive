#!/usr/bin/env python3
"""cdp.py — کنترل مطمئن کروم از راه DevTools Protocol (بدون شبیه‌سازی رفتار انسانی)."""
import base64, json, sys, time
import requests, websocket

def ws_url(match="accounts.google.com"):
    tabs = requests.get("http://127.0.0.1:9222/json/list", timeout=5).json()
    pages = [t for t in tabs if t.get("type") == "page"]
    for t in pages:
        if match and match in t.get("url", ""):
            return t["webSocketDebuggerUrl"]
    if not pages:
        raise SystemExit("هیچ تب‌ای نیست")
    return pages[0]["webSocketDebuggerUrl"]

class C:
    def __init__(self, match="accounts.google.com"):
        self.ws = websocket.create_connection(ws_url(match), timeout=30)
        self.i = 0
    def cmd(self, method, **params):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.i:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m.get("result", {})
    def click(self, x, y):
        for t in ("mousePressed", "mouseReleased"):
            self.cmd("Input.dispatchMouseEvent", type=t, x=x, y=y,
                     button="left", clickCount=1)
        time.sleep(0.4)
    def type(self, text, delay=0.12):
        for ch in text:
            self.cmd("Input.insertText", text=ch)
            time.sleep(delay)
    def key(self, key, code=None, keycode=0):
        p = dict(type="rawKeyDown", key=key, windowsVirtualKeyCode=keycode)
        self.cmd("Input.dispatchKeyEvent", **p)
        p["type"] = "keyUp"; self.cmd("Input.dispatchKeyEvent", **p)
    def js(self, expr):
        return self.cmd("Runtime.evaluate", expression=expr, returnByValue=True).get("result", {}).get("value")
    def shot(self, path):
        d = self.cmd("Page.captureScreenshot", format="png")
        open(path, "wb").write(base64.b64decode(d["data"]))
        return path
    def goto(self, url, wait=6):
        self.cmd("Page.navigate", url=url); time.sleep(wait)

if __name__ == "__main__":
    c = C(sys.argv[2] if len(sys.argv) > 2 else "accounts.google.com")
    exec(sys.argv[1])
