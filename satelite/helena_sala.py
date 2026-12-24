#!/usr/bin/env python3
"""Helena em outro cômodo: manda o microfone deste aparelho para o PC e toca a resposta.
Uso: python3 helena_sala.py --sala "Quarto" --codigo CODIGO     (o código sai do ícone da Helena, no PC)
Com --tela, mostra também a página da Helena (computador convidado): http://127.0.0.1:8765, só neste aparelho.
Precisa de numpy e sounddevice. Com livekit, dá para interromper a fala dela mesmo com a caixa alta."""
import argparse, base64, hashlib, json, os, queue, select, socket, ssl, struct, sys, threading, time
from collections import deque
import numpy as np
import sounddevice as sd
try:
    import webcam
except ImportError:                            # só o som foi copiado para cá
    webcam = None

RATE, FRAME = 16000, 1280                      # 80 ms
HEAD = struct.Struct("<cI")
MIC_RATES, OUT_RATES = (RATE, 48000), (24000, 48000)      # a primeira que o aparelho aceitar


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


class Echo:
    """Tira do microfone o que sai na caixa. Sem livekit, só mede a semelhança com o que está tocando."""

    def __init__(self):
        self.lock = threading.Lock()
        self.far, self.w, self.r = np.zeros(8 * RATE, np.int16), 0, 0
        self.ref, self.until = np.zeros(RATE, np.float32), 0.0
        try:
            from livekit import rtc
            self.rtc, self.apm = rtc, rtc.AudioProcessingModule(echo_cancellation=True, high_pass_filter=True)
        except Exception:
            self.apm = None
            print("Sem livekit: para interromper, fale mais alto que a caixa.")

    def played(self, x):
        with self.lock:
            self.w = max(self.w, int(time.perf_counter() * RATE))
            self.far[np.arange(self.w, self.w + len(x)) % len(self.far)] = x
            self.w += len(x)
            self.ref = np.concatenate([self.ref[len(x):], x.astype(np.float32)])
            self.until = time.time() + 0.35

    def likeness(self, mic):
        m, r = np.diff(mic.astype(np.float64)), np.diff(self.ref.astype(np.float64))     # em float32 a soma acumulada perde precisão
        n = len(m) + len(r)
        c = np.fft.irfft(np.fft.rfft(r, n) * np.conj(np.fft.rfft(m, n)), n)[:len(r) - len(m)]
        e = np.concatenate([[0], np.cumsum(r * r)])
        e = np.sqrt(np.maximum(e[len(m):len(r)] - e[:len(r) - len(m)], 1)) * (np.linalg.norm(m) + 1)
        return float(np.max(np.abs(c) / e))

    def clean(self, mic):
        with self.lock:
            start = int(time.perf_counter() * RATE) - len(mic)
            if abs(start - self.r) > RATE // 20:
                self.r = start
            at = np.arange(self.r, self.r + len(mic)) % len(self.far)
            far = self.far[at].copy()
            self.far[at] = 0
            self.r += len(mic)
        out = []
        for i in range(0, len(mic), 160):
            f = lambda x: self.rtc.AudioFrame(bytearray(x[i:i + 160].astype(np.int16).tobytes()), RATE, 1, 160)
            self.apm.process_reverse_stream(f(far))
            m = f(mic)
            self.apm.process_stream(m)
            out.append(np.frombuffer(bytes(m.data), np.int16))
        return np.concatenate(out)


def fit(x, a, b):
    """Muda a taxa de amostragem."""
    if a == b:
        return x
    if a % b == 0:                             # 48 mil -> 16 mil: média, para não criar chiado
        k = a // b
        return x[:len(x) // k * k].reshape(-1, k).mean(1).astype(np.int16)
    n = round(len(x) * b / a)
    return np.interp(np.arange(n) * a / b, np.arange(len(x)), x).astype(np.int16)


def find(name, kind):
    if not name:
        return None
    for i, d in enumerate(sd.query_devices()):
        if name.lower() in d["name"].lower() and d[f"max_{kind}_channels"] > 0:
            return i
    sys.exit(f"Não achei o dispositivo de áudio: {name}")


def pick(kind, dev, rates):
    check = sd.check_input_settings if kind == "input" else sd.check_output_settings
    for r in rates:
        try:
            check(device=dev, channels=1, dtype="int16", samplerate=r)
            return r
        except sd.PortAudioError:
            pass
    return rates[0]


def defaults():
    """Microfone e caixa padrão do Windows agora; o PortAudio só os consulta ao abrir. None: não dá para saber."""
    try:
        import comtypes
        from pycaw.pycaw import AudioUtilities
        comtypes.CoInitialize()
        out = AudioUtilities.GetSpeakers()
        return AudioUtilities.GetMicrophone().GetId(), getattr(out, "id", None) or out.GetId()
    except Exception:
        return None


def follow_parent():
    """Fecha junto com o Helena.exe que nos abriu."""
    pid = os.environ.get("HELENA_PAI", "")
    if os.name != "nt" or not pid.isdigit():
        return
    import ctypes
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    if h := k.OpenProcess(0x100000, False, int(pid)):
        threading.Thread(target=lambda: (k.WaitForSingleObject(ctypes.c_void_p(h), 0xFFFFFFFF), os._exit(0)), daemon=True).start()


class Refused(OSError):
    pass


class Screen:
    """A página da Helena neste computador. Cada pedido do navegador segue por uma conexão cifrada até o PC principal."""
    WAIT = """<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=4><title>Helena</title>
<body style="margin:0;height:100vh;display:grid;place-items:center;background:#1b2140;color:#fff;font:20px 'Segoe UI',sans-serif;text-align:center">
<div><b>Procurando a Helena...</b><p style="color:#aeb6dc">Confira se o computador principal está ligado e na mesma rede.</p></div>"""

    def __init__(self, room, port):
        self.room, self.sock = room, socket.create_server(("127.0.0.1", port))
        self.url = f"http://127.0.0.1:{self.sock.getsockname()[1]}/"
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            c, _ = self.sock.accept()
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    def serve(self, c):
        s = None
        try:
            c.settimeout(90)
            first = c.recv(65536)
            if not first:
                return
            try:
                s = self.room.connect(True)
            except OSError:
                if first.startswith(b"GET / "):          # as outras o navegador tenta de novo sozinho
                    page = self.WAIT.encode()
                    c.sendall(b"HTTP/1.1 503 -\r\nContent-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" % len(page) + page)
                return
            s.sendall(first)
            threading.Thread(target=self.back, args=(s, c), daemon=True).start()
            while data := c.recv(65536):
                s.sendall(data)
        except (OSError, ValueError):
            pass
        finally:
            self.close(s, c)

    def back(self, s, c):
        try:
            while data := s.recv(65536):
                c.sendall(data)
        except (OSError, ValueError):
            pass
        finally:
            self.close(s, c)

    @staticmethod
    def close(s, c):
        for x in (c, s):
            try:
                if x is c:
                    c.shutdown(socket.SHUT_RDWR)
                x and x.close()
            except (OSError, ValueError):
                pass


class Room:
    def __init__(self, a):
        raw = json.loads(base64.urlsafe_b64decode(a.codigo + "=" * (-len(a.codigo) % 4)))
        self.hosts, self.port, self.key, self.print = raw["h"], raw["p"], raw["s"], raw["d"]
        self.name, self.dev = a.sala, (find(a.microfone, "input"), find(a.caixa, "output"))
        self.q, self.echo = queue.Queue(60), Echo()
        self.play, self.lock, self.on = deque(), threading.Lock(), False
        self.eye = bool(webcam and getattr(a, "webcam", True) not in (False, "nao"))
        self.shows, self.lens = set(), threading.Lock()      # pedidos de webcam em andamento
        self.rin, self.rout, self.heard = pick("input", self.dev[0], MIC_RATES), pick("output", self.dev[1], OUT_RATES), 0.0

    # --- som
    def renew(self):
        """Enxerga microfone ou caixa religados."""
        sd._terminate()
        sd._initialize()

    def mic(self, data, *_):
        self.heard = time.time()
        if not self.on:
            return
        x = fit(np.frombuffer(bytes(data), np.int16), self.rin, RATE)
        clean, talk = self.echo.clean(x) if self.echo.apm else None, time.time() < self.echo.until
        msg = struct.pack("<Bf", talk, self.echo.likeness(x) if talk else 0.0) + x.tobytes() + (clean.tobytes() if clean is not None else b"")
        try:
            self.q.put_nowait((b"A", msg))
        except queue.Full:
            pass                               # rede parada: perde este pedaço, não a conexão

    def speaker(self, out, n, *_):
        need, parts = n, []
        with self.lock:
            while need and self.play:
                x = self.play.popleft()
                if len(x) > need:
                    self.play.appendleft(x[need:])
                    x = x[:need]
                parts.append(x)
                need -= len(x)
        x = np.concatenate(parts) if parts else np.zeros(0, np.int16)
        if len(x):
            self.echo.played(fit(x, self.rout, RATE))
        out[:] = np.concatenate([x, np.zeros(need, np.int16)]).tobytes()

    # --- webcam
    def film(self, me, seconds):
        """Atende um pedido do principal. A câmera só fica aberta enquanto ele durar."""
        def put(state, data):
            self.q.put((b"I", struct.pack("<IB", me, state) + data), timeout=5)
        try:
            if not self.eye:
                return put(2, "ela está desligada neste aparelho".encode())
            with self.lens:                    # uma por vez
                for jpeg in webcam.frames(seconds, going=lambda: self.on and me in self.shows):
                    if seconds and self.q.qsize() > 20:
                        continue               # rede lenta: pula imagens, não a voz
                    for i in range(0, len(jpeg), 48000):
                        put(int(i + 48000 >= len(jpeg)), jpeg[i:i + 48000])
        except queue.Full:
            pass
        except Exception as e:
            try:
                put(2, (str(e) if isinstance(e, webcam.NoCamera) else "a imagem falhou").encode())
            except queue.Full:
                pass
        finally:
            self.shows.discard(me)

    def asked(self, d):
        m = json.loads(d)
        me, seconds = int(m["id"]), min(600, float(m["s"]))
        if seconds < 0:
            self.shows.discard(me)
        elif len(self.shows) < 3:
            self.shows.add(me)
            threading.Thread(target=self.film, args=(me, seconds), daemon=True).start()

    # --- rede
    def connect(self, screen=False):
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        tls.check_hostname, tls.verify_mode = False, ssl.CERT_NONE   # o certificado é próprio: conferimos a impressão digital
        last = OSError("nenhum endereço no código")
        for h in self.hosts[:1] if screen else self.hosts[:]:     # a página não espera: tenta um por vez
            try:
                s = socket.create_connection((h, self.port), 2 if screen else 5)
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                s = tls.wrap_socket(s)
                if hashlib.sha256(s.getpeercert(True)).hexdigest() != self.print:
                    s.close()
                    raise OSError("quem respondeu não é a Helena deste código")
                s = Wire(s, 90 if screen else 12)
                hello = json.dumps({"sala": self.name, "senha": self.key, **({"tela": True} if screen else {"webcam": bool(self.eye and webcam.cameras())})}).encode()
                s.sendall(HEAD.pack(b"H", len(hello)) + hello)
                self.hosts.sort(key=lambda x: x != h)      # da próxima vez, começa pelo endereço que respondeu
                return s
            except OSError as e:
                last = e
        if screen:
            self.hosts.append(self.hosts.pop(0))
        raise last

    def read(self, s, n):
        b = bytearray()
        while len(b) < n:
            x = s.recv(n - len(b))
            if not x:
                raise OSError("a Helena fechou a conexão")
            b += x
        return bytes(b)

    def send(self, s):
        try:
            while self.on:
                try:
                    k, d = self.q.get(timeout=1)
                except queue.Empty:
                    continue
                s.sendall(HEAD.pack(k, len(d)) + d)
        except (OSError, ValueError):
            s.close()

    def run(self):
        said = None
        while True:
            s = None
            try:
                self.rin, self.rout = pick("input", self.dev[0], MIC_RATES), pick("output", self.dev[1], OUT_RATES)
                block, using, looked = FRAME * self.rin // RATE, defaults(), time.time()
                s = self.connect()
                with sd.RawInputStream(self.rin, block, dtype="int16", channels=1, device=self.dev[0], callback=self.mic), \
                        sd.RawOutputStream(self.rout, self.rout // 50, dtype="int16", channels=1, device=self.dev[1], callback=self.speaker):
                    self.heard = time.time()
                    while True:
                        k, n = HEAD.unpack(self.read(s, HEAD.size))
                        d = self.read(s, n)
                        if k == b"N":
                            raise Refused("o código não vale mais; pegue outro no computador principal")
                        if k == b"P" and time.time() - self.heard > 8:
                            raise OSError("o microfone parou (foi desligado da USB?)")
                        if k == b"P" and None in self.dev and time.time() - looked > 3:
                            looked, now = time.time(), defaults()
                            if using and now and now != using:
                                raise OSError("o microfone ou a caixa padrão mudou")
                        if not self.on:        # a primeira resposta confirma que o código foi aceito
                            self.on, said = True, None
                            print(f"Conectado. Diga Helena para começar. Cômodo: {self.name}", flush=True)
                            threading.Thread(target=self.send, args=(s,), daemon=True).start()
                        if k == b"V":
                            x = fit(np.frombuffer(d, np.int16, offset=4), struct.unpack_from("<I", d)[0], self.rout)
                            with self.lock:
                                self.play.append(x)
                        elif k == b"W":
                            self.asked(d)
                        elif k == b"X":
                            with self.lock:
                                self.play.clear()
            except (OSError, ValueError, sd.PortAudioError) as e:
                if str(e) != said:
                    said = str(e)
                    print("Microfone ou caixa indisponível; tentando de novo:" if isinstance(e, sd.PortAudioError) else "Sem conexão; tentando de novo:", said, flush=True)
            finally:
                self.on = False
                self.shows.clear()
                if s:
                    s.close()
                with self.lock:
                    self.play.clear()
                while not self.q.empty():
                    self.q.get_nowait()
            time.sleep(3)
            self.renew()


def test(a):
    """Grava 3 segundos e toca de volta."""
    i, o = find(a.microfone, "input"), find(a.caixa, "output")
    r = pick("input", i, (RATE, 48000))
    print("Fale alguma coisa por 3 segundos...", flush=True)
    x = sd.rec(3 * r, samplerate=r, channels=1, dtype="int16", device=i, blocking=True)[:, 0]
    level = int(np.abs(x.astype(int)).max())
    print(f"Volume captado: {level} de 32767" + (" (muito baixo: confira o microfone)" if level < 500 else ". Tocando de volta..."), flush=True)
    w = pick("output", o, (24000, 48000))
    sd.play(fit(x, r, w), w, device=o, blocking=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sala", default=os.environ.get("HELENA_SALA", "Sala"), help="nome do cômodo, igual ao do Home Assistant")
    p.add_argument("--codigo", default=os.environ.get("HELENA_CODIGO"), help="código de conexão")
    p.add_argument("--microfone", default=os.environ.get("HELENA_MICROFONE", ""), help="parte do nome; vazio = padrão")
    p.add_argument("--caixa", default=os.environ.get("HELENA_CAIXA", ""), help="parte do nome; vazio = padrão")
    p.add_argument("--tela", action="store_true", help="mostra também a página da Helena neste computador")
    p.add_argument("--convite", help="arquivo com {\"codigo\", \"sala\"}, no lugar de --sala e --codigo")
    p.add_argument("--sem-webcam", dest="webcam", action="store_false", default=os.environ.get("HELENA_WEBCAM", "sim") != "nao", help="nunca mostra a webcam deste aparelho")
    p.add_argument("--porta", type=int, default=8765, help="porta da página; 0 escolhe uma livre")
    p.add_argument("--testar", action="store_true", help="grava e toca de volta")
    p.add_argument("--listar", action="store_true", help="mostra os dispositivos de áudio")
    a = p.parse_args()
    if a.convite:
        with open(a.convite, encoding="utf-8-sig") as f:
            a.__dict__.update({k: v for k, v in json.load(f).items() if k in ("codigo", "sala", "webcam")})
    if a.listar:
        print(sd.query_devices())
    elif a.testar:
        try:
            test(a)
        except sd.PortAudioError as e:
            sys.exit(f"Não consegui usar o microfone ou a caixa de som: {e}")
    elif not a.codigo:
        sys.exit("Falta o --codigo (ícone da Helena no PC > Conectar outro cômodo).")
    else:
        room = Room(a)
        if a.tela:
            follow_parent()
            try:
                page = Screen(room, a.porta)
            except OSError:
                page = Screen(room, 0)         # outro programa já usa a porta
            print("TELA", page.url, flush=True)
        room.run()
