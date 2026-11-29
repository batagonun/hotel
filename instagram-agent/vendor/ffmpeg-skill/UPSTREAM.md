# ffmpeg-skill — نسخة مثبّتة

| البند | القيمة |
|---|---|
| المصدر | https://github.com/kajisho5/ffmpeg-skill |
| الإصدار | commit `364f13ee0fd9475e5f465d8cf0951d29d74bb433` (29 نوفمبر 2026) |
| الترخيص | MIT (ملف `LICENSE` الأصلي محفوظ بدون تعديل) |
| المتطلبات | FFmpeg 6.1+ وPython 3.10+، مكتبة بايثون القياسية فقط |
| ما تم نسخه | `scripts/` و`references/` و`SKILL.md` و`LICENSE` |
| ما تم استبعاده | `demos/` (20 MB لقطات تجريبية)، `fuzz/`، `brand/`، `assets/`، `.github/`، ملفات الإضافات |

## التعديلات
لا تعديل على الكود الأصلي. التكييف كله خارج هذا المجلد:
- `../../brand/video-brand.json` — الهوية البصرية.
- `../../templates/video/` — القوالب.
- `../../tools/hotel_reel.py` — يستدعي `fit` و`cut` و`join` و`audio` و`loudness` و`caption --ass` و`check`.

## التحديث
1. `git clone --depth 1 https://github.com/kajisho5/ffmpeg-skill` في مجلد مؤقت.
2. مراجعة سجل التغييرات والتنبيهات الأمنية منذ الـ commit أعلاه.
3. استبدال `scripts/` و`references/` و`SKILL.md` و`LICENSE`، وتحديث الـ commit هنا.
4. تشغيل الأمثلة الثلاثة في `templates/video/examples/` ومراجعة الناتج، ثم طلب دمج منفصل.
