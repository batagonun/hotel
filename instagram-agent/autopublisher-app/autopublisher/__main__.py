"""نقطة التشغيل: python -m autopublisher --queue <مجلد posts>"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from .alerts import notify, summary_markdown
from .publisher import run
from .queue import CAIRO
from .transports import make_transport


TRIGGERS = {"external": "خارجي (cron-job.org)", "schedule": "مواعيد GitHub الاحتياطية",
            "manual": "تشغيل يدوي"}


def trigger_line(now: datetime) -> str:
    """سطر يوضح مين شغّل البرنامج وإمتى، علشان مقارنة الظل تعرف أي مُشغّل اشتغل فعلًا."""
    kind = os.environ.get("TRIGGER", "manual")
    return f"المُشغّل: {TRIGGERS.get(kind, kind)}، الوقت {now.astimezone(CAIRO):%Y-%m-%d %H:%M} بتوقيت القاهرة"


def check(t) -> int:
    """اختبار الاتصال: قراءة فقط. يطبع أعدادًا لا محتوى، لأن سجل التشغيل قد يكون عامًا."""
    lines = [f"## اختبار اتصال للقراءة فقط (الطريق: {t.name})", ""]
    ok = True
    for label, fn in (("إنستجرام", t.recent_ig_captions), ("فيسبوك", t.recent_fb_texts)):
        try:
            items = fn(5)
            lines.append(f"- {label}: نجح، وقُرئ {len(items)} من آخر المنشورات")
        except Exception as e:  # نريد سبب الفشل كاملًا في التقرير
            ok = False
            lines.append(f"- {label}: فشل ({str(e)[:200]})")
    md = "\n".join(lines)
    print(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(md + "\n")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ناشر إنستجرام وفيسبوك الآلي")
    ap.add_argument("--queue", required=True, help="مجلد instagram-agent/posts")
    ap.add_argument("--ledger", help="مسار سجل النشر (افتراضيًا داخل الطابور)")
    ap.add_argument("--dry-run", action="store_true", help="يعرض ما كان سيحدث بدون نشر")
    ap.add_argument("--now", help="وقت تجريبي بتوقيت القاهرة مثل 2026-12-15T10:05")
    ap.add_argument("--formats", default=os.environ.get("FORMATS", "REEL,STORY"))
    ap.add_argument("--grace-hours", type=float, default=float(os.environ.get("GRACE_HOURS", "6")))
    ap.add_argument("--active-from", default=os.environ.get("ACTIVE_FROM"),
                    help="تاريخ بدء مسؤولية البرنامج (بتوقيت القاهرة)؛ ما قبله يُتجاهل")
    ap.add_argument("--reel-min-delay", type=float, default=float(os.environ.get("REEL_MIN_DELAY_MINUTES", "0")),
                    help="مرحلة التعويض: لا يُنشر الريل إلا بعد هذه الدقائق من موعده")
    ap.add_argument("--reel-active-from", default=os.environ.get("REEL_ACTIVE_FROM"),
                    help="أول يوم ينشر فيه البرنامج الريلز (بتوقيت القاهرة)؛ ريلز ما قبله تفضل مع الوكيل")
    ap.add_argument("--check", action="store_true",
                    help="اختبار اتصال للقراءة فقط: يقرأ آخر المنشورات ولا ينشر شيئًا")
    a = ap.parse_args(argv)
    if a.check:
        return check(make_transport())

    dry = a.dry_run or os.environ.get("DRY_RUN", "false").lower() == "true"
    enabled = os.environ.get("AUTOPUBLISH_ENABLED", "true").lower() == "true"
    if not enabled and not dry:
        print("الناشر متوقف بمفتاح AUTOPUBLISH_ENABLED؛ لا شيء يُنشر.")
        return 0

    formats = {f.strip().upper() for f in a.formats.split(",") if f.strip()}
    if dry:
        formats = {"REEL", "STORY"}  # مرحلة الظل: نعرض قرار البرنامج لكل الصيغ

    now = datetime.fromisoformat(a.now).replace(tzinfo=CAIRO) if a.now else datetime.now(CAIRO)
    rep = run(Path(a.queue), make_transport(), now=now,
              ledger_path=Path(a.ledger) if a.ledger else None,
              formats=formats, dry_run=dry,
              grace_hours=a.grace_hours, reel_min_delay=a.reel_min_delay,
              reel_active_from=datetime.fromisoformat(a.reel_active_from).replace(tzinfo=CAIRO) if a.reel_active_from else None,
              active_from=datetime.fromisoformat(a.active_from).replace(tzinfo=CAIRO) if a.active_from else None)
    md = summary_markdown(rep) + "\n\n" + trigger_line(now)
    print(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(md + "\n")
    if dry:
        return 0  # مرحلة الظل: تقرير فقط، بلا تنبيهات ولا بريد فشل
    notify(rep)
    return 0 if rep.ok else 1  # الفشل يجعل GitHub يرسل بريد تنبيه


if __name__ == "__main__":
    sys.exit(main())
