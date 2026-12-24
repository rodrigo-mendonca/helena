"""Ver pela webcam deste computador ou de um convidado. Só quando pedem: a câmera abre, mostra na tela de quem pediu e fecha.
Se o pedido vem de outro cômodo, ela avisa em voz alta no aparelho da câmera."""
import base64, importlib.util, io, json, queue, re, struct, threading, time
from rapidfuzz import fuzz
from .common import CFG, ROOT, log, norm
from .interfone import at

C = CFG.get("webcam", {})
PART = struct.Struct("<IB")                    # nº do pedido, situação: 0 = continua, 1 = fim da imagem, 2 = erro (texto)
WORD = r"web ?c[ah]\w*"
OWN = r"(?:o |a )?(?:(?:meu|minha|este|esta|esse|essa|neste|nesse|deste|desse) )?(?:computador|pc|notebook|micro)"
ASKS = re.compile(rf"\b{WORD}\b|\bcameras? (?:d[aeo]s?|deste|desse|neste|n[ao]) (?:meu |minha )?(?:computador|pc|notebook|micro)\b")
SELFIE = re.compile(r"(?:(?:voce )?(?:consegue|pode|esta|ta) me (?:ver|vendo|enxergar|enxergando)(?: (?:agora|ai|daqui))?|tir(?:a|e|ar) (?:uma )?foto (?:minha|de mim|da gente|nossa)|"
                    r"(?:olha|olhe) (?:para|pra) mim|o que (?:e que )?(?:eu )?(?:estou|to|tenho) (?:te )?(?:segurando|mostrando|na mao|na minha mao)|"
                    r"como (?:e que )?(?:eu )?(?:estou|to) (?:vestid[ao]|de roupa|na camera))")
SHOW, LOOK = re.compile(r"\b(?:mostr\w+|abr[aei]\w*|lig(?:a|ue|ar)|ao vivo)\b"), re.compile(r"\b(?:foto|descrev\w+|o que|quem|quant[ao]s|tem alguem|aparece\w*|vendo|ve|ver|veja|olh\w+|como)\b")
SHUT = re.compile(rf"(?:pode )?(?:fecha\w*|para|pare|tira|desliga\w*|encerra) (?:de mostrar )?(?:a |as |essa )?{WORD}(?: .+)?")


def _local():
    spec = importlib.util.spec_from_file_location("helena_webcam", ROOT / "satelite/webcam.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Remote:
    """A webcam de um convidado, pela ligação cifrada que ele já tem."""

    def __init__(self, link, has):
        self.link, self.has, self.n, self.waiting, self.lock = link, has, 0, {}, threading.Lock()

    def feed(self, data):
        if len(data) >= PART.size and (q := self.waiting.get(PART.unpack_from(data)[0])):
            try:
                q.put_nowait(data[PART.size - 1:])      # 1 byte de situação + pedaço
            except queue.Full:
                pass

    def frames(self, seconds=0, going=lambda: True):
        with self.lock:
            self.n += 1
            me, q = self.n, queue.Queue(400)
            self.waiting[me] = q
        self.link.put(b"W", json.dumps({"id": me, "s": seconds}).encode())
        try:
            image, end = bytearray(), time.time() + (seconds + 5 if seconds else 20)
            quiet = time.time() + 12
            while going() and self.link.alive and time.time() < min(end, quiet):
                try:
                    x = q.get(timeout=0.5)
                except queue.Empty:
                    continue
                if x[0] == 2:
                    raise RuntimeError("Não consegui abrir a webcam de lá: " + re.sub(r"[^\w ,;.\-]", "", x[1:].decode("utf-8", "replace"))[:120] + ".")
                image += x[1:]
                if len(image) > 4 << 20:
                    raise RuntimeError("A imagem da webcam veio grande demais.")
                if x[0] == 1:
                    quiet = time.time() + 12
                    yield bytes(image)
                    image.clear()
                    if not seconds:
                        return
            if not seconds and going():
                raise RuntimeError("A webcam de lá não respondeu.")
        finally:
            self.waiting.pop(me, None)
            self.link.put(b"W", json.dumps({"id": me, "s": -1}).encode())


class Webcams:
    def __init__(self, main, local=None):
        self.main, self.one = main, threading.Lock()
        self.local = local or (_local() if C.get("ativa", True) else None)

    def here(self):
        """Este computador tem webcam e ela está liberada?"""
        return bool(self.local and self.local.cameras(C.get("nome", "")))

    def able(self, a):
        return self.here() if a is self.main else bool(a.online() and a.cam and a.cam.has)

    def all(self):
        return [a for a in (self.main, *self.main.rooms.values()) if self.able(a)]

    def label(self, a):
        return "computador principal" if a is self.main else a.room

    def pick(self, place=""):
        """De quem é a webcam pedida. Sem dizer: a do aparelho de quem pediu, a do mesmo cômodo ou a única que existir."""
        me, p, have = self.main.serving or self.main, norm(place), self.all()
        p = re.sub(r"^(?:d[aeo]|n[ao]|o|a) ", "", p)
        if re.fullmatch(OWN, p):
            p = "" if me in have else "principal"
        if p in ("principal", "computador principal", "pc principal"):
            near = [self.main] if self.main in have else []
        elif p:
            near = [a for a in have if a.place() and fuzz.ratio(p, norm(a.place())) >= 80]
        else:
            near = [me] if me in have else [a for a in have if a.place() and norm(a.place()) == norm(me.place() or "")] or (have if len(have) == 1 else [])
        if near:
            return near[0]
        if not have:
            raise RuntimeError("Não achei nenhuma webcam liberada nos computadores ligados agora.")
        names = [self.label(a) if a is self.main else at(a.room) for a in have]
        raise RuntimeError((f"Não tenho webcam {at(place) if p else 'neste aparelho'}." if p != "principal" else "O computador principal está sem webcam.") + f" Tenho: {', '.join(names)}.")

    def frames(self, a, seconds=0, going=lambda: True):
        if a is not self.main:
            yield from a.cam.frames(seconds, going)
            return
        if not self.one.acquire(timeout=4):    # o vídeo anterior ainda está fechando
            raise RuntimeError("A webcam já está sendo usada em outro pedido.")
        try:
            yield from self.local.frames(seconds, C.get("nome", ""), going)
        except self.local.NoCamera as e:
            raise RuntimeError("Não consegui abrir a webcam: " + str(e) + ".") from e
        finally:
            self.one.release()

    def warn(self, a):
        """Ninguém é visto de outro cômodo sem saber."""
        me = self.main.serving or self.main
        if a is not me and norm(a.place() or "") != norm(me.place() or ""):
            a.speaker.say(f"Aviso: {me.person or 'alguém da casa'} abriu a webcam daqui.")

    def ui(self):
        me = self.main.serving or self.main
        return me.ui or self.main.ui

    def show(self, place=""):
        a, ui = self.pick(place), self.ui()
        if not ui:
            raise RuntimeError("A tela está desligada.")
        self.warn(a)
        log(f"  [webcam ao vivo: {self.label(a)}]")
        ui.camera(f"Webcam: {self.label(a)}", lambda seconds, going: self.frames(a, seconds, going))
        return "A webcam está ao vivo na tela."

    def look(self, place="", question=""):
        from PIL import Image, ImageStat
        a = self.pick(place)
        ui = self.ui()
        if ui and ui.live and ui.live[3]:
            ui.camera(None)                    # a câmera só abre uma vez: a foto toma o lugar do vídeo
        self.warn(a)
        log(f"  [foto da webcam: {self.label(a)}]")
        shots = self.frames(a)
        try:
            raw = next(shots)
        finally:
            shots.close()
        im = Image.open(io.BytesIO(raw), formats=["JPEG"]).convert("RGB")
        im.thumbnail((1280, 1280))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=85)
        if ui:
            ui.photo(f"Webcam: {self.label(a)}", b.getvalue())
        light = ImageStat.Stat(im.convert("L"))
        if light.mean[0] < 12 and light.stddev[0] < 8:
            return "A imagem veio toda escura. A tampa da webcam pode estar fechada, ou a luz apagada."
        try:
            return self.main.llm.ask(base64.b64encode(b.getvalue()).decode(), f"Foto tirada agora pela webcam de um computador da casa. A pessoa pediu: \"{question}\". "
                                     "Responda ao que ela quer saber sobre a imagem. Fale com ela, com gentileza, e não diga quem são as pessoas.")
        except RuntimeError as e:
            return ("A foto está na tela, mas não consigo descrever: " if ui else "Não consigo descrever a foto: ") + str(e).rstrip(".") + "."

    def said(self, t):
        """Entende o pedido sem o LLM: devolve (o que fazer, cômodo) ou None. t já vem sem acentos."""
        if SHUT.fullmatch(t):
            return "close", ""
        if SELFIE.fullmatch(t):
            return "look", ""
        if not ASKS.search(t) or re.search(r"\b(?:quando|se|todo dia|nao|e (?:apaga|acende|liga|abre|fecha))\b", t):
            return None
        places = [a.place() for a in (self.main, *self.main.rooms.values()) if a.place()]
        place = next((p for p in places if re.search(rf"\b(?:d[aeo]|n[ao]) {re.escape(norm(p))}\b", t)), "")
        if not place and (m := re.search(rf"\b(?:{WORD}|cameras?) (?:que (?:fica|esta) )?((?:d[aeo]|n[ao]|deste|desse|neste|nesse) .+)", t)):
            place = re.split(r" (?:e|que|para|pra|se) ", re.sub(r"^(?:d[aeo]|n[ao]|deste|desse|neste|nesse) ", "", m[1]))[0]
            if len(place.split()) > 3:
                return None
        if LOOK.search(t) and not re.fullmatch(r"(?:quero |deixa eu |me deixa )?ver (?:a )?.+", t):
            return "look", place
        return ("show", place) if SHOW.search(t) or re.match(r"(?:quero |deixa eu |me deixa )?ver ", t) else None
