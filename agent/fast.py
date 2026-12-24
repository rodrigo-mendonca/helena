"""Atalho sem LLM: resolve só comandos inequívocos. Na dúvida devolve None e o LLM decide."""
import re, time
from rapidfuzz import fuzz, process
from .common import CFG, NOME, norm
from .ha import OPENING, devices
from .interfone import at
from .llm import ABLE, SCENE

ON, OFF = r"(?:liga|ligar|ligue|acende|acender|acenda)", r"(?:desliga|desligar|desligue|apaga|apagar|apague)"
OPEN, CLOSE = r"(?:abre|abrir|abra)", r"(?:fecha|fechar|feche)"
PC_WORDS = r"(?: (?:do|no) (?:pc|computador))?"
FILLER = r"^(?:(?:espera(?: ai)?|olha|escuta|entao|calma|por favor|voce pode|pode|ai) )+|(?: (?:por favor|ai|pra mim|para mim|agora))+$"
ART = r"^(?:o|a|os|as|do|da|dos|das|no|na|de) "
NUM = {"dez": 10, "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70,
       "oitenta": 80, "noventa": 90, "cem": 100, "zero": 0, "maximo": 100}
MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
DIAS = "segunda-feira terça-feira quarta-feira quinta-feira sexta-feira sábado domingo".split()


OBJECTS = ("persiana", "cortina", "luz", "luzes", "ar condicionado", "aspirador", "televisao", "tomada")


def sound(a, b, **_):
    """Semelhança de som: as mesmas consoantes na mesma ordem valem mais que as vogais."""
    skel = lambda s: re.sub(r"[aeiou ]", "", s.replace("sc", "s").replace("ch", "x").replace("c", "s" if "ci" in s or "ce" in s else "k"))
    return 0.6 * fuzz.ratio(a, b) + 0.4 * fuzz.ratio(skel(a), skel(b))


class Fast:
    def __init__(self, ha, pc):
        self.ha, self.pc, self.area = ha, pc, CFG["ha"]["area_padrao"]   # area: cômodo de quem fala
        self.areas = {norm(e["area"]): e["area"] for e in ha.entities if e["area"]}

    def _area(self, text):
        return self.areas.get(re.sub(ART, "", text).strip())

    def _device(self, text, domains):
        """Entidade única pelo nome, aceitando a área junto ("led da cozinha")."""
        t = re.sub(ART, "", text)
        strip = lambda s: " ".join(w for w in s.split() if w not in ("do", "da", "de", "dos", "das", "o", "a", "no", "na"))
        key, scored = strip(t), []
        for e in self.ha.entities:
            if e["domain"] in domains:
                ar = norm(e["area"])
                s, n = max((max(fuzz.ratio(key, n), fuzz.token_sort_ratio(key, f"{n} {ar}") if ar and ar not in n else 0), n)
                           for n in (strip(norm(x)) for x in e["names"]))
                rest = lambda x: {w for w in x.split() if w not in ar.split() and not w.isdigit()}
                if ar and ar in key and rest(key) and rest(key) == rest(n):
                    s = 100  # "led da cozinha" -> "Cozinha 2 Led", na área Cozinha
                scored.append((s, e))
        scored.sort(key=lambda x: -x[0])
        if scored and scored[0][0] >= 90 and (len(scored) == 1 or scored[1][0] < scored[0][0] - 4):
            return scored[0][1]
        default = [e for s, e in scored if s >= 90 and norm(e["area"]) == norm(self.area)]
        return default[0] if len(default) == 1 else None

    def fix(self, text):
        """Corrige nomes da casa mal transcritos. Devolve (texto, dúvida): com dúvida, é preciso perguntar."""
        m = re.fullmatch(rf"({ON}|{OFF}|{OPEN}|{CLOSE}) (?:(o|a|os|as) )?([a-z ]+?)(?: (?:do|da|no|na) (.+))?", norm(text))
        if not m or " e " in m[3] or self.match(text):
            return text, None
        what, opening = m[3], re.fullmatch(rf"{OPEN}|{CLOSE}", m[1])
        names = {norm(x) for e in self.ha.entities for x in e["names"] if e["domain"] not in ("sensor", "binary_sensor")}
        known = {w for n in names | set(self.areas) for w in n.split()} | {w for o in OBJECTS for w in o.split()} | {"tv", "som", "musica", "ar"}
        if len(what.split()) > 3 or re.search(r"\b(todas|todos|tudo|casa)\b", what) or any(w in known for w in what.split()) or opening and self.pc.find_app(what):
            return text, None
        options = ("persiana", "cortina", *self.pc.apps) if opening else (*OBJECTS, *names)
        hit = process.extractOne(what, [o for o in options if len(o) >= 4], scorer=sound)
        if not hit or hit[1] < 62:
            return text, None
        new = norm(text).replace(what, hit[0], 1)
        return (new, None) if hit[1] >= 82 else (text, new)

    def match(self, text):
        t = norm(text)
        for _ in range(3):
            t = re.sub(FILLER, "", t).strip()
        if t and (run := self._openings(t)):
            return run
        if not t or re.search(r"\b(nao|se|quando|depois|daqui|exceto|menos|todas|todos|tudo)\b", t) and not t.startswith("minimiza"):
            return None
        return self._webcam(t) or self._info(t) or self._camera(t) or self._alexa(text) or self._home(t) or self._pc(t)

    def _openings(self, t):
        """"Quais portas estão abertas?": pelos sensores e fechaduras da casa toda. O modelo olhava só as fechaduras."""
        if not re.search(r"\b(?:portas?|janelas?|portao|portoes)\b", t) or not re.search(r"\b(?:abert[ao]s?|fechad[ao]s?|trancad[ao]s?|destrancad[ao]s?|sensor(?:es)?|acesso)\b", t) \
                or re.search(r"\b(?:avis\w+|quando|caso|depois|daqui|lembr\w+|abr[aei]r?|fech(?:a|e|ar)|tranc(?:a|e|ar)|persianas?|cortinas?|luz(?:es)?|camera|e (?:a|as|o|os) (?!janelas?|portas?|port))\b", t):
            return None
        kinds = [k for k in ("porta", "janela", "porta(?:o|oes)") if re.search(rf"\b{k}s?\b", t)]
        if "porta" in kinds and not re.search(r"\bportas? d[aeo]\b", t):
            kinds.append("porta(?:o|oes)")     # "quais portas" inclui os portões

        def run():
            ok, text = self.ha.call("homeassistant__GetLiveContext", {"domain": ["binary_sensor", "lock"]}, raw=True)
            L = []
            for d in devices(text) if ok else ():
                if d["domain"] == "lock" or d["class"] in OPENING:
                    name = next((n for n in reversed(d["names"]) if re.match(r"(?:porta|janela|portao)\b", norm(n))), d["names"][-1])
                    if any(re.search(rf"\b{k}\b", norm(name)) for k in kinds):
                        L.append((name[0].lower() + name[1:], d))
            if not L:
                return "Não achei sensores de portas ou janelas na casa."
            generic = {"porta", "janela", "portao", "sensor", "a", "o", "da", "do", "de"}
            asked = set(t.split())
            here = [(n, d) for n, d in L if (set(norm(n).split()) - generic) & asked or d["area"] and norm(d["area"]) != "casa" and norm(d["area"]) in t]
            if not here and (room := next((a for k, a in self.areas.items() if k != "casa" and re.search(rf"\b{re.escape(k)}\b", t)), None)):
                return f"Não tenho sensor de porta nem de janela {at(room)}."
            L = here or L
            the = lambda n: ("o " if norm(n).startswith("portao") else "a ") + n
            both = lambda x: ", ".join(x[:-1]) + " e " + x[-1] if x[1:] else x[0]
            is_ = lambda x, w: f"{both([the(n) for n in x])} {'estão' if x[1:] else 'está'} {w}{'o' if any(norm(n).startswith('portao') for n in x) else 'a'}{'s' if x[1:] else ''}"
            up = lambda s: s[0].upper() + s[1:] + "."
            pick = lambda *s: list(dict.fromkeys(n for n, d in L if (d["domain"], d["state"]) in s))
            opened = pick(("binary_sensor", "on"), ("lock", "open"))
            shut = pick(("binary_sensor", "off"))
            free, locked = pick(("lock", "unlocked")), pick(("lock", "locked"))
            lost = [n for n in pick(("binary_sensor", "unavailable"), ("lock", "unavailable"), ("binary_sensor", "unknown"), ("lock", "unknown"))]
            out = []
            if "tranc" in t:
                out += [up(is_(free, "destrancad"))] if free else []
                out += [up(is_(locked, "trancad"))] if locked else []
            if opened:
                out.append(up(is_(opened, "abert")))
            if not here and "tranc" not in t:
                out += [up(is_(free, "destrancad"))] if free else []
                out.append("O resto está fechado." if opened else "Está tudo fechado.")
            elif here:
                out += [up(is_(shut, "fechad"))] if shut else []
                out += [up(is_(locked, "trancad"))] if locked and "tranc" not in t and not opened else []
            if lost:
                out.append("Sem resposta do sensor: " + both(lost) + ".")
            return " ".join(out)
        return run

    def _webcam(self, t):
        W = self.pc.webcams
        if not W or not (got := W.said(t)):
            return None
        what, place = got
        if what == "close":
            return lambda: self.ha.on_live and self.ha.on_live(None) or "Fechei a webcam."
        def run():
            ok, out = self.pc.call("pc_webcam", {"question": self.pc.said, **({"place": place} if place else {}), **({"live": True} if what == "show" else {})})
            return "Tá aí, a webcam ao vivo." if what == "show" else out
        return run

    def _camera(self, t):
        """"Mostra a câmera da rua": ao vivo no chat. "Foto da câmera da rua": foto no chat, e conta o que aparece."""
        if self.ha.on_live and re.fullmatch(r"(?:pode )?(?:fecha\w*|para|pare|tira|desliga\w*|encerra) (?:de mostrar )?(?:a |as |essa )?(?:cameras?|imagem)(?: .+)?", t):
            return lambda: self.ha.on_live(None) or "Fechei a câmera."
        cams = self.ha.options("script__camera_tirar_foto", "camera")
        said = [c for c in cams if f" {norm(c)} " in f" {t} "]
        # "O que você está vendo na câmera?": olha de verdade. Sem dizer qual, vale a que acabou de aparecer.
        if SCENE.search(t) and not ABLE.search(t) and not re.search(r"\btela\b", t):
            if not said and time.time() - self.shown[1] < 300:
                said = [self.shown[0]]
            return self._photo(said[0]) if len(said) == 1 else None
        if not re.search(r"\b(?:cameras?|foto)\b", t) or not re.search(r"\b(?:mostr\w*|ve|ver|foto|abr\w*|olha\w*|tira\w*|como esta)\b", t) or " e " in t:
            return None
        if len(said) != 1:
            return None
        if "foto" not in t.split() and said[0] in self.ha.cams:
            self.shown = said[0], time.time()
            return self._ha("camera__ao_vivo", {"camera": said[0]}, f"Tá aí, a câmera {said[0]} ao vivo.")
        return self._photo(said[0])

    shown = None, 0                            # (última câmera mostrada, quando)

    def _photo(self, camera):
        def run():
            self.shown = camera, time.time()
            ok, out = self.ha.call("script__camera_tirar_foto", {"camera": camera})
            return out.partition("O que aparece: ")[2].strip() or "A foto está na tela." if ok else "A câmera não respondeu."
        return run

    def _alexa(self, text):
        """Pedidos que citam a Alexa vão direto para ela, com as palavras da pessoa."""
        t = re.sub(r"[.!?]+$", "", text.strip())
        t = re.sub(r"^(?:(?:tenta|tente|consegue|pode|você consegue|voce consegue)\s+(?:de novo\s+)?)", "", t, flags=re.I)
        where = r"(?:n[ao]|pela|pelo|d[ao])\s+(?:alexa|eco|echo)(?:\s+(?:show|dot))?(?:\s+(?:(?:d[ao]|n[ao])\s+)?(?P<onde>[\wçãáéíóúâêô ]+?))?"
        what = r"(?P<v>toca|tocar|toque|coloca|colocar|coloque|põe|poe|bota|dá play em|para|pare|parar|pausa|pausar|continua|aumenta|diminui|abaixa)"
        m = re.fullmatch(rf"{what}\s+(?P<q>.+?)\s+{where}", t, re.I)
        if not m or not self.ha.options("script__alexa_comando", "comodo") or len(m["q"].split()) > 8:
            return None
        room = self._alexa_room(m["onde"] or "")
        if not room:
            return None
        v = norm(m["v"])
        if v[:3] in ("tel", "tv"):
            return None
        verb = v if re.search(r"\b(?:volume|timer|alarme|lembrete)\b", norm(m["q"])) else "toca" if v[:3] in ("toc", "toq", "col", "poe", "bot", "da ") else "para" if v[:3] in ("par", "pau") else v
        q = re.sub(r"^(?:um|uma|uns|umas|alguma?)\s+", "", m["q"], flags=re.I) if verb == "toca" else m["q"]
        say = f"Tá, pedi pra Alexa tocar {q}." if verb == "toca" else "Pronto, pedi pra Alexa."

        def run():
            ok, _ = self.ha.call("script__alexa_comando", {"comodo": room, "comando": f"{verb} {q}"})
            return say if ok else "A Alexa não aceitou o pedido."
        return run

    def _alexa_room(self, where):
        rooms = {norm(r): r for r in self.ha.options("script__alexa_comando", "comodo")}
        hit = process.extractOne(norm(where or self.area), rooms.keys(), scorer=fuzz.ratio, score_cutoff=75)
        return rooms[hit[0]] if hit else None

    def _stop_music(self):
        """Para o que estiver tocando: primeiro as caixas da casa (as do cômodo antes), depois o computador."""
        on = self.ha.playing()
        here = [x for x in on if norm(x[1]) == norm(self.area)] or on
        if not here:
            self.pc.call("pc_media", {"action": "play_pause"})
            return ""
        for name, area in here:
            self.ha.call("media_player__HassMediaPause", {"name": name, **({"area": area} if area else {}), "domain": ["media_player"]})
        return "Parei a música."

    def _info(self, t):
        if re.fullmatch(r"(?:muito )?(?:obrigad[oa]|valeu|brigad[oa])", t):
            return lambda: "De nada."
        now = time.localtime()
        if re.fullmatch(r"(?:me diz )?(?:que horas sao|qual a hora|que hora e)", t):
            h, m = now.tm_hour, now.tm_min
            verb, hours = ("É", "hora") if h in (0, 1) else ("São", "horas")
            h = {1: "uma", 2: "duas", 21: "vinte e uma", 22: "vinte e duas"}.get(h, h)
            if h == 0:
                verb, h, hours = "É", "meia-noite", ""
            return lambda: f"{verb} {h} {hours}".strip() + (f" e {m} minuto{'s' if m > 1 else ''}." if m else " em ponto.")
        if re.fullmatch(r"(?:que dia e hoje|qual a data(?: de hoje)?|hoje e que dia)", t):
            return lambda: f"Hoje é {DIAS[now.tm_wday]}, {now.tm_mday} de {MESES[now.tm_mon - 1]}."

    def _ha(self, tool, args, say):
        def run():
            ok, out = self.ha.call(tool, args)
            return say if ok else "O Home Assistant não conseguiu fazer isso."
        return run

    def _home(self, t):
        m = re.fullmatch(r"(?:eu quero que (?:voce )?)?(?P<v>para|pare|parar|pausa|desliga|recolhe|recolher|liga|ligar|inicia|iniciar|comeca|manda|coloca|bota|poe|faz) (?:o )?(?:aspirador|robo)(?: (?:do|da) (?P<o>\w+))?(?P<r>.*)", t)
        if m:
            rest = m["r"].strip()
            start = bool(re.fullmatch(r"(?:(?:para|pra|a)? ?(?:fazer|faz|iniciar|inicia|comecar|limpar|aspirar|a limpeza|limpeza| )+(?: a limpeza)?)", rest)) if rest else m["v"] in ("liga", "ligar", "inicia", "iniciar", "comeca")
            stop = bool(re.fullmatch(r"(?:(?:de|para|pra|a|voltar|volta|ir|base|carregar|limpar|aspirar|a base|de volta) ?)+", rest)) and not start if rest else m["v"] in ("para", "pare", "parar", "pausa", "desliga", "recolhe", "recolher")
            area = self._area(m["o"]) if m["o"] else self.area
            e = next((e for e in self.ha.entities if e["domain"] == "vacuum" and norm(e["area"]) == norm(area or "")), None)
            if e and start != stop:
                return self._ha("vacuum__HassVacuumStart" if start else "vacuum__HassVacuumReturnToBase", {"name": e["name"], "area": e["area"], "domain": ["vacuum"]},
                                f"Pronto, o {e['name'][0].lower() + e['name'][1:]} começou a limpar." if start else f"Tá, mandei o {e['name'][0].lower() + e['name'][1:]} voltar pra base.")
        m = re.fullmatch(rf"({ON}|{OFF}) (.+)", t)
        if m:
            on = bool(re.fullmatch(ON, m[1]))
            tool, done = ("intent__HassTurnOn", "Liguei") if on else ("intent__HassTurnOff", "Desliguei")
            what = re.sub(ART, "", m[2])
            many = re.fullmatch(r"(?:luz|luzes) ((?:do|da|no|na|de|dos|das) .+)", what)
            parts = [p.strip() for p in re.split(r"\b(?:e )?(?:do|da|no|na|de|dos|das)\b|\be\b", many[1]) if p.strip()] if many else []
            if len(parts) > 1 and not self._area(many[1]) and not self._device(what, {"light"}):    # "as luzes da cozinha, da estante e do banheiro"
                goals = [{"area": self._area(p), "domain": ["light"]} if self._area(p) else (e := self._device(p, {"light"})) and
                         {"name": e["name"], "domain": ["light"], **({"area": e["area"]} if e["area"] else {})} for p in parts]
                if all(goals):
                    def run():
                        bad = [p for p, g in zip(parts, goals) if not self.ha.call(tool, g)[0]]
                        return f"{done}, menos: {', '.join(bad)}." if bad else f"{done} as {len(parts)}: {', '.join(parts)}."
                    return run
            light = re.fullmatch(r"(?:luz|luzes)(?: (?:do|da|no|na|de) (.+))?", what)
            if light:
                area = self._area(light[1]) if light[1] else self.area
                if area:
                    return self._ha(tool, {"area": area, "domain": ["light"]}, "Pronto.")
            e = self._device(what, {"light", "switch"})
            if e:
                args = {"name": e["name"], "domain": [e["domain"]]}
                if e["area"]:
                    args["area"] = e["area"]
                return self._ha(tool, args, f"{done} {e['name']}.")
            return None
        if re.fullmatch(rf"(?:{OPEN}|{CLOSE}) (?:a |o )?(?:porta |portao )?(?:da )?garagem", t):
            e = next((e for e in self.ha.entities if e["domain"] == "scene" and "garagem" in norm(e["name"])), None)
            if e:                              # sempre pede confirmação (DANGER, em ha.py)
                return self._ha("intent__HassTurnOn", {"name": e["name"], "domain": ["scene"]}, "Pronto, acionei a garagem.")
        m = re.fullmatch(rf"({OPEN}|{CLOSE}) (?:a |as )?(?:persiana|cortina)s?(?: (?:do|da|no|na) (.+))?", t)
        if m:
            area = self._area(m[2]) if m[2] else self.area
            if area:
                op = bool(re.fullmatch(OPEN, m[1]))
                return self._ha("intent__HassTurnOn" if op else "intent__HassTurnOff",
                                {"area": area, "domain": ["cover"], "device_class": ["blind", "curtain", "shade"]},
                                "Abrindo." if op else "Fechando.")

    def _p(self, tool, say, **args):
        def run():
            self.pc.call(tool, args)
            return say
        return run

    def _deskdive(self):
        try:
            self.pc.call("pc_deskdive", {})
            return "Sim, testei agora e está funcionando. Consigo ver a tela, clicar e mexer o mouse."
        except Exception as e:
            return f"Agora não. {e}"

    def _pc(self, t):
        if re.search(r"\bdesk ?(?:dive|daiv\w*|dai|drive)\b", t) and re.search(r"\b(?:abr\w*|acess\w*|funcion\w*|conect\w*|consegue|usa\w*|test\w*)\b", t):
            return self._deskdive                   # sobre o DeskDive, testa em vez de supor
        m = re.fullmatch(rf"(?:coloca |poe |bota |deixa |muda )?(?:o )?volume{PC_WORDS}(?: (?:em|para|pra|no|a))? (\d+|\w+)(?: ?%| por cento)?", t)
        if m:
            n = int(m[1]) if m[1].isdigit() else NUM.get(m[1])
            if n is not None and n <= 100:
                return self._p("pc_volume", f"Volume em {n}.", level=n)
        if re.fullmatch(rf"(?:aumenta|sobe|aumentar) (?:o )?(?:volume|som){PC_WORDS}", t):
            return self._p("pc_volume", "Aumentei.", change=10)
        if re.fullmatch(rf"(?:diminui|abaixa|baixa|diminuir|abaixar) (?:o )?(?:volume|som){PC_WORDS}", t):
            return self._p("pc_volume", "Abaixei.", change=-10)
        if re.fullmatch(r"(?:para|pare|parar|chega de|desliga|desligar) (?:a |essa )?musica(?: agora)?", t):
            return self._stop_music
        if re.fullmatch(rf"(?:pausa|pausar|continua|play)(?: (?:a )?(?:musica|video))?{PC_WORDS}", t):
            return self._p("pc_media", "", action="play_pause")
        if re.fullmatch(r"(?:proxima|pula|pular|passa)(?: (?:a |essa )?(?:musica|faixa))?", t):
            return self._p("pc_media", "", action="next")
        if re.fullmatch(r"(?:musica anterior|volta (?:a )?musica)", t):
            return self._p("pc_media", "", action="previous")
        if re.fullmatch(r"(?:bloqueia|bloquear|trava) (?:o |a )?(?:pc|computador|tela)", t):
            return self._p("pc_lock", "Bloqueado.")
        if re.fullmatch(r"minimiza (?:tudo|todas as janelas)", t):
            return self._p("pc_keys", "Pronto.", keys="win+d")
        if re.fullmatch(r"(?:troca|muda|trocar|mudar|alterna|alternar)(?: de)? janela", t):
            return self._p("pc_keys", "Troquei.", keys="alt+tab")
        me = norm(NOME)
        m = re.fullmatch(r"(?:eu quero que (?:voce )?)?(?:mud|troc|troq|volt|vai|foc|mostr)\w* (?:(?:para|pra|na|a) )*(sua|tua|janela (?:da|do|de) .+)(?: janela)?", t)
        if m:
            name = NOME if m[1] in ("sua", "tua", f"janela da {me}", f"janela do {me}") else re.sub(r"^janela (?:da|do|de) ", "", m[1])
            return self._p("pc_window", f"Pronto, {'estou na frente' if name == NOME else 'mudei para ' + name}.", action="focus", name=name)
        m = re.fullmatch(rf"(?:{CLOSE}|encerra|encerrar) (.+)", t)
        if m and " e " not in m[1]:
            app = self.pc.find_app(re.sub(ART, "", m[1]), cutoff=92)
            if app:
                return self._p("pc_window", f"Fechei {app[0]}.", action="close", name=re.sub(ART, "", m[1]))
        m = re.fullmatch(rf"{OPEN} (.+)", t)
        if m and " e " not in m[1]:
            app = self.pc.find_app(re.sub(ART, "", m[1]), cutoff=92)
            if app:
                return self._p("pc_open_app", f"Abrindo {app[0]}.", name=app[0])
