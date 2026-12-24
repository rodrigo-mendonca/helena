"""Outros aparelhos na rede local (satelite/helena_sala.py) mandam o microfone, tocam a voz e podem mostrar a tela.
Cada um tem a própria conversa, mas casa, PC, LLM e pessoas são os mesmos.

Segurança: TLS com certificado próprio, que o aparelho confere pela impressão digital, mais uma senha aleatória.
As duas vão no código de conexão (dados/rede.json). Só aceita a rede local.
Mensagens: 1 letra + tamanho (uint32) + dados. Do aparelho: A (som). Para o aparelho: V (voz), X (cale-se), P (vivo), N (código recusado).
Webcam (webcam.py): W pede ao aparelho uma foto ou um vídeo; I traz a imagem em pedaços.
Computador convidado: cada pedido da página dele chega em uma conexão própria, que se apresenta com "tela" e depois fala HTTP."""
import base64, copy, hashlib, hmac, ipaddress, json, os, queue, re, secrets, select, socket, ssl, struct, subprocess, threading, time
import numpy as np
from .interfone import seen
from .audio import FRAME, RATE, Echo, HighPass, Speaker, alike
from .webcam import Remote
from .common import CFG, NOME, ROOT, log, norm, save_json

C = CFG.get("rede", {})
PORT = C.get("porta", 8766)
KEYS, CERT = ROOT / "dados/rede.json", ROOT / "dados/rede.pem"
AHEAD = 0.2                                    # segundos de voz enviados adiantado
HEAD = struct.Struct("<cI")
MAX = 1 << 16


def lan_ip():
    """O endereço deste PC na rede da casa: o que ele usa para falar com o Home Assistant."""
    host = re.sub(r"^\w+://|[:/].*$", "", CFG["ha"]["url"]) or "192.0.2.1"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((host, 9))                   # UDP: não envia nada, só escolhe a rota
        return s.getsockname()[0]


def keys():
    """Senha e certificado; criados na primeira vez. Apagar dados/rede.* desconecta todos os aparelhos."""
    if not KEYS.exists() or not CERT.exists():
        from datetime import datetime, timedelta, timezone
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization as z
        from cryptography.hazmat.primitives.asymmetric import ec
        key, name = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "helena")])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
                .not_valid_after(now + timedelta(days=7300)).sign(key, hashes.SHA256()))
        CERT.parent.mkdir(exist_ok=True)
        CERT.write_bytes(key.private_bytes(z.Encoding.PEM, z.PrivateFormat.PKCS8, z.NoEncryption()) + cert.public_bytes(z.Encoding.PEM))
        save_json(KEYS, {"senha": secrets.token_urlsafe(24), "digital": hashlib.sha256(cert.public_bytes(z.Encoding.DER)).hexdigest()})
    return json.loads(KEYS.read_text(encoding="utf-8"))


def code():
    k = keys()
    raw = json.dumps({"h": [lan_ip(), socket.gethostname() + ".local"], "p": PORT, "s": k["senha"], "d": k["digital"]})
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def compose():
    """O satelite/compose.yaml já com o código e uma senha para a página, pronto para importar no servidor."""
    t = (ROOT / "satelite/compose.yaml").read_text(encoding="utf-8")
    password = hashlib.sha256(("pagina " + keys()["senha"]).encode()).hexdigest()[:10]
    for k, v in (("HELENA_CODIGO", code()), ("HELENA_SENHA", password)):
        t = t.replace(f'{k}: ""', f'{k}: "{v}"')
    f = ROOT / "dados/servidor.yaml"
    f.write_text(t, encoding="utf-8")
    return f, password


class Wire:
    """Conexão cifrada usada por duas threads, uma lê e a outra escreve. O OpenSSL não permite as duas ao mesmo tempo."""

    def __init__(self, sock, wait):
        self.sock, self.wait, self.lock = sock, wait, threading.Lock()
        sock.setblocking(False)

    def _do(self, f):
        while True:
            with self.lock:
                try:
                    return f()
                except ssl.SSLWantReadError:
                    r, w = [self.sock], []
                except ssl.SSLWantWriteError:
                    r, w = [], [self.sock]
            if not any(select.select(r, w, [], self.wait)):
                raise OSError("a rede parou de responder")

    def recv(self, n):
        return self._do(lambda: self.sock.recv(n))

    def sendall(self, data):
        view = memoryview(data)
        while view:
            view = view[self._do(lambda: self.sock.send(view)):]

    def close(self):
        self.sock.close()


def hello_of(s):
    """A apresentação do aparelho, antes de saber se é som ou tela."""
    def exact(n):
        b = b""
        while len(b) < n:
            x = s.recv(n - len(b))
            if not x:
                raise ConnectionError("fechou")
            b += x
        return b
    kind, n = HEAD.unpack(exact(HEAD.size))
    if n > 4096:
        raise ConnectionError("apresentação grande demais")
    return kind, exact(n)


class Link:
    """Uma conexão. Quem escreve é uma thread só, para uma rede lenta não travar a voz."""

    def __init__(self, sock):
        self.sock, self.q, self.alive = sock, queue.Queue(400), True
        threading.Thread(target=self._send, daemon=True).start()

    def put(self, kind, data=b""):
        try:
            self.q.put_nowait(HEAD.pack(kind, len(data)) + data)
        except queue.Full:
            self.close()

    def _send(self):
        while self.alive:
            try:
                self.sock.sendall(self.q.get(timeout=4))
            except queue.Empty:
                self.put(b"P")
            except (OSError, ValueError):
                self.close()

    def read(self):
        def exact(n):
            b = bytearray()
            while len(b) < n:
                x = self.sock.recv(n - len(b))
                if not x:
                    raise ConnectionError("fechou")
                b += x
            return bytes(b)
        kind, n = HEAD.unpack(exact(HEAD.size))
        if n > MAX:
            raise ConnectionError("mensagem grande demais")
        return kind, exact(n)

    def close(self):
        self.alive = False
        try:
            self.sock.close()
        except OSError:
            pass


class Out:
    """Faz o papel da caixa de som: manda a voz no ritmo em que ela toca, para o corte ser imediato."""

    def __init__(self, room, rate):
        self.link, self.rate, self.end = room.link, rate, time.time()

    def write(self, b):
        if not self.link or not self.link.alive:
            return
        self.link.put(b"V", struct.pack("<I", self.rate) + bytes(b))
        self.end = max(self.end, time.time()) + len(b) / 2 / self.rate
        time.sleep(max(0, self.end - time.time() - AHEAD))

    def abort(self):
        if self.link:
            self.link.put(b"X")

    def stop(self):
        time.sleep(max(0, self.end - time.time()))

    def close(self):
        pass


class RoomSpeaker(Speaker):
    def __init__(self, room, main):
        self.room, self.base = room, main
        super().__init__(mute=True, engine=main.engine)
        self.mute, self.line, self.tail = False, main.line, 0.7

    engine = property(lambda s: s.base.engine, lambda s, v: setattr(s.base, "engine", v))   # modo jogo troca a voz de todos

    def open_out(self, rate):
        return Out(self.room, rate)

    def say(self, text):
        if self.room.online():
            super().say(text)


def make_room(main, name):
    class Room(type(main)):
        def __init__(self):
            self.main, self.room, self.rooms, self.link, self.cam = main, name, {}, None, None
            for k in ("ha", "pc", "people", "extras"):
                setattr(self, k, getattr(main, k))
            self.fast, self.llm = copy.copy(main.fast), copy.copy(main.llm)
            self.fast.area = next((v for k, v in main.fast.areas.items() if k == norm(name)), main.fast.area)
            self.llm.hist, self.llm.context = [], self.context
            self.speaker = RoomSpeaker(self, main.speaker)
            self.fresh()
            threading.Thread(target=self.voice_loop, daemon=True).start()

        gaming = property(lambda s: main.gaming, lambda s, v: None)

        def online(self):
            return bool(self.link and self.link.alive)

        def game_mode(self, on, how="manual"):
            main.game_mode(on, how)

        def announce(self, *a, **k):
            main.announce(*a, **k)

        def handle(self, *a, **k):
            self.llm.keep = main.llm.keep
            return super().handle(*a, **k)

        def attach(self, link):
            self.cuts = HighPass(), HighPass()
            self.echo, self.far = Echo(), np.zeros(12 * FRAME)
            old, self.link = self.link, link
            if old:
                old.close()

        def detach(self, link):
            if self.link is link:
                self.link = None
                self.speaker.stop()
                self.speaker.set_hold(False)
                self.active = False
                self.pending = self.calling = self.guest = self.relay = None
                self.reset_identity()

        def sound_in(self, data, kind=b"A"):
            """A: som e, se o aparelho já tirou o eco, o som limpo. R: som e o que tocou no mesmo instante; o eco sai aqui."""
            talk, like = struct.unpack_from("<Bf", data)
            x = np.frombuffer(data, np.int16, offset=5) if (len(data) - 5) % 2 == 0 else np.zeros(0, np.int16)
            if self.muted or len(x) not in (FRAME, 2 * FRAME):
                return
            if kind == b"R":
                far = x[FRAME:]
                x = np.concatenate([x[:FRAME], self.echo.pair(x[:FRAME], far)])
                self.far = np.concatenate([self.far[FRAME:], far])
                like = -1.0                    # vale só o som limpo
            x = np.concatenate([cut(x[i * FRAME:(i + 1) * FRAME]) for i, cut in enumerate(self.cuts[:len(x) // FRAME])])
            if kind == b"R" and talk and np.abs(x[FRAME:]).max() > 50 and alike(x[FRAME:], self.far) >= 0.5:
                x[FRAME:] = 0                  # no começo de uma frase o atraso da caixa muda, e por ~0,3 s sobra a voz dela
            if self.relay and not talk:
                self.loudest = max(self.loudest, float(np.sqrt(np.mean(x[:FRAME].astype(np.float32) ** 2))))
            if self.ui:
                self.ui.mic = min(1.0, float(np.sqrt(np.mean((x[FRAME:] if talk and len(x) > FRAME else x[:FRAME]).astype(np.float32) ** 2))) / 3000)
            if self.mic_in.qsize() < 100:
                self.mic_in.put((x[:FRAME], x[FRAME:] if len(x) > FRAME else None, bool(talk), like))
    return Room()


class Server:
    def __init__(self, agent, host="0.0.0.0", port=PORT):
        self.a, self.key, self.bad = agent, keys(), {}
        ip = lan_ip()
        self.nets = [ipaddress.ip_network(n, strict=False) for n in C.get("redes") or [ip + "/24"]]
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.minimum_version = ssl.TLSVersion.TLSv1_2
        self.tls.load_cert_chain(CERT)
        self.lock = threading.Lock()
        self.sock = socket.create_server((host, port))
        threading.Thread(target=self._accept, daemon=True).start()
        log(f"Outros cômodos: porta {port}, redes {', '.join(map(str, self.nets))}")

    def _accept(self):
        while True:
            try:
                s, (ip, _) = self.sock.accept()
            except OSError:
                return
            n, t = self.bad.get(ip, (0, 0))
            if not any(ipaddress.ip_address(ip) in x for x in self.nets) or n >= 5 and time.time() - t < 60:
                s.close()                      # fora da rede da casa, ou errou a senha várias vezes
                continue
            threading.Thread(target=self._serve, args=(s, ip), daemon=True).start()

    def _serve(self, s, ip):
        link = room = None
        try:
            s.settimeout(10)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            s = self.tls.wrap_socket(s, server_side=True)
            kind, data = hello_of(s)
            hello = json.loads(data) if kind == b"H" else {}
            if not hmac.compare_digest(str(hello.get("senha", "")).encode(), self.key["senha"].encode()):
                self.bad[ip] = (self.bad.get(ip, (0, 0))[0] + 1, time.time())
                log(f"[aparelho recusado: {ip}, código errado]")
                s.sendall(HEAD.pack(b"N", 0))
                return
            self.bad.pop(ip, None)
            name = re.sub(r"[^\w \-]", "", str(hello.get("sala", ""))).strip()[:30] or "Sala"
            if hello.get("tela"):
                return self._page(s, ip, name)
            with self.lock:
                room = self._room(name)
                if not room:
                    return
                link = Link(Wire(s, 10))
                room.cam = Remote(link, hello.get("webcam") is True)
                room.attach(link)
            link.put(b"P", b"R")               # R: sabe tirar o eco daqui, se o aparelho mandar o que tocou
            seen(name)
            log(f"[{name} conectado: {ip}; pedidos sem cômodo valem para {room.fast.area}]")
            while link.alive:
                kind, data = link.read()
                if kind in (b"A", b"R") and len(data) > 5 and room.link is link:
                    room.sound_in(data, kind)
                elif kind == b"I" and room.link is link:
                    room.cam.feed(data)
        except (OSError, ValueError, struct.error, AttributeError) as e:   # ValueError: fechou enquanto lia
            if room:
                log(f"[{room.room} desconectado: {str(e)[:80] or type(e).__name__}]")
        finally:
            if room:
                room.detach(link)
            link.close() if link else s.close()

    def _room(self, name):
        if name not in self.a.rooms:
            if len(self.a.rooms) >= 12:
                return None
            room = make_room(self.a, name)
            end = time.time() + 5
            while not hasattr(room, "mic_in") and time.time() < end:
                time.sleep(0.02)
            self.a.rooms[name] = room
        return self.a.rooms[name]

    def _page(self, s, ip, name):
        """Um pedido da tela de um computador convidado: a mesma página, com a conversa só dele."""
        from .ui import UI
        with self.lock:
            room = self._room(name)
            if room and not room.ui:
                room.ui = UI(room, NOME, guest=True)
        if room:
            s.settimeout(75)                   # conexão ociosa do navegador
            try:
                room.ui.handler(s, (ip, 0), None)
            except OSError:
                pass                           # a página fechou

    def guide(self):
        """Abre as instruções com o comando já pronto para o aparelho."""
        f = ROOT / "dados/conectar.txt"
        user = "pi@raspberrypi.local"
        server, password = compose()
        f.write_text(f"""CONECTAR OUTRO APARELHO

O código é uma senha: não o envie a ninguém de fora da casa. Ele vale só na rede desta casa.

{code()}

------------------------------------------------------------
OUTRO COMPUTADOR COM WINDOWS (mostra a {NOME}, com microfone e som)

1. Leve o Helena.exe para o outro computador, por pendrive ou baixando de novo, e abra.
2. Escolha "Convidado", cole o código acima e diga em que cômodo ele fica (o nome usado no Home Assistant).

Este computador faz todo o trabalho e precisa estar ligado.

------------------------------------------------------------
ECHO SHOW DESBLOQUEADO, TABLET OU CELULAR ANDROID 8 OU MAIS NOVO (mostra a {NOME}, com microfone e som)

1. Instale o Helena.apk no aparelho e abra.
2. Cole o código acima e diga em que cômodo ele fica.

------------------------------------------------------------
SERVIDOR COM ZIMAOS, CASAOS OU DOCKER (microfone e caixa USB ligados nele)

1. No ZimaOS: + > Install a customized app > Import > Docker Compose. Cole o conteúdo deste arquivo, que já tem o código:
   {server}
2. Troque HELENA_SALA pelo nome do cômodo e instale.
3. Para ver a {NOME}, abra o aplicativo no ZimaOS. Senha da página: {password}

------------------------------------------------------------
RASPBERRY PI OU OUTRO LINUX (com --tela, mostra a {NOME}; sem --tela, só microfone e som)

1. No PC, copie os arquivos para o Raspberry (troque {user} pelo seu usuário e endereço):

scp "{ROOT / 'satelite'}\\*" {user}:

2. No Raspberry, com o microfone e a caixa ligados (troque "Quarto" pelo nome do cômodo, igual ao do Home Assistant):

bash instalar.sh "Quarto" {code()} --tela

Ele instala, testa o som e passa a ligar sozinho. Depois é só dizer "{NOME}" perto dele.

Para trocar o código, feche a assistente, apague
dados\\rede.json e dados\\rede.pem, abra de novo e repita o passo 2 em cada aparelho.
""", encoding="utf-8")
        subprocess.Popen(["notepad.exe", str(f)])
