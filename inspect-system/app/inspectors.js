'use strict';
/* ============================================================
   الإصدار 2.0: خمسة مفتشين مرقّمين من 1 إلى 5
   - المفتشون خانات ثابتة: «مفتش 1» إلى «مفتش 5»، بأرقام تعريف ثابتة.
     لذلك يحمل ملف التطبيق الخمسة دائماً، ولا يلزم ملف تطبيق جديد عند تكليف شخص آخر.
   - المشرف يكلّف شخصاً بخانة (ويكتب اسمه اختيارياً)، ويبلّغه كود تشغيل الخانة شفهياً.
   - المفتش يكتب الكود ثم يكتب اسمه، فيظهر في التفتيش والتقرير: «الاسم (مفتش 3)».
   هذا الملف لا يعتمد على غيره، ويُختبر في Node.js أيضاً (server/test_inspectors.py).
   ============================================================ */
const INSPECTORS = (() => {
  const COUNT = 5;
  const digits = s => String(s == null ? '' : s).replace(/[٠-٩]/g, d => d.charCodeAt(0) - 0x660).replace(/[۰-۹]/g, d => d.charCodeAt(0) - 0x6F0);
  const LABEL_RE = /^مفتش\s*(\d+)$/;
  const label = n => 'مفتش ' + n;
  const isSlotLabel = name => LABEL_RE.test(digits(String(name || '').trim()));
  const isInspector = u => !!u && u.role !== 'supervisor';

  /* يضمن وجود الخانات الخمس، ويرقّم المفتشين الحاليين دون تغيير أرقام تعريفهم،
     فتبقى تفتيشاتهم وتعييناتهم كما هي. يعيد true إن غيّر شيئاً. النتيجة واحدة على
     كل جهاز (المشرف والكمبيوتر وملف التطبيق) لأنها تعتمد على القائمة نفسها فقط. */
  function ensureSlots(users) {
    let changed = false; const used = new Set();
    users.forEach(u => {
      if (!isInspector(u)) { if (u.slot !== undefined) { delete u.slot; changed = true; } return; }
      const n = +u.slot;
      if (n >= 1 && n <= COUNT && Number.isInteger(n) && !used.has(n)) used.add(n);
      else if (u.slot !== undefined) { delete u.slot; changed = true; }
    });
    users.filter(u => isInspector(u) && !u.slot).forEach(u => {
      const m = LABEL_RE.exec(digits(String(u.name || '').trim()));
      let n = m ? +m[1] : 0;
      if (!(n >= 1 && n <= COUNT) || used.has(n)) { n = 0; for (let k = 1; k <= COUNT; k++) if (!used.has(k)) { n = k; break; } }
      if (!n) return; // أكثر من خمسة: يبقى الزائد كما هو دون رقم
      u.slot = n; used.add(n); changed = true;
    });
    for (let n = 1; n <= COUNT; n++) {
      if (used.has(n)) continue;
      let id = 'I' + n; while (users.some(u => u.id === id)) id += 'x';
      users.push({ id, name: label(n), role: 'inspector', pin: '', slot: n }); used.add(n); changed = true;
    }
    users.forEach(u => {
      if (!u.slot || u.name === label(u.slot)) return;
      if (!u.assignee && u.name && !isSlotLabel(u.name)) u.assignee = String(u.name).trim();
      u.name = label(u.slot); changed = true;
    });
    return changed;
  }
  const slotsOk = users => {
    const s = (users || []).filter(u => isInspector(u) && u.slot).map(u => +u.slot);
    for (let n = 1; n <= COUNT; n++) if (s.indexOf(n) < 0) return false;
    return (users || []).every(u => !u.slot || u.name === label(u.slot));
  };
  const slots = users => (users || []).filter(u => isInspector(u) && u.slot).sort((a, b) => a.slot - b.slot);

  /* اسم يكتبه المفتش: حرفان على الأقل، ودون رموز تفسد التقرير */
  function cleanName(s) {
    const v = String(s == null ? '' : s).replace(/[<>"'`\\{}]/g, '').replace(/\s+/g, ' ').trim().slice(0, 40);
    return (v.match(/[\p{L}]/gu) || []).length >= 2 ? v : '';
  }
  /* «مفتش 3 · محمد علي» في قوائم المشرف */
  const display = u => !u ? '' : u.slot ? (u.assignee ? label(u.slot) + ' · ' + u.assignee : label(u.slot)) : (u.name || '');
  /* «محمد علي (مفتش 3)» في رأس التفتيش والتقرير */
  const signature = (person, u) => (u && u.slot ? (person ? `${person} (${label(u.slot)})` : label(u.slot)) : (person || (u && u.name) || ''));

  /* رسالة التكليف التي يرسلها المشرف مع ملف التطبيق على واتساب (بلا كود: الكود شفهي فقط) */
  function assignMessage(n, name, hours) {
    return `${name ? `السيد/ ${name}\n` : ''}تم تكليفك مفتشاً رقم ${n} في برنامج التفتيش.\n`
      + `1) ثبّت ملف التطبيق المرسل لك (إن لم يكن مثبتاً).\n`
      + `2) سأبلغك بكود التشغيل (6 أرقام) شفهياً، فاكتبه في شاشة الدخول.\n`
      + `3) اكتب اسمك الكامل عندما يطلبه البرنامج، ثم ابدأ التفتيش.\n`
      + `يعمل الكود ${hours} ساعات من وقت كتابته. وعند الانتهاء أرسل لي «ملف الزيارة» من الصفحة الرئيسية.`;
  }
  return { COUNT, label, ensureSlots, slotsOk, slots, cleanName, display, signature, assignMessage, isSlotLabel };
})();
if (typeof module !== 'undefined' && module.exports) module.exports = INSPECTORS;

/* بيانات القائم بالتفتيش لرأس التفتيش الجديد (تُستدعى عند بدء أي تفتيش) */
function whoFields() {
  const u = (typeof me === 'function' && typeof S !== 'undefined' && S) ? me() : null;
  const sess = (typeof S !== 'undefined' && S && S.access && S.access.sess && u && S.access.sess.uid === u.id) ? S.access.sess : null;
  const person = sess && sess.person ? sess.person : '';
  if (!u) return { inspector: '' };
  if (!u.slot) return { inspector: u.name };
  return { inspector: INSPECTORS.signature(person || u.assignee || '', u), slot: u.slot, person: person || u.assignee || '' };
}
