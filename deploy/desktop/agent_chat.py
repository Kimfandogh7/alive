#!/usr/bin/env python3
"""agent_chat.py — فرستادنِ یک متن به کادرِ ایجنتِ ارنا از طریق CDP.

شکافِ ۳ (پاسبان ۶۸۴): انتخابِ تبِ دقیق بر اساسِ URL هر چت + کلیکِ «Keep working»
وقتی مودالِ نظرسنجیِ ارنا باز شد. رفتارِ واقعیِ دکمه: یک کلیکِ انسانیِ واقعی (درس ۳۷) —
هیچ دست‌کاریِ کپچایی نمی‌کند و ادعای «کپچا حل شد» نمی‌دهد (درس ۳۸).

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


def tabs():
    """همهٔ تب‌های page — تا بتوان دقیق بر اساسِ URL انتخاب کرد."""
    import urllib.request
    data = json.loads(urllib.request.urlopen(f"{CDP}/json/list", timeout=8).read())
    return [t for t in data if t.get("type") == "page"]


def pick(url_part="arena.ai/agent", exact=None):
    """دقیق‌ترین تطابق: اگر exact داده شود، رشتهٔ کامل باید در URL باشد؛
    وگرنه اولین تب که url_part را دارد. اگر چند تب بخواند، لیست می‌دهد."""
    ts = [t for t in tabs() if url_part in t.get("url", "") and (exact is None or exact in t.get("url", ""))]
    if not ts:
        raise SystemExit(f"صفحه‌ای با «{url_part}» پیدا نشد. تب‌ها: "
                         + ", ".join(t.get("url", "?")[:80] for t in tabs()))
    if len(ts) > 1:
        print("چند تب یافت شد:", flush=True)
        for t in ts:
            print("  -", t.get("url"), flush=True)
    return ts[0]["webSocketDebuggerUrl"], ts[0]["url"]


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
    ap.add_argument("--exact", default=None, help="بخشِ دقیقِ URL چتِ هدف (شناسهٔ چت)")
    ap.add_argument("--keep-working", action="store_true",
                    help="اگر مودالِ نظرسنجی/«Keep working» باز شد، یک کلیکِ واقعی بزن")
    a = ap.parse_args()
    text = open(a.file, encoding="utf-8").read()
    ws, url = pick(a.url.replace("https://", ""), a.exact)
    print("صفحه:", url, flush=True)
    c = C(ws)
    if a.keep_working:
        keep_working(c)
        time.sleep(1.0)
    # Page.enable و Runtime.enable لازم نیستند و روی صفحهٔ شلوغ پاسخ نمی‌دهند.
    # فوکوس روی کادر ورودی (پشتیبانی از textarea و ادیتور جدید ProseMirror/tiptap در Arena)
    ok = c.js("""(()=>{const t=document.querySelector('textarea, [contenteditable="true"], [role="textbox"]');if(!t)return 'no-textarea';
        t.focus();return 'focused';})()""")
    print("فوکوس:", ok, flush=True)
    if ok != "focused":
        sys.exit(2)
    c.call("Input.insertText", text=text)
    time.sleep(a.wait)
    n = c.js("""(()=>{const t=document.querySelector('textarea, [contenteditable="true"], [role="textbox"]');if(!t)return -1;return (t.value!==undefined?t.value:(t.innerText||'')).length;})()""")
    print("طولِ متن در کادر:", n, "· متنِ ورودی:", len(text), flush=True)
    if a.send:
        c.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter",
               windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
        c.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter",
               windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
        print("Enter زده شد.", flush=True)
        time.sleep(4)
        print("آدرس بعد از ارسال:", c.js("location.href"), flush=True)
        if a.keep_working:
            keep_working(c)


KEEP_WORKING_JS = r"""(()=>{
  const pat = /keep\s*working|ادامه|continue|متابعة/i;
  const els = Array.from(document.querySelectorAll('button, a, div[role=button], span'));
  for (const e of els) {
    const t = (e.innerText || e.textContent || '').trim();
    if (t && t.length < 40 && pat.test(t)) { e.scrollIntoView({block:'center'}); return t; }
  }
  return 'not-found';
})()"""


def keep_working(c):
    """کلیکِ مستقیم روی دکمهٔ «Keep working / ادامه کار» در مرکزِ دکمه."""
    hit = c.js(KEEP_WORKING_JS)
    print("دکمهٔ keep-working:", hit, flush=True)
    if hit == "not-found":
        return False
    box = c.js(r"""(()=>{const pat=/keep\s*working|ادامه|continue/i;
      const els=Array.from(document.querySelectorAll('button,a,div[role=button],span'));
      const e=els.find(x=>{const t=(x.innerText||'').trim();return t&&t.length<40&&pat.test(t);});
      if(!e)return null;const r=e.getBoundingClientRect();
      return {x:r.x,y:r.y,w:r.width,h:r.height};})()""")
    if not box or box.get("w", 0) <= 0:
        return False
    x = box["x"] + box["w"] * 0.5
    y = box["y"] + box["h"] * 0.5
    for typ in ("mouseMoved", "mousePressed", "mouseReleased"):
        p = {"x": x, "y": y}
        if typ != "mouseMoved":
            p.update({"button": "left", "clickCount": 1})
        c.call("Input.dispatchMouseEvent", type=typ, **p)
        time.sleep(0.1)
    print("کلیک روی", hit, "→", round(x), round(y), flush=True)
    return True


if __name__ == "__main__":
    main()
