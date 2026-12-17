# المُشغّل الخارجي (cron-job.org)

## ليه
في مرحلة الظل يومي 15 و16 ديسمبر 2026 كان المفروض GitHub يشغّل البرنامج 12 مرة، واشتغل 4 مرات بس، كلها بالليل ومتأخرة (من ساعة ونص لحد 10 ساعات)، ومواعيد الريل الصبح والضهر ما اشتغلتش خالص. وثائق GitHub نفسها بتقول إن التشغيل المجدول ممكن يتأخر أو يتلغي وقت الزحمة. علشان كده بقى المُشغّل الأساسي خدمة خارجية مجانية بتنادي GitHub في الميعاد بالظبط، ومواعيد GitHub بقت احتياطي.

## اللي هتعمله مرة واحدة
### 1) مفتاح GitHub محدود (Fine-grained token)
1. GitHub > Settings > Developer settings > Personal access tokens > Fine-grained tokens > Generate new token.
2. الاسم: `cron-job autopublish`. المدة: سنة (وتجدده قبل ما يخلص).
3. Repository access: Only select repositories > `batagonun/hotel` بس.
4. Permissions > Repository permissions > **Actions: Read and write**. ما تديهوش أي صلاحية تانية.
5. Generate، وانسخ المفتاح. ما تبعتوش في أي شات، ويتحط في cron-job.org بس.

المفتاح ده يقدر يشغّل التشغيلات ويوقفها بس، ما يقدرش يعدّل كود ولا ملفات. والبرنامج نفسه بيتبع إعدادات المرحلة، فحتى لو حد شغّله زيادة مش هينشر غير المعتمد ومش هيكرر.

### 2) الوظائف في cron-job.org
اعمل حساب مجاني، وبعدين وظيفة واحدة بالإعدادات دي (أو وظيفة لكل ميعاد لو الواجهة ما سمحتش بأكتر من ميعاد):

| الإعداد | القيمة |
|---|---|
| URL | `https://api.github.com/repos/batagonun/hotel/actions/workflows/autopublish.yml/dispatches` |
| Request method | POST |
| Header | `Authorization: Bearer <المفتاح>` |
| Header | `Accept: application/vnd.github+json` |
| Header | `X-GitHub-Api-Version: 2022-11-28` |
| Request body | `{"ref":"main","inputs":{"mode":"scheduled"}}` |
| Time zone | Africa/Cairo |
| المواعيد | 9:58 و10:20 و11:58 و12:20 و18:58 و19:20 كل يوم |
| Notify on failure | شغّاله على إيميلك |

لو الواجهة ما فيهاش اختيار المنطقة الزمنية، استخدم المواعيد دي بتوقيت UTC في الشتا: 7:58 و8:20 و9:58 و10:20 و16:58 و17:20، وفي الصيف (توقيت مصر الصيفي) طرّح ساعة كمان.

### 3) التأكد
- زرار "Test run" في cron-job.org لازم يرجّع **204**.
- في GitHub > Actions هيظهر تشغيل جديد، وملخصه فيه سطر «المُشغّل: خارجي (cron-job.org)».

## لو حصلت مشكلة
- 401 أو 403: المفتاح خلص أو صلاحيته ناقصة، اعمل مفتاح جديد بنفس الخطوات.
- 404: اسم الملف أو المستودع مكتوب غلط في الرابط.
- 422: الفرع `main` أو قيمة `mode` مكتوبين غلط في الـ body.
