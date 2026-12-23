"""Reconhece quem fala. Guarda só a assinatura numérica da voz (nunca o áudio) em dados/pessoas.json."""
import json, re, threading, time
import numpy as np
from .common import CFG, ROOT, norm, save_json
from .fila import Own

FILE = ROOT / "dados/pessoas.json"
SHORT = 1.2            # falas menores que isto (s) dizem pouco sobre a voz
# Medidos com 43 leitores reais em português e ~12 s de treino, em frases de 1,5 a 3,5 s:
# 0,45 aceita o dono em 95-100% e um estranho em 0,15-0,3%; 0,50, em 88-98% e 0,03-0,07%.
KNOWN, CERTAIN, UNKNOWN, UNKNOWN_SHORT = 0.45, 0.50, 0.35, 0.27
FOLLOW = 0.36          # fala curta de quem já conduz a conversa: o dono faz 0,41 ou mais; outras vozes, até 0,23
LEAD = {"oi", "ola", "ah", "entao", "bom", "o", "a", "meu", "nome", "e", "eu", "me", "chamo", "sou", "pode", "chamar",
        "chama", "de", "aqui", "claro", "prazer", "se", "chame", "por"}
NOT_NAME = {"sim", "nao", "nada", "ninguem", "que", "como", "obrigado", "obrigada", "valeu", "ok", "certo", "tudo", "bem",
            "isso", "agora", "depois", "hoje", "voce", "para", "espera", "calma", "luz", "ar", "porque", "qual", "quem",
            "onde", "quando", "quero", "preciso", "tchau", "legal", "beleza", "helena", "amor", "gente", "seu", "sua",
            "um", "uma", "foi", "era", "vai", "tem", "ele", "ela", "faz", "fala", "deu", "vou", "to", "ta", "esta", "desculpa", "aham", "uhum", "ai", "ei", "oh", "opa", "eita", "alo", "ue", "pois", "entendi", "quer", "pera", "hum", "ainda", "ja", "la", "ali", "muito", "mais", "so"} | {norm(x) for x in CFG["ativacao"]["nomes"]}


def parse_name(text):
    """"Oi, eu sou o João." -> "João". Devolve None se não parece um nome."""
    explicit = bool(re.search(r"\b(meu nome e|me cham[oae]|eu sou|sou [oa]|me chamar de|aqui e)\b", norm(text)))
    parts = [[w for w in p.split() if norm(w)] for p in re.split(r"[,.!?;:]+", text)]
    if "?" in text and not explicit and len(norm(text).split()) > 2:
        return None
    words = next((p for p in parts if any(norm(w) not in LEAD for w in p)), [])
    while words and norm(words[0]) in LEAD:
        words.pop(0)
    if not words or len(words) > 3 and not explicit:
        return None
    name = []
    for w in words[:3]:
        n = norm(w)
        if n in ("de", "da", "do", "dos", "das") and name:
            name.append(n)
        elif not explicit and w[0].islower() and len(words) > 1:
            return None                        # "Vai pra cozinha" é uma frase: num nome, o Whisper põe maiúscula em cada parte
        elif n in NOT_NAME or not re.fullmatch(r"[^\W\d_]{2,20}(?:-[^\W\d_]+)?", w):
            if not explicit:
                return None
            break
        else:
            name.append(w[0].upper() + w[1:].lower())
        if explicit and len(words) > 3:
            break
    while name and name[-1] in ("de", "da", "do", "dos", "das"):
        name.pop()
    return " ".join(name) or None


class People:
    def __init__(self, path=FILE, dry=False):
        import sherpa_onnx as so
        self.net = so.SpeakerEmbeddingExtractor(so.SpeakerEmbeddingExtractorConfig(
            model=str(ROOT / "models/pessoas/resnet221.onnx"), num_threads=2))
        self.dry = dry
        self.path, self.lock = path, threading.RLock()
        self.all = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def save(self):
        if not self.dry:
            save_json(self.path, self.all)

    def embed(self, pcm):
        """(assinatura, segundos) de um trecho de fala a 16 kHz; None se curto demais."""
        x = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
        loud = np.where(np.abs(x) > max(0.01, 0.05 * np.abs(x).max(initial=0)))[0]
        if not len(loud):
            return None
        x = x[loud[0]:loud[-1] + 1][:RATE * 4]
        if len(x) < RATE * 0.35:
            return None
        with self.lock:
            s = self.net.create_stream()
            s.accept_waveform(RATE, x)
            s.input_finished()
            v = np.array(self.net.compute(s), np.float32)
        return v / np.linalg.norm(v), len(x) / RATE

    mic = Own(lambda: "")        # de qual aparelho vem a fala desta conversa ("" = este PC)

    def score(self, name, voice):
        """A mesma voz muda de um microfone para outro: vale a melhor entre o perfil geral e o deste aparelho."""
        samples = self.all[name]["vozes"]
        here = [s for s in samples if s.get("mic", "") == self.mic]
        rest = [s for s in samples if not s.get("mic")] or samples
        best = self._score(rest, voice)
        return max(best, self._score(here, voice)) if here is not rest and sum(s["s"] for s in here) >= 6 else best

    def _score(self, samples, voice):
        v, dur = voice
        def centroid(ss):
            c = sum(np.array(s["v"], np.float32) * min(s["s"], 3) for s in ss)
            return float(c @ v / np.linalg.norm(c))
        best = centroid(samples)
        if dur < SHORT:                        # "Helena" sozinho compara melhor com outros "Helena"
            short = [s for s in samples if s["s"] < SHORT]
            if short:
                best = max(best, centroid(short))
        return best

    def who(self, voice, current=None):
        """(nome mais provável, "sim" | "talvez" | "nao")."""
        with self.lock:
            known = [n for n in self.all if self.all[n]["vozes"]]
            if not known:
                return None, "nao"
            if voice is None:
                return None, "talvez"
            r = sorted(((self.score(n, voice), n) for n in known), reverse=True)
        top, name = r[0]
        margin = top - (r[1][0] if len(r) > 1 else -1)
        short = voice[1] < SHORT
        if current in known and name != current and top - self.score(current, voice) < 0.15 \
                and sum(x["s"] for x in self.all[current]["vozes"]) < 6:
            return current, "talvez"           # acabou de se apresentar: só troca com diferença clara
        if top >= KNOWN and margin >= (0.10 if short else 0.05):
            return name, "sim"
        if top < (UNKNOWN_SHORT if short else UNKNOWN):
            return None, "nao"
        return name, "talvez"

    def entry(self, name):
        return self.all.setdefault(name, {"papel": "bloqueado", "desde": time.strftime("%Y-%m-%d"), "notas": [], "vozes": []})

    def learn(self, name, voices, limit=20):
        """Junta amostras à pessoa (cria se for nova). Falas mais longas valem mais."""
        with self.lock:
            p = self.entry(name)
            tag = {"mic": self.mic} if self.mic else {}
            p["vozes"] += [{"s": round(d, 2), "v": [round(float(x), 4) for x in v], **tag} for v, d in voices]
            mine = [s for s in p["vozes"] if s.get("mic", "") == self.mic]
            short = [s for s in mine if s["s"] < SHORT][-6:]
            p["vozes"] = [s for s in p["vozes"] if s.get("mic", "") != self.mic] \
                + (short + sorted((s for s in mine if s["s"] >= SHORT), key=lambda s: -s["s"]))[:limit]
            self.save()

    def adapt(self, name, voice):
        """Aprende aos poucos, só com falas inconfundíveis: aprender a voz errada abriria a porta para ela."""
        with self.lock:
            ss = [x for x in self.all[name]["vozes"] if x.get("mic", "") == self.mic]
            s, total = self.score(name, voice), sum(x["s"] for x in ss)
            if voice[1] >= SHORT and total < 40 and s >= 0.6 \
                    or voice[1] < SHORT and s >= 0.5 and sum(x["s"] < SHORT for x in ss) < 6:
                self.learn(name, [voice])

    def find(self, name):
        return next((n for n in self.all if norm(n) == norm(name or "")), None)

    def rename(self, old, new):
        with self.lock:
            self.all[new] = self.all.pop(old)
            self.save()

    def forget(self, name, keep=False):
        with self.lock:
            p = self.all.pop(name, None)
            if keep and p:                     # administrador: esquece a voz, mantém o papel
                self.all[name] = {**p, "notas": [], "vozes": []}
            self.save()


RATE = 16000
