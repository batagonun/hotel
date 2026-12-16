'use strict';
/* ============================================================
   الإصدار 2.0: طبقة الواجهة الجديدة (تُحمَّل آخر الملفات)
   مأخوذة من مراجعة تطبيقات التفتيش المعروفة (SafetyCulture وGoAudits وLumiform):
   - شريط تقدّم ثابت أثناء التفتيش، وزر «التالي غير المُجاب»، وعرض غير المُجاب فقط.
   - أزرار إجابة كبيرة تحمل الحرف ومعناه، وتنبيه واضح للبند الذي يحتاج ملاحظة.
   - بيانات الزيارة مطوية في سطر واحد لأنها تُملأ تلقائياً.
   - رأس صفحة مختصر بعد الدخول، وأيقونات موحّدة، وإجراءات مرتّبة حسب أهميتها.
   - إدارة المفتشين الخمسة من شاشة المستخدمين.
   لا تغيّر هذه الطبقة أي بيانات أو منطق تقييم: تعيد ترتيب العرض فقط.
   ============================================================ */
const APP_VERSION = '2.0';
const ICONS = {
  home: '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
  clipboard: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 3h6v4H9z"/><path d="M9 12h6M9 16h4"/>',
  settings: '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3M15 8l2 2"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1-3.5 3.6-5.5 6.5-5.5s5.5 2 6.5 5.5"/><path d="M16 4.5a3.5 3.5 0 010 7M18 14.8c1.8.8 3 2.6 3.5 5.2"/>',
  back: '<path d="M9 5l7 7-7 7"/>',
  next: '<path d="M15 5l-7 7 7 7"/>',
  logout: '<path d="M14 4h5v16h-5"/><path d="M9 8l-4 4 4 4M5 12h11"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4 6h.01M4 12h.01M4 18h.01" stroke-width="3"/>',
  building: '<rect x="4" y="3" width="16" height="18" rx="1.5"/><path d="M8 7h2M14 7h2M8 11h2M14 11h2M8 15h2M14 15h2M10 21v-3h4v3"/>',
  pin: '<path d="M12 21s7-6.2 7-12a7 7 0 10-14 0c0 5.8 7 12 7 12z"/><circle cx="12" cy="9" r="2.5"/>',
  send: '<path d="M21 3L10 14"/><path d="M21 3l-7 18-4-7-7-4z"/>',
  alert: '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18v.01"/>',
  filter: '<path d="M4 5h16l-6 8v6l-4-2v-4z"/>',
  play: '<path d="M8 5v14l11-7z"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
  sliders: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-8 9"/>'
};
function ICON(n, s) { s = s || 22; return `<svg class="ic" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n] || ''}</svg>`; }
const ANS_LABEL = { 'م': 'مُرضٍ', 'ت': 'تحسين', 'ف': 'تصحيح فوري', 'غ': 'لا ينطبق' };
const arDate = () => { try { return new Date().toLocaleDateString('ar-EG', { weekday: 'long', day: 'numeric', month: 'long' }); } catch (e) { return nowParts().date; } };

/* ===== الشريط العلوي والسفلي ===== */
bar = function (title, back) {
  return `<div class="bar">${back ? `<button class="ib" data-act="go" data-v="${back}" aria-label="رجوع" title="رجوع">${ICON('back')}</button>` : ''}<h1>${esc(title)}</h1>${me() ? `<button class="ib" data-act="logout" aria-label="خروج" title="خروج">${ICON('logout')}</button>` : ''}</div>`;
};
nav = function () {
  if (!me()) return '';
  const t = [['home', 'home', 'الرئيسية'], ['inspections', 'clipboard', 'المرورات السابقة']];
  if (isSup()) t.push(['admin', 'settings', 'الإعدادات']);
  const tab = ['lists', 'editlist', 'places', 'users', 'settings', 'facs', 'editfac'].includes(V.view) ? 'admin' : V.tab;
  return `<div class="nav">${t.map(([v, i, l]) => `<button class="${tab === v ? 'on' : ''}" data-act="tab" data-v="${v}"><b>${ICON(i, 24)}</b>${l}</button>`).join('')}</div>`;
};

/* ===== المستخدمون: الخانات الخمس للمفتشين، ثم المشرفون ===== */
viewUsers = function () {
  const ed = V.editUser; const slots = INSPECTORS.slots(S.users);
  const extra = S.users.filter(u => u.role !== 'supervisor' && !u.slot); const sups = S.users.filter(u => u.role === 'supervisor');
  const slotEd = ed && ed.slot ? `<div class="card edit"><h3>${esc(INSPECTORS.label(ed.slot))}</h3>
    <label class="f">اسم المفتش المكلَّف حالياً (اختياري)</label><input type="text" data-se="assignee" maxlength="40" value="${esc(ed.assignee || '')}" placeholder="يكتب المفتش اسمه بنفسه أيضاً عند الدخول">
    <label class="f" style="margin-top:10px">رمز سري للدخول دون كود التشغيل (اختياري)</label><input type="text" data-se="pin" inputmode="numeric" value="${esc(ed.pin || '')}" placeholder="يُستخدم فقط إن أوقفت كود التشغيل">
    <div class="row" style="margin-top:12px"><button class="btn sp" data-act="saveslot">حفظ</button><button class="btn sec" data-act="canceluser">إلغاء</button></div></div>` : '';
  const supEd = ed && !ed.slot ? `<div class="card edit"><h3>${ed.isNew ? 'مشرف جديد' : 'تعديل المستخدم'}</h3><div class="grid2"><div><label class="f">الاسم</label><input type="text" data-u="name" value="${esc(ed.name)}"></div>
    <div><label class="f">الرمز السري</label><input type="text" data-u="pin" inputmode="numeric" value="${esc(ed.pin)}"></div></div>
    <div class="row" style="margin-top:12px"><button class="btn sp" data-act="saveuser">حفظ</button><button class="btn sec" data-act="canceluser">إلغاء</button></div></div>` : '';
  const row = u => `<div class="listrow"><span class="avatar">${u.slot || ICON('user', 18)}</span><div class="sp"><b>${esc(u.slot ? INSPECTORS.label(u.slot) : u.name)}</b><div class="mut">${u.slot ? (u.assignee ? 'المكلَّف: ' + esc(u.assignee) : 'غير مكلَّف') : u.role === 'supervisor' ? 'مشرف' : 'مفتش إضافي'}</div></div><button class="btn sec sm" data-act="edituser" data-id="${u.id}">تعديل</button>${!u.slot && u.id !== S.session ? `<button class="btn ghost danger sm" data-act="deluser" data-id="${u.id}">حذف</button>` : ''}</div>`;
  return bar('المستخدمون والصلاحيات', 'admin') + `<div class="wrap">${slotEd}${supEd}
  <div class="card"><div class="cardhead"><span class="cardicon">${ICON('users')}</span><div class="sp"><h3>المفتشون (${slots.length})</h3><div class="mut">خمس خانات ثابتة مرقّمة. تكلّف شخصاً بأي خانة من بطاقة «تكليف مفتش وكود التشغيل» في الرئيسية، ولا يلزم ملف تطبيق جديد.</div></div></div>${slots.map(row).join('')}${extra.map(row).join('')}</div>
  <div class="card"><div class="cardhead"><span class="cardicon">${ICON('shield')}</span><div class="sp"><h3>المشرفون</h3></div><button class="btn sm" data-act="newuser">＋ مشرف</button></div>${sups.map(row).join('')}</div>
  <p class="mut">الرمز السري للمشرف يجب أن يكون فريداً. المفتش يدخل بكود التشغيل الذي يصدره المشرف، فإن أُوقف الكود دخل برمزه السري.</p></div>`;
};

/* ===== الأحداث الخاصة بالواجهة الجديدة ===== */
document.addEventListener('click', async e => {
  const t = e.target.closest('[data-act]'); if (!t) return; const a = t.dataset.act;
  if (a === 'newuser') { e.stopImmediatePropagation(); V.editUser = { isNew: true, id: uid('U'), name: '', pin: '', role: 'supervisor' }; render(); }
  else if (a === 'saveslot') {
    e.stopImmediatePropagation(); const ed = V.editUser; if (!ed || !ed.slot) return;
    const nm = (ed.assignee || '').trim() ? INSPECTORS.cleanName(ed.assignee) : '';
    if ((ed.assignee || '').trim() && !nm) return toast('اكتب اسماً صحيحاً أو اترك الخانة فارغة');
    const pin = normPin(ed.pin);
    if (pin && pin.length < 4) return toast('الرمز يجب ألا يقل عن 4 خانات');
    if (pin && S.users.some(x => x.id !== ed.id && normPin(x.pin) === pin)) return toast('هذا الرمز مستخدم لمستخدم آخر');
    const u = S.users.find(x => x.id === ed.id); if (!u) return;
    if (nm) u.assignee = nm; else delete u.assignee; u.pin = pin;
    await save(); V.editUser = null; toast('تم الحفظ'); render();
  } else if (a === 'nextq') {
    e.stopImmediatePropagation(); const it = [...document.querySelectorAll('.item')].find(x => !x.classList.contains('answered') || x.classList.contains('neednote'));
    if (!it) return toast('أُجيبت كل البنود. اضغط «إنهاء التفتيش والمراجعة»');
    const d = it.closest('details'); if (d && !d.open) d.open = true;
    it.scrollIntoView({ block: 'center', behavior: 'smooth' }); it.classList.add('flash'); setTimeout(() => it.classList.remove('flash'), 1400);
  } else if (a === 'onlyopen') { e.stopImmediatePropagation(); V.onlyOpen = !V.onlyOpen; V.keepScroll = true; captureOpen(); render(); }
  else if (a === 'axall') { e.stopImmediatePropagation(); const open = !document.querySelector('details.axis[open]'); document.querySelectorAll('details.axis').forEach(d => d.open = open); }
}, true);
document.addEventListener('input', e => { const t = e.target; if (t.dataset && t.dataset.se !== undefined && V.editUser) V.editUser[t.dataset.se] = t.value; });

/* ===== تحسين الصفحة بعد رسمها ===== */
const _render20ui = render;
render = function () {
  if (S && S.users && !INSPECTORS.slotsOk(S.users)) { INSPECTORS.ensureSlots(S.users); save(); }
  _render20ui();
  try { enhance(); } catch (err) { if (window.console) console.error(err); }
};
function enhance() {
  const root = app(); if (!root) return;
  document.body.dataset.view = V.view || ''; document.body.classList.toggle('authed', !!(S && me()));
  /* رأس الصفحة: كبير في الدخول، مختصر بعده */
  const hero = root.querySelector('.hero');
  if (hero) {
    const lo = hero.querySelector('.herologout'); if (lo) { lo.innerHTML = ICON('logout', 20); lo.setAttribute('aria-label', 'خروج'); lo.title = 'خروج'; }
    if (me()) {
      hero.classList.add('compact');
      const who = isSup() ? me().name : (whoFields().person || INSPECTORS.display(me()));
      const tx = hero.querySelector('.herotxt'); if (tx) tx.innerHTML = `<span class="ht">إدارة الفنادق</span><span class="hs">${esc(who)} · ${esc(arDate())}</span>`;
      root.querySelectorAll('.wrap > p.mut').forEach(p => { if (/^مرحباً/.test(p.textContent.trim())) p.remove(); });
    }
  }
  if (V.view === 'login' && !root.querySelector('.ver')) root.insertAdjacentHTML('beforeend', `<p class="ver mut">قوائم التحقق والتفتيش · الإصدار ${APP_VERSION}</p>`);
  if (V.view === 'home' && me() && !root.querySelector('.gatecard') && !V.locked) enhanceHome(root);
  if (V.view === 'insp') enhanceInsp(root);
  if (V.view === 'admin' || V.view === 'settings') root.querySelectorAll('.card.row[data-act="go"]').forEach(c => {
    const ic = { lists: 'list', places: 'pin', users: 'users', settings: 'sliders', facs: 'building' }[c.dataset.v]; if (ic && !c.querySelector('.cardicon')) c.insertAdjacentHTML('afterbegin', `<span class="cardicon">${ICON(ic)}</span>`);
  });
}
function enhanceHome(root) {
  const w = root.querySelector('.wrap'); if (!w) return;
  if (isSup()) {
    const today = nowParts().date; const done = S.inspections.filter(i => i.status === 'done');
    const td = done.filter(i => i.header.date === today).length; const sl = INSPECTORS.slots(S.users);
    const k = (n, l) => `<div class="stat"><b>${n}</b><span>${l}</span></div>`;
    const btn = w.querySelector('[data-act="newvenue"]');
    const strip = `<div class="stats">${k((S.facilities || []).length, 'منشآت')}${k(td, 'تفتيشات اليوم')}${k(sl.filter(u => u.assignee).length + ' من ' + sl.length, 'مفتشون مكلَّفون')}</div>`;
    w.insertAdjacentHTML('afterbegin', strip);
    if (btn) btn.classList.add('cta');
    /* بطاقة المنشأة: البدء أولاً، ثم التعيين، ثم التعديل، والحذف أخيراً بلون هادئ */
    root.querySelectorAll('[data-act="delfac2"]').forEach(del => {
      const r = del.parentElement; const order = ['openstart', 'assign', 'editfac', 'delfac2'];
      order.forEach(a => { const b = r.querySelector(`[data-act="${a}"]`); if (b) r.appendChild(b); });
      const st = r.querySelector('[data-act="openstart"]'); if (st) { st.removeAttribute('style'); st.classList.add('ok'); st.innerHTML = ICON('play', 16) + ' بدء تفتيش'; }
      const ed = r.querySelector('[data-act="editfac"]'); if (ed) ed.className = 'btn ghost sm';
      del.className = 'btn ghost danger sm';
      const cardEl = r.closest('.card'); if (cardEl) cardEl.classList.add('faccard');
    });
  } else if (typeof codeModeFor === 'function' && codeModeFor(me())) {
    const mine = S.inspections.filter(i => i.inspectorId === S.session);
    const started = mine.some(i => i.header.date === nowParts().date); const waiting = mine.filter(i => i.status === 'done' && !i.sharedAt && !i.synced).length;
    const sent = mine.some(i => i.sharedAt && i.header.date === nowParts().date);
    const st = [['كود التشغيل', true], ['اسمك', !!whoFields().person], ['التفتيش', started], ['ملف الزيارة', sent && !waiting]];
    const steps = `<div class="steps">${st.map(([l, ok], n) => `<div class="step ${ok ? 'ok' : ''}"><b>${ok ? ICON('check', 16) : n + 1}</b><span>${l}</span></div>`).join('')}</div>`;
    const chip = w.querySelector('.sesschip'); if (chip) chip.insertAdjacentHTML('afterend', steps); else w.insertAdjacentHTML('afterbegin', steps);
  }
}
function enhanceInsp(root) {
  const w = root.querySelector('.wrap'); if (!w) return; const i = cur(); if (!i) return;
  /* بيانات الزيارة مطوية في سطر واحد */
  const hc = w.firstElementChild;
  if (hc && hc.classList.contains('card') && hc.querySelector('[data-h]')) {
    const d = document.createElement('details'); d.className = 'card visit'; if (V.visitOpen) d.open = true;
    const h = i.header;
    d.innerHTML = `<summary><span class="cardicon">${ICON('building')}</span><span class="sp"><b>${esc(h.place || '')}</b><span class="mut">${esc([h.facility, h.date + ' ' + h.time, h.inspector].filter(Boolean).join(' · '))}</span></span><span class="mut edl">البيانات</span></summary>`;
    const g = hc.querySelector('.grid2'); if (g) d.appendChild(g); hc.replaceWith(d);
    d.addEventListener('toggle', () => { V.visitOpen = d.open; });
  }
  /* شريط التقدم: النسبة والتقدير وأزرار التنقل */
  const r = compute(i.snap, i.answers, i.esc); const pr = w.querySelector('.prog');
  if (pr) {
    const pct = r.total ? Math.round(r.answered / r.total * 100) : 0;
    pr.innerHTML = `<div class="row"><span class="pnum"><b>${r.answered}</b> من ${r.total} بنداً</span><span class="sp"></span>${r.answered ? `<span class="tag ${r.bandCls}">${r.score}% · ${esc(r.band)}</span>` : '<span class="mut">لم تبدأ الإجابة بعد</span>'}</div>
    <div class="pbar"><i style="width:${pct}%"></i></div>
    <div class="row progbtns"><button class="btn sm" data-act="nextq">${ICON('next', 16)} التالي غير المُجاب</button><button class="btn sm ${V.onlyOpen ? '' : 'sec'}" data-act="onlyopen">${ICON('filter', 16)} ${V.onlyOpen ? 'عرض كل البنود' : 'غير المُجاب فقط'}</button><button class="btn sm ghost" data-act="axall">فتح/طي المحاور</button></div>
    ${r.veto ? `<div class="vetomini">${ICON('alert', 16)} البوابة الحرجة مفعّلة: ${r.critFails.length} بند حرج غير مطابق</div>` : ''}`;
  }
  const lg = w.querySelector('.legend'); if (lg) lg.remove();
  w.classList.toggle('onlyopen', !!V.onlyOpen);
  w.querySelectorAll('details.axis').forEach(d => {
    const c = d.querySelector('summary .cnt'); if (!c) return; const m = /(\d+)\/(\d+)/.exec(c.textContent); if (!m) return;
    const a = +m[1], b = +m[2]; const full = b && a === b;
    c.innerHTML = `${full ? ICON('check', 16) : ''}<span>${a}/${b}</span><i class="axbar"><i style="width:${b ? a / b * 100 : 0}%"></i></i>`;
    if (full) d.classList.add('full');
  });
  w.querySelectorAll('.item').forEach(it => {
    const on = it.querySelector('.ans button.on'); if (on) it.classList.add('answered');
    const ta = it.querySelector('textarea[data-note]'); if (ta && /إلزامي/.test(ta.placeholder) && !ta.value.trim()) it.classList.add('neednote');
    it.querySelectorAll('.ans button').forEach(b => { if (!b.querySelector('small')) b.insertAdjacentHTML('beforeend', `<small>${ANS_LABEL[b.dataset.v] || ''}</small>`); });
    it.querySelectorAll('.ph label.btn').forEach(l => {
      const tn = [...l.childNodes].find(n => n.nodeType === 3 && /📷|🖼/.test(n.nodeValue)); if (!tn) return;
      const cam = /📷/.test(tn.nodeValue); tn.nodeValue = tn.nodeValue.replace(/📷|🖼️|🖼/g, '').trim();
      l.insertAdjacentHTML('afterbegin', ICON(cam ? 'camera' : 'image', 16));
    });
  });
  if (V.onlyOpen && !w.querySelector('.item:not(.answered), .item.neednote')) w.insertAdjacentHTML('beforeend', '<div class="card empty">أُجيبت كل البنود.</div>');
  const fin = w.querySelector('[data-act="tofinish"]'); if (fin) fin.classList.add('cta');
}
/* إزالة علامة الإلزام عند كتابة الملاحظة دون إعادة الرسم */
document.addEventListener('input', e => { const t = e.target; if (t.matches && t.matches('textarea[data-note]')) { const it = t.closest('.item'); if (it) it.classList.toggle('neednote', /إلزامي/.test(t.placeholder) && !t.value.trim()); } });
