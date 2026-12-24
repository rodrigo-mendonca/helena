"""Lembretes e rotinas agendadas: na hora, ela chama a pessoa pelo nome, espera a resposta e só então conta o assunto."""
import re, time
from .common import CFG, log, norm
from .interfone import WAIT as REPLY, Intercom

WAIT, AGAIN = 20, (60, 300)      # segundos esperando a resposta; quando chama de novo (3 tentativas ao todo)
TALK = 15                        # falou com ela há menos que isto: ainda está ali
QUIET = 45                       # a sessão que ela mesma abriu se fecha depois deste silêncio
HERE = re.compile(r"(?:sim|oi|ola|opa|estou|to|tou|aqui|ja|pode|fala|fale|diga|diz|presente|claro|e ai|que foi|o que|qual|quem|manda|isso|ta|sou eu|eu|hum|uhum|aham|bom dia|boa tarde|boa noite)\b.*")
LATER = re.compile(r"\b(?:agora nao|depois|mais tarde|espera|ocupad[oa]|nao posso|nao da|daqui a|me chama em|em \w+ (?:minuto|hora)s?|outra hora)\b|^nao$")
VERB = re.compile(r"[a-z]{2,}(?:ar|er|ir)(?:-?(?:me|se|lo|la))?$|^por$")
NOUNS = {"jantar", "bar", "lugar", "celular", "mulher", "aluguer", "par", "ar", "mar", "elixir", "andar"}


def about(text):
    """"tirar o bolo" -> "de tirar o bolo"; "reunião com o João" -> "sobre reunião com o João"."""
    t = text.strip().rstrip(".!")
    t = t[:1].lower() + t[1:] if len(t) > 1 and not t[:2].isupper() else t
    for a, b in (("meu", "seu"), ("minha", "sua"), ("meus", "seus"), ("minhas", "suas")):
        t = re.sub(rf"\b{a}\b", b, t)
    first = norm(t).split(" ")[0]
    if re.match(r"(?:de|do|da|que|sobre)\b", norm(t)):
        return t
    return ("de " if VERB.search(first) and first not in NOUNS else "sobre ") + t


DOZE = CFG["ativacao"].get("inatividade_s", 15)     # 0: só encerra quando pedirem


class Calling(Intercom):
    recipe = None                # rotina pela metade (rotinas.py)
    opened = 0.0                 # quando chamaram pelo nome
    ring = None                  # chamado em andamento na casa: {"who", "until", "on"}; só na conversa principal

    def init_calling(self):
        self.calling = None      # {"who", "until"}: esperando a pessoa responder
        self.guest = None        # a sessão foi aberta por ela, e não pela pessoa
        self.last_voice = 0.0
        self.awake = 0.0         # última vez em que esta conversa fez algo: atendeu ou falou
        self.relay = None        # recado de outro aparelho, esperando a resposta daqui

    def due(self, who):
        return [x for x in self.extras.d["chamando"] if x["who"] == who and x["ringing"]]

    def others(self):
        """As outras conversas da casa (este PC e os aparelhos conectados)."""
        return [a for a in (self.main, *self.main.rooms.values()) if a is not self and (a is self.main or a.online())]

    def idle(self):
        """Cuida de quem não respondeu. Devolve True se esta conversa está livre para um novo chamado."""
        now, c = time.time(), self.calling
        self.doze(now)
        if self.speaker.now or self.busy or self.recording[0]:
            if c:
                c["until"] = now + WAIT        # o prazo só corre em silêncio
            if self.relay:
                self.relay["until"] = now + REPLY
            return False
        if c:
            if now > c["until"]:
                self.calling = None
                log(f"  [{c['who']} não respondeu]")
                self.leave()
            return False
        self.relay_late(now)
        if self.guest and self.active and now - max(self.last_voice, self.guest) > QUIET:
            self.leave()
        return True

    def doze(self, now):
        """Ninguém falou com ela por um tempo: encerra calada. A TV e a conversa dos outros não contam."""
        if self.busy or self.speaker.now or self.speaker.talking():
            self.awake = now
        quiet = now - max(self.awake, self.last_voice, self.opened)
        waiting = self.guest or self.calling or self.relay or self.draft and now < self.draft["until"] or self.recipe and now < self.recipe["until"] or self.pending and now < self.pending[1] \
            or self.naming and now < self.naming["until"] or self.awaiting and now < self.awaiting[1]
        # Alguém pode estar no meio da frase: espera acabar, até o dobro do prazo.
        if not DOZE or not self.active or waiting or quiet < DOZE or self.recording[0] and quiet < 2 * DOZE:
            return
        self.active, self.pending = False, None
        self.reset_identity()
        log(f"[{DOZE:.0f} s sem ninguém falar comigo; voltei a esperar o nome]")

    def summon(self):
        """A cada segundo, na conversa principal: chama, em todos os aparelhos, quem tem lembrete vencido.
        Um aparelho ocupado não segura os outros: ele entra no chamado assim que ficar livre."""
        E, now, everyone = self.extras, time.time(), [self, *self.others()]
        free = [a for a in everyone if a.idle()]
        chatting = lambda a: a.active and now - max(a.last_voice, a.opened) < TALK
        if self.ring:
            who = self.ring["who"]
            if now < self.ring["until"] and self.due(who):
                self.call_on([a for a in free if a not in self.ring["on"] and not chatting(a)], who, now)
                return
            if any(a.calling for a in everyone) and self.due(who):
                return                         # ainda esperando a resposta em algum
            self.ring = None
        if not free:
            return
        with E.lock:
            old = [x for x in E.d["chamando"] if now - x["t"] > 2 * 86400]
            ready = [x for x in E.d["chamando"] if x not in old and x["next"] and x["next"] <= now]
            if old:
                E.d["chamando"] = [x for x in E.d["chamando"] if x not in old]
            if not ready:
                return E.save() if old else None
            who = ready[0]["who"]
            mine = [x for x in ready if x["who"] == who]
            there = next((a for a in free if chatting(a) and a.person == who), None)
            on = [a for a in free if a is there or not chatting(a)]
            if not on:
                return                         # todos em conversa com outra pessoa: espera um segundo
            for x in mine:
                x["ringing"], x["tries"] = True, x["tries"] + 1
                x["next"] = now + WAIT + AGAIN[x["tries"] - 1] if x["tries"] <= len(AGAIN) else None   # depois disso, espera a pessoa falar com ela
            E.save()
        if who in self.people.all and not self.served(who):
            log(f"  [lembrete de {who} guardado: sem permissão]")
            return
        if self.icon:
            try:
                self.icon.notify(f"Tenho um lembrete para {who}.", "Lembrete")
            except Exception as e:
                log("Falha na notificação:", repr(e))
        if there and not any(x.get("commands") for x in mine):
            there.deliver(there.speaker.say, who, run=False)      # estão conversando neste instante: nem precisa perguntar
            return
        if all(a.muted for a in everyone):     # ela não ouviria a resposta
            self.deliver(self.speaker.say, who, run=False)
            return
        self.ring = {"who": who, "until": now + WAIT, "on": []}
        self.call_on(on, who, now)

    def call_on(self, devices, who, now):
        for a in devices:
            self.ring["on"].append(a)
            a.calling = {"who": who, "until": now + WAIT}
            if not a.active:
                a.active, a.guest = True, now
            a.speaker.say(f"{who}, você está aí?")
        if devices:
            log(f"  [chamando {who}: {', '.join(a.room or 'este PC' for a in devices)}]")

    def answered(self):
        """A pessoa respondeu aqui: os outros aparelhos param de chamar."""
        for a in self.others():
            if a.calling:
                a.calling = None
                a.speaker.stop()
                a.leave()

    def leave(self):
        """Fecha só a sessão que ela abriu sozinha."""
        if self.guest:
            self.guest, self.active = None, False
            self.reset_identity()
            log("[voltei a esperar o nome]")

    def answer(self, n, called, voice, say):
        """Resposta ao chamado. Devolve True se a fala terminou aqui; False se ainda há um pedido para atender."""
        who = self.calling["who"]
        known = bool(self.people.all.get(who, {}).get("vozes"))
        name, sure = (who, "sim") if voice is False or not known else self.people.who(voice, who)
        reply = bool(HERE.fullmatch(n)) and len(n.split()) <= 6 or not n and called
        if sure == "nao" or name not in (who, None):
            if reply and name and self.served(name):
                say(f"É um recado para {who}.")
                return True
            log("  [não é a voz de quem estou chamando]")
            return not called or reply         # um pedido com o nome dela segue o caminho normal
        if LATER.search(n):
            from .extras import DUR, NUM, spoken
            m = re.search(DUR, re.sub(r"\bmeia hora\b", "30 minutos", n))
            sec = (int(m["n"]) if m["n"].isdigit() else NUM[m["n"]]) * {"segundo": 1, "minuto": 60, "hora": 3600}[m["u"]] if m else 600
            with self.extras.lock:
                for x in self.due(who):
                    x.update(ringing=False, tries=0, next=time.time() + sec)
                self.extras.save()
            self.calling = None
            self.answered()
            say(f"Tudo bem, eu te chamo de novo em {spoken(sec)}.")
            return True
        if not reply and sure != "sim":
            return True                        # ruído ou conversa ao lado: continua esperando
        self.calling = None
        self.answered()
        self.person = self.extras.person = who
        self.sure, self.greet = sure, False
        self.deliver(say, who)
        return reply

    def deliver(self, say, who=None, run=True):
        """Conta os lembretes que estavam esperando. Devolve True se havia algum."""
        called, who = who is not None, who or self.person
        with self.extras.lock:
            items = self.due(who) if who else []
            if not items:
                return False
            self.extras.d["chamando"] = [x for x in self.extras.d["chamando"] if x not in items]
            self.extras.save()
        from .extras import when
        events = [x for x in items if x.get("event")]
        notes, tasks = [x for x in items if not x.get("commands") and not x.get("event")], [x for x in items if x.get("commands")]
        late = lambda x: f" Era para {when(x['t'])}." if time.time() - x["t"] > 420 else ""
        if self.ui:
            self.ui.show("alarm", "bell", "; ".join(x["text"] for x in items))
        for i, x in enumerate(events):
            say(("Você também tem " if i else "Você tem " if called and run else f"{who}, você tem ") + self.extras.reminder_of(x) + ".")
        for i, x in enumerate(notes):
            start = f"{who}, você pediu" if not run else "Você pediu" if called else f"{who}, antes que eu esqueça, você pediu"
            say((f"{start} para eu te lembrar " if not i else "Também pediu para te lembrar ") + about(x["text"]) + "." + late(x))
        for x in tasks:
            say(f"Está na hora da sua rotina: {x['text'].rstrip('.')}." + late(x))
            if run:
                steps = [s for c in x["commands"] for s in ((self.extras.routine(c) or {}).get("commands") or [c])]
                self.run_steps(steps, say, tell=True)
        return True
