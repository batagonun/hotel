"""قراءة طابور المنشورات المعتمدة وتحديد المستحق منها.

نفس ملفات JSON التي تكتبها دفعة Claude الأسبوعية اليوم، بدون أي تغيير في شكلها:
  posts/<YYYY-MM-DD>-<name>.json          ريل الصبح
  posts/noon/<YYYY-MM-DD>-<name>.json     ريل الظهر
  posts/stories/<YYYY-MM-DD>-<name>.json  الستوري
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")
IGNORED_SUFFIXES = ("-overlays.json", "-reel.json")


@dataclass
class Post:
    path: Path
    data: dict
    slot: str  # morning | noon | story

    @property
    def post_id(self) -> str:
        return self.data.get("post") or self.path.stem

    @property
    def fmt(self) -> str:
        return (self.data.get("format") or ("STORY" if self.slot == "story" else "REEL")).upper()

    @property
    def due_at(self) -> datetime:
        # التاريخ في الملف بتوقيت القاهرة بدون إزاحة، مثل 2026-12-14T12:00
        return datetime.fromisoformat(self.data["date"]).replace(tzinfo=CAIRO)

    @property
    def status(self) -> str:
        return self.data.get("status", "")

    @property
    def caption(self) -> str:
        return self.data.get("caption", "")

    @property
    def first_line(self) -> str:
        return self.caption.strip().splitlines()[0].strip() if self.caption.strip() else ""

    def validate(self) -> list[str]:
        """أخطاء تمنع النشر. لا ينشر البرنامج أي ملف ناقص."""
        errs = []
        d = self.data
        if self.fmt not in ("REEL", "STORY"):
            errs.append(f"format غير مدعوم: {self.fmt}")
        if not d.get("media_url", "").startswith("https://"):
            errs.append("media_url ناقص أو ليس https")
        if self.fmt == "REEL" and not self.caption.strip():
            errs.append("الريل بدون كابشن")
        if not d.get("approved"):
            errs.append("لا يوجد تاريخ اعتماد approved")
        try:
            self.due_at
        except (KeyError, ValueError):
            errs.append("date ناقص أو بصيغة خاطئة")
        return errs


def load_queue(root: Path) -> list[Post]:
    posts: list[Post] = []
    for sub, slot in (("", "morning"), ("noon", "noon"), ("stories", "story")):
        folder = root / sub if sub else root
        if not folder.is_dir():
            continue
        for p in sorted(folder.glob("*.json")):
            if p.name.endswith(IGNORED_SUFFIXES):
                continue
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and "date" in data:
                posts.append(Post(p, data, slot))
    return posts


@dataclass
class Plan:
    due: list[Post] = field(default_factory=list)
    too_late: list[Post] = field(default_factory=list)
    invalid: list[tuple[Post, list[str]]] = field(default_factory=list)


def plan_run(posts: list[Post], now: datetime, grace_hours: float = 6.0,
             early_minutes: float = 3.0, active_from: datetime | None = None,
             lookback_hours: float = 48.0) -> Plan:
    """المستحق = scheduled وموعده جه (أو باقي عليه أقل من early_minutes) ولم يتجاوز نافذة السماح.

    ما فات عليه أكثر من grace_hours لا يُنشر تلقائيًا (يُبلَّغ عنه بدل النشر في وقت غريب).
    """
    plan = Plan()
    for post in posts:
        if post.status != "scheduled":
            continue
        try:
            due = post.due_at
        except (KeyError, ValueError):
            due = None
        # ملفات قديمة لم تُحدَّث حالتها يدويًا: خارج مسؤولية البرنامج تمامًا
        if due and active_from and due < active_from:
            continue
        if due and now - due > timedelta(hours=lookback_hours):
            continue
        errs = post.validate()
        if errs:
            plan.invalid.append((post, errs))
            continue
        delta = now - post.due_at
        if delta < -timedelta(minutes=early_minutes):
            continue  # لسه بدري
        if delta > timedelta(hours=grace_hours):
            plan.too_late.append(post)
            continue
        plan.due.append(post)
    plan.due.sort(key=lambda p: p.due_at)
    return plan


def tomorrow_has_reel(posts: list[Post], now: datetime) -> bool:
    tomorrow = (now.astimezone(CAIRO) + timedelta(days=1)).date()
    return any(p.fmt == "REEL" and p.status in ("scheduled", "published")
               and p.due_at.date() == tomorrow for p in posts)
