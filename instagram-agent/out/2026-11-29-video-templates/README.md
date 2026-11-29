# معاينة قوالب الفيديو (ffmpeg-skill) — 29 نوفمبر 2026

ريلز تجريبية للمراجعة فقط، **ليست للنشر**. الصور من `assets/photos` (CC0، راجع ملفات CREDITS) والنصوص أمثلة.

| الملف | القالب | ملف الطلب |
|---|---|---|
| `room-tour.mp4` + `-cover.jpg` | جولة غرفة | `templates/video/examples/room-tour.json` |
| `dish-of-the-day.mp4` + `-cover.jpg` | طبق اليوم | `templates/video/examples/dish-of-the-day.json` |
| `club-event.mp4` + `-cover.jpg` | فعالية النادي | `templates/video/examples/club-event.json` |
| `dish-of-the-day-voice.mp4` | طبق اليوم + تعليق صوتي | اختبار لمسار `--voice` فقط: الصوت عيّنة فصحى قديمة من تجربة Gemini TTS ولا علاقة لمحتواها بالطبق |

إعادة الإنتاج:
```bash
python3 tools/hotel_reel.py templates/video/examples/room-tour.json out/2026-11-29-video-templates/room-tour.mp4
```
