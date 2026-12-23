// Gestos e painéis holográficos de cada ação da Helena.
import * as T from "./vendor.js";

// Mãos (veja HAND em personagem.js) e rosto de cada ação. A legenda e a duração ficam em helena.js.
export const HANDS = {
  tap:    {at: [.125, -.235, .15], fingers: [-.05, 1, .1], palm: [-.1, 0, 1], elbow: [.7, -1, -.1], curl: [.6, 0, .9, 1.2, 1.3]},
  sweep:  {at: [.13, -.235, .15], fingers: [-.1, 1, .1], palm: [-.2, 0, 1], elbow: [.7, -1, -.1], curl: [.1, .05, .05, .1, .15]},
  type:   {at: [.075, -.285, .19], fingers: [-.22, .12, 1], palm: [0, -1, .1], elbow: [.9, -1, -.4], curl: [.3, .45, .4, .4, .5]},
  brow:   {at: [.085, .075, .115], fingers: [-1, .3, .1], palm: [0, -.75, -.6], elbow: [1, -.35, .1], curl: [.1, .08, .06, .08, .12]},
  phones: {at: [.14, -.01, .03], fingers: [-.25, 1, .05], palm: [-1, 0, .1], elbow: [1, -.8, .2], curl: [.2, .1, .3, .5, .6]},
  temple: {at: [.105, -.005, .075], fingers: [-.5, 1, -.1], palm: [-.8, -.2, -.4], elbow: [.9, -1, .2], curl: [.7, .05, 1.2, 1.4, 1.5]},
  thumb:  {at: [.15, -.215, .16], fingers: [-1, .05, .15], palm: [.1, .1, -1], elbow: [.6, -1, -.1], curl: [-.2, 1.45, 1.5, 1.5, 1.5]},
  wave:   {at: [.205, -.045, .1], fingers: [.1, 1, 0], palm: [0, 0, 1], elbow: [.8, -1, 0], curl: [.1, .05, .05, .08, .12]},
  heart:  {at: [.045, -.225, .125], fingers: [-1, .35, .05], palm: [0, .05, -1], elbow: [.8, -1, -.1], curl: [.15, .1, .1, .12, .15]},
  point:  {at: [.165, -.15, .13], fingers: [.05, 1, .05], palm: [-.2, 0, 1], elbow: [.6, -1, -.1], curl: [1, 0, 1.45, 1.5, 1.5]},
  hair:   {at: [.112, -.02, .06], fingers: [.05, 1, -.35], palm: [-1, .1, -.1], elbow: [.9, -1, .2], curl: [.3, .25, .3, .4, .5]},
  cross:  {at: [-.055, -.175, .165], fingers: [-.62, 1, 0], palm: [.1, 0, 1], elbow: [1, -.9, -.1], curl: [.25, .04, .04, .06, .1]},
  umbrella: {at: [.16, -.215, .14], fingers: [-1, .1, .3], palm: [-.3, 0, -1], elbow: [.6, -1, -.1], curl: [.9, 1.35, 1.4, 1.45, 1.5]},
  hug:    {at: [-.07, -.28, .1], fingers: [-1, .3, -.35], palm: [-.35, 0, -1], elbow: [.8, -1, -.1], curl: [.2, .25, .3, .35, .4]},
  fan:    {at: [.13, -.09, .13], fingers: [-.45, 1, .1], palm: [-.8, 0, -.6], elbow: [.7, -1, .1], curl: [.15, .05, .05, .06, .1]},
  fist:   {at: [.17, -.13, .12], fingers: [-.1, 1, .1], palm: [-.35, 0, 1], elbow: [.7, -1, -.1], curl: [1.3, 1.5, 1.5, 1.5, 1.5]},
  groove: {at: [.135, -.25, .135], fingers: [-.35, 1, .35], palm: [-1, 0, -.1], elbow: [.8, -1, -.35], curl: [.8, 1.1, 1.2, 1.3, 1.35]},
  up:     {at: [.1, .235, .02], fingers: [-.35, 1, 0], palm: [.2, 1, .5], elbow: [1, .25, .1], curl: [.2, .12, .12, .15, .2]},
  watch:  {at: [-.005, -.235, .165], fingers: [-1, .2, .05], palm: [0, -.45, -1], elbow: [.9, -.9, -.2], curl: [.5, .8, .9, 1, 1.05]},
  mouth:  {at: [.03, -.105, .135], fingers: [-.85, .7, 0], palm: [-.05, 0, -1], elbow: [.8, -1, .1], curl: [.15, .1, .12, .16, .22]},
  clasp:  {at: [.012, -.27, .145], fingers: [-.75, .65, .1], palm: [-.2, 0, -1], elbow: [.8, -1, -.2], curl: [.2, .4, .45, .5, .55]},
};
export const ACTS = {
  granted: {L: "open", R: "open", low: true, face: {joy: .15, fun: .7, z: -4}},
  revoked: {R: "wave", face: {sorrow: .45, z: 5, x: 3}},
  learn:   {R: "phones", face: {fun: .5, z: -6, open: .8}},
  calling: {R: "brow", face: {fun: .3, open: 1.05}},
  alarm:   {R: "wave", face: {fun: .4, open: 1.08, lean: 4}},
  alert:   {R: "point", face: {sorrow: .4, open: 1.08, lean: 5}},
  denied: {L: "cross", R: "cross", low: true, face: {x: 5, fun: 0, sorrow: .3, open: .85}},
  home:   {L: "tap",   face: {gx: .5, gy: -.2, y: 9, x: 4, fun: .3}},
  check:  {L: "sweep", face: {gx: .5, gy: -.15, y: 9, x: 3}},
  pc:     {L: "type", R: "type", keys: true, face: {gx: .35, gy: -.25, y: 5, x: 7, lean: 3}},
  look:   {R: "brow",  face: {gx: .5, gy: -.1, y: 11, x: 2, lean: 7, open: 1.05}},
  search: {L: "sweep", R: "temple", face: {gx: .5, gy: -.1, y: 9, x: 1}},
  note:   {L: "tap",   face: {gx: .48, gy: -.25, y: 9, x: 7, fun: .2}},
  sound:  {R: "phones", face: {fun: .6, open: .3, z: -6}},
};

const W = 512, H = 384, TAU = Math.PI * 2;
/** Ícones em traço, num quadrado de -50 a 50. on: ligado/desligado; k: progresso de 0 a 1. */
const ICON = {
  light(g, t, on, k) { const lit = on ? k : 1 - k; g.beginPath(); g.arc(0, -10, 30, .75 * Math.PI, .25 * Math.PI); g.lineTo(13, 27); g.lineTo(-13, 27); g.closePath(); g.save(); g.globalAlpha *= .75 * lit; g.fill(); g.restore(); g.stroke(); line(g, -11, 37, 11, 37); if (lit > .3) for (let i = 0; i < 7; i++) { const a = -Math.PI + i * Math.PI / 6; line(g, Math.cos(a) * 40, -10 + Math.sin(a) * 40, Math.cos(a) * (45 + 7 * lit), -10 + Math.sin(a) * (45 + 7 * lit)); } },
  cover(g, t, on, k) { const n = 1 + 5 * (on ? 1 - k : k); g.strokeRect(-38, -42, 76, 84); for (let i = 0; i < n; i++) line(g, -38, -30 + i * 13, 38, -30 + i * 13); },
  climate(g, t) { g.save(); g.rotate(t * .7); for (let i = 0; i < 6; i++) { g.rotate(TAU / 6); line(g, 0, 0, 0, -42); line(g, 0, -28, 10, -38); line(g, 0, -28, -10, -38); } g.restore(); },
  tv(g, t, on, k) { g.strokeRect(-45, -34, 90, 58); line(g, -18, 38, 18, 38); line(g, 0, 24, 0, 38); if (on ? k > .5 : k < .5) { g.beginPath(); g.moveTo(-9, -19); g.lineTo(15, -5); g.lineTo(-9, 9); g.fill(); } },
  plug(g) { g.strokeRect(-24, -12, 48, 34); line(g, -11, -12, -11, -36); line(g, 11, -12, 11, -36); line(g, 0, 22, 0, 44); },
  vacuum(g, t) { g.save(); g.translate(Math.sin(t * 2) * 10, 0); circle(g, 0, 0, 38); circle(g, 0, -10, 9); g.restore(); },
  house(g, t) { g.beginPath(); g.moveTo(-46, -2); g.lineTo(0, -42); g.lineTo(46, -2); g.moveTo(-34, -10); g.lineTo(-34, 38); g.lineTo(34, 38); g.lineTo(34, -10); g.stroke(); g.strokeRect(-10, 10, 20, 28); const y = -40 + ((t * .7) % 1) * 80; g.save(); g.globalAlpha *= .8; g.fillRect(-52, y, 104, 3); g.globalAlpha *= .25; g.fillRect(-52, y - 16, 104, 16); g.restore(); },
  window(g, t) { g.strokeRect(-48, -38, 96, 76); line(g, -48, -20, 48, -20); for (let i = 0; i < 3; i++) circle(g, -38 + i * 11, -29, 2.5); for (let i = 0; i < 4; i++) { const w = Math.max(0, Math.min(1, (t * 1.6) % 5 - i)) * [70, 52, 64, 38][i]; if (w > 1) line(g, -38, -8 + i * 12, -38 + w, -8 + i * 12); } },
  target(g, t) { g.strokeRect(-48, -36, 96, 72); const x = Math.sin(t * 1.7) * 26, y = Math.sin(t * 2.3) * 16; circle(g, x, y, 12); line(g, x - 19, y, x - 7, y); line(g, x + 7, y, x + 19, y); line(g, x, y - 19, x, y - 7); line(g, x, y + 7, x, y + 19); },
  globe(g, t) { circle(g, -6, -6, 36); for (let i = 0; i < 3; i++) { const w = Math.abs(Math.cos(t * 1.1 + i * Math.PI / 3)) * 36; g.beginPath(); g.ellipse(-6, -6, w, 36, 0, 0, TAU); g.stroke(); } line(g, -42, -6, 30, -6); const x = 14 + Math.sin(t * 2.4) * 12, y = 12 + Math.cos(t * 2.4) * 8; g.save(); g.lineWidth = 7; circle(g, x, y, 13); line(g, x + 10, y + 10, x + 25, y + 25); g.restore(); },
  list(g, t, on, k) { g.strokeRect(-34, -44, 68, 88); for (let i = 0; i < 4; i++) { const q = Math.max(0, Math.min(1, k * 4 - i)), y = -26 + i * 18; g.strokeRect(-25, y - 5, 10, 10); if (q > 0) { line(g, -8, y, -8 + 32 * q, y); if (q > .8) { g.beginPath(); g.moveTo(-26, y - 1); g.lineTo(-20, y + 5); g.lineTo(-10, y - 9); g.stroke(); } } } },
  clock(g, t) { circle(g, 0, 0, 40); line(g, 0, 0, Math.sin(t * 5) * 30, -Math.cos(t * 5) * 30); line(g, 0, 0, Math.sin(t * .6) * 19, -Math.cos(t * .6) * 19); },
  sound(g, t) { for (let i = 0; i < 9; i++) { const h = 10 + 32 * Math.abs(Math.sin(t * (3 + i % 4) + i * 1.3)); g.fillRect(-46 + i * 10.6, -h, 6.5, h * 2); } },
  denied(g, t, on, k) { const j = Math.sin(t * 34) * 3.5 * Math.max(0, 1 - k); g.save(); g.translate(j, 0); g.beginPath(); g.arc(0, -8, 17, Math.PI, 0); g.stroke(); g.strokeRect(-27, -7, 54, 42); circle(g, 0, 10, 4.5); line(g, 0, 15, 0, 24); g.restore(); g.save(); g.lineWidth = 5; g.globalAlpha *= .55 + .45 * Math.sin(t * 7); circle(g, 0, 2, 50); g.restore(); },
  unlock(g, t, on, k) { const q = Math.min(1, k * 1.4); g.save(); g.translate(-8, 0); g.strokeRect(-28, -6, 56, 42); g.translate(19, -6 - 9 * q); g.rotate(q * .75); g.beginPath(); g.arc(-19, 0, 19, Math.PI, 0); g.stroke(); g.restore(); circle(g, -8, 14, 5); for (let i = 0; i < 6; i++) { const a = i / 6 * TAU + t, r = 40 + 14 * ((t * 1.3 + i / 6) % 1); g.fillRect(Math.cos(a) * r - 2, Math.sin(a) * r - 2, 4, 4); } },
  bell(g, t) { g.save(); g.translate(0, -34); g.rotate(Math.sin(t * 17) * .3 * Math.max(.25, Math.sin(t * 2.6))); g.beginPath(); g.moveTo(-36, 58); g.quadraticCurveTo(-25, 44, -25, 24); g.arc(0, 24, 25, Math.PI, 0); g.quadraticCurveTo(25, 44, 36, 58); g.closePath(); g.save(); g.globalAlpha *= .4; g.fill(); g.restore(); g.stroke(); circle(g, 0, -5, 4); g.beginPath(); g.arc(Math.sin(t * 17 - 1) * 7, 65, 7, 0, TAU); g.fill(); g.restore(); },
  warn(g, t) { g.save(); g.globalAlpha *= .65 + .35 * Math.sin(t * 5); g.beginPath(); g.moveTo(0, -42); g.lineTo(46, 36); g.lineTo(-46, 36); g.closePath(); g.save(); g.globalAlpha *= .3; g.fill(); g.restore(); g.stroke(); g.restore(); g.save(); g.lineWidth = 7; line(g, 0, -14, 0, 11); circle(g, 0, 24, 1.5); g.restore(); },
  learn(g, t, on, k, a) { g.save(); g.lineWidth = 8; g.globalAlpha *= .25; circle(g, 0, 0, 44); g.restore(); g.save(); g.lineWidth = 8; g.beginPath(); g.arc(0, 0, 44, -Math.PI / 2, -Math.PI / 2 + TAU * a.pct); g.stroke(); g.restore(); for (let i = 0; i < 7; i++) { const h = 3 + (20 - Math.abs(i - 3) * 3) * Math.min(1, a.mic * 1.3) * (.55 + .45 * Math.sin(t * 13 + i * 1.9)); g.fillRect(-27 + i * 8.4, -h, 5, h * 2); } },
  lock(g, t, on, k) { g.strokeRect(-28, -6, 56, 42); g.beginPath(); g.arc(0, -6 - 10 * (1 - k), 19, Math.PI, 0); g.stroke(); circle(g, 0, 14, 5); },
};
function line(g, a, b, c, d) { g.beginPath(); g.moveTo(a, b); g.lineTo(c, d); g.stroke(); }
function circle(g, x, y, r) { g.beginPath(); g.arc(x, y, r, 0, TAU); g.stroke(); }

function plane(w, h, cw, ch) {
  const c = Object.assign(document.createElement("canvas"), {width: cw, height: ch}), map = new T.CanvasTexture(c); map.colorSpace = T.SRGBColorSpace; map.anisotropy = 8;
  const m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({map, transparent: true, depthWrite: false, side: T.DoubleSide, toneMapped: false}));
  m.renderOrder = 20; m.visible = false; return {m, g: c.getContext("2d"), map, show: 0};
}

export function holograms(scene, home) {
  const panel = plane(.2, .15, W, H), keys = plane(.27, .1, 512, 190);
  panel.m.position.set(.118, home.y - .185, .245); panel.m.rotation.set(-.06, -.32, .02);
  keys.m.position.set(0, home.y - .3, .25); keys.m.rotation.x = -.95; scene.add(panel.m, keys.m);
  let drawn = 0, low = false;
  function paint(act, t, color) {
    const g = panel.g, ok = act.ok, res = act.done, tone = ok === false ? "#ff7b7b" : ok === true && res > 0 ? "#7dffc0" : color, k = Math.min(1, act.t / 1.1);
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W, H);
    g.fillStyle = "rgba(12,17,44,.72)"; g.strokeStyle = tone; g.lineWidth = 5; g.lineJoin = g.lineCap = "round";
    g.beginPath(); g.moveTo(44, 12); g.lineTo(W - 12, 12); g.lineTo(W - 12, H - 44); g.lineTo(W - 44, H - 12); g.lineTo(12, H - 12); g.lineTo(12, 44); g.closePath(); g.fill(); g.stroke();
    g.fillStyle = tone; g.globalAlpha = .16; for (let y = (t * 40) % 12; y < H; y += 12) g.fillRect(14, y, W - 28, 1.5); g.globalAlpha = 1;
    for (let i = 0; i < 3; i++) { g.globalAlpha = .35 + .65 * Math.max(0, Math.sin(t * 5 - i)); g.beginPath(); g.arc(W - 42 - i * 22, 40, 6, 0, TAU); g.fill(); } g.globalAlpha = 1;
    g.save(); g.translate(W / 2, 168); g.shadowColor = tone; g.shadowBlur = 16;
    if (ok != null && res > .15) {
      const q = Math.min(1, (res - .15) / .3); g.scale(2.1, 2.1); g.lineWidth = 7; g.globalAlpha = q;
      circle(g, 0, 0, 44); g.beginPath();
      if (ok === true) { g.moveTo(-20, 2); g.lineTo(-6, 17); g.lineTo(-6 + 28 * q, 17 - 33 * q); } else if (ok === false) { g.moveTo(-16, -16); g.lineTo(16, 16); g.moveTo(16, -16); g.lineTo(-16, 16); } else { g.font = "800 60px Rounded,sans-serif"; g.textAlign = "center"; g.fillText("?", 0, 21); }
      g.stroke();
    } else { g.scale(2.35, 2.35); g.lineWidth = 3.4; (ICON[act.icon] || ICON.window)(g, t, act.on !== false, k, act); }
    g.restore();
    let s = act.text || ""; g.font = "800 30px Rounded,sans-serif"; g.fillStyle = "#f2f5ff"; g.textAlign = "center";
    if (g.measureText(s).width > W - 70) { while (s && g.measureText(s + "...").width > W - 70) s = s.slice(0, -1); s = s.trim() + "..."; }
    g.fillText(s, W / 2, H - 58);
    g.fillStyle = tone; g.globalAlpha = .3; g.fillRect(48, H - 38, W - 96, 6); g.globalAlpha = 1; g.fillRect(48, H - 38, (W - 96) * (act.pct ?? (ok != null ? 1 : 1 - Math.exp(-act.t * .9))), 6);
    panel.map.needsUpdate = true;
  }
  function type(t, color) {
    const g = keys.g; g.clearRect(0, 0, 512, 190); g.fillStyle = "rgba(12,17,44,.6)"; g.fillRect(4, 4, 504, 182); g.strokeStyle = g.fillStyle = color; g.lineWidth = 4; g.strokeRect(4, 4, 504, 182); g.lineWidth = 2;
    const beat = Math.floor(t * 11);
    for (let r = 0; r < 4; r++) for (let c = 0; c < 12; c++) { const x = 18 + c * 40, y = 16 + r * 41, hit = (c * 7 + r * 13 + beat * 5) % 23 === 0; g.globalAlpha = hit ? .95 : .14; g.fillRect(x, y, 34, 34); g.globalAlpha = .6; g.strokeRect(x, y, 34, 34); } g.globalAlpha = 1; keys.map.needsUpdate = true;
  }
  /** act: {kind, icon, on, text, ok, t, done} ou null. */
  return function update(act, t, dt, color) {
    for (const [q, on] of [[panel, !!act], [keys, !!act && act.ok == null && !!ACTS[act.kind].keys]]) {
      q.show += ((on ? 1 : 0) - q.show) * (1 - Math.exp(-(on ? 11 : 15) * dt)); q.m.visible = q.show > .02;
      q.m.scale.set(Math.min(1, q.show * 1.15), q.show, 1); q.m.material.opacity = Math.min(1, q.show * 1.1) * (.93 + .07 * Math.sin(t * 31));
    }
    if (act) low = !!ACTS[act.kind].low;      // com as duas mãos à mostra, o painel fica no centro
    panel.m.position.set(low ? 0 : .118, home.y - (low ? .295 : .185) + Math.sin(t * 1.6) * .003, .245); panel.m.rotation.y = low ? 0 : -.32;
    if (act && t - drawn > 1 / 30) { drawn = t; paint(act, t, color); if (keys.m.visible) type(t, color); }
  };
}
