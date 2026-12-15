'use strict';
/* ============================================================
   تشفير ملف الزيارة وكود التشغيل (الإصدار 1.9)
   - مكتوب بلغة JavaScript خالصة دون Web Crypto، لأن البرنامج قد يُفتح من
     الخادم على http داخل الشبكة، وهناك لا تتاح Web Crypto في المتصفح.
   - نفس الخوارزمية في server/receive.py (مكتبة Python القياسية فقط)، فيفتح
     كمبيوتر المحطة الملف دون أي برامج إضافية.
   الخوارزمية: HMAC-SHA256 في وضع العدّاد للتشفير، ثم HMAC-SHA256 للتحقق من
   سلامة الملف (تشفير ثم توقيع)، بمفتاحين مشتقين من مفتاح النقل.
   ============================================================ */
const ICRYPTO = (() => {
  const K = new Uint32Array([
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2]);
  const IV = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
  const Wb = new Uint32Array(64);

  /* ضغط كتلة واحدة (64 بايت من buf بدءاً من off) على الحالة H */
  function compress(H, buf, off) {
    for (let i = 0; i < 16; i++) { const j = off + i * 4; Wb[i] = (buf[j] << 24) | (buf[j + 1] << 16) | (buf[j + 2] << 8) | buf[j + 3]; }
    for (let i = 16; i < 64; i++) {
      const a = Wb[i - 15], b = Wb[i - 2];
      const s0 = ((a >>> 7) | (a << 25)) ^ ((a >>> 18) | (a << 14)) ^ (a >>> 3);
      const s1 = ((b >>> 17) | (b << 15)) ^ ((b >>> 19) | (b << 13)) ^ (b >>> 10);
      Wb[i] = (Wb[i - 16] + s0 + Wb[i - 7] + s1) | 0;
    }
    let a = H[0], b = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
    for (let i = 0; i < 64; i++) {
      const S1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
      const t1 = (h + S1 + ((e & f) ^ (~e & g)) + K[i] + Wb[i]) | 0;
      const S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
      const t2 = (S0 + ((a & b) ^ (a & c) ^ (b & c))) | 0;
      h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
    }
    H[0] = (H[0] + a) | 0; H[1] = (H[1] + b) | 0; H[2] = (H[2] + c) | 0; H[3] = (H[3] + d) | 0;
    H[4] = (H[4] + e) | 0; H[5] = (H[5] + f) | 0; H[6] = (H[6] + g) | 0; H[7] = (H[7] + h) | 0;
  }
  /* SHA-256 تدريجي: يبدأ من حالة محفوظة (لاستخدام HMAC بسرعة) */
  function Hasher(state, done) { this.H = new Int32Array(state || IV); this.buf = new Uint8Array(64); this.n = 0; this.len = done || 0; }
  Hasher.prototype.update = function (d) {
    let i = 0; this.len += d.length;
    if (this.n) { while (this.n < 64 && i < d.length) this.buf[this.n++] = d[i++]; if (this.n === 64) { compress(this.H, this.buf, 0); this.n = 0; } }
    for (; i + 64 <= d.length; i += 64) compress(this.H, d, i);
    while (i < d.length) this.buf[this.n++] = d[i++];
    return this;
  };
  Hasher.prototype.digest = function () {
    const bits = this.len * 8; const pad = new Uint8Array(((this.n < 56 ? 56 : 120) - this.n) + 8); pad[0] = 0x80;
    const hi = Math.floor(bits / 0x100000000), lo = bits >>> 0, L = pad.length;
    pad[L - 8] = hi >>> 24; pad[L - 7] = hi >>> 16; pad[L - 6] = hi >>> 8; pad[L - 5] = hi;
    pad[L - 4] = lo >>> 24; pad[L - 3] = lo >>> 16; pad[L - 2] = lo >>> 8; pad[L - 1] = lo;
    const keep = this.len; this.update(pad); this.len = keep;
    const out = new Uint8Array(32);
    for (let i = 0; i < 8; i++) { out[i * 4] = this.H[i] >>> 24; out[i * 4 + 1] = this.H[i] >>> 16; out[i * 4 + 2] = this.H[i] >>> 8; out[i * 4 + 3] = this.H[i]; }
    return out;
  };
  const sha256 = d => new Hasher().update(d).digest();

  /* HMAC بحالتين محسوبتين مسبقاً (داخلية وخارجية) */
  function hmacKey(key) {
    if (key.length > 64) key = sha256(key);
    const ip = new Uint8Array(64), op = new Uint8Array(64);
    for (let i = 0; i < 64; i++) { const k = key[i] || 0; ip[i] = k ^ 0x36; op[i] = k ^ 0x5c; }
    const hi = new Hasher().update(ip), ho = new Hasher().update(op);
    return { i: Int32Array.from(hi.H), o: Int32Array.from(ho.H) };
  }
  function hmacStart(hk) { return new Hasher(hk.i, 64); }
  function hmacEnd(hk, inner) { return new Hasher(hk.o, 64).update(inner.digest()).digest(); }
  function hmac(key, msg) { const hk = hmacKey(key); return hmacEnd(hk, hmacStart(hk).update(msg)); }

  /* ===== تحويلات ===== */
  const te = new TextEncoder(), td = new TextDecoder();
  const utf8 = s => te.encode(s);
  const hex = b => Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
  const unhex = s => new Uint8Array((String(s).match(/../g) || []).map(h => parseInt(h, 16)));
  function b64(b) { let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); }
  function unb64(s) { const r = atob(s); const b = new Uint8Array(r.length); for (let i = 0; i < r.length; i++) b[i] = r.charCodeAt(i); return b; }
  function rand(n) { const b = new Uint8Array(n); crypto.getRandomValues(b); return b; }
  function concat(...parts) { const L = parts.reduce((n, p) => n + p.length, 0); const o = new Uint8Array(L); let k = 0; parts.forEach(p => { o.set(p, k); k += p.length; }); return o; }
  function eq(a, b) { if (a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a[i] ^ b[i]; return d === 0; }

  /* ===== التشفير ===== */
  const TAG = utf8('inspect-enc/v1');
  const subKeys = key => ({ enc: hmac(key, utf8('enc')), mac: hmac(key, utf8('mac')) });
  const keyId = key => hex(sha256(concat(utf8('kid'), key))).slice(0, 8);
  function xorStream(encKey, nonce, data) {
    const hk = hmacKey(encKey); const out = new Uint8Array(data.length); const blk = new Uint8Array(24); blk.set(nonce, 0);
    for (let off = 0, ctr = 0; off < data.length; off += 32, ctr++) {
      const hi = Math.floor(ctr / 0x100000000), lo = ctr >>> 0;
      blk[16] = hi >>> 24; blk[17] = hi >>> 16; blk[18] = hi >>> 8; blk[19] = hi; blk[20] = lo >>> 24; blk[21] = lo >>> 16; blk[22] = lo >>> 8; blk[23] = lo;
      const ks = hmacEnd(hk, hmacStart(hk).update(blk));
      const n = Math.min(32, data.length - off);
      for (let i = 0; i < n; i++) out[off + i] = data[off + i] ^ ks[i];
    }
    return out;
  }
  function macOf(macKey, kid, nonce, ct) { const hk = hmacKey(macKey); return hmacEnd(hk, hmacStart(hk).update(TAG).update(utf8(kid)).update(nonce).update(ct)); }
  /* يعيد نص JSON لملف مشفّر من كائن */
  function seal(keyHex, obj, meta) {
    const key = unhex(keyHex); const sk = subKeys(key); const kid = keyId(key); const nonce = rand(16);
    const ct = xorStream(sk.enc, nonce, utf8(JSON.stringify(obj)));
    return JSON.stringify({ app: 'inspect-enc', v: 1, kid, n: b64(nonce), ct: b64(ct), mac: b64(macOf(sk.mac, kid, nonce, ct)), meta: meta || {} });
  }
  /* يفك الملف ويتحقق منه، ويرمي خطأً واضحاً بالعربية عند أي مشكلة */
  function open(keyHex, env) {
    if (typeof env === 'string') env = JSON.parse(env);
    if (!env || env.app !== 'inspect-enc' || env.v !== 1) throw new Error('ليس ملف زيارة مشفّراً');
    const key = unhex(keyHex); if (env.kid !== keyId(key)) throw new Error('الملف مشفّر بمفتاح نقل مختلف عن مفتاح هذا الجهاز');
    const sk = subKeys(key); const nonce = unb64(env.n); const ct = unb64(env.ct);
    if (!eq(macOf(sk.mac, env.kid, nonce, ct), unb64(env.mac))) throw new Error('الملف تالف أو عُدّل بعد إرساله');
    return JSON.parse(td.decode(xorStream(sk.enc, nonce, ct)));
  }

  /* ===== كود التشغيل: 6 أرقام من المفتاح السري للمفتش ورقم الفترة (كل 10 دقائق) ===== */
  const STEP_MS = 10 * 60 * 1000;
  function code(secretHex, userId, step) {
    const d = hmac(unhex(secretHex), utf8(String(userId) + '|' + step));
    const o = d[31] & 15;
    const bin = ((d[o] & 0x7f) << 24) | (d[o + 1] << 16) | (d[o + 2] << 8) | d[o + 3];
    return String(bin % 1000000).padStart(6, '0');
  }

  return { sha256, hmac, hex, unhex, utf8, b64, unb64, rand, seal, open, keyId, code, STEP_MS, newKey: () => hex(rand(32)), newSecret: () => hex(rand(20)) };
})();
if (typeof module !== 'undefined' && module.exports) module.exports = ICRYPTO;
