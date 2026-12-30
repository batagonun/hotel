"""طبقة النقل: الطريقة التي يصل بها البرنامج لإنستجرام وفيسبوك.

أربع طرق بنفس الواجهة، ويُختار منها بمتغير TRANSPORT:
  connect  : Composio Connect، نفس اتصال Claude والحسابات المربوطة اليوم (الخيار الأول)
  composio : مشروع Composio للمطورين بمفتاح API (يحتاج ربط الحسابات فيه من جديد)
  graph    : واجهة Meta الرسمية مباشرة بمفتاح صفحة (البديل الاحتياطي)
  mock     : محاكاة للاختبار، لا تتصل بأي حساب
"""
from __future__ import annotations

import os
import time
from datetime import datetime
from typing import Protocol

from . import http


def _parse_ts(value: str) -> datetime | None:
    """توقيت Meta مثل 2026-12-16T16:53:03+0000."""
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z")
    except (TypeError, ValueError):
        return None


class PublishError(Exception):
    """فشل نشر يستحق تنبيه المالك."""


class AuthError(PublishError):
    """المفتاح انتهى أو اتسحب: محتاج إعادة ربط من المالك."""


class Transport(Protocol):
    name: str
    def recent_ig_captions(self, limit: int = 5) -> list[str]: ...
    def publish_ig(self, media_type: str, media_url: str, caption: str = "",
                   cover_url: str | None = None) -> dict: ...
    def recent_fb_texts(self, limit: int = 5) -> list[str]: ...
    def live_ig_story_times(self) -> list[datetime]: ...
    def publish_fb_video(self, file_url: str, description: str) -> dict: ...
    def set_fb_thumbnail(self, video_id: str, cover_url: str) -> None: ...


# ---------------------------------------------------------------- Composio
class ComposioTransport:
    """تنفيذ مباشر لأدوات Composio عبر REST بدون أي نموذج ذكاء اصطناعي.

    المرجع: POST https://backend.composio.dev/api/v3/tools/execute/{tool_slug}
    الأسرار: COMPOSIO_API_KEY و COMPOSIO_USER_ID، ومعرّفا الحسابين المربوطين
    COMPOSIO_IG_ACCOUNT و COMPOSIO_FB_ACCOUNT (يُستخرجان مرة واحدة عند الإعداد).
    """
    name = "composio"
    BASE = "https://backend.composio.dev/api/v3/tools/execute/"

    def __init__(self, env=os.environ):
        self.key = env["COMPOSIO_API_KEY"]
        self.user_id = env.get("COMPOSIO_USER_ID") or None
        self.ig_acc = env.get("COMPOSIO_IG_ACCOUNT") or None
        self.fb_acc = env.get("COMPOSIO_FB_ACCOUNT") or None
        # أسماء الحسابات المربوطة كما في مهام الوكيل الحالية؛ تُستخدم لاكتشاف المعرّف تلقائيًا
        self.ig_alias = env.get("COMPOSIO_IG_ALIAS", "batagonun")
        self.fb_alias = env.get("COMPOSIO_FB_ALIAS", "batagonun-page")
        if not (self.ig_acc and self.fb_acc):
            self._discover()
        self.page_id = env.get("FB_PAGE_ID", "1440501585815009")
        self.version = env.get("COMPOSIO_TOOL_VERSION") or None  # يُثبَّت بعد اختبار القبول

    def list_accounts(self) -> list[dict]:
        """الحسابات المربوطة النشطة (للاكتشاف واختبار الاتصال). لا تحتوي أي سر."""
        try:
            res = http.request("GET", "https://backend.composio.dev/api/v3/connected_accounts",
                               params={"toolkit_slugs": "instagram,facebook", "statuses": "ACTIVE", "limit": 50},
                               headers={"x-api-key": self.key}, timeout=60)
        except http.HttpError as e:
            if e.status in (401, 403):
                raise AuthError(f"Composio رفض المفتاح: {e}") from None
            raise PublishError(f"قائمة الحسابات: {e}") from None
        items = res.get("items") or res.get("data") or []
        return [{"id": i.get("id", ""), "toolkit": (i.get("toolkit") or {}).get("slug", ""),
                 "alias": i.get("alias") or "", "status": i.get("status", "")} for i in items]

    def _discover(self):
        accs = self.list_accounts()

        def pick(toolkit, alias):
            same = [a for a in accs if a["toolkit"] == toolkit]
            named = [a for a in same if a["alias"] == alias]
            if len(named) == 1:
                return named[0]["id"]
            if len(same) == 1:
                return same[0]["id"]
            raise PublishError(f"تعذر تحديد حساب {toolkit}: وُجد {len(same)} حساب نشط و{len(named)} بالاسم {alias}")

        self.ig_acc = self.ig_acc or pick("instagram", self.ig_alias)
        self.fb_acc = self.fb_acc or pick("facebook", self.fb_alias)

    def _run(self, slug: str, args: dict, account: str | None) -> dict:
        body: dict = {"arguments": args}
        if account:
            body["connected_account_id"] = account
        if self.user_id:
            body["user_id"] = self.user_id
        if self.version:
            body["version"] = self.version
        try:
            res = http.request("POST", self.BASE + slug, json_body=body,
                               headers={"x-api-key": self.key}, timeout=180)
        except http.HttpError as e:
            if e.status in (401, 403):
                raise AuthError(f"Composio رفض المفتاح ({slug}): {e}") from None
            raise PublishError(f"{slug}: {e}") from None
        if not res.get("successful", False):
            err = str(res.get("error") or res)
            if "401" in err or "OAuth" in err or "expired" in err.lower():
                raise AuthError(f"{slug}: {err[:300]}")
            raise PublishError(f"{slug}: {err[:300]}")
        return self._unwrap(res.get("data"))

    @staticmethod
    def _unwrap(data) -> dict:
        """يوحّد شكل الرد: قائمة المنشورات تكون دائمًا تحت المفتاح data."""
        if isinstance(data, list):
            return {"data": data}
        if not isinstance(data, dict):
            return {"value": data}
        inner = data.get("data")
        if isinstance(inner, dict):
            return inner
        return data

    @staticmethod
    def _items(data: dict) -> list[dict]:
        for key in ("data", "items", "media", "posts"):
            v = data.get(key)
            if isinstance(v, list):
                return v
        return []

    def recent_ig_captions(self, limit: int = 5) -> list[str]:
        d = self._run("INSTAGRAM_GET_IG_USER_MEDIA",
                      {"ig_user_id": "me", "limit": limit, "fields": "id,permalink,timestamp,caption"},
                      self.ig_acc)
        return [i.get("caption", "") or "" for i in self._items(d)]

    def live_ig_story_times(self) -> list[datetime]:
        """أوقات الستوري الظاهرة الآن على الحساب (آخر 24 ساعة)، من المنصة نفسها لا من الطابور."""
        d = self._run("INSTAGRAM_GET_IG_USER_STORIES", {"fields": "id,timestamp"}, self.ig_acc)
        return [t for t in (_parse_ts(i.get("timestamp")) for i in self._items(d)) if t]

    def publish_ig(self, media_type, media_url, caption="", cover_url=None):
        args = {"ig_user_id": "me", "media_type": media_type}
        if media_type == "REELS":
            args.update(video_url=media_url, caption=caption, share_to_feed=True)
            if cover_url:
                args["cover_url"] = cover_url
            else:
                args["thumb_offset"] = 2500
        else:
            args["image_url"] = media_url
        try:
            c = self._run("INSTAGRAM_POST_IG_USER_MEDIA", args, self.ig_acc)
        except PublishError as e:
            if media_type == "REELS" and cover_url and "cover" in str(e).lower():
                return self.publish_ig(media_type, media_url, caption, None)  # نفس منطق الوكيل
            raise
        cid = c.get("id") or c.get("creation_id")
        if not cid:
            raise PublishError(f"لم يرجع creation_id: {c}")
        for _ in range(6):
            try:
                p = self._run("INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH",
                              {"ig_user_id": "me", "creation_id": cid, "max_wait_seconds": 45}, self.ig_acc)
            except PublishError as e:
                # الأداة ترجع خطأ لو الفيديو لسه بيتجهز. الحاوية لم تُنشر، فنكرر على نفس الحاوية.
                # أي خطأ آخر يخرج فورًا، حتى لا يتكرر نشر تم بالفعل.
                if "Last status: IN_PROGRESS" not in str(e):
                    raise
                p = {}
            if p.get("id"):
                return {"id": p["id"], "permalink": self._permalink()}
            time.sleep(20)
        raise PublishError(f"الحاوية {cid} ما خلصتش معالجة بعد 6 محاولات")

    def _permalink(self) -> str:
        d = self._run("INSTAGRAM_GET_IG_USER_MEDIA",
                      {"ig_user_id": "me", "limit": 1, "fields": "id,permalink"}, self.ig_acc)
        items = self._items(d)
        return items[0].get("permalink", "") if items else ""

    def recent_fb_texts(self, limit: int = 5) -> list[str]:
        d = self._run("FACEBOOK_GET_PAGE_POSTS", {"page_id": self.page_id, "limit": limit}, self.fb_acc)
        return [(i.get("message") or i.get("description") or "") for i in self._items(d)]

    def publish_fb_video(self, file_url, description):
        d = self._run("FACEBOOK_CREATE_VIDEO_POST",
                      {"page_id": self.page_id, "file_url": file_url,
                       "description": description, "published": True}, self.fb_acc)
        vid = d.get("id") or d.get("video_id")
        if not vid:
            raise PublishError(f"فيسبوك لم يرجع id: {d}")
        return {"id": vid}

    def set_fb_thumbnail(self, video_id, cover_url):
        # غلاف فيسبوك يحتاج رفع ملف؛ في Composio يتم عبر workbench. مؤجل للمرحلة 4 (غير حرج).
        return None


# ---------------------------------------------------------------- Composio Connect (MCP)
class ConnectTransport(ComposioTransport):
    """نفس اتصال Claude بـ Composio اليوم (Composio Connect)، لكن من سكربت عادي.

    الحسابات المربوطة للمالك موجودة في Composio Connect، فيُستدعى نفس الأداة التي يستخدمها
    الوكيل (COMPOSIO_MULTI_EXECUTE_TOOL) بنفس أسماء الحسابات batagonun و batagonun-page.
    السر: COMPOSIO_CONSUMER_KEY (مفتاح «AI Clients» من لوحة Composio).
    ملاحظة: الاستدعاء من سكربت غير موثق رسميًا، ولذلك يسبقه اختبار القراءة فقط (وضع check).
    """
    name = "connect"

    def __init__(self, env=os.environ):
        self.key = env["COMPOSIO_CONSUMER_KEY"]
        self.url = env.get("COMPOSIO_CONNECT_URL", "https://connect.composio.dev/mcp")
        self.ig_acc = env.get("COMPOSIO_IG_ALIAS", "batagonun")
        self.fb_acc = env.get("COMPOSIO_FB_ALIAS", "batagonun-page")
        self.page_id = env.get("FB_PAGE_ID", "1440501585815009")
        self.version = None
        self.user_id = None
        self._session: str | None = None
        self._n = 0

    def _post(self, payload: dict) -> tuple[dict | None, dict]:
        import json as _json
        import urllib.error
        import urllib.request
        hdrs = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                "x-consumer-api-key": self.key}
        if self._session:
            hdrs["Mcp-Session-Id"] = self._session
        req = urllib.request.Request(self.url, data=_json.dumps(payload).encode(), method="POST", headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                headers = {k.lower(): v for k, v in r.headers.items()}
                body = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", "replace")
            if e.code in (401, 403):
                raise AuthError(f"Composio Connect رفض المفتاح: HTTP {e.code} {txt[:200]}") from None
            raise PublishError(f"Composio Connect: HTTP {e.code} {txt[:200]}") from None
        msg = None
        if "text/event-stream" in headers.get("content-type", ""):
            for line in body.splitlines():
                if line.startswith("data:") and line[5:].strip():
                    cand = _json.loads(line[5:].strip())
                    if "id" in cand:
                        msg = cand
        elif body.strip():
            msg = _json.loads(body)
        return msg, headers

    def _rpc(self, method: str, params: dict) -> dict:
        self._n += 1
        msg, _ = self._post({"jsonrpc": "2.0", "id": self._n, "method": method, "params": params})
        if msg is None:
            raise PublishError(f"لا رد من Composio Connect على {method}")
        if "error" in msg:
            raise PublishError(f"{method}: {str(msg['error'])[:300]}")
        return msg.get("result", {})

    def _ensure_session(self):
        if self._session is not None:
            return
        self._n += 1
        msg, headers = self._post({"jsonrpc": "2.0", "id": self._n, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "autopublisher", "version": "0.1"}}})
        self._session = headers.get("mcp-session-id", "")
        if msg and "error" in msg:
            raise AuthError(f"تعذر بدء جلسة Composio Connect: {str(msg['error'])[:200]}")
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _run(self, slug: str, args: dict, account: str | None) -> dict:
        import json as _json
        self._ensure_session()
        item = {"tool_slug": slug, "arguments": args}
        if account:
            item["account"] = account
        res = self._rpc("tools/call", {"name": "COMPOSIO_MULTI_EXECUTE_TOOL", "arguments": {
            "tools": [item], "sync_response_to_workbench": False,
            "thought": "Scheduled autopublisher run", "current_step": "AUTOPUBLISH"}})
        text = "".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
        try:
            outer = _json.loads(text)
        except ValueError:
            raise PublishError(f"{slug}: رد غير مفهوم {text[:200]}") from None
        results = ((outer.get("data") or {}).get("results")) or []
        if not results:
            err = str(outer.get("error") or outer)[:300]
            if "connect" in err.lower() and ("expired" in err.lower() or "auth" in err.lower()):
                raise AuthError(f"{slug}: {err}")
            raise PublishError(f"{slug}: {err}")
        resp = results[0].get("response") or {}
        if not resp.get("successful", False):
            err = str(resp.get("error") or results[0].get("error") or resp)[:300]
            if "401" in err or "OAuth" in err or "expired" in err.lower():
                raise AuthError(f"{slug}: {err}")
            raise PublishError(f"{slug}: {err}")
        return self._unwrap(resp.get("data"))


    # غلاف فيسبوك: نفس خطوة الوكيل 3ب بالظبط. الأداة FACEBOOK_SET_VIDEO_THUMBNAIL تحتاج ملفًا
    # مرفوعًا (s3key)، والرفع متاح فقط داخل COMPOSIO_REMOTE_WORKBENCH عبر upload_local_file.
    THUMB_RETRY_WAIT = 120  # فيسبوك يرفض الغلاف لو الفيديو لسه بيتعالج: نستنى دقيقتين ونعيد مرة

    def _workbench(self, code: str) -> str:
        import json as _json
        self._ensure_session()
        res = self._rpc("tools/call", {"name": "COMPOSIO_REMOTE_WORKBENCH", "arguments": {
            "code_to_execute": code, "thought": "Set Facebook reel cover",
            "current_step": "FB_THUMBNAIL"}})
        text = "".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
        try:
            return _json.dumps(_json.loads(text), ensure_ascii=False)
        except ValueError:
            return text

    @staticmethod
    def thumbnail_code(video_id: str, cover_url: str, page_id: str, account: str) -> str:
        """كود الخطوة. القيم تدخل كنصوص JSON فقط، فلا يمكن أن تتحول لكود."""
        import json as _json
        return (
            "import json, urllib.request\n"
            f"cover = json.loads({_json.dumps(_json.dumps(cover_url))})\n"
            f"vid = json.loads({_json.dumps(_json.dumps(str(video_id)))})\n"
            f"page = json.loads({_json.dumps(_json.dumps(str(page_id)))})\n"
            f"acc = json.loads({_json.dumps(_json.dumps(account))})\n"
            "urllib.request.urlretrieve(cover, '/tmp/cover.jpg')\n"
            "up, err = upload_local_file('/tmp/cover.jpg')\n"
            "if err:\n"
            "    print('THUMB_ERR upload ' + str(err)[:200])\n"
            "else:\n"
            "    d = up.get('data', up) if isinstance(up, dict) else {}\n"
            "    key = d.get('s3key') or (d.get('data') or {}).get('s3key')\n"
            "    r, err = run_composio_tool('FACEBOOK_SET_VIDEO_THUMBNAIL', {'page_id': page, 'video_id': vid,"
            " 'is_preferred': True, 'source': {'name': 'cover.jpg', 'mimetype': 'image/jpeg', 's3key': key}},"
            " account=acc)\n"
            "    print('THUMB_ERR ' + str(err)[:200] if err else 'THUMB_OK')\n"
        )

    def set_fb_thumbnail(self, video_id, cover_url):
        code = self.thumbnail_code(video_id, cover_url, self.page_id, self.fb_acc)
        out = self._workbench(code)
        if "THUMB_OK" in out:
            return None
        time.sleep(self.THUMB_RETRY_WAIT)
        out = self._workbench(code)
        if "THUMB_OK" not in out:
            raise PublishError(f"غلاف فيسبوك: {out[:200]}")
        return None

# ---------------------------------------------------------------- Graph API
class GraphTransport:
    """واجهة Meta الرسمية مباشرة (Instagram API with Facebook Login).

    مفتاح صفحة واحد (Page access token مأخوذ من مفتاح مستخدم طويل الأجل) يكفي لإنستجرام
    وفيسبوك، ووثائق Meta تنص أنه بلا تاريخ انتهاء إلا في حالات معينة.
    الأسرار: META_PAGE_TOKEN و IG_USER_ID و FB_PAGE_ID و GRAPH_VERSION.
    """
    name = "graph"

    def __init__(self, env=os.environ):
        self.token = env["META_PAGE_TOKEN"]
        self.ig = env["IG_USER_ID"]
        self.page_id = env.get("FB_PAGE_ID", "1440501585815009")
        self.base = f"https://graph.facebook.com/{env.get('GRAPH_VERSION', 'v23.0')}"

    def _call(self, method, path, **kw):
        params = dict(kw.pop("params", {}) or {})
        params["access_token"] = self.token
        try:
            return http.request(method, f"{self.base}/{path}", params=params, **kw)
        except http.HttpError as e:
            if e.status == 401 or '"code":190' in e.body:
                raise AuthError(f"مفتاح Meta غير صالح: {e}") from None
            raise PublishError(f"{path}: {e}") from None

    def recent_ig_captions(self, limit=5):
        d = self._call("GET", f"{self.ig}/media", params={"fields": "caption,timestamp", "limit": limit})
        return [i.get("caption", "") for i in d.get("data", [])]

    def live_ig_story_times(self):
        d = self._call("GET", f"{self.ig}/stories", params={"fields": "id,timestamp"})
        return [t for t in (_parse_ts(i.get("timestamp")) for i in d.get("data", [])) if t]

    def publish_ig(self, media_type, media_url, caption="", cover_url=None):
        form = {"media_type": media_type}
        if media_type == "REELS":
            form.update(video_url=media_url, caption=caption, share_to_feed="true")
            if cover_url:
                form["cover_url"] = cover_url
            else:
                form["thumb_offset"] = "2500"
        else:
            form["image_url"] = media_url
        cid = self._call("POST", f"{self.ig}/media", form=form)["id"]
        # توصية Meta: فحص الحالة مرة كل دقيقة لمدة لا تزيد على 5 دقائق
        for _ in range(6):
            st = self._call("GET", cid, params={"fields": "status_code"}).get("status_code")
            if st == "FINISHED":
                break
            if st in ("ERROR", "EXPIRED"):
                raise PublishError(f"الحاوية {cid} حالتها {st}")
            time.sleep(30 if media_type == "REELS" else 5)
        else:
            raise PublishError(f"الحاوية {cid} ما خلصتش في الوقت")
        mid = self._call("POST", f"{self.ig}/media_publish", form={"creation_id": cid})["id"]
        link = self._call("GET", mid, params={"fields": "permalink"}).get("permalink", "")
        return {"id": mid, "permalink": link}

    def recent_fb_texts(self, limit=5):
        d = self._call("GET", f"{self.page_id}/posts", params={"fields": "message", "limit": limit})
        return [i.get("message", "") for i in d.get("data", [])]

    def publish_fb_video(self, file_url, description):
        d = self._call("POST", f"{self.page_id}/videos",
                       form={"file_url": file_url, "description": description, "published": "true"})
        return {"id": d["id"]}

    def set_fb_thumbnail(self, video_id, cover_url):
        img = http.download(cover_url)
        body, ctype = http.multipart({"is_preferred": "true"}, {"source": ("cover.jpg", img, "image/jpeg")})
        self._call("POST", f"{video_id}/thumbnails", raw_body=body, headers={"Content-Type": ctype})


# ---------------------------------------------------------------- Mock
class MockTransport:
    """محاكاة كاملة للاختبار: تسجل ما كان سيحدث ولا تتصل بأي شيء."""
    name = "mock"

    def __init__(self, ig_captions=None, fb_texts=None, fail=None, story_times=None, now=None):
        self.story_times = list(story_times or [])  # أوقات ستوري ظاهرة على الحساب
        self.now = now
        self.ig_captions = list(ig_captions or [])
        self.fb_texts = list(fb_texts or [])
        self.fail = set(fail or [])  # قيم ممكنة: ig, fb, auth, thumb
        self.calls: list[tuple] = []
        self._n = 0

    def recent_ig_captions(self, limit=5):
        return self.ig_captions[:limit]

    def live_ig_story_times(self):
        if "stories" in self.fail:
            raise PublishError("فشل تجريبي في قراءة الستوري")
        return list(self.story_times)

    def publish_ig(self, media_type, media_url, caption="", cover_url=None):
        self.calls.append(("ig", media_type, media_url))
        if "auth" in self.fail:
            raise AuthError("401 تجريبي")
        if "ig" in self.fail:
            raise PublishError("فشل تجريبي في إنستجرام")
        self._n += 1
        if caption:
            self.ig_captions.insert(0, caption)
        if media_type == "STORIES":
            self.story_times.insert(0, self.now or datetime.now().astimezone())
        return {"id": f"ig{self._n}", "permalink": f"https://www.instagram.com/reel/TEST{self._n}/"}

    def recent_fb_texts(self, limit=5):
        return self.fb_texts[:limit]

    def publish_fb_video(self, file_url, description):
        self.calls.append(("fb", file_url))
        if "fb" in self.fail:
            raise PublishError("فشل تجريبي في فيسبوك")
        self._n += 1
        self.fb_texts.insert(0, description)
        return {"id": f"fb{self._n}"}

    def set_fb_thumbnail(self, video_id, cover_url):
        self.calls.append(("thumb", video_id))
        if "thumb" in self.fail:
            raise PublishError("فشل تجريبي في الغلاف")


def make_transport(env=os.environ) -> Transport:
    kind = env.get("TRANSPORT", "connect").lower()
    if kind == "connect":
        return ConnectTransport(env)
    if kind == "composio":
        return ComposioTransport(env)
    if kind == "graph":
        return GraphTransport(env)
    if kind == "mock":
        return MockTransport()
    raise SystemExit(f"TRANSPORT غير معروف: {kind}")
