"""Uma assistente fala com a outra: "chama a Ana na sala" anuncia no aparelho da sala e traz a resposta de volta."""
import json, re, time
from rapidfuzz import fuzz
from .common import CFG, ROOT, log, norm, save_json

WAIT = 25                        # segundos esperando a resposta de quem foi chamado
START = r"(?:(?:por favor|nao|ah|ai|mas|helena|e (?:para|pra)(?: voce)?|voce pode|pode|consegue|entao|agora|vai la e|(?:eu )?(?:quero|preciso|pedi|falei|disse)(?: (?:que|para|pra))?(?: (?:que )?voce)?) )*"
PLACE = r"(?:la )?(?:n[ao]s?|em) (?P<place>[\w ]+?)"
PERSON = r"(?:(?:para|pra) )?(?:[ao]|pr[ao]|ao) (?P<who>\w+)|(?:(?:para|pra) )?(?P<who2>(?!que\b|para\b|pra\b|pr[ao]\b|ao?\b|o\b|n[ao]s?\b|em\b|la\b)\w+)"
NOTE = r"(?:mand(?:a|e|ar)|envi(?:a|e|ar)|da|dar|deixa) (?:uma? )?(?:mensagem|recado|aviso)"
CALL = re.compile(rf"{START}cham(?:a|e|ar) (?:{PERSON})(?: {PLACE})?(?: (?:por favor|para mim|pra mim|para ca|pra ca))?")
TELL = re.compile(rf"{START}(?:avis(?:a|e|ar)|fal(?:a|e|ar)|diz|diga|dizer|{NOTE})(?: (?:{PERSON}))?(?: {PLACE})? (?P<how>(?:(?:dizendo|falando|avisando) )?que|para|pra) (?P<msg>.+)")
OPEN = re.compile(rf"{START}(?:{NOTE}|fal(?:a|e|ar))(?: (?:{PERSON}))?(?: {PLACE})?")   # falta o recado
ASK = re.compile(r"\b(?:voce|helena) (?:(?:tambem|ja) )?(?:esta|ta) (?:(?:ai|la|conectada|ligada|ativa|tambem) )*(?:no (?:aparelho|celular|android) d[ao] |n[ao] )(?P<place>\w+)")
NOBODY = {"mim", "me", "voce", "isso", "todos", "todo", "um", "uma"}
FILE = ROOT / "dados/aparelhos.json"            # {cômodo: quando conectou pela última vez}


def seen(room=None):
    """Aparelhos que já conectaram no último mês. Com room, anota mais um."""
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = {k: t for k, t in d.items() if time.time() - t < 30 * 86400}
    if room:
        d[room] = time.time()
        save_json(FILE, d)
    return d


def at(place):
    return ("na " if norm(place).split(" ")[0].endswith("a") else "no ") + place


class Intercom:
    """Parte do agente que conversa com os outros aparelhos (usa self.others(), de calling.py)."""

    loudest = 0                  # som mais alto desde o último chamado, para o registro dizer se o microfone ouviu algo
    draft = None                 # recado pedido sem dizer qual: espera a próxima fala

    def place(self):
        return self.room or CFG["ha"]["area_padrao"]

    def elsewhere(self):
        """Os aparelhos dos outros cômodos: quem pede já está ouvindo os do próprio."""
        return [a for a in self.others() if not a.place() or norm(a.place()) != norm(self.place() or "")]

    def targets(self, place):
        """Aparelhos do cômodo; sem cômodo, todos os outros."""
        if not place:
            return self.elsewhere()
        p = norm(place)
        if p in ("computador", "pc"):
            return [a for a in self.others() if a is self.main]
        return [a for a in self.elsewhere() if a.place() and fuzz.ratio(p, norm(a.place())) >= 80]

    def page(self, who="", place="", message=""):
        """Anuncia nos outros aparelhos e fica esperando a resposta. Devolve o que contar a quem pediu."""
        there = self.targets(place)
        if not there:
            raise RuntimeError(self.away(place))
        me, here = self.person, self.place()
        if message:
            text = f"recado de {me}: {message.rstrip('.')}." if me else f"tem um recado: {message.rstrip('.')}."
        else:
            text = f"{me or 'alguém'} está te chamando" + (f" {at(here)}." if here else ".")
        text = f"{who}, {text}" if who else text[0].upper() + text[1:]
        for a in there:
            a.loudest = 0
        relay = {"from": self, "who": who, "until": time.time() + WAIT, "to": there}
        log(f"  [de {here or 'este PC'} para {', '.join(a.place() or 'este PC' for a in there)}: {'recado' if message else 'chamado'}]")
        for a in there:
            if not a.active and not a.muted:   # numa conversa em andamento, só dá o recado: a próxima fala não é a resposta
                a.active, a.guest, a.relay = True, time.time(), relay
            a.speaker.say(text)
            if a.ui:
                a.ui.show("alarm", "bell", text)
        where = at(there[0].place()) if len(there) == 1 and there[0].place() else "nos outros cômodos" if len(there) > 1 else "no computador"
        return " ".join(x for x in ("Dei o recado" if message else "Chamei", "" if message else who, where) if x) + "."

    def away(self, place):
        on = sorted({a.place() for a in self.elsewhere() if a.place()})
        if place and fuzz.ratio(norm(place), norm(self.place() or "")) >= 80:
            return f"Já estamos {at(self.place())}: quem está aí já me ouve."
        return (f"O meu aparelho {at(place).replace('na ', 'da ', 1).replace('no ', 'do ', 1)} está desligado ou sem conexão agora." if place else "Não estou em nenhum outro aparelho agora.") \
            + (f" Também estou {' e '.join(at(p) for p in on)}." if place and on else "")

    def where(self):
        """Para o contexto do modelo: em quais aparelhos ela está agora."""
        on = [a.place() or "computador principal" for a in self.elsewhere()]
        off = [r for r in seen() if r != self.room and norm(r) not in map(norm, on)]
        return (f"; você também está agora nos aparelhos de: {', '.join(on)}" if on else "; nenhum outro aparelho seu está ligado, só este") + (f"; seus aparelhos desligados: {', '.join(off)}" if off else "")

    def intercom(self, text, say):
        """Os pedidos claros, sem LLM. Devolve True se era um deles e há aparelho para atender."""
        d, self.draft = self.draft, None
        n = norm(text)
        if d and time.time() < d["until"]:     # a fala depois de "Qual é o recado?"
            if n in ("nada", "deixa", "deixa pra la", "esquece", "cancela", "nao"):
                say("Tudo bem.")
            else:
                say(self.page(d["who"], d["place"], text) if self.targets(d["place"]) else self.away(d["place"]))
            return True
        if any(self.request(t, say) for t in dict.fromkeys([text, *re.split(r"(?<=[.!?])\s+", text)])):
            return True                        # "Não, Alexa não. Fala na sala.": vale a frase que tem o pedido
        return False

    def request(self, text, say):
        n = norm(text)
        if ASK.search(n) and not re.search(r"\b(?:quem|alguem|o que|luz|tv)\b", n):     # "você está aí na sala?"
            place = ASK.search(n)["place"]
            if self.targets(place):
                say(f"Sim, também estou {at(self.targets(place)[0].place())}.")
                return True
            if any(fuzz.ratio(norm(r), place) >= 80 for r in seen()):
                say(f"Sim, estou {at(self.place())}." if norm(self.place() or "") == place else self.away(place))
                return True
        m = CALL.fullmatch(n) or TELL.fullmatch(n)
        blank = OPEN.fullmatch(n)              # "manda um recado para a Ana na sala": é para quem, e não o recado
        if blank and re.search(r"\b(?:que|para|pra)\b", blank["place"] or ""):
            blank = None
        m = blank or m
        if not m:
            return False
        g = m.groupdict()
        who, place = g.get("who") or g.get("who2") or "", g.get("place") or ""
        known = next((p for p in self.people.all if who and fuzz.ratio(norm(p), who) >= 80), None)
        if who in ("ele", "ela"):              # "chama ela na sala": a última pessoa citada
            talk = norm(" ".join(t[0]["content"] for t in self.llm.hist[-3:]))
            known = max((p for p in self.people.all if re.search(rf"\b{re.escape(norm(p))}\b", talk)), key=lambda p: talk.rfind(norm(p)), default=None)
            who = ""
        if who in NOBODY or not place and not known:
            return False                       # "me avisa que...", "chama um táxi": segue o caminho normal
        if not self.targets(place):
            if place and any(fuzz.ratio(norm(r), place) >= 80 for r in seen()):
                say(self.away(place))
                return True
            return False
        msg = g.get("msg") or ""
        if msg:                                # com os acentos de quem falou
            msg = " ".join(text.split()[-len(msg.split()):])
            msg = msg if g["how"].endswith("que") else f"é para {msg}"
        # "Chama a lista na sala": nome mal ouvido. O Whisper põe maiúscula em nomes; sem ela, chama sem dizer quem.
        if not known and who and not any(norm(w) == who and w.strip("\"'(")[:1].isupper() for w in text.split()):
            who = ""
        if blank:
            self.draft = {"who": known or who.capitalize(), "place": place, "until": time.time() + 40}
            say("Qual é o recado?")
            return True
        out = self.page(known or who.capitalize(), place, msg)
        self.llm.remember(text, out, [("ag_call", {"person": who, "place": place, "message": msg}, "ok")])
        say(out)
        return True

    def replied(self, text, say):
        """A resposta de quem foi chamado volta para quem chamou."""
        r = self.relay
        self.end_relay(r)
        say("Tá, avisei.")
        r["from"].speaker.say(f"{r['who'] or 'Responderam'}{' respondeu' if r['who'] else ''}{' ' + at(self.place()) if self.place() else ''}: {text.rstrip('.')}.")
        if r["from"].ui:
            r["from"].ui.show("alert", "bell", text)

    def end_relay(self, r):
        for a in r["to"]:
            if a.relay is r:
                a.relay = None
                if a is not self:
                    a.leave()

    def relay_late(self, now):
        """Ninguém respondeu: conta para quem chamou."""
        if (r := self.relay) and now > r["until"]:
            self.end_relay(r)
            self.leave()
            log(f"  [ninguém respondeu em {self.place() or 'este PC'}; som mais alto que o microfone captou: {self.loudest:.0f}]")
            r["from"].speaker.say(f"{r['who'] or 'Ninguém'}{' não' if r['who'] else ''} respondeu.")
