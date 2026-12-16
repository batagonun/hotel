# -*- coding: utf-8 -*-
"""تجهيز ملف التطبيق للمفتشين (الإصدار 1.9): يُشغَّل قبل بناء APK.

يكتب app/bundle.js من إعدادات الخادم الحالية، فيحمل ملف التطبيق نفسه كل ما يحتاجه
هاتف المفتش دون أي اتصال بكمبيوتر الإدارة:
- قوائم التحقق والمنشآت والأماكن والمستخدمين (دون الرمز السري للمشرف).
- إعدادات كود التشغيل ومفتاحه، ليتحقق الهاتف من الكود دون إنترنت.
- المفتاح العام للنقل فقط، فيشفّر الهاتف ملف الزيارة ولا يستطيع فك أي ملف.

التشغيل:  python prepare_apk.py   ثم ابنِ التطبيق كالمعتاد.
عند تعديل القوائم أو الأماكن يُعاد التجهيز والبناء وإرسال التطبيق.
الإصدار 2.0: المفتشون خمس خانات ثابتة داخل الملف، فتكليف شخص آخر بخانة لا يحتاج ملفاً جديداً.
لا يُرفع bundle.js إلى GitHub ولا يُرسل منفصلاً، فهو جزء من ملف التطبيق فقط.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def build(srv, out_path):
    import receive
    doc = srv.config_doc()
    cfg = doc.get("config") or {}
    tr = cfg.get("transfer") or {}
    if not tr.get("codeKey"):
        raise SystemExit("لم يُفعَّل «النقل المشفّر وكود التشغيل» بعد. فعّله من إعدادات المشرف ثم أعد التشغيل.")
    import slots
    keys = receive.load_keys(srv, create=True)
    users = []
    for u in cfg.get("users") or []:
        u = dict(u)
        if u.get("role") == "supervisor":
            u["pin"] = ""  # رمز المشرف لا يُحمل في ملف يُرسل للمفتشين
        users.append(u)
    bundle = {
        "rev": int(doc.get("rev") or 0),
        "builtAt": int(time.time() * 1000),
        "config": {k: cfg[k] for k in ("lists", "places", "facilities", "facDeleted", "facility", "heroImg", "transfer")
                   if k in cfg},
        "transferPub": receive.public(keys),
    }
    slots.ensure_slots(users)  # الإصدار 2.0: الخانات الخمس دائماً في ملف التطبيق
    bundle["config"]["users"] = users
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("/* يُنشأ آلياً بـ server/prepare_apk.py: لا تعدّله ولا ترفعه إلى GitHub */\n")
        f.write("window.INSPECT_BUNDLE = " + json.dumps(bundle, ensure_ascii=False) + ";\n")
    return bundle


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    import server as srv
    out = os.path.join(srv.APP_DIR, "bundle.js")
    b = build(srv, out)
    c = b["config"]
    ins = [u["name"] + (" · " + u["assignee"] if u.get("assignee") else "") for u in c["users"] if u.get("role") != "supervisor"]
    print("تم:", out)
    print(f"إصدار الإعدادات {b['rev']} · قوائم {len(c.get('lists') or [])} · أماكن {len(c.get('places') or [])} · مفتشون {len(ins)}")
    print("المفتشون:", "، ".join(ins))
    print("رقم مفتاح النقل:", b["transferPub"]["kid"])


if __name__ == "__main__":
    main()
