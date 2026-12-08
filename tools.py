"""ابزارهای امن و محلی — نمونهٔ فاز «تصمیم» در مرحلهٔ ۵."""
import ast
import json
import operator
import os
from datetime import datetime

_BIN = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_UN = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("توان خیلی بزرگ")
        return _BIN[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UN:
        return _UN[type(node.op)](_eval(node.operand))
    raise ValueError("عبارت مجاز نیست")


def _calc(expr, **_):
    value = _eval(ast.parse(str(expr), mode="eval"))
    if isinstance(value, float) and (value != value or abs(value) == float("inf")):
        raise ValueError("نتیجهٔ نامعتبر")
    return value


def _now(**_):
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _save_note(workdir, text, **_):
    path = os.path.join(workdir, "notes.jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": _now(), "text": text}, ensure_ascii=False) + "\n")
    return f"یادداشت ذخیره شد ({len(str(text))} کاراکتر)"


def _read_notes(workdir, limit=5, **_):
    path = os.path.join(workdir, "notes.jsonl")
    if not os.path.exists(path):
        return "هیچ یادداشتی نیست."
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    rows = rows[-int(limit):]
    return "\n".join(f"{r['ts']} — {r['text']}" for r in rows) or "خالی است."


CATALOG = {
    "now":        (lambda w, a: _now(),                                  "زمان فعلی"),
    "calc":       (lambda w, a: _calc(**a),                              'محاسبهٔ ریاضی، args: {"expr": "2*(3+4)"}'),
    "save_note":  (lambda w, a: _save_note(w, **a),                      'ذخیرهٔ یادداشت، args: {"text": "..."}'),
    "read_notes": (lambda w, a: _read_notes(w, **a),                     "خواندن آخرین یادداشت‌ها"),
}


def describe():
    return "\n".join(f"- {name}: {desc}" for name, (_, _, desc) in CATALOG.items())


def run(name, args, workdir):
    """اجرای ابزار. استثنا را به نتیجهٔ متنی تبدیل می‌کند تا حلقه نمیرد."""
    if name not in CATALOG:
        return False, f"ابزار ناشناخته: {name}"
    fn = CATALOG[name][0]
    try:
        return True, str(fn(workdir, args or {}))
    except Exception as e:
        return False, f"خطای ابزار {name}: {type(e).__name__}: {e}"
