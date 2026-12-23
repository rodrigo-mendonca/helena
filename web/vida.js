// Clima, festa e acessórios: o que acontece em volta da Helena.
import * as T from "./vendor.js";
const TAU = Math.PI * 2, V = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z), fade = (t, a, b, end) => Math.max(0, Math.min(1, (t - a) / (b - a), (end - t) / .8));
const rnd = i => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };   // sorteio fixo por índice: nada "pula" entre quadros

/** Datas do calendário. d: Date. */
export const season = d => ({hat: d.getMonth() === 11 && d.getDate() <= 26, newYear: d.getMonth() === 11 && d.getDate() === 31 || d.getMonth() === 0 && d.getDate() === 1,
  morning: d.getHours() >= 5 && d.getHours() < 11, night: d.getHours() < 5});

/** Atrás dela, por cima da retícula. sky: {kind, t, end}. wind: 0 a 1. */
export function behind(g, W, H, s, sky, wind) {
  g.save(); g.lineCap = "round";
  const k = sky ? fade(sky.t, 0, .7, sky.end) : 0, w = sky?.kind;
  if (k > 0) {
    if (w === "rain" || w === "storm") {
      g.fillStyle = `rgba(10,14,40,${.45 * k})`; g.fillRect(0, 0, W, H); g.strokeStyle = "#a9cfff"; g.lineWidth = 2.2; g.globalAlpha = .7 * k; g.beginPath();
      for (let i = 0; i < 110; i++) { const v = 1.1 + rnd(i) * .7, y = ((rnd(i + 200) + s * v) % 1.15) * H - 30, x = rnd(i + 400) * (W + 120) - y * .12, l = 16 + 16 * rnd(i + 9); g.moveTo(x, y); g.lineTo(x - l * .12, y + l); } g.stroke();
      if (w === "storm") {
        const c = s % 2.9, on = c < .1 || c > .17 && c < .3;       // no máximo dois clarões a cada 3 s
        if (on) { g.globalAlpha = .28 * k; g.fillStyle = "#dfe8ff"; g.fillRect(0, 0, W, H); g.globalAlpha = k; g.strokeStyle = "#fff7c2"; g.lineWidth = 5; g.beginPath(); let x = W * (.14 + .72 * (Math.floor(s / 2.9) % 2)), y = 0; g.moveTo(x, y); for (let i = 0; i < 6; i++) { x += (i % 2 ? 26 : -20); y += H * .06; g.lineTo(x, y); } g.stroke(); }
      }
    }
    if (w === "sun" || w === "hot") {
      const x = W * .16, y = H * .13, R = Math.min(W, H) * .085; g.globalAlpha = k;
      const c = g.createRadialGradient(x, y, R, x, y, R * 6); c.addColorStop(0, w === "hot" ? "#ff8a3daa" : "#ffd76699"); c.addColorStop(1, "#ffd76600"); g.fillStyle = c; g.fillRect(0, 0, W, H);
      g.fillStyle = g.strokeStyle = w === "hot" ? "#ff9d42" : "#ffd766"; g.beginPath(); g.arc(x, y, R, 0, TAU); g.fill(); g.lineWidth = 7;
      for (let i = 0; i < 12; i++) { const a = i / 12 * TAU + s * .35, r = R * (1.75 + .12 * Math.sin(s * 3 + i * 2)); g.beginPath(); g.moveTo(x + Math.cos(a) * R * 1.32, y + Math.sin(a) * R * 1.32); g.lineTo(x + Math.cos(a) * r, y + Math.sin(a) * r); g.stroke(); }
    }
    if (w === "cloud") for (let i = 0; i < 5; i++) {
      const x = ((rnd(i + 3) + s * .018 * (1 + rnd(i))) % 1.4 - .2) * W, y = H * (.07 + .1 * i % .34), r = W * (.05 + .025 * rnd(i + 7)); g.globalAlpha = .8 * k; g.fillStyle = "#c5cee9";
      g.beginPath(); for (const [a, b, q] of [[-1.3, .25, .75], [-.4, -.25, 1.05], [.6, -.1, .9], [1.4, .3, .65]]) { g.moveTo(x + a * r + q * r, y + b * r); g.arc(x + a * r, y + b * r, q * r, 0, TAU); } g.fill();
    }
    if (w === "snow" || w === "cold") snow(g, W, H, s, k * .8, w === "snow" ? 90 : 26, 0);
  }
  if (wind > .02) { g.strokeStyle = "#cfe6ff"; g.lineWidth = 3; for (let i = 0; i < 9; i++) { const q = (s * (.75 + rnd(i) * .4) + rnd(i + 5)) % 1, y = H * (.12 + .74 * rnd(i + 30)), x = W * (1.25 - q * 1.6), l = W * .2; g.globalAlpha = .55 * wind * Math.sin(q * Math.PI); g.beginPath(); g.moveTo(x, y); g.bezierCurveTo(x + l * .3, y - 9, x + l * .6, y + 9, x + l, y); g.stroke(); } }
  g.restore();
}
function snow(g, W, H, s, k, n, seed) {
  g.fillStyle = "#fff"; g.globalAlpha = k; g.beginPath();
  for (let i = seed; i < seed + n; i++) { const y = ((rnd(i) + s * (.07 + .07 * rnd(i + 50))) % 1.1) * H - 20, x = rnd(i + 90) * W + Math.sin(s * (.6 + rnd(i)) + i) * 22, r = 2 + 3.5 * rnd(i + 70); g.moveTo(x + r, y); g.arc(x, y, r, 0, TAU); } g.fill();
}

/** Na frente dela. e: {feel, ft, sky, dance, party, alarm} (tempos em segundos; party e alarm: segundos desde o começo, ou null). Devolve se desenhou algo. */
export function ahead(g, W, H, s, e, color) {
  g.clearRect(0, 0, W, H); g.save(); g.lineCap = "round"; g.textAlign = "center"; let used = false;
  const word = (t, x, y, size, rot, a, fill) => { g.save(); g.translate(x, y); g.rotate(rot); g.globalAlpha = a; g.font = `800 ${size}px Rounded,sans-serif`; g.lineJoin = "round"; g.lineWidth = size * .16; g.strokeStyle = "#1c2140"; g.strokeText(t, 0, 0); g.fillStyle = fill; g.fillText(t, 0, 0); g.restore(); used = true; };
  const u = Math.min(W, H * .75) / 480;
  if (e.feel === "confused") for (let i = 0; i < 3; i++) { const q = e.ft - i * .22, b = Math.min(1, Math.max(0, q / .25)); if (b) word("?", W * (.75 + .075 * i), H * (.27 - .075 * i) + Math.sin(s * 3 + i) * 5, (44 + 20 * i) * u * b * (1 + .3 * Math.max(0, .3 - q)), .12 * Math.sin(s * 2.4 + i) + .12, fade(e.ft, 0, .1, 3), "#fff3c4"); }
  if (e.feel === "cut") word("!", W * .77, H * .2, 92 * u * Math.min(1, .5 + e.ft * 5), .16, fade(e.ft, 0, .08, 1.3), "#ffd23d");
  if (e.dance) for (let i = 0; i < 6; i++) { const q = (s * .22 + i / 6) % 1, l = i % 2 ? 1 : -1; word(["♪", "♫"][i % 2], W * (.5 + l * (.27 + .13 * q)) + Math.sin(q * 9 + i) * 14, H * (.55 - .5 * q), (30 + 14 * rnd(i)) * u, Math.sin(q * 7) * .3, Math.sin(q * Math.PI) * .95, i % 3 ? color : "#fff"); }
  if (e.alarm != null) { g.strokeStyle = color; g.lineWidth = 6 * u; used = true; for (let i = 0; i < 3; i++) { const q = (e.alarm * 1.1 + i / 3) % 1; for (const l of [0, Math.PI]) { g.globalAlpha = (1 - q) * .85; g.beginPath(); g.arc(W / 2, H * .3, W * (.24 + .24 * q), l - .42, l + .42); g.stroke(); } } }
  if (e.party != null && e.party < 9) {
    used = true; const C = ["#ff6b8b", "#ffd23d", "#3ddc97", "#5aa9ff", "#b18cff", "#ff9d42"];
    for (let i = 0; i < 90; i++) { const q = e.party - rnd(i) * 3.5; if (q < 0) continue; const y = -30 + q * H * (.17 + .13 * rnd(i + 40)), x = rnd(i + 80) * W + Math.sin(q * 2.2 + i) * 26; if (y > H + 20) continue; g.save(); g.translate(x, y); g.rotate(q * (2 + 3 * rnd(i + 5))); g.scale(1, Math.cos(q * (5 + 4 * rnd(i + 6)))); g.globalAlpha = Math.min(1, 9 - e.party); g.fillStyle = C[i % 6]; g.fillRect(-6 * u, -4 * u, 12 * u, 8 * u); g.restore(); }
  }
  const k = e.sky ? fade(e.sky.t, 0, .7, e.sky.end) : 0, w = e.sky?.kind;
  if (k && (w === "snow" || w === "cold")) { used = true; snow(g, W, H, s, k * .9, w === "snow" ? 22 : 7, 500); const q = (s % 2.6) / 1.7; if (q < 1) { g.fillStyle = "#eaf3ff"; for (let i = 0; i < 4; i++) { g.globalAlpha = .4 * k * Math.sin(q * Math.PI); g.beginPath(); g.arc(W * .5 + (18 + 46 * q + i * 11) * u, H * .355 - (q * 22 + i * 5) * u, (6 + 13 * q + i * 2) * u, 0, TAU); g.fill(); } } }
  if (k && w === "hot") { used = true; for (let i = 0; i < 2; i++) { const q = (s * .55 + i * .5) % 1, x = W * (i ? .635 : .375), y = H * (.2 + .1 * q), r = 8 * u; g.globalAlpha = k * Math.sin(q * Math.PI); g.fillStyle = "#9fdcff"; g.strokeStyle = "#1c2140"; g.lineWidth = 2.5 * u; g.beginPath(); g.moveTo(x, y - r * 1.9); g.quadraticCurveTo(x + r * 1.3, y, x, y + r); g.quadraticCurveTo(x - r * 1.3, y, x, y - r * 1.9); g.fill(); g.stroke(); } }
  g.restore(); return used;
}

/* ---------- acessórios em 3D ---------- */
const toon = (color, side = T.FrontSide) => new T.MeshToonMaterial({color, side}), ink = new T.MeshBasicMaterial({color: 0x1c2140, side: T.BackSide});

/** Guarda-chuva que ela segura: update(mão, topo, abertura). */
export function umbrella(scene) {
  const g = new T.Group(), top = new T.Group(), R = .285, L = .5, A = toon(0x5aa9ff, T.DoubleSide), B = toon(0xf3f6ff, T.DoubleSide);
  for (let i = 0; i < 8; i++) top.add(new T.Mesh(new T.SphereGeometry(R, 8, 14, i * TAU / 8, TAU / 8 + .002, 0, Math.PI * .4), i % 2 ? A : B));
  const line = new T.Mesh(new T.SphereGeometry(R * 1.014, 48, 14, 0, TAU, 0, Math.PI * .405), ink); top.add(line);
  const tip = new T.Mesh(new T.CylinderGeometry(.002, .005, .035, 10), toon(0x2c3150)); tip.position.y = R + .015; top.add(tip); top.scale.y = .72;
  const pole = new T.Mesh(new T.CylinderGeometry(.0042, .0042, L + .07, 12), toon(0xdfe4f5)), grip = new T.Mesh(new T.TorusGeometry(.018, .0055, 10, 20, Math.PI), toon(0x2c3150));
  pole.position.y = L / 2 - .035; grip.rotation.z = Math.PI; grip.position.set(.018, -.07, 0); top.position.y = L - R * .72; g.add(top, pole, grip); g.visible = false; scene.add(g);
  const up = V(0, 1, 0), d = V();
  return (hand, aim, k) => { g.visible = k > .02; if (!g.visible) return; g.position.copy(hand); g.quaternion.setFromUnitVectors(up, d.copy(aim).sub(hand).normalize()); top.scale.set(.12 + .88 * k, .72 * (1.5 - .5 * k), .12 + .88 * k); g.scale.setScalar(Math.min(1, k * 2)); };
}

/** Gorro de Natal: mede o cabelo e se encaixa no alto da cabeça. */
export function santa(scene, head, parts) {
  const v = V(), pts = [], h = head.getWorldPosition(V());
  for (const root of parts) root.traverse(o => { if (!o.isMesh || !o.visible || !/HAIR|Hair|Face|SKIN/.test([o.material].flat()[0].name)) return; const P = o.geometry.attributes.position; for (let i = 0; i < P.count; i += 2) { o.getVertexPosition(i, v); o.localToWorld(v); if (v.y > h.y + .08 && Math.abs(v.x - h.x) < .16) pts.push(v.clone()); } });
  if (!pts.length) return null;
  const top = Math.max(...pts.map(p => p.y)), y = top - .052, ring = pts.filter(p => Math.abs(p.y - y) < .012), xs = ring.map(p => Math.abs(p.x - h.x)), zs = ring.map(p => p.z);
  if (ring.length < 8) return null;
  const rx = Math.max(...xs) + .008, z0 = Math.min(...zs), z1 = Math.max(...zs), rz = (z1 - z0) / 2 + .01, g = new T.Group(), red = toon(0xd92b3a, T.DoubleSide), white = toon(0xf7f8ff);
  // O tecido sobe afinando e a ponta cai para o lado; o contorno acompanha a superfície.
  const cone = new T.CylinderGeometry(1, 1, 1, 48, 30, true), P = cone.attributes.position, tall = .185, bend = q => [rx * 1.3 * q ** 2.2, tall * (q - .5 * q ** 3)], wide = q => .13 + .87 * Math.pow(1 - q, .72);
  for (let i = 0; i < P.count; i++) { const q = P.getY(i) + .5, [bx, by] = bend(q), r = wide(q) * (1 + .045 * Math.sin(q * 11) * (1 - q)), tilt = 1.15 * q * q, x = P.getX(i) * rx * r; P.setXYZ(i, x * Math.cos(tilt) + bx, by - x * Math.sin(tilt), P.getZ(i) * rz * r - .012 * q); }
  cone.computeVertexNormals(); const thick = cone.clone(), Q = thick.attributes.position, N = thick.attributes.normal; for (let i = 0; i < Q.count; i++) Q.setXYZ(i, Q.getX(i) + N.getX(i) * .0014, Q.getY(i) + N.getY(i) * .0014, Q.getZ(i) + N.getZ(i) * .0014);
  const hat = new T.Mesh(cone, red), line = new T.Mesh(thick, ink), brim = new T.Mesh(new T.TorusGeometry(1, .15, 18, 64), white), edge = new T.Mesh(new T.TorusGeometry(1, .163, 18, 64), ink);
  for (const b of [brim, edge]) { b.rotation.x = Math.PI / 2; b.scale.set(rx * 1.05, rz * 1.05, .15); }
  const pom = new T.Mesh(new T.SphereGeometry(.026, 24, 18), white), rim = new T.Mesh(new T.SphereGeometry(.0274, 24, 18), ink), [px, py] = bend(1); pom.position.set(px + .012, py - .014, -.012); rim.position.copy(pom.position);
  g.add(hat, line, brim, edge, pom, rim); g.position.set(h.x, y, (z0 + z1) / 2); g.rotation.set(-.1, 0, -.07); scene.add(g); head.attach(g);
  // O cabelo coberto pelo gorro deixa de ser desenhado: é o que evita fios atravessando o tecido.
  const cut = new T.Plane(), down = V(0, -1, 0), point = V(), q = new T.Quaternion(), done = new Set();
  for (const root of [...parts, scene]) root.traverse(o => { if (!o.isMesh) return; const L = [o.material].flat(); if (!L.some(m => /HAIR|Hair/.test(m.name)) && !o.userData.underHat) return; for (const m of L) if (!done.has(m)) { done.add(m); m.clippingPlanes = [cut]; m.clipping = true; m.needsUpdate = true; } });
  g.visible = false; cut.set(down, 1e3);
  g.userData.wear = on => { g.visible = on; if (!on) { cut.constant = 1e3; return; } g.updateWorldMatrix(true, false); g.getWorldQuaternion(q); cut.setFromNormalAndCoplanarPoint(down.set(0, -1, 0).applyQuaternion(q), point.set(0, -.012, 0).applyMatrix4(g.matrixWorld)); };
  return g;
}
