# الناشر الآلي لإنستجرام وفيسبوك (نموذج أولي للمراجعة)

برنامج صغير بلغة Python يعمل على GitHub Actions، وينشر الريلز والستوري المعتمدة في مواعيدها
على إنستجرام وفيسبوك، ويتأكد من نزولها، وينبّه عند المشكلة فقط، دون أي استهلاك من رصيد Claude.

> الحالة: مرحلة الإعداد. البرنامج متوقف افتراضيًا (AUTOPUBLISH_ENABLED=false و DRY_RUN=true)، فدمجه لا ينشر أي شيء.

## ماذا يحل محله
| المهمة الحالية في جلسة Claude | موعدها (القاهرة) | البديل في البرنامج |
|---|---|---|
| نشر ريل اليوم | 09:58 | تشغيل 09:58 |
| نشر ريل الظهر | 11:58 | تشغيل 11:58 |
| نشر الستوري | 18:52 | تشغيل 18:58 |
| المتابعة والتعويض | 10:15 و11:15 و19:15 | تشغيلات 10:20 و12:20 و19:20 (كل تشغيل يتابع ويعوّض) |
| تنبيه «مفيش ريل معتمد لبكرة» | 19:15 | تشغيل 19:20 |

## الهيكل
```
autopublisher/
  queue.py        قراءة ملفات الطابور (نفس صيغة JSON الحالية) وتحديد المستحق
  publisher.py    النشر مرة واحدة فقط، فيسبوك بعد إنستجرام، وتحديث status
  transports.py   طرق الاتصال: connect (الأساسي) و composio و graph (الاحتياطي) و mock (للاختبار)
  alerts.py       ملخص التشغيل وتنبيه ntfy الاختياري عند المشاكل فقط
  http.py         طلبات HTTP بالمكتبة القياسية (لا تثبيت حزم)
.github/workflows/autopublish.yml   الجدولة بتوقيت القاهرة
tests/            27 اختبارًا بمحاكاة كاملة
docs/             نتائج الاختبار والتشغيل التجريبي على طابور 14 ديسمبر
```
في مستودع hotel يوجد هذا المجلد في `instagram-agent/autopublisher-app/`، وملفا التشغيل في `.github/workflows/`.

## التشغيل محليًا
```
python3 -m unittest discover -s tests -v
TRANSPORT=mock AUTOPUBLISH_ENABLED=true python3 -m autopublisher --queue <مجلد posts> --dry-run --now 2026-12-15T09:58
```

## أوضاع التشغيل اليدوي (Actions > الناشر الآلي > Run workflow)
| الوضع | ماذا يفعل |
|---|---|
| check | اختبار اتصال للقراءة فقط: يقرأ آخر 5 منشورات من إنستجرام وفيسبوك ويطبع أعدادها فقط |
| dry-run | يعرض ما كان سيُنشر الآن دون نشر |
| publish | تشغيل فعلي، ولا يعمل إلا إذا كان AUTOPUBLISH_ENABLED=true |

## المفاتيح والإعدادات (GitHub Settings > Secrets and variables > Actions)
| الاسم | النوع | الغرض |
|---|---|---|
| AUTOPUBLISH_ENABLED | متغير | true لتشغيل النشر؛ false يوقف كل شيء فورًا |
| DRY_RUN | متغير | true في مرحلة الظل (يسجل فقط ولا ينشر) |
| FORMATS | متغير | STORY ثم STORY,REEL حسب المرحلة |
| REEL_MIN_DELAY_MINUTES | متغير | 15 في مرحلة التعويض، 0 بعد التحويل الكامل |
| ACTIVE_FROM | متغير | أول يوم مسؤولية للبرنامج، مثل 2026-12-18T00:00 |
| QUEUE_BRANCH | متغير | فرع ملفات الطابور (اليوم claude/instagram-posting-agent-4wq4od) |
| TRANSPORT | متغير | connect (افتراضي) أو composio أو graph |
| COMPOSIO_CONSUMER_KEY | سر | مفتاح Composio Connect (قسم AI Clients في لوحة Composio)، وهو نفس الاتصال المستخدم مع Claude اليوم |
| COMPOSIO_API_KEY | سر (للطريق composio فقط) | مفتاح مشروع مطورين في Composio |
| COMPOSIO_IG_ACCOUNT و COMPOSIO_FB_ACCOUNT | سر (اختياري) | البرنامج يكتشفهما تلقائيًا بالاسمين batagonun و batagonun-page |
| META_PAGE_TOKEN و IG_USER_ID | سر | للمسار الاحتياطي graph فقط |
| NTFY_TOPIC | سر | اختياري: اسم قناة ntfy عشوائي لإشعارات الموبايل |

## ضوابط الأمان المدمجة
- لا يُنشر إلا ملف حالته scheduled وفيه approved ورابط وسائط من مستودع batagonun/hotel فقط.
- منع التكرار بثلاث طبقات: سجل نشر، وفحص أول سطر من الكابشن على المنصة، وقفل يمنع تشغيلين معًا.
- ما فات موعده بأكثر من 6 ساعات لا يُنشر تلقائيًا ويُبلَّغ عنه، وما سبق ACTIVE_FROM أو مر عليه 48 ساعة يُتجاهل.
- مفتاح إيقاف فوري، وتشغيل تجريبي لا يغيّر أي ملف.
