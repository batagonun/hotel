"""اختبارات الناشر الآلي بمحاكاة كاملة (لا تتصل بأي حساب حقيقي).
تشغيل: python3 -m unittest discover -s tests -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from autopublisher.publisher import run  # noqa: E402
from autopublisher.queue import CAIRO, load_queue, plan_run  # noqa: E402
from autopublisher.transports import MockTransport  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "posts"


def cairo(s):
    return datetime.fromisoformat(s).replace(tzinfo=CAIRO)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.q = self.tmp / "posts"
        shutil.copytree(FIX, self.q)
        # نوحّد حالة كل الملفات إلى scheduled للاختبار
        for p in self.q.rglob("*.json"):
            d = json.loads(p.read_text(encoding="utf-8"))
            d["status"] = "scheduled"
            p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def status(self, name):
        p = next(self.q.rglob(name))
        return json.loads(p.read_text(encoding="utf-8"))["status"]


class TestTiming(Base):
    def test_not_due_before_time(self):
        plan = plan_run(load_queue(self.q), cairo("2026-12-14T11:50"))
        self.assertNotIn("2026-12-14-sinnimar", [p.post_id for p in plan.due])

    def test_due_two_minutes_early(self):
        plan = plan_run(load_queue(self.q), cairo("2026-12-14T11:58"))
        self.assertIn("2026-12-14-sinnimar", [p.post_id for p in plan.due])

    def test_too_late_after_grace(self):
        plan = plan_run(load_queue(self.q), cairo("2026-12-14T19:30"), grace_hours=6)
        self.assertIn("2026-12-14-sinnimar", [p.post_id for p in plan.too_late])

    def test_egypt_summer_time(self):
        # مصر تطبق التوقيت الصيفي: نفس الساعة المحلية = إزاحة +3 صيفًا و+2 شتاءً
        self.assertEqual(cairo("2027-07-01T10:00").utcoffset().total_seconds(), 3 * 3600)
        self.assertEqual(cairo("2026-12-15T10:00").utcoffset().total_seconds(), 2 * 3600)


class TestLate(Base):
    def test_late_reel_already_published_elsewhere_is_not_alarm(self):
        cap = json.loads((self.q / "noon" / "2026-12-14-sinnimar.json").read_text(encoding="utf-8"))["caption"]
        rep = run(self.q, MockTransport(ig_captions=[cap]), now=cairo("2026-12-14T19:30"), check_tomorrow=False)
        self.assertFalse(any("sinnimar" in x for x in rep.problems))


class TestHygiene(Base):
    def test_old_unpublished_files_ignored_after_lookback(self):
        plan = plan_run(load_queue(self.q), cairo("2026-12-20T10:00"))
        self.assertEqual(plan.too_late, [])
        self.assertEqual(plan.due, [])

    def test_active_from_excludes_older_posts(self):
        plan = plan_run(load_queue(self.q), cairo("2026-12-14T12:01"), active_from=cairo("2026-12-15T00:00"))
        self.assertEqual(plan.due, [])


class TestPublishing(Base):
    def test_reel_published_on_both_and_marked(self):
        t = MockTransport()
        rep = run(self.q, t, now=cairo("2026-12-14T12:01"), check_tomorrow=False)
        self.assertTrue(rep.ok, rep.problems)
        self.assertEqual([c[0] for c in t.calls if c[0] != "thumb"], ["ig", "fb"])
        self.assertEqual(self.status("2026-12-14-sinnimar.json"), "published")

    def test_second_run_does_not_republish(self):
        t = MockTransport()
        run(self.q, t, now=cairo("2026-12-14T12:01"), check_tomorrow=False)
        n = len(t.calls)
        run(self.q, t, now=cairo("2026-12-14T12:20"), check_tomorrow=False)
        self.assertEqual(len(t.calls), n)

    def test_existing_caption_not_reposted(self):
        cap = json.loads((self.q / "noon" / "2026-12-14-sinnimar.json").read_text(encoding="utf-8"))["caption"]
        t = MockTransport(ig_captions=[cap], fb_texts=[cap])
        rep = run(self.q, t, now=cairo("2026-12-14T12:01"), check_tomorrow=False)
        self.assertEqual(t.calls, [])
        self.assertTrue(rep.notes)

    def test_instagram_fails_facebook_still_posts_then_retry(self):
        t = MockTransport(fail={"ig"})
        rep = run(self.q, t, now=cairo("2026-12-14T12:01"), check_tomorrow=False)
        self.assertFalse(rep.ok)
        self.assertIn(("fb", json.loads((self.q / "noon" / "2026-12-14-sinnimar.json")
                       .read_text(encoding="utf-8"))["media_url"]), t.calls)
        self.assertEqual(self.status("2026-12-14-sinnimar.json"), "scheduled")
        t.fail.clear()
        rep2 = run(self.q, t, now=cairo("2026-12-14T12:20"), check_tomorrow=False)
        self.assertTrue(rep2.ok, rep2.problems)
        self.assertEqual(sum(1 for c in t.calls if c[0] == "fb"), 1)  # فيسبوك لم يتكرر
        self.assertEqual(self.status("2026-12-14-sinnimar.json"), "published")

    def test_auth_error_flags_reconnect(self):
        rep = run(self.q, MockTransport(fail={"auth"}), now=cairo("2026-12-14T12:01"), check_tomorrow=False)
        self.assertTrue(rep.auth_problem)

    def test_story_only_phase_skips_reels(self):
        t = MockTransport()
        rep = run(self.q, t, now=cairo("2026-12-15T19:00"), formats={"STORY"}, check_tomorrow=False)
        self.assertEqual([c[1] for c in t.calls], ["STORIES"])
        self.assertTrue(rep.ok)

    def test_followup_phase_waits_for_old_agent(self):
        t = MockTransport()
        run(self.q, t, now=cairo("2026-12-14T12:01"), reel_min_delay=15, check_tomorrow=False)
        self.assertEqual(t.calls, [])  # الوكيل القديم ما زال صاحب النشر في الموعد

    def test_followup_phase_no_duplicate_when_agent_published(self):
        cap = json.loads((self.q / "noon" / "2026-12-14-sinnimar.json").read_text(encoding="utf-8"))["caption"]
        t = MockTransport(ig_captions=[cap], fb_texts=[cap])
        run(self.q, t, now=cairo("2026-12-14T12:20"), reel_min_delay=15, check_tomorrow=False)
        self.assertEqual(t.calls, [])

    def test_followup_phase_compensates_missed_reel(self):
        t = MockTransport()
        run(self.q, t, now=cairo("2026-12-14T12:20"), reel_min_delay=15, check_tomorrow=False)
        self.assertEqual([c[0] for c in t.calls if c[0] != "thumb"], ["ig", "fb"])

    def test_story_published_once(self):
        t = MockTransport()
        run(self.q, t, now=cairo("2026-12-15T18:58"), check_tomorrow=False)
        run(self.q, t, now=cairo("2026-12-15T19:20"), check_tomorrow=False)
        self.assertEqual(sum(1 for c in t.calls if c[1] == "STORIES"), 1)

    def test_foreign_media_url_blocked(self):
        p = self.q / "noon" / "2026-12-14-sinnimar.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["media_url"] = "https://evil.example.com/x.mp4"
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        t = MockTransport()
        rep = run(self.q, t, now=cairo("2026-12-14T12:01"), check_tomorrow=False)
        self.assertEqual(t.calls, [])
        self.assertFalse(rep.ok)

    def test_incomplete_file_reported_not_published(self):
        p = self.q / "noon" / "2026-12-14-sinnimar.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d.pop("media_url")
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        t = MockTransport()
        rep = run(self.q, t, now=cairo("2026-12-14T12:01"), check_tomorrow=False)
        self.assertEqual(t.calls, [])
        self.assertTrue(any("ناقص" in x for x in rep.problems))

    def test_dry_run_changes_nothing(self):
        before = {p: p.read_bytes() for p in self.q.rglob("*.json")}
        t = MockTransport()
        rep = run(self.q, t, now=cairo("2026-12-14T12:01"), dry_run=True, check_tomorrow=False)
        self.assertEqual(t.calls, [])
        self.assertTrue(any("تجربة" in x for x in rep.published))
        self.assertEqual(before, {p: p.read_bytes() for p in self.q.rglob("*.json")})
        self.assertFalse((self.q / "state").exists())

    def test_evening_alert_when_no_reel_tomorrow(self):
        rep = run(self.q, MockTransport(), now=cairo("2026-12-20T19:20"))
        self.assertIn("مفيش ريل معتمد لبكرة", rep.problems)

    def test_no_evening_alert_when_reel_exists(self):
        rep = run(self.q, MockTransport(), now=cairo("2026-12-15T19:20"), dry_run=True)
        self.assertNotIn("مفيش ريل معتمد لبكرة", rep.problems)


class TestCli(Base):
    def test_cli_dry_run_mock(self):
        env = dict(os.environ, TRANSPORT="mock", AUTOPUBLISH_ENABLED="true")
        r = subprocess.run([sys.executable, "-m", "autopublisher", "--queue", str(self.q),
                            "--dry-run", "--now", "2026-12-14T12:01"],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("تجربة", r.stdout)

    def test_check_mode_reads_only(self):
        env = dict(os.environ, TRANSPORT="mock")
        r = subprocess.run([sys.executable, "-m", "autopublisher", "--queue", str(self.q), "--check"],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("قراءة فقط", r.stdout)

    def test_composio_discovery_by_alias(self):
        from autopublisher import transports
        accs = [{"id": "ca_ig_old", "toolkit": "instagram", "alias": "old", "status": "ACTIVE"},
                {"id": "ca_ig", "toolkit": "instagram", "alias": "batagonun", "status": "ACTIVE"},
                {"id": "ca_fb", "toolkit": "facebook", "alias": "batagonun-page", "status": "ACTIVE"}]
        orig = transports.ComposioTransport.list_accounts
        transports.ComposioTransport.list_accounts = lambda self: accs
        try:
            t = transports.ComposioTransport({"COMPOSIO_API_KEY": "x"})
        finally:
            transports.ComposioTransport.list_accounts = orig
        self.assertEqual((t.ig_acc, t.fb_acc), ("ca_ig", "ca_fb"))

    def test_connect_transport_parses_multi_execute_reply(self):
        import json as _j
        from autopublisher import transports
        reply = {"successful": True, "data": {"results": [{"response": {"successful": True, "data": {
            "data": [{"id": "1", "caption": "«جزاء سنمّار»... سطر"}], "paging": {}}}}]}}
        t = transports.ConnectTransport({"COMPOSIO_CONSUMER_KEY": "x"})
        t._session = "s"
        t._rpc = lambda m, p: {"content": [{"type": "text", "text": _j.dumps(reply, ensure_ascii=False)}]}
        self.assertEqual(t.recent_ig_captions(5), ["«جزاء سنمّار»... سطر"])

    def test_connect_transport_reports_tool_failure(self):
        import json as _j
        from autopublisher import transports
        reply = {"successful": True, "data": {"results": [{"response": {"successful": False, "error": "boom"}}]}}
        t = transports.ConnectTransport({"COMPOSIO_CONSUMER_KEY": "x"})
        t._session = "s"
        t._rpc = lambda m, p: {"content": [{"type": "text", "text": _j.dumps(reply)}]}
        with self.assertRaises(transports.PublishError):
            t.recent_fb_texts(5)

    def test_shadow_runs_without_enable_flag_and_never_fails(self):
        env = dict(os.environ, TRANSPORT="mock", AUTOPUBLISH_ENABLED="false", DRY_RUN="true", FORMATS="STORY")
        r = subprocess.run([sys.executable, "-m", "autopublisher", "--queue", str(self.q),
                            "--now", "2026-12-20T19:20"], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("مفيش ريل معتمد لبكرة", r.stdout)  # يظهر في التقرير بدون فشل

    def test_shadow_shows_reels_even_if_formats_is_story(self):
        env = dict(os.environ, TRANSPORT="mock", AUTOPUBLISH_ENABLED="false", DRY_RUN="true", FORMATS="STORY")
        r = subprocess.run([sys.executable, "-m", "autopublisher", "--queue", str(self.q),
                            "--now", "2026-12-14T12:01"], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertIn("REEL «2026-12-14-sinnimar»", r.stdout)

    def test_kill_switch(self):
        env = dict(os.environ, TRANSPORT="mock", AUTOPUBLISH_ENABLED="false")
        r = subprocess.run([sys.executable, "-m", "autopublisher", "--queue", str(self.q),
                            "--now", "2026-12-14T12:01"], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.status("2026-12-14-sinnimar.json"), "scheduled")


class TestStoryDuplicates(Base):
    """دروس مرحلة الظل 15 و16 ديسمبر: الطابور وحده لا يكفي لمعرفة هل نزلت الستوري."""

    def test_story_live_on_account_is_not_reposted(self):
        # الوكيل القديم نزّل الستوري 6:53 مساءً ولم يحدّث الطابور (حالة ستوري البطاطا)
        t = MockTransport(story_times=[cairo("2026-12-15T18:53")])
        rep = run(self.q, t, now=cairo("2026-12-15T20:34"), check_tomorrow=False, formats={"STORY"})
        self.assertFalse(any(c[1] == "STORIES" for c in t.calls))
        self.assertTrue(any("ستوري ظاهرة" in x for x in rep.notes))
        self.assertTrue(rep.ok)

    def test_shadow_reports_story_as_already_live(self):
        t = MockTransport(story_times=[cairo("2026-12-15T18:53")])
        rep = run(self.q, t, now=cairo("2026-12-15T20:34"), dry_run=True, check_tomorrow=False, formats={"STORY"})
        self.assertFalse(any("STORY" in x for x in rep.published))
        self.assertTrue(any("ستوري ظاهرة" in x for x in rep.notes))

    def test_yesterdays_story_does_not_block_today(self):
        t = MockTransport(story_times=[cairo("2026-12-14T18:53")])
        run(self.q, t, now=cairo("2026-12-15T18:58"), check_tomorrow=False, formats={"STORY"})
        self.assertEqual(sum(1 for c in t.calls if c[1] == "STORIES"), 1)

    def test_late_story_live_on_account_is_not_alarm(self):
        # حالة ستوري زهير: التنبيه كان خاطئًا لأن الوكيل سجّلها منشورة صباح اليوم التالي
        t = MockTransport(story_times=[cairo("2026-12-15T18:52")])
        rep = run(self.q, t, now=cairo("2026-12-16T05:22"), check_tomorrow=False, formats={"STORY"})
        self.assertTrue(rep.ok, rep.problems)
        self.assertEqual(t.calls, [])

    def test_late_story_missing_is_still_alarm(self):
        rep = run(self.q, MockTransport(), now=cairo("2026-12-16T05:22"), check_tomorrow=False, formats={"STORY"})
        self.assertTrue(any("فات ميعاده" in x for x in rep.problems))

    def test_unreadable_stories_means_no_story_post(self):
        t = MockTransport(fail={"stories"})
        rep = run(self.q, t, now=cairo("2026-12-15T18:58"), check_tomorrow=False, formats={"STORY"})
        self.assertFalse(any(c[1] == "STORIES" for c in t.calls))
        self.assertTrue(any("تعذّر التأكد" in x for x in rep.problems))
        self.assertEqual(self.status("2026-12-15-zuhair.json"), "scheduled")


class TestTriggerLine(Base):
    def test_summary_names_the_trigger(self):
        env = dict(os.environ, TRANSPORT="mock", DRY_RUN="true", TRIGGER="external")
        r = subprocess.run([sys.executable, "-m", "autopublisher", "--queue", str(self.q),
                            "--now", "2026-12-14T12:01"], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("المُشغّل: خارجي", r.stdout)


class TestReelHandover(Base):
    """نقل الريلز من الوكيل للبرنامج ببداية محددة مسبقًا (REEL_ACTIVE_FROM)."""

    def test_reels_before_start_stay_with_agent(self):
        t = MockTransport()
        rep = run(self.q, t, now=cairo("2026-12-16T10:01"), check_tomorrow=False, formats={"REEL"},
                  reel_active_from=cairo("2026-12-17T00:00"))
        self.assertFalse(any(c[0] == "ig" for c in t.calls))
        self.assertTrue(rep.ok, rep.problems)

    def test_reels_from_start_are_published_once(self):
        t = MockTransport()
        run(self.q, t, now=cairo("2026-12-16T10:01"), check_tomorrow=False,
            reel_active_from=cairo("2026-12-16T00:00"))
        run(self.q, t, now=cairo("2026-12-16T10:20"), check_tomorrow=False,
            reel_active_from=cairo("2026-12-16T00:00"))
        self.assertEqual([c[0] for c in t.calls if c[0] != "thumb"], ["ig", "fb"])

    def test_no_tomorrow_alert_before_start(self):
        rep = run(self.q, MockTransport(), now=cairo("2026-12-20T19:20"),
                  reel_active_from=cairo("2026-12-30T00:00"))
        self.assertFalse(any("مفيش ريل" in x for x in rep.problems))

    def test_tomorrow_alert_from_start(self):
        rep = run(self.q, MockTransport(), now=cairo("2026-12-29T19:20"),
                  reel_active_from=cairo("2026-12-30T00:00"))
        self.assertTrue(any("مفيش ريل" in x for x in rep.problems))

    def test_foreign_cover_url_blocked(self):
        p = self.q / "2026-12-16-zuhair.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["cover_url"] = "https://evil.example.com/c.jpg"
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        t = MockTransport()
        rep = run(self.q, t, now=cairo("2026-12-16T10:01"), check_tomorrow=False)
        self.assertEqual([c for c in t.calls if c[0] == "ig"], [])
        self.assertFalse(rep.ok)

    def test_thumbnail_code_is_valid_and_quotes_values(self):
        from autopublisher.transports import ConnectTransport
        nasty = "https://raw.githubusercontent.com/batagonun/hotel/x/a'b\"c.jpg"
        code = ConnectTransport.thumbnail_code("123", nasty, "1440501585815009", "batagonun-page")
        compile(code, "<thumb>", "exec")
        ns = {}
        exec(code.split("urllib.request.urlretrieve")[0], ns)
        self.assertEqual(ns["cover"], nasty)
        self.assertEqual(ns["acc"], "batagonun-page")
        self.assertIn("FACEBOOK_SET_VIDEO_THUMBNAIL", code)

    def test_connect_thumbnail_retries_once_after_wait(self):
        from autopublisher import transports as tr
        ct = tr.ConnectTransport.__new__(tr.ConnectTransport)
        ct.page_id, ct.fb_acc = "1", "batagonun-page"
        outs = iter(["THUMB_ERR processing", "THUMB_OK"])
        ct._workbench = lambda code: next(outs)
        ct.THUMB_RETRY_WAIT = 0
        self.assertIsNone(ct.set_fb_thumbnail("9", "https://raw.githubusercontent.com/batagonun/hotel/x.jpg"))


class TestInstagramProcessingWait(Base):
    """الريل يحتاج أحيانًا أكثر من 45 ثانية تجهيز في إنستجرام (29 و30 ديسمبر 2026)."""
    WAITING = ("INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH: Container 1 did not reach FINISHED status within "
               "45 seconds. Last status: IN_PROGRESS. For videos/reels, try increasing max_wait_seconds")

    def _publish(self, replies):
        from unittest import mock
        from autopublisher import transports
        t = transports.ConnectTransport({"COMPOSIO_CONSUMER_KEY": "x"})
        calls = []

        def run(slug, args, account):
            calls.append(slug)
            if slug == "INSTAGRAM_POST_IG_USER_MEDIA":
                return {"id": "c1"}
            if slug == "INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH":
                self.assertEqual(args["creation_id"], "c1")
                r = replies.pop(0)
                if isinstance(r, Exception):
                    raise r
                return r
            return {"data": [{"permalink": "https://www.instagram.com/reel/x/"}]}

        with mock.patch.object(t, "_run", side_effect=run), mock.patch.object(transports.time, "sleep"):
            try:
                return t.publish_ig("REELS", "https://example.com/v.mp4", "c"), calls
            except transports.PublishError as e:
                return e, calls

    def test_waits_while_in_progress_then_publishes_once(self):
        from autopublisher.transports import PublishError
        res, calls = self._publish([PublishError(self.WAITING), PublishError(self.WAITING), {"id": "m1"}])
        self.assertEqual(res["id"], "m1")
        self.assertEqual(calls.count("INSTAGRAM_POST_IG_USER_MEDIA"), 1)
        self.assertEqual(calls.count("INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH"), 3)

    def test_other_errors_are_not_retried(self):
        from autopublisher.transports import PublishError
        for msg in ("HTTP 500", "Container 1 Last status: ERROR"):
            res, calls = self._publish([PublishError(msg), {"id": "m1"}])
            self.assertIsInstance(res, PublishError)
            self.assertEqual(calls.count("INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH"), 1)

    def test_gives_up_after_six_tries(self):
        from autopublisher.transports import PublishError
        res, calls = self._publish([PublishError(self.WAITING)] * 6)
        self.assertIsInstance(res, PublishError)
        self.assertEqual(calls.count("INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH"), 6)


if __name__ == "__main__":
    unittest.main()
