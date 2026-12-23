"""O que a personagem sente e mostra: tom da resposta, previsão do tempo, aniversários e música tocando."""
import re, threading, time
from .common import CFG, debug, norm

FEEL = (("confused", r"^(?:nao entendi|nao reconheci|nao consegui (?:entender|ouvir)|nao tenho certeza)"),
        ("sad", r"\b(?:infelizmente|sinto muito|lamento|que pena|tive um problema|nao consegui)\b"),
        ("serious", r"\b(?:cuidado|atencao|alerta|perigo\w*|emergencia|urgente|grave)\b"),
        ("cheer", r"\b(?:parabens|feliz (?:aniversario|natal|ano novo)|(?:otima|boa) noticia|que (?:bom|legal|maravilha)|venceu|ganhou|campe(?:a|ao)|eba|viva)\b"))
CALM = re.compile(r"\b(?:sem|nenhum\w*|nao (?:ha|tem|existe\w*)) (?:\w+ )?(?:alerta|perigo|problema|emergencia)\w*")
ASK = re.compile(r"\b(?:clima|previsao|chov\w+|chuv\w+|guarda chuva|neve|nevar|nevando|(?<!quanto )tempo (?:hoje|amanha|agora|la fora|em|no|na|vai|esta)|"
                 r"(?:esta|ta|vai estar|fica|ficar) o tempo|(?:fazer|ter|fazendo|faz) (?:sol|frio|calor)|temperatura (?:la fora|hoje|amanha|em|externa))\b")
SKY = (("storm", r"\b(?:tempestade|trovoada\w*|temporal|temporais|raios)\b"), ("snow", r"\b(?:neve|nevar|nevando|nevasca)\b"),
       ("rain", r"\b(?:chuv\w+|chov\w+|garoa|pancadas)\b"), ("hot", r"\b(?:calor|quente|abafado)\b"), ("cold", r"\b(?:frio|fria|geada|gelado)\b"),
       ("sun", r"\b(?:sol|ensolarado|ceu (?:\w+ )?(?:limpo|claro|aberto)|tempo (?:aberto|bom))\b"), ("cloud", r"\b(?:nublado|nuvens|nuvem|encoberto)\b"))
NOT = re.compile(r"\b(?:sem|nao|nem|(?:baixa|pouca) (?:chance|probabilidade|possibilidade))\b")


def feeling(text):
    n = norm(text)
    n = CALM.sub("", n)
    return next((k for k, rx in FEEL if re.search(rx, n)), None)


def is_joke(request):
    return bool(re.search(r"\b(?:piada\w*|charada\w*|algo engracado|me faz rir)\b", norm(request or "")))


def weather(request, answer):
    """Só quando perguntaram do tempo lá fora: "temperatura do quarto" não conta."""
    if not ASK.search(norm(request or "")):
        return None
    parts = [norm(p) for p in re.split(r"[.;!?]|,(?!\d)|\bmas\b", answer)]
    good = " | ".join(p for p in parts if not NOT.search(p))
    if hit := next((k for k, rx in SKY if re.search(rx, good)), None):
        return hit
    t = [int(x) for x in re.findall(r"(-?\d{1,2})(?:[.,]\d)? ?(?:graus|°)", answer)]
    return "hot" if t and max(t) >= 30 else "cold" if t and min(t) <= 14 else None


MONTHS = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def birthday(n):
    """"meu aniversario e dia 5 de marco" -> "03-05"; None se não for isso, "" se a data não existir."""
    from .extras import NUM
    m = re.fullmatch(r"(?:o )?(?:dia do )?meu aniversario (?:e|cai|vai ser|eh)(?: no| em)?(?: dia)? (\w+(?: e \w+)?)(?: de| do)? (\w+)(?: de \d{4}| \d{4})?", n)
    if not m:
        return None
    d = sum(int(x) if x.isdigit() else 1 if x == "primeiro" else NUM.get(x, 99) for x in m[1].split(" e "))
    k = int(m[2]) if m[2].isdigit() else MONTHS.index(m[2]) + 1 if m[2] in MONTHS else 0
    try:
        time.strptime(f"2024-{k}-{d}", "%Y-%m-%d")      # 2024 aceita 29 de fevereiro
        return f"{k:02}-{d:02}"
    except ValueError:
        return ""


class Music:
    """Ouve o volume dos programas de música deste PC, para ela dançar. Não grava nem lê o som."""

    def __init__(self, wanted):
        self.on, self.peak, self.wanted = False, 0.0, wanted      # wanted: vale a pena olhar agora?
        self.names = {x.lower() for x in CFG.get("interface", {}).get("musica", ["Spotify.exe"])}
        if self.names:
            threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        try:
            import comtypes
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
            comtypes.CoInitialize()
        except Exception as e:
            debug("música:", repr(e))
            return
        meters, look, heard = [], 0.0, 0.0
        while True:
            now = time.time()
            if not self.wanted():
                self.on, self.peak, meters, look = False, 0.0, [], 0.0
                time.sleep(1)
                continue
            try:
                if now > look:
                    look = now + 3
                    meters = [s._ctl.QueryInterface(IAudioMeterInformation) for s in AudioUtilities.GetAllSessions()
                              if s.Process and s.Process.name().lower() in self.names]
                self.peak = max((m.GetPeakValue() for m in meters), default=0.0)
            except Exception as e:                    # o programa fechou no meio
                debug("música:", repr(e))
                meters, self.peak, look = [], 0.0, now + 1
            if self.peak > 0.01:
                heard = now
            self.on = now - heard < 2.5
            time.sleep(0.06 if self.on else 0.5)
