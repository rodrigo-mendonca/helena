// Volume do corpo: impede que mãos, braços, mangas, cabelo e gorro se atravessem.
import * as T from "./vendor.js";
const V = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z), CELL = .012;

/** Ajusta ao braço as mangas largas do traje, que apareciam como argolas soltas e entravam no peito. */
export function sleeves(w) {
  w.scene.updateMatrixWorld(true);
  const at = n => w.scene.worldToLocal(w.humanoid.getRawBoneNode(n).getWorldPosition(V())), low = at("leftLowerArm"), hand = at("leftHand"), ex = Math.abs(low.x), hx = Math.abs(hand.x), done = new Set();
  w.scene.traverse(m => {
    if (!m.isSkinnedMesh || !m.visible || !/Tops.*CLOTH/.test([m.material].flat()[0].name)) return;
    const P = m.geometry.attributes.position, I = m.geometry.index, SI = m.geometry.attributes.skinIndex, SW = m.geometry.attributes.skinWeight, bones = m.skeleton.bones, limb = {};
    for (const s of ["L", "R"]) limb[s] = bones.findIndex(b => b.name.endsWith(`_${s}_LowerArm`));
    for (const g of m.geometry.groups.length ? m.geometry.groups : [{start: 0, count: I.count}]) for (let k = g.start; k < Math.min(I.count, g.start + g.count); k++) {
      const i = I.getX(k); if (done.has(i)) continue; done.add(i);
      const x = P.getX(i), a = Math.abs(x), y = P.getY(i) - low.y, z = P.getZ(i) - low.z; if (a < ex - .07 || Math.abs(y) > .16) continue;
      const q = T.MathUtils.clamp((a - ex) / (hx - ex), 0, 1), cz = -.012 * q, r = Math.hypot(y, z - cz), fit = T.MathUtils.lerp(.041, .0355, q) + .03 * Math.max(0, r - .04), into = T.MathUtils.smoothstep(a, ex - .07, ex - .03), n = T.MathUtils.lerp(r, Math.min(r, fit), into) / (r || 1);
      P.setXYZ(i, Math.sign(x) * (a > hx - .012 ? hx - .012 + (a - hx + .012) * .22 : a), low.y + y * n, low.z + cz + (z - cz) * n);
      for (let j = 0; j < 4; j++) { const b = bones[SI.getComponent(i, j)]; if (SW.getComponent(i, j) && /Sleeve/.test(b?.name)) SI.setComponent(i, j, limb[b.name.includes("_L_") ? "L" : "R"]); }   // sem balanço próprio: a manga agora é justa
    }
    P.needsUpdate = SI.needsUpdate = true;
  });
}

/** Mede o tronco na pose inicial: até onde vai a frente em cada ponto e a largura em cada altura. */
export function torso(vrm, wear) {
  const chest = vrm.humanoid.getNormalizedBoneNode("chest") || vrm.humanoid.getNormalizedBoneNode("spine"), h = vrm.humanoid.getRawBoneNode("head").getWorldPosition(V()), rest = chest.matrixWorld.clone(), front = new Map(), half = new Map(), v = V(), back = new T.Matrix4();
  wear.scene.updateMatrixWorld(true);
  wear.scene.traverse(m => {
    if (!m.isSkinnedMesh || !m.visible) return;
    const P = m.geometry.attributes.position, I = m.geometry.index, SI = m.geometry.attributes.skinIndex, SW = m.geometry.attributes.skinWeight, g = m.geometry.groups[0] || {start: 0, count: I.count}, seen = new Set();
    for (let k = g.start; k < g.start + g.count; k++) {
      const i = I.getX(k); if (seen.has(i)) continue; seen.add(i);
      let b = 0, w = 0; for (let j = 0; j < 4; j++) if (SW.getComponent(i, j) > w) { w = SW.getComponent(i, j); b = SI.getComponent(i, j); }
      if (!/Hips|Spine|Chest|UpperLeg|Bust/.test(m.skeleton.bones[b].name)) continue;
      m.getVertexPosition(i, v); m.localToWorld(v).sub(h); const x = Math.abs(v.x), y = v.y; if (y > -.08 || y < -.8) continue;
      const cx = Math.round(x / CELL), cy = Math.round(y / CELL);
      for (let a = -3; a <= 3; a++) for (let c = -3; c <= 3; c++) { const key = (cx + a) * 1000 - (cy + c), z = v.z - .12 * CELL * Math.hypot(a, c); if (!(front.get(key) >= z)) front.set(key, z); }
      for (let c = -3; c <= 3; c++) if (y < -.2 && !(half.get(cy + c) >= x)) half.set(cy + c, x);
    }
  });
  return {
    frame() { back.copy(chest.matrixWorld).invert().premultiply(rest); },          // o tronco se inclina: volta o ponto para a pose medida
    /** Quanto empurrar o ponto p (no mundo), que tem raio r, para fora do corpo. ahead: só para a frente (mãos no centro), sem alternar de lado. */
    push(p, r, out, ahead) {
      v.copy(p).applyMatrix4(back).sub(h); const x = Math.abs(v.x), cy = Math.round(v.y / CELL), f = front.get(Math.round(x / CELL) * 1000 - cy), w = half.get(cy) ?? .13;
      if (f === undefined || v.z < -.09) return out.set(0, 0, 0);
      const dz = f + r - v.z, dx = w + r - x; if (dz <= 0 || dx <= 0) return out.set(0, 0, 0);
      if (ahead) return out.set(0, 0, dz * Math.min(1, dx / .04));     // entra aos poucos na beirada: sem degrau
      return x > w * .85 && dx < dz ? out.set(Math.sign(v.x) * dx, 0, 0) : out.set(0, 0, dz);
    },
  };
}

/** Distância entre um ponto e o segmento a-b. */
export function near(p, a, b) { const d = b.clone().sub(a), t = T.MathUtils.clamp(p.clone().sub(a).dot(d) / d.lengthSq(), 0, 1); return p.distanceTo(d.multiplyScalar(t).add(a)); }
