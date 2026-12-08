"""داشبورد وضعیت — یک صفحهٔ زنده که همه‌چیز را از روی فایل‌ها می‌خواند.

هیچ وابستگی بیرونی ندارد. سرور، /status.json را می‌سازد و صفحه هر ۲ ثانیه
آن را می‌خواند. خود صفحه هم کاملاً مستقل است (CSS/JS درون‌خط).
"""
import json
import os
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(BASE, os.environ.get("WORKDIR", "run"))
PORT = int(os.environ.get("PORT", "8100"))


def _read(name, default=None):
    p = os.path.join(RUN, name)
    if not os.path.exists(p):
        return default
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def _tail(name, n=8):
    p = os.path.join(RUN, name)
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return rows[-n:]


def _count(name):
    p = os.path.join(RUN, name)
    if not os.path.exists(p):
        return 0
    return sum(1 for line in open(p, encoding="utf-8") if line.strip())


def build_status():
    clock = _read("clock.json", {})
    hb = _read("bridge_heartbeat.json", {})
    session = _read("session.json", {})
    try:
        seen = int(open(os.path.join(RUN, "inbox_seen.txt")).read().strip() or 0)
    except Exception:
        seen = 0

    total = _count("inbox.jsonl")
    pid = hb.get("pid")
    alive = bool(pid) and os.path.exists(f"/proc/{pid}")

    clock_age = None
    if clock.get("now_utc"):
        clock_age = round((datetime.now(timezone.utc)
                           - datetime.fromisoformat(clock["now_utc"])).total_seconds(), 1)

    return {
        "now": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "clock": clock,
        "clock_age_s": clock_age,
        "clock_healthy": clock_age is not None and clock_age < 15,
        "bridge": hb,
        "bridge_alive": alive,
        "session": session,
        "inbox": {"total": total, "seen": seen, "unread": max(0, total - seen)},
        "outbox_total": _count("outbox.jsonl"),
        "recent_in": [{"ts": r.get("ts"), "kind": r.get("kind"),
                       "text": (r.get("text") or "")[:90]} for r in _tail("inbox.jsonl", 8)],
        "recent_out": [{"ts": r.get("ts"), "text": (r.get("text") or "")[:90]}
                       for r in _tail("outbox.jsonl", 8)],
        "freezes": _tail("clock_gaps.jsonl", 5),
    }


PAGE = """<!doctype html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>سروش — داشبورد وضعیت</title>
<style>
  :root{--bg:#0b1020;--card:#141b31;--line:#243154;--ink:#e6ecff;--dim:#8fa0c8;
        --ok:#34d399;--bad:#f87171;--warn:#fbbf24;--acc:#818cf8}
  *{box-sizing:border-box}
  body{margin:0;background:linear-gradient(180deg,#0b1020,#0a0f1c 60%);color:var(--ink);
       font-family:Tahoma,'Segoe UI',system-ui,sans-serif;padding:20px}
  h1{font-size:20px;margin:0 0 4px}
  .sub{color:var(--dim);font-size:13px;margin-bottom:18px}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}
  .label{color:var(--dim);font-size:12px;margin-bottom:6px}
  .value{font-size:26px;font-weight:bold;letter-spacing:.5px}
  .unit{font-size:13px;color:var(--dim);font-weight:normal}
  .row{display:flex;justify-content:space-between;gap:8px;font-size:13px;
       padding:5px 0;border-bottom:1px dashed #1c263f}
  .row:last-child{border:0}
  .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-left:6px;vertical-align:middle}
  .ok{background:var(--ok)} .bad{background:var(--bad)} .warn{background:var(--warn)}
  .bar{height:8px;background:#1c263f;border-radius:6px;overflow:hidden;margin-top:10px}
  .bar>i{display:block;height:100%;background:linear-gradient(90deg,var(--acc),#22d3ee)}
  .mono{font-family:ui-monospace,Menlo,monospace;font-size:12px;color:var(--dim);direction:ltr;text-align:right}
  .cols{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:12px}
  @media(max-width:720px){.cols{grid-template-columns:1fr}}
  h2{font-size:14px;margin:0 0 8px;color:var(--acc)}
</style></head>
<body>
  <h1>سروش — داشبورد وضعیت</h1>
  <div class="sub">همهٔ اعداد از فایل‌های <span class="mono">run/</span> خوانده می‌شوند، نه از حافظه. هر ۲ ثانیه تازه می‌شود.</div>

  <div class="grid">
    <div class="card"><div class="label">سپری‌شده از جلسه</div>
      <div class="value"><span id="elapsed">—</span> <span class="unit">دقیقه</span></div>
      <div class="bar"><i id="bar" style="width:0%"></i></div></div>

    <div class="card"><div class="label">مانده از بودجهٔ ۲ ساعت</div>
      <div class="value"><span id="left">—</span> <span class="unit">دقیقه</span></div>
      <div class="row"><span>وضعیت</span><span id="budget_state">—</span></div></div>

    <div class="card"><div class="label">ساعت مستقل</div>
      <div class="value"><span class="dot" id="clock_dot"></span><span id="clock_h">—</span></div>
      <div class="row"><span>عمر داده</span><span id="clock_age">—</span></div>
      <div class="row"><span>فریز شناسایی‌شده</span><span id="freezes">—</span></div></div>

    <div class="card"><div class="label">پل تلگرام</div>
      <div class="value"><span class="dot" id="br_dot"></span><span id="br_state">—</span></div>
      <div class="row"><span>pid</span><span class="mono" id="br_pid">—</span></div>
      <div class="row"><span>offset</span><span class="mono" id="br_off">—</span></div></div>

    <div class="card"><div class="label">پیام‌ها</div>
      <div class="value"><span id="in_total">—</span> <span class="unit">دریافتی</span></div>
      <div class="row"><span>پاسخ‌داده‌شده</span><span id="in_seen">—</span></div>
      <div class="row"><span>بی‌جواب</span><span id="in_unread">—</span></div>
      <div class="row"><span>ارسالی</span><span id="out_total">—</span></div></div>

    <div class="card"><div class="label">هویت</div>
      <div class="value" style="font-size:19px">سروش</div>
      <div class="row"><span>نقش</span><span>ایجنت پایدار — مرحلهٔ ۵</span></div>
      <div class="row"><span>هویت از فایل</span><span class="mono">docs/identity.md</span></div></div>
  </div>

  <div class="cols">
    <div class="card"><h2>آخرین پیام‌های دریافتی</h2><div id="inbox_list">—</div></div>
    <div class="card"><h2>آخرین پاسخ‌های ارسالی</h2><div id="outbox_list">—</div></div>
  </div>

<script>
async function tick(){
  try{
    const r = await fetch('status.json?'+Date.now());
    const s = await r.json();
    const c = s.clock||{};
    const set=(id,v)=>{const e=document.getElementById(id); if(e) e.textContent=v;};

    set('elapsed', (c.session_elapsed_min??'—'));
    set('left', (c.budget_left_min??'—'));
    const pct = c.session_elapsed_s ? Math.min(100, c.session_elapsed_s/7200*100) : 0;
    document.getElementById('bar').style.width = pct.toFixed(1)+'%';
    set('budget_state', c.budget_done ? 'تمام شد' : 'در جریان');

    document.getElementById('clock_dot').className = 'dot ' + (s.clock_healthy?'ok':'bad');
    set('clock_h', s.clock_healthy ? 'سالم' : 'کهنه');
    set('clock_age', (s.clock_age_s??'—')+' ثانیه');
    set('freezes', (c.freezes_detected??0)+' بار · '+(c.total_freeze_s??0)+' ثانیه');

    document.getElementById('br_dot').className = 'dot ' + (s.bridge_alive?'ok':'bad');
    set('br_state', s.bridge_alive?'زنده':'خاموش');
    set('br_pid', (s.bridge||{}).pid ?? '—');
    set('br_off', (s.bridge||{}).offset ?? '—');

    set('in_total', s.inbox.total); set('in_seen', s.inbox.seen);
    set('in_unread', s.inbox.unread); set('out_total', s.outbox_total);

    const li = s.recent_in.slice().reverse().map(m=>
      `<div class="row"><span>${(m.text||'['+m.kind+']').replace(/</g,'&lt;')}</span>
       <span class="mono">${(m.ts||'').slice(11,19)}</span></div>`).join('');
    document.getElementById('inbox_list').innerHTML = li || '<div class="row">—</div>';

    const lo = s.recent_out.slice().reverse().map(m=>
      `<div class="row"><span>${(m.text||'').replace(/</g,'&lt;')}</span>
       <span class="mono">${(m.ts||'').slice(11,19)}</span></div>`).join('');
    document.getElementById('outbox_list').innerHTML = lo || '<div class="row">—</div>';
  }catch(e){ /* سرور در دسترس نیست */ }
}
tick(); setInterval(tick, 2000);
</script>
</body></html>"""


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/status.json"):
            body = json.dumps(build_status(), ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = PAGE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"داشبورد روی http://0.0.0.0:{PORT} · run={RUN}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
