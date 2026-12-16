# -*- coding: utf-8 -*-
"""اختبار آلي للإصدار 2.0: خمسة مفتشين مرقّمين من 1 إلى 5.

- ترقيم المفتشين الحاليين دون تغيير أرقام تعريفهم، وإضافة الخانات الناقصة.
- تطابق النتيجة بين البرنامج على الهاتف (app/inspectors.js) وتجهيز ملف التطبيق (slots.py).
- ملف التطبيق يحمل الخانات الخمس دائماً دون رمز المشرف.
- لكل خانة كود تشغيل مختلف، واسم المفتش يُنظَّف قبل وضعه في التقرير.

التشغيل:  python test_inspectors.py
اختبارات JavaScript تعمل إن كان Node.js مثبتاً، وتُتخطى إن لم يكن.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "app")
sys.path.insert(0, HERE)
import slots  # noqa: E402

passed = failed = 0


def check(name, cond, info=""):
    global passed, failed
    if cond:
        passed += 1
        print("  ✓", name)
    else:
        failed += 1
        print("  ✗", name, info)


SUP = {"id": "U1", "name": "المشرف", "role": "supervisor", "pin": "1234"}
CASES = {
    "فارغة": [],
    "البيانات الأولية": [SUP, {"id": "U2", "name": "مفتش 1", "role": "inspector", "pin": "1111"},
                         {"id": "U3", "name": "مفتش 2", "role": "inspector", "pin": "2222"}],
    "أسماء أشخاص": [SUP, {"id": "U7", "name": "أحمد سالم", "role": "inspector", "pin": "5555"},
                    {"id": "U8", "name": "سعيد حسن", "role": "inspector", "pin": "6666"}],
    "سبعة مفتشين": [SUP] + [{"id": "X%d" % k, "name": "م%d" % k, "role": "inspector", "pin": str(7000 + k)} for k in range(7)],
    "أرقام مكررة": [SUP, {"id": "A", "name": "مفتش 2", "role": "inspector", "slot": 2},
                    {"id": "B", "name": "مفتش 2", "role": "inspector", "slot": 2}],
    "أرقام هندية": [SUP, {"id": "H", "name": "مفتش ٣", "role": "inspector"}],
    "مشرف برقم": [dict(SUP, slot=1)],
    "رقم تعريف محجوز": [SUP, {"id": "I1", "name": "مشرف ثان", "role": "supervisor", "pin": "9999"}],
}

print("أولاً: ترقيم المفتشين (slots.py)")
seed = copy.deepcopy(CASES["البيانات الأولية"])
check("تُضاف الخانات الناقصة", slots.ensure_slots(seed) is True)
ins = [u for u in seed if u.get("slot")]
check("خمسة مفتشين مرقّمون من 1 إلى 5", sorted(u["slot"] for u in ins) == [1, 2, 3, 4, 5])
check("المفتشون الحاليون يحتفظون بأرقام تعريفهم", [u["id"] for u in sorted(ins, key=lambda u: u["slot"])][:2] == ["U2", "U3"])
check("الخانات الجديدة بأرقام تعريف ثابتة I3 وI4 وI5", [u["id"] for u in sorted(ins, key=lambda u: u["slot"])][2:] == ["I3", "I4", "I5"])
check("اسم كل خانة «مفتش رقم»", all(u["name"] == "مفتش %d" % u["slot"] for u in ins))
check("المشرف بلا رقم وبرمزه", seed[0] == SUP)
check("التشغيل مرة ثانية لا يغيّر شيئاً", slots.ensure_slots(seed) is False)

ppl = copy.deepcopy(CASES["أسماء أشخاص"]); slots.ensure_slots(ppl)
a = {u["id"]: u for u in ppl}
check("اسم الشخص القديم يُحفظ اسماً للمكلَّف", a["U7"].get("assignee") == "أحمد سالم" and a["U7"]["name"] == "مفتش 1")
check("ويبقى رمزه السري كما هو", a["U8"]["pin"] == "6666" and a["U8"]["slot"] == 2)

seven = copy.deepcopy(CASES["سبعة مفتشين"]); slots.ensure_slots(seven)
check("مع سبعة مفتشين: خمسة مرقّمون والاثنان الزائدان بلا رقم",
      sum(1 for u in seven if u.get("slot")) == 5 and sum(1 for u in seven if u["role"] == "inspector" and not u.get("slot")) == 2
      and len(seven) == 8)

dup = copy.deepcopy(CASES["أرقام مكررة"]); slots.ensure_slots(dup)
check("الرقم المكرر يُصحَّح", sorted(u["slot"] for u in dup if u.get("slot")) == [1, 2, 3, 4, 5] and len({u["slot"] for u in dup if u.get("slot")}) == 5)
hin = copy.deepcopy(CASES["أرقام هندية"]); slots.ensure_slots(hin)
check("«مفتش ٣» بالأرقام الهندية يأخذ الخانة 3", next(u for u in hin if u["id"] == "H")["slot"] == 3)
sp = copy.deepcopy(CASES["مشرف برقم"]); slots.ensure_slots(sp)
check("المشرف لا يأخذ رقم مفتش", "slot" not in sp[0])
res = copy.deepcopy(CASES["رقم تعريف محجوز"]); slots.ensure_slots(res)
check("رقم تعريف محجوز لمستخدم آخر لا يتكرر", len({u["id"] for u in res}) == len(res) and any(u["id"] == "I1x" for u in res))

print("ثانياً: ملف التطبيق يحمل الخانات الخمس")
tmp = tempfile.mkdtemp(prefix="inspect_slots_")
try:
    os.environ["INSPECT_DATA"] = os.path.join(tmp, "data")
    os.environ["INSPECT_CLUBS"] = os.path.join(tmp, "clubs")
    os.makedirs(os.environ["INSPECT_DATA"])
    cfg = {"rev": 4, "config": {"users": copy.deepcopy(CASES["البيانات الأولية"]), "lists": [], "places": [], "facilities": [],
                                "transfer": {"codeKey": os.urandom(32).hex(), "codeMode": True, "hours": 6}}}
    with open(os.path.join(os.environ["INSPECT_DATA"], "config.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)
    import server as srv  # noqa: E402
    import prepare_apk  # noqa: E402
    out = os.path.join(tmp, "bundle.js")
    b = prepare_apk.build(srv, out)
    us = b["config"]["users"]
    check("ملف التطبيق فيه خمسة مفتشين مرقّمين", sorted(u["slot"] for u in us if u.get("slot")) == [1, 2, 3, 4, 5])
    check("رمز المشرف لا يُحمل في ملف التطبيق", all(u["pin"] == "" for u in us if u["role"] == "supervisor"))
    saved = srv.config_doc()["config"]["users"]
    check("التجهيز لا يغيّر إعدادات الخادم نفسها", saved == CASES["البيانات الأولية"])
    with open(out, encoding="utf-8") as f:
        txt = f.read()
    check("الملف المكتوب يحمل الخانة الخامسة", '"slot": 5' in txt)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("ثالثاً: البرنامج على الهاتف (JavaScript)")
node = shutil.which("node")
if not node:
    print("  - Node.js غير مثبت: تُخطّت اختبارات JavaScript")
else:
    js = r"""
const I = require(process.argv[1]); const C = require(process.argv[2]); const cases = JSON.parse(process.argv[3]);
const out = { cases: {}, again: {} };
for (const [k, us] of Object.entries(cases)) { out.cases[k] = us; I.ensureSlots(us); out.again[k] = I.ensureSlots(us); }
const key = C.newKey(); const step = 2938471;
out.codes = ['I1', 'U2', 'I3', 'I4', 'I5'].map(id => C.code(key, id, step));
out.clean = ['  محمد   أحمد  ', 'a', '<b>سامي</b>', '١٢٣', 'x'.repeat(60)].map(I.cleanName);
out.sig = I.signature('محمد علي', { slot: 3 }); out.sigNo = I.signature('', { slot: 4 }); out.disp = I.display({ slot: 2, assignee: 'سعيد' });
out.ok = [I.slotsOk(cases['البيانات الأولية']), I.slotsOk([])];
out.msg = I.assignMessage(3, 'محمد', 6);
process.stdout.write(JSON.stringify(out));
"""
    r = subprocess.run([node, "-e", js, os.path.join(APP, "inspectors.js"), os.path.join(APP, "crypto.js"),
                        json.dumps(CASES, ensure_ascii=False)], capture_output=True, text=True, encoding="utf-8")
    o = json.loads(r.stdout or "{}") if r.returncode == 0 else {}
    if not o:
        print(r.stderr[:500])
    same = True
    for k, us in CASES.items():
        py = copy.deepcopy(us)
        slots.ensure_slots(py)
        if json.dumps(py, ensure_ascii=False, sort_keys=True) != json.dumps((o.get("cases") or {}).get(k), ensure_ascii=False, sort_keys=True):
            same = False
            print("    اختلاف في:", k)
    check("الترقيم نفسه في الهاتف وفي تجهيز ملف التطبيق (%d حالات)" % len(CASES), same and bool(o))
    check("التشغيل مرة ثانية على الهاتف لا يغيّر شيئاً", o and not any(o["again"].values()))
    check("لكل خانة كود تشغيل مختلف", o and len(set(o["codes"])) == 5)
    cl = (o or {}).get("clean") or []
    check("الاسم يُنظَّف من المسافات الزائدة", cl[:1] == ["محمد أحمد"])
    check("الاسم القصير أو الأرقام وحدها مرفوضة", cl[1:2] == [""] and cl[3:4] == [""])
    check("الرموز التي تفسد التقرير تُحذف", cl[2:3] == ["bسامي/b"])
    check("الاسم لا يزيد على 40 حرفاً", len(cl[4]) == 40 if len(cl) > 4 else False)
    check("التقرير يكتب «الاسم (مفتش 3)»", o and o["sig"] == "محمد علي (مفتش 3)" and o["sigNo"] == "مفتش 4")
    check("قوائم المشرف تكتب «مفتش 2 · سعيد»", o and o["disp"] == "مفتش 2 · سعيد")
    check("التحقق من اكتمال الخانات", o and o["ok"] == [True, False])
    check("رسالة التكليف لا تحمل أي كود", o and "رقم 3" in o["msg"] and not any(c.isdigit() and len(c) == 6 for c in o["msg"].split()))

print()
print(f"النتيجة: {passed} ناجح، {failed} فاشل")
sys.exit(1 if failed else 0)
