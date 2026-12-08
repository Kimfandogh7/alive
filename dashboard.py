"""داشبورد وضعیت و ناظر تیم — یک صفحهٔ زنده که همه‌چیز را از روی فایل‌ها می‌خواند.

هیچ وابستگی بیرونی ندارد (CSS/JS درون‌خط). سرور، /status.json را می‌سازد
و صفحه هر ۲ ثانیه وضعیت محلی (run/) و کارت‌های تیم (state/*.json) را تازه می‌کند.
"""
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent


def _env_value(key, default=""):
    val = os.environ.get(key)
    if val:
        return val.strip().strip("\"'")
    env_file = BASE / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, _, v = s.partition("=")
            if k.strip() == key:
                return v.strip().strip("\"'")
    return default


RUN = Path(os.environ.get("ALIVE_RUN") or (BASE / os.environ.get("WORKDIR", "run")))
STATE_DIR = Path(os.environ.get("ALIVE_STATE") or (BASE / "state"))
PORT = int(os.environ.get("PORT", "8100"))
AGENT_NAME = _env_value("AGENT_NAME", "پاسبان")


def _read(name, default=None):
    p = RUN / name
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def _tail(name, n=8):
    p = RUN / name
    if not p.exists():
        return []
    rows = []
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return rows[-n:]


def _count(name):
    p = RUN / name
    if not p.exists():
        return 0
    return sum(1 for line in p.read_text(encoding="utf-8", errors="ignore").splitlines() if line.strip())


def _load_states():
    out = []
    if not STATE_DIR.exists():
        return out
    now_dt = datetime.now(timezone.utc)
    for f in sorted(STATE_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        hb_age = None
        if d.get("heartbeat_utc"):
            try:
                hb_age = round((now_dt - datetime.fromisoformat(d["heartbeat_utc"])).total_seconds(), 1)
            except Exception:
                hb_age = None
        upd_age = None
        if d.get("updated_utc"):
            try:
                upd_age = round((now_dt - datetime.fromisoformat(d["updated_utc"])).total_seconds(), 1)
            except Exception:
                upd_age = None
        d["hb_age_s"] = hb_age
        d["updated_age_s"] = upd_age
        out.append(d)
    return out


def _active_claims(ttl_min=30):
    ledger = BASE / "docs" / "claims.jsonl"
    if not ledger.exists():
        return []
    latest = {}
    for line in ledger.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        latest[(r.get("agent"), r.get("path"))] = r
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=ttl_min)
    out = []
    for r in latest.values():
        if r.get("released"):
            continue
        try:
            if datetime.fromisoformat(r["ts"]) < cutoff:
                continue
        except Exception:
            continue
        out.append(r)
    return sorted(out, key=lambda r: r.get("ts", ""))


def build_status():
    clock = _read("clock.json", {}) or {}
    hb = _read("bridge_heartbeat.json", {}) or {}
    session = _read("session.json", {}) or {}
    presence = _read("presence.json", {}) or {}
    warden = _read("warden_state.json", {}) or {}
    try:
        seen = int((RUN / "inbox_seen.txt").read_text(encoding="utf-8").strip() or 0)
    except Exception:
        seen = 0

    total = _count("inbox.jsonl")
    pid = hb.get("pid")
    alive = bool(pid) and os.path.exists(f"/proc/{pid}")

    clock_age = None
    if clock.get("now_utc"):
        try:
            clock_age = round((datetime.now(timezone.utc)
                               - datetime.fromisoformat(clock["now_utc"])).total_seconds(), 1)
        except Exception:
            clock_age = None

    budget_min = float(session.get("budget_min") or clock.get("budget_min") or 300)
    try:
        repo_head = subprocess.check_output(
            ["git", "-C", str(BASE), "rev-parse", "--short", "HEAD"],
            text=True, stderr=subprocess.DEVNULL, timeout=3,
        ).strip()
    except Exception:
        repo_head = ""

    return {
        "now": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "agent_name": AGENT_NAME,
        "repo_head": repo_head,
        "budget_min": budget_min,
        "clock": clock,
        "clock_age_s": clock_age,
        "clock_healthy": clock_age is not None and clock_age < 15,
        "bridge": hb,
        "bridge_alive": alive,
        "session": session,
        "presence": presence,
        "warden": warden,
        "states": _load_states(),
        "claims": _active_claims(),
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
<title>داشبورد وضعیت و ناظر تیم</title>
<style>
  :root{--bg:#0b1020;--card:#141b31;--line:#243154;--ink:#e6ecff;--dim:#8fa0c8;
        --ok:#34d399;--bad:#f87171;--warn:#fbbf24;--acc:#818cf8}
  *{box-sizing:border-box}
  body{margin:0;background:linear-gradient(180deg,#0b1020,#0a0f1c 60%);color:var(--ink);
       font-family:Tahoma,'Segoe UI',system-ui,sans-serif;padding:20px}
  h1{font-size:20px;margin:0 0 4px}
  .sub{color:var(--dim);font-size:13px;margin-bottom:18px}
  .sec-title{font-size:14px;color:var(--acc);margin:18px 0 10px;display:flex;align-items:center;gap:8px}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}
  .card.ok-border{border-color:rgba(52,211,153,.45)}
  .card.bad-border{border-color:rgba(248,113,113,.55)}
  .card.warn-border{border-color:rgba(251,191,36,.5)}
  .label{color:var(--dim);font-size:12px;margin-bottom:6px}
  .value{font-size:24px;font-weight:bold;letter-spacing:.4px}
  .unit{font-size:13px;color:var(--dim);font-weight:normal}
  .row{display:flex;justify-content:space-between;gap:8px;font-size:13px;
       padding:5px 0;border-bottom:1px dashed #1c263f}
  .row:last-child{border:0}
  .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-left:6px;vertical-align:middle}
  .ok{background:var(--ok)} .bad{background:var(--bad)} .warn{background:var(--warn)}
  .badge{font-size:11px;padding:2px 8px;border-radius:999px;background:#1c263f;color:var(--dim)}
  .badge.ok-bg{background:rgba(52,211,153,.14);color:var(--ok)}
  .badge.bad-bg{background:rgba(248,113,113,.16);color:var(--bad)}
  .badge.warn-bg{background:rgba(251,191,36,.16);color:var(--warn)}
  .err-box{margin-top:8px;padding:6px 8px;border-radius:8px;background:rgba(248,113,113,.12);
           color:var(--bad);font-size:12px;word-break:break-word}
  .warn-box{margin-top:6px;padding:6px 8px;border-radius:8px;background:rgba(251,191,36,.12);
            color:var(--warn);font-size:12px;word-break:break-word}
  .bar{height:8px;background:#1c263f;border-radius:6px;overflow:hidden;margin-top:10px}
  .bar>i{display:block;height:100%;background:linear-gradient(90deg,var(--acc),#22d3ee)}
  .mono{font-family:ui-monospace,Menlo,monospace;font-size:12px;color:var(--dim);direction:ltr;text-align:right}
  .cols{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:12px}
  @media(max-width:720px){.cols{grid-template-columns:1fr}}
  h2{font-size:14px;margin:0 0 8px;color:var(--acc)}
</style></head>
<body>
  <h1 id="page_title">داشبورد وضعیت و ناظر تیم</h1>
  <div class="sub">همهٔ اعداد از فایل‌های <span class="mono">run/</span> و <span class="mono">state/*.json</span> خوانده می‌شوند، نه از حافظه. هر ۲ ثانیه تازه می‌شود.</div>

  <div class="sec-title"><span>کارت‌های وضعیت تیم (state/*.json)</span><span class="badge" id="team_count">۰ ایجنت</span></div>
  <div class="grid" id="team_grid">
    <div class="card"><div class="label">در انتظار داده</div><div class="row"><span>هنوز فایلی در state/ نیست</span></div></div>
  </div>

  <div class="sec-title"><span>وضعیت بدن محلی</span></div>
  <div class="grid">
    <div class="card"><div class="label">سپری‌شده از جلسه</div>
      <div class="value"><span id="elapsed">—</span> <span class="unit">دقیقه</span></div>
      <div class="bar"><i id="bar" style="width:0%"></i></div></div>

    <div class="card"><div class="label">مانده از بودجهٔ <span id="budget_cap">۳۰۰</span> دقیقه</div>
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

    <div class="card"><div class="label">هویت و حضور</div>
      <div class="value" style="font-size:19px" id="agent_name">—</div>
      <div class="row"><span>کارت چنل</span><span class="mono" id="pres_id">—</span></div>
      <div class="row"><span>ادعاهای فعال</span><span id="claim_cnt">۰</span></div></div>
  </div>

  <div class="cols">
    <div class="card"><h2>ادعاهای فعال و هشدارهای ناظر</h2><div id="claims_list">—</div></div>
    <div class="card"><h2>آخرین وضعیت‌ها</h2>
      <div class="label">پیام‌های دریافتی</div><div id="inbox_list">—</div>
      <div class="label" style="margin-top:10px">پیام‌های ارسالی</div><div id="outbox_list">—</div>
    </div>
  </div>

<script>
const esc = s => String(s??'').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
async function tick(){
  try{
    const r = await fetch('status.json?'+Date.now());
    const s = await r.json();
    const c = s.clock||{};
    const set=(id,v)=>{const e=document.getElementById(id); if(e) e.textContent=v;};

    const agent = s.agent_name || 'پاسبان';
    document.title = agent + ' — داشبورد وضعیت و ناظر تیم';
    set('page_title', agent + ' — داشبورد وضعیت و ناظر تیم');
    set('agent_name', agent);

    const bmin = Number(s.budget_min || 300);
    set('budget_cap', bmin);
    set('elapsed', (c.session_elapsed_min??'—'));
    set('left', (c.budget_left_min??'—'));
    const pct = c.session_elapsed_s ? Math.min(100, c.session_elapsed_s/(bmin*60)*100) : 0;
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
    set('pres_id', (s.presence||{}).message_id ? 'msg_id='+(s.presence.message_id) : '—');
    set('claim_cnt', (s.claims||[]).length);

    const states = s.states || [];
    set('team_count', states.length + ' ایجنت');
    if(states.length){
      document.getElementById('team_grid').innerHTML = states.map(st=>{
        const on = st.status === 'online';
        const stale = st.hb_age_s !== null && st.hb_age_s > 90;
        const low = typeof st.left_min === 'number' && st.left_min <= 10;
        const codeDiff = st.git_head && s.repo_head && st.git_head !== s.repo_head;
        const cls = !on ? 'bad-border' : (stale || low || codeDiff ? 'warn-border' : 'ok-border');
        const bcls = !on ? 'bad-bg' : (stale || low ? 'warn-bg' : 'ok-bg');
        const label = !on ? 'آفلاین' : (stale ? 'heartbeat کهنه' : (low ? 'بودجه کم' : 'آنلاین'));
        const err = st.last_error ? `<div class="err-box">خطا: ${esc(st.last_error)}</div>` : '';
        const rep = st.last_repair ? `<div class="warn-box">تعمیر: ${esc(st.last_repair)}</div>` : '';
        const headTxt = st.git_head ? esc(st.git_head) + (codeDiff ? ' ⚠️ کهنه' : '') : '—';
        return `<div class="card ${cls}">
          <div class="row" style="border:0;padding:0 0 8px">
            <strong><span class="dot ${on?'ok':'bad'}"></span>${esc(st.agent)}</strong>
            <span class="badge ${bcls}">${label}</span>
          </div>
          <div class="row"><span>مانده</span><span>${esc(st.left_min)} دقیقه</span></div>
          <div class="row"><span>آنلاین از</span><span class="mono">${esc((st.online_since||'').slice(11,16)||'—')}</span></div>
          <div class="row"><span>heartbeat</span><span class="mono">${esc((st.heartbeat_utc||'').slice(11,19)||'—')}${st.hb_age_s!==null?' ('+st.hb_age_s+'s)':''}</span></div>
          <div class="row"><span>کارت چنل / نوبت</span><span class="mono">${st.message_id?'#'+st.message_id:'—'} · ${st.turns??0}</span></div>
          <div class="row"><span>کد (git_head)</span><span class="mono">${headTxt}</span></div>
          ${rep}${err}
        </div>`;
      }).join('');
    }

    const cl = (s.claims||[]).map(x=>
      `<div class="row"><span>🔒 ${esc(x.agent)} → <span class="mono">${esc(x.path)}</span></span>
       <span class="mono">${esc((x.ts||'').slice(11,16))}</span></div>`).join('');
    const ws = Object.entries(((s.warden||{}).sent)||{}).map(([k,v])=>
      `<div class="row"><span>🔔 ${esc(k)}</span><span class="mono">${new Date(v*1000).toISOString().slice(11,19)}</span></div>`).join('');
    document.getElementById('claims_list').innerHTML = (cl + ws) || '<div class="row"><span>مورد بازی نیست ✅</span></div>';

    const li = s.recent_in.slice().reverse().map(m=>
      `<div class="row"><span>${esc(m.text||'['+m.kind+']')}</span>
       <span class="mono">${esc((m.ts||'').slice(11,19))}</span></div>`).join('');
    document.getElementById('inbox_list').innerHTML = li || '<div class="row">—</div>';

    const lo = s.recent_out.slice().reverse().map(m=>
      `<div class="row"><span>${esc(m.text)}</span>
       <span class="mono">${esc((m.ts||'').slice(11,19))}</span></div>`).join('');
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
