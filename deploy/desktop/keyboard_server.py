#!/usr/bin/env python3
"""کیبوردِ وب برای دسکتاپِ داخل سندباکس.
مالک از موبایل/تبلت متن می‌نویسد و این سرور با xdotool همان را در پنجرهٔ فعال تایپ می‌کند.
چرا لازم است: در iPad بدون کیبورد فیزیکی، تایپ داخل VNC سخت است.
"""
import html
import http.server
import os
import socketserver
import subprocess
import urllib.parse

DISPLAY = os.environ.get("DISPLAY", ":99")
PORT = int(os.environ.get("KB_PORT", "6081"))
TOKEN = os.environ.get("KB_TOKEN", "")          # اختیاری: اگر ست شود، ?t= لازم است
PAGE = """<!doctype html><html lang="fa"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>کیبورد دسکتاپ</title>
<style>
 body{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#101418;color:#e8eef4}
 h1{font-size:17px;margin:0 0 12px}
 textarea{width:100%;height:22vh;font-size:17px;padding:12px;border-radius:12px;border:1px solid #2b3a48;background:#0b0f13;color:#e8eef4}
 button{font-size:17px;padding:14px 18px;margin:6px 6px 0 0;border-radius:12px;border:0;background:#2a6df4;color:#fff;font-weight:600}
 button.alt{background:#243447}
 #msg{margin-top:12px;font-size:14px;color:#8fb3d9;min-height:20px}
 .row{display:flex;flex-wrap:wrap}
</style>
<h1>⌨️ کیبوردِ دسکتاپ — هرچه اینجا بنویسی، در پنجرهٔ فعالِ داخل صفحه تایپ می‌شود</h1>
<textarea id="t" placeholder="مثلاً آدرس سایت یا رمز..."></textarea>
<div class="row">
 <button onclick="send('/type')">تایپ کن</button>
 <button class="alt" onclick="send('/type?enter=1')">تایپ + Enter</button>
 <button class="alt" onclick="act('/key?name=Return')">Enter</button>
 <button class="alt" onclick="act('/key?name=Tab')">Tab</button>
 <button class="alt" onclick="act('/key?name=BackSpace')">⌫</button>
 <button class="alt" onclick="act('/key?name=Escape')">Esc</button>
</div>
<div id="msg"></div>
<script>
function q(){return encodeURIComponent(document.getElementById('t').value)}
async function send(path){
  const sep = path.includes('?') ? '&' : '?';
  const r = await fetch(path + sep + 'text=' + q() + '&t=' + new URLSearchParams(location.search).get('t'));
  document.getElementById('msg').textContent = await r.text();
}
async function act(path){
  const r = await fetch(path + '&t=' + new URLSearchParams(location.search).get('t'));
  document.getElementById('msg').textContent = await r.text();
}
</script></html>"""


def xdo(*args):
    subprocess.run(["xdotool", *args], env={**os.environ, "DISPLAY": DISPLAY},
                   check=True, timeout=15, capture_output=True)


class H(http.server.BaseHTTPRequestHandler):
    def _ok(self, body, ctype="text/plain; charset=utf-8"):
        b = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        if TOKEN and qs.get("t", [""])[0] != TOKEN:
            self.send_response(403); self.end_headers(); self.wfile.write("403 — token".encode()); return
        try:
            if u.path == "/":
                return self._ok(PAGE, "text/html; charset=utf-8")
            if u.path == "/type":
                text = qs.get("text", [""])[0]
                if not text:
                    return self._ok("چیزی ننوشتی")
                xdo("type", "--clearmodifiers", "--delay", "25", text)
                if qs.get("enter", ["0"])[0] == "1":
                    xdo("key", "Return")
                return self._ok(f"✅ تایپ شد ({len(text)} کاراکتر)" + (" + Enter" if qs.get("enter") else ""))
            if u.path == "/key":
                name = qs.get("name", ["Return"])[0]
                if not name.replace("_", "").isalnum():
                    return self._ok("نام کلید نامعتبر")
                xdo("key", name)
                return self._ok(f"✅ کلید {name}")
            self.send_response(404); self.end_headers()
        except subprocess.CalledProcessError as e:
            self._ok("❌ xdotool: " + (e.stderr or b"").decode("utf-8", "replace")[:120])
        except Exception as e:                      # noqa: BLE001
            self._ok("❌ " + str(e)[:120])

    def log_message(self, *a):
        pass


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    print(f"⌨️  کیبورد وب روی 0.0.0.0:{PORT} · DISPLAY={DISPLAY}")
    S(("0.0.0.0", PORT), H).serve_forever()
