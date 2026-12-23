// Helena em 3D com aparência de anime (cel shading): luz em degraus, contorno e brilho na cor do estado.
import * as T from "./vendor.js";
import {ACTS, HANDS, holograms} from "./acoes.js";
import {near, sleeves, torso} from "./corpo.js";
import {santa, umbrella} from "./vida.js";
const V = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z), lerp = T.MathUtils.lerp;
const ease = (rate, dt) => 1 - Math.exp(-rate * dt);

// Cada estado é uma pose: rosto, cabeça (graus; x abaixa, y vira, z inclina), olhar e mãos.
const FACE = {open: .93, joy: 0, fun: 0, sorrow: 0, x: 0, y: 0, z: 0, gx: 0, gy: 0, lean: 0};
const MOOD = {
  off:    {open: 0, x: 17, z: 5, lean: 3},
  sleep:  {open: 0, x: 11, y: -3, z: -15, lean: 4, fun: .3, R: "cheek", L: "prop"},
  listen: {fun: .35, z: -2},
  hear:   {fun: .15, x: 3, y: 9, z: -11, lean: 5, R: "ear"},
  think:  {x: -4, y: -9, z: 6, gx: -.5, gy: .45, R: "chin"},
  talk:   {fun: .35, x: 1, R: "open"},
  mute:   {sorrow: .55, open: .8, x: 5, y: 15, z: -3, gx: .35, gy: -.2},
  dance:  {fun: .75, R: "groove", L: "groove"},
  game:   {open: 0, joy: 1, z: -7, R: "peace"},
};
// Mão: posição a partir da cabeça [lado, altura, frente] em metros, para onde apontam os dedos e a palma, e quanto cada dedo dobra.
const HAND = {
  rest:  {at: [.27, -.62, .02], fingers: [.12, -1, .1], palm: [-1, 0, 0], elbow: [.6, 0, -1], curl: [.3, .3, .35, .4, .45]},
  ear:   {at: [.155, -.03, .035], fingers: [-.18, 1, .12], palm: [-.5, .05, 1], elbow: [1, -1, .1], curl: [.1, .12, .1, .12, .18]},
  chin:  {at: [.075, -.115, .135], fingers: [-.55, 1, -.05], palm: [-.35, -.1, -1], elbow: [.7, -1, .15], curl: [.5, .25, 1.35, 1.45, 1.5]},
  open:  {at: [.15, -.275, .13], fingers: [.4, 1, .25], palm: [-.6, .2, 1], elbow: [.35, -1, -.3], curl: [.15, .12, .2, .28, .35]},
  yawn:  {at: [.045, -.075, .15], fingers: [-.75, .75, 0], palm: [-.1, 0, -1], elbow: [.8, -1, .1], curl: [.2, .15, .2, .25, .3]},
  cheek: {at: [.088, -.125, .07], fingers: [-.02, 1, -.1], palm: [-1, 0, -.35], elbow: [.3, -1, .25], curl: [.2, .2, .28, .38, .48]},
  prop: {at: [-.05, -.375, .12], fingers: [-1, .1, -.12], palm: [0, .45, -1], elbow: [1, -.35, -.2], curl: [.3, .35, .4, .45, .5]},
  peace: {at: [.2, -.06, .15], fingers: [.12, 1, 0], palm: [-.1, 0, 1], elbow: [.8, -1, .1], curl: [1, 0, 0, 1.6, 1.6]},
};
// Visual de cada modelo, pelo título gravado no arquivo .vrm. Um modelo que não está aqui aparece como foi criado.
const LOOKS = {
  "Vita": {head: .9, eyes: .2, jaw: .07, long: .011, neck: .006, hide: /HairBack|HAIR_01|HAIR_02/, hair: [[178, 66, 14], [255, 160, 62]], brow: [[178, 66, 14], [255, 160, 62]], wave: 0, suit: true},
  "AvatarSample_A": {head: .92, eyes: .07, jaw: -.03, long: .003, neck: .004, hide: /HAIR/, hair: [[112, 38, 18], [222, 104, 56]], brow: [[52, 27, 22], [84, 45, 34]], wave: 1, parting: true,
    skin: 0xfff1ea, iris: [[66, 34, 16], [222, 158, 92]], jewels: true, body: "androide.vrm", build: {arm: 1.2, chest: 1.08, waist: 1.17, hips: 1.12}, smile: .3, awake: .07},
};
Object.assign(HAND, HANDS);
// Cores de [personagem], em config.toml: (sombra, luz).
const HAIR = {castanho: ["#2c1a12", "#8a5a3a"], preto: ["#0d0d14", "#454a5e"], loiro: ["#8a5f26", "#f6dc94"], rosa: ["#8c2f5c", "#ffadd0"], azul: ["#1b2f6e", "#7db4ff"],
  roxo: ["#3b1f66", "#b592f5"], verde: ["#12503c", "#7fdcae"], prata: ["#5d6476", "#eef1f8"]};
const EYES = {mel: ["#6b3f10", "#f0b350"], verde: ["#123f2c", "#6fd39a"], azul: ["#15305f", "#7cc0f5"], cinza: ["#2f3642", "#b4bfcc"], violeta: ["#35215f", "#b796f0"]};
const rgb = c => /^#[0-9a-f]{6}$/i.test(c) ? [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)) : null;
const pair = (v, table) => { const p = (Array.isArray(v) ? v : table[v] || []).map(rgb); return p.length === 2 && p.every(Boolean) ? p : null; };
function custom(look, want = {}) {
  const hair = pair(want.cabelo, HAIR), iris = pair(want.olhos, EYES), skin = rgb(want.pele || "");
  return {...look, ...(hair && {hair, dyed: hair[0].map(x => x * .55), brow: hair.map(c => c.map(x => x * .62))}), ...(iris && {iris}), ...(skin && {skin: skin[0] << 16 | skin[1] << 8 | skin[2]})};
}
const FINGERS = ["Thumb", "Index", "Middle", "Ring", "Little"];

class Arm {
  /** Braço por cinemática inversa: digo onde a mão fica e o cotovelo se resolve. */
  constructor(vrm, side, sign, front) {
    const b = n => vrm.humanoid.getNormalizedBoneNode(side + n);
    Object.assign(this, {upper: b("UpperArm"), lower: b("LowerArm"), hand: b("Hand"), sign, front});
    this.dir = this.lower.position.clone().normalize();
    this.a = this.lower.position.length(); this.b = this.hand.position.length();
    this.curlAxis = this.dir.clone().cross(V(0, -1, 0)).normalize();
    this.fingers = FINGERS.map(f => ["Proximal", "Intermediate", "Distal"].map(j => b(f + j) || b(f + (j === "Proximal" ? "Metacarpal" : "Proximal"))).filter(Boolean));
    this.restHand = this.basis(this.dir, V(0, -1, 0)).invert();
    const p = this.read(HAND.rest);
    Object.assign(this, {at: p.at, elbow: p.elbow, q: p.q, curl: [...p.curl], off: V(), seen: null, pose: "rest", go: 1, arc: 0});
  }
  basis(fingers, palm) {
    const f = fingers.clone().normalize(), n = palm.clone().addScaledVector(f, -palm.dot(f)).normalize();
    return new T.Quaternion().setFromRotationMatrix(new T.Matrix4().makeBasis(f, n, f.clone().cross(n)));
  }
  read(h) {
    const v = a => V(a[0] * this.sign, a[1], a[2] * this.front);
    return {at: v(h.at), elbow: v(h.elbow).normalize(), q: this.basis(v(h.fingers), v(h.palm)).multiply(this.restHand), curl: h.curl};
  }
  /** Cotovelo e pulso, a partir do ombro, para a mão chegar em "to". */
  solve(to) {
    const len = T.MathUtils.clamp(to.length(), .06, (this.a + this.b) * .995), n = to.clone().normalize();
    const x = (this.a ** 2 - this.b ** 2 + len ** 2) / (2 * len), h = Math.sqrt(Math.max(0, this.a ** 2 - x ** 2));
    const pole = this.elbow.clone().addScaledVector(n, -this.elbow.dot(n)).normalize();
    return [n.clone().multiplyScalar(x).addScaledVector(pole, h), n.clone().multiplyScalar(len)];
  }
  update(pose, move, head, root, dt, speed = 6.5) {
    if (pose !== this.pose) { this.pose = pose; this.go = .12; }
    this.go += (1 - this.go) * ease(9, dt);                          // o gesto começa devagar e ganha velocidade
    const p = this.read(HAND[pose]), k = ease(speed * this.go, dt), inner = Math.abs(p.at.x) < .1 && p.at.y < -.15;
    this.arc = lerp(this.arc, inner ? Math.min(.09, Math.abs(p.at.x - this.at.x) * .5) : 0, ease(8, dt));   // vai para o centro em arco, pela frente do corpo
    this.at.lerp(p.at, k); this.elbow.lerp(p.elbow, k).normalize(); this.q.slerp(p.q, k);
    this.curl.forEach((c, i) => this.curl[i] = lerp(c, p.curl[i], k));
    const inv = root.matrixWorld.clone().invert(), S = this.upper.getWorldPosition(V()).applyMatrix4(inv);
    const to = head.clone().add(this.at).add(V(move.x * this.sign, move.y, (move.z + this.arc) * this.front)).sub(S);
    const world = q => q.applyMatrix4(root.matrixWorld), M = root.matrixWorld;
    if (this.body) {
      // Mede onde o braço visível vai ficar e afasta a mão até nada entrar no corpo nem no outro braço.
      const need = V(), d = V();
      for (let turn = 0; turn < 7; turn++) {
        const [E, W] = this.solve(to.clone().add(need)), e = world(S.clone().add(this.gap).addScaledVector(E.clone().normalize(), this.wa)), w = e.clone().add(W.clone().sub(E).transformDirection(M).multiplyScalar(this.wb));
        const f = this.dir.clone().applyQuaternion(this.q).transformDirection(M), bend = (this.curl[1] + this.curl[2] + this.curl[3]) / 3, tip = w.clone().addScaledVector(f, .07 + .09 * Math.max(0, 1 - bend / 1.5));
        const pts = [[e.clone().lerp(w, .5), .033, .75], [e.clone().lerp(w, .75), .033, .9], [w, .033, 1], [w.clone().addScaledVector(f, .055), .021, 1], [w.clone().addScaledVector(f, .085), .019, 1], [tip, .013, 1]];
        let worst = 0; const move = V();
        for (const [p, r, t] of pts) {
          this.body.push(p, r, d, inner); let l = d.length() / t; if (l > worst) { worst = l; move.copy(d).divideScalar(t); }
          const o = this.other?.seen; if (o) { const gap = Math.min(near(p, o.e, o.w) - .034, near(p, o.w, o.tip) - .024) - r * .85; if (gap < 0 && -gap / t > worst) { worst = -gap / t; move.set(0, 0, worst); } }
        }
        this.seen = {e, w, tip}; if (worst < .001) break;
        need.add(move.applyQuaternion(root.getWorldQuaternion(new T.Quaternion()).invert()));
      }
      this.off.lerp(need, ease(need.length() > this.off.length() ? 20 : 7, dt)); to.add(this.off);      // sai do corpo depressa, volta devagar, nunca aos saltos
    }
    const [E, W] = this.solve(to);
    const local = new T.Quaternion().setFromRotationMatrix(inv.multiply(this.upper.parent.matrixWorld)).normalize();
    const up = new T.Quaternion().setFromUnitVectors(this.dir, E.clone().normalize());
    // O antebraço acompanha metade do giro da mão, como num braço de verdade.
    const low = new T.Quaternion().setFromUnitVectors(this.dir, W.sub(E).normalize()), axis = this.dir.clone().applyQuaternion(low);
    const twist = this.q.clone().multiply(low.clone().invert()), d = V(twist.x, twist.y, twist.z).dot(axis);
    let ang = 2 * Math.atan2(d, twist.w); if (ang > Math.PI) ang -= 2 * Math.PI; if (ang < -Math.PI) ang += 2 * Math.PI;
    low.premultiply(new T.Quaternion().setFromAxisAngle(axis, ang * .5));
    this.upper.quaternion.copy(local.invert()).multiply(up);
    this.lower.quaternion.copy(up.invert()).multiply(low);
    this.hand.quaternion.copy(low.invert()).multiply(this.q);
    this.fingers.forEach((f, i) => f.forEach((b, j) => b.quaternion.setFromAxisAngle(i ? this.curlAxis : V(0, 1, 0), i ? this.curl[i] * (j === 2 ? .7 : 1) : this.curl[0] * this.sign * this.front * .6)));
  }
}

/** Separa as linhas claras do traje num mapa de luz, para brilharem na cor do estado. */
function lights(m) {
  const img = m.map.image, c = document.createElement("canvas"), e = document.createElement("canvas");
  c.width = e.width = img.width; c.height = e.height = img.height;
  const g = c.getContext("2d", {willReadFrequently: true}), h = e.getContext("2d"); g.drawImage(img, 0, 0);
  const d = g.getImageData(0, 0, c.width, c.height), o = h.createImageData(c.width, c.height), p = d.data, q = o.data;
  for (let i = 0; i < p.length; i += 4) {
    const k = T.MathUtils.smoothstep(Math.min(p[i + 1], p[i + 2]), 165, 225);
    q[i] = q[i + 1] = q[i + 2] = 255 * k; q[i + 3] = 255;
    for (let j = 0; j < 3; j++) p[i + j] = lerp(p[i + j], p[i + j] * .3, k);
  }
  g.putImageData(d, 0, 0); h.putImageData(o, 0, 0);
  const tex = cv => Object.assign(new T.CanvasTexture(cv), {colorSpace: T.SRGBColorSpace, flipY: m.map.flipY, wrapS: m.map.wrapS, wrapT: m.map.wrapT, anisotropy: 8});
  const a = tex(c), b = tex(e); m.map = m.shadeMultiplyTexture = a; m.emissiveMap = b;
}

/** Traços de adulta: olhos menores, rosto mais longo e fino, cabeça menor em relação ao corpo. */
function adult(vrm, look) {
  vrm.scene.updateMatrixWorld(true);
  const at = n => vrm.scene.worldToLocal(vrm.humanoid.getRawBoneNode(n).getWorldPosition(V())), eye = at("leftEye"), head = at("head"), done = new Set();
  const cx = Math.abs(eye.x), cy = eye.y, chin = head.y - .02, S = T.MathUtils.smoothstep;
  vrm.scene.traverse(o => {
    const P = o.geometry?.attributes.position;
    if (!o.isMesh || !/_(FACE|EYE)\b|Face_00_SKIN/.test([o.material].flat()[0].name) || done.has(P)) return;
    done.add(P);
    const morphs = o.geometry.morphAttributes.position || [];
    for (let i = 0; i < P.count; i++) {
      const x = P.getX(i), y = P.getY(i), side = Math.sign(x) || 1, dx = Math.abs(x) - cx, dy = y - cy;
      const w = 1 - S(Math.hypot(dx / .034, dy / .034), .55, 1.6), low = S(cy - .012 - y, 0, cy - .012 - chin);
      const ky = 1 - look.eyes * w, kx = 1 - look.eyes * .35 * w, thin = 1 - look.jaw * low;
      P.setXYZ(i, side * (cx + dx * kx) * thin, cy + dy * ky - look.long * low, P.getZ(i));
      for (const m of morphs) m.setXYZ(i, m.getX(i) * kx * thin, m.getY(i) * ky, m.getZ(i));
    }
    P.needsUpdate = true;
  });
  vrm.humanoid.getRawBoneNode("head").scale.setScalar(look.head);
  vrm.humanoid.getRawBoneNode("neck").position.y += look.neck;
}

/** Redesenha a textura de um material: paint recebe o contexto 2D. */
function repaint(m, paint) {
  const img = m.map.image, c = document.createElement("canvas"); c.width = img.width; c.height = img.height;
  const g = c.getContext("2d", {willReadFrequently: true}); g.drawImage(img, 0, 0); paint(g, c.width, c.height);
  m.map = m.shadeMultiplyTexture = Object.assign(new T.CanvasTexture(c), {colorSpace: T.SRGBColorSpace, flipY: m.map.flipY, wrapS: m.map.wrapS, wrapT: m.map.wrapT, anisotropy: 8});
}
/** Tinge: o claro e o escuro do desenho original viram tons entre as duas cores. only(x, y, brilho) limita a região. */
const dye = (m, [dark, light], only) => repaint(m, (g, w, h) => {
  const d = g.getImageData(0, 0, w, h), p = d.data, lum = i => (p[i] * .3 + p[i + 1] * .59 + p[i + 2] * .11) | 0, count = new Uint32Array(256);
  const use = i => p[i + 3] > 40 && (!only || only((i / 4 % w) / w, (i / 4 / w | 0) / h, lum(i)));
  let n = 0; for (let i = 0; i < p.length; i += 4) if (use(i)) { count[lum(i)]++; n++; }
  const at = q => { let k = 0, v = 0; while (v < 255 && (k += count[v]) < n * q) v++; return v; }, lo = at(.03), hi = Math.max(at(.97), lo + 25);
  for (let i = 0; i < p.length; i += 4) if (use(i)) { const k = T.MathUtils.clamp((lum(i) - lo) / (hi - lo), 0, 1); for (let j = 0; j < 3; j++) p[i + j] = lerp(dark[j], light[j], k); }
  g.putImageData(d, 0, 0);
});
/** Maquiagem no rosto: raiz do cabelo na cor nova, bochechas rosadas e batom. */
function makeup(m, look) {
  dye(m, look.hair, (x, y, l) => y < .68 && l < 120);
  repaint(m, (g, w, h) => {
    for (const x of [.36, .64]) { const b = g.createRadialGradient(x * w, .665 * h, 0, x * w, .665 * h, .085 * w); b.addColorStop(0, "rgba(240,125,115,.2)"); b.addColorStop(1, "rgba(240,120,110,0)"); g.fillStyle = b; g.fillRect(0, .55 * h, w, .25 * h); }
    g.filter = "blur(1.5px)"; g.fillStyle = "rgba(208,82,88,.6)"; g.beginPath(); g.ellipse(.5 * w, .757 * h, .043 * w, .011 * h, 0, 0, 7); g.fill(); g.filter = "none";
  });
}
/** Pingente redondo no peito do traje e fones; o que é "gem" brilha na cor do estado. */
function jewels(vrm, wear) {
  const raw = n => vrm.humanoid.getRawBoneNode(n), dark = new T.MeshToonMaterial({color: 0x2c3150}), gem = new T.MeshBasicMaterial({color: 0xffffff}), silver = new T.MeshToonMaterial({color: 0xe8ecf6});
  vrm.scene.updateMatrixWorld(true);
  const body = []; wear.scene.traverse(o => { if (o.isMesh && o.visible) body.push(o); });
  const neck = raw("neck").getWorldPosition(V()), chest = raw("upperChest") || raw("chest"), ray = new T.Raycaster();
  ray.set(V(0, neck.y - .078, neck.z + 1), V(0, 0, -1)); const hit = ray.intersectObjects(body, false)[0];
  if (hit) {
    const g = new T.Group(), ring = (R, t, m) => g.add(new T.Mesh(new T.TorusGeometry(R, t, 10, 40), m)), stone = new T.Mesh(new T.SphereGeometry(.0085, 24, 16), gem);
    ring(.0125, .0022, silver); ring(.0165, .0008, gem); stone.scale.z = .45; g.add(stone); g.position.copy(hit.point).add(V(0, 0, .003)); g.rotation.x = -.25;
    vrm.scene.parent.add(g); chest.attach(g);
  }
  const head = raw("head"), h = head.getWorldPosition(V());
  for (const side of [-1, 1]) {
    const g = new T.Group(), disc = (r, d, m, x) => { const o = new T.Mesh(new T.CylinderGeometry(r, r * 1.08, d, 36), m); o.rotation.z = -side * Math.PI / 2; o.position.x = side * x; g.add(o); };
    disc(.031, .018, dark, 0); disc(.024, .004, silver, .01); disc(.0185, .004, gem, .0125); disc(.012, .004, dark, .0145);
    const fin = new T.Mesh(new T.BoxGeometry(.007, .062, .017), dark), led = new T.Mesh(new T.BoxGeometry(.003, .046, .005), gem);
    fin.position.set(side * .002, .045, -.012); led.position.set(side * .0065, .045, -.012); fin.rotation.x = led.rotation.x = -.35; g.add(fin, led);
    g.scale.setScalar(1.2); g.position.copy(h).add(V(side * .108, .06, .018)); vrm.scene.parent.add(g); head.attach(g);
  }
  return gem;
}
/** Abre a franja como cortina: a risca fica onde está e as pontas vão para os lados, seguindo a curva da cabeça. */
function parting(root, eye, head) {
  const done = new Set(), x0 = -.036, S = T.MathUtils.smoothstep, curve = x => Math.sqrt(Math.max(0, .0104 - x * x));
  root.traverse(o => {
    const P = o.geometry?.attributes.position; if (!o.isMesh || !o.visible || done.has(P)) return; done.add(P);
    for (let i = 0; i < P.count; i++) {
      const x = P.getX(i), y = P.getY(i), z = P.getZ(i), side = x < x0 ? -1 : 1, R = .1 - side * x0, d = Math.abs(x - x0); if (z < head.z + .02 || d >= R) continue;
      const fall = T.MathUtils.clamp((eye.y + .072 - y) / .072, 0, 1), arch = (side > 0 ? .085 : .04) * fall * S(y, eye.y - .16, eye.y - .05) * S(z, head.z + .02, head.z + .05);
      const to = x0 + side * (arch + d * (1 - arch / R));
      P.setXYZ(i, to, y, z - (curve(x) - curve(to)) * .8);
    }
    P.needsUpdate = true;
  });
}
/** Encorpa o corpo por igual, em volta do eixo do tronco e dos braços. */
function shape(w, b) {
  w.scene.updateMatrixWorld(true);
  const at = n => w.scene.worldToLocal(w.humanoid.getRawBoneNode(n).getWorldPosition(V())), arm = at("leftUpperArm"), hand = at("leftHand"), chest = at("upperChest"), waist = at("spine"), hips = at("hips"), done = new Set(), S = T.MathUtils.smoothstep;
  const ax = Math.abs(arm.x), hx = Math.abs(hand.x);
  w.scene.traverse(o => {
    const P = o.geometry?.attributes.position; if (!o.isMesh || !o.visible) return;
    P.needsUpdate = true; if (done.has(P.array)) return; done.add(P.array);   // partes do corpo dividem os mesmos pontos
    for (let i = 0; i < P.count; i++) {
      const x = P.getX(i), y = P.getY(i), z = P.getZ(i), m = Math.abs(x), a = S(m, ax * .85, ax * 1.35) * (1 - .75 * S(m, hx - .06, hx + .01));
      const up = S(y, waist.y, chest.y), low = 1 - S(y, hips.y, waist.y + .03), neck = 1 - S(y, chest.y + .07, chest.y + .14);
      const k = 1 + (lerp(lerp(b.waist, b.hips, low), b.chest, up) - 1) * neck, ka = 1 + (b.arm - 1) * a;
      P.setXYZ(i, Math.sign(x) * (Math.min(m, ax) * k + Math.max(0, m - ax)), arm.y + (y - arm.y) * lerp(1, ka, a), lerp(chest.z + (z - chest.z) * k, arm.z + (z - arm.z) * ka, a));
    }
    P.needsUpdate = true;
  });
}
/** Traje: pele vira tecido, o fundo vira grafite e branco, e as linhas claras viram luz. */
function suit(m) {
  const glow = document.createElement("canvas");
  repaint(m, (g, w, h) => {
    glow.width = w; glow.height = h; const d = g.getImageData(0, 0, w, h), p = d.data, e = glow.getContext("2d"), o = e.createImageData(w, h), q = o.data, S = T.MathUtils.smoothstep;
    for (let i = 0; i < p.length; i += 4) {
      const [r, gr, b] = [p[i], p[i + 1], p[i + 2]], l = r * .3 + gr * .59 + b * .11, skin = r > 120 && r > b + 12;
      const k = skin ? 0 : S(Math.min(gr, b), 165, 225), t = skin ? .04 + .12 * S(l, 150, 240) : S(l, 72, 112);
      for (let j = 0; j < 3; j++) p[i + j] = lerp(lerp([62, 68, 102][j], [226, 230, 242][j], t), 40, k);
      q[i] = q[i + 1] = q[i + 2] = 255 * k; q[i + 3] = 255;
    }
    g.putImageData(d, 0, 0); e.putImageData(o, 0, 0);
  });
  m.emissiveMap = Object.assign(new T.CanvasTexture(glow), {colorSpace: T.SRGBColorSpace, flipY: m.map.flipY, wrapS: m.map.wrapS, wrapT: m.map.wrapT, anisotropy: 8});
}
/** Ondas leves, mais fortes nas pontas. */
function waves(root, top) {
  const done = new Set();
  root.traverse(o => {
    const P = o.geometry?.attributes.position; if (!o.isMesh || !o.visible || done.has(P)) return; done.add(P);
    for (let i = 0; i < P.count; i++) {
      const x = P.getX(i), y = P.getY(i), z = P.getZ(i), k = T.MathUtils.smoothstep(top - y, .1, .45), a = (top - y) * 34 + Math.sign(x) * 1.2 + z * 14;
      P.setXYZ(i, x + Math.sin(a) * .0135 * k + Math.sign(x) * .012 * k, y, z + Math.cos(a) * .009 * k);
    }
    P.needsUpdate = true;
  });
}

/** Põe na personagem uma parte (cabelo ou corpo) de outro modelo VRM, com a física dele, seguindo os mesmos movimentos. */
async function attach(loader, vrm, scene, file, keep, hide) {
  const w = (await loader.loadAsync(file)).userData.vrm, flip = w.meta.metaVersion !== vrm.meta.metaVersion;
  T.VRMUtils.rotateVRM0(w); scene.add(w.scene);
  w.scene.traverse(o => { if (o.isMesh) o.visible = keep.test([o.material].flat()[0].name); });
  vrm.scene.traverse(o => { if (o.isMesh && hide.test([o.material].flat()[0].name)) o.visible = false; });
  const bone = (v, n) => v.humanoid.getRawBoneNode(n), a = V(), b = V(), names = Object.keys(w.humanoid.humanBones).filter(n => vrm.humanoid.getNormalizedBoneNode(n));
  const size = v => { const l = bone(v, "leftEye").getWorldPosition(V()), h = bone(v, "head").getWorldPosition(V()); return l.distanceTo(h); };
  scene.updateMatrixWorld(true); w.scene.scale.setScalar(size(vrm) / size(w));
  return {vrm: w, follow(dt) {
    for (const n of names) { const q = vrm.humanoid.getNormalizedBoneNode(n).quaternion, t = w.humanoid.getNormalizedBoneNode(n).quaternion; flip ? t.set(-q.x, q.y, -q.z, q.w) : t.copy(q); }
    w.humanoid.update(); w.scene.updateMatrixWorld(true);
    w.scene.position.add(bone(vrm, "head").getWorldPosition(a).sub(bone(w, "head").getWorldPosition(b))); w.scene.updateMatrixWorld(true);
    if (dt) w.springBoneManager?.update(dt);
    for (const m of w.materials || []) m.update?.(dt);   // sem isto o recorte transparente da roupa sai preto
  }};
}

/** Bolha de sono na ponta do nariz: cresce ao soltar o ar e estoura quando ela acorda. */
function bubble(vrm, face) {
  const g = new T.Group(), ball = new T.SphereGeometry(1, 32, 24), mat = (color, opacity, side = T.FrontSide) => new T.MeshBasicMaterial({color, opacity, side, transparent: true, depthWrite: false});
  const skin = new T.Mesh(ball, mat(0xbfe6ff, .34)), edge = new T.Mesh(ball, mat(0x3a4a86, .85, T.BackSide)), shine = new T.Mesh(ball, mat(0xffffff, .95)), dot = new T.Mesh(ball, mat(0xffffff, .8));
  edge.scale.setScalar(1.045); shine.scale.set(.2, .13, .05); shine.position.set(-.42, .5, .78); shine.rotation.z = .7; dot.scale.setScalar(.06); dot.position.set(-.62, .2, .78);
  edge.renderOrder = 10; skin.renderOrder = 11; shine.renderOrder = dot.renderOrder = 12;
  g.add(edge, skin, shine, dot); vrm.scene.parent.add(g); g.position.copy(face); vrm.humanoid.getRawBoneNode("head").attach(g);
  const base = g.scale.x, rest = g.position.clone(), front = V(0, 0, 1).transformDirection(vrm.humanoid.getRawBoneNode("head").matrixWorld.clone().invert());
  let size = 0, pop = 0;
  return {pop() { if (size > .004) pop = 1; }, update(target, dt) {
    if (pop > 0) { pop -= dt * 7; g.visible = pop > 0; g.scale.setScalar(base * size * (1.5 - .5 * pop)); for (const m of [skin, edge, shine, dot]) m.material.opacity *= .7; if (pop <= 0) size = 0; return; }
    size = lerp(size, target, ease(5, dt)); g.visible = size > .0015; if (!g.visible) return;
    skin.material.opacity = .34; edge.material.opacity = .85; shine.material.opacity = .95; dot.material.opacity = .8;
    g.scale.setScalar(base * size); g.position.copy(rest).addScaledVector(front, base * size * .75); g.position.y -= base * size * .55;
  }};
}

// Aparelho com pouca memória (Echo Show, Raspberry): texturas menores, antes de irem para a placa.
function slim(scene, max) {
  const done = new Set();
  scene.traverse(o => { for (const m of [o.material].flat()) if (m) for (const t of Object.values(m)) {
    const i = t?.isTexture && !done.has(t.source) && t.image, big = i ? Math.max(i.width, i.height) : 0;
    if (!(big > max) || i.data) continue;
    const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(i.width * max / big)); c.height = Math.max(1, Math.round(i.height * max / big));
    c.getContext("2d").drawImage(i, 0, 0, c.width, c.height); i.close?.(); t.source.data = c; t.needsUpdate = true; done.add(t.source);
  } });
}

export async function create(canvas, want = {}, lite = false) {
  const gl = new T.WebGLRenderer({canvas, alpha: true, antialias: !lite, powerPreference: "low-power"});
  const scene = new T.Scene(), cam = new T.PerspectiveCamera(20, 1, .1, 20), loader = new T.GLTFLoader();
  loader.register(p => new T.VRMLoaderPlugin(p));
  const vrm = (await loader.loadAsync(/^[^/\\]+\.vrm$/i.test(want.arquivo || "") ? encodeURI(want.arquivo) : "helena.vrm")).userData.vrm;
  T.VRMUtils.rotateVRM0(vrm); T.VRMUtils.removeUnnecessaryVertices(vrm.scene);
  const front = vrm.meta.metaVersion === "0" ? -1 : 1, root = vrm.humanoid.normalizedHumanBonesRoot;
  scene.add(vrm.scene);
  const key = new T.DirectionalLight(0xfff4ea, 2.7), fill = new T.AmbientLight(0xb9c4ff, .55);
  key.position.set(-1.1, 1.5, 2.2); scene.add(key, fill);

  const look = LOOKS[vrm.meta.title] && custom(LOOKS[vrm.meta.title], want);
  const hairdo = look ? await attach(loader, vrm, scene, "cabelo.vrm", /HAIR/, look.hide).catch(e => console.warn("Cabelo:", e.message)) : null;
  if (hairdo) {
    const w = hairdo.vrm, at = n => w.scene.worldToLocal(w.humanoid.getRawBoneNode(n).getWorldPosition(V()));
    if (look.parting) parting(w.scene, at("leftEye"), at("head"));
    if (look.wave) waves(w.scene, at("head").y + .2);
  }
  const wear = look?.body ? await attach(loader, vrm, scene, look.body, /Body|CLOTH/, /Body|CLOTH/).catch(e => console.warn("Traje:", e.message)) : null;
  if (wear) { wear.vrm.scene.traverse(o => { o.userData.suit = o.isMesh; }); shape(wear.vrm, look.build); sleeves(wear.vrm); wear.follow(0); }
  if (look) { adult(vrm, look); hairdo?.vrm.scene.scale.multiplyScalar(look.head); }
  const gem = look?.jewels && wear ? jewels(vrm, wear.vrm) : null;
  const glow = [], rims = [], done = new Set();
  scene.traverse(o => {
    if (!o.isMesh || !o.visible || !/_(FACE|EYE|SKIN|CLOTH|HAIR)/.test([o.material].flat()[0].name)) return;
    o.frustumCulled = false;
    let list = [o.material].flat();
    const s = list[0], hair = /HAIR/i.test(s.name), suited = !!o.userData.suit, skin = /SKIN/i.test(s.name) && !suited, cloth = /CLOTH/i.test(s.name) || suited;
    const red = hairdo && hair && !/HAIR_03/.test(s.name) || hairdo && /FaceBrow/.test(s.name);
    if (red && s.map && !done.has(s)) {
      if (!hair && look.skin) repaint(s, (g, w, h) => { const c = g.canvas; for (const y of [-3, 3, -5]) { g.globalCompositeOperation = "destination-over"; g.drawImage(c, 0, y); } });
      dye(s, hair ? look.hair : look.brow);
    }
    if (look && s.map && !done.has(s)) {
      if (look.skin && /Face_00_SKIN/.test(s.name)) makeup(s, look);
      if (look.iris && /EyeIris/.test(s.name)) dye(s, look.iris);
    }
    if (hair && list.length === 1) {           // o modelo não traz contorno no cabelo
      const line = s.clone(); line.isOutline = true; line.side = T.BackSide; line.outlineWidthMode = "worldCoordinates"; line.name += " (contorno)";
      o.geometry.clearGroups(); const n = o.geometry.index?.count ?? o.geometry.attributes.position.count;
      o.geometry.addGroup(0, n, 0); o.geometry.addGroup(0, n, 1); o.material = list = [s, line];
    }
    for (const m of list) {
      if (done.has(m)) continue; done.add(m);
      if (m.map) m.map.anisotropy = 8;
      if (m.isOutline) { m.outlineWidthFactor = hair ? .0011 : .0014; m.outlineColorFactor.set(skin ? 0x6b3140 : red ? 0x6b260c : hair ? 0x3c4a86 : 0x141a3c); m.outlineLightingMixFactor = 0; if (hair && look?.dyed) m.outlineColorFactor.setRGB(...look.dyed.map(x => x / 255), T.SRGBColorSpace); continue; }
      if (hair || skin || cloth) {
        m.shadingToonyFactor = .94; m.shadingShiftFactor = /Face/.test(m.name) ? -.02 : -.12;
        m.shadeColorFactor.set(skin ? 0xe9a9ae : red ? 0xd58a62 : hair ? 0x98a5dc : look?.suit ? 0x5a63b8 : 0x9a8f9c);
        m.parametricRimFresnelPowerFactor = hair ? 4 : 5; m.parametricRimLiftFactor = 0; m.rimLightingMixFactor = 0;
        if (red) { m.emissive.set(0); m.matcapFactor?.set(0x332018); }
        rims.push([m, red ? .16 : skin ? .22 : .75]);
      }
      if (hair && look?.dyed) m.shadeColorFactor.set(0xa8a2b4);
      if (skin && look?.skin) { m.color.set(look.skin); m.shadeColorFactor.set(0xe2a096); }
      if (suited && m.map) { suit(m); m.shadeColorFactor.set(0x8088b8); glow.push(m); }
      else if (cloth && m.map && look?.suit) { lights(m); glow.push(m); }
      m.needsUpdate = true;
    }
  });

  const bone = n => vrm.humanoid.getNormalizedBoneNode(n), B = Object.fromEntries(["spine", "chest", "neck", "head", "leftShoulder", "rightShoulder"].map(n => [n, bone(n)]));
  const E = vrm.expressionManager, eye = new T.Object3D(); scene.add(eye); vrm.lookAt.target = eye;
  scene.updateMatrixWorld(true);
  const sideL = Math.sign(bone("leftLowerArm").position.x), arms = {L: new Arm(vrm, "left", sideL, front), R: new Arm(vrm, "right", -sideL, front)};
  const home = vrm.humanoid.getRawBoneNode("head").getWorldPosition(V());
  const seen = wear?.vrm || vrm, raw = (v, n) => v.humanoid.getRawBoneNode(n).getWorldPosition(V());      // seen: o corpo que aparece
  if (wear) {
    wear.follow(0); hairdo?.follow(0); root.updateMatrixWorld(true); const body = torso(vrm, wear.vrm);
    for (const [k, side] of [["R", "right"], ["L", "left"]]) {
      const s = raw(seen, side + "UpperArm"), e = raw(seen, side + "LowerArm"), w = raw(seen, side + "Hand");
      Object.assign(arms[k], {body, wa: s.distanceTo(e), wb: e.distanceTo(w), gap: root.worldToLocal(s.clone()).sub(root.worldToLocal(arms[k].upper.getWorldPosition(V())))});
      // O cabelo desvia dos braços: põe os volumes dele onde o braço visível está.
      if (hairdo) for (const [n, p] of [["UpperArm", s], ["LowerArm", e], ["Hand", w]]) { const b = hairdo.vrm.humanoid.getRawBoneNode(side + n); b.parent.updateWorldMatrix(true, false); b.position.copy(b.parent.worldToLocal(p.clone())); b.updateMatrixWorld(true); }
    }
    arms.L.other = arms.R;
    for (const c of hairdo?.vrm.springBoneManager?.colliders || []) if (/Arm|Hand/.test(c.parent?.name)) c.shape.radius *= 1.12;
  }
  const cur = {...FACE, ...MOOD.off}, vel = {}, vis = {aa: 0, ih: 0, ou: 0, ee: 0, oh: 0}, accent = new T.Color(), tmp = new T.Color();
  let blinkAt = 0, blink = 0, glance = [0, 0], glanceAt = 0, vowel = "aa", vowelAt = 0, joyAt = 6000, nodAt = 0, nod = 0, wave = 0;
  let last = "off", since = -1e6, dozing = false, wakeAt = -1e6, dream = null, dreamAt = 0;
  let talkHands = ["open", "rest"], talkAt = 0, idle = null, idleAt = 5000, helloAt = -1e6, known = null, cheer = 0;
  const holo = holograms(scene, home), brolly = umbrella(scene), grip = ["rightMiddleProximal", "rightMiddleDistal"], hold = V(), aim = V(), tmpV = V();
  const joints = [hairdo?.vrm, vrm].flatMap(v => [...(v?.springBoneManager?.joints || [])]).map(j => ({j, dir: j.settings.gravityDir.clone(), power: j.settings.gravityPower}));
  let hat, open3d = 0, room = 0, wanted = 0, blow = 0, camZ = 3, camY = 0, lookY = 0;

  function resize(w, h, dpr) {
    gl.setPixelRatio(dpr); gl.setSize(w, h, false);
    const wide = w / h, tall = wide < 1 ? .82 : .66;       // altura visível, em metros
    cam.aspect = wide; cam.position.set(0, home.y - .02, (Math.max(tall, .54 / wide) / 2) / Math.tan(cam.fov * Math.PI / 360));
    camZ = cam.position.z; camY = cam.position.y; lookY = home.y + (wide < 1 ? -.13 : -.055); cam.updateProjectionMatrix(); aimCam();
  }
  // Abre o quadro para caber o que fica acima da cabeça: guarda-chuva, gorro e braços erguidos.
  function aimCam() { const up = .085 * room; cam.position.set(0, camY + up, camZ * (1 + .3 * room)); cam.lookAt(0, lookY + up, 0);
  }

  function draw(t, dt, {mood, voice, mic, color, calm, act = null, person = null, bye = false, asking = false, sky = null, feel = null, ft = 0, slow = 0, music = null, stretch = 0, wind = 0, night = false, xmas = false}) {
    const s = t / 1000, p = {...FACE, ...MOOD[mood]}, still = calm ? 0 : 1, awake = p.open > .3;
    let handR = MOOD[mood].R || "rest", handL = MOOD[mood].L || "rest", yawn = 0, mumble = 0;
    if (mood !== last) {
      const slept = last === "sleep" || last === "off";
      if (mood === "sleep") { since = t; dozing = !slept && !calm; dream = null; dreamAt = t + 14000 + Math.random() * 9000; }
      else if (last === "sleep") { snot?.pop(); if (mood !== "off" && t - since > 3000) { wakeAt = t; blinkAt = t + 650; } }
      last = mood;
    }
    const slumber = mood === "sleep", nap = (t - since) / 1000, asleepNow = slumber && (!dozing || nap > 7.6), up = (t - wakeAt) / 1000;
    if (slumber && dozing && nap < 7.6) {
      // Adormecendo: boceja, as pálpebras pesam, a cabeça cai, ela se assusta e desiste.
      Object.assign(p, {x: 0, y: 0, z: -2, fun: 0, lean: 1}); handR = handL = "rest";
      const S = T.MathUtils.smoothstep;
      if (nap < 3) { yawn = S(nap, .35, 1.1) * (1 - S(nap, 2.1, 2.8)); p.open = 1 - yawn * 1.05; p.x = -9 * yawn; p.sorrow = .35 * yawn; if (nap > .15 && nap < 2.7) handR = "yawn"; }
      else if (nap < 5.7) { const k = S(nap, 3, 5.5); p.open = .62 - .62 * k + .12 * Math.max(0, Math.sin(nap * 5)) * (1 - k); p.x = 21 * k * k; p.z = -2 - 6 * k; p.lean = 1 + 5 * k; }
      else if (nap < 6.3) { p.open = .95; p.x = -5; p.z = 2; p.gx = .25; }
      else { p.open = .45 * (1 - S(nap, 6.4, 7.2)); p.x = 5; p.z = -8; handR = "cheek"; handL = "prop"; }
    }
    if (asleepNow && !calm) {
      if (t > dreamAt) { dream = {kind: ["slip", "smile", "mumble"][Math.random() * 3 | 0], t}; dreamAt = t + 13000 + Math.random() * 14000; }
      const d = dream ? (t - dream.t) / 1000 : 99, bell = d < 4 ? Math.sin(d / 4 * Math.PI) : 0;
      if (dream?.kind === "slip" && d < 3.2) { const k = Math.min(1, d / 2.5); p.x += d < 2.5 ? 13 * k * k : -7; p.z += d < 2.5 ? -5 * k * k : 4; }
      if (dream?.kind === "smile") { p.fun += .6 * bell; p.z -= 2 * bell; }
      if (dream?.kind === "mumble") mumble = bell * Math.max(0, Math.sin(d * 9)) * .45;
    }
    if (!slumber && up < .75 && !calm) { p.open = 1.12; p.x -= 11 * (1 - up / .75); p.fun = 0; p.lean -= 3; if (up < .3) handR = "rest"; }   // acordou de susto
    // Vida própria: cumprimenta quem reconhece, varia os gestos da fala e se mexe enquanto espera.
    let moveR = null, moveL = null, quick = 6.5;
    if (person !== known) { if (person && !slumber) helloAt = t + (up < 1 ? 700 : 0); known = person; }
    const hello = (t - helloAt) / 1000, waving = !calm && !act && (hello > 0 && hello < 1.9 || bye && mood === "talk") && mood !== "hear";
    if (mood === "talk" && !act) {
      if (t > talkAt) { const all = [["open", "rest"], ["open", "open"], ["rest", "open"], ["heart", "rest"], ["point", "rest"], ["clasp", "clasp"]].filter(x => x + "" !== talkHands + ""); talkHands = all[Math.random() * all.length | 0]; talkAt = t + 1900 + Math.random() * 1900; }
      if (!calm) [handR, handL] = talkHands;
    }
    if (mood === "listen" && !act && !calm && up > 2) {
      if (!idle && t > idleAt) idle = {kind: night && Math.random() < .45 ? "yawn" : ["hair", "look", "clasp", "sway", "stretch"][Math.random() * 5 | 0], t};
      const q = idle ? (t - idle.t) / 1000 : 0, w = idle ? Math.sin(Math.min(1, q / 2.6) * Math.PI) : 0;
      if (idle?.kind === "hair" && q < 2.1) { handR = "hair"; moveR = V(.02 * w, -.05 * Math.max(0, q - .8), -.02 * w); p.z -= 5 * w; p.fun += .25 * w; }
      if (idle?.kind === "look") { p.gx = Math.sin(q * 2.4) * .7; p.gy = .15 * w; p.y += Math.sin(q * 2.4) * 11; }
      if (idle?.kind === "clasp") { handR = handL = "clasp"; p.z += 4 * Math.sin(q * 2.4); p.fun += .3 * w; }
      if (idle?.kind === "sway") { p.z += Math.sin(q * 4.8) * 6 * w; p.fun += .4 * w; p.open = 1 - .8 * w; }
      if (idle?.kind === "stretch") { p.x -= 7 * w; p.lean -= 4 * w; p.open = 1 - w; p.y += 6 * Math.sin(q * 3) * w; }
      if (idle?.kind === "yawn") { yawn = w; p.open = 1 - 1.05 * w; p.x -= 8 * w; p.fun = 0; if (q > .3 && q < 2.2) handR = "mouth"; }
      if (idle && q > 2.6) { idle = null; idleAt = t + 5000 + Math.random() * 7000; }
    } else idle = null;
    if (asking && mood === "listen") { p.z = 10; p.x = -2; p.fun = .2; handR = "point"; }     // espera um "confirmo"
    if (waving) { handR = "wave"; handL = "rest"; quick = 11; moveR = V(Math.sin(s * 11) * .028, 0, 0); p.fun = .8; p.z = -5 + Math.sin(s * 5.5) * 2; }
    wanted = xmas ? .4 : 0;
    if (night && !slumber && mood !== "mute" && p.open > .8) p.open *= .8;                    // de madrugada, pálpebras pesadas
    if (mood === "think" && !act && slow > 5 && !calm) {
      // Demorando: olha o relógio, depois tamborila os dedos.
      const c = (slow - 5) % 6.5; Object.assign(p, {gx: 0, gy: 0, x: 0, y: 0, z: 0});
      if (c < 3) { handL = "watch"; handR = "rest"; p.x = 13; p.gy = -.4; p.gx = -.05; p.z = -3; moveL = V(0, .006 * Math.sin(s * 9), 0); }
      else { handR = "clasp"; handL = "clasp"; p.gx = .5 * Math.sin(s * .9); p.gy = .35; p.z = 7; p.sorrow = .15; moveR = V(0, .014 * Math.max(0, Math.sin(s * 13)), 0); }
    }
    if (mood === "dance" || music != null && mood === "listen" && !idle && !act) {
      const m = calm ? 0 : .45 + .55 * Math.min(1, (music || 0) * 1.6), a = s * 5.6, k = mood === "dance" ? 1 : .4, part = Math.floor(s / 7) % 3;
      p.z += Math.sin(a) * 7 * m * k; p.x += Math.abs(Math.sin(a)) * 6 * m * k; p.y += Math.sin(a * .5) * 8 * m * k; p.fun = .75;
      if (mood === "dance") {
        quick = 11; p.open = part === 1 ? .05 : .95; if (part === 2) handR = "fist";
        moveR = V(.02 * Math.sin(a), .035 * m * Math.sin(a), 0); moveL = V(-.02 * Math.sin(a), -.035 * m * Math.sin(a), 0);
      }
    }
    if (sky && !act && !slumber) {
      const w = sky.kind, f = calm ? 0 : 1; handL = "rest"; moveL = moveR = null; quick = 9;
      if (w === "rain" || w === "storm") { handR = "umbrella"; wanted = 1; p.gy = .25; p.x -= 3; moveR = V(0, f * .004 * Math.sin(s * 2), 0); if (w === "storm") { p.sorrow = .45; p.fun = 0; p.lean += 3; if (s % 2.9 < .5) { p.open = 1.12; p.x += 5 * f; } } }
      if (w === "cold" || w === "snow") { handR = handL = "hug"; const b = f * .004 * Math.sin(s * 47); moveR = V(b, -.045, 0); moveL = V(-b, .035, 0); p.x += 5; p.z += f * .9 * Math.sin(s * 43); p.sorrow = w === "cold" ? .35 : 0; p.lean += 3; }
      if (w === "hot") { handR = "fan"; moveR = V(f * .035 * Math.sin(s * 15), 0, 0); p.sorrow = .35; p.fun = 0; p.open = .72; p.z -= 5; p.x -= 3; }
      if (w === "sun") { handR = "brow"; moveR = V(.03, .03, .01); p.fun = .8; p.gx = -.35; p.gy = .3; p.y -= 7; }
      if (w === "cloud") { handR = "open"; p.gy = .45; p.gx = .25 * Math.sin(s * .8); p.x -= 6; }
    }
    if (stretch && !act && mood !== "hear" && !slumber && !calm) {       // manhã: se espreguiça uma vez por dia
      const w = Math.sin(Math.min(1, stretch / 2.8) * Math.PI); wanted = 1; quick = 6; if (stretch < 2.1) handR = handL = "up"; moveR = V(0, .02 * w, 0); moveL = V(.01, .02 * w, 0);
      p.open = 1 - w; p.x = -9 * w; p.lean = -5 * w; p.z = 5 * Math.sin(stretch * 2.2) * w; p.fun = .6; yawn = Math.max(0, w - .35);
    }
    let laugh = 0;
    if (feel && !act && !slumber) {
      const f = calm ? 0 : 1; quick = 11; moveR = moveL = null;
      if (feel === "cut") { handR = "mouth"; handL = "rest"; quick = 16; Object.assign(p, {open: 1.14, fun: 0, joy: 0, z: 0, y: 0, x: -5 * Math.max(0, 1 - ft * 2) * f}); }
      if (feel === "confused") { handR = "ear"; handL = "rest"; Object.assign(p, {z: 13, x: 2, y: 6, fun: 0, sorrow: .25, lean: 5}); }
      if (feel === "laugh") { handR = "mouth"; handL = "rest"; laugh = f * (.35 + .35 * Math.sin(ft * 19)); Object.assign(p, {joy: 1, open: .1, x: 5 + f * 3 * Math.sin(ft * 19), z: -6 + f * 3 * Math.sin(ft * 5)}); }
      if (feel === "cheer") { handR = handL = "fist"; wanted = Math.max(wanted, .4); const b = f * Math.abs(Math.sin(ft * 7)); moveR = moveL = V(0, .05 * b, 0); Object.assign(p, {joy: .85, open: .1, x: -4 * b, z: f * 5 * Math.sin(ft * 3.5)}); }
      if (feel === "serious") { handR = handL = "clasp"; Object.assign(p, {fun: 0, joy: 0, open: .88, x: 4, y: 0, z: 0, gx: 0, gy: 0, lean: 4, sorrow: .1}); }
      if (feel === "sad") { handR = "heart"; handL = "rest"; Object.assign(p, {fun: 0, joy: 0, sorrow: .85, open: .8, x: 7, z: 6}); }
    }
    if (act && !slumber) {
      // Ação em andamento: gesto próprio, olhar no painel e reação ao resultado.
      const A = ACTS[act.kind], end = act.ok != null && act.done > .1, face = calm ? {} : A.face; quick = 10;
      Object.assign(p, {gx: 0, gy: 0, z: 0, sorrow: 0}, face); if (act.kind !== "sound") p.open = Math.max(p.open, .95);
      handR = A.R || "rest"; handL = A.L || "rest";
      const f = still0 => calm ? 0 : still0, tap = Math.max(0, Math.sin(act.t * 7.5));
      if (act.kind === "home" || act.icon === "lock") moveL = V(0, f(.012 * tap), f(.03 * tap));
      if (act.kind === "denied") {
        const hit = calm ? 0 : Math.max(0, 1 - act.t * 2.2), no = calm ? 0 : Math.sin(act.t * 8.5) * T.MathUtils.smoothstep(act.t, .3, .6) * (1 - T.MathUtils.smoothstep(act.t, 1.9, 2.5));
        moveR = V(0, .02 * hit, 0); moveL = V(0, .02 * hit - .004, .034); p.y = 13 * no; p.gx = -.35 * no; p.x -= 7 * hit; quick = 13;
        if (act.t > 2.6) { p.z = 7; p.sorrow = .5; }     // no fim, pede desculpas com a cabeça
        if (act.t > 2.9) handR = handL = "rest";
      }
      if (act.kind === "granted" && !calm) { const b = Math.max(0, 1 - Math.abs(act.t - .8) * 2); p.joy = act.t > .4 && act.t < 2.2 ? .85 : .2; if (p.joy > .5) p.open = .1; p.x = -5 * b; moveR = moveL = V(.03 * Math.min(1, act.t * 2), .05 * b, .02); }
      if (act.kind === "revoked") { moveR = V(f(Math.sin(act.t * 6) * .022), -.03, 0); if (act.t > 2.3) handR = "rest"; }
      if (act.kind === "learn") { if (mood === "talk") p.open = .95; p.x = f(3 * Math.sin(s * 1.6) + 4 * mic); }
      if (act.kind === "calling") { const c = act.t % 4.4; if (c > 2.2) handR = "mouth"; if (!calm) { p.y = 15 * Math.sin(act.t * 1.43); p.gx = .5 * Math.sin(act.t * 1.43); p.lean = 5; } moveR = c > 2.2 ? V(.075, -.01, .02) : V(.03, .03, .01); }
      if (act.kind === "alarm") { quick = 13; moveR = V(f(Math.sin(act.t * 13) * .035), f(.02 * Math.abs(Math.sin(act.t * 6.5))), 0); p.z = f(4 * Math.sin(act.t * 6.5)); p.x = f(-3 * Math.abs(Math.sin(act.t * 6.5))); }
      if (act.kind === "alert") { moveR = V(0, f(.018 * Math.max(0, Math.sin(act.t * 8))), 0); p.gx = act.t % 3 > 2 ? .4 : 0; }
      if (act.kind === "note") moveL = V(f(-.03 * ((act.t * 1.7) % 1)), f(.02 - .028 * Math.floor(act.t * 1.7) % 3 * .5 + .004 * Math.sin(act.t * 26)), .02);
      if (act.kind === "check" || act.kind === "search") { moveL = V(f(Math.sin(act.t * 3.4) * .045), f(.018 * Math.cos(act.t * 6.8)), .015); if (!calm) { p.gx += Math.sin(act.t * 3.4) * .14; p.y += Math.sin(act.t * 3.4) * 3; } }
      if (act.kind === "pc") { moveR = V(f(.02 * Math.sin(act.t * 4.1)), f(.011 * Math.sin(act.t * 23)), 0); moveL = V(f(.02 * Math.sin(act.t * 3.3 + 1)), f(.011 * Math.sin(act.t * 21 + 2)), 0); if (!calm) { p.gx += Math.sin(act.t * 1.9) * .2; p.x += Math.sin(act.t * 1.9) * 2; } }
      if (act.kind === "look" && !calm) { p.y += Math.sin(act.t * 2.2) * 6; p.gx += Math.sin(act.t * 2.2) * .2; }
      if (act.kind === "sound" && !calm) { p.z += Math.sin(act.t * 6.3) * 7; p.x += Math.abs(Math.sin(act.t * 6.3)) * 6; }
      if (end) {
        handL = handR = "rest"; moveL = moveR = null; Object.assign(p, {gx: 0, gy: 0, y: 0, z: 0, lean: 0});
        if (act.ok === true) { handR = "thumb"; p.fun = .4; p.joy = calm ? 0 : .75; p.open = calm ? 1 : .1; p.x = calm ? 0 : 7 * Math.max(0, Math.sin(act.done * 9)); p.z = -6; }
        else if (act.ok === false) { p.sorrow = .8; p.open = .8; p.x = 7; p.y = calm ? 0 : Math.sin(act.done * 11) * 9; }
        else { p.z = 10; handR = "point"; }
      }
    }
    if (mood === "talk" && !act && !waving && !feel && !sky && t > joyAt) { if (t > joyAt + 1100) joyAt = t + 5000 + Math.random() * 6000; else { p.joy = .9; p.open = 0; } }
    if (t > glanceAt) { glance = Math.random() < .55 ? [0, 0] : [(Math.random() - .5) * .5, (Math.random() - .5) * .25]; glanceAt = t + 1300 + Math.random() * 2600; }
    if (mood === "listen" || mood === "talk") { p.gx += glance[0]; p.gy += glance[1]; p.y += glance[0] * 9; }
    if (mood === "hear" && t > nodAt) { nod = 1; nodAt = t + 2200 + Math.random() * 2200; }     // concorda de vez em quando
    if (look?.smile && p.fun) p.fun += look.smile;
    if (look?.awake && p.open > .9) p.open += look.awake;
    nod = Math.max(0, nod - dt * 1.7);
    for (const k in FACE) { vel[k] = (vel[k] || 0) + ((p[k] - cur[k]) * 95 - (vel[k] || 0) * 17) * dt; cur[k] += vel[k] * dt; }

    // Corpo: respira, balança e gesticula com o volume da fala.
    const asleep = !awake && mood !== "game", lung = Math.sin(s * 1.45 + .45 * Math.sin(s * 1.45)) * still, br = asleep ? lung * 2.4 : Math.sin(s * 1.9) * still, rock = asleep ? Math.sin(s * .62) * still : 0, sw = Math.sin(s * (asleep ? .45 : .7)) * still, D = Math.PI / 180, f = front;
    wave += (voice - wave) * ease(7, dt);
    const beat = mood === "talk" ? wave * still : 0;
    // Ao inspirar, os ombros e o tronco sobem; ao soltar o ar, tudo desce e a cabeça pesa.
    const lift = asleep ? .5 + .5 * lung : .5 + .5 * br, rise = (asleep ? 6.5 : 1.8) * lift * D * sideL * still;
    B.leftShoulder?.rotation.set(0, 0, rise); B.rightShoulder?.rotation.set(0, 0, -rise);
    vrm.scene.position.y = (asleep ? .011 * lung : .0025 * br); vrm.scene.position.x = mood === "dance" && !calm ? .014 * Math.sin(s * 5.6) : 0; vrm.scene.updateMatrixWorld(true);
    B.spine.rotation.set((cur.lean * .5 + br * .4) * D * f, sw * 1.2 * D, (sw * .7 + rock * 1.8) * D * f);
    B.chest.rotation.set((cur.lean * .5 - br * 1.1) * D * f, cur.y * .15 * D, -sw * .5 * D * f);
    const hx = cur.x - (asleep ? lung * 2.6 : -br * .7) + Math.sin(nod * Math.PI * 2) * 5 * nod + beat * 4 * Math.sin(s * 5.2), hy = cur.y + sw * 1.5 + beat * 5 * Math.sin(s * 1.9), hz = cur.z + sw * .8 + (asleep ? Math.sin(s * .62 - .7) * 3.2 * still : 0) + beat * 5 * Math.sin(s * 2.7);
    B.neck.rotation.set(hx * .4 * D * f, hy * .4 * D, hz * .4 * D * f); B.head.rotation.set(hx * .6 * D * f, hy * .6 * D, hz * .6 * D * f);
    root.updateMatrixWorld(true);
    const head = root.worldToLocal(B.head.getWorldPosition(V()));
    const bob = V(Math.sin(s * 2.3) * .02 * beat, Math.sin(s * 3.9) * .035 * beat + br * .003, Math.cos(s * 2.9) * .03 * beat);
    const joined = handR === handL && Math.abs(HAND[handR].at[0]) < .1;     // mãos juntas balançam como uma só
    if (joined) bob.multiplyScalar(.45);
    arms.R.body?.frame();
    arms.R.update(handR, moveR || (asleepNow ? V(0, 0, 0) : mood === "think" ? V(0, Math.max(0, Math.sin(s * 3)) * .004 * still) : bob), head, root, dt, quick);
    arms.L.update(handL, moveL || (mood === "talk" && handL !== "rest" ? V(-bob.x, bob.y * (joined ? 1 : .8), bob.z) : V(0, asleepNow ? 0 : br * .003)), head, root, dt, quick);

    // Rosto
    if (awake && t > blinkAt) { blink = 1; blinkAt = t + (Math.random() < .2 ? 280 : 2300 + Math.random() * 3200); }
    blink = Math.max(0, blink - dt * 6);
    E.setValue("happy", T.MathUtils.clamp(cur.joy, 0, 1)); E.setValue("relaxed", T.MathUtils.clamp(cur.fun, 0, 1) * (1 - Math.min(1, cur.joy))); E.setValue("sad", T.MathUtils.clamp(cur.sorrow, 0, 1));
    E.setValue("blink", T.MathUtils.clamp(Math.max(1 - cur.open, Math.sin(blink * Math.PI)) - Math.max(0, cur.joy), 0, 1));
    eye.position.set(cur.gx, home.y + .02 + cur.gy, 2);
    // Boca: abre com o volume real; a vogal troca no ritmo das sílabas.
    if (t > vowelAt) { vowel = ["aa", "aa", "oh", "ee", "ih", "ou"][Math.random() * 6 | 0]; vowelAt = t + 90 + Math.random() * 90; }
    const open = mood === "talk" ? Math.min(1, voice * 1.5) : 0;
    for (const v in vis) { vis[v] += ((v === vowel ? open * .75 : 0) + (v === "aa" ? open * .4 + yawn * .85 + laugh : v === "oh" ? yawn * .35 + mumble : asleepNow && v === "ou" ? .12 : 0) - vis[v]) * ease(24, dt); E.setValue(v, vis[v] * (1 - .45 * Math.min(1, cur.joy))); }

    // Luz na cor do estado
    snot?.update(asleepNow && !calm && nap > (dozing ? 9 : 1.5) && !(dream?.kind === "mumble" && t - dream.t < 4000) ? .0085 + .0095 * (.5 - .5 * lung) : 0, dt);
    holo(slumber ? null : act, s, dt, color); document.body.dataset.asleep = asleepNow;
    accent.set(color);
    const pulse = mood === "talk" ? .55 + voice * 1.1 : mood === "hear" ? .55 + mic * 1.1 : asleep ? .3 + .11 * br : .6 + .15 * Math.sin(s * 2) * still;
    gem?.color.copy(accent).lerp(tmp.set(0xffffff), .25);
    for (const m of glow) { m.emissive.copy(accent); m.emissiveIntensity = pulse * .75 + .2; }
    for (const [m, k] of rims) m.parametricRimColorFactor.copy(tmp.copy(accent).multiplyScalar(k * (.6 + pulse * .5)));
    vrm.update(calm ? 0 : dt); if (calm) { vrm.humanoid.update(); E.update(); vrm.lookAt.update(0); }
    // Vento do ar-condicionado: soma uma força de lado à gravidade do cabelo.
    blow += (wind - blow) * ease(2.5, dt);
    for (const {j, dir, power} of joints) { const q = j.settings.gravityDir.copy(dir).multiplyScalar(power); if (blow > .01) q.add(tmpV.set(-1, .28 + .2 * Math.sin(s * 5), -.1).multiplyScalar(blow * (.13 + .07 * Math.sin(s * 3.1) + .035 * Math.sin(s * 7.7)))); j.settings.gravityPower = q.length(); if (j.settings.gravityPower > 1e-5) q.divideScalar(j.settings.gravityPower); else q.copy(dir); }
    hairdo?.follow(calm ? 0 : dt); wear?.follow(calm ? 0 : dt);
    hat?.userData.wear(xmas);
    open3d += ((sky && !act && !slumber && (sky.kind === "rain" || sky.kind === "storm") ? 1 : 0) - open3d) * ease(open3d > .5 && !sky ? 9 : 5, dt);
    vrm.scene.updateMatrixWorld(true); if (open3d > .02) hold.copy(raw(seen, grip[0])).lerp(raw(seen, grip[1]), .5); brolly(hold, aim.set(.0, home.y + .42, .03), open3d);
    if (Math.abs(wanted - room) > .002) { room += (wanted - room) * ease(calm ? 60 : 4, dt); aimCam(); }
    gl.render(scene, cam);
  }
  // O nariz é o ponto do rosto mais à frente, logo abaixo dos olhos.
  let nose = null; const ey = vrm.humanoid.getRawBoneNode("leftEye"), v = V();
  if (ey) { vrm.scene.updateMatrixWorld(true); const e = ey.getWorldPosition(V()); vrm.scene.traverse(o => { if (o.isMesh && /Face_00_SKIN/.test([o.material].flat()[0].name)) for (let i = 0, P = o.geometry.attributes.position; i < P.count; i++) { o.getVertexPosition(i, v); o.localToWorld(v); if (Math.abs(v.x - home.x) < .02 && v.y < e.y - .012 && v.y > e.y - .055 && (!nose || v.z > nose.z)) nose = v.clone(); } }); }
  gl.localClippingEnabled = true; hat = santa(scene, vrm.humanoid.getRawBoneNode("head"), hairdo ? [hairdo.vrm.scene] : [vrm.scene]); 
  const snot = nose ? bubble(vrm, nose) : null;
  if (lite) slim(scene, 512);
  for (let i = 0; i < 40; i++) draw(i * 16, .033, {mood: "off", voice: 0, mic: 0, color: "#8b94b8"});   // assenta o cabelo antes de aparecer
  return {resize, draw, info: () => gl.info};
}
