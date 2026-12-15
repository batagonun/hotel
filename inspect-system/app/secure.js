'use strict';
/* ============================================================
   الإصدار 1.9: ملف الزيارة المشفّر وكود التشغيل
   يُحمَّل بعد كل الملفات (يحتاج crypto.js) ويضيف:
   1) كود تشغيل من 6 أرقام للمفتش: يصدره المشرف من تطبيقه، ويبلّغه للمفتش
      شفهياً، فيكتبه مكان الرمز السري. يُتحقق منه على الهاتف دون إنترنت،
      ويشغّل البرنامج 6 ساعات (قابلة للضبط) من وقت إدخاله.
   2) ملف زيارة مشفّر يرسله المفتش للمشرف على واتساب، والمشرف يفتحه في
      تطبيقه ثم يحوّله لكمبيوتر المحطة، وهناك يفكه برنامج الاستلام.
   هاتف المفتش لا يتصل بكمبيوتر الإدارة إطلاقاً: الإعدادات ومفتاح الكود والمفتاح
   العام للنقل داخل ملف التطبيق نفسه (bundle.js من server/prepare_apk.py).
   المفتاح الخاص الذي يفك الملفات على كمبيوتر الإدارة وهاتف المشرف فقط.
   ============================================================ */
const AC = {
  ACCEPT_BACK: 3,          // يُقبل الكود حتى 3 فترات (30-40 دقيقة) بعد إصداره
  ACCEPT_AHEAD: 1,         // وفترة واحدة قبلها، لفرق بسيط بين ساعتي الهاتفين
  MAX_FAILS: 5,            // محاولات خاطئة قبل قفل الإدخال
  FAIL_LOCK_MS: 15 * 60 * 1000,
  CLOCK_SLACK_MS: 5 * 60 * 1000, // رجوع الساعة أكثر من 5 دقائق يُعدّ ترجيعاً
};
const TR = () => S.transfer || null;                       // إعدادات الكود (تنتقل مع الإعدادات وفي ملف التطبيق)
const transferOn = () => !!(TR() && TR().codeKey);         // مفعّل من إعدادات المشرف
const canSeal = () => !!(S.transferPub && S.transferPub.n);   // المفتاح العام: يشفّر فقط
const canOpen = () => !!(S.transferPriv && S.transferPriv.d); // المفتاح الخاص: هاتف المشرف وكمبيوتر الإدارة
const codeHours = () => { const h = +((TR() || {}).hours); return h > 0 ? h : 6; };
const codeModeFor = u => !!(u && u.role !== 'supervisor' && TR() && TR().codeMode && TR().codeKey);
/* نسخة المفتش كاملة: مع كود التشغيل يرى كل الأماكن ويختار القوائم بنفسه */
function accessFull() { return !!(TR() && TR().codeMode && me() && codeModeFor(me())); }
const acS = () => (S.access = S.access || { sess: null, used: {}, fails: { n: 0, until: 0 }, maxSeen: 0 });

/* ===== ساعة الهاتف: لا يُقبل ترجيعها ===== */
function clockBack() { return Date.now() < acS().maxSeen - AC.CLOCK_SLACK_MS; }
function nowSafe() { return Math.max(Date.now(), acS().maxSeen || 0); }
function tickClock() {
  const a = acS(); if (clockBack()) return false;
  if (Date.now() > a.maxSeen) { const big = Date.now() - a.maxSeen > 60000; a.maxSeen = Date.now(); if (big) save(); }
  return true;
}
const hm = t => { const d = new Date(t); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };

/* ===== التحقق من الكود =====
   us: مستخدم واحد (شاشة القفل) أو قائمة المفتشين المفعّل لهم الكود (شاشة الدخول التي لا تحدد المستخدم) */
function verifyCode(us, raw) {
  us = (Array.isArray(us) ? us : [us]).filter(codeModeFor);
  const a = acS();
  if (clockBack()) return { err: 'ساعة الهاتف رجعت إلى وقت أقدم مما سجّله البرنامج. اضبط التاريخ والوقت على «تلقائي» ثم أعد المحاولة.' };
  if (a.fails.until > nowSafe()) return { err: `أُوقف إدخال الكود بعد ${AC.MAX_FAILS} محاولات خاطئة. أعد المحاولة بعد ${hm(a.fails.until)}.` };
  const c = normPin(raw);
  if (!/^\d{6}$/.test(c)) return { err: 'كود التشغيل 6 أرقام' };
  const cur = Math.floor(Date.now() / ICRYPTO.STEP_MS); let step = null, u = null;
  for (let s = cur + AC.ACCEPT_AHEAD; s >= cur - AC.ACCEPT_BACK && step === null; s--) for (const x of us) if (ICRYPTO.code(TR().codeKey, x.id, s) === c) { step = s; u = x; break; }
  if (step === null) {
    a.fails.n = (a.fails.n || 0) + 1;
    if (a.fails.n >= AC.MAX_FAILS) { a.fails = { n: 0, until: nowSafe() + AC.FAIL_LOCK_MS }; save(); return { err: `كود غير صحيح. أُوقف الإدخال حتى ${hm(a.fails.until)}.` }; }
    save(); return { err: `كود غير صحيح أو انتهت مهلة إدخاله (متبقٍ ${AC.MAX_FAILS - a.fails.n} محاولات)` };
  }
  const used = a.used[u.id];
  if (used && step < used.step) return { err: 'هذا كود أقدم من آخر كود استُخدم. اطلب كوداً جديداً من المشرف.' };
  let exp;
  if (used && step === used.step) { exp = used.exp; if (nowSafe() >= exp) return { err: 'انتهت مدة هذا الكود. اطلب كوداً جديداً من المشرف.' }; }
  else exp = nowSafe() + codeHours() * 3600 * 1000;
  a.used[u.id] = { step, exp };
  a.fails = { n: 0, until: 0 };
  a.sess = { id: u.id.slice(-4) + '-' + step, uid: u.id, step, at: nowSafe(), exp };
  return { ok: true, user: u };
}
function needsLock() {
  const u = me(); if (!codeModeFor(u)) return false;
  const s = acS().sess; if (!s || s.uid !== u.id) return true;
  return clockBack() || nowSafe() >= s.exp;
}

/* ===== شاشة الدخول ===== */
const codeUsers = () => S.users.filter(codeModeFor);
const _viewLogin19 = viewLogin;
viewLogin = function () {
  const h = _viewLogin19(); if (!codeUsers().length) return h;
  return h.replace(/(<label class="f"[^>]*>)رمز التحقق(<\/label>)/, '$1رمز التحقق (المفتش يكتب كود التشغيل من المشرف)$2')
    .replace(/placeholder="اكتب رمز الدخول الخاص بك"/, 'placeholder="رمز الدخول أو كود التشغيل"');
};
function viewLock() {
  const u = me(); const s = acS().sess; const expired = s && s.uid === u.id;
  const drafts = S.inspections.filter(i => i.inspectorId === u.id && i.status === 'draft').length;
  return `<div class="wrap" style="padding-top:10vh"><div class="card">
  <h2 style="font-size:20px">${expired ? 'انتهت مدة كود التشغيل' : 'كود التشغيل'}</h2>
  <p class="mut">${esc(u.name)}: اطلب كوداً جديداً من المشرف واكتبه هنا.${drafts ? ` التفتيش الجاري محفوظ على الهاتف (${drafts} قائمة)، ويكمل من حيث توقفت.` : ''}</p>
  ${clockBack() ? '<p style="color:var(--bad)">ساعة الهاتف رجعت إلى وقت أقدم مما سجّله البرنامج. اضبط التاريخ والوقت على «تلقائي».</p>' : ''}
  <label class="f">كود التشغيل</label><input type="password" id="uc" inputmode="numeric" autocomplete="off" maxlength="12" placeholder="000000">
  <button class="btn block" style="margin-top:14px" data-act="unlock">متابعة</button>
  <button class="btn sec block" style="margin-top:8px" data-act="logout">دخول بمستخدم آخر</button></div></div>`;
}

/* ===== العرض: القفل، وبطاقات المشرف والمفتش ===== */
const _render19 = render;
render = function () {
  tickClock();
  if (V.view !== 'login' && needsLock()) { app().innerHTML = viewLock(); window.scrollTo(0, 0); V.locked = true; return; }
  V.locked = false;
  _render19();
  if (V.view === 'home' && me()) {
    const w = app().querySelector('.wrap'); if (!w) return;
    if (isSup() && transferOn()) w.insertAdjacentHTML('afterbegin', codeCard());
    else if (codeModeFor(me()) && acS().sess) w.insertAdjacentHTML('afterbegin', `<div class="card" style="padding:10px 14px"><span class="mut">كود التشغيل صالح حتى ${hm(acS().sess.exp)}</span></div>`);
  }
  if (V.view === 'inspections' && isSup() && transferOn()) {
    app().querySelectorAll('[data-act="delids"]').forEach(b => b.insertAdjacentHTML('beforebegin', `<button class="btn sm sec" data-act="share" data-ids="${esc(b.dataset.ids)}">إرسال للمحطة</button>`));
  }
};

/* بطاقة المشرف: إصدار كود لمفتش */
function codeCard() {
  const ins = S.users.filter(u => u.role !== 'supervisor'); if (!ins.length || !TR().codeMode) return '';
  const k = V.code && ins.some(u => u.id === V.code.uid) ? V.code : null;
  const live = k && Math.floor(Date.now() / ICRYPTO.STEP_MS) <= k.step + AC.ACCEPT_BACK;
  return `<div class="card" style="border:2px solid var(--pri)"><h3>كود تشغيل لمفتش</h3>
  <div class="row"><select id="cu" style="flex:1">${ins.map(u => `<option value="${u.id}" ${k && k.uid === u.id ? 'selected' : ''}>${esc(u.name)}</option>`).join('')}</select>
  <button class="btn sm" data-act="mkcode">إصدار كود</button></div>
  ${live ? `<div style="font-size:34px;font-weight:800;letter-spacing:8px;text-align:center;margin:12px 0" dir="ltr">${k.code.slice(0, 3)} ${k.code.slice(3)}</div>
  <p class="mut" style="margin:0">لـ ${esc((S.users.find(u => u.id === k.uid) || {}).name)}: يُكتب قبل ${hm((k.step + AC.ACCEPT_BACK + 1) * ICRYPTO.STEP_MS)}، ويشغّل البرنامج ${codeHours()} ساعات من وقت كتابته.</p>
  ${S.bundleRev !== undefined && !(S.bundleUsers || []).includes(k.uid) && S.bundleUsers ? '<p class="mut" style="color:var(--bad);margin:6px 0 0">هذا المفتش ليس في ملف التطبيق الحالي: جهّز ملف التطبيق من جديد وأرسله له.</p>' : ''}` : ''}</div>`;
}

/* ===== الأحداث ===== */
document.addEventListener('click', async e => {
  const t = e.target.closest('[data-act]'); if (!t) return; const a = t.dataset.act;
  if (a === 'login') {
    e.stopImmediatePropagation();
    const val = ($('#lp') || {}).value; const code = normPin(val);
    /* 1) الرمز السري كما في الإصدار السابق، لمن ليس مفعّلاً له الكود (المشرف دائماً) */
    const pu = code && S.users.find(x => normPin(x.pin) === code && !codeModeFor(x));
    if (pu) { S.session = pu.id; await save(); V.view = 'home'; render(); return; }
    /* 2) كود التشغيل: الكود نفسه يحدد المفتش */
    if (codeUsers().length && /^\d{6}$/.test(code)) {
      const r = verifyCode(codeUsers(), code);
      if (!r.ok) { await save(); return toast(r.err); }
      S.session = r.user.id; await save(); V.view = 'home'; render(); return;
    }
    toast(codeModeFor(S.users.find(x => normPin(x.pin) === code)) ? 'المفتش يدخل بكود التشغيل الذي يبلّغه به المشرف، لا برمزه السري' : 'رمز التحقق غير صحيح');
  } else if (a === 'unlock') {
    e.stopImmediatePropagation();
    const r = verifyCode(me(), ($('#uc') || {}).value);
    if (!r.ok) { await save(); return toast(r.err); }
    await save(); toast(`تم. البرنامج يعمل حتى ${hm(acS().sess.exp)}`); render();
  } else if (a === 'mkcode') {
    e.stopImmediatePropagation();
    if (!isSup() || !transferOn()) return;
    const u = S.users.find(x => x.id === ($('#cu') || {}).value); if (!u) return;
    const step = Math.floor(Date.now() / ICRYPTO.STEP_MS);
    V.code = { uid: u.id, step, code: ICRYPTO.code(TR().codeKey, u.id, step) }; rerender();
  } else if (a === 'tr_on') {
    e.stopImmediatePropagation();
    if (!isSup()) return;
    if (!confirm('تفعيل النقل المشفّر وكود التشغيل للمفتشين؟\nبعد التفعيل يدخل المفتش بكود من المشرف بدل رمزه السري. ثم يُجهَّز ملف التطبيق على كمبيوتر الإدارة ويُرسل للمفتشين على واتساب.')) return;
    S.transfer = Object.assign({ hours: 6 }, S.transfer || {}, { codeKey: (TR() || {}).codeKey || ICRYPTO.newKey(), codeMode: true });
    await save(); toast('تم التفعيل. يُرفع للخادم مع المزامنة التالية'); render();
  } else if (a === 'tr_code') {
    e.stopImmediatePropagation();
    if (!isSup() || !transferOn()) return;
    S.transfer.codeMode = !S.transfer.codeMode; await save(); render();
  } else if (a === 'tr_rekey') {
    e.stopImmediatePropagation();
    if (!isSup() || !transferOn()) return;
    if (!confirm('إنشاء مفتاح كود جديد؟\nتتوقف أكواد ملف التطبيق الحالي عند المفتشين حتى يصلهم ملف تطبيق جديد يُجهَّز بعد هذا التغيير.')) return;
    S.transfer.codeKey = ICRYPTO.newKey(); await save(); toast('تم. جهّز ملف التطبيق من جديد وأرسله للمفتشين'); render();
  } else if (a === 'tr_hours') {
    e.stopImmediatePropagation();
    if (!isSup() || !transferOn()) return;
    const h = parseFloat(normPin(($('#tr_h') || {}).value).replace(',', '.'));
    if (!(h > 0 && h <= 24)) return toast('المدة بين 0.1 و24 ساعة');
    S.transfer.hours = h; await save(); toast('تم الحفظ'); render();
  }
}, true);

/* ===== الإعدادات: بطاقة النقل والكود للمشرف ===== */
const _viewSettings19 = viewSettings;
viewSettings = function () {
  const h = _viewSettings19(); if (!isSup()) return h;
  const t = TR();
  const card = transferOn()
    ? `<div class="card"><h3>النقل المشفّر وكود التشغيل</h3>
      <p class="mut" style="margin:0 0 8px">مفعّل. ${canSeal() ? `رقم مفتاح النقل: <b dir="ltr">${esc(S.transferPub.kid || ICRYPTO.keyId(S.transferPub))}</b>.` : 'مفتاح النقل يُنشأ على كمبيوتر الإدارة مع المزامنة التالية.'}${canOpen() ? '' : ' فتح ملفات الزيارة على هذا الجهاز يحتاج اتصاله بخادم الإدارة مرة واحدة.'}</p>
      <p class="mut" style="margin:0 0 8px">بعد أي تعديل في القوائم أو الأماكن أو المفتشين أو مدة الكود: جهّز ملف التطبيق من جديد على كمبيوتر الإدارة وأرسله للمفتشين.</p>
      <div class="row"><span class="sp">كود التشغيل للمفتشين: <b>${t.codeMode ? 'مفعّل' : 'موقوف'}</b></span><button class="btn sec sm" data-act="tr_code">${t.codeMode ? 'إيقاف' : 'تفعيل'}</button></div>
      <div class="row" style="margin-top:8px"><label class="sp">مدة الكود (ساعات)</label><input type="text" id="tr_h" inputmode="decimal" value="${esc(codeHours())}" style="width:80px"><button class="btn sec sm" data-act="tr_hours">حفظ</button></div>
      <div class="row" style="margin-top:8px"><span class="sp mut">إن تسرّب ملف التطبيق لغير المفتشين</span><button class="btn sec sm" data-act="tr_rekey">مفتاح كود جديد</button></div>
      <p class="mut" style="margin:6px 0 0">للتجربة يمكن ضبطها على 0.1 (6 دقائق) ثم إرجاعها إلى 6. المدة الجديدة تصل للمفتشين مع ملف التطبيق التالي.</p></div>`
    : `<div class="card"><h3>النقل المشفّر وكود التشغيل</h3><p class="mut" style="margin:0 0 8px">يرسل المفتش ملف الزيارة مشفّراً على واتساب، ويدخل بكود من 6 أرقام يصدره المشرف ويعمل 6 ساعات. هاتف المفتش لا يتصل بالإدارة: كل ما يحتاجه داخل ملف التطبيق.</p>
      <button class="btn block" data-act="tr_on">تفعيل</button></div>`;
  return h.replace(/(<div class="card"><h3>نسخة احتياطية<\/h3>)/, card + '$1');
};

/* ===== تسجيل جلسة الكود على كل تفتيش ===== */
const _dbSet19 = DB.set;
DB.set = function (k, v) {
  if (k === 'state' && S && S.session && S.access && S.access.sess && S.access.sess.uid === S.session && codeModeFor(me())) {
    const s = S.access.sess; const tag = { id: s.id, at: s.at, exp: s.exp };
    S.inspections.forEach(i => {
      if (i.inspectorId !== S.session) return;
      if (i.status !== 'draft' && !(i.status === 'done' && (i.finishedAt || 0) >= s.at)) return;
      i.codeSessions = i.codeSessions || [];
      if (!i.codeSessions.some(x => x.id === s.id)) i.codeSessions.push(tag);
    });
  }
  return _dbSet19.call(DB, k, v);
};

/* ===== ملف الزيارة المشفّر ===== */
const _share18 = shareInspections;
shareInspections = async function (ids) {
  if (!canSeal()) return _share18(ids);
  const arr = S.inspections.filter(i => ids.includes(i.id) && i.status === 'done');
  if (!arr.length) { toast('لا توجد تفتيشات مكتملة للمشاركة'); return; }
  const payload = { app: 'inspect', v: 1, exportedAt: Date.now(), by: me().name, inspections: arr.map(i => { const x = clone(i); delete x.synced; delete x.sharedAt; return x; }) };
  let text; try { text = ICRYPTO.seal(S.transferPub, payload, { count: arr.length, exportedAt: payload.exportedAt }); } catch (e) { toast('تعذر تشفير الملف: ' + e.message); return; }
  const name = ('زيارة_' + arr[0].header.place + '_' + arr[0].header.date + '_' + hm(Date.now()).replace(':', '') + '.json').replace(/[\\/:*?"<>|\s]+/g, '_');
  const file = new File([text], name, { type: 'application/json' });
  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    try { await navigator.share({ files: [file], title: name }); await markShared(arr); return; } catch (e) { if (e && e.name === 'AbortError') return; }
  }
  const a = document.createElement('a'); a.href = URL.createObjectURL(file); a.download = name; document.body.appendChild(a); a.click(); a.remove();
  await markShared(arr);
  toast(isSup() ? 'حُفظ الملف المشفّر في التنزيلات: أرسله لكمبيوتر المحطة على واتساب' : 'حُفظ الملف المشفّر في التنزيلات: أرسله للمشرف على واتساب');
};
const _import18 = importFiles;
importFiles = async function (files) {
  if (!isSup()) { toast('الاستيراد متاح للمشرف فقط'); return; }
  const out = []; let bad = 0, why = '';
  for (const f of files) {
    let txt; try { txt = await f.text(); } catch (e) { bad++; continue; }
    let j = null; try { j = JSON.parse(txt); } catch (e) {}
    if (j && j.app === 'inspect-enc') {
      if (!canOpen()) { why = 'هذا ملف مشفّر، ويُفتح على كمبيوتر الإدارة أو على هاتف مشرف متصل بالإدارة'; bad++; continue; }
      try { out.push(new File([JSON.stringify(ICRYPTO.open(S.transferPriv, j))], f.name, { type: 'application/json' })); }
      catch (e) { why = f.name + ': ' + e.message; bad++; }
    } else out.push(f);
  }
  if (out.length) { await _import18(out); if (why) setTimeout(() => toast('تُجوهل ملف: ' + why), 2600); }
  else if (bad) toast(why || 'لم يُستورد أي ملف');
};

/* بطاقة الإرسال في رئيسية المفتش: الإرسال على واتساب */
const _sendCard18 = sendCard;
sendCard = function (mine) {
  if (!canSeal()) return _sendCard18(mine);
  const waiting = mine.filter(i => i.status === 'done' && !i.synced);
  if (!waiting.length) return '';
  const fresh = waiting.filter(i => !i.sharedAt);
  return `<div class="card" style="border:2px solid var(--pri)"><h3>تفتيشات جاهزة للإرسال (${fresh.length})</h3>
  <p class="mut" style="margin:0 0 8px">يُحفظ ملف واحد مشفّر للزيارة في التنزيلات، ترسله للمشرف على واتساب.</p>
  ${fresh.length ? `<button class="btn block" data-act="share" data-ids="${fresh.map(i => i.id).join(',')}">ملف الزيارة للمشرف (${fresh.length})</button>` : ''}
  ${waiting.length > fresh.length ? `<div class="row" style="margin-top:8px"><span class="mut sp">أُرسل ملفها من قبل: ${waiting.length - fresh.length}</span><button class="btn sec sm" data-act="share" data-ids="${waiting.filter(i => i.sharedAt).map(i => i.id).join(',')}">إعادة الإرسال</button></div>` : ''}</div>`;
};
const _inspHome18 = viewInspHome;
viewInspHome = function () { const h = _inspHome18(); return accessFull() ? h.replace(/أماكن التفتيش المعيّنة لك/g, 'أماكن التفتيش') : h; };

/* ===== المؤقت: قفل البرنامج عند انتهاء المدة ===== */
setInterval(() => { if (!S) return; tickClock(); if (V.view !== 'login' && needsLock() && !V.locked) render(); }, 20000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && S && V.view !== 'login' && needsLock() && !V.locked) render(); });

/* ===== ملف التطبيق: الإعدادات والمفاتيح دون اتصال بالإدارة ===== */
function applyBundle() {
  const B = window.INSPECT_BUNDLE; if (!B || !B.config || !S) return false;
  const y = S.sync || {};
  if (B.transferPub && !canSeal()) S.transferPub = B.transferPub;
  if ((B.rev || 0) <= (S.bundleRev || 0) || (B.rev || 0) < (y.rev || 0) || y.dirty) return false;
  /* رمز المشرف لا يأتي في الملف: يبقى ما على هاتف مشرف سبق ربطه بالخادم، أما الهاتف الجديد فلا يأخذ رموز البيانات الأولية */
  const pins = {}; if ((y.rev || 0) > 0) (S.users || []).forEach(u => { if (u.pin) pins[u.id] = u.pin; });
  const c = B.config;
  ['lists', 'places', 'users', 'facilities'].forEach(k => { if (c[k]) S[k] = JSON.parse(JSON.stringify(c[k])); });
  S.facDeleted = !!c.facDeleted; if (c.facility) S.settings.facility = c.facility; if (c.heroImg) S.settings.heroImg = c.heroImg;
  S.users.forEach(u => { if (!u.pin && pins[u.id]) u.pin = pins[u.id]; });
  if (c.transfer) S.transfer = c.transfer;
  if (B.transferPub) S.transferPub = B.transferPub;
  S.bundleRev = B.rev || 0; S.bundleUsers = S.users.map(u => u.id);
  if (S.sync && S.sync.rev !== undefined) { S.sync.rev = Math.max(S.sync.rev || 0, S.bundleRev); S.sync.hash = cfgHash(); }
  if (S.session && !S.users.some(u => u.id === S.session)) S.session = null;
  return true;
}
const _migrate19 = migrate;
migrate = function () { const r = _migrate19.apply(this, arguments); applyBundle(); return r; };

/* المفتاح العام والخاص من خادم الإدارة (الخاص لجلسة المشرف فقط، ولا يدخل في الإعدادات المتزامنة) */
const _api19 = api;
api = async function () {
  const j = await _api19.apply(this, arguments);
  if (j && S) {
    let ch = false;
    if (j.transferPub && (!S.transferPub || S.transferPub.n !== j.transferPub.n)) { S.transferPub = j.transferPub; ch = true; }
    if (j.transferPriv && (!S.transferPriv || S.transferPriv.d !== j.transferPriv.d)) { S.transferPriv = j.transferPriv; ch = true; }
    if (ch) save();
  }
  return j;
};

/* هاتف المفتش لا يتصل بالإدارة: تختفي بطاقة الاتصال عنه، ويبقى لهاتف المشرف رابط صغير في شاشة الدخول */
const _connCard19 = connCard;
connCard = function () {
  if (isPC() || !TR() || !TR().codeMode) return _connCard19();
  if (me()) return isSup() ? _connCard19() : '';
  return `<details class="card"><summary class="mut">ربط هاتف المشرف بخادم الإدارة</summary>${_connCard19().replace(/^<div class="card">/, '<div>')}</details>`;
};
