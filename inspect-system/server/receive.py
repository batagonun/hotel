# -*- coding: utf-8 -*-
"""برنامج الاستلام على كمبيوتر المحطة (الإصدار 1.9).

يستلم ملفات الزيارة المشفّرة التي تصل على واتساب، ويفك تشفيرها ويتحقق منها،
ثم يحفظ كل تفتيش في بيانات الخادم وفي مجلد ناديه دون تكرار، مثل التفتيش الذي
يصل عبر واي فاي المكتب تماماً.

- مجلد الاستلام الافتراضي: D:\\W\\نظام_التفتيش\\استلام (أو INSPECT_INBOX).
  يُحفظ فيه ملف واتساب، أو يُضبط INSPECT_INBOX على مجلد التنزيلات نفسه.
- الملف الذي يُستلم يُنقل إلى «استلام\\تم»، والمرفوض إلى «استلام\\مرفوض» مع سبب الرفض
  في السجل. أي ملف آخر في المجلد (ليس ملف زيارة) يُترك كما هو.
- مفتاح النقل يُقرأ من إعدادات الخادم (بيانات\\config.json) التي يرفعها المشرف.
- يعمل تلقائياً داخل الخادم كل 20 ثانية، ويمكن تشغيله يدوياً:
      python receive.py            (مرة واحدة)
      python receive.py --watch    (مراقبة مستمرة)

يعتمد على مكتبة Python القياسية فقط.
"""
import base64
import hashlib
import hmac
import json
import os
import shutil
import sys
import time

TAG = b"inspect-enc/v1"


class PackageError(Exception):
    pass


# ---------------------------------------------------------------- التشفير (مطابق لـ app/crypto.js)

def _sub_keys(key):
    return (hmac.new(key, b"enc", hashlib.sha256).digest(),
            hmac.new(key, b"mac", hashlib.sha256).digest())


def key_id(key):
    return hashlib.sha256(b"kid" + key).hexdigest()[:8]


def _stream(enc_key, nonce, data):
    base = hmac.new(enc_key, digestmod=hashlib.sha256)
    blocks = []
    for ctr in range((len(data) + 31) // 32):
        h = base.copy()
        h.update(nonce + ctr.to_bytes(8, "big"))
        blocks.append(h.digest())
    ks = b"".join(blocks)[:len(data)]
    if not data:
        return b""
    return (int.from_bytes(data, "big") ^ int.from_bytes(ks, "big")).to_bytes(len(data), "big")


def _mac(mac_key, kid, nonce, ct):
    return hmac.new(mac_key, TAG + kid.encode() + nonce + ct, hashlib.sha256).digest()


def seal(key_hex, obj, meta=None):
    """تشفير كائن إلى نص ملف زيارة (للاختبارات ولأي أداة على الكمبيوتر)."""
    key = bytes.fromhex(key_hex)
    enc, mac = _sub_keys(key)
    kid = key_id(key)
    nonce = os.urandom(16)
    ct = _stream(enc, nonce, json.dumps(obj, ensure_ascii=False).encode("utf-8"))
    b = lambda x: base64.b64encode(x).decode()  # noqa: E731
    return json.dumps({"app": "inspect-enc", "v": 1, "kid": kid, "n": b(nonce), "ct": b(ct),
                       "mac": b(_mac(mac, kid, nonce, ct)), "meta": meta or {}})


def open_package(key_hex, env):
    if isinstance(env, (str, bytes)):
        env = json.loads(env)
    if not isinstance(env, dict) or env.get("app") != "inspect-enc" or env.get("v") != 1:
        raise PackageError("ليس ملف زيارة مشفّراً")
    key = bytes.fromhex(key_hex)
    if env.get("kid") != key_id(key):
        raise PackageError("الملف مشفّر بمفتاح نقل مختلف عن مفتاح الإدارة")
    enc, mac = _sub_keys(key)
    try:
        nonce = base64.b64decode(env["n"])
        ct = base64.b64decode(env["ct"])
        tag = base64.b64decode(env["mac"])
    except Exception:  # noqa: BLE001
        raise PackageError("الملف تالف")
    if not hmac.compare_digest(_mac(mac, env["kid"], nonce, ct), tag):
        raise PackageError("الملف تالف أو عُدّل بعد إرساله")
    return json.loads(_stream(enc, nonce, ct).decode("utf-8"))


# ---------------------------------------------------------------- الاستلام

def valid_inspection(x):
    return (isinstance(x, dict) and x.get("id") and isinstance(x.get("snap"), dict)
            and isinstance(x["snap"].get("axes"), list) and isinstance(x.get("header"), dict)
            and isinstance(x.get("result"), dict) and x.get("status") == "done")


def transfer_key(srv):
    cfg = (srv.config_doc().get("config") or {})
    return ((cfg.get("transfer") or {}).get("key") or "").strip()


def default_inbox(srv):
    return os.environ.get("INSPECT_INBOX") or os.path.join(os.path.dirname(os.path.normpath(srv.DATA)), "استلام")


def _move(path, sub):
    d = os.path.join(os.path.dirname(path), sub)
    os.makedirs(d, exist_ok=True)
    stem, ext = os.path.splitext(os.path.basename(path))
    dst = os.path.join(d, os.path.basename(path))
    n = 1
    while os.path.exists(dst):
        n += 1
        dst = os.path.join(d, f"{stem} ({n}){ext}")
    shutil.move(path, dst)
    return dst


def store(srv, insp):
    """يحفظ التفتيش إن كان جديداً أو أحدث من المحفوظ. يعيد added / replaced / duplicate / deleted."""
    cfg = srv.config_doc().get("config") or {}
    if insp["id"] in (cfg.get("inspDeleted") or []):
        return "deleted"
    with srv.LOCK:
        old = srv.jread(srv.insp_path(insp["id"]))
        if old and float(old.get("finishedAt") or 0) >= float(insp.get("finishedAt") or 0):
            return "duplicate"
        insp = dict(insp)
        insp.pop("synced", None)
        insp.pop("imported", None)
        insp["receivedVia"] = "whatsapp"
        srv.jwrite(srv.insp_path(insp["id"]), insp)
        srv.mirror_to_club(insp)
    return "replaced" if old else "added"


def scan_once(srv, inbox=None):
    """يمر على مجلد الاستلام مرة واحدة. يعيد ملخصاً بالأعداد."""
    inbox = inbox or default_inbox(srv)
    os.makedirs(inbox, exist_ok=True)
    out = {"files": 0, "added": 0, "replaced": 0, "duplicate": 0, "rejected": 0}
    key = None
    for name in sorted(os.listdir(inbox)):
        path = os.path.join(inbox, name)
        if not os.path.isfile(path) or not name.lower().endswith(".json"):
            continue
        try:
            if time.time() - os.path.getmtime(path) < 2:  # الملف ما زال يُكتب
                continue
            with open(path, "rb") as f:
                raw = f.read()
            env = json.loads(raw.decode("utf-8-sig"))
        except (OSError, ValueError):
            continue
        if not isinstance(env, dict) or env.get("app") != "inspect-enc":
            continue  # ليس ملف زيارة: يُترك مكانه
        out["files"] += 1
        try:
            if key is None:
                key = transfer_key(srv)
            if not key:
                raise PackageError("لم يُفعَّل النقل المشفّر بعد: لا يوجد مفتاح نقل في إعدادات الخادم")
            payload = open_package(key, env)
            items = payload.get("inspections") if isinstance(payload, dict) else None
            if payload.get("app") != "inspect" or not isinstance(items, list):
                raise PackageError("محتوى الملف غير متوقع")
            good = [x for x in items if valid_inspection(x)]
            if not good:
                raise PackageError("لا يحتوي الملف على تفتيش مكتمل صالح")
            counts = {}
            for x in good:
                r = store(srv, x)
                counts[r] = counts.get(r, 0) + 1
                if r in out:
                    out[r] += 1
            srv.log("package_received", file=name, by=payload.get("by"), **counts)
            _move(path, "تم")
        except PackageError as e:
            out["rejected"] += 1
            srv.log("package_rejected", file=name, error=str(e))
            _move(path, "مرفوض")
    return out


def watch(srv, inbox=None, every=None, stop=None):
    every = every or float(os.environ.get("INSPECT_RECEIVE_EVERY") or 20)
    while not (stop and stop.is_set()):
        try:
            scan_once(srv, inbox)
        except Exception as e:  # noqa: BLE001
            srv.log("receive_error", error=str(e))
        time.sleep(every)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import server as srv  # noqa: E402
    for p in (srv.DATA, srv.INSP_DIR, srv.CLUBS):
        os.makedirs(p, exist_ok=True)
    inbox = default_inbox(srv)
    print("مجلد الاستلام:", inbox)
    if "--watch" in sys.argv:
        print("مراقبة مستمرة. أغلق النافذة للإيقاف.")
        watch(srv, inbox)
    else:
        r = scan_once(srv, inbox)
        print(f"ملفات: {r['files']} · جديد: {r['added']} · أحدث: {r['replaced']} · مكرر: {r['duplicate']} · مرفوض: {r['rejected']}")


if __name__ == "__main__":
    main()
