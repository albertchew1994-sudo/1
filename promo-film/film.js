'use strict';
// Albert Chew Consultancy — brand film engine.
// One deterministic function, renderAt(t), draws any moment of the film.
// ?w=1920&h=1080 → 16:9 master   ·   ?w=1080&h=1920 → 9:16 social cut
(() => {
const Q = new URLSearchParams(location.search);
const W = +(Q.get('w') || 1920), H = +(Q.get('h') || 1080);
const P = H > W, U = Math.min(W, H) / 1080, cx = W / 2, cy = H / 2;
const MX = P ? 80 * U : 150 * U;            // side margin
const DUR = 80;
const cv = document.getElementById('c'); cv.width = W; cv.height = H;
const MAIN = cv.getContext('2d', { alpha: false });
let X = MAIN;

// ───────── palette ─────────
const C = {
  paper: '#F4F0E7', ink: '#15213B', ink2: '#3D4A63', mute: '#7F8898',
  gold: '#B48C50', goldD: '#8A672F', goldL: '#D6B67E', clay: '#B4553A',
  navy: '#0D182C', ivory: '#F1ECE1',
};
const rgba = (hex, a) => { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`; };
const mixHex = (h1, h2, t) => { const a = parseInt(h1.slice(1), 16), b = parseInt(h2.slice(1), 16);
  const r = Math.round(lerp(a >> 16, b >> 16, t)), g = Math.round(lerp((a >> 8) & 255, (b >> 8) & 255, t)), bl = Math.round(lerp(a & 255, b & 255, t));
  return `rgb(${r},${g},${bl})`; };

// ───────── type ─────────
const F = {
  serif: (s, w = 500, it = false) => `${it ? 'italic ' : ''}${w} ${s}px "Newsreader","Noto Serif SC",serif`,
  zh: (s, w = 700) => `${w} ${s}px "Noto Serif SC","Newsreader",serif`,
  sans: (s, w = 500) => `${w} ${s}px "Inter Tight","Noto Sans SC",sans-serif`,
  zhs: (s, w = 400) => `${w} ${s}px "Noto Sans SC","Inter Tight",sans-serif`,
  mono: (s, w = 400) => `${w} ${s}px "JetBrains Mono","Noto Sans SC",monospace`,
};

// ───────── math ─────────
function lerp(a, b, t) { return a + (b - a) * t; }
const cl = (v, a = 0, b = 1) => v < a ? a : v > b ? b : v;
const inv = (a, b, v) => cl((v - a) / (b - a));
const E = {
  o3: t => 1 - (1 - t) ** 3, o4: t => 1 - (1 - t) ** 4, o5: t => 1 - (1 - t) ** 5,
  ox: t => t >= 1 ? 1 : 1 - 2 ** (-10 * t),
  i3: t => t * t * t, i2: t => t * t,
  io3: t => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2,
  io5: t => t < .5 ? 16 * t ** 5 : 1 - (-2 * t + 2) ** 5 / 2,
  back: t => { const c1 = 1.25, c3 = c1 + 1; return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2; },
};
const seg = (t, a, b, e = E.o5) => e(inv(a, b, t));
function rng(seed) { let a = seed >>> 0; return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
// small type grows for legibility; much more in the 9:16 phone cut
const ss = n => n * U * (n < 30 ? (P ? 1.42 : 1.12) : 1);
const fmt = n => Math.round(n).toLocaleString('en-US');

// ───────── measurement ─────────
const MC = new Map();
const MCTX = document.createElement('canvas').getContext('2d'); // measuring never touches drawing state
function mw(font, ls, s) {
  const k = font + '|' + ls + '|' + s; let v = MC.get(k);
  if (v === undefined) { MCTX.font = font; MCTX.letterSpacing = ls + 'px'; v = MCTX.measureText(s).width; MC.set(k, v); }
  return v;
}
// largest size ≤ s at which text fits maxW
function fit(fontFn, s, text, maxW, ls = 0) { const w = mw(fontFn(s), ls * s, text); return w > maxW ? s * maxW / w : s; }

// split into animation units: each CJK glyph alone, Latin by word
function units(s) {
  const out = []; let buf = '', bi = 0, idx = 0;
  for (const ch of Array.from(s)) {
    const cjk = /[　-〿㐀-鿿＀-￯]/.test(ch);
    if (cjk) { if (buf) { out.push([bi, buf]); buf = ''; } out.push([idx, ch]); }
    else { if (!buf) bi = idx; buf += ch; if (ch === ' ') { out.push([bi, buf]); buf = ''; } }
    idx += ch.length;
  }
  if (buf) out.push([bi, buf]);
  return out;
}

// ───────── primitives (all respect current globalAlpha) ─────────
function txt(s, x, y, o) {
  X.save();
  X.font = o.font; X.fillStyle = o.c || C.ink; X.globalAlpha *= (o.a ?? 1);
  X.textAlign = o.al || 'left'; X.textBaseline = 'alphabetic';
  X.letterSpacing = (o.ls || 0) + 'px';
  if (o.blur > 0.25) X.filter = `blur(${o.blur.toFixed(2)}px)`;
  X.fillText(s, x, y);
  X.restore();
}
// Animated text. o: font, sz, c, al, ls, t0 (in), st (stagger), du, rise, blur, t1 (out), du1
function at(s, x, y, t, o) {
  const t0 = o.t0, st = o.st ?? 0.04, du = o.du ?? 0.9, sz = o.sz;
  const rise = (o.rise ?? 0.32) * sz, bl = (o.blur ?? 0.10) * sz, ls = o.ls || 0;
  if (t < t0) return;
  if (o.t1 != null && t > o.t1 + (o.du1 ?? 0.6) + 0.01) return;
  const total = mw(o.font, ls, s) - ls;
  const x0 = o.al === 'center' ? x - total / 2 : o.al === 'right' ? x - total : x;
  const us = units(s), ease = o.ease || E.o5;
  X.save();
  X.font = o.font; X.letterSpacing = ls + 'px'; X.textAlign = 'left'; X.textBaseline = 'alphabetic';
  X.fillStyle = o.c || C.ink;
  const base = X.globalAlpha * (o.a ?? 1);
  for (let i = 0; i < us.length; i++) {
    const [k, u] = us[i];
    const p = ease(inv(t0 + i * st, t0 + i * st + du, t));
    if (p <= 0) continue;
    let a = p, dy = (1 - p) * rise, b = (1 - p) * bl;
    if (o.t1 != null) {
      const q = E.i2(inv(o.t1 + i * (o.st1 ?? 0.012), o.t1 + i * (o.st1 ?? 0.012) + (o.du1 ?? 0.6), t));
      a *= 1 - q; dy -= q * rise * 0.7; b += q * bl * 1.2;
    }
    if (a < 0.003) continue;
    X.globalAlpha = base * a;
    X.filter = b > 0.3 ? `blur(${b.toFixed(2)}px)` : 'none';
    X.fillText(u, x0 + mw(o.font, ls, s.slice(0, k + u.length)) - mw(o.font, ls, u), y + dy); // right-align to prefix end (CJK punctuation squeeze)
  }
  X.restore();
}
// bilingual title: big Chinese line + English line underneath
function bi(zh, en, x, y, t, o) {
  const al = o.al || 'left';
  const zs = o.zs, es = o.es || Math.max(zs * 0.46, 27 * U);
  at(zh, x, y, t, { font: F.zh(zs, o.zw || 700), sz: zs, c: o.zc || C.ink, al, t0: o.t0, t1: o.t1, st: o.st ?? 0.045, ls: o.zls ?? zs * 0.02 });
  if (en) at(en, x, y + (o.gap ?? zs * 0.82), t, { font: F.serif(es, 400, true), sz: es, c: o.ec || C.ink2, al, t0: o.t0 + (o.ed ?? 0.35), t1: o.t1 != null ? o.t1 + 0.05 : null, st: 0.03, a: o.ea ?? 0.9 });
}
// small chapter label: gold dot + ZH + EN
function label(zh, en, x, y, t, t0, t1, o = {}) {
  const a = seg(t, t0, t0 + 0.8) * (t1 != null ? 1 - seg(t, t1, t1 + 0.5, E.i2) : 1);
  if (a <= 0) return;
  const c = o.c || C.goldD;
  X.save(); X.globalAlpha *= a;
  X.fillStyle = c; X.beginPath(); X.arc(x + 5 * U, y - 7 * U, 5 * U, 0, Math.PI * 2); X.fill();
  txt(zh, x + 22 * U, y, { font: F.zhs(ss(22), 500), c, ls: 2 * U });
  const zw = mw(F.zhs(ss(22), 500), 2 * U, zh);
  txt(en, x + 22 * U + zw + 14 * U, y, { font: F.sans(ss(19), 500), c, a: 0.8, ls: 0.6 * U });
  X.restore();
}
function hline(x0, x1, y, p, c, w = 1.2) {
  if (p <= 0) return;
  X.save(); X.strokeStyle = c; X.lineWidth = w * U; X.beginPath(); X.moveTo(x0, y); X.lineTo(lerp(x0, x1, p), y); X.stroke(); X.restore();
}
function note(t, t0, t1, s = '示例数据，仅作说明 · Illustrative figures') {
  const a = seg(t, t0, t0 + 0.8) * (1 - seg(t, t1, t1 + 0.5, E.i2));
  if (a <= 0) return;
  if (P) txt(s, cx, H - 420 * U, { font: F.mono(ss(15)), c: C.mute, al: 'center', a });
  else txt(s, W - MX, H - 54 * U, { font: F.mono(ss(15)), c: C.mute, al: 'right', a });
}

// ───────── backgrounds ─────────
function makeBg(base, blotches, vig, seed, grainAmt) {
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const g = c.getContext('2d'); const r = rng(seed);
  g.fillStyle = base; g.fillRect(0, 0, W, H);
  for (let i = 0; i < blotches.length * 3; i++) {
    const x = r() * W, y = r() * H, rad = (160 + r() * 520) * U;
    const gr = g.createRadialGradient(x, y, 0, x, y, rad);
    gr.addColorStop(0, blotches[i % blotches.length]); gr.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = gr; g.fillRect(x - rad, y - rad, rad * 2, rad * 2);
  }
  const id = g.getImageData(0, 0, W, H), d = id.data;
  for (let i = 0; i < d.length; i += 4) { const n = (r() - 0.5) * grainAmt; d[i] += n; d[i + 1] += n; d[i + 2] += n; }
  g.putImageData(id, 0, 0);
  const vg = g.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.32, W / 2, H / 2, Math.hypot(W, H) * 0.6);
  vg.addColorStop(0, 'rgba(0,0,0,0)'); vg.addColorStop(1, vig);
  g.fillStyle = vg; g.fillRect(0, 0, W, H);
  return c;
}
let BG_PAPER, BG_NAVY, HATCH, LAYER, LX;

// ───────── navy layer timing (S4 thesis, S9 credentials) ─────────
// returns null or {mode:'full'|'wipe'|'fade', p}
function navyState(t) {
  if (t >= 25.6 && t < 31.55) return { mode: 'full' };
  if (t >= 31.55 && t < 32.35) return { mode: 'wipeOut', p: E.io3(inv(31.55, 32.35, t)) };
  if (t >= 63.55 && t < 64.35) return { mode: 'wipeIn', p: E.io3(inv(63.55, 64.35, t)) };
  if (t >= 64.35 && t < 69.9) return { mode: 'full' };
  if (t >= 69.9 && t < 71.0) return { mode: 'fade', p: E.io3(inv(69.9, 71.0, t)) };
  return null;
}

// ═════════════════════════════ SCENES ═════════════════════════════

// ── S1 + S2: noise → structure (0 – 16.2) ──────────────────────────
const LED_ROWS = [
  ['月收入', 'Monthly income', ['RM 6,800']],
  ['房贷', 'Mortgage', ['RM 2,140/mo', '4.35%', '35 yrs']],
  ['信用卡', 'Credit cards', ['RM 12,400', '18.0% p.a.']],
  ['个人贷款', 'Personal loan', ['RM 30,000', '8.5% p.a.']],
  ['保单', 'Insurance', ['3 policies', 'RM 410/mo']],
  ['公积金', 'EPF', ['RM 86,000']],
  ['偿债比率', 'Debt service ratio', ['71%']],
];
const NOISE = ['CCRIS', 'CTOS', 'RM 1,870', 'OPR 2.75%', '+3.2%', '−RM 540', '12 mo', 'RM 520', '60%', 'p.a.', 'BLR', 'RM 3,100',
  '0.85', 'RM 250k', '9.9%', 'Q3', 'RM 74', '2.95%', 'FD 3.1%', 'RM 1.2M', '−18%', '24 mo', 'RM 960', 'SST', '5.5%', 'PRS',
  'RM 15,000', '42%', 'RM 7,250', '1.75%', 'RM 300k', '30 yrs', 'RM 88', '7.2%'];
const LED = (() => {
  const L = P
    ? { x: 80 * U, valX: [380 * U, 600 * U, 830 * U], y0: cy - 170 * U, dy: 92 * U, vs: 27 * U, ls: 30 * U }
    : { x: cx - 500 * U, valX: [cx - 140 * U, cx + 130 * U, cx + 370 * U], y0: cy - 120 * U, dy: 70 * U, vs: 30 * U, ls: 30 * U };
  const r = rng(7), toks = [];
  let k = 0;
  LED_ROWS.forEach((row, i) => row[2].forEach((v, j) => {
    toks.push({ s: v, val: true, row: i, k: k++, tx: L.x + L.valX[j] - (P ? 80 * U : cx - 540 * U) + (P ? 80 * U : cx - 540 * U), ty: L.y0 + i * L.dy });
  }));
  // fix target x (valX are absolute already)
  toks.forEach(o => { o.tx = L.valX[LED_ROWS[o.row][2].indexOf(o.s)]; });
  NOISE.forEach(s => toks.push({ s, val: false }));
  // floating state
  toks.forEach((o, i) => {
    let x, y;
    for (let tries = 0; tries < 20; tries++) { // keep clear of the very centre at start
      x = (-0.08 + r() * 1.16) * W; y = (0.04 + r() * 0.92) * H;
      if (Math.hypot((x - cx) / W, (y - cy) / H) > 0.16) break;
    }
    o.x0 = x; o.y0 = y; o.z = 0.5 + r() * 1.7;
    o.vx = (r() - 0.5) * 26 * U; o.vy = (r() - 0.5) * 8 * U;
    o.ph = r() * 6.28; o.w = 0.25 + r() * 0.35; o.a = 0.20 + r() * 0.34;
    o.snap = o.val ? 9.40 + o.k * 0.062 : 0;
  });
  return { L, toks };
})();
// exported for the sound designer: moments values click into place
window.SNAP_TIMES = LED.toks.filter(o => o.val).map(o => +(o.snap + 0.72).toFixed(3));

function floatPos(o, t) {
  const zoom = 1 + 0.018 * t;
  const z = o.z;
  let x = o.x0 + o.vx * t / z, y = o.y0 + o.vy * t / z + Math.sin(t * o.w + o.ph) * 10 * U / z;
  x = cx + (x - cx) * zoom; y = cy + (y - cy) * zoom;
  return { x, y, s: (P ? 30 : 32) * U * (1.15 / z) * zoom, blur: Math.abs(1 - z) * 9 * U, a: o.a * (z < 0.8 ? 0.7 : 1) };
}
function sNoise(t) {
  if (t > 16.4) return;
  const L = LED.L;
  const out = seg(t, 15.3, 16.2, E.i2); // whole ledger exit
  // tokens
  for (const o of LED.toks) {
    const f = floatPos(o, Math.min(t, o.val ? o.snap : 99));
    let x = f.x, y = f.y, s = f.s, blur = f.blur, a = f.a, col = C.ink2;
    // keep the centre readable for the opening lines
    const tw = o.s.length * 0.6 * s;
    const dc = Math.max(Math.abs(x + tw / 2 - cx) / (W * (P ? 0.48 : 0.34)), Math.abs(y - s * 0.35 - cy - 20 * U) / (H * (P ? 0.09 : 0.14)));
    const clearMid = t < 9.4 ? lerp(0.05, 1, E.io3(cl((dc - 0.8) / 0.5))) : 1;
    a *= clearMid;
    const intro = seg(t, 0.1 + (o.z - 0.55) * 0.9, 2.4 + (o.z - 0.55) * 0.9, E.o3);
    a *= intro;
    if (o.val) {
      const p = E.io5(inv(o.snap, o.snap + 0.72, t));
      if (p > 0) {
        x = lerp(f.x, L.valX[LED_ROWS[o.row][2].indexOf(o.s)], p);
        y = lerp(f.y, L.y0 + o.row * L.dy, p);
        s = lerp(f.s, L.vs, p); blur = lerp(f.blur, 0, Math.min(1, p * 1.3)); a = lerp(a, 1, p);
        col = p > 0.5 ? C.ink : C.ink2;
        if (o.row === 6) { const hc = seg(t, 12.7, 13.3, E.o3); col = hc > 0 ? mixHex(C.ink, C.clay, hc) : col; }
      }
      a *= 1 - out; y -= out * 26 * U; blur += out * 6 * U;
    } else {
      const q = seg(t, 9.35, 10.5, E.i2);
      a *= 1 - q; blur += q * 9 * U;
      x += (x - cx) * q * 0.12; y += (y - cy) * q * 0.12;
    }
    if (a < 0.01) continue;
    txt(o.s, x, y, { font: F.mono(s, 400), c: col, a, blur, al: 'left' });
  }
  if (t < 9.4) {
    bi('收入、房贷、信用卡、保单、公积金。', 'Income. Mortgage. Cards. Policies. EPF.', cx, cy, t,
      { zs: fit(F.zh, (P ? 52 : 58) * U, '收入、房贷、信用卡、保单、公积金。', W - 2 * MX), al: 'center', t0: 1.0, t1: 4.35, st: 0.05 });
    bi('大多数人，只看见数字。', 'Most people only see numbers.', cx, cy, t,
      { zs: (P ? 70 : 76) * U, al: 'center', t0: 5.0, t1: 8.75, st: 0.06 });
  }
  // ledger furniture
  if (t > 9.8) {
    X.save(); X.globalAlpha *= 1 - out; X.translate(0, -out * 26 * U);
    const rx0 = L.x, rx1 = P ? W - 80 * U : cx + 520 * U;
    LED_ROWS.forEach((row, i) => {
      const y = L.y0 + i * L.dy;
      at(row[0], rx0, y, t, { font: F.zhs(L.ls, 500), sz: L.ls, c: C.ink, t0: 10.15 + i * 0.07, st: 0.03, du: 0.7 });
      at(row[1], rx0, y + (P ? 30 : 27) * U, t, { font: F.sans(ss(17), 500), sz: 17 * U, c: C.mute, t0: 10.3 + i * 0.07, du: 0.7 });
      hline(rx0, rx1, y + (P ? 52 : 42) * U, seg(t, 9.95 + i * 0.06, 10.95 + i * 0.06, E.o4), rgba(C.ink, 0.13));
    });
    hline(rx0, rx1, L.y0 - (P ? 62 : 50) * U, seg(t, 9.9, 10.9, E.o4), rgba(C.ink, 0.35), 1.4);
    // DSR problem marker
    const dsrY = L.y0 + 6 * L.dy, dsrX = L.valX[0];
    const hp = seg(t, 12.7, 13.6, E.o4);
    if (hp > 0) {
      const w = mw(F.mono(L.vs), 0, '71%');
      hline(dsrX - 6 * U, dsrX + w + 6 * U, dsrY + 12 * U, hp, C.clay, 2.4);
      at('高于银行常见门槛', dsrX + w + 28 * U, dsrY - 2 * U, t, { font: F.zhs(ss(21), 500), sz: 21 * U, c: C.clay, t0: 13.0, du: 0.7 });
      at('Above typical bank limits', dsrX + w + 28 * U, dsrY + 24 * U, t, { font: F.sans(ss(16), 500), sz: 16 * U, c: C.clay, a: 0.85, t0: 13.15, du: 0.7 });
    }
    X.restore();
    bi('我看见的，是结构。', 'I see the structure.', P ? cx : cx, P ? L.y0 - 300 * U : L.y0 - 205 * U, t,
      { zs: (P ? 70 : 62) * U, al: 'center', t0: 11.0, t1: 15.25, st: 0.06 });
    note(t, 10.6, 15.3);
  }
}

// ── S3: everybody sells (16 – 25.6) ────────────────────────────────
function sSell(t) {
  if (t < 15.9 || t > 25.6) return;
  const qY = P ? cy - 430 * U : cy - 250 * U;
  bi('当你问：「我该怎么办？」', 'When you ask: “What should I do?”', cx, qY, t,
    { zs: (P ? 62 : 64) * U, al: 'center', t0: 16.15, t1: 22.25, st: 0.05 });
  const replies = [
    ['「再买一份保单。」', '“Buy another policy.”'],
    ['「再借一笔贷款。」', '“Take another loan.”'],
    ['「这个配套很适合你。」', '“This package is perfect for you.”'],
  ];
  replies.forEach((r, i) => {
    const t0 = 19.0 + i * 0.95;
    const x = P ? cx : cx + [-300, 300, 0][i] * U;
    const y = P ? cy - 170 * U + i * 190 * U : cy - 40 * U + i * 140 * U;
    at(r[0], x, y, t, { font: F.zh(46 * U, 500), sz: 46 * U, c: C.ink2, al: 'center', t0, t1: 22.15, st: 0.04, du: 0.8 });
    at(r[1], x, y + 44 * U, t, { font: F.serif(ss(27), 400, true), sz: 27 * U, c: C.ink2, a: 0.75, al: 'center', t0: t0 + 0.2, t1: 22.2, st: 0.03 });
  });
  bi('每个人，都有东西要卖给你。', 'Everyone has something to sell you.', cx, cy - 10 * U, t,
    { zs: fit(F.zh, (P ? 66 : 78) * U, '每个人，都有东西要卖给你。', W - 2 * MX), al: 'center', t0: 22.75, t1: 24.95, st: 0.055 });
}

// ── S4: thesis (navy, 25.6 – 32) ───────────────────────────────────
function sThesis(t) {
  if (t < 25.6 || t > 32.4) return;
  const zs = fit(F.zh, (P ? 108 : 112) * U, '我不先卖产品。', W - 2 * MX);
  const y1 = P ? cy - 170 * U : cy - 120 * U, y2 = P ? cy + 150 * U : cy + 110 * U;
  bi('我不先卖产品。', 'I don’t start with a product.', cx, y1, t,
    { zs, al: 'center', t0: 25.68, zc: C.ivory, ec: C.ivory, ea: 0.72, st: 0.05, es: 34 * U, gap: 72 * U });
  bi('我先给你方案。', 'I start with a plan.', cx, y2, t,
    { zs, al: 'center', t0: 28.85, zc: C.goldL, ec: C.goldL, ea: 0.85, st: 0.05, es: 34 * U, gap: 72 * U });
  const lw = mw(F.zh(zs), zs * 0.02, '我先给你方案。');
  hline(cx - lw / 2, cx + lw / 2, y2 + 108 * U, seg(t, 29.4, 30.6, E.io3), rgba(C.goldL, 0.7), 1.4);
  at('Albert Chew 周佳通 · CFP®', cx, H - (P ? 430 : 110) * U, t,
    { font: F.sans(ss(22), 500), sz: 22 * U, c: C.ivory, a: 0.6, al: 'center', t0: 30.1, ls: 1.5 * U });
}

// chapter indicator shared by the four service scenes
const CHAP = [['债务重组', 32.0], ['保障缺口', 41.6], ['企业诊断', 48.0], ['银行融资', 57.6]];
function sChapters(t) {
  const a = seg(t, 32.6, 33.6) * (1 - seg(t, 63.0, 63.6, E.i2));
  if (a <= 0) return;
  X.save(); X.globalAlpha *= a;
  const f = F.zhs((P ? 21 : 18) * U, 500), gapW = (P ? 44 : 38) * U;
  const ws = CHAP.map(c => mw(f, 1.5 * U, c[0]));
  const total = ws.reduce((s, w) => s + w, 0) + gapW * 3;
  let x = P ? cx - total / 2 : MX; const y = P ? 250 * U : H - 58 * U;
  let ax0 = 0, ax1 = 0;
  const xs = [];
  CHAP.forEach((c, i) => { xs.push(x); x += ws[i] + gapW; });
  // which chapter is active (smoothly)
  let ai = 0; for (let i = 0; i < 4; i++) if (t >= CHAP[i][1]) ai = i;
  CHAP.forEach((c, i) => {
    const on = i === ai ? 1 : 0;
    txt(c[0], xs[i], y, { font: f, c: on ? C.ink : C.mute, a: on ? 1 : 0.55, ls: 1.5 * U });
  });
  // gold marker slides between chapters
  const pi = ai > 0 ? E.io3(inv(CHAP[ai][1], CHAP[ai][1] + 0.7, t)) : 1;
  const from = Math.max(ai - (pi < 1 ? 1 : 0), 0);
  ax0 = lerp(xs[from], xs[ai], pi); ax1 = lerp(xs[from] + ws[from], xs[ai] + ws[ai], pi);
  hline(ax0, ax1, y + 14 * U, 1, C.gold, 2);
  X.restore();
}

// ── S5: debt restructuring (32 – 41.6) ─────────────────────────────
const AM = (n, tm) => { const r = 0.003625; return ((1 + r) ** n - (1 + r) ** tm) / ((1 + r) ** n - 1); };
function sDebt(t) {
  if (t < 31.6 || t > 41.7) return;
  const out = seg(t, 40.95, 41.6, E.i2);
  X.save(); X.globalAlpha *= 1 - out;
  const lx = MX;
  label('债务重组诊断', 'Debt restructuring', lx, P ? 220 * U : 200 * U, t, 32.3);
  const zs = (P ? 76 : 74) * U;
  at('重组债务，', lx, P ? 330 * U : 315 * U, t, { font: F.zh(zs), sz: zs, t0: 32.5, st: 0.05, ls: zs * 0.02 });
  at('而不是再借。', lx, P ? 330 * U + zs * 1.2 : 315 * U + zs * 1.2, t, { font: F.zh(zs), sz: zs, t0: 32.85, st: 0.05, ls: zs * 0.02 });
  at('Restructure your debt. Don’t re-borrow.', lx, P ? 330 * U + zs * 2.05 : 315 * U + zs * 2.02, t,
    { font: F.serif(ss(30), 400, true), sz: 30 * U, c: C.ink2, t0: 33.3, st: 0.03 });

  // chart
  const g = P ? { x0: 90 * U, x1: W - 80 * U, y0: 640 * U, y1: 1180 * U } : { x0: 930 * U, x1: W - MX, y0: 250 * U, y1: 790 * U };
  const xOf = yr => lerp(g.x0, g.x1, yr / 35), yOf = v => lerp(g.y1, g.y0 + 40 * U, v);
  // axis
  hline(g.x0, g.x1, g.y1, seg(t, 32.5, 33.5, E.o4), rgba(C.ink, 0.4), 1.3);
  for (let yr = 0; yr <= 35; yr += 5) {
    const a = seg(t, 32.8 + yr * 0.012, 33.6 + yr * 0.012);
    txt(String(yr), xOf(yr), g.y1 + 32 * U, { font: F.mono(ss(16)), c: C.mute, al: 'center', a });
  }
  txt('未偿债务 · Outstanding debt', g.x0, g.y0 - 4 * U, { font: F.zhs(ss(16), 500), c: C.mute, a: seg(t, 33.0, 33.8) });
  txt('年 · years', g.x1, g.y1 + 62 * U, { font: F.zhs(ss(15)), c: C.mute, al: 'right', a: seg(t, 33.2, 34) });
  const curve = (n, yrEnd, p, style) => {
    const N = 160, end = yrEnd * p; if (p <= 0) return;
    X.save(); X.beginPath();
    for (let i = 0; i <= N; i++) { const yr = end * i / N; const x = xOf(yr), y = yOf(AM(n, yr * 12)); i ? X.lineTo(x, y) : X.moveTo(x, y); }
    Object.assign(X, style); X.stroke(); X.restore();
  };
  const pB = seg(t, 33.4, 35.4, E.io3), pA = seg(t, 35.3, 37.3, E.io3);
  // saved-interest area
  const fa = seg(t, 36.6, 38.0, E.o3);
  if (fa > 0) {
    X.save(); X.beginPath();
    const N = 120;
    for (let i = 0; i <= N; i++) { const yr = 35 * i / N; const x = xOf(yr), y = yOf(AM(420, yr * 12)); i ? X.lineTo(x, y) : X.moveTo(x, y); }
    for (let i = N; i >= 0; i--) { const yr = 35 * i / N; const y = yr <= 27 ? yOf(AM(324, yr * 12)) : g.y1; X.lineTo(xOf(yr), y); }
    X.closePath(); X.fillStyle = rgba(C.gold, 0.17 * fa); X.fill(); X.restore();
  }
  curve(420, 35, pB, { strokeStyle: C.ink2, lineWidth: 2.2 * U, lineCap: 'round' });
  X.save(); X.setLineDash([]); X.restore();
  curve(324, 27, pA, { strokeStyle: C.gold, lineWidth: 4.5 * U, lineCap: 'round', lineJoin: 'round' });
  if (pA > 0 && pA < 1) { // pen tip
    const yr = 27 * pA; X.save(); X.fillStyle = C.gold; X.beginPath(); X.arc(xOf(yr), yOf(AM(324, yr * 12)), 7 * U, 0, 7); X.fill(); X.restore();
  }
  // inline labels
  at('现状 · Current', xOf(19.5), yOf(AM(420, 19.5 * 12)) - 22 * U, t, { font: F.zhs(ss(19), 500), sz: 19 * U, c: C.ink2, t0: 34.6, du: 0.7 });
  at('重组后 · Restructured', xOf(1.2), yOf(AM(324, 15 * 12)), t, { font: F.zhs(ss(19), 500), sz: 19 * U, c: C.goldD, t0: 36.4, du: 0.7 });
  // 8-year bracket
  const bp = seg(t, 37.3, 38.2, E.o4);
  if (bp > 0) {
    const by = g.y1 - 26 * U;
    X.save(); X.strokeStyle = C.goldD; X.lineWidth = 1.6 * U; X.globalAlpha *= bp;
    X.beginPath(); X.moveTo(xOf(27), by + 8 * U); X.lineTo(xOf(27), by); X.lineTo(lerp(xOf(27), xOf(35), bp), by);
    if (bp > 0.98) X.lineTo(xOf(35), by + 8 * U);
    X.stroke(); X.restore();
  }
  // stats
  const sv = seg(t, 36.0, 38.4, E.o3);
  const s1 = P ? { x: 80 * U, y: 1360 * U } : { x: lx, y: 690 * U };
  const s2 = P ? { x: 590 * U, y: 1360 * U } : { x: lx + 400 * U, y: 690 * U };
  const big = (P ? 64 : 66) * U;
  if (t > 35.9) {
    const a = seg(t, 35.9, 36.5);
    txt('RM ' + fmt(96300 * sv), s1.x, s1.y, { font: F.mono(big, 500), c: C.goldD, a, ls: -1 * U });
    at('利息节省 · Interest saved', s1.x, s1.y + 46 * U, t, { font: F.zhs(ss(20), 500), sz: 20 * U, c: C.ink2, t0: 36.1 });
    hline(s1.x, s1.x + 330 * U, s1.y - big - 8 * U, seg(t, 35.9, 36.9, E.o4), rgba(C.ink, 0.25));
  }
  if (t > 37.6) {
    const a = seg(t, 37.6, 38.2);
    const n = Math.round(8 * seg(t, 37.6, 38.6, E.o3));
    txt(n + ' yrs', s2.x, s2.y, { font: F.mono(big, 500), c: C.ink, a, ls: -1 * U });
    at('提早还清 · Debt-free sooner', s2.x, s2.y + 46 * U, t, { font: F.zhs(ss(20), 500), sz: 20 * U, c: C.ink2, t0: 37.8 });
    hline(s2.x, s2.x + 330 * U, s2.y - big - 8 * U, seg(t, 37.6, 38.6, E.o4), rgba(C.ink, 0.25));
  }
  X.restore();
  note(t, 33.5, 40.9);
}

// ── S6: protection gap (41.6 – 48) ─────────────────────────────────
function sGap(t) {
  if (t < 41.3 || t > 48.1) return;
  const inn = seg(t, 41.4, 42.2), out = seg(t, 47.35, 48.0, E.i2);
  X.save(); X.globalAlpha *= (1 - out);
  label('家庭保障缺口分析', 'Protection gap analysis', MX, P ? 220 * U : 190 * U, t, 41.7);
  const zs = fit(F.zh, (P ? 70 : 70) * U, '先量化缺口，再谈产品。', W - 2 * MX);
  bi('先量化缺口，再谈产品。', 'Measure the gap first. Products come last.', MX, P ? 330 * U : 295 * U, t,
    { zs, t0: 41.9, st: 0.05, es: 30 * U, gap: 64 * U });
  const rows = [
    ['收入保障', 'Income protection', 1200000, 450000],
    ['重大疾病', 'Critical illness', 300000, 100000],
    ['医疗', 'Medical', 1000000, 1000000],
  ];
  rows.forEach((r, i) => {
    const t0 = 42.4 + i * 0.45;
    const y = P ? 690 * U + i * 330 * U : 520 * U + i * 165 * U;
    const bx0 = P ? 80 * U : MX + 330 * U, bx1 = P ? W - 80 * U : W - MX - 330 * U, bh = (P ? 26 : 22) * U;
    // row label
    if (P) {
      at(r[0], bx0, y - 74 * U, t, { font: F.zhs(ss(30), 500), sz: 30 * U, t0 });
      at(r[1], bx0 + mw(F.zhs(ss(30), 500), 0, r[0]) + 14 * U, y - 74 * U, t, { font: F.sans(ss(18), 500), sz: 18 * U, c: C.mute, t0: t0 + 0.1 });
    } else {
      at(r[0], MX, y + 4 * U, t, { font: F.zhs(ss(30), 500), sz: 30 * U, t0 });
      at(r[1], MX, y + 34 * U, t, { font: F.sans(ss(17), 500), sz: 17 * U, c: C.mute, t0: t0 + 0.1 });
    }
    const len = bx1 - bx0, by = y - bh / 2;
    const po = seg(t, t0, t0 + 0.9, E.o4);
    if (po > 0) { X.save(); X.strokeStyle = rgba(C.ink, 0.35); X.lineWidth = 1.2 * U; X.strokeRect(bx0, by, len * po, bh); X.restore(); }
    const have = r[3] / r[2];
    const pf = seg(t, t0 + 0.4, t0 + 1.5, E.io3);
    if (pf > 0) { X.save(); X.fillStyle = C.ink; X.fillRect(bx0, by, len * have * pf, bh); X.restore(); }
    // small figures above bar
    const fa = seg(t, t0 + 0.6, t0 + 1.3);
    txt('已有 Have  RM ' + fmt(r[3]), bx0, by - 12 * U, { font: F.mono(ss(15)), c: C.ink2, a: fa });
    txt('需要 Need  RM ' + fmt(r[2]), bx1, by - 12 * U, { font: F.mono(ss(15)), c: C.mute, a: fa, al: 'right' });
    const rx = P ? bx0 : bx1 + 34 * U, ry = P ? y + 60 * U : y + 2 * U;
    if (have < 1) {
      const pg = seg(t, t0 + 1.4, t0 + 2.2, E.io3);
      if (pg > 0) {
        X.save(); X.beginPath(); X.rect(bx0 + len * have, by, len * (1 - have) * pg, bh); X.clip();
        X.fillStyle = rgba(C.clay, 0.16); X.fillRect(bx0, by, len, bh);
        X.fillStyle = HATCH; X.fillRect(bx0, by, len, bh); X.restore();
      }
      const ga = seg(t, t0 + 1.8, t0 + 2.5);
      txt('缺口 Gap', rx, ry - (P ? 0 : 14 * U), { font: F.zhs(ss(17), 500), c: C.clay, a: ga });
      txt('RM ' + fmt((r[2] - r[3]) * seg(t, t0 + 1.8, t0 + 2.8, E.o3)), rx + (P ? 110 * U : 0), ry + (P ? 0 : 20 * U),
        { font: F.mono((P ? 30 : 28) * U, 500), c: C.clay, a: ga });
    } else {
      const ga = seg(t, t0 + 1.6, t0 + 2.3);
      if (ga > 0) {
        // check mark
        const ck = seg(t, t0 + 1.6, t0 + 2.1, E.o3);
        X.save(); X.strokeStyle = C.goldD; X.lineWidth = 3 * U; X.lineCap = 'round'; X.lineJoin = 'round'; X.globalAlpha *= ga;
        const kx = rx, ky = ry - (P ? 8 : 4) * U;
        X.beginPath(); X.moveTo(kx, ky); X.lineTo(kx + 7 * U * Math.min(1, ck * 2), ky + 7 * U * Math.min(1, ck * 2));
        if (ck > 0.5) X.lineTo(kx + 7 * U + 13 * U * (ck - 0.5) * 2, ky + 7 * U - 16 * U * (ck - 0.5) * 2);
        X.stroke(); X.restore();
        txt('已足够 · Covered', rx + 32 * U, ry - (P ? 0 : 6 * U), { font: F.zhs(ss(20), 500), c: C.goldD, a: ga });
        txt('无需加购 · No top-up needed', rx + 32 * U, ry + (P ? 32 : 22) * U, { font: F.sans(ss(15), 500), c: C.goldD, a: ga * 0.85 });
      }
    }
  });
  X.restore();
  note(t, 42.6, 47.35);
}

// ── S7: SME diagnostics (48 – 57.6) ────────────────────────────────
const CODE = [
  [['k', 'import'], ['d', ' pandas '], ['k', 'as'], ['d', ' pd']],
  [],
  [['d', 'gl   = pd.'], ['f', 'read_csv'], ['d', '('], ['s', '"ledger_2026.csv"'], ['d', ')']],
  [['d', 'pnl  = gl.'], ['f', 'pivot_table'], ['d', '('], ['s', '"rm"'], ['d', ', '], ['s', '"month"'], ['d', ', '], ['s', '"type"'], ['d', ')']],
  [['d', 'gm   = pnl.gross / pnl.revenue']],
  [['d', 'burn = pnl.opex.'], ['f', 'rolling'], ['d', '('], ['n', '3'], ['d', ').'], ['f', 'mean'], ['d', '()']],
  [['d', 'runway = cash / burn']],
  [],
  [['c', '# → Power BI']],
  [['d', 'dash.'], ['f', 'publish'], ['d', '(pnl, gm, runway)']],
];
const CODE_COL = { k: '#D6B67E', d: '#E6E0D3', f: '#9FB7D8', s: '#A9C4A0', n: '#E0A486', c: '#7C879C' };
const REV = [182, 176, 195, 201, 188, 214, 226, 219, 241, 236, 258, 271];
const GM = [31.4, 31.9, 32.6, 32.1, 33.0, 33.8, 34.2, 34.0, 35.1, 35.4, 35.8, 36.2];
function sSME(t) {
  if (t < 47.6 || t > 57.7) return;
  const out = seg(t, 56.95, 57.6, E.i2);
  X.save(); X.globalAlpha *= (1 - out);
  label('企业财务诊断', 'SME financial diagnostics', MX, P ? 220 * U : 170 * U, t, 48.2);
  const zs = fit(F.zh, (P ? 64 : 64) * U, '每个月，看清你的生意。', W - 2 * MX);
  bi('每个月，看清你的生意。', 'See your business clearly — every month.', MX, P ? 322 * U : 262 * U, t, { zs, t0: 48.4, st: 0.05, es: 28 * U, gap: 58 * U });

  // code panel
  const cp = P ? { x: 80 * U, y: 450 * U, w: W - 160 * U, h: 380 * U } : { x: MX, y: 390 * U, w: 690 * U, h: 510 * U };
  const pin = seg(t, 48.7, 49.5, E.o4);
  if (pin > 0) {
    X.save(); X.globalAlpha *= pin; X.translate(0, (1 - pin) * 24 * U);
    X.fillStyle = C.navy; X.beginPath(); X.roundRect(cp.x, cp.y, cp.w, cp.h, 16 * U); X.fill();
    txt('diagnostics.py', cp.x + 28 * U, cp.y + 40 * U, { font: F.mono(ss(15)), c: '#7C879C' });
    hline(cp.x, cp.x + cp.w, cp.y + 62 * U, 1, 'rgba(255,255,255,.08)', 1);
    // typing
    const fs = (P ? 19 : 19.5) * U, lh = fs * 1.62;
    const total = CODE.reduce((s, l) => s + l.reduce((a, tk) => a + tk[1].length, 0) + 4, 0);
    let budget = Math.floor(total * seg(t, 49.2, 53.0, x => x));
    let cursor = null;
    X.font = F.mono(fs);
    CODE.forEach((line, li) => {
      let x = cp.x + 28 * U; const y = cp.y + 100 * U + li * lh;
      if (budget <= 0) return;
      for (const [kind, s] of line) {
        if (budget <= 0) break;
        const part = s.slice(0, budget); budget -= part.length;
        txt(part, x, y, { font: F.mono(fs), c: CODE_COL[kind] });
        x += mw(F.mono(fs), 0, part);
        cursor = { x, y };
      }
      budget -= 4; if (budget > 0) cursor = { x: cp.x + 28 * U, y: y + lh };
    });
    if (cursor && Math.floor(t * 2.4) % 2 === 0) { X.fillStyle = C.goldL; X.fillRect(cursor.x + 2 * U, cursor.y - fs * 0.82, fs * 0.55, fs * 1.02); }
    X.restore();
  }

  // dashboard card
  const dp = P ? { x: 80 * U, y: 870 * U, w: W - 160 * U, h: 600 * U } : { x: MX + 740 * U, y: 390 * U, w: W - MX - (MX + 740 * U), h: 510 * U };
  const din = seg(t, 52.0, 52.9, E.o4);
  if (din > 0) {
    X.save(); X.globalAlpha *= din; X.translate(0, (1 - din) * 30 * U);
    X.shadowColor = 'rgba(21,33,59,.10)'; X.shadowBlur = 40 * U; X.shadowOffsetY = 14 * U;
    X.fillStyle = '#FBF9F4'; X.beginPath(); X.roundRect(dp.x, dp.y, dp.w, dp.h, 16 * U); X.fill();
    X.shadowColor = 'transparent';
    X.strokeStyle = rgba(C.ink, 0.08); X.lineWidth = 1; X.stroke();
    const pad = 32 * U;
    txt('月度经营仪表板 · Monthly dashboard', dp.x + pad, dp.y + pad + 14 * U, { font: F.zhs(ss(18), 500), c: C.ink2 });
    txt('FY2026', dp.x + dp.w - pad, dp.y + pad + 14 * U, { font: F.mono(ss(15)), c: C.mute, al: 'right' });
    // KPI tiles
    const kt = seg(t, 52.6, 55.2, E.o3);
    const tiles = [
      ['毛利率 · Gross margin', (31.4 + (36.2 - 31.4) * kt).toFixed(1) + '%', '+4.8 pts vs Jan'],
      ['现金跑道 · Cash runway', (4.1 + (9.3 - 4.1) * kt).toFixed(1) + ' mo', 'from 4.1 months'],
    ];
    const tw = (dp.w - pad * 2 - 24 * U) / 2;
    tiles.forEach((k, i) => {
      const x = dp.x + pad + i * (tw + 24 * U), y = dp.y + pad + 44 * U;
      const a = seg(t, 52.4 + i * 0.2, 53.1 + i * 0.2);
      X.save(); X.globalAlpha *= a;
      X.fillStyle = rgba(C.ink, 0.035); X.beginPath(); X.roundRect(x, y, tw, (P ? 150 : 124) * U, 10 * U); X.fill();
      txt(k[0], x + 20 * U, y + 32 * U, { font: F.zhs(ss(15), 500), c: C.mute });
      txt(k[1], x + 20 * U, y + (P ? 98 : 84) * U, { font: F.mono((P ? 50 : 42) * U, 500), c: i ? C.ink : C.goldD, ls: -1 * U });
      txt(k[2], x + 20 * U, y + (P ? 132 : 110) * U, { font: F.sans(ss(14), 500), c: C.ink2, a: 0.8 });
      X.restore();
    });
    // bars + margin line
    const ch = { x0: dp.x + pad, x1: dp.x + dp.w - pad, y0: dp.y + pad + (P ? 230 : 196) * U, y1: dp.y + dp.h - pad - 26 * U };
    const bw = (ch.x1 - ch.x0) / 12;
    REV.forEach((v, i) => {
      const p = seg(t, 52.8 + i * 0.07, 53.8 + i * 0.07, E.o4);
      const h = (ch.y1 - ch.y0) * 0.86 * (v / 280) * p;
      X.fillStyle = i === 11 ? C.gold : rgba(C.ink, 0.82);
      X.fillRect(ch.x0 + i * bw + bw * 0.22, ch.y1 - h, bw * 0.56, h);
      txt('JFMAMJJASOND'[i], ch.x0 + i * bw + bw / 2, ch.y1 + 22 * U, { font: F.mono(ss(13)), c: C.mute, al: 'center', a: p });
    });
    const lp = seg(t, 53.6, 55.0, E.io3);
    if (lp > 0) {
      X.save(); X.strokeStyle = C.clay; X.lineWidth = 2.6 * U; X.lineJoin = 'round'; X.beginPath();
      const pts = GM.map((v, i) => [ch.x0 + i * bw + bw / 2, lerp(ch.y1 - (ch.y1 - ch.y0) * 0.30, ch.y0 + 6 * U, (v - 31) / 5.5)]);
      const n = (pts.length - 1) * lp, ni = Math.floor(n);
      pts.slice(0, ni + 1).forEach((p, i) => i ? X.lineTo(p[0], p[1]) : X.moveTo(p[0], p[1]));
      if (ni < pts.length - 1) { const a = pts[ni], b = pts[ni + 1], f = n - ni; X.lineTo(lerp(a[0], b[0], f), lerp(a[1], b[1], f)); }
      X.stroke();
      X.fillStyle = C.clay; pts.slice(0, ni + 1).forEach(p => { X.beginPath(); X.arc(p[0], p[1], 3.6 * U, 0, 7); X.fill(); });
      X.restore();
      txt('毛利率 GM %', ch.x0, ch.y0 - 8 * U, { font: F.zhs(ss(14), 500), c: C.clay, a: lp });
      txt('营收 Revenue (RM k)', ch.x1, ch.y0 - 8 * U, { font: F.zhs(ss(14), 500), c: C.ink2, a: lp, al: 'right' });
    }
    X.restore();
  }
  X.restore();
  note(t, 52.6, 56.95);
}

// ── S8: bank-ready financing (57.6 – 64) ───────────────────────────
function sBank(t) {
  if (t < 57.2 || t > 64.4) return;
  const out = seg(t, 63.0, 63.6, E.i2);
  X.save(); X.globalAlpha *= (1 - out);
  label('银行融资准备', 'Bank-ready financing', MX, P ? 220 * U : 200 * U, t, 57.8);
  const zs = (P ? 66 : 62) * U;
  const y1 = P ? 330 * U : 310 * U;
  at('八年银行信贷评估，', MX, y1, t, { font: F.zh(zs), sz: zs, t0: 58.0, st: 0.05, ls: zs * 0.02 });
  at('我知道银行怎么看你。', MX, y1 + zs * 1.22, t, { font: F.zh(zs), sz: zs, t0: 58.45, st: 0.05, ls: zs * 0.02 });
  at('Eight years assessing credit inside banks.', MX, y1 + zs * 2.1, t, { font: F.serif(ss(28), 400, true), sz: 28 * U, c: C.ink2, t0: 58.9, st: 0.03 });
  at('I know how a bank reads your file.', MX, y1 + zs * 2.1 + 38 * U, t, { font: F.serif(ss(28), 400, true), sz: 28 * U, c: C.ink2, t0: 59.1, st: 0.03 });
  // chips
  const chips = ['CCRIS', 'CTOS', 'DSR', '现金流预测 Projections'];
  let chx = MX; const chy = P ? 1410 * U : 690 * U;
  chips.forEach((c, i) => {
    const a = seg(t, 59.6 + i * 0.12, 60.3 + i * 0.12);
    const f = F.sans(ss(17), 500), w = mw(f, 0.5 * U, c) + 36 * U;
    X.save(); X.globalAlpha *= a; X.strokeStyle = rgba(C.ink, 0.35); X.lineWidth = 1.2 * U;
    X.beginPath(); X.roundRect(chx, chy - 26 * U, w, 40 * U, 20 * U); X.stroke(); X.restore();
    txt(c, chx + 18 * U, chy, { font: f, c: C.ink2, a, ls: 0.5 * U });
    chx += w + 12 * U;
  });
  if (!P) at('贷前预审 · 财务预测 · 按银行信贷委员会标准准备申请文件', MX, chy + (P ? 70 : 62) * U, t,
    { font: F.zhs(ss(19), 400), sz: 19 * U, c: C.ink2, t0: 60.2, st: 0.012 });
  if (!P) at('Pre-screening, projections and credit papers built to committee standards.', MX, chy + (P ? 104 : 94) * U, t,
    { font: F.sans(ss(16), 400), sz: 16 * U, c: C.mute, t0: 60.4, st: 0.01 });

  // DSR gauge
  const gx = P ? cx : W - MX - 330 * U, gy = P ? 1120 * U : 640 * U, R = (P ? 310 : 300) * U;
  const A = v => Math.PI + v * Math.PI;
  const tp = seg(t, 57.9, 59.0, E.io3);
  if (tp > 0) {
    X.save(); X.lineCap = 'butt';
    X.lineWidth = 16 * U; X.strokeStyle = rgba(C.ink, 0.07);
    X.beginPath(); X.arc(gx, gy, R, A(0), A(tp)); X.stroke();
    X.strokeStyle = rgba(C.gold, 0.55); X.beginPath(); X.arc(gx, gy, R, A(0), A(Math.min(tp, 0.6))); X.stroke();
    if (tp > 0.6) { X.strokeStyle = rgba(C.clay, 0.55); X.beginPath(); X.arc(gx, gy, R, A(0.6), A(tp)); X.stroke(); }
    for (let i = 0; i <= 10; i++) {
      const v = i / 10; if (v > tp + 1e-6) break;
      const a = A(v), r0 = R + 16 * U, r1 = R + (i % 2 ? 26 : 32) * U;
      X.strokeStyle = rgba(C.ink, i === 6 ? 0.9 : 0.35); X.lineWidth = (i === 6 ? 2.4 : 1.2) * U;
      X.beginPath(); X.moveTo(gx + Math.cos(a) * r0, gy + Math.sin(a) * r0); X.lineTo(gx + Math.cos(a) * r1, gy + Math.sin(a) * r1); X.stroke();
      if (i % 2 === 0) txt(String(i * 10), gx + Math.cos(a) * (R + 54 * U), gy + Math.sin(a) * (R + 54 * U) + 6 * U, { font: F.mono(ss(15)), c: C.mute, al: 'center' });
    }
    X.restore();
    // threshold annotation
    const ta = seg(t, 58.9, 59.6);
    const a6 = A(0.6);
    txt('银行门槛 · Bank limit', gx + Math.cos(a6) * (R + 64 * U) + 10 * U, gy + Math.sin(a6) * (R + 64 * U) - 26 * U, { font: F.zhs(ss(15), 500), c: C.ink, a: ta });
  }
  // needle value
  const v1 = 0.71, v2 = 0.46;
  const pUp = seg(t, 58.4, 59.5, E.back), pDn = seg(t, 60.0, 61.8, E.io3);
  const v = lerp(0, v1, pUp) + (v2 - v1) * pDn;
  if (t > 58.3) {
    const a = A(v), r1 = R - 36 * U;
    X.save(); X.strokeStyle = C.ink; X.lineWidth = 3.6 * U; X.lineCap = 'round';
    X.beginPath(); X.moveTo(gx - Math.cos(a) * 18 * U, gy - Math.sin(a) * 18 * U); X.lineTo(gx + Math.cos(a) * r1, gy + Math.sin(a) * r1); X.stroke();
    X.fillStyle = C.ink; X.beginPath(); X.arc(gx, gy, 11 * U, 0, 7); X.fill();
    X.fillStyle = C.paper; X.beginPath(); X.arc(gx, gy, 4 * U, 0, 7); X.fill();
    X.restore();
    const col = mixHex(C.clay, C.goldD, pDn);
    txt(Math.round(v * 100) + '%', gx, gy + 112 * U, { font: F.mono(ss(92), 500), c: col, al: 'center', ls: -2 * U, a: seg(t, 58.3, 58.8) });
    txt('偿债比率 DSR', gx, gy + 150 * U, { font: F.zhs(ss(18), 500), c: C.ink2, al: 'center', a: seg(t, 58.5, 59.1) });
    const ok = seg(t, 61.6, 62.3, E.o4);
    if (ok > 0) {
      const f = F.zhs(ss(17), 500), s = '达标 · Within range', w = mw(f, 0, s) + 36 * U;
      X.save(); X.globalAlpha *= ok; X.fillStyle = C.gold;
      X.beginPath(); X.roundRect(gx - w / 2, gy + 172 * U + (1 - ok) * 10 * U, w, 38 * U, 19 * U); X.fill(); X.restore();
      txt(s, gx, gy + 197 * U + (1 - ok) * 10 * U, { font: f, c: '#FFFFFF', al: 'center', a: ok });
    }
  }
  X.restore();
  note(t, 59.0, 63.0);
}

// ── S9: credentials (navy, 64 – 70.4) ──────────────────────────────
const CREDS = [
  ['CFP®', '认证财务规划师', 'Certified Financial Planner · FPAM No. C007828'],
  ['8+', '年银行信贷评估经验', 'Years assessing credit inside banks'],
  ['MSc', '商业分析（金融）硕士 · 在读', 'Business Analytics (Finance), USM · completing 2027'],
  ['ACCA', '战略专业阶段 · 进行中', 'Strategic Professional level · in progress'],
  ['中 / EN', '中英双语报告与咨询', 'Every report and session in Chinese or English'],
];
function sCreds(t) {
  if (t < 63.6 || t > 71.0) return;
  const x0 = P ? 80 * U : cx - 560 * U, x1 = P ? W - 80 * U : cx + 560 * U;
  at('Albert Chew 周佳通', P ? x0 : x0, P ? 300 * U : 200 * U, t,
    { font: F.serif((P ? 58 : 52) * U, 500), sz: 52 * U, c: C.ivory, t0: 64.3, st: 0.05 });
  hline(x0, x1, P ? 350 * U : 240 * U, seg(t, 64.4, 65.4, E.io3), rgba(C.goldL, 0.6), 1.2);
  CREDS.forEach((c, i) => {
    const t0 = 64.7 + i * 0.42;
    if (P) {
      const y = 470 * U + i * 226 * U;
      at(c[0], x0, y, t, { font: F.serif(ss(58), 500), sz: 58 * U, c: C.goldL, t0 });
      at(c[1], x0, y + 58 * U, t, { font: F.zhs(ss(30), 500), sz: 30 * U, c: C.ivory, t0: t0 + 0.1 });
      at(c[2], x0, y + 96 * U, t, { font: F.sans(ss(20), 400), sz: 20 * U, c: C.ivory, a: 0.55, t0: t0 + 0.2, st: 0.012 });
      hline(x0, x1, y + 136 * U, seg(t, t0 + 0.1, t0 + 1.1, E.o4), 'rgba(241,236,225,.12)');
    } else {
      const y = 340 * U + i * 118 * U;
      at(c[0], x0, y + 8 * U, t, { font: F.serif(ss(50), 500), sz: 50 * U, c: C.goldL, t0 });
      at(c[1], x0 + 270 * U, y - 8 * U, t, { font: F.zhs(ss(28), 500), sz: 28 * U, c: C.ivory, t0: t0 + 0.1 });
      at(c[2], x0 + 270 * U, y + 26 * U, t, { font: F.sans(ss(19), 400), sz: 19 * U, c: C.ivory, a: 0.55, t0: t0 + 0.2, st: 0.012 });
      hline(x0, x1, y + 54 * U, seg(t, t0 + 0.1, t0 + 1.1, E.o4), 'rgba(241,236,225,.12)');
    }
  });
  const fy = P ? 1590 * U : H - 76 * U;
  at('法定审计与报税，交由独立持牌合作伙伴处理。', P ? x0 : cx, fy, t,
    { font: F.zhs(ss(18), 400), sz: 18 * U, c: C.ivory, a: 0.5, al: P ? 'left' : 'center', t0: 67.0, st: 0.012 });
  at('Statutory audit and tax filing go to independent licensed partners.', P ? x0 : cx, fy + 30 * U, t,
    { font: F.sans(ss(15), 400), sz: 15 * U, c: C.ivory, a: 0.4, al: P ? 'left' : 'center', t0: 67.2, st: 0.01 });
}

// ── S10: close + lockup (70.4 – 80) ────────────────────────────────
function sClose(t) {
  if (t < 70.4) return;
  const zs = fit(F.zh, (P ? 92 : 96) * U, '先看数字，再做决定。', W - 2 * MX);
  bi('先看数字，再做决定。', 'Numbers first. Then decisions.', cx, cy - 10 * U, t,
    { zs, al: 'center', t0: 70.9, t1: 74.0, st: 0.07, es: 38 * U, gap: 76 * U });
  // lockup
  const ly = P ? cy - 40 * U : cy - 40 * U;
  const nf = F.serif((P ? 104 : 112) * U, 500), ls = (P ? 14 : 16) * U;
  at('ALBERT CHEW', cx, ly, t, { font: nf, sz: 100 * U, c: C.ink, al: 'center', ls, t0: 74.75, st: 0.0, du: 1.4, rise: 0.12, blur: 0.06 });
  const lw = mw(nf, ls, 'ALBERT CHEW') - ls;
  const gp = seg(t, 74.35, 75.5, E.io3);
  hline(cx - lw / 2 * gp, cx + lw / 2 * gp, ly + 42 * U, gp > 0 ? 1 : 0, C.gold, 1.6);
  at('周佳通 · CFP®', cx, ly + 106 * U, t, { font: F.zh(38 * U, 500), sz: 38 * U, c: C.ink, al: 'center', t0: 75.2, st: 0.05, ls: 4 * U });
  at('财务规划 · 企业财务咨询', cx, ly + 168 * U, t, { font: F.zhs(ss(24), 400), sz: 24 * U, c: C.ink2, al: 'center', t0: 75.5, st: 0.03, ls: 3 * U });
  at('Financial planning · SME advisory', cx, ly + 204 * U, t, { font: F.sans(ss(20), 400), sz: 20 * U, c: C.mute, al: 'center', t0: 75.65, st: 0.03, ls: 1 * U });
  const by = P ? H - 470 * U : H - 120 * U;
  at('WhatsApp  014-277 1613', cx, by, t, { font: F.mono(ss(26), 500), sz: 26 * U, c: C.ink, al: 'center', t0: 76.2, st: 0.03 });
  at('linkedin.com/in/albertkahthongchew', cx, by + 40 * U, t, { font: F.mono(ss(19), 400), sz: 19 * U, c: C.ink2, al: 'center', t0: 76.35, st: 0.03 });
  at('槟城 Penang · 全马线上服务 Online nationwide', cx, by + 76 * U, t, { font: F.zhs(ss(18), 400), sz: 18 * U, c: C.mute, al: 'center', t0: 76.5, st: 0.015 });
}

// ═════════════════════════════ COMPOSITOR ═════════════════════════════
// slow camera push: each scene drifts ~1.5 % closer over its life
function push(t, a, b, amt, fn, dy = 0) {
  if (t < a - 1 || t > b + 1) return;
  const k = 1 + amt * E.io3(inv(a - 0.6, b + 0.6, t));
  X.save(); X.translate(cx, cy); X.scale(k, k); X.translate(-cx, -cy + dy); fn(t); X.restore();
}
function drawPaper(t) {
  X.drawImage(BG_PAPER, 0, 0);
  sNoise(t);
  push(t, 16.0, 25.6, 0.02, sSell);
  sChapters(t);
  const dy = P ? 90 * U : 0;
  push(t, 32.0, 41.6, 0.014, sDebt, dy); push(t, 41.6, 48.0, 0.014, sGap, dy);
  push(t, 48.0, 57.6, 0.014, sSME, dy); push(t, 57.6, 64.0, 0.014, sBank, dy);
  push(t, 70.4, 80.0, 0.025, sClose);
}
function drawNavy(t) {
  LX.drawImage(BG_NAVY, 0, 0);
  const keep = X; X = LX;
  push(t, 25.6, 32.0, 0.03, sThesis); push(t, 64.0, 70.4, 0.015, sCreds);
  X = keep;
}
function renderAt(t) {
  t = cl(t, 0, DUR);
  X = MAIN; X.setTransform(1, 0, 0, 1, 0, 0); X.globalAlpha = 1; X.filter = 'none';
  drawPaper(t);
  const ns = navyState(t);
  if (ns) {
    drawNavy(t);
    X.save();
    if (ns.mode === 'full') X.drawImage(LAYER, 0, 0);
    else if (ns.mode === 'fade') { X.globalAlpha = 1 - ns.p; X.drawImage(LAYER, 0, 0); }
    else {
      // wipeOut: paper is revealed from the leading edge; wipeIn: navy covers from the leading edge
      const p = ns.p, edge = P ? H * p : W * p;
      X.beginPath();
      if (ns.mode === 'wipeOut') { if (P) X.rect(0, edge, W, H - edge); else X.rect(edge, 0, W - edge, H); }
      else { if (P) X.rect(0, 0, W, edge); else X.rect(0, 0, edge, H); }
      X.clip(); X.drawImage(LAYER, 0, 0); X.restore(); X.save();
      // gold seam
      const g = P ? X.createLinearGradient(0, edge - 40 * U, 0, edge + 40 * U) : X.createLinearGradient(edge - 40 * U, 0, edge + 40 * U, 0);
      g.addColorStop(0, rgba(C.goldL, 0)); g.addColorStop(0.5, rgba(C.goldL, 0.55)); g.addColorStop(1, rgba(C.goldL, 0));
      X.fillStyle = g; if (P) X.fillRect(0, edge - 40 * U, W, 80 * U); else X.fillRect(edge - 40 * U, 0, 80 * U, H);
      X.fillStyle = C.gold; if (P) X.fillRect(0, edge - 1.2 * U, W, 2.4 * U); else X.fillRect(edge - 1.2 * U, 0, 2.4 * U, H);
    }
    X.restore();
  }
  // global fade from/to paper at the very ends
  const fin = 1 - seg(t, 0, 0.6, E.o3);
  if (fin > 0) { X.globalAlpha = fin; X.drawImage(BG_PAPER, 0, 0); X.globalAlpha = 1; }
  if (Q.get('dev')) txt(t.toFixed(2) + 's', 20, 40, { font: F.mono(24), c: '#f00' });
  return true;
}

// ───────── boot ─────────
async function boot() {
  const loads = [F.serif(40), F.serif(40, 400, true), F.sans(40), F.sans(40, 400), F.mono(40), F.mono(40, 500),
    F.zh(40, 500), F.zh(40, 700), F.zhs(40, 400), F.zhs(40, 500)];
  await Promise.all(loads.map(f => document.fonts.load(f, 'Aa1永')));
  await document.fonts.ready;
  BG_PAPER = makeBg(C.paper, [], 'rgba(96,72,40,.08)', 11, 5);
  { // one broad soft light from upper centre
    const g = BG_PAPER.getContext('2d'), gr = g.createRadialGradient(W * 0.5, H * 0.32, 0, W * 0.5, H * 0.32, Math.max(W, H) * 0.7);
    gr.addColorStop(0, 'rgba(255,253,248,.35)'); gr.addColorStop(1, 'rgba(255,253,248,0)'); g.fillStyle = gr; g.fillRect(0, 0, W, H); }
  BG_NAVY = makeBg(C.navy, ['rgba(70,100,170,.06)', 'rgba(0,0,0,.10)', 'rgba(120,140,200,.03)'], 'rgba(0,0,0,.42)', 23, 6);
  const hc = document.createElement('canvas'); hc.width = hc.height = Math.round(12 * U);
  const hg = hc.getContext('2d'); hg.strokeStyle = rgba(C.clay, 0.75); hg.lineWidth = 1.4 * U;
  hg.beginPath(); hg.moveTo(0, hc.height); hg.lineTo(hc.width, 0); hg.moveTo(-hc.width / 2, hc.height / 2); hg.lineTo(hc.width / 2, -hc.height / 2);
  hg.moveTo(hc.width / 2, hc.height * 1.5); hg.lineTo(hc.width * 1.5, hc.height / 2); hg.stroke();
  HATCH = MAIN.createPattern(hc, 'repeat');
  LAYER = document.createElement('canvas'); LAYER.width = W; LAYER.height = H; LX = LAYER.getContext('2d');
  window.renderAt = renderAt; window.DUR = DUR; window.filmReady = true;
  if (Q.get('play')) { const t0 = performance.now() - (+(Q.get('t') || 0)) * 1000; const loop = () => { renderAt(((performance.now() - t0) / 1000) % DUR); requestAnimationFrame(loop); }; loop(); }
  else renderAt(+(Q.get('t') || 0));
}
boot();
})();
