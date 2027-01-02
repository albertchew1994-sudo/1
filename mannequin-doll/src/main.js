import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

/* Mannequin Doll · 360° turntable — fully procedural (no external assets). */

const TAU = Math.PI * 2;
const V3 = THREE.Vector3;
const lerp = (a, b, t) => a + (b - a) * t;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const smooth = (e0, e1, x) => { const t = clamp((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t); };
let seed = 7;
const rand = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };

/* ---------- ring profiles → smooth lofted surfaces ---------- */
// ring: [y, halfWidth(x), halfDepth(z), zOffset, frontGapHalfAngle]
const R = (a) => a.map(([y, rx, rz, z = 0, g = 0]) => ({ y, rx, rz, z, g }));
const cr = (a, b, c, d, t) => { const t2 = t * t, t3 = t2 * t; return 0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (3 * b - a - 3 * c + d) * t3); };
function dense(rings, steps) {
  if (steps <= 1) return rings.map((r) => ({ ...r }));
  const n = rings.length, out = [], at = (i) => rings[clamp(i, 0, n - 1)];
  for (let i = 0; i < n - 1; i++) for (let s = 0; s < steps; s++) {
    const o = {}, t = s / steps;
    for (const k in rings[i]) o[k] = cr(at(i - 1)[k], at(i)[k], at(i + 1)[k], at(i + 2)[k], t);
    out.push(o);
  }
  out.push({ ...rings[n - 1] });
  return out;
}
function sampler(rings) {
  const d = dense(rings, 24);
  return (y) => {
    if (y <= d[0].y) return { ...d[0] };
    for (let i = 1; i < d.length; i++) if (d[i].y >= y) {
      const a = d[i - 1], b = d[i], t = (y - a.y) / ((b.y - a.y) || 1), o = {};
      for (const k in a) o[k] = lerp(a[k], b[k], t);
      return o;
    }
    return { ...d[d.length - 1] };
  };
}
function loft(rings, o = {}) {
  const seg = o.seg ?? 48, d = dense(rings, o.steps ?? 8), cols = seg + 1, rows = d.length;
  const full = !o.gap, pos = [], uv = [], idx = [];
  let v = 0;
  for (let i = 0; i < rows; i++) {
    const r = d[i];
    if (i) { const a = d[i - 1]; v += Math.hypot(r.y - a.y, (r.rx - a.rx + r.rz - a.rz) / 2, r.z - a.z); }
    const ps = o.gap ? r.g : 0, pl = o.gap ? TAU - 2 * r.g : TAU;
    for (let j = 0; j <= seg; j++) {
      const phi = ps + (j / seg) * pl;
      pos.push(r.rx * Math.sin(phi), r.y, r.z + r.rz * Math.cos(phi));
      uv.push(o.uNorm ? (j / seg) * o.uNorm : phi * (o.uR ?? 0.16), o.vNorm ? (o.vFlip ? 1 - i / (rows - 1) : i / (rows - 1)) : v);
    }
  }
  for (let i = 0; i < rows - 1; i++) for (let j = 0; j < seg; j++) {
    const a = i * cols + j, b = a + cols;
    idx.push(a, a + 1, b + 1, a, b + 1, b);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  const n = g.attributes.normal;
  if (full) for (let i = 0; i < rows; i++) { // weld the seam
    const a = i * cols, b = a + seg;
    const x = n.getX(a) + n.getX(b), y = n.getY(a) + n.getY(b), z = n.getZ(a) + n.getZ(b), l = Math.hypot(x, y, z) || 1;
    n.setXYZ(a, x / l, y / l, z / l); n.setXYZ(b, x / l, y / l, z / l);
  }
  for (const [i, s] of [[0, -1], [rows - 1, 1]]) if (Math.max(d[i].rx, d[i].rz) < 0.004) for (let j = 0; j <= seg; j++) n.setXYZ(i * cols + j, 0, s, 0);
  return g;
}
const grow = (samp, ys, dr) => ys.map((y) => { const t = samp(y); return { y, rx: t.rx + dr, rz: t.rz + dr, z: t.z, g: 0 }; });
const band = (y0, y1, rx, rz, z, o = {}) => loft([{ y: y0, rx, rz, z, g: 0 }, { y: y1, rx: rx - (o.taper ?? 0), rz: rz - (o.taper ?? 0), z, g: 0 }], { steps: 1, seg: o.seg ?? 72, vNorm: true, vFlip: o.vFlip, uR: o.uR });
const tube = (pts, r, o = {}) => new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts, !!o.closed, 'centripetal'), o.seg ?? 64, r, o.radial ?? 8, !!o.closed);

/* ---------- procedural textures ---------- */
function tex(w, h, draw, rep = [1, 1]) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; t.repeat.set(...rep);
  return t;
}
const speckle = (c, w, h, a, n) => { for (let i = 0; i < n; i++) { const v = (rand() * 255) | 0; c.fillStyle = `rgba(${v},${v},${v},${a})`; c.fillRect(rand() * w, rand() * h, 1.5, 1.5); } };
const diag = (c, w, h, col, a, step) => { c.globalAlpha = a; c.strokeStyle = col; for (let i = -h; i < w; i += step) { c.beginPath(); c.moveTo(i, 0); c.lineTo(i + h, h); c.stroke(); } c.globalAlpha = 1; };
const plaidTex = tex(256, 256, (c, w, h) => {
  c.fillStyle = '#6f9bab'; c.fillRect(0, 0, w, h);
  const bands = [[0, 70, '#3f3029', 0.62], [96, 26, '#b0d0da', 0.4], [150, 56, '#3f3029', 0.58], [214, 14, '#2f4a63', 0.5]];
  const lines = [[84, 3, '#efe6d2', 0.85], [132, 2, '#efe6d2', 0.7], [232, 3, '#2a2220', 0.6]];
  for (const hz of [1, 0]) {
    for (const [o, s, col, a] of bands) { c.globalAlpha = a; c.fillStyle = col; hz ? c.fillRect(0, o, w, s) : c.fillRect(o, 0, s, h); }
    for (const [o, s, col, a] of lines) { c.globalAlpha = a; c.fillStyle = col; hz ? c.fillRect(0, o, w, s) : c.fillRect(o, 0, s, h); }
  }
  c.globalAlpha = 1; diag(c, w, h, '#000', 0.07, 3); speckle(c, w, h, 0.05, 3000);
}, [7, 7]);
const heatherTex = tex(128, 128, (c, w, h) => { c.fillStyle = '#8e8e94'; c.fillRect(0, 0, w, h); speckle(c, w, h, 0.16, 5000); }, [14, 14]);
const denimTex = tex(128, 128, (c, w, h) => { c.fillStyle = '#26272d'; c.fillRect(0, 0, w, h); diag(c, w, h, '#5d606b', 0.2, 3); speckle(c, w, h, 0.12, 2500); }, [16, 16]);
const laceTex = tex(256, 64, (c, w, h) => {
  const sc = 32; c.fillStyle = '#bdbdc2';
  c.beginPath(); c.moveTo(0, h); c.lineTo(0, 18);
  for (let x = 0; x < w; x += sc) c.arc(x + sc / 2, 18, sc / 2, Math.PI, 0);
  c.lineTo(w, h); c.closePath(); c.fill();
  c.globalCompositeOperation = 'destination-out';
  for (let x = 0; x < w; x += sc) {
    const cx = x + sc / 2;
    for (let k = 0; k < 6; k++) { const a = (k / 6) * TAU; c.beginPath(); c.arc(cx + Math.cos(a) * 7, 36 + Math.sin(a) * 7, 3.2, 0, TAU); c.fill(); }
    for (const [px, py, r] of [[cx, 12, 3], [x, 50, 4], [cx, 56, 2.2]]) { c.beginPath(); c.arc(px, py, r, 0, TAU); c.fill(); }
  }
});
const hairTex = tex(64, 4, (c, w, h) => { for (let x = 0; x < w; x++) { const v = 150 + ((rand() * 105) | 0); c.fillStyle = `rgb(${v},${v},${v})`; c.fillRect(x, 0, 1, h); } }, [2, 1]);
const ribTex = tex(64, 8, (c, w, h) => { c.fillStyle = '#f7f7f4'; c.fillRect(0, 0, w, h); c.fillStyle = '#d6d6d0'; for (let x = 0; x < w; x += 4) c.fillRect(x, 0, 1.5, h); });

/* ---------- materials ---------- */
const P = (o) => new THREE.MeshPhysicalMaterial(o), S = (o) => new THREE.MeshStandardMaterial(o), DS = THREE.DoubleSide;
const M = {
  skin: P({ color: 0xf4d8c8, roughness: 0.5, sheen: 0.5, sheenColor: 0xffc8b6, sheenRoughness: 0.55, clearcoat: 0.06 }),
  man: P({ color: 0xefebe5, roughness: 0.38, clearcoat: 0.35, clearcoatRoughness: 0.35 }),
  manJ: P({ color: 0xc9bfb3, roughness: 0.45, clearcoat: 0.2 }),
  eye: P({ color: 0x24170f, roughness: 0.15, clearcoat: 1 }),
  white: S({ color: 0xffffff, roughness: 0.3 }),
  lash: S({ color: 0x1c120d, roughness: 0.6 }),
  brow: S({ color: 0x4a3328, roughness: 0.8 }),
  lip: P({ color: 0xd9776f, roughness: 0.35, clearcoat: 0.5 }),
  blush: new THREE.MeshBasicMaterial({ color: 0xff9a8c, transparent: true, opacity: 0.28, depthWrite: false }),
  dress: P({ map: heatherTex, roughness: 0.85, sheen: 0.6, sheenColor: 0xdddde4, side: DS }),
  lace: P({ map: laceTex, alphaTest: 0.5, roughness: 0.8, side: DS }),
  plaid: P({ map: plaidTex, roughness: 0.9, sheen: 0.7, sheenColor: 0xbfd4dc, side: DS }),
  button: S({ color: 0xf1ece0, roughness: 0.3 }),
  silver: S({ color: 0xdedfe3, metalness: 1, roughness: 0.18 }),
  sock: P({ map: ribTex, roughness: 0.9, sheen: 0.4 }),
  shoe: P({ color: 0xfbfaf7, roughness: 0.35, clearcoat: 0.4 }),
  sole: S({ color: 0xebe7de, roughness: 0.7 }),
  green: S({ color: 0x2e6a4e, roughness: 0.45 }),
  tee: P({ color: 0xcddbe1, roughness: 0.85, sheen: 0.6, sheenColor: 0xffffff, side: DS }),
  denim: P({ map: denimTex, roughness: 0.9, side: DS }),
  frame: P({ color: 0xc09794, roughness: 0.25, clearcoat: 0.8 }),
  lens: P({ color: 0xf6e2e4, roughness: 0.05, transparent: true, opacity: 0.16, depthWrite: false }),
  band: S({ color: 0x18181b, roughness: 0.6 }),
};

/* ---------- renderer, scene, lights ---------- */
const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
const scene = new THREE.Scene();
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.55;

const camera = new THREE.PerspectiveCamera(27, 1, 0.05, 50);
const controls = new OrbitControls(camera, canvas);
Object.assign(controls, { enableDamping: true, dampingFactor: 0.08, enablePan: false, minDistance: 1.3, maxDistance: 8, minPolarAngle: 0.15, maxPolarAngle: 1.72 });
controls.target.set(0, 0.86, 0);

const key = new THREE.DirectionalLight(0xfff1e4, 2.3);
key.position.set(2.4, 4.2, 3.2); key.castShadow = true; key.shadow.mapSize.set(2048, 2048);
Object.assign(key.shadow.camera, { left: -1.2, right: 1.2, top: 2.1, bottom: -0.3, near: 0.5, far: 12 });
key.shadow.bias = -0.0004; key.shadow.normalBias = 0.02; key.shadow.radius = 4;
scene.add(key);
const fill = new THREE.DirectionalLight(0xdfe9ff, 0.55); fill.position.set(-3, 2, 1.5); scene.add(fill);
const rim = new THREE.DirectionalLight(0xffffff, 1.3); rim.position.set(-1, 3, -4); scene.add(rim);
scene.add(new THREE.HemisphereLight(0xffffff, 0xd9cfc6, 0.35));
const floor = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), new THREE.ShadowMaterial({ opacity: 0.16 }));
floor.rotation.x = -Math.PI / 2; floor.position.y = -0.06; floor.receiveShadow = true; scene.add(floor);

const turntable = new THREE.Group(); scene.add(turntable);
const ped = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.53, 0.06, 96), S({ color: 0xf3eee8, roughness: 0.6 }));
ped.position.y = -0.03; ped.receiveShadow = ped.castShadow = true; turntable.add(ped);
const trim = new THREE.Mesh(new THREE.TorusGeometry(0.505, 0.006, 8, 128), S({ color: 0x8aa9b3, roughness: 0.4, metalness: 0.3 }));
trim.rotation.x = Math.PI / 2; trim.position.y = -0.002; turntable.add(trim);

/* ---------- skeleton ---------- */
const body = new THREE.Group(); turntable.add(body);
const HY = 0.92, J = {}, parts = [];
const joint = (name, parent, x, y, z) => { const g = new THREE.Group(); g.position.set(x, y, z); parent.add(g); return (J[name] = g); };
function add(parent, geo, mat, o = {}) {
  const m = new THREE.Mesh(geo, mat);
  m.castShadow = o.cast ?? true; m.receiveShadow = true;
  if (o.pos) m.position.copy(o.pos);
  if (o.rot) m.rotation.set(...o.rot);
  if (o.scale) m.scale.set(...o.scale);
  parent.add(m); parts.push({ m, looks: o.looks, role: o.role });
  return m;
}
const reg = (m, o) => { parts.push({ m, looks: o.looks, role: o.role }); return m; };

const hips = joint('hips', body, 0, HY, 0);
const neck = joint('neck', hips, 0, 1.42 - HY, -0.006);
const head = joint('head', neck, 0, 0.08, 0);
const side = {};
for (const [s, k] of [[1, 'L'], [-1, 'R']]) {
  const sh = joint('shoulder' + k, hips, 0.172 * s, 1.372 - HY, -0.005);
  const el = joint('elbow' + k, sh, 0, -0.28, 0);
  const wr = joint('wrist' + k, el, 0, -0.24, 0);
  const hp = joint('hip' + k, hips, 0.085 * s, 0.88 - HY, 0);
  const kn = joint('knee' + k, hp, 0, -0.42, 0);
  const an = joint('ankle' + k, kn, 0, -0.38, 0);
  side[k] = { s, sh, el, wr, hp, kn, an };
}

/* ---------- body ---------- */
const TORSO = R([
  [0.790, 0.001, 0.001, -0.005], [0.800, 0.060, 0.045, -0.005], [0.825, 0.125, 0.088, -0.008],
  [0.860, 0.157, 0.106, -0.012], [0.905, 0.168, 0.112, -0.014], [0.950, 0.160, 0.104, -0.008],
  [1.000, 0.135, 0.088, -0.002], [1.055, 0.118, 0.080, 0.000], [1.110, 0.126, 0.083, 0.003],
  [1.170, 0.142, 0.094, 0.012], [1.225, 0.150, 0.104, 0.020], [1.275, 0.154, 0.096, 0.010],
  [1.325, 0.163, 0.084, 0.000], [1.370, 0.158, 0.074, -0.006], [1.400, 0.115, 0.062, -0.008],
  [1.425, 0.052, 0.046, -0.008], [1.440, 0.001, 0.001, -0.008],
]);
const torsoAt = sampler(TORSO);
const toHips = (rings) => rings.map((r) => ({ ...r, y: r.y - HY }));
const HEAD = R([
  [-0.030, 0.001, 0.001, 0.040], [-0.022, 0.022, 0.020, 0.036], [-0.005, 0.045, 0.045, 0.026],
  [0.020, 0.064, 0.068, 0.016], [0.055, 0.079, 0.088, 0.008], [0.095, 0.087, 0.097, 0.001],
  [0.140, 0.089, 0.099, -0.005], [0.180, 0.080, 0.090, -0.009], [0.212, 0.056, 0.066, -0.010],
  [0.232, 0.025, 0.030, -0.010], [0.238, 0.001, 0.001, -0.010],
]);
const UPPER = R([[-0.285, 0.001, 0.001], [-0.28, 0.024, 0.024], [-0.265, 0.031, 0.03], [-0.2, 0.036, 0.035], [-0.11, 0.042, 0.04], [-0.03, 0.047, 0.045], [0.02, 0.04, 0.038], [0.035, 0.001, 0.001]]);
const FORE = R([[-0.245, 0.001, 0.001], [-0.24, 0.017, 0.015], [-0.225, 0.021, 0.018], [-0.15, 0.028, 0.024], [-0.06, 0.034, 0.03], [-0.01, 0.031, 0.029], [0.01, 0.001, 0.001]]);
const HAND = R([[-0.165, 0.001, 0.001, 0.004], [-0.158, 0.007, 0.012, 0.004], [-0.14, 0.01, 0.022, 0.003], [-0.095, 0.013, 0.03, 0.002], [-0.055, 0.016, 0.033], [-0.02, 0.015, 0.026], [0, 0.012, 0.018], [0.008, 0.001, 0.001]]);
const THIGH = R([[-0.43, 0.001, 0.001], [-0.425, 0.032, 0.032], [-0.405, 0.042, 0.042], [-0.33, 0.052, 0.054, 0.003], [-0.22, 0.064, 0.066, 0.004], [-0.11, 0.074, 0.076, 0.002], [-0.02, 0.08, 0.082, -0.004], [0.04, 0.07, 0.074, -0.008], [0.07, 0.001, 0.001, -0.008]]);
const thighAt = sampler(THIGH);
const SHIN = R([[-0.385, 0.001, 0.001], [-0.38, 0.018, 0.018], [-0.36, 0.024, 0.024], [-0.3, 0.028, 0.029, -0.002], [-0.2, 0.036, 0.038, -0.006], [-0.11, 0.043, 0.046, -0.009], [-0.04, 0.043, 0.044, -0.004], [0, 0.04, 0.04], [0.015, 0.001, 0.001]]);
const shinAt = sampler(SHIN);
// foot is lofted along y, then rotated so y → forward (+z) and the ring z-offset → downward
const FOOT = R([[-0.048, 0.001, 0.001, 0.05], [-0.042, 0.018, 0.022, 0.05], [-0.025, 0.028, 0.03, 0.047], [0.01, 0.032, 0.036, 0.042], [0.06, 0.036, 0.027, 0.052], [0.11, 0.039, 0.018, 0.061], [0.15, 0.031, 0.014, 0.065], [0.168, 0.016, 0.01, 0.067], [0.174, 0.001, 0.001, 0.067]]);
const footGeo = (r) => loft(r, { seg: 40 }).rotateX(Math.PI / 2);

const BODY = { role: 'body' }, JOINT = { role: 'joint' };
add(hips, loft(toHips(TORSO), { seg: 64, steps: 10 }), M.skin, BODY);
add(neck, loft(R([[-0.05, 0.043, 0.045], [0, 0.042, 0.044], [0.06, 0.04, 0.042], [0.11, 0.04, 0.042]]), { seg: 32 }), M.skin, BODY);
const headGeo = loft(HEAD, { seg: 64, steps: 10 });
add(head, headGeo, M.skin, BODY);
for (const s of [1, -1]) add(head, new THREE.SphereGeometry(1, 20, 14), M.skin, { ...BODY, pos: new V3(0.086 * s, 0.085, -0.006), scale: [0.012, 0.022, 0.016] });
const ball = (p, r) => add(p, new THREE.SphereGeometry(r, 32, 20), M.skin, JOINT);
for (const { s, sh, el, wr, hp, kn, an } of Object.values(side)) {
  ball(sh, 0.05); add(sh, loft(UPPER, { seg: 32 }), M.skin, BODY);
  ball(el, 0.031); add(el, loft(FORE, { seg: 32 }), M.skin, BODY);
  ball(wr, 0.0195); add(wr, loft(HAND, { seg: 32 }), M.skin, BODY);
  add(wr, new THREE.CapsuleGeometry(0.0085, 0.03, 6, 12), M.skin, { ...BODY, pos: new V3(-0.006 * s, -0.05, 0.024), rot: [-0.55, 0, 0.25 * s] });
  ball(hp, 0.074); add(hp, loft(THIGH, { seg: 40 }), M.skin, BODY);
  ball(kn, 0.042); add(kn, loft(SHIN, { seg: 40 }), M.skin, BODY);
  ball(an, 0.025); add(an, footGeo(FOOT), M.skin, BODY);
}

/* ---------- doll face (hidden on the plain mannequin) ---------- */
const DOLL = { looks: ['plaid', 'park'] };
{
  const face = new THREE.Group();
  const probe = new THREE.Mesh(headGeo, new THREE.MeshBasicMaterial({ side: DS })); probe.updateMatrixWorld();
  const rc = new THREE.Raycaster(), sph = new THREE.SphereGeometry(1, 24, 16);
  const place = (geo, mat, x, y, out, scale, rz = 0) => {
    rc.set(new V3(x, y, 0.5), new V3(0, 0, -1));
    const h = rc.intersectObject(probe)[0], n = h.face.normal.clone();
    if (n.z < 0) n.negate();
    const m = new THREE.Mesh(geo, mat);
    m.position.copy(h.point).addScaledVector(n, out);
    m.lookAt(h.point.clone().add(n)); m.rotateZ(rz);
    if (scale) m.scale.set(...scale);
    m.receiveShadow = true; face.add(m);
    return m;
  };
  for (const s of [1, -1]) {
    place(sph, M.eye, 0.035 * s, 0.083, -0.003, [0.0175, 0.021, 0.008]);
    place(sph, M.white, 0.035 * s + 0.006, 0.09, 0.004, [0.0045, 0.0045, 0.002]);
    place(sph, M.white, 0.035 * s - 0.005, 0.076, 0.004, [0.0022, 0.0022, 0.001]);
    place(new THREE.TorusGeometry(0.0205, 0.0022, 6, 24, Math.PI * 0.95), M.lash, 0.035 * s, 0.0835, 0.001, [1, 1.08, 1], Math.PI * 0.025);
    place(new THREE.CapsuleGeometry(0.0026, 0.026, 4, 8), M.brow, 0.037 * s, 0.119, 0.001, null, Math.PI / 2 + 0.1 * s);
    place(sph, M.blush, 0.052 * s, 0.054, 0.002, [0.02, 0.013, 0.003]);
  }
  place(sph, M.skin, 0, 0.056, -0.001, [0.0075, 0.007, 0.007]);
  place(sph, M.lip, 0, 0.027, -0.002, [0.0145, 0.0058, 0.006]);
  head.add(face); reg(face, DOLL);
}

/* ---------- hair: strands grown over the scalp, draped around the body ---------- */
const HC = new V3(0, 0.105, -0.004), HE = new V3(0.09, 0.134, 0.1);
const hairline = (phi) => 0.02 + 0.6 * Math.cos(phi) + 0.02 * Math.cos(2 * phi);
function buildHair(o) {
  seed = o.seed;
  const pos = [], col = [], uv = [], idx = [], base = new THREE.Color(o.color);
  const zc = (y) => (1.5 + y > 1.43 ? -0.006 : torsoAt(1.5 + y).z);
  const clearance = (y, th) => {
    const Y = 1.5 + y; if (Y > 1.44) return 0.05;
    const t = torsoAt(Y), dy = Y - 1.372;
    const rx = Math.abs(dy) < 0.065 ? Math.max(t.rx, 0.172 + Math.sqrt(0.065 ** 2 - dy * dy)) : t.rx;
    return 1 / Math.hypot(Math.sin(th) / rx, Math.cos(th) / t.rz);
  };
  const onE = (az, el, k) => new V3(HE.x * k * Math.cos(el) * Math.sin(az), HC.y + HE.y * k * Math.sin(el), HC.z + HE.z * k * Math.cos(el) * Math.cos(az));
  const proj = (p, k) => { const d = p.clone().sub(HC); return HC.clone().add(d.divideScalar(Math.hypot(d.x / (HE.x * k), d.y / (HE.y * k), d.z / (HE.z * k)))); };
  const radial = (p, out) => {
    const hb = smooth(-0.01, 0.08, p.y), h = p.clone().sub(HC).normalize();
    const bx = p.x, bz = p.z - zc(p.y), bl = Math.hypot(bx, bz) || 1;
    return out.set(lerp(bx / bl, h.x, hb), lerp(0, h.y, hb), lerp(bz / bl, h.z, hb)).normalize();
  };
  const SEG = 6, Pt = new V3(), T = new V3(), Rv = new V3(), Bv = new V3(), Nv = new V3();
  for (let i = 0; i < o.count; i++) {
    const phi = -Math.PI + ((i + 0.5) / o.count) * TAU + (rand() - 0.5) * (TAU / o.count) * 0.8;
    const s = phi >= 0 ? 1 : -1, a = Math.abs(phi), layer = 1.05 + rand() * o.layers;
    const root = proj(new V3(o.partX + s * 0.004, HC.y + HE.y, lerp(0.05, -0.05, smooth(0.2, 2.4, a))), 1.03);
    const pts = [root], curtain = a < o.phiT, elH = hairline(phi);
    const hp = onE(phi, curtain ? elH : Math.max(elH, -0.05), layer);
    for (let k = 1; k <= 5; k++) pts.push(proj(root.clone().lerp(hp, k / 5), layer + 0.015 * Math.sin((Math.PI * k) / 5)));
    if (curtain) for (let k = 1; k <= 4; k++) { const t = k / 4; pts.push(onE(lerp(phi, s * o.phiT, t), lerp(elH, 0.1, t), layer + o.puff * Math.sin(Math.PI * t) + 0.012 * t)); }
    const st = pts[pts.length - 1], th0 = Math.atan2(st.x, st.z - zc(st.y));
    let rad = Math.hypot(st.x, st.z - zc(st.y));
    const front = a < o.frontCut;
    const thT = front ? s * lerp(0.45, 0.98, a / o.frontCut) : s * lerp(1.95, Math.PI + 0.16, (a - o.frontCut) / (Math.PI - o.frontCut));
    const yEnd = (front ? o.endFront : o.endBack) + (rand() - 0.5) * o.jitter;
    const phase = rand() * TAU, amp = o.wave * (0.7 + rand() * 0.6);
    let dist = 0;
    for (let y = st.y - 0.03; y > yEnd; y -= 0.03) {
      dist += 0.03;
      const th = lerp(th0, thT, smooth(st.y, st.y - 0.24, y));
      const need = clearance(y, th) + o.margin + (layer - 1.05) * 0.4;
      rad = Math.max(lerp(rad, need, o.pull), need);
      const ramp = smooth(0, 0.14, dist), w = amp * ramp * Math.sin((dist / o.lambda) * TAU + phase);
      const rr = rad + Math.abs(amp * 0.6 * ramp * Math.cos((dist / o.lambda) * TAU + phase));
      pts.push(new V3(rr * Math.sin(th) + w * Math.cos(th), y, zc(y) + rr * Math.cos(th) - w * Math.sin(th)));
    }
    const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal'), L = curve.getLength();
    const N = Math.max(10, Math.round(L / 0.011)), wMul = 0.8 + rand() * 0.45, shade = 0.78 + rand() * 0.34, v0 = pos.length / 3;
    for (let n = 0; n <= N; n++) {
      const t = n / N, sl = t * L;
      curve.getPointAt(t, Pt); curve.getTangentAt(t, T); radial(Pt, Rv);
      Bv.crossVectors(T, Rv).normalize(); Nv.crossVectors(Bv, T).normalize();
      const taper = 1 - 0.88 * smooth(L - o.taper, L, sl);
      const w = lerp(o.wScalp, o.wHang, smooth(0.02, 0.22, sl)) * taper * wMul, th = o.thick * (0.35 + 0.65 * taper);
      const dark = lerp(0.82, 1, smooth(0, 0.25, sl));
      for (let j = 0; j < SEG; j++) {
        const ang = (j / SEG) * TAU, cx = Math.cos(ang) * w, cy = Math.sin(ang) * th;
        pos.push(Pt.x + Bv.x * cx + Nv.x * cy, Pt.y + Bv.y * cx + Nv.y * cy, Pt.z + Bv.z * cx + Nv.z * cy);
        const c = shade * dark * (0.92 + 0.08 * Math.sin(ang));
        col.push(base.r * c, base.g * c, base.b * c); uv.push(j / SEG, sl * 6);
      }
    }
    for (let n = 0; n < N; n++) for (let j = 0; j < SEG; j++) {
      const a0 = v0 + n * SEG + j, b0 = v0 + n * SEG + ((j + 1) % SEG);
      idx.push(a0, b0, b0 + SEG, a0, b0 + SEG, a0 + SEG);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();
  const grp = new THREE.Group();
  const strands = new THREE.Mesh(g, P({ vertexColors: true, map: hairTex, roughness: 0.48, sheen: 0.8, sheenColor: base.clone().offsetHSL(0, -0.1, 0.25), sheenRoughness: 0.35, side: DS }));
  strands.castShadow = strands.receiveShadow = true; grp.add(strands);
  const cs = 72, crows = 16, cp = [], ci = [];
  for (let r = 0; r <= crows; r++) for (let j = 0; j <= cs; j++) {
    const phi = -Math.PI + (j / cs) * TAU, p = onE(phi, lerp(hairline(phi) - 0.04, Math.PI / 2, r / crows), 1.035);
    cp.push(p.x, p.y, p.z);
  }
  for (let r = 0; r < crows; r++) for (let j = 0; j < cs; j++) { const a0 = r * (cs + 1) + j, c0 = a0 + cs + 1; ci.push(a0, a0 + 1, c0 + 1, a0, c0 + 1, c0); }
  const cg = new THREE.BufferGeometry(); cg.setAttribute('position', new THREE.Float32BufferAttribute(cp, 3)); cg.setIndex(ci); cg.computeVertexNormals();
  const cap = new THREE.Mesh(cg, P({ color: base.clone().multiplyScalar(0.8), roughness: 0.6, side: DS })); cap.receiveShadow = true; grp.add(cap);
  return grp;
}
const LOOK1 = { looks: ['plaid'] }, LOOK2 = { looks: ['park'] };
reg(head.add(buildHair({ seed: 11, color: 0x3d2a22, count: 200, partX: 0.03, phiT: 1.18, frontCut: 1.52, puff: 0.07, endFront: -0.37, endBack: -0.45, jitter: 0.07, wave: 0.0095, lambda: 0.115, margin: 0.036, pull: 0.06, wScalp: 0.015, wHang: 0.024, thick: 0.006, taper: 0.09, layers: 0.07 })).children.at(-1), LOOK1);
reg(head.add(buildHair({ seed: 23, color: 0x7e5640, count: 160, partX: 0, phiT: 1.12, frontCut: 1.75, puff: 0.035, endFront: -0.6, endBack: -0.64, jitter: 0.05, wave: 0.0025, lambda: 0.2, margin: 0.016, pull: 0.09, wScalp: 0.015, wHang: 0.026, thick: 0.006, taper: 0.07, layers: 0.045 })).children.at(-1), LOOK2);

/* ---------- sneakers (both dressed looks) ---------- */
const SHOES = { looks: ['plaid', 'park'] };
for (const { an } of Object.values(side)) {
  const open = (r) => r.rx > 0.002;
  add(an, footGeo(FOOT.map((r) => ({ ...r, rx: open(r) ? r.rx + 0.009 : 0.001, rz: open(r) ? r.rz + 0.008 : 0.001, y: r.y + Math.sign(r.y) * 0.006 }))), M.shoe, SHOES);
  add(an, footGeo(FOOT.map((r) => ({ y: r.y * 1.04 + Math.sign(r.y) * 0.006, rx: open(r) ? r.rx + 0.012 : 0.001, rz: open(r) ? 0.011 : 0.001, z: 0.082, g: 0 }))), M.sole, SHOES);
  add(an, new THREE.BoxGeometry(0.03, 0.036, 0.008), M.green, { ...SHOES, pos: new V3(0, -0.048, -0.056), rot: [0.15, 0, 0] });
  for (let k = 0; k < 4; k++) add(an, new THREE.BoxGeometry(0.034, 0.004, 0.006), M.button, { ...SHOES, pos: new V3(0, -0.017 - k * 0.0045, 0.035 + k * 0.019), rot: [0.35, 0, 0] });
}

/* ---------- LOOK 1 · plaid overshirt over a grey lace slip dress ---------- */
{
  const ys = [0.905, 0.95, 1.0, 1.055, 1.11, 1.17, 1.225, 1.262, 1.275];
  const skirt = R([[0.7, 0.17, 0.118, -0.003], [0.745, 0.17, 0.117, -0.005], [0.8, 0.173, 0.116, -0.009], [0.86, 0.172, 0.119, -0.012]]);
  add(hips, loft(toHips([...skirt, ...grow(torsoAt, ys, 0.007)]), { seg: 72 }), M.dress, LOOK1);
  const tp = torsoAt(1.275), lace = { seg: 72, uR: 3.2 };
  add(hips, band(1.262 - HY, 1.292 - HY, tp.rx + 0.009, tp.rz + 0.009, tp.z, { ...lace, taper: 0.003 }), M.lace, { ...LOOK1, cast: false });
  add(hips, band(0.682 - HY, 0.712 - HY, 0.172, 0.12, -0.003, { ...lace, vFlip: true }), M.lace, { ...LOOK1, cast: false });
  for (const s of [1, -1]) { // straps
    const x = 0.074 * s;
    const sz = (y, f) => { const t = torsoAt(y); return t.z + f * (t.rz + 0.009) * Math.sqrt(Math.max(0, 1 - (x / (t.rx + 0.007)) ** 2)); };
    const pts = [[x, 1.285, sz(1.285, 1)], [x, 1.34, sz(1.34, 1)], [x * 1.05, 1.392, sz(1.392, 1) + 0.004], [x * 1.1, 1.414, -0.008], [x * 1.05, 1.392, sz(1.392, -1) - 0.004], [x, 1.34, sz(1.34, -1)], [x, 1.285, sz(1.285, -1)]];
    add(hips, tube(pts.map(([a, b, c]) => new V3(a, b - HY, c)), 0.0042, { seg: 40, radial: 6 }), M.dress, LOOK1);
  }
  const chain = [[0, 1.447, -0.054], [0.046, 1.436, -0.022], [0.05, 1.41, 0.03], [0.03, 1.372, 0.072], [0, 1.352, 0.087], [-0.03, 1.372, 0.072], [-0.05, 1.41, 0.03], [-0.046, 1.436, -0.022]];
  add(hips, tube(chain.map(([a, b, c]) => new V3(a, b - HY, c)), 0.0016, { closed: true, seg: 80, radial: 5 }), M.silver, { ...LOOK1, cast: false });
  add(hips, new THREE.SphereGeometry(0.0075, 16, 12), M.silver, { ...LOOK1, pos: new V3(0, 1.341 - HY, 0.09) });
  add(hips, new THREE.TorusGeometry(0.0105, 0.0014, 6, 24), M.silver, { ...LOOK1, pos: new V3(0, 1.341 - HY, 0.09), rot: [0.2, 0, 0.5] });

  const SHIRT = R([
    [0.775, 0.222, 0.152, -0.01, 0.5], [0.86, 0.214, 0.148, -0.012, 0.47], [0.95, 0.207, 0.141, -0.008, 0.45],
    [1.05, 0.199, 0.137, 0, 0.43], [1.15, 0.201, 0.141, 0.01, 0.42], [1.24, 0.201, 0.139, 0.012, 0.42],
    [1.31, 0.199, 0.119, 0.004, 0.43], [1.36, 0.19, 0.101, -0.004, 0.46], [1.405, 0.142, 0.083, -0.008, 0.52], [1.432, 0.086, 0.068, -0.008, 0.62],
  ]);
  add(hips, loft(toHips(SHIRT), { seg: 72, gap: true, uR: 0.2 }), M.plaid, LOOK1);
  const ds = dense(SHIRT, 6), samp = sampler(SHIRT);
  const onShirt = (y, phi, out) => { const r = samp(y); return new V3((r.rx + out) * Math.sin(phi), y - HY, r.z + (r.rz + out) * Math.cos(phi)); };
  for (const f of [1, -1]) add(hips, tube(ds.map((r) => onShirt(r.y, f > 0 ? r.g : TAU - r.g, 0.003)), 0.0065, { seg: 60, radial: 6 }), M.plaid, LOOK1);
  const extras = new THREE.Group();
  for (let k = 0; k < 5; k++) {
    const y = 1.33 - k * 0.11, phi = TAU - samp(y).g - 0.07, p = onShirt(y, phi, 0.004);
    const m = new THREE.Mesh(new THREE.CylinderGeometry(0.0065, 0.0065, 0.003, 16).rotateX(Math.PI / 2), M.button);
    m.position.copy(p); m.lookAt(p.clone().add(new V3(Math.sin(phi), 0, Math.cos(phi)))); extras.add(m);
  }
  for (const s of [1, -1]) {
    const phi = s * (samp(1.255).g + 0.33), p = onShirt(1.255, phi, 0.005);
    const pocket = new THREE.Mesh(new THREE.BoxGeometry(0.075, 0.085, 0.006), M.plaid);
    pocket.position.copy(p); pocket.lookAt(p.clone().add(new V3(Math.sin(phi), 0.1, Math.cos(phi)))); extras.add(pocket);
    const flap = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.025, 0.009), M.plaid);
    flap.position.copy(p).add(new V3(0, 0.037, 0)); flap.quaternion.copy(pocket.quaternion); extras.add(flap);
  }
  extras.traverse((m) => { m.castShadow = true; });
  hips.add(extras); reg(extras, LOOK1);
  const collar = [[0.072, 1.385, 0.075], [0.088, 1.425, 0.015], [0.066, 1.458, -0.045], [0, 1.472, -0.072], [-0.066, 1.458, -0.045], [-0.088, 1.425, 0.015], [-0.072, 1.385, 0.075]];
  add(hips, tube(collar.map(([a, b, c]) => new V3(a, b - HY, c)), 0.013, { seg: 60, radial: 10 }), M.plaid, LOOK1);
  for (const { sh, el, kn, an } of Object.values(side)) {
    add(sh, new THREE.SphereGeometry(0.067, 32, 20), M.plaid, LOOK1);
    add(sh, loft(R([[-0.3, 0.056, 0.054], [-0.2, 0.06, 0.058], [-0.1, 0.064, 0.062], [0, 0.066, 0.064], [0.03, 0.064, 0.062]]), { seg: 40, uR: 0.2 }), M.plaid, LOOK1);
    add(el, new THREE.SphereGeometry(0.054, 24, 16), M.plaid, LOOK1);
    add(el, loft(R([[-0.222, 0.044, 0.041], [-0.19, 0.05, 0.047], [-0.1, 0.055, 0.051], [0, 0.057, 0.054], [0.035, 0.057, 0.055]]), { seg: 40, uR: 0.2 }), M.plaid, LOOK1);
    add(el, loft(R([[-0.236, 0.039, 0.036], [-0.218, 0.041, 0.038]]), { seg: 32, steps: 1 }), M.plaid, LOOK1);
    const sock = [-0.392, -0.37, -0.33, -0.29, -0.25, -0.222].map((y) => { const t = shinAt(Math.max(y, -0.378)); return { y, rx: Math.max(t.rx, 0.024) + 0.0045, rz: Math.max(t.rz, 0.024) + 0.0045, z: t.z, g: 0 }; });
    add(kn, loft(sock, { seg: 40, uNorm: 10 }), M.sock, LOOK1);
    add(an, new THREE.SphereGeometry(0.0305, 24, 16), M.sock, LOOK1);
  }
}

/* ---------- LOOK 2 · crop tee, black denim shorts, glasses ---------- */
{
  add(hips, loft(toHips(grow(torsoAt, [1.095, 1.12, 1.17, 1.225, 1.275, 1.325, 1.37, 1.395, 1.412], 0.007)), { seg: 72 }), M.tee, LOOK2);
  const hm = torsoAt(1.095);
  add(hips, band(1.088 - HY, 1.104 - HY, hm.rx + 0.01, hm.rz + 0.01, hm.z), M.tee, LOOK2);
  const nt = torsoAt(1.41), rib = [];
  for (let k = 0; k < 24; k++) { const a = (k / 24) * TAU; rib.push(new V3((nt.rx + 0.007) * Math.sin(a), 1.412 - HY, nt.z + (nt.rz + 0.007) * Math.cos(a))); }
  add(hips, tube(rib, 0.0065, { closed: true, seg: 72 }), M.tee, LOOK2);
  const sr = grow(torsoAt, [0.795, 0.81, 0.84, 0.88, 0.92, 0.96, 1.0, 1.04, 1.052], 0.0065);
  sr[0].rx = sr[0].rz = 0.02;
  add(hips, loft(toHips(sr), { seg: 72 }), M.denim, LOOK2);
  const wb = torsoAt(1.035);
  add(hips, band(1.018 - HY, 1.054 - HY, wb.rx + 0.013, wb.rz + 0.013, wb.z, { uR: 0.16 }), M.denim, LOOK2);
  add(hips, new THREE.CylinderGeometry(0.0075, 0.0075, 0.004, 18).rotateX(Math.PI / 2), M.silver, { ...LOOK2, pos: new V3(0, 1.036 - HY, wb.z + wb.rz + 0.016) });
  for (const a of [0.55, -0.55, 1.5, -1.5, 2.6, -2.6, Math.PI]) add(hips, new THREE.BoxGeometry(0.009, 0.036, 0.004), M.denim, { ...LOOK2, pos: new V3((wb.rx + 0.016) * Math.sin(a), 1.036 - HY, wb.z + (wb.rz + 0.016) * Math.cos(a)), rot: [0, a, 0] });
  const seam = (pts) => add(hips, tube(pts, 0.0018, { seg: 20, radial: 5 }), M.band, { ...LOOK2, cast: false });
  seam([1.016, 0.97, 0.93, 0.905].map((y) => { const t = torsoAt(y); return new V3(0.008, y - HY, t.z + t.rz + 0.0105); }));
  for (const s of [1, -1]) seam([[1.016, 0.075], [0.985, 0.095], [0.965, 0.125], [0.955, 0.15]].map(([y, xx]) => { const t = torsoAt(y), x = xx * s; return new V3(x, y - HY, t.z + (t.rz + 0.0105) * Math.sqrt(Math.max(0, 1 - (x / (t.rx + 0.009)) ** 2))); }));
  for (const { sh, hp } of Object.values(side)) {
    add(sh, new THREE.SphereGeometry(0.053, 32, 20), M.tee, { ...LOOK2, pos: new V3(0, -0.004, 0) });
    add(sh, loft(R([[-0.108, 0.058, 0.056], [-0.1, 0.057, 0.055], [-0.05, 0.055, 0.053], [0, 0.057, 0.055], [0.03, 0.055, 0.053]]), { seg: 40 }), M.tee, LOOK2);
    add(hp, loft([-0.11, -0.1, -0.06, 0, 0.05].map((y) => { const t = thighAt(y), f = y < -0.05 ? 0.016 : 0.012; return { y, rx: t.rx + f, rz: t.rz + f, z: t.z, g: 0 }; }), { seg: 48 }), M.denim, LOOK2);
  }
  const gl = new THREE.Group();
  for (const s of [1, -1]) {
    const rimM = new THREE.Mesh(new THREE.TorusGeometry(0.026, 0.0026, 8, 48), M.frame);
    rimM.position.set(0.037 * s, 0.084, 0.116); rimM.scale.set(1.08, 0.92, 1); rimM.rotation.y = 0.12 * s; gl.add(rimM);
    const lens = new THREE.Mesh(new THREE.CircleGeometry(0.026, 40), M.lens);
    lens.position.copy(rimM.position); lens.scale.copy(rimM.scale); lens.rotation.copy(rimM.rotation); gl.add(lens);
    gl.add(new THREE.Mesh(tube([new V3(0.064 * s, 0.09, 0.108), new V3(0.086 * s, 0.092, 0.07), new V3(0.094 * s, 0.092, 0.01), new V3(0.09 * s, 0.078, -0.02)], 0.0022, { seg: 20, radial: 5 }), M.frame));
  }
  gl.add(new THREE.Mesh(tube([new V3(-0.011, 0.093, 0.118), new V3(0, 0.097, 0.121), new V3(0.011, 0.093, 0.118)], 0.0022, { seg: 10, radial: 5 }), M.frame));
  gl.traverse((m) => { if (m.isMesh) m.castShadow = m.material !== M.lens; });
  head.add(gl); reg(gl, LOOK2);
  add(J.elbowR, new THREE.TorusGeometry(0.0235, 0.0034, 8, 32), M.band, { ...LOOK2, pos: new V3(0, -0.215, 0), rot: [Math.PI / 2, 0, 0] });
}

/* ---------- poses (joint euler angles) ---------- */
const POSES = {
  stand: { head: [0.02, 0, 0], shoulderL: [0.04, 0, 0.12], shoulderR: [0.04, 0, -0.12], elbowL: [-0.14, 0, 0], elbowR: [-0.14, 0, 0], wristL: [0, 0, 0.04], wristR: [0, 0, -0.04], hipL: [0, 0, 0.035], hipR: [0, 0, -0.035], kneeL: [0.02, 0, 0], kneeR: [0.02, 0, 0], ankleL: [-0.02, 0, -0.035], ankleR: [-0.02, 0, 0.035] },
  lean: { hips: [0, 0.1, 0.035], neck: [0.02, 0, -0.02], head: [0.06, 0.12, 0.08], shoulderL: [0.45, 0, 0.1], shoulderR: [0.45, 0, -0.1], elbowL: [-0.32, 0, 0], elbowR: [-0.32, 0, 0], wristL: [0.2, 0, 0], wristR: [0.2, 0, 0], hipL: [0, -0.1, -0.035], hipR: [-0.22, 0.05, -0.06], kneeR: [0.5, 0, 0], ankleR: [0.28, 0, 0.06] },
  wave: { head: [0.03, -0.1, -0.06], shoulderL: [0.04, 0, 0.12], shoulderR: [-0.1, 0, -2.35], elbowL: [-0.14, 0, 0], elbowR: [-0.5, 0, 0], wristL: [0, 0, 0.04], wristR: [0, 0, 0], hipL: [0, 0, 0.035], hipR: [0, 0, -0.035], kneeL: [0.02, 0, 0], kneeR: [0.02, 0, 0], ankleL: [-0.02, 0, -0.035], ankleR: [-0.02, 0, 0.035] },
  tpose: { shoulderL: [0, 0, 1.5], shoulderR: [0, 0, -1.5], hipL: [0, 0, 0.05], hipR: [0, 0, -0.05], ankleL: [0, 0, -0.05], ankleR: [0, 0, 0.05] },
};
const LIFT = { mannequin: 0, plaid: 0.013, park: 0.013 };
const angles = (pose, name) => POSES[pose][name] || [0, 0, 0];

/* ---------- state & UI ---------- */
const q = new URLSearchParams(location.search);
const state = {
  look: ['mannequin', 'plaid', 'park'].includes(q.get('look')) ? q.get('look') : 'plaid',
  pose: POSES[q.get('pose')] ? q.get('pose') : 'stand',
  spinning: q.get('spin') !== '0', speed: 0.5, dir: 1,
};
function applyLook() {
  const man = state.look === 'mannequin';
  for (const p of parts) {
    p.m.visible = !p.looks || p.looks.includes(state.look);
    if (p.role === 'body') p.m.material = man ? M.man : M.skin;
    if (p.role === 'joint') p.m.material = man ? M.manJ : M.skin;
  }
}
applyLook();
for (const n in J) J[n].rotation.set(...angles(state.pose, n));
body.position.y = LIFT[state.look];
if (q.has('angle')) turntable.rotation.y = parseFloat(q.get('angle'));

const $ = (s) => document.querySelector(s), $$ = (s) => document.querySelectorAll(s);
const CAPTION = { mannequin: 'Plain ball-jointed mannequin', plaid: 'Look 1 · plaid overshirt, grey lace slip dress, crew socks', park: 'Look 2 · baby-blue crop tee, black denim shorts, glasses' };
function syncUI() {
  $$('[data-look]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.look === state.look));
  $$('[data-pose]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.pose === state.pose));
  $('#spin').setAttribute('aria-pressed', state.spinning);
  $('#spin span').textContent = state.spinning ? 'Pause' : 'Spin';
  $('#spin .ico').textContent = state.spinning ? '❚❚' : '▶';
  $('#caption').textContent = CAPTION[state.look];
}
let viewTarget = null;
$$('[data-look]').forEach((b) => b.addEventListener('click', () => { state.look = b.dataset.look; applyLook(); syncUI(); }));
$$('[data-pose]').forEach((b) => b.addEventListener('click', () => { state.pose = b.dataset.pose; syncUI(); }));
$('#spin').addEventListener('click', () => { state.spinning = !state.spinning; viewTarget = null; syncUI(); });
$('#dir').addEventListener('click', () => { state.dir *= -1; $('#dir').classList.toggle('flip', state.dir < 0); });
$('#speed').addEventListener('input', (e) => { state.speed = parseFloat(e.target.value); });
$$('[data-view]').forEach((b) => b.addEventListener('click', () => {
  const want = { front: 0, side: -Math.PI / 2, back: Math.PI }[b.dataset.view], cur = turntable.rotation.y;
  viewTarget = cur + Math.atan2(Math.sin(want - cur), Math.cos(want - cur));
  state.spinning = false; syncUI();
}));
$('#shot').addEventListener('click', () => {
  renderer.render(scene, camera);
  const a = document.createElement('a');
  a.href = canvas.toDataURL('image/png'); a.download = `mannequin-doll-${state.look}-${state.pose}.png`;
  document.body.appendChild(a); a.click(); a.remove();
});
window.addEventListener('keydown', (e) => {
  if (e.target.tagName === 'INPUT') return;
  if (e.code === 'Space') { e.preventDefault(); $('#spin').click(); }
  const k = { Digit1: 'mannequin', Digit2: 'plaid', Digit3: 'park' }[e.code];
  if (k) $(`[data-look="${k}"]`).click();
});
syncUI();

/* ---------- layout: keep the figure clear of the control panel ---------- */
function layout() {
  const w = window.innerWidth, h = window.innerHeight, wide = w >= 860, panel = $('#panel').getBoundingClientRect();
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  if (wide) camera.setViewOffset(w, h, Math.round(panel.width / 2 + 12), 0, w, h);
  else camera.setViewOffset(w, h, 0, Math.round(panel.height / 2), w, h);
  const usableH = wide ? h : h - panel.height - 16;
  const visFrac = usableH / h;
  const halfV = THREE.MathUtils.degToRad(camera.fov / 2);
  const needH = 2.3 / visFrac, needW = 1.25 / camera.aspect * (wide ? w / (w - panel.width) : 1);
  const dist = Math.max(needH, needW) / 2 / Math.tan(halfV);
  if (!layout.done) { camera.position.set(0, 1.0, dist); layout.done = true; }
  camera.updateProjectionMatrix();
}
window.addEventListener('resize', layout);
layout();

/* ---------- loop ---------- */
const timer = new THREE.Timer();
renderer.setAnimationLoop((now) => {
  timer.update(now);
  const dt = Math.min(timer.getDelta(), 0.05), t = timer.getElapsed(), k = 1 - Math.exp(-dt * 7);
  if (state.spinning) turntable.rotation.y += state.speed * state.dir * dt;
  else if (viewTarget !== null) {
    turntable.rotation.y += (viewTarget - turntable.rotation.y) * k;
    if (Math.abs(viewTarget - turntable.rotation.y) < 1e-4) viewTarget = null;
  }
  for (const n in J) {
    const a = angles(state.pose, n), r = J[n].rotation;
    r.x += (a[0] - r.x) * k; r.y += (a[1] - r.y) * k; r.z += (a[2] - r.z) * k;
  }
  if (state.pose === 'wave') J.wristR.rotation.z = Math.sin(t * 6) * 0.35;
  body.position.y += (LIFT[state.look] - body.position.y) * k;
  hips.position.y = HY + Math.sin(t * 1.6) * 0.0015;
  controls.update();
  renderer.render(scene, camera);
});
document.body.classList.add('ready');
window.__doll = { state, applyLook, turntable, J, angles, snap: () => { for (const n in J) J[n].rotation.set(...angles(state.pose, n)); body.position.y = LIFT[state.look]; } };
