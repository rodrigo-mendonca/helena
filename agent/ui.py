"""Tela da Helena no navegador. Só atende este computador e guarda a conversa apenas na memória.
Um computador convidado tem a própria tela: ele a pede pela ligação cifrada de rooms.py, nunca por esta porta."""
import json, queue, re, secrets, threading, time
from collections import deque
from types import SimpleNamespace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote
from . import mood
from .access import COUNT
from .common import CFG, ROOT, debug

C = CFG.get("interface", {})
PORT = C.get("porta", 8765)
LIVE_FOR = 180                               # uma câmera ao vivo fecha sozinha
URL = f"http://127.0.0.1:{PORT}/"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".woff2": "font/woff2", ".vrm": "model/gltf-binary", ".svg": "image/svg+xml"}
DID = {"HassTurnOn": "Ligou", "HassTurnOff": "Desligou", "HassSetPosition": "Ajustou", "HassLightSet": "Ajustou a luz",
       "HassClimateSetTemperature": "Ajustou o ar", "HassMediaPause": "Pausou", "HassMediaUnpause": "Continuou",
       "HassMediaNext": "Pulou a faixa", "HassSetVolume": "Ajustou o volume", "HassListAddItem": "Adicionou à lista",
       "HassVacuumStart": "Iniciou o aspirador", "HassVacuumReturnToBase": "Recolheu o aspirador", "GetLiveContext": "Consultou a casa",
       "get_items": "Leu a lista", "GetDateTime": "Viu a hora", "pc_open_app": "Abriu", "pc_window": "Mexeu na janela", "pc_list_windows": "Viu as janelas",
       "pc_volume": "Ajustou o volume", "pc_media": "Controlou a mídia", "pc_open_url": "Abriu o site", "pc_web_search": "Abriu a pesquisa",
       "pc_type": "Digitou", "pc_keys": "Usou o atalho", "pc_click": "Clicou em", "pc_click_visual": "Clicou em", "pc_look": "Olhou a tela", "pc_webcam": "Olhou pela webcam", "pc_mouse": "Mexeu o mouse", "pc_deskdive": "Testou o DeskDive",
       "pc_lock": "Bloqueou o PC", "pc_power": "Energia do PC", "ag_search": "Pesquisou", "ag_reminder": "Lembretes", "ag_watch": "Avisos", "ag_calendar": "Agenda",
       "ag_memory": "Memória", "ag_routine": "Rotinas", "ag_call": "Chamou:", "alexa_comando": "Pediu à Alexa:", "falar_mensagem_personalizada": "Falou pela Alexa:",
       "camera_tirar_foto": "Fotografou:", "ao_vivo": "Abriu a câmera:", "vou_jogar": "Preparou a casa para jogar", "HassVacuumCleanArea": "Mandou aspirar", "HassStopMoving": "Parou",
       "HassMediaPrevious": "Voltou a faixa", "HassSetVolumeRelative": "Ajustou o volume", "HassMediaPlayerMute": "Silenciou", "HassMediaPlayerUnmute": "Tirou do mudo",
       "HassListCompleteItem": "Concluiu na lista", "HassListRemoveItem": "Tirou da lista"}
PLACES = {"light": "luzes", "cover": "persianas", "climate": "ar-condicionado", "media_player": "TV e som", "switch": "tomadas"}


def describe(name, a):
    """"intent__HassTurnOff", {"area": "Cozinha", "domain": ["light"]} -> "Desligou luzes · Cozinha"."""
    what = a.get("name") or a.get("title") or a.get("query") or a.get("text") or a.get("url") or a.get("keys") or a.get("description") or a.get("comando") or a.get("mensagem") or a.get("camera") or ""
    if a.get("comodo"):
        what += f" · {a['comodo']}"
    if not what and a.get("domain"):
        d = a["domain"] if isinstance(a["domain"], list) else [a["domain"]]
        what = ", ".join(PLACES.get(x, "") for x in d).strip(", ")
    if a.get("temperature") is not None:
        what = f"{a['temperature']}°"
    s = DID.get(name.split("__")[-1], name) + (f" {what}" if what else "")
    return (s + (f" · {a['area']}" if a.get("area") else ""))[:90]


def action(name, a):
    """Como a personagem mostra esta ferramenta: (gesto, ícone, liga/desliga)."""
    n = name.split("__")[-1]
    d = a.get("domain") or ""
    what = " ".join([d if isinstance(d, str) else " ".join(d), str(a.get("name") or "")]).lower()
    icon = next((i for i, w in (("light", ("light", "luz", "lamp", "led", "abajur")), ("cover", ("cover", "persiana", "cortina")), ("climate", ("climate", "ar ", "ar-", "clima")),
                                ("tv", ("media_player", "tv")), ("vacuum", ("vacuum", "aspirador")), ("plug", ("switch", "tomada", "pc"))) if any(x in what + " " for x in w)), "house")
    fixed = {"GetLiveContext": ("check", "house"), "GetDateTime": ("check", "clock"), "HassLightSet": ("home", "light"), "HassSetPosition": ("home", "cover"),
             "HassClimateSetTemperature": ("home", "climate"), "HassVacuumStart": ("home", "vacuum"), "HassVacuumReturnToBase": ("home", "vacuum"),
             "HassSetVolume": ("sound", "sound"), "HassMediaPause": ("sound", "sound"), "HassMediaUnpause": ("sound", "sound"), "HassMediaNext": ("sound", "sound"),
             "HassListAddItem": ("note", "list"), "alexa_comando": ("sound", "sound"), "falar_mensagem_personalizada": ("sound", "sound"), "camera_tirar_foto": ("look", "target"), "ao_vivo": ("look", "target"), "get_items": ("note", "list"), "pc_volume": ("sound", "sound"), "pc_media": ("sound", "sound"),
             "pc_look": ("look", "target"), "pc_webcam": ("look", "target"), "pc_mouse": ("pc", "target"), "pc_deskdive": ("look", "target"), "pc_click_visual": ("look", "target"), "pc_lock": ("pc", "lock"), "pc_power": ("pc", "lock"), "pc_web_search": ("search", "globe"),
             "ag_search": ("search", "globe"), "ag_reminder": ("note", "clock"), "ag_watch": ("note", "clock"), "ag_calendar": ("note", "clock"), "ag_memory": ("note", "list"), "ag_routine": ("note", "list"), "ag_call": ("alarm", "bell")}
    kind, icon = fixed.get(n) or (("pc", "window") if n.startswith("pc_") else ("home", icon) if n.startswith("Hass") else ("check", "house"))
    return {"kind": kind, "icon": icon, "on": n != "HassTurnOff" and a.get("position") != 0}


class UI:
    def __init__(self, agent, name, guest=False):
        self.a, self.name = agent, name
        self.lock, self.clients, self.msgs = threading.RLock(), [], deque(maxlen=200)
        self.mic, self.last, self.count, self.acts = 0.0, None, 0, 0
        self.guest, self.handler = guest, self._handler()
        # Convidado: a música é deste PC e quem abre a página é rooms.py.
        self.music = SimpleNamespace(on=False, peak=0.0) if guest else mood.Music(lambda: bool(self.clients) and not agent.gaming)
        agent.speaker.on_sentence, agent.speaker.on_cut = self.spoke, self.cut
        self.notice = None                     # (texto, hora) do último aviso, para a ilha
        self.photos, self.live = {}, None      # live: (id, câmera, prazo, de onde vem se for webcam)
        threading.Thread(target=self._pulse, daemon=True).start()
        if guest:
            return
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT), self.handler)
        self.server.daemon_threads = True
        agent.ha.on_photo, agent.ha.on_live = (lambda *a: self.whose().photo(*a)), (lambda *a: self.whose().camera(*a))
        for target in (agent.ha, agent.pc, agent.extras):
            self._watch(target)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def whose(self):
        """A tela de quem fez o pedido que está sendo atendido; sem uma, a deste PC."""
        return getattr(getattr(self.a, "serving", None), "ui", None) or self

    # --- o que aparece na conversa
    def emit(self, e):
        with self.lock:
            for q in self.clients[:]:
                try:
                    q.put_nowait(e)
                except queue.Full:             # aba parada: ela reconecta e recebe tudo de novo
                    self.clients.remove(q)
                    q.closed = True

    def put(self, m):
        with self.lock:
            old = next((x for x in self.msgs if x["id"] == m["id"]), None)
            old.update(m) if old else self.msgs.append(m)
            self.emit({"msg": dict(old or m)})

    def heard(self, t0, text):
        self.put({"id": f"p{t0}", "who": "pessoa", "name": "", "text": text, "t": time.time()})

    def named(self, t0, name, served):
        with self.lock:
            if any(x["id"] == f"p{t0}" for x in self.msgs):
                self.put({"id": f"p{t0}", "name": name or "Voz desconhecida", "blocked": not served})

    def drop(self, t0):
        with self.lock:
            self.msgs = deque((x for x in self.msgs if x["id"] != f"p{t0}"), maxlen=200)
            self.emit({"drop": f"p{t0}"})

    def _mine(self):
        """O balão atual da assistente: continua o último, se ninguém falou depois."""
        m = self.msgs[-1] if self.msgs else None
        if m and m["who"] == "helena" and time.time() - m["at"] < 20:
            return m
        self.count += 1
        return {"id": f"h{self.count}", "who": "helena", "name": self.name, "lines": [], "did": [], "t": time.time()}

    def spoke(self, text):
        with self.lock:
            m = self._mine()
            if not (m["lines"] and m["lines"][-1] == text):   # retomada depois de um alarme falso
                m = {**m, "lines": [*m["lines"], text]}
            self.put({**m, "cut": False, "at": time.time()})
        self.feel(text)

    def cut(self):
        with self.lock:
            m = next((x for x in reversed(self.msgs) if x["who"] == "helena"), None)
            if m and m["lines"]:
                self.put({"id": m["id"], "cut": True})
                self.emit({"feel": "cut"})

    def did(self, name, args, ok):
        with self.lock:
            m = self._mine()
            self.put({**m, "did": [*m["did"], {"text": describe(name, args), "ok": ok}], "at": time.time()})

    def photo(self, label, jpeg):
        """Foto de uma câmera no balão atual. Fica só na memória; as mais antigas somem."""
        with self.lock:
            pid = secrets.token_urlsafe(12)
            self.photos[pid] = jpeg
            for old in list(self.photos)[:-12]:
                del self.photos[old]
            m = self._mine()
            self.put({**m, "photos": [*m.get("photos", []), {"id": pid, "label": label}], "at": time.time()})
        self.front()

    def camera(self, name, source=None):
        """Abre a câmera ao vivo no balão atual, uma por vez; None fecha. Fecha sozinha depois de LIVE_FOR segundos."""
        with self.lock:
            if self.live:
                self.emit({"live": None})
            self.live = None
            if not name:
                return
            lid = secrets.token_urlsafe(12)
            self.live = (lid, name, time.time() + LIVE_FOR, source)
            m = self._mine()
            self.put({**m, "photos": [*m.get("photos", []), {"id": lid, "label": name, "live": self.live[2]}], "at": time.time()})
        self.front()

    def front(self):
        """Traz a janela para a frente: a pessoa pediu para ver."""
        if not self.a.room and not getattr(self.a.pc, "dry", False):
            try:
                self.a.pc.pc_window("focus", self.name)
            except Exception as e:
                debug("janela:", repr(e))

    def feel(self, text):
        """O tom da frase que ela começou a dizer e, se perguntaram, o tempo lá fora."""
        asked = getattr(self.a, "text", "")
        if f := mood.feeling(text) or ("joke" if mood.is_joke(asked) else None):
            self.emit({"feel": f})
        if w := mood.weather(asked, text):
            self.emit({"weather": w})

    def show(self, kind, icon, text):
        """Cena que não vem de uma ferramenta: acesso (denied, granted, revoked), lembrete (alarm) ou aviso da casa (alert)."""
        self.acts += 1
        self.notice = (text, time.time())
        self.emit({"act": {"id": self.acts, "kind": kind, "icon": icon, "text": text}})

    def _watch(self, target):
        real = target.call

        def call(name, args, *rest, **more):
            ui = self.whose()
            ui.acts += 1
            me = ui.acts
            ui.emit({"act": {"id": me, "text": describe(name, args).removeprefix(DID.get(name.split("__")[-1], name)).strip(" ·"), **action(name, args)}})
            try:
                ok, out = real(name, args, *rest, **more)
            except Exception as e:
                ask = type(e).__name__ == "NeedConfirm"
                ui.emit({"act": {"id": me, "ok": "ask" if ask else False}})
                if not ask:
                    ui.did(name, args, False)
                raise
            ui.emit({"act": {"id": me, "ok": bool(ok)}})
            ui.did(name, args, ok)
            return ok, out
        target.call = call

    # --- estado e volume, até 20 vezes por segundo
    def status(self):
        a = self.a
        s = a.state()
        if s == "falando" and not a.speaker.talking():
            s = "pensando"                     # a frase ainda está sendo gerada
        p, N = a.person, a.naming
        learn = None
        if N and N.get("name") and time.time() < N["until"]:
            goal = N["lines"][min(N["i"], len(N["lines"]) - 1)]
            of = max(COUNT, N["i"] + 1)
            learn = {"name": N["name"], "pct": round(N["i"] / of, 2), "line": goal, "n": N["i"] + 1, "of": of,
                     "read": len(N["got"].split()), "miss": N["miss"] > 0}
        return {"state": s, "hearing": bool(a.active and a.recording[0]), "active": a.active, "muted": a.muted, "mic": getattr(a, "mic_name", ""),
                "game": bool(a.gaming), "person": p, "role": a.role(p) if p else None,
                "asking": bool(a.pending and time.time() < a.pending[1]), "waiting": a.awaiting[0] if a.awaiting else None,
                "calling": a.calling["who"] if getattr(a, "calling", None) else None,
                "learn": learn, "party": bool(p and a.birthday_of(p)), "music": self.music.on}

    def _pulse(self):
        quiet = True
        while True:
            time.sleep(0.05)
            if not self.clients:
                continue
            try:
                s = self.status()
                if s != self.last:
                    self.last = s
                    self.emit({"status": s})
                v = self.a.speaker.level if self.a.speaker.talking() else 0.0
                m = self.mic if self.a.active and not self.a.muted else 0.0
                k = self.music.peak if self.music.on else 0.0
                if max(v, m, k) > 0.01 or not quiet:
                    quiet = max(v, m, k) <= 0.01
                    self.emit({"level": [round(v, 2), round(m, 2), round(k, 2)]})
            except Exception as e:
                debug("tela:", repr(e))

    # --- servidor
    def _handler(ui):
        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def ours(self):
                """Recusa outros sites tentando falar com a assistente pelo navegador."""
                host = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
                origin = self.headers.get("Origin")
                if ui.guest:                   # a porta é a do convidado
                    host = {h} if re.fullmatch(r"127\.0\.0\.1:\d+", h := self.headers.get("Host") or "") else set()
                return self.headers.get("Host") in host and (not origin or origin.removeprefix("http://") in host)

            def reply(self, code, body=b"", kind="text/plain; charset=utf-8"):
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; connect-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
                self.end_headers()
                self.wfile.write(body)

            def camera(self, lid):
                """Repassa a transmissão. A chave do Home Assistant nunca chega ao navegador."""
                L = ui.live
                if not L or L[0] != lid:
                    return self.reply(404)
                self.close_connection = True
                if L[3]:
                    return self.webcam(L)
                begun = False
                try:
                    with ui.a.ha.stream(L[1]) as r:
                        kind = r.headers.get("content-type", "")
                        if r.status_code != 200 or not kind.startswith("multipart/"):
                            return self.reply(502)
                        self.send_response(200)
                        for k, v in (("Content-Type", kind), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("Connection", "close")):
                            self.send_header(k, v)
                        self.end_headers()
                        begun = True
                        for x in r.iter_raw():
                            if ui.live is not L or time.time() > L[2]:
                                break
                            self.wfile.write(x)
                except OSError:
                    pass                       # a tela fechou a câmera
                except Exception as e:
                    debug("câmera:", repr(e))
                    if not begun:
                        self.reply(502)

            def webcam(self, L):
                shots, begun = L[3](max(1, L[2] - time.time()), lambda: ui.live is L), False
                try:
                    for jpeg in shots:
                        if not begun:
                            begun = True
                            self.send_response(200)
                            for k, v in (("Content-Type", "multipart/x-mixed-replace; boundary=helena"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("Connection", "close")):
                                self.send_header(k, v)
                            self.end_headers()
                        self.wfile.write(b"--helena\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpeg) + jpeg + b"\r\n")
                except OSError:
                    pass                       # a tela fechou a câmera
                except Exception as e:
                    log("  [webcam]", str(e)[:200])
                finally:
                    shots.close()
                if not begun:
                    self.reply(502)

            def do_GET(self):
                if not self.ours():
                    return self.reply(403)
                if self.path == "/eventos":
                    return self.events()
                if self.path.startswith("/camera/"):
                    return self.camera(self.path[8:])
                if self.path.startswith("/foto/"):
                    jpeg = ui.photos.get(self.path[6:])
                    return self.reply(200, jpeg, "image/jpeg") if jpeg else self.reply(404)
                name = unquote(self.path.split("?")[0][1:]) or "index.html"
                own = ROOT / "personalizar"            # um .vrm seu; do resto, só o que está em web/
                files = [*(own.glob("*.vrm") if own.is_dir() else ()), *(ROOT / "web").iterdir()]
                f = next((x for x in files if x.name == name and x.suffix in TYPES), None)
                self.reply(200, f.read_bytes(), TYPES[f.suffix]) if f else self.reply(404)

            def do_POST(self):
                # O cabeçalho próprio impede que uma página qualquer envie este pedido.
                if not self.ours() or self.headers.get("X-Helena") != "1":
                    return self.reply(403)
                if self.path != "/microfone":
                    return self.reply(404)
                ui.a.toggle_mic()
                self.reply(204)

            def events(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                q = queue.Queue(600)
                q.closed = False
                with ui.lock:
                    first = {"hello": {"name": ui.name, "motion": bool(C.get("animacoes", True)), "look": CFG.get("personagem", {}), "colors": CFG.get("cores", {}), "msgs": list(ui.msgs), "status": ui.status()}}
                    ui.clients.append(q)
                try:
                    e = first
                    while not q.closed:
                        self.wfile.write(b"data: " + json.dumps(e, ensure_ascii=False).encode() + b"\n\n" if e else b": oi\n\n")
                        self.wfile.flush()
                        try:
                            e = q.get(timeout=10)
                        except queue.Empty:
                            e = None
                except OSError:
                    pass
                finally:
                    with ui.lock:
                        if q in ui.clients:
                            ui.clients.remove(q)
        return H
