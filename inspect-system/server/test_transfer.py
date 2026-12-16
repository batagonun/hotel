# -*- coding: utf-8 -*-
"""اختبار آلي للنقل المشفّر (الإصدار 1.9): مفتاح النقل العام والخاص، برنامج الاستلام داخل
الخادم، تجهيز ملف التطبيق للمفتشين، وتطابق التشفير والكود بين تطبيق الهاتف (app/crypto.js)
وكمبيوتر المحطة (receive.py).

التشغيل:  python test_transfer.py
اختبارات تطابق JavaScript تعمل إن كان Node.js مثبتاً، وتُتخطى إن لم يكن.
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "app")
sys.path.insert(0, HERE)
import receive  # noqa: E402

tmp = tempfile.mkdtemp(prefix="inspect_transfer_")
DATA = os.path.join(tmp, "data")
CLUBS = os.path.join(tmp, "clubs")
INBOX = os.path.join(tmp, "inbox")
os.makedirs(DATA)
CODE_KEY = os.urandom(32).hex()
CONFIG = {"rev": 3, "config": {"users": [{"id": "U1", "name": "المشرف", "role": "supervisor", "pin": "1234"},
                                         {"id": "U2", "name": "مفتش 1", "role": "inspector", "pin": "1111"}],
                               "lists": [{"id": "L1", "title": "قائمة"}], "places": [], "facilities": [],
                               "transfer": {"codeKey": CODE_KEY, "codeMode": True, "hours": 6}, "inspDeleted": ["N_DEL"]}}
with open(os.path.join(DATA, "config.json"), "w", encoding="utf-8") as f:
    json.dump(CONFIG, f, ensure_ascii=False)
PORT = 8791
LOCAL = f"http://127.0.0.1:{PORT}"

env = dict(os.environ, INSPECT_PORT=str(PORT), INSPECT_DATA=DATA, INSPECT_CLUBS=CLUBS, INSPECT_INBOX=INBOX,
           INSPECT_RECEIVE_EVERY="0.5", PYTHONIOENCODING="utf-8")
proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "server.py")], env=env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

passed = failed = 0


def check(name, cond, info=""):
    global passed, failed
    if cond:
        passed += 1
        print("  ✓", name)
    else:
        failed += 1
        print("  ✗", name, info)


PHOTO = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + os.urandom(2000)).decode()


def insp(iid, finished=1000.0, place="المطعم", photos=1):
    return {"id": iid, "status": "done", "finishedAt": finished, "inspectorId": "U2",
            "snap": {"title": "قائمة التحقق للمطعم", "axes": [{"id": "A1", "name": "محور", "items": [{"id": "I1", "cls": "e", "text": "بند"}]}]},
            "header": {"facility": "نادي الاختبار", "place": place, "date": "2026-12-15", "time": "10:00", "inspector": "مفتش 1"},
            "answers": {"I1": {"v": "م", "photos": [PHOTO] * photos}}, "result": {"score": 100},
            "codeSessions": [{"id": "U2-1", "at": 1, "exp": 2}]}


def drop(name, text):
    os.makedirs(INBOX, exist_ok=True)
    p = os.path.join(INBOX, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    old = time.time() - 10  # كأن الملف اكتمل حفظه
    os.utime(p, (old, old))
    return p


def wait_gone(p, sec=8):
    for _ in range(int(sec * 10)):
        if not os.path.exists(p):
            return True
        time.sleep(0.1)
    return False


def stored(iid):
    p = os.path.join(DATA, "تفتيشات", "i_" + iid + ".json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def call(path, body):
    req = urllib.request.Request(LOCAL + path, data=json.dumps(body).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


for _ in range(80):
    try:
        call("/api", {"action": "hello"})
        break
    except Exception:  # noqa: BLE001
        time.sleep(0.1)


try:
    print("أولاً: مفتاح النقل على كمبيوتر الإدارة")
    r = call("/api", {"action": "requestAccess", "deviceId": "PC", "inspectorName": "المشرف"})
    r = call("/api", {"action": "accessStatus", "deviceId": "PC", "requestId": r.get("requestId")})
    tok = r.get("token")
    r = call("/api", {"action": "poll", "token": tok})
    PUB, PRIV = r.get("transferPub"), r.get("transferPriv")
    check("الخادم ينشئ مفتاح النقل عند التفعيل ويعطي العام", PUB and PUB.get("n") and "d" not in PUB)
    check("جلسة المشرف تستلم المفتاح الخاص", PRIV and PRIV.get("d") and PRIV.get("kid") == PUB.get("kid"))
    keyfile = os.path.join(DATA, receive.KEYS_FILE)
    cfg_now = json.load(open(os.path.join(DATA, "config.json"), encoding="utf-8"))
    check("المفتاح الخاص في ملف مستقل وليس في الإعدادات المتزامنة", os.path.exists(keyfile) and PRIV["d"] not in json.dumps(cfg_now))
    r2 = call("/api", {"action": "getConfig", "token": tok})
    check("getConfig يعيد المفتاح العام نفسه", (r2.get("transferPub") or {}).get("n") == PUB["n"])
    import socket
    so = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    so.connect(("10.255.255.255", 1))
    remote = f"http://{so.getsockname()[0]}:{PORT}"
    so.close()

    def rcall(body):
        req = urllib.request.Request(remote + "/api", data=json.dumps(body).encode(), method="POST")
        with urllib.request.urlopen(req, timeout=30) as rr:
            return json.loads(rr.read())

    rq = rcall({"action": "requestAccess", "deviceId": "PHONE-U2", "deviceName": "هاتف", "inspectorId": "U2", "inspectorName": "مفتش 1"})
    call("/admin/api/approve", {"id": rq.get("requestId")})
    rtok = rcall({"action": "accessStatus", "deviceId": "PHONE-U2", "requestId": rq.get("requestId")}).get("token")
    rcall({"action": "identify", "token": rtok, "inspectorId": "U2", "inspectorName": "مفتش 1"})
    rp = rcall({"action": "poll", "token": rtok})
    check("هاتف مفتش متصل بالشبكة لا يستلم المفتاح الخاص", rp.get("ok") and rp.get("transferPub") and "transferPriv" not in rp, rp)
    try:
        urllib.request.urlopen(LOCAL + "/app/bundle.js", timeout=5)
        check("الخادم لا يعرض bundle.js على الشبكة", False)
    except urllib.error.HTTPError as e:
        check("الخادم لا يعرض bundle.js على الشبكة", e.code == 404)

    print("ثانياً: التشفير في Python")
    env1 = receive.seal(PUB, {"app": "inspect", "x": "تجربة"})
    check("فتح ملف مشفّر بالمفتاح الخاص", receive.open_package(PRIV, env1)["x"] == "تجربة")
    check("المحتوى لا يظهر نصاً واضحاً", "تجربة" not in env1)
    other = receive.new_keys()
    try:
        receive.open_package(receive.private(other), env1)
        check("رفض مفتاح آخر", False)
    except receive.PackageError as e:
        check("رفض مفتاح آخر: " + str(e), True)
    j = json.loads(env1)
    j["ct"] = base64.b64encode(bytes([base64.b64decode(j["ct"])[0] ^ 1]) + base64.b64decode(j["ct"])[1:]).decode()
    try:
        receive.open_package(PRIV, j)
        check("رفض ملف معدَّل", False)
    except receive.PackageError as e:
        check("رفض ملف معدَّل: " + str(e), True)

    print("ثالثاً: تجهيز ملف التطبيق للمفتشين")
    import importlib.util
    sys.path.insert(0, HERE)
    os.environ.update(INSPECT_DATA=DATA, INSPECT_CLUBS=CLUBS)
    spec = importlib.util.spec_from_file_location("server_t", os.path.join(HERE, "server.py"))
    srv_t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv_t)
    import prepare_apk
    bpath = os.path.join(tmp, "bundle.js")
    prepare_apk.build(srv_t, bpath)
    btxt = open(bpath, encoding="utf-8").read()
    bj = json.loads(btxt[btxt.index("=") + 1:].strip().rstrip(";"))
    check("ملف التطبيق يحمل القوائم والمستخدمين وإعدادات الكود", bj["config"]["lists"] and bj["config"]["transfer"]["codeKey"] == CODE_KEY
          and len(bj["config"]["users"]) == 6 and sorted(u.get("slot", 0) for u in bj["config"]["users"]) == [0, 1, 2, 3, 4, 5])  # 2.0: المشرف وخمسة مفتشين
    check("ملف التطبيق يحمل المفتاح العام فقط", bj["transferPub"]["n"] == PUB["n"] and PRIV["d"] not in btxt)
    check("رمز المشرف لا يُحمل في ملف التطبيق", "1234" not in btxt and "1111" in btxt)

    print("رابعاً: الاستلام داخل الخادم")
    p1 = drop("زيارة_المطعم.json", receive.seal(PUB, {"app": "inspect", "v": 1, "by": "مفتش 1",
                                                      "inspections": [insp("N_A"), insp("N_B", place="المطبخ", photos=2)]}))
    check("الخادم استلم الملف من مجلد الاستلام", wait_gone(p1))
    check("الملف نُقل إلى «تم»", os.path.exists(os.path.join(INBOX, "تم", "زيارة_المطعم.json")))
    a = stored("N_A")
    check("التفتيش حُفظ في بيانات الخادم", a is not None and a.get("receivedVia") == "whatsapp")
    check("جلسة الكود محفوظة مع التفتيش", a and a.get("codeSessions") == [{"id": "U2-1", "at": 1, "exp": 2}])
    club = os.path.join(CLUBS, "نادي الاختبار", "مدخلات")
    js = os.listdir(os.path.join(club, "تفتيشات")) if os.path.isdir(club) else []
    check("نسخة مقروءة في مجلد النادي", len([f for f in js if "[N_A]" in f or "[N_B]" in f]) == 2, js)
    ph = [f for d in os.listdir(os.path.join(club, "صور")) for f in os.listdir(os.path.join(club, "صور", d))] if os.path.isdir(club) else []
    check("الصور في مجلد النادي", len(ph) == 3, ph)

    p2 = drop("زيارة_المطعم (1).json", receive.seal(PUB, {"app": "inspect", "v": 1, "inspections": [insp("N_A")]}))
    check("ملف مكرر يُستلم دون تكرار", wait_gone(p2) and len(os.listdir(os.path.join(club, "تفتيشات"))) == 2)
    p3 = drop("أحدث.json", receive.seal(PUB, {"app": "inspect", "v": 1, "inspections": [insp("N_A", finished=2000.0)]}))
    check("نسخة أحدث تحل محل القديمة", wait_gone(p3) and stored("N_A")["finishedAt"] == 2000.0
          and len(os.listdir(os.path.join(club, "تفتيشات"))) == 2)
    p4 = drop("محذوف.json", receive.seal(PUB, {"app": "inspect", "v": 1, "inspections": [insp("N_DEL")]}))
    check("تفتيش حذفه المشرف لا يعود", wait_gone(p4) and stored("N_DEL") is None)

    bad = json.loads(receive.seal(PUB, {"app": "inspect", "v": 1, "inspections": [insp("N_X")]}))
    bad["mac"] = base64.b64encode(os.urandom(32)).decode()
    p5 = drop("معدل.json", json.dumps(bad))
    check("ملف معدَّل يُنقل إلى «مرفوض»", wait_gone(p5) and os.path.exists(os.path.join(INBOX, "مرفوض", "معدل.json"))
          and stored("N_X") is None)
    p6 = drop("مفتاح_آخر.json", receive.seal(receive.public(other), {"app": "inspect", "v": 1, "inspections": [insp("N_Y")]}))
    check("ملف بمفتاح آخر يُرفض", wait_gone(p6) and stored("N_Y") is None)
    p7 = drop("ملف_آخر.json", json.dumps({"hello": 1}))
    p8 = drop("تفتيش_غير_مشفر.json", json.dumps({"app": "inspect", "v": 1, "inspections": [insp("N_P")]}))
    time.sleep(2)
    check("ملفات أخرى في المجلد تُترك مكانها", os.path.exists(p7) and os.path.exists(p8) and stored("N_P") is None)

    big = insp("N_BIG", photos=0)
    big["answers"]["I1"]["photos"] = ["data:image/jpeg;base64," + base64.b64encode(os.urandom(150000)).decode() for _ in range(40)]
    t0 = time.time()
    p9 = drop("كبير.json", receive.seal(PUB, {"app": "inspect", "v": 1, "inspections": [big]}))
    ok9 = wait_gone(p9, 40)
    check("ملف زيارة بـ 40 صورة (%.1f ميجا) يُستلم في %.1f ثانية" % (os.path.getsize(os.path.join(INBOX, "تم", "كبير.json")) / 1e6 if ok9 else 0, time.time() - t0),
          ok9 and stored("N_BIG") is not None)

    print("خامساً: تطابق تطبيق الهاتف (JavaScript) مع كمبيوتر المحطة")
    node = shutil.which("node")
    if not node:
        print("  - Node.js غير مثبت: تُخطّت اختبارات التطابق")
    else:
        sec = CODE_KEY
        js_code = r"""
const C = require(process.argv[1]); const pub = JSON.parse(process.argv[2]), sec = process.argv[3], priv = JSON.parse(process.argv[6]);
const out = { codes: [100, 2938471, 4000000].map(s => C.code(sec, 'U2', s)),
  env: C.seal(pub, { app: 'inspect', v: 1, by: 'مفتش 1', inspections: [JSON.parse(process.argv[4])] }, { count: 1 }),
  back: C.open(priv, process.argv[5]).x, sha: C.hex(C.sha256(C.utf8('abc'))), kid: C.keyId(pub) };
let fail = ''; try { C.open({ n: pub.n, d: '3' }, out.env); } catch (e) { fail = e.message; } out.noPriv = fail;
process.stdout.write(JSON.stringify(out));
"""
        r = subprocess.run([node, "-e", js_code, os.path.join(APP, "crypto.js"), json.dumps(PUB), sec,
                            json.dumps(insp("N_JS"), ensure_ascii=False), receive.seal(PUB, {"x": "من بايثون"}), json.dumps(PRIV)],
                           capture_output=True, text=True, encoding="utf-8")
        o = json.loads(r.stdout or "{}") if r.returncode == 0 else {}
        if not o:
            print(r.stderr[:500])
        import hashlib
        import hmac as _h

        def py_code(s):
            d = _h.new(bytes.fromhex(sec), f"U2|{s}".encode(), hashlib.sha256).digest()
            k = d[31] & 15
            return str((int.from_bytes(d[k:k + 4], "big") & 0x7fffffff) % 1000000).zfill(6)

        check("SHA-256 في الهاتف صحيح", o.get("sha") == hashlib.sha256(b"abc").hexdigest())
        check("كود التشغيل نفسه في الهاتف والكمبيوتر", o.get("codes") == [py_code(s) for s in (100, 2938471, 4000000)])
        check("رقم المفتاح نفسه في الهاتف والكمبيوتر", o.get("kid") == PUB["kid"])
        check("هاتف المشرف يفتح ملفاً شفّره الكمبيوتر", o.get("back") == "من بايثون")
        check("دون المفتاح الخاص لا يُفتح الملف", "تالف" in (o.get("noPriv") or ""))
        p10 = drop("من_الهاتف.json", o.get("env") or "{}")
        check("الكمبيوتر يستلم ملفاً شفّره الهاتف", wait_gone(p10) and stored("N_JS") is not None)
finally:
    proc.terminate()
    try:
        proc.wait(5)
    except Exception:  # noqa: BLE001
        proc.kill()
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\nالنتيجة: {passed} ناجح، {failed} فاشل")
sys.exit(1 if failed else 0)
