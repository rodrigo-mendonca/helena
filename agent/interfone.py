"""Uma assistente fala com a outra: "chama a Ana na sala" anuncia no aparelho da sala e traz a resposta de volta."""
import re, time
from rapidfuzz import fuzz
from .common import CFG, log, norm

WAIT = 25                        # segundos esperando a resposta de quem foi chamado
START = r"(?:(?:por favor|voce pode|pode|consegue) )*"
PLACE = r"(?:la )?(?:n[ao]s?|em) (?P<place>[\w ]+?)"
PERSON = r"(?:(?:para|pra) )?(?:[ao]|pr[ao]|ao) (?P<who>\w+)|(?:(?:para|pra) )?(?P<who2>(?!que\b|para\b|pra\b|pr[ao]\b|ao?\b|o\b|n[ao]s?\b|em\b|la\b)\w+)"
CALL = re.compile(rf"{START}cham(?:a|e|ar) (?:{PERSON})(?: {PLACE})?(?: (?:por favor|para mim|pra mim|para ca|pra ca))?")
TELL = re.compile(rf"{START}(?:avis(?:a|e|ar)|fal(?:a|e|ar)|diz|diga|dizer|da um recado|manda um recado)(?: (?:{PERSON}))?(?: {PLACE})? (?P<how>que|para|pra) (?P<msg>.+)")
NOBODY = {"mim", "me", "ele", "ela", "voce", "isso", "todos", "todo", "um", "uma"}


def at(place):
    return ("na " if norm(place).split(" ")[0].endswith("a") else "no ") + place


class Intercom:
    """Parte do agente que conversa com os outros aparelhos (usa self.others(), de calling.py)."""

    def place(self):
        return self.room or CFG["ha"]["area_padrao"]

    def targets(self, place):
        """Aparelhos do cômodo; sem cômodo, todos os outros."""
        if not place:
            return self.others()
        p = norm(place)
        if p in ("computador", "pc"):
            return [a for a in self.others() if a is self.main]
        return [a for a in self.others() if a.place() and fuzz.ratio(p, norm(a.place())) >= 80]

    def page(self, who="", place="", message=""):
        """Anuncia nos outros aparelhos e fica esperando a resposta. Devolve o que contar a quem pediu."""
        there = self.targets(place)
        if not there:
            on = sorted({a.place() for a in self.others() if a.place()})
            raise RuntimeError(f"Não há aparelho conectado {at(place) if place else 'em outro cômodo'}. Conectados: {', '.join(on) or 'nenhum'}.")
        if not who and not message:
            raise RuntimeError("Falta dizer quem chamar ou qual é o recado.")
        me, here = self.person, self.place()
        if message:
            text = f"recado de {me}: {message.rstrip('.')}." if me else f"tem um recado: {message.rstrip('.')}."
        else:
            text = f"{me or 'alguém'} está te chamando" + (f" {at(here)}." if here else ".")
        text = f"{who}, {text}" if who else text[0].upper() + text[1:]
        relay = {"from": self, "who": who, "until": time.time() + WAIT, "to": there}
        log(f"  [de {here or 'este PC'} para {', '.join(a.place() or 'este PC' for a in there)}: {'recado' if message else 'chamado'}]")
        for a in there:
            if not a.active and not a.muted:   # numa conversa em andamento, só dá o recado: a próxima fala não é a resposta
                a.active, a.guest, a.relay = True, time.time(), relay
            a.speaker.say(text)
            if a.ui:
                a.ui.show("alarm", "bell", text)
        where = at(there[0].place()) if len(there) == 1 and there[0].place() else "nos outros cômodos" if len(there) > 1 else "no computador"
        return (f"Dei o recado {where}" if message else f"Chamei {who} {where}") + "."

    def intercom(self, text, say):
        """Os pedidos claros, sem LLM. Devolve True se era um deles e há aparelho para atender."""
        n = norm(text)
        m = CALL.fullmatch(n) or TELL.fullmatch(n)
        if not m:
            return False
        g = m.groupdict()
        who, place = g.get("who") or g.get("who2") or "", g.get("place") or ""
        known = next((p for p in self.people.all if who and fuzz.ratio(norm(p), who) >= 80), None)
        if who in NOBODY or not place and not known or not self.targets(place):
            return False                       # "me avisa que...", "chama um táxi": segue o caminho normal
        msg = g.get("msg") or ""
        if msg:                                # com os acentos de quem falou
            msg = " ".join(text.split()[-len(msg.split()):])
            msg = msg if g["how"] == "que" else f"é para {msg}"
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
            r["from"].speaker.say(f"{r['who'] or 'Ninguém'}{' não' if r['who'] else ''} respondeu.")
