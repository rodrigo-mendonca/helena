import {ahead, behind, season} from "./vida.js";
const $ = id => document.getElementById(id), body = document.body;
const calm = {matches: false};      // [interface] animacoes, em config.toml; não depende do Windows
let status = null, level = [0, 0], online = false;

/* ---------- conversa ---------- */
const rows = new Map(), log = $("log"), clock = new Intl.DateTimeFormat("pt-BR", {hour: "2-digit", minute: "2-digit"});
let stick = true;
log.addEventListener("scroll", () => { stick = log.scrollHeight - log.scrollTop - log.clientHeight < 60; $("down").hidden = stick; });
$("down").onclick = () => { stick = true; follow(); };
const follow = () => { if (stick) log.scrollTop = log.scrollHeight; $("down").hidden = stick; };
const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

// Câmera ao vivo dentro da conversa: uma por vez, fecha sozinha no prazo.
let live = null;
function liveCard(p) {
  const box = make("div", "pic live"), img = make("img"), tag = make("span", "", `${p.label}, abrindo...`), x = make("button", "shut", "Fechar"); let timer = 0, over = false;
  const end = why => { if (over) return; over = true; clearTimeout(timer); img.src = "data:,"; img.remove(); box.classList.remove("on", "big"); box.classList.add("off"); tag.textContent = `${p.label}, ${why}`; x.remove(); if (live === end) live = null; };
  x.type = "button"; x.onclick = e => { e.stopPropagation(); end("câmera fechada"); };
  img.alt = `Câmera ${p.label} ao vivo`; img.title = "Ampliar"; img.onclick = () => box.classList.toggle("big"); box.append(img, tag, x);
  const left = p.live * 1000 - Date.now(); if (left < 1000) { end("câmera fechada"); return box; }
  live?.("câmera fechada"); live = end; timer = setTimeout(() => end("câmera fechada"), left);
  img.onload = () => { if (!over && !box.classList.contains("on")) { box.classList.add("on"); tag.textContent = `${p.label}, ao vivo`; follow(); } };
  img.onerror = () => end("a câmera não respondeu"); img.src = "camera/" + p.id; return box;
}
addEventListener("keydown", e => { if (e.key === "Escape") document.querySelectorAll(".pic.big").forEach(b => b.classList.remove("big")); });

function show(m) {
  let r = rows.get(m.id);
  if (!r) {
    r = {el: make("li", "row " + m.who), who: make("div", "who"), bubble: make("div", "bubble"), did: make("ul", "did"), note: make("div", "note"), pics: make("div", "pics"), n: 0, d: 0, f: 0};
    r.name = make("b"); r.who.append(r.name, " " + clock.format(m.t * 1000));
    r.el.append(r.who, r.pics, r.bubble, r.did, r.note); rows.set(m.id, r); $("msgs").append(r.el);
  }
  r.name.textContent = m.name || "Você";
  if (m.who === "pessoa") { r.bubble.textContent = m.text; r.el.classList.toggle("blocked", !!m.blocked); r.note.textContent = m.blocked ? "sem permissão" : ""; }
  else {
    for (; r.n < m.lines.length; r.n++) r.bubble.append(make("span", "line", (r.n ? " " : "") + m.lines[r.n]));
    for (; r.d < m.did.length; r.d++) r.did.append(make("li", m.did[r.d].ok ? "" : "bad", m.did[r.d].text));
    for (const L = m.photos || []; r.f < L.length; r.f++) {
      const p = L[r.f]; if (p.live) { r.pics.append(liveCard(p)); continue; }
      const b = make("button", "pic"), i = make("img"); b.type = "button"; b.title = "Ampliar"; i.alt = p.label; i.src = "foto/" + p.id;
      i.onload = follow; i.onerror = () => b.remove(); b.onclick = () => b.classList.toggle("big"); b.append(i, make("span", "", p.label)); r.pics.append(b);
    }
    r.note.textContent = m.cut ? "interrompida" : "";
  }
  r.bubble.hidden = m.who === "helena" && !m.lines.length; r.did.hidden = !r.d; r.note.hidden = !r.note.textContent;
  $("empty").hidden = true; follow();
}

/* ---------- estado ---------- */
const LABEL = {off: "Sem conexão. Tentando de novo...", sleep: "", dance: "Curtindo a música", listen: "Estou ouvindo", hear: "Ouvindo você", think: "Pensando...", talk: "Falando", mute: "Microfone desligado", game: "Modo jogo"};
const ACT = {home: "Cuidando da casa", check: "Verificando a casa", pc: "Mexendo no computador", look: "Olhando a tela", search: "Pesquisando na internet", note: "Anotando", sound: "Cuidando do som", denied: "Acesso negado", granted: "Acesso liberado", revoked: "Acesso removido", learn: "Aprendendo a sua voz", alarm: "Lembrete", calling: "Chamando", alert: "Aviso da casa"};
const HOLD = {home: 1.7, check: 1.9, pc: 2.3, look: 2.1, search: 2.2, note: 2.1, sound: 2.2, denied: 3.4}, acts = [];
const TIMED = {denied: 3.4, granted: 3.2, revoked: 3.2, alarm: 7, alert: 6.5}, FEEL = {cut: 1.3, confused: 3, laugh: 2.6, cheer: 3.4, serious: 4, sad: 3.2};   // cenas de duração fixa, em segundos
const urgent = a => a && (a.kind === "alarm" || a.kind === "alert");
let feel = null, sky = null, joke = false, slow = 0, party = null, wasParty = false, stretch = 0, wind = 0, windFor = 0, houseTimer = 0, learned = 0, music = 0, calling = 0;
const react = k => { feel = {kind: k, t: 0}; if (k === "cheer") party = 0; };
function house(a) {
  // A ação também muda o palco: luz, persiana e vento do ar.
  if (a.icon === "climate") { windFor = a.on === false ? 0 : 6; return; }
  const h = a.icon === "light" ? (a.on === false ? "dark" : "light") : a.icon === "cover" ? (a.on === false ? "close" : "open") : null;
  if (!h) return; body.dataset.house = h; clearTimeout(houseTimer); houseTimer = setTimeout(() => delete body.dataset.house, h === "open" ? 1600 : 4200);
}
let mood = "off", lastLine = "";
function reading(L) {
  // Frase para ler em voz alta enquanto ela aprende a voz. As palavras já lidas ficam apagadas.
  const box = $("read"); box.hidden = !L?.line; if (!L?.line) { lastLine = ""; return; }
  $("readhint").textContent = `${L.name}, leia em voz alta · frase ${L.n} de ${L.of}`; box.classList.toggle("miss", !!L.miss);
  const key = L.line + L.read; if (key === lastLine) return;
  if (!lastLine.startsWith(L.line)) { box.classList.remove("next"); void box.offsetWidth; box.classList.add("next"); }
  lastLine = key; $("readline").replaceChildren(...L.line.split(" ").map((w, i) => make("span", i < L.read ? "ok" : "", (i ? " " : "") + w)));
  $("readsteps").replaceChildren(...Array.from({length: L.of}, (_, i) => make("i", i < L.n - 1 ? "ok" : i === L.n - 1 ? "now" : "")));
}
function apply(s) {
  status = s;
  const next = !online || !s ? "off" : s.state === "falando" ? "talk" : s.muted ? "mute" : s.hearing ? "hear" : s.state === "pensando" ? "think" : s.active ? "listen" : s.game ? "game" : s.music ? "dance" : "sleep";
  if (next !== mood) {
    if (mood === "talk" && joke && next !== "hear") react("laugh");        // ri depois de contar a piada
    if (next !== "talk") joke = false;
    slow = 0; mood = next; body.dataset.mood = mood;
  }
  if (s && s.party && !wasParty) party = 0; wasParty = !!(s && s.party);
  if (mood === "hear" || mood === "sleep" || mood === "off" || mood === "mute" || mood === "dance") acts.splice(0, acts.length, ...acts.filter(a => urgent(a) && (mood !== "hear" || a.t < 1)));      // você falou: ela larga o que estava mostrando
  $("state").textContent = acts[0] ? ACT[acts[0].kind] + (TIMED[acts[0].kind] ? "" : "...") : s?.calling && online && mood !== "hear" ? `Chamando ${s.calling}` : s?.learn && online ? `Aprendendo a voz de ${s.learn.name}` : s && online && s.waiting && mood !== "talk" ? `Esperando a permissão para ${s.waiting}` : LABEL[mood] + (s && s.person && (mood === "listen" || mood === "hear") ? `, ${s.person}` : "");
  reading(online && s ? s.learn : null);
  $("hearing").hidden = mood !== "hear"; $("thinking").hidden = mood !== "think"; follow();
  const off = !!(s && s.muted), b = $("mic"); b.setAttribute("aria-pressed", off); b.title = "Ligar ou desligar o microfone" + (s?.mic ? `. Usando: ${s.mic}` : ""); b.disabled = !online; b.lastElementChild.textContent = off ? "Ligar microfone" : "Desligar microfone";
}
$("mic").onclick = () => fetch("microfone", {method: "POST", headers: {"X-Helena": "1"}}).catch(() => {});

/* ---------- personagem 3D (personagem.js) ---------- */
const bars = [...$("hearing").querySelectorAll(".bars i")], stage = $("girl");
let voice = 0, mic = 0, girl = null, dressed = false;
const lite = new URLSearchParams(location.search).has("leve");      // pedida pelo aplicativo em aparelhos com pouca memória
let ease = lite ? .75 : 1;                                  // aparelho lento (Raspberry): desenha com menos pontos
const fit = () => girl?.resize(stage.clientWidth, stage.clientHeight, Math.min(devicePixelRatio || 1, 2) * ease);
// [personagem] e [cores], em config.toml.
const TONE = {esperando: "sleep", ouvindo: "listen", pensando: "think", falando: "talk", mudo: "mute", jogo: "game"};
function dress(h) {
  $("call").textContent = `“${h.name}”`; stage.setAttribute("aria-label", `${h.name}, a assistente, em 3D`);
  if (dressed) return; dressed = true;
  const css = Object.entries(h.colors || {}).filter(([k, v]) => TONE[k] && /^#[0-9a-f]{6}$/i.test(v)).map(([k, v]) => k === "esperando" ? `:root{--acc:${v}}` : `[data-mood=${TONE[k]}]{--acc:${v}}`);
  if (css.length) document.head.append(make("style", "", css.join("")));
  import("./personagem.js").then(m => m.create(stage, h.look, lite)).then(g => { girl = g; fit(); new ResizeObserver(fit).observe(stage); stage.classList.add("ready"); })
    .catch(e => { console.warn("Personagem 3D:", e.message); $("girlfail").hidden = false; });
}

const es = new EventSource("eventos");
es.onerror = () => { online = false; level = [0, 0]; apply(status); };
es.onmessage = ev => {
  const e = JSON.parse(ev.data);
  if (e.hello) {
    dress(e.hello); calm.matches = e.hello.motion === false; body.classList.toggle("still", calm.matches);
    online = true; document.title = $("name").textContent = e.hello.name; rows.clear(); $("msgs").replaceChildren(); $("empty").hidden = e.hello.msgs.length > 0;
    e.hello.msgs.forEach(show); apply(e.hello.status);
  } else if (e.msg) show(e.msg);
  else if (e.drop) { rows.get(e.drop)?.el.remove(); rows.delete(e.drop); }
  else if (e.status) apply(e.status);
  else if ("live" in e) live?.("câmera fechada");
  else if (e.feel) { if (e.feel === "joke") joke = true; else react(e.feel); }
  else if (e.weather) { if (sky?.kind === e.weather) sky.end = sky.t + 7; else sky = {kind: e.weather, t: 0, end: 7}; }
  else if (e.act) {
    const old = acts.find(a => a.id === e.act.id);
    if (old) old.ok = e.act.ok;
    else if (e.act.kind && (mood !== "hear" || urgent(e.act))) { if (TIMED[e.act.kind]) acts.length = 0; acts.push({...e.act, ok: undefined, t: 0, done: 0}); if (acts.length > 4) acts.splice(1, 1); apply(status); }
  }
  else if (e.level) level = e.level;
};

function step(dt) {
  // As ferramentas respondem em milésimos; cada ação fica visível um tempo mínimo e só a última mostra o resultado.
  const a = acts[0];
  if (!a) {
    const who = online && status?.calling;
    if (who && (mood === "listen" || mood === "talk")) { calling += dt; body.dataset.act = "calling"; return {kind: "calling", icon: "bell", text: `${who}?`, pct: 1, t: calling, done: 0, ok: null}; }
    calling = 0;
    const L = online && status?.learn; if (!L) { learned = 0; delete body.dataset.act; return null; }
    // O servidor só soma ao fim de cada frase; enquanto a pessoa fala, o anel anda devagar.
    learned = learned < L.pct ? learned + (L.pct - learned) * Math.min(1, dt * 4) : mood === "hear" && mic > .08 ? Math.min(L.pct + .16, .97, learned + dt / 22) : learned;
    body.dataset.act = "learn"; return {kind: "learn", icon: "learn", text: `${L.name} ${Math.round(learned * 100)}%`, pct: learned, mic, t: 1, done: 0, ok: null};
  }
  body.dataset.act = a.kind; a.t += dt;
  if (TIMED[a.kind]) { if (a.t > TIMED[a.kind]) { acts.shift(); apply(status); } return {...a, ok: null}; } if (a.ok !== undefined && a.t > HOLD[a.kind] / Math.min(2, acts.length)) { if (!a.done && a.ok === true) house(a); a.done += dt; }
  if (a.done > (acts.length > 1 && a.ok === true ? .01 : 1.25) || a.t > 60) { acts.shift(); apply(status); }
  return {...a, ok: a.done > 0 ? a.ok : null};
}
function draw(t, dt) {
  voice += (level[0] - voice) * Math.min(1, dt * 22); mic += (level[1] - mic) * Math.min(1, dt * 18);
  const now = season(new Date()), act = step(dt), lively = mood !== "sleep" && mood !== "off" && mood !== "mute", still = calm.matches;
  music = Math.max((level[2] || 0), music - dt * 1.5);
  if (feel && ((feel.t += dt) > FEEL[feel.kind] || mood === "sleep")) feel = null;
  if (sky && ((sky.t += dt) > sky.end || !lively)) sky = null;
  if (party != null && (party += dt) > 9) party = null;
  slow = mood === "think" && !act ? slow + dt : 0; windFor = Math.max(0, windFor - dt); wind += ((windFor > 0 ? 1 : 0) - wind) * Math.min(1, dt * 2.5);
  if (now.newYear && lively && !draw.newYear) { draw.newYear = true; party = 0; }
  if (stretch) { if ((stretch += dt) > 2.8) stretch = 0; }
  else if (now.morning && mood === "listen" && !act) { const day = new Date().toDateString(); if (localStorage.bomdia !== day) { localStorage.bomdia = day; stretch = .01; } }
  const e = still ? {} : {feel: feel?.kind, ft: feel?.t, sky, dance: mood === "dance", party, alarm: urgent(act) ? act.t : null};
  behindArgs = still ? null : [t / 1000, sky, wind];
  ahead(ag, W, H, t / 1000, e, color);
  girl?.draw(t, dt, {mood: urgent(act) && !lively ? "listen" : mood, sky, feel: feel?.kind, ft: feel?.t, slow, music: status?.music ? music : null, stretch, wind, night: now.night, xmas: now.hat, voice, mic, color, calm: still, act, person: online && status?.active ? status.person : null, bye: !!status && !status.active, asking: !!status?.asking});
  if (mood === "hear") bars.forEach((b, i) => b.style.transform = `scaleY(${Math.min(1, .15 + mic * (.7 + .5 * Math.sin(t / 77 + i * 1.7))).toFixed(2)})`);
}

/* ---------- retícula: as ondas chegam quando ela ouve e saem quando ela fala ---------- */
const cv = $("dots"), g = cv.getContext("2d"), GAP = 19, air = $("air"), ag = air.getContext("2d");
let behindArgs = null;
let color = "#8b94b8", W = 0, H = 0, phase = 0, mix = {in: 0, out: 0, spin: 0};
new ResizeObserver(() => { const r = Math.min(devicePixelRatio || 1, 2); W = cv.clientWidth; H = cv.clientHeight; cv.width = W * r; cv.height = H * r; g.setTransform(r, 0, 0, r, 0, 0); air.width = W * r; air.height = H * r; ag.setTransform(r, 0, 0, r, 0, 0); }).observe(cv);
function dots(t, dt) {
  const k = Math.min(1, dt * 4), want = {in: mood === "hear" ? 1 : mood === "listen" ? .45 : 0, out: mood === "talk" ? 1 : mood === "dance" ? .6 : 0, spin: mood === "think" ? 1 : 0};
  for (const q in mix) mix[q] += (want[q] - mix[q]) * k;
  if (!calm.matches) phase += dt * (1.2 + mix.out * 5 + mix.in * 3 + mix.spin * 2.2);
  g.clearRect(0, 0, W, H); g.fillStyle = color; g.globalAlpha = .5; g.beginPath();
  const cx = W / 2, cy = H * .44, far = Math.hypot(W, H) * .56, slow = Math.sin(t / 1700);
  for (let j = 0, y = GAP / 2; y < H + GAP; y += GAP * .866, j++) for (let x = j % 2 ? 0 : GAP / 2; x < W + GAP; x += GAP) {
    const dx = x - cx, dy = y - cy, r = Math.hypot(dx, dy), n = r / far;
    let a = .16 + .05 * slow + n * .12;
    if (mix.in > .01) a += mix.in * (.12 + mic * .75) * Math.max(0, Math.sin(r * .034 + phase)) * (1.15 - n);
    if (mix.out > .01) a += mix.out * (.08 + Math.max(voice, mood === "dance" ? music : 0) * .95) * Math.max(0, Math.sin(r * .03 - phase)) * (1.25 - n);
    if (mix.spin > .01) a += mix.spin * .42 * Math.max(0, Math.sin(Math.atan2(dy, dx) * 3 + r * .013 - phase)) * (1.1 - n);
    const z = Math.min(GAP * .52, Math.max(.6, a * GAP * .62)); g.moveTo(x + z, y); g.arc(x, y, z, 0, 6.283);
  }
  g.fill(); if (behindArgs) { const [s, k, w] = behindArgs; behind(g, W, H, s, k, w); }
}

// A cor da transição vem em oklab; um ponto pintado devolve o valor em RGB que o 3D entende.
const paint = Object.assign(document.createElement("canvas"), {width: 1, height: 1}).getContext("2d", {willReadFrequently: true});
const tone = () => { paint.fillRect(0, 0, 1, 1); const [r, gr, b] = paint.getImageData(0, 0, 1, 1).data; return `rgb(${r},${gr},${b})`; };
let prev = performance.now(), skip = 0, took = 0, count = 0, odd = false;
function pace(ms) {
  if (ms > 400) { took = count = 0; return; }   // a janela estava escondida
  took += ms;
  if (++count < 45) return;
  if (took / count > (lite ? 60 : 42) && ease > .5) { ease = Math.max(.5, ease * .75); fit(); }
  took = count = 0;
}
function frame(t) {
  requestAnimationFrame(frame);
  if (lite && t - prev < 36) return;            // até uns 25 quadros por segundo
  if ((mood === "sleep" || mood === "off" || mood === "mute" || mood === "game") && (skip = (skip + 1) % (mood === "sleep" ? 2 : 3))) return;   // parada, gasta um terço
  if (girl && mood !== "sleep" && mood !== "off" && mood !== "mute" && mood !== "game") pace(t - prev);
  const dt = Math.min(.05, (t - prev) / 1000); prev = t; odd = !odd; paint.fillStyle = getComputedStyle(body).getPropertyValue("--acc").trim() || color; color = tone(); draw(t, dt); if (ease > .6 || odd) dots(t, ease > .6 ? dt : dt * 2);
}
apply(null); requestAnimationFrame(frame);
