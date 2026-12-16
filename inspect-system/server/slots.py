# -*- coding: utf-8 -*-
"""الإصدار 2.0: خمسة مفتشين مرقّمين (نسخة بايثون من app/inspectors.js).

يضمن ملف التطبيق أن يحمل الخانات الخمس دائماً بأرقام تعريف ثابتة، فيعمل كود أي خانة
دون ملف تطبيق جديد عند تكليف شخص آخر. النتيجة مطابقة لما يفعله البرنامج على الهاتف
(يتحقق منها test_inspectors.py بتشغيل الملفين على المدخلات نفسها).
"""
import re

COUNT = 5
_AR = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_FA = {ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}
LABEL_RE = re.compile(r"^مفتش\s*(\d+)$")


def label(n):
    return "مفتش %d" % n


def _digits(s):
    return str(s or "").translate(_AR).translate(_FA)


def _is_slot_label(name):
    return bool(LABEL_RE.match(_digits(str(name or "").strip())))


def _valid_slot(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer() and 1 <= v <= COUNT


def ensure_slots(users):
    """يعدّل القائمة في مكانها ويعيد True إن غيّر شيئاً."""
    changed = False
    used = set()
    for u in users:
        if u.get("role") == "supervisor":
            if "slot" in u:
                del u["slot"]
                changed = True
            continue
        n = u.get("slot")
        if _valid_slot(n) and int(n) not in used:
            used.add(int(n))
            u["slot"] = int(n)
        elif "slot" in u:
            del u["slot"]
            changed = True
    for u in users:
        if u.get("role") == "supervisor" or u.get("slot"):
            continue
        m = LABEL_RE.match(_digits(str(u.get("name") or "").strip()))
        n = int(m.group(1)) if m else 0
        if not (1 <= n <= COUNT) or n in used:
            n = next((k for k in range(1, COUNT + 1) if k not in used), 0)
        if not n:
            continue
        u["slot"] = n
        used.add(n)
        changed = True
    for n in range(1, COUNT + 1):
        if n in used:
            continue
        uid = "I%d" % n
        while any(x.get("id") == uid for x in users):
            uid += "x"
        users.append({"id": uid, "name": label(n), "role": "inspector", "pin": "", "slot": n})
        used.add(n)
        changed = True
    for u in users:
        n = u.get("slot")
        if not n or u.get("name") == label(n):
            continue
        if not u.get("assignee") and u.get("name") and not _is_slot_label(u.get("name")):
            u["assignee"] = str(u["name"]).strip()
        u["name"] = label(n)
        changed = True
    return changed
