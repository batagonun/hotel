"""طبقة النقل: الطريقة التي يصل بها البرنامج لإنستجرام وفيسبوك.

ثلاث طرق بنفس الواجهة، ويُختار منها بمتغير TRANSPORT:
  composio : نفس أدوات Composio التي يستخدمها الوكيل اليوم، لكن من سكربت عادي (الخيار الأول)
  graph    : واجهة Meta الرسمية مباشرة بمفتاح صفحة (البديل الاحتياطي)
  mock     : محاكاة للاختبار، لا تتصل بأي حساب
"""
from __future__ import annotations

import os
import time
from typing import Protocol

from . import http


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
        data = res.get("data") or {}
        return data.get("data", data) if isinstance(data, dict) else {"value": data}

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
            p = self._run("INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH",
                          {"ig_user_id": "me", "creation_id": cid, "max_wait_seconds": 45}, self.ig_acc)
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

    def __init__(self, ig_captions=None, fb_texts=None, fail=None):
        self.ig_captions = list(ig_captions or [])
        self.fb_texts = list(fb_texts or [])
        self.fail = set(fail or [])  # قيم ممكنة: ig, fb, auth, thumb
        self.calls: list[tuple] = []
        self._n = 0

    def recent_ig_captions(self, limit=5):
        return self.ig_captions[:limit]

    def publish_ig(self, media_type, media_url, caption="", cover_url=None):
        self.calls.append(("ig", media_type, media_url))
        if "auth" in self.fail:
            raise AuthError("401 تجريبي")
        if "ig" in self.fail:
            raise PublishError("فشل تجريبي في إنستجرام")
        self._n += 1
        if caption:
            self.ig_captions.insert(0, caption)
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
    kind = env.get("TRANSPORT", "composio").lower()
    if kind == "composio":
        return ComposioTransport(env)
    if kind == "graph":
        return GraphTransport(env)
    if kind == "mock":
        return MockTransport()
    raise SystemExit(f"TRANSPORT غير معروف: {kind}")
