import asyncio, json, queue, re, struct, subprocess, sys, threading, time
from collections import deque
import numpy as np
import sounddevice as sd
from rapidfuzz import fuzz
from .common import CFG, ROOT, debug, norm
from .fila import Line
from .escuta import transcribe, warm_stt

RATE, FRAME = 16000, 1280  # 80 ms


def alike(mic, ref):
    """0 a 1: quanto o microfone se parece com o que acabou de tocar."""
    m, r = np.diff(mic.astype(np.float64)), np.diff(ref.astype(np.float64))     # em float32 a soma acumulada perde precisão
    n = len(m) + len(r)
    c = np.fft.irfft(np.fft.rfft(r, n) * np.conj(np.fft.rfft(m, n)), n)[:len(r) - len(m)]
    e = np.concatenate([[0], np.cumsum(r * r)])
    e = np.sqrt(np.maximum(e[len(m):len(r)] - e[:len(r) - len(m)], 1)) * (np.linalg.norm(m) + 1)
    return float(np.max(np.abs(c) / e))


class Ear:
    """Separa a pessoa do eco da própria assistente. Combina dois sinais, porque cada um falha onde o outro acerta:
    o som bruto pouco parecido com o que está tocando, ou voz que sobrevive ao cancelador de eco."""

    def __init__(self, speaker, echo):
        self.speaker, self.echo = speaker, echo
        self.raw, self.clean = Vad(), Vad()

    def reset(self):
        self.raw.reset()
        self.clean.reset()

    def capture(self, raw):
        """No instante da captura, enquanto a referência do que tocou está alinhada."""
        clean = self.echo.clean(raw) if self.echo else None
        talking = self.speaker.talking()
        return raw, clean, talking, self.speaker.likeness(raw) if talking else 0.0

    def speech(self, item):
        """(áudio a usar, é a pessoa falando?)"""
        raw, clean, talking, like = item
        size = lambda x: float(np.sqrt(np.mean(x.astype(np.float32) ** 2)))
        if not talking:
            return raw, self.raw.speech(raw)
        if like < 0:
            # O eco saiu aqui, alinhado com o que tocou: o que sobra é a pessoa. Medido num celular: o som bruto fazia
            # ela se interromper sozinha; só o limpo, não, e uma voz por cima ainda corta em 0,4 s.
            self.raw.speech(raw)
            return clean, self.clean.speech(clean) and size(clean) > max(60, 0.15 * size(raw))
        direct = self.raw.speech(raw) and like < 0.45 and size(raw) > 60
        if clean is None:
            return raw, direct
        left = self.clean.speech(clean) and size(clean) > max(60, 0.3 * size(raw))
        return raw if direct else clean, direct or left


def device(name, kind):
    if not name:
        return None
    for i, d in enumerate(sd.query_devices()):
        if name.lower() in d["name"].lower() and d[f"max_{kind}_channels"] > 0:
            return i
    raise SystemExit(f"Dispositivo de áudio não encontrado: {name}")


def default_mic():
    """(identidade, nome) do microfone padrão do Windows agora. O PortAudio só o consulta ao iniciar, por isso perguntamos ao Windows."""
    try:
        import comtypes
        from pycaw.pycaw import AudioUtilities
        comtypes.CoInitialize()
        d = AudioUtilities.GetMicrophone()
        return d.GetId(), AudioUtilities.CreateDevice(d).FriendlyName
    except Exception:
        return None, ""


class Vad:
    """Silero VAD: diz se há voz em cada quadro de 80 ms."""

    def __init__(self):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = o.inter_op_num_threads = 1
        self.net = ort.InferenceSession(str(ROOT / "models/vad/silero_vad.onnx"), o, providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self):
        self.state, self.ctx = np.zeros((2, 1, 128), np.float32), np.zeros(64, np.float32)
        self.buf = np.zeros(0, np.float32)

    def speech(self, frame):
        self.buf, best = np.concatenate([self.buf, frame.astype(np.float32) / 32768]), 0.0
        while len(self.buf) >= 512:
            x = np.concatenate([self.ctx, self.buf[:512]])[None]
            self.ctx, self.buf = self.buf[448:512], self.buf[512:]
            p, self.state = self.net.run(None, {"input": x, "state": self.state, "sr": np.array(RATE, np.int64)})
            best = max(best, float(p[0][0]))
        return best >= 0.5


class Echo:
    """Cancelamento de eco (WebRTC): remove do microfone o que sai na caixa de som."""

    def __init__(self):
        from livekit import rtc
        self.rtc, self.lock = rtc, threading.Lock()
        self.apm = rtc.AudioProcessingModule(echo_cancellation=True, high_pass_filter=True)
        # Fita circular de 8 s, indexada pelo relógio: o atraso caixa -> microfone fica constante entre falas.
        self.far, self.w, self.r = np.zeros(8 * RATE, np.int16), 0, 0

    def played(self, x):
        with self.lock:
            self.w = max(self.w, int(time.perf_counter() * RATE))
            self.far[np.arange(self.w, self.w + len(x)) % len(self.far)] = x
            self.w += len(x)

    def clear(self):
        with self.lock:
            now = int(time.perf_counter() * RATE)
            if self.w > now:
                self.far[np.arange(now, self.w) % len(self.far)] = 0
            self.w = now

    def clean(self, mic):
        with self.lock:
            start = int(time.perf_counter() * RATE) - len(mic)
            if abs(start - self.r) > RATE // 20:   # contínuo; só realinha se desviar mais de 50 ms
                self.r = start
            at = np.arange(self.r, self.r + len(mic)) % len(self.far)
            far = self.far[at].copy()
            self.far[at] = 0
            self.r += len(mic)
        return self.pair(mic, far)

    def pair(self, mic, far):
        """Tira do microfone o que tocou no mesmo instante."""
        out = []
        for i in range(0, len(mic), 160):
            f = lambda x: self.rtc.AudioFrame(bytearray(x[i:i + 160].astype(np.int16).tobytes()), RATE, 1, 160)
            self.apm.process_reverse_stream(f(far))
            m = f(mic)
            self.apm.process_stream(m)
            out.append(np.frombuffer(bytes(m.data), np.int16))
        return np.concatenate(out)


class HighPass:
    """Tira o zumbido abaixo de ~100 Hz: em algumas caixas USB ele é mais forte que a voz e engana o detector."""

    def __init__(self, cut=120, taps=401):
        n = np.arange(taps) - taps // 2
        low = np.sinc(2 * cut / RATE * n) * np.hamming(taps)
        self.h = -low / low.sum()
        self.h[taps // 2] += 1
        self.old = np.zeros(taps - 1)

    def __call__(self, x):
        y = np.concatenate([self.old, x])
        self.old = y[-len(self.old):]
        return np.clip(np.convolve(y, self.h, "valid"), -32768, 32767).astype(np.int16)


class PiperVoice22k:
    def __init__(self):
        from piper import PiperVoice
        self.voice = PiperVoice.load(str(ROOT / CFG["voz"]["piper"]))
        self.rate = self.voice.config.sample_rate

    def stream(self, text):
        for c in self.voice.synthesize(text):
            yield c.audio_int16_bytes


class QwenVoice:
    """Conversa com o processo da voz Qwen3-TTS (qwen_voice.py)."""
    REF = ("Oi! Tudo bem? Eu já deixei a luz da sala acesa e coloquei o ar em vinte e dois graus. "
           "Se precisar de mais alguma coisa, é só me chamar.")   # o que é dito em voices/X.wav, quando não há um X.txt
    rate, module, whole = 24000, "qwen_voice", False   # whole: só entrega a frase pronta

    def model(self, V):
        return [V["qwen"]], []

    def __init__(self):
        V = CFG["voz"]
        said = ROOT / "voices" / (V["voz"] + ".txt")
        said = said.read_text(encoding="utf-8").strip() if said.exists() else self.REF
        self.log = open(ROOT / "voz.log", "wb")
        self.p = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-m", "agent." + self.module, *self.model(V)[0],
             str(ROOT / "voices" / (V["voz"] + ".wav")), said, *self.model(V)[1]],
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log,
            creationflags=subprocess.CREATE_NO_WINDOW)
        self.q, self.n = queue.Queue(), 0
        threading.Thread(target=self._pump, daemon=True).start()
        try:
            self._next(600)                    # a primeira vez baixa o modelo
        except Exception:
            self.close()
            raise

    def _pump(self):
        f = self.p.stdout
        while len(h := f.read(8)) == 8:
            i, n = struct.unpack("<ii", h)
            self.q.put((i, n, f.read(n) if n > 0 else b""))
        self.q.put(None)

    def _next(self, timeout):
        try:
            item = self.q.get(timeout=timeout)
        except queue.Empty:
            raise RuntimeError("a voz não respondeu") from None
        if item is None:
            raise RuntimeError("o processo da voz fechou; veja voz.log")
        return item

    def _send(self, m):
        self.p.stdin.write(json.dumps(m).encode() + b"\n")
        self.p.stdin.flush()

    def stream(self, text):
        self.n, done = self.n + 1, False
        me = self.n
        self._send({"id": me, "text": text})
        try:
            while True:
                i, n, pcm = self._next(15)
                if i != me:
                    continue                   # sobra de uma fala cortada
                if n <= 0:
                    done = True
                    if n < 0:
                        raise RuntimeError("falha ao gerar a voz; veja voz.log")
                    return
                yield pcm
        finally:
            if not done and self.p.poll() is None:
                self._send({"stop": me})

    def close(self):
        self.p.kill()
        self.p.wait()
        self.log.close()


class OmniVoice(QwenVoice):
    """O mesmo, com o OmniVoice (omni_voice.py)."""
    module, whole = "omni_voice", True

    def model(self, V):
        return [V.get("omni", "k2-fsa/OmniVoice")], [str(V.get("passos", 32)), str(V.get("ritmo", 1.0))]


def make_voice():
    kind = {"qwen": QwenVoice, "omni": OmniVoice}.get(CFG["voz"]["motor"])
    if kind:
        try:
            return kind()
        except Exception as e:
            print("Voz natural indisponível, usando a reserva:", repr(e)[:300], flush=True)
    return PiperVoice22k()


class VoiceDown(Exception):
    """O motor de voz falhou: (motor, erro)."""


class Take:
    """Uma frase sendo gerada. A placa gera uma por vez para a casa toda; tocar não ocupa a fila."""

    def __init__(self, speaker, text, now):
        self.text, self.now, self.dead, self.rate, self.q = text, now, False, 0, queue.Queue()     # now: alguém espera por ela agora
        threading.Thread(target=self._make, args=(speaker,), daemon=True).start()

    def _make(self, speaker):
        with speaker.line.turn(lambda: self.dead, lambda: 0 if self.now else 1) as mine:
            if mine:
                engine = speaker.engine
                self.rate = engine.rate
                try:
                    parts = engine.stream(self.text)
                    for pcm in parts:
                        if self.dead:
                            break
                        self.q.put(pcm)
                    parts.close()
                except Exception as e:
                    self.q.put(VoiceDown(engine, e))
        self.q.put(None)

    def __iter__(self):
        """Os pedaços de som, na ordem. Um vazio quer dizer "ainda não": dá para desistir no meio da espera."""
        self.now = True
        while True:
            try:
                x = self.q.get(timeout=0.05)
            except queue.Empty:
                yield b""
                continue
            if isinstance(x, Exception):
                raise x
            if x is None:
                return
            yield x


WAIT_SOUND = 1.6         # segundos de silêncio até o som de espera; uma resposta comum começa antes


def waiting_sound(rate=24000):
    """Duas notas baixinhas, como gotas: "estou trabalhando nisso"."""
    t = np.arange(int(rate * 0.5)) / rate
    x = np.zeros(len(t))
    for start, freq in ((0, 587.3), (0.16, 880.0)):
        u = np.maximum(t - start, 0)
        x += np.sin(2 * np.pi * freq * u) * np.minimum(u / 0.012, 1) * np.exp(-u * 13)
    return (x * 0.075 * 32767 * np.minimum((t[-1] - t) / 0.03, 1)).astype(np.int16).tobytes()


class Speaker:
    """Fala frase a frase. cut() cala na hora; resume() retoma se foi alarme falso;
    hold segura o início de novas frases enquanto a pessoa fala."""

    def __init__(self, mute=False, engine=None):
        self.engine = engine or make_voice()
        self.line, self.tail = Line(), 0.35    # line: a fila da voz, a mesma para todos os aparelhos
        self.early = None                      # a próxima frase, já sendo gerada enquanto a atual toca
        self.mute, self.echo = mute, None      # echo: preenchido pelo laço de voz
        self.duck_until = 0.0                  # fala baixinho enquanto confere se alguém começou a falar
        self.fell, self.falls = 0.0, 0         # quedas da voz natural
        self.cv, self.todo, self.now, self.saved = threading.Condition(), deque(), None, []
        self.gen, self.on_first, self.hold = 0, None, False
        self.on_sentence = self.on_cut = None  # avisos para a tela
        self.level = 0.0                      # volume do que está tocando, de 0 a 1
        self.until = 0.0                      # até quando a caixa de som pode estar soando
        self.recent = deque(maxlen=8)         # últimas frases ditas, para reconhecer eco
        self.ref = np.zeros(RATE, np.float32)  # último 1 s tocado, a 16 kHz
        self.dev = None if mute else device(CFG["audio"]["saida"], "output")
        for _ in self.engine.stream("Pronto.") if engine is None else ():
            pass
        self.working, self.sounding, self.ticking = False, False, False   # atendendo um pedido; voz saindo; som de espera aberto
        self.since = time.time()              # desde quando a pessoa espera em silêncio
        threading.Thread(target=self._loop, daemon=True).start()
        if CFG["voz"].get("som_de_espera", True):
            threading.Thread(target=self._wait_loop, daemon=True).start()

    def work(self, on):
        """Um pedido começou ou acabou de ser atendido."""
        with self.cv:
            self.working, self.since = on, time.time() if on else self.since
            self.cv.notify_all()

    def silent(self):
        """A pessoa está esperando e nada toca: o pedido ainda roda ou a voz ainda está sendo gerada."""
        return (self.working or self.now or self.todo) and not (self.sounding or self.hold or self.mute)

    def _wait_loop(self):
        sound, rate, step = waiting_sound(), 24000, 24000 // 50 * 2
        while True:
            with self.cv:
                self.cv.wait_for(lambda: self.silent())
                left = self.since + WAIT_SOUND - time.time()
                if left > 0:
                    self.cv.wait(left)
                    continue
                gen, out = self.gen, None
                self.ticking = True            # com o som aberto, ninguém reinicia o PortAudio
            try:
                out = self.open_out(rate)
                while self.silent() and gen == self.gen:
                    for i in range(0, len(sound), step):
                        if not self.silent() or gen != self.gen:
                            break
                        x = np.frombuffer(sound[i:i + step], np.int16).astype(np.float32)
                        self.heard(x, rate)
                        out.write(sound[i:i + step])
                    with self.cv:
                        self.cv.wait_for(lambda: not self.silent() or gen != self.gen, 1.3)
            except Exception as e:             # sem caixa de som: a espera fica muda, mas o pedido segue
                debug("som de espera:", repr(e))
                time.sleep(2)
            finally:
                if out is not None:
                    try:
                        out.stop()
                        out.close()
                    except Exception:
                        pass
                with self.cv:
                    self.ticking, self.since = False, time.time()

    def heard(self, x, rate):
        """Anota o que está tocando, para o microfone não confundir com uma pessoa."""
        k = max(1, round(len(x) * RATE / rate))
        y = np.interp(np.linspace(0, len(x) - 1, k), np.arange(len(x)), x)
        self.ref = np.concatenate([self.ref[k:], y]).astype(np.float32)
        self.until = time.time() + self.tail
        if self.echo:
            self.echo.played(y)

    def light(self, on):
        """Modo jogo: troca para a voz leve e devolve a memória da GPU."""
        self.stop()
        self.wait()
        with self.line.turn():                 # espera a frase que outro aparelho estiver gerando
            if hasattr(self.engine, "close"):
                self.engine.close()
            self.engine = PiperVoice22k() if on else make_voice()
            self.fell = 0.0

    def revive(self):
        """Depois de uma queda, tenta trazer a voz natural de volta (chamado por uma tarefa de fundo)."""
        if self.fell and self.falls <= 3 and time.time() - self.fell > 20 and not self.talking():
            self.fell = 0.0
            new = make_voice()
            if isinstance(new, QwenVoice):
                with self.line.turn():
                    self.engine = new
                print("[voz natural de volta]", flush=True)

    def fall_back(self, engine):
        """Nunca fica muda: passa a casa toda para a voz reserva."""
        main = getattr(self, "base", self)
        with self.line.turn():
            if self.engine is engine:          # outro aparelho pode já ter trocado
                engine.close()
                self.engine = PiperVoice22k()
                main.fell, main.falls = time.time(), main.falls + 1

    def say(self, text):
        # A voz é gerada frase a frase: num texto longo, a primeira já toca enquanto as outras são feitas.
        parts = re.split(r"(?<=[.!?…])\s+(?=[A-ZÀ-Ú])", text) if len(text) > 90 else [text]
        with self.cv:
            if not (self.working or self.now or self.todo):
                self.since = time.time()
            self.todo.extend(parts)
            self.cv.notify_all()

    def cut(self):
        with self.cv:
            left = ([self.now] if self.now else []) + list(self.todo)
            if left:
                self.saved = left
            self.todo.clear()
            self.gen += 1

    def stop(self):
        self.cut()
        self.saved = []

    def resume(self):
        with self.cv:
            self.todo.extendleft(reversed(self.saved))
            self.saved = []
            self.cv.notify_all()

    def set_hold(self, on):
        with self.cv:
            self.hold = on
            self.cv.notify_all()

    def wait(self):
        with self.cv:
            self.cv.wait_for(lambda: not self.todo and self.now is None)

    def talking(self):
        return time.time() < self.until

    def duck(self):
        self.duck_until = time.time() + 0.6

    def likeness(self, mic):
        return alike(mic, self.ref)

    def said(self, text):
        n = norm(text)
        return len(n) >= 6 and any(fuzz.partial_ratio(n, norm(t)) >= 85 for t in self.recent if len(norm(t)) >= len(n))

    def _loop(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda: self.todo and not self.hold)
                self.now, gen = self.todo.popleft(), self.gen
            try:
                if re.search(r"\w", self.now):
                    self._play(self.now, gen)
            except Exception as e:
                print("Falha ao falar:", repr(e), flush=True)
                if isinstance(e, VoiceDown) and isinstance(e.args[0], QwenVoice):
                    try:
                        self.fall_back(e.args[0])
                        if gen == self.gen:
                            self._play(self.now, gen)
                    except Exception as e:
                        print("Falha na voz reserva:", repr(e), flush=True)
            with self.cv:
                self.now = None
                self.cv.notify_all()

    def open_out(self, rate):
        out = sd.RawOutputStream(rate, dtype="int16", channels=1, device=self.dev, latency="low")
        out.start()
        return out

    def peek(self):
        with self.cv:
            return self.todo[0] if self.todo else None

    def _play(self, text, gen):
        self.recent.append(text)
        take, self.early = self.early, None
        if take and take.text != text:
            take.dead, take = True, None
        take = take or Take(self, text, True)
        out, vol, told = None, 1.0, False
        try:
            for pcm in take:
                if gen != self.gen:
                    return
                if not pcm:
                    continue
                if not told:
                    told = self.sounding = True
                    with self.cv:
                        self.cv.notify_all()   # o som de espera para antes de a voz começar
                    if self.on_sentence:
                        self.on_sentence(text)
                if self.on_first:
                    self.on_first()
                    self.on_first = None
                if self.mute:
                    continue
                if out is None:
                    out = self.open_out(take.rate)
                step = take.rate // 50 * 2     # 20 ms: o corte é quase imediato
                for i in range(0, len(pcm), step):
                    if not self.early and getattr(self.engine, "whole", False) and (after := self.peek()):
                        self.early = Take(self, after, False)
                    if gen != self.gen:
                        out.abort()
                        if self.on_cut:
                            self.on_cut()
                        if self.echo:
                            self.echo.clear()
                        return
                    b = pcm[i:i + step]
                    x = np.frombuffer(b, np.int16).astype(np.float32)
                    goal = 0.5 if time.time() < self.duck_until else 1.0
                    if goal != 1 or vol != 1:
                        x = x * np.linspace(vol, goal, len(x))
                        b, vol = x.astype(np.int16).tobytes(), goal
                    self.level = min(1.0, float(np.sqrt(np.mean(x * x))) / 6000)
                    self.heard(x, take.rate)
                    out.write(b)
        finally:
            take.dead = True
            self.sounding, self.since = False, time.time()
            if self.early and gen != self.gen:
                self.early.dead, self.early = True, None
            if out is not None:
                out.close() if gen != self.gen else (out.stop(), out.close())
