"""منطق التشغيل: ينشر المستحق مرة واحدة فقط، ويتأكد، ويبلّغ عند المشكلة فقط.

يحلّ محل ثلاث مهام في جلسة Claude: نشر الريل (9:58 و11:58)، ونشر الستوري (18:52)،
والمتابعة والتعويض (10:15 و11:15 و19:15). كل تشغيل يعمل الثلاثة معًا لأنه
"idempotent": لو المنشور نزل قبل كده لا يعيد نشره.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .queue import CAIRO, Post, load_queue, plan_run, tomorrow_has_reel
from .transports import AuthError, PublishError, Transport

ALLOWED_MEDIA_PREFIXES = ("https://raw.githubusercontent.com/batagonun/hotel/",)

# الستوري بلا كابشن، فمنع تكرارها يعتمد على المنصة نفسها: أي ستوري ظاهرة على الحساب
# نُشرت خلال هذه الساعات قبل موعد الستوري (أو بعده) تُعتبر هي ستوري اليوم.
# السبب: يوم 16 ديسمبر نزّل الوكيل القديم ستوري البطاطا ولم يحدّث ملف الطابور،
# فكان البرنامج سيعيد نشرها لو كان يعتمد على الطابور وحده.
STORY_WINDOW_HOURS = float(os.environ.get("STORY_WINDOW_HOURS", "6"))


@dataclass
class Report:
    published: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    auth_problem: bool = False

    @property
    def ok(self) -> bool:
        return not self.problems


class Ledger:
    """سجل ما نُشر (المصدر الأول لمنع التكرار، خصوصًا الستوري لأنها بلا كابشن)."""

    def __init__(self, path: Path):
        self.path = path
        self.data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def get(self, post_id: str, platform: str):
        return self.data.get(post_id, {}).get(platform)

    def set(self, post_id: str, platform: str, value: dict):
        self.data.setdefault(post_id, {})[platform] = value

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")


def _stamp(now: datetime) -> str:
    return now.astimezone(CAIRO).strftime("%Y-%m-%dT%H:%M%z")


def _already_on(first_line: str, texts: list[str]) -> bool:
    return bool(first_line) and any(first_line in (t or "") for t in texts)


class StoryCheck:
    """قراءة الستوري الظاهرة مرة واحدة في كل تشغيل."""

    def __init__(self, transport: Transport):
        self.t = transport
        self._times: list[datetime] | None = None
        self.error: str | None = None

    def live_for(self, post: Post) -> bool | None:
        """True لو فيه ستوري ظاهرة تخص موعد هذا المنشور، None لو تعذّرت القراءة."""
        if self._times is None and self.error is None:
            try:
                self._times = self.t.live_ig_story_times()
            except PublishError as e:
                self.error = str(e)[:200]
        if self._times is None:
            return None
        start = post.due_at - timedelta(hours=STORY_WINDOW_HOURS)
        return any(ts >= start for ts in self._times)


def _mark_published(post: Post, ig: dict | None, now: datetime, dry: bool):
    if dry:
        return
    post.data["status"] = "published"
    post.data["published_at"] = _stamp(now)
    post.data["published_by"] = "autopublisher"
    if ig and ig.get("permalink"):
        post.data["permalink"] = ig["permalink"]
    post.path.write_text(json.dumps(post.data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def run(queue_root: Path, transport: Transport, *, now: datetime | None = None,
        ledger_path: Path | None = None, formats: set[str] | None = None,
        dry_run: bool = False, grace_hours: float = 6.0, check_tomorrow: bool | None = None,
        active_from: datetime | None = None, reel_min_delay: float = 0.0,
        reel_active_from: datetime | None = None) -> Report:
    now = now or datetime.now(CAIRO)
    formats = formats or {"REEL", "STORY"}
    ledger = Ledger(ledger_path or queue_root / "state" / "autopublish-ledger.json")
    rep = Report()
    stories = StoryCheck(transport)
    posts = load_queue(queue_root)
    plan = plan_run(posts, now, grace_hours=grace_hours, active_from=active_from)

    # بداية مستقلة للريلز: ما قبلها يفضل مع الوكيل القديم حتى لو الريلز مفعّلة في FORMATS،
    # فيبقى التفعيل خطوة واحدة مسبقة من غير ما يعتمد على تغيير في ساعة بعينها.
    if reel_active_from:
        def _reel_ok(p): return p.fmt != "REEL" or p.due_at >= reel_active_from
        plan.due = [p for p in plan.due if _reel_ok(p)]
        plan.too_late = [p for p in plan.too_late if _reel_ok(p)]
        plan.invalid = [(p, e) for p, e in plan.invalid if _reel_ok(p)]

    # البرنامج مسؤول فقط عن الصيغ المفعّلة في المرحلة الحالية؛ الباقي ما زال مع الوكيل القديم
    plan.invalid = [(p, e) for p, e in plan.invalid if p.fmt in formats]
    plan.too_late = [p for p in plan.too_late if p.fmt in formats]
    for post, errs in plan.invalid:
        rep.problems.append(f"ملف {post.path.name} معتمد لكنه ناقص: {'، '.join(errs)}")
    late_captions = None
    for post in plan.too_late:
        if ledger.get(post.post_id, "ig"):
            continue
        if post.fmt == "REEL":
            # ممكن يكون اتنشر بطريقة تانية (الوكيل القديم أو يدويًا): نتأكد من المنصة قبل التنبيه
            if late_captions is None:
                try:
                    late_captions = transport.recent_ig_captions(10)
                except PublishError:
                    late_captions = []
            if _already_on(post.first_line, late_captions):
                rep.notes.append(f"{post.post_id}: منشور بالفعل على إنستجرام (خارج البرنامج)")
                continue
        if post.fmt == "STORY" and stories.live_for(post):
            rep.notes.append(f"{post.post_id}: فيه ستوري ظاهرة على الحساب في ميعادها (نُشرت خارج البرنامج)")
            continue
        rep.problems.append(f"«{post.post_id}» فات ميعاده بأكثر من {grace_hours:g} ساعات ولم يُنشر؛ محتاج قرار المالك")

    for post in plan.due:
        if post.fmt not in formats:
            rep.skipped.append(f"{post.post_id}: صيغة {post.fmt} غير مفعلة في هذه المرحلة")
            continue
        # مرحلة «المتابعة والتعويض»: البرنامج لا يلمس الريل إلا بعد مرور مهلة من موعده،
        # فيبقى الوكيل القديم هو الناشر الأساسي، والبرنامج يعوّض لو الريل ما نزلش.
        if post.fmt == "REEL" and now < post.due_at + timedelta(minutes=reel_min_delay):
            rep.skipped.append(f"{post.post_id}: في انتظار مهلة التعويض ({reel_min_delay:g} دقيقة)")
            continue
        if not post.data["media_url"].startswith(ALLOWED_MEDIA_PREFIXES) or (
                post.data.get("cover_url") and not post.data["cover_url"].startswith(ALLOWED_MEDIA_PREFIXES)):
            rep.problems.append(f"{post.post_id}: رابط الوسائط خارج المستودع المعتمد، لم يُنشر")
            continue
        try:
            _publish_one(post, transport, ledger, rep, now, dry_run, stories)
        except AuthError as e:
            rep.auth_problem = True
            rep.problems.append(f"{post.post_id}: الربط محتاج تجديد من المالك ({e})")
            break  # لا فائدة من الباقي بنفس المفتاح
        finally:
            if not dry_run:
                ledger.save()

    # فحص المساء: هل يوجد ريل معتمد لبكرة؟ (بديل تنبيه 19:15 في المهمة القديمة)
    if check_tomorrow is None:
        check_tomorrow = now.astimezone(CAIRO).hour >= 19
    tomorrow_ours = (reel_active_from is None or
                     (now.astimezone(CAIRO) + timedelta(days=1)).date() >= reel_active_from.astimezone(CAIRO).date())
    if check_tomorrow and "REEL" in formats and tomorrow_ours and not tomorrow_has_reel(posts, now):
        rep.problems.append("مفيش ريل معتمد لبكرة")
    return rep


def _publish_one(post: Post, t: Transport, ledger: Ledger, rep: Report, now: datetime, dry: bool,
                 stories: StoryCheck | None = None):
    pid = post.post_id
    ig_res = ledger.get(pid, "ig")
    stories = stories or StoryCheck(t)

    # 1) إنستجرام
    if not ig_res:
        story_live = stories.live_for(post) if post.fmt == "STORY" else False
        if post.fmt == "REEL" and _already_on(post.first_line, t.recent_ig_captions(5)):
            ig_res = {"id": "found-existing", "note": "موجود قبل كده (نشر يدوي أو قديم)"}
            rep.notes.append(f"{pid}: موجود على إنستجرام بالفعل، لم يُعَد نشره")
        elif story_live:
            ig_res = {"id": "found-existing", "note": "ستوري ظاهرة على الحساب في ميعادها"}
            rep.notes.append(f"{pid}: فيه ستوري ظاهرة على الحساب في ميعادها، لم يُعَد نشرها")
        elif story_live is None:
            # لا ننشر ستوري ونحن لا نعرف هل نزلت أم لا: التشغيل التالي يعيد المحاولة
            msg = f"{pid}: تعذّر التأكد من الستوري المنشورة ({stories.error})، فلم تُنشر"
            (rep.notes if dry else rep.problems).append(msg)
            return
        elif dry:
            rep.published.append(f"[تجربة] كان سيُنشر {post.fmt} «{pid}» على إنستجرام")
            ig_res = None
        else:
            try:
                mt = "REELS" if post.fmt == "REEL" else "STORIES"
                ig_res = t.publish_ig(mt, post.data["media_url"], post.caption if mt == "REELS" else "",
                                      post.data.get("cover_url"))
                ig_res["at"] = _stamp(now)
                rep.published.append(f"{pid} على إنستجرام: {ig_res.get('permalink', '')}")
            except AuthError:
                raise
            except PublishError as e:
                rep.problems.append(f"فشل نشر «{pid}» على إنستجرام: {e}")
                ig_res = None
        if ig_res and not dry:
            ledger.set(pid, "ig", ig_res)

    # 2) فيسبوك (للريل فقط، ويتم حتى لو إنستجرام فشل، مثل البروتوكول الحالي)
    fb_ok = True
    if post.fmt == "REEL":
        fb_res = ledger.get(pid, "fb")
        if not fb_res:
            fb_ok = False
            if _already_on(post.first_line, t.recent_fb_texts(5)):
                fb_res = {"id": "found-existing"}
                rep.notes.append(f"{pid}: موجود على فيسبوك بالفعل")
            elif dry:
                rep.published.append(f"[تجربة] كان سيُنشر «{pid}» على فيسبوك")
            else:
                try:
                    fb_res = t.publish_fb_video(post.data["media_url"], post.caption)
                    fb_res["at"] = _stamp(now)
                    rep.published.append(f"{pid} على فيسبوك")
                    if post.data.get("cover_url"):
                        try:
                            time.sleep(int(os.environ.get("FB_THUMB_DELAY", "0")))
                            t.set_fb_thumbnail(fb_res["id"], post.data["cover_url"])
                        except PublishError as e:  # غير حرج: سطر في التقرير فقط
                            rep.notes.append(f"{pid}: غلاف فيسبوك لم يُضبط ({e})")
                except AuthError:
                    raise
                except PublishError as e:
                    rep.problems.append(f"فشل نشر «{pid}» على فيسبوك: {e}")
            if fb_res and not dry:
                ledger.set(pid, "fb", fb_res)
                fb_ok = True

    if ig_res and fb_ok:
        _mark_published(post, ig_res, now, dry)
