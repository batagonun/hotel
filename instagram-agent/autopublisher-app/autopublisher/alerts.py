"""التنبيه عند المشكلة فقط (نفس طلب المالك 5 نوفمبر: لا تقارير ولا إشعارات عند النجاح)."""
from __future__ import annotations

import os
import urllib.parse
import urllib.request

from .publisher import Report


def summary_markdown(rep: Report) -> str:
    lines = ["## نتيجة تشغيل الناشر الآلي", ""]
    for title, items in (("اتنشر", rep.published), ("مشاكل", rep.problems),
                         ("ملاحظات", rep.notes), ("متخطى", rep.skipped)):
        if items:
            lines.append(f"**{title}:**")
            lines += [f"- {x}" for x in items]
            lines.append("")
    if len(lines) == 2:
        lines.append("لا جديد.")
    return "\n".join(lines)


def notify(rep: Report, env=os.environ) -> None:
    """إشعار على الموبايل عبر ntfy (اختياري ومجاني) عند المشاكل فقط.

    حتى بدون ntfy: فشل التشغيل يرسل GitHub عنه بريدًا تلقائيًا لصاحب الجدولة.
    """
    if rep.ok:
        return
    topic = env.get("NTFY_TOPIC")
    if not topic:
        return
    body = "\n".join(rep.problems)[:3500].encode("utf-8")
    title = "تنبيه نشر إنستجرام" + (" (محتاج إعادة ربط)" if rep.auth_problem else "")
    # العنوان العربي يُرسل في الرابط لأن ترويسات HTTP لا تقبل غير الحروف اللاتينية
    q = urllib.parse.urlencode({"title": title, "priority": "high", "tags": "warning"})
    req = urllib.request.Request(f"https://ntfy.sh/{topic}?{q}", data=body, method="POST")
    try:
        urllib.request.urlopen(req, timeout=20)
    except Exception:
        pass  # التنبيه نفسه لا يجب أن يُسقط التشغيل؛ بريد GitHub يغطي
