"""Quem está falando e quem ela pode atender. As regras ficam aqui, no código: o LLM não decide permissão."""
import re, threading, time
from rapidfuzz import fuzz
from .common import CFG, NeedConfirm, log, norm
from .mood import birthday
from .people import CERTAIN, FOLLOW, SHORT, parse_name

P = CFG.get("permissoes", {})
ADMIN, OK, WAIT = "administrador", "permitido", "bloqueado"
TRAIN = 10.0           # segundos de fala para conhecer bem uma voz
READING, SAME = 90, 0.3   # segundos esperando a próxima frase; semelhança mínima entre as frases lidas
ENDING = {norm(x) for x in CFG["ativacao"]["encerrar"]}
# Frases para aprender a voz: sem vírgula (uma pausa cortaria a frase), sem números e sem nada que pareça um comando.
# A primeira confirma quem está lendo. As duas últimas só entram se faltar fala.
COUNT, NUMBER = 5, "cinco"
LINES = ("Eu sou {} e esta é a minha voz de todos os dias.",
         "Hoje de manhã o cachorro do vizinho latiu muito no portão azul.",
         "Gosto de café quente com pão de queijo numa tarde de chuva.",
         "A janela da cozinha ficou aberta e o vento derrubou o vaso de flores.",
         "No domingo a minha família costuma almoçar junto e conversar bastante.",
         "Amanhã quero caminhar na praia e ouvir o barulho das ondas.",
         "O relógio antigo da minha avó ainda funciona muito bem.")
REFUSE = re.compile(r"\b(?:nao (?:quero|precisa|vou|te|interessa)|prefiro nao|deixa (?:pra la|para la)|depois|outra hora|cancela)\b")
WHO = r"(?:o |a |os |as |ao |para (?:o |a )?|pra (?:o |a )?|pro |do |da |de )?(?:(?:pessoa|usuari[oa]|voz) )?(?:(?:chamad[oa]|de nome|com o nome|do|da|de) )?(.+?)"
GRANT = re.compile(rf"(?:sim )?(?:eu )?(?:libera|libero|autorizo|permito|liberar|libere|autoriza|autorizar|autorize|permite|permitir|aceita|desbloqueia|desbloquear|"
                   rf"(?:voce )?pode (?:responder|atender|falar com|obedecer)|(?:(?:voce )?(?:pode|quero que voce|quero) )?(?:da|de|dar|dou|de a|da a) (?:a )?(?:permissao|acesso|autorizacao)) {WHO}(?: (?:(?:para|pra|a|de) )?(?:falar|usar|mandar|te|conversar|pedir)\b.*)?")
REVOKE = re.compile(rf"(?:bloqueia|bloquear|bloqueie|desautoriza|desautorizar|nao (?:libera|libero|autoriza|autorizo|permito|responda|responde|atenda|atende|obedeca|fala com)(?: mais)?|"
                    rf"(?:tira|tirar|tire|remove|remover|remova|cancela|retira|retire) (?:a |as )?(?:permissao|permissoes|autorizacao|acesso)|(?:tira|remove|remova) o acesso) {WHO}")
# Logo depois de alguém se apresentar, o administrador não precisa repetir o nome da pessoa.
GRANT_IT = re.compile(r"(?:sim )?(?:eu )?(?:autorizo|permito|libero|deixo|(?:(?:voce )?pode )?(?:dou|da|dar|de) (?:a )?(?:permissao|acesso)|pode|pode sim|(?:pode )?(?:atender?|responder?|liberar?|autorizar?|aceitar?)|"
                      r"(?:esta |ta )?(?:autorizad|liberad|permitid)[oa])(?: (?:ele|ela|sim|(?:para|pra|a) (?:ele|ela)))?(?: (?:falar|usar|conversar|mandar)\b.*)?")
# "dar permissão para ela": vale para a última pessoa que se apresentou, mesmo depois que a espera acabou.
HER = re.compile(r"\b(?:ele|ela|dele|dela)\b")
RENAME = re.compile(r"(?:pode )?(?:corri(?:ge|gir|ja|gi)|muda(?:r)?|mude|troca(?:r)?|troque|arruma(?:r)?|arrume) o nome (?:dele|dela|(?:do|da|de) (.+?)) (?:para|pra|por) (?:o |a )?(.+)")
HAS = re.compile(r"(?:voce )?(?:(?:ja )?deu (?:a )?(?:permissao|acesso) (?:para|pra|a|ao) (?:o |a )?|(?:o |a )?(?=.+ tem permissao))(.+?)(?: (?:ja )?tem permissao.*)?")
# Alguém dizendo quem é. Só a fala inteira conta, para não pegar "eu sou a favor de…" no meio de uma conversa.
INTRO = re.compile(r"(?:(?:oi|ola|nao|entao|ah|sim|bom|helena) )*(?:o )?(?:(?:meu|o meu) nome e|me chamo|(?:eu )?sou [oa]|aqui (?:quem fala )?e [oa]|quem (?:esta|ta) falando (?:agora )?e [oa]) (?:[oa] )?\w+(?: \w+){0,2}")
DENY_IT = re.compile(r"nao(?: (?:pode|autorizo|autoriza|permito|libero|libera|deixo|atende|atenda))?(?: (?:ele|ela))?")
PROMOTE = re.compile(rf"(?:torna|tornar|coloca|deixa|define|faz|promove) {WHO} (?:como |a |de )?administrador[a]?")
DEMOTE = re.compile(rf"(?:tira|tirar|remove|remover) {WHO} (?:de|como|dos) administrador(?:a|es)?")


def listing(names):
    return ", ".join(names[:-1]) + " e " + names[-1] if len(names) > 1 else "".join(names)


class Identity:
    """Parte do agente que cuida de pessoas (usa self.people, self.extras e self.fast)."""

    def init_identity(self):
        self.required = P.get("exigir", True)
        self.person = None       # quem está falando
        self.voice, self.sure, self.local = None, "nao", False
        self.sure_at = 0.0       # quando ela teve certeza, pela última vez, de quem fala
        self.naming = None       # conversa de apresentação: {"kind": nome|treino, "until", "voices", "tries"}
        self.asked = False       # já se apresentou ou recusou alguém nesta sessão
        self.greet = False       # primeira resposta da sessão ainda não usou o nome
        self.heard, self.unsure = [], 0
        self.text, self.todo = "", None
        self.awaiting = None     # (nome, prazo): pessoa esperando a voz do administrador
        self.recent = None       # (nome, quando): última pessoa que se apresentou ou foi recusada
        self.raw = ""
        self.told = set()        # quem já ouviu a recusa nesta sessão
        name = P.get("administrador", "")
        if name and not any(p.get("papel") == ADMIN for p in self.people.all.values()):
            self.people.entry(self.people.find(name) or name)["papel"] = ADMIN
            self.people.save()

    def reset_identity(self):
        self.person = self.extras.person = self.naming = self.awaiting = None
        self.asked, self.heard, self.unsure = False, [], 0
        self.told = set()

    # --- regras
    def role(self, name):
        return self.people.all.get(name, {}).get("papel", WAIT)

    def served(self, name):
        return bool(name) and (not self.required or self.role(name) in (ADMIN, OK))

    def admins(self):
        return [n for n in self.people.all if self.role(n) == ADMIN]

    def owner(self):
        """Administrador de quem ela sabe o nome, mas ainda não a voz."""
        return next((n for n in self.admins() if not self.people.all[n]["vozes"]), None)

    def denied(self, name=None):
        if self.ui:
            self.ui.show("denied", "denied", name or "Acesso negado")

    def is_admin(self, say, voice_only=False):
        """voice_only: dar permissão exige ouvir a voz do administrador; texto ou clique não bastam."""
        if self.local and voice_only:
            self.denied()
            say(f"Preciso ouvir a voz de {listing(self.admins())} para dar permissão.")
            return False
        boss = self.person and self.role(self.person) == ADMIN
        if self.local or boss and self.sure == "sim" and self.voice and self.people.score(self.person, self.voice) >= CERTAIN:
            return True
        if not boss:
            self.denied(self.person)
        say("Preciso ter certeza de que é você. Pode repetir com uma frase mais longa?"
            if boss else f"Só {listing(self.admins()) or 'o administrador'} pode fazer isso.")
        return False

    def stranger(self, voice, n=""):
        """Durante a conversa com alguém, outra voz (visita, TV) que não chamou pelo nome dela."""
        if not self.required or not voice or not self.person or INTRO.fullmatch(n) and parse_name(self.raw):
            return False
        name, sure = self.people.who(voice, self.person)
        out = sure == "nao" or sure == "sim" and not self.served(name) and name in self.told
        if out:
            log(f"  [outra voz na conversa, não atendi: {self.measure(voice)}]")   # sem o conteúdo
        return out

    def measure(self, voice):
        """Notas da voz contra cada pessoa, para o registro mostrar por que ela decidiu assim."""
        if not voice:
            return "voz curta demais"
        r = sorted(((self.people.score(x, voice), x) for x in self.people.all if self.people.all[x]["vozes"]), reverse=True)[:3]
        return f"{voice[1]:.1f}s, " + (", ".join(f"{x} {s:.2f}" for s, x in r) or "ninguém conhecido")

    def is_current(self, voice, sure):
        """A fala é mesmo de quem já conduz a conversa? Curta, precisa ao menos parecer com a voz da pessoa."""
        if sure == "sim" or not voice:
            return True
        s = self.people.score(self.person, voice)
        if sure != "talvez" or s < FOLLOW:
            return False
        # Frase maior: só se há pouco ela teve certeza, e se ninguém mais conhecido parece com esta voz.
        # O que é sensível (permissões) continua exigindo certeza, em outro lugar.
        others = max((self.people.score(x, voice) for x in self.people.all if x != self.person and self.people.all[x]["vozes"]), default=0)
        return voice[1] < SHORT or time.time() - self.sure_at < 60 and s - others >= 0.15

    def claims(self, n, voice, name, sure, say):
        """"Eu sou a Ana": quem fala diz que é outra pessoa. Só não vale se a voz for com certeza de quem já conhece."""
        new = parse_name(self.text) if INTRO.fullmatch(n) else None
        if not new or sure == "sim" and self.served(name) or self.owner():
            return False
        old = self.people.find(new)
        if old and old == self.person and sure != "talvez":
            self.denied(old)
            say(f"A sua voz não parece a de {old}. Se for você, repita com uma frase mais longa.")
            return True
        if old and old in (name, self.person):
            return False
        last = self.recent
        self.person = self.extras.person = None
        self.asked = True
        if not old and last and time.time() - last[1] < 120 and self.role(last[0]) == WAIT and self.known_seconds(last[0]) < 4 \
                and self.awaiting and (sure != "sim" or name == last[0]):
            log(f"  [nome corrigido: {last[0]} -> {new}]")          # acabou de se apresentar e o nome saiu errado
            self.people.rename(last[0], new)
            self.extras.renamed(last[0], new)
            self.people.learn(new, [voice] if voice else [])
            self.refuse(new, say, new=True)
        elif old and self.role(old) == WAIT and sure == "talvez" and name == old:
            self.refuse(old, say)
        elif old and self.served(old):         # dizer o nome não libera ninguém: a voz tem de bater
            self.denied(old)
            say(f"Oi! Ainda não reconheci a sua voz como a de {old}. Repita com uma frase mais longa.")
        else:
            self.register(new, [voice] if voice else [], say)
        return True

    # --- reconhecimento
    def recognize(self, voice):
        """Devolve (nome ou None, certeza) desta fala e atualiza quem conduz a conversa."""
        name, sure = self.people.who(voice, self.person)
        if sure == "sim" and self.served(name):
            if name != self.person:
                log(f"  [voz: {name}, {self.role(name)}]")
                self.greet = True
            self.person = name
        elif sure == "nao" and not self.required:
            self.person = self.person if voice and voice[1] < SHORT else None
        if not self.person and voice:          # guarda para quando a pessoa disser o nome
            self.heard = [v for v in self.heard if float(v[0] @ voice[0]) > 0.25][-4:] + [voice]
        self.extras.person = self.person
        if voice and self.person and sure == "sim" and name == self.person:
            self.sure_at = time.time()
            self.people.adapt(self.person, voice)
        return name if sure == "sim" else None, sure

    def gate(self, n, called, voice, say):
        """Só deixa passar quem tem permissão. Devolve True se pode atender."""
        name, sure = self.recognize(voice)
        self.sure = sure
        log(f"  [voz: {self.measure(voice)} -> {name or ('talvez ' + str(self.person) if sure == 'talvez' and self.person else sure)}]")
        if self.required and self.claims(n, voice, name, sure, say):
            return False
        if self.ui:
            who = name or (self.person if self.person and self.is_current(voice, sure) else None)
            self.ui.named(self.msg, who, self.served(who))
        if not self.required:
            if sure == "nao" and not self.person and not self.asked and called and not n:
                self.ask_name(say, voice)
                return False
            return True
        if self.person and self.served(self.person) and name in (None, self.person):
            if self.is_current(voice, sure):
                return True                    # fala curta ("sim", "confirmo") vale a de quem já conduz a conversa
            if sure == "talvez" or self.pending:
                say("Não reconheci bem a sua voz. Pode repetir?")
                return False
        if self.awaiting and not self.person and sure == "talvez" and (GRANT_IT.fullmatch(n) or GRANT.fullmatch(n)):
            say(f"Não tenho certeza de quem falou. {listing(self.admins())}, diga: Helena, eu dou permissão para {self.awaiting[0]}.")
            return False
        if name and self.person and name not in self.told:   # pessoa conhecida e sem permissão entrou na conversa: avisa uma vez
            self.refuse(name, say)
            return False
        if not called and (self.person or self.asked):
            log("  [ignorado: voz sem permissão]")
            return False
        if self.awaiting and time.time() < self.awaiting[1] and not self.person:
            # Já explicou que falta a permissão: "pode falar" aqui seria um convite para ser ignorado.
            say(f"{self.awaiting[0]} ainda não tem permissão. {listing(self.admins())}, se for você, pode falar.")
            return False
        if name:                               # conhece, mas não foi liberada
            self.refuse(name, say)
            return False
        if self.owner():
            # A primeira voz que ela ouve é a do administrador.
            self.asked = True
            self.train(self.owner(), [voice] if voice else [], say, todo=n and self.text)
            return False
        elif (sure == "talvez" or not voice) and self.unsure < 2:
            self.unsure += bool(n)            # na terceira, é alguém de voz parecida: pergunta o nome
            say("Não reconheci bem a sua voz. Pode repetir com uma frase mais longa?" if n else "Oi! Pode falar.")
            return False
        elif not n:
            say("Oi! Pode falar.")             # só "Helena" é pouco para dizer que é um estranho: decide na próxima fala
            return False
        elif not self.asked:
            self.ask_name(say, voice)
            return False
        else:
            self.denied()
            say("Ainda não tenho permissão para te atender.")
        if not (self.person and self.served(self.person)):   # ninguém autorizado na conversa: volta a esperar o nome
            self.active = False
            self.reset_identity()
        return False

    def refuse(self, name, say, new=False):
        """Avisa que não pode atender e fica um minuto esperando a voz do administrador."""
        self.asked = True
        me = self.awaiting = (name, time.time() + 60)
        self.recent = (name, time.time())
        self.told.add(name)
        self.denied(name)
        say((f"Ok, {name}, salvei o seu nome e a sua voz, mas" if new else f"Desculpe, {name},")
            + f" não posso atender suas solicitações. Preciso ouvir {listing(self.admins())} dar permissão.")

        def expire():
            if self.awaiting is me:
                self.awaiting = None
                if not self.person and not self.naming:
                    self.active = False
                    self.reset_identity()
                    log("[ninguém autorizou; voltei a esperar o nome]")
        t = threading.Timer(60, expire)
        t.daemon = True
        t.start()

    # --- apresentação
    def start(self, kind, voice=None, **more):
        self.naming = {"kind": kind, "until": time.time() + 40, "voices": [voice] if voice else [], "tries": 0, **more}

    def ask_name(self, say, voice):
        self.asked = True
        self.start("nome", voice)
        if re.search(r"\b(?:meu nome e|me chamo)\b", norm(self.text)) and (name := parse_name(self.text)):
            return self.register(name, self.naming["voices"], say)   # já se apresentou
        say("Olá! Ainda não te conheço. Qual é o seu nome?")

    def teach(self):
        """Pelo ícone: reaprende a voz do administrador. Quem está no computador tem autoridade para isso."""
        name = next(iter(self.admins()), None)
        if name:
            self.reset_identity()
            self.active = self.asked = True
            self.opened = time.time()
            self.train(name, [], self.speaker.say, replace=True, force=True)

    def train(self, name, voices, say, replace=False, todo=None, hello=None, anchor=(), force=False):
        """Pede para ler frases conhecidas: assim só entra na voz o que a pessoa leu, e não conversa solta ou TV.
        todo: pedido feito antes; é atendido no fim. anchor: falas que já são da pessoa. force: não compara com as outras vozes."""
        self.start("treino", name=name, replace=replace, todo=todo, seeds=list(voices), anchor=list(anchor), force=force,
                   lines=[x.format(name) for x in LINES], i=0, got="", parts=[], miss=0, other=0, aloud=not self.screen())
        self.naming["until"] = time.time() + READING
        N = self.naming
        hello = hello or f"Olá, {name}!"
        say(f"{hello} Para eu aprender a sua voz, " + (f"repita {NUMBER} frases comigo. A primeira é: {N['lines'][0]}" if N["aloud"] else
            f"leia em voz alta as {NUMBER} frases que vão aparecer na tela, uma de cada vez."))

    def screen(self):
        """A pessoa consegue ler na tela? Se a janela estiver fechada, abre."""
        if not self.ui:
            return False
        if not self.ui.clients and not self.people.dry and not self.gaming:
            from .system import open_ui
            open_ui()
            end = time.time() + 6
            while not self.ui.clients and time.time() < end:
                time.sleep(0.1)
        return bool(self.ui.clients)

    def introduce(self, text, voice, say):
        """Conduz a apresentação. Devolve True se a fala foi consumida."""
        N, n = self.naming, norm(text)
        if time.time() > N["until"]:
            self.naming, self.asked = None, False
            return False
        other, sure = self.people.who(voice)
        if sure == "sim" and self.served(other) and other != N.get("name"):
            if N["kind"] == "nome" and (len(N["voices"]) < 2 or INTRO.fullmatch(n)):
                self.naming = None             # era essa pessoa desde o começo: a próxima frase não é um nome
            return False                       # quem já tem permissão falou no meio: atende normalmente
        if self.ui and N.get("name"):
            self.ui.named(self.msg, N["name"], True)
        N["until"] = time.time() + 40
        if N["kind"] == "treino":
            return self.training(N, n, voice, say)
        if REFUSE.search(n):
            self.naming = None
            say("Tudo bem.")
            return True
        if voice:
            N["voices"].append(voice)
        name = parse_name(text)
        if not name or self.fast.match(text):
            N["tries"] += 1
            if N["tries"] >= 3:
                self.naming = None
                say("Não consegui entender. Podemos tentar depois.")
            else:
                say("Não entendi. Pode repetir só o seu nome?")
            return True
        self.register(name, N["voices"], say)
        return True

    def same_voice(self, N, voice, say):
        """Quem está lendo é quem começou, e não alguém que ela já conhece por outro nome."""
        if voice[1] < SHORT:                   # curta demais para comparar com segurança
            return True
        other, sure = self.people.who(voice)
        if sure == "sim" and other != N["name"] and not N["force"]:
            self.denied(other)
            say(f"Essa é a voz de {other}. Só {N['name']} pode ler as frases.")
            return False
        base = N["anchor"] or [v for v in N["voices"] + N["parts"] if v[1] >= SHORT]
        if not base or max(float(v[0] @ voice[0]) for v in base) >= SAME:
            return True
        N["other"] += 1
        if N["other"] >= 2 and not N["anchor"]:   # a primeira leitura é que era de outra pessoa: recomeça com esta
            N.update(voices=[], parts=[], got="", i=0, miss=0, other=0)
            say("A voz mudou, então vou começar de novo. " + (f"Repita: {N['lines'][0]}" if N["aloud"] else "Leia a primeira frase."))
        else:
            say(f"Essa voz parece de outra pessoa. Só {N['name']} deve ler.")
        return False

    def training(self, N, n, voice, say):
        """Uma fala durante a leitura. Só conta se for a frase pedida, lida sempre pela mesma pessoa."""
        N["until"] = time.time() + READING
        if REFUSE.search(n) and len(n.split()) <= 3 or n in ("para", "pare", "parar", "chega"):
            self.naming = None
            say("Tudo bem, fica para depois.")
            return True
        if norm(re.split(r"[.!?]+", self.text.strip(" .!?"))[-1]) in ENDING:   # "...do meu. Termina!"
            self.close(say)
            return True
        # "Não é o João, eu sou a Ana": a voz não pode ficar com o nome errado.
        m = re.search(r"\b(?:eu sou|meu nome [ée]|me chamo|aqui [ée])\b.*", self.text, re.I)
        said = parse_name(m[0]) if m else None
        if said and said.split()[0] in m[0] and fuzz.ratio(norm(said), norm(N["name"])) < 60 and norm(said) not in norm(N["name"]).split():
            self.naming, self.heard = None, []
            self.register(said, [voice] if voice else [], say)
            return True
        if re.search(rf"\bnao (?:e|sou) (?:o |a )?{re.escape(norm(N['name']))}\b", n):
            self.naming, self.heard = None, []
            self.asked = True
            self.start("nome")
            say("Desculpe! Então, qual é o seu nome?")
            return True
        line = N["lines"][N["i"]]
        again = lambda start: say(f"{start} {line}" if N["aloud"] else start)
        if not n or re.fullmatch(r"(?:pode )?(?:repet\w+|como|o que|qual(?: e)?(?: a)? frase|nao (?:entendi|ouvi|estou vendo|vejo|enxergo|consigo ler)(?: \w+){0,3}|le (?:para|pra) mim)", n):
            N["aloud"] = N["aloud"] or bool(n)     # não consegue ler: ela passa a ditar
            again("Repita comigo:" if N["aloud"] else "Leia em voz alta a frase que está na tela.")
            return True
        goal, whole = norm(line), f"{N['got']} {n}".strip()
        match = lambda x: fuzz.ratio(x, goal) >= 72 and len(x) >= 0.8 * len(goal)
        full = match(n)
        done = full or match(whole)
        part = not done and len(n.split()) >= 2 and len(n) < len(goal) and fuzz.partial_ratio(n, goal) >= 80
        if not done and not part and N["i"] and len(n) > 5 and fuzz.partial_ratio(n, norm(N["lines"][N["i"] - 1])) >= 85:
            return True                        # resto da frase anterior
        if not done and not part:
            N["miss"] += 1
            if N["miss"] >= 6:
                self.naming, self.asked = None, False
                say("Não consegui ouvir bem as frases. Quando quiser tentar de novo, me chame.")
            elif N["miss"] == 1 or N["miss"] == 4:
                again("Essa não é a frase. Repita:" if N["aloud"] else "Só preciso da frase que está na tela. Pode ler em voz alta?")
            elif N["miss"] == 2:               # talvez não esteja vendo a tela
                say(f"Repita comigo: {line}")
            return True
        if voice and not self.same_voice(N, voice, say):
            return True
        if full:
            N["parts"] = []
        N["parts"] += [voice] if voice else []
        if part:                               # parou para respirar no meio da frase
            N["got"] = whole
            if N["aloud"]:
                say("Continue.")
            return True
        N["voices"] += N["parts"]
        N.update(i=N["i"] + 1, got="", parts=[], miss=0, other=0)
        enough = sum(v[1] for v in N["voices"]) >= TRAIN
        if N["i"] < COUNT or not enough and N["i"] < len(N["lines"]):
            left = COUNT - N["i"]
            start = "Mais uma." if left < 1 else "Última." if left == 1 else ("Isso!", "Muito bem.", "Ótimo.")[N["i"] % 3]
            say(f"{start} {N['lines'][N['i']]}" if N["aloud"] else start)
            return True
        if not enough:
            self.naming, self.asked = None, False
            say("Ouvi as frases, mas o som ficou curto demais. Me chame para tentar de novo, um pouco mais devagar.")
            return True
        # "Helena" e o que veio antes só entram se forem da mesma voz que leu.
        mean = sum(v[0] * v[1] for v in N["voices"])
        mean = mean / float(mean @ mean) ** .5
        N["voices"] += [v for v in N["seeds"] + N["anchor"] if float(v[0] @ mean) >= SAME]
        name = N["name"]
        if N["replace"]:
            self.people.entry(name)["vozes"] = []
        self.people.learn(name, N["voices"])
        self.naming, self.heard = None, []
        self.person = self.extras.person = name
        self.greet, self.sure = False, "sim"
        log(f"  [voz registrada: {name}, {self.role(name)}]")
        if self.ui:
            self.ui.show("granted", "unlock", name)
        say(f"Pronto, {name}, já conheço a sua voz" + (" e você é administrador" if self.role(name) == ADMIN else "")
            + ("." if N.get("todo") else ". Em que posso ajudar?"))
        self.todo = N.get("todo")
        return True

    def known_seconds(self, name):
        return sum(x["s"] for x in self.people.all[name]["vozes"])

    def misheard(self, name, voices):
        """"Túlia" com a voz parecida com a da Júlia é a Júlia. Só vale entre quem não tem permissão: um engano não libera ninguém."""
        close = [x for x, p in self.people.all.items() if self.role(x) == WAIT and p["vozes"] and fuzz.ratio(norm(x), norm(name)) >= 65
                 and any(self.people.score(x, v) >= 0.25 for v in voices)]
        if len(close) == 1:
            log(f"  [nome parecido: {name} -> {close[0]}]")
            return close[0]

    def register(self, name, voices, say):
        old = self.people.find(name) or self.misheard(name, voices)
        ids = {id(v[0]) for v in voices}
        voices = voices + [v for v in self.heard if id(v[0]) not in ids]
        if old and old == self.owner():
            return self.train(old, voices, say)
        if old and (self.role(old) == ADMIN or self.known_seconds(old) >= TRAIN):   # nunca soma outra voz a quem já conhece bem
            self.start("nome")
            self.naming["voices"] = voices
            return say(f"Já conheço {old}, e a sua voz não parece a mesma. Como mais posso te chamar?")
        self.naming, self.heard = None, []
        if old:                                # conhecia pouco esta voz: recomeça e perde a permissão até ser confirmada
            self.people.entry(old).update(vozes=[], papel=WAIT)
        name = old or name
        self.people.learn(name, voices)
        log(f"  [pessoa salva: {name}, {self.role(name)}]")
        if self.ui:
            self.ui.named(self.msg, name, self.served(name))
        if self.required:
            self.refuse(name, say, new=True)
        else:
            self.person = self.extras.person = name
            say(f"Ok, {name}, registrei o seu nome. Em que posso ajudar?")

    def granted(self, names, say):
        """Depois de liberar: se a voz ainda é pouco conhecida e a pessoa está aqui, termina de aprender."""
        here = self.awaiting[0] if self.awaiting and time.time() < self.awaiting[1] else None
        self.awaiting = None
        if here in names and self.known_seconds(here) < TRAIN:
            import numpy as np
            seeds = [(np.array(x["v"], np.float32), x["s"]) for x in self.people.all[here]["vozes"]]
            self.train(here, [], say, replace=True, anchor=[v for v in seeds if v[1] >= SHORT] or seeds,
                       hello=f"Certo, {self.person}, permissão dada. {here}, agora é com você.")
        else:
            say(f"Certo, {self.person}, agora posso atender {listing(names)}.")

    # --- pedidos sobre pessoas
    def match(self, text):
        """Nomes citados -> (conhecidos, desconhecidos)."""
        known, unknown = [], []
        for part in re.split(r" e (?:o |a )?", text):
            best = max(self.people.all, key=lambda p: fuzz.ratio(norm(p), part), default=None)
            (known.append(best) if best and fuzz.ratio(norm(best), part) >= 80 else unknown.append(part))
        return known, unknown

    def birthday_of(self, name):
        return self.people.all.get(name, {}).get("aniversario") == time.strftime("%m-%d")

    def set_role(self, names, role):
        before = [self.role(x) for x in names]
        for x in names:
            self.people.entry(x)["papel"] = role
        self.people.save()
        if self.ui and role in (OK, ADMIN) and ADMIN not in before:   # deixar de ser administrador não é festa
            self.ui.show("granted", "unlock", listing(names))
        elif self.ui and role == WAIT:
            self.ui.show("revoked", "lock", listing(names))
        log(f"  [permissão: {listing(names)} -> {role}]")

    def permissions(self, n, say):
        m = RENAME.fullmatch(n)
        if m and (m[1] or self.recent):
            who = self.match(m[1])[0][:1] if m[1] else [self.recent[0]]
            who, new = who[0] if who else None, parse_name("me chamo " + re.split(r"\b(?:para|pra|por)\s+(?:[oa]\s+)?", self.text, flags=re.I)[-1])
            if not who or who not in self.people.all or not new:
                say("Não sei de quem é o nome. Diga, por exemplo: muda o nome da Ana para Aninha.")
            elif self.is_admin(say):
                if self.people.find(new) and self.people.find(new) != who:
                    say(f"Já conheço outra pessoa chamada {new}.")
                else:
                    self.people.rename(who, new)
                    self.extras.renamed(who, new)
                    if self.person == who:
                        self.person = self.extras.person = new
                    self.recent = (new, time.time())
                    if self.awaiting:
                        self.awaiting = (new, self.awaiting[1])
                    say(f"Certo, mudei o nome de {who} para {new}.")
            return True
        if (m := HAS.fullmatch(n)) and (who := [self.recent[0]] if HER.fullmatch(m[1]) and self.recent else self.match(m[1])[0]):
            say(" ".join(f"{x} {'já tem' if self.served(x) else 'ainda não tem'} permissão." for x in who))
            return True
        if not self.awaiting and self.recent and time.time() - self.recent[1] < 600 and self.recent[0] in self.people.all \
                and HER.search(n) and GRANT_IT.fullmatch(n):
            self.awaiting = (self.recent[0], time.time() + 60)
        if self.awaiting and time.time() < self.awaiting[1]:
            who = self.awaiting[0]
            if GRANT_IT.fullmatch(n):
                if self.is_admin(say, voice_only=True):
                    self.set_role([who], OK)
                    self.granted([who], say)
                return True
            if DENY_IT.fullmatch(n) and self.is_admin(say):
                self.awaiting = None
                say(f"Certo, não vou atender {who}.")
                return True
        # "blocaia Maria": o Whisper erra o verbo, mas o nome é de alguém conhecido.
        first, _, rest = n.partition(" ")
        if fuzz.ratio(first, "bloqueia") >= 65 and self.match(re.sub(r"^(?:o|a) ", "", rest))[0]:
            n = "bloqueia " + rest
        for rx, role in ((PROMOTE, ADMIN), (DEMOTE, OK), (GRANT, OK), (REVOKE, WAIT)):
            m = rx.fullmatch(n)
            if not m:
                continue
            known, unknown = self.match(m[1])
            if not known and not self.fast.match(n):
                say(f"Não conheço {m[1].title()}. A pessoa precisa falar comigo primeiro.")
                return True
            if not known:                      # "bloqueia o computador", "libera a tomada": não é sobre pessoas
                return False
            if not self.is_admin(say, voice_only=role != WAIT and rx is not DEMOTE):
                return True
            keep = [a for a in self.admins() if a not in known]
            if role != ADMIN and not keep:
                say("Não posso: ficaria sem nenhum administrador." if rx is not GRANT else f"{listing(known)} já é administrador.")
                return True
            if rx is GRANT:
                known = [x for x in known if self.role(x) != ADMIN] or known
                role_of = [x for x in known if self.role(x) != ADMIN]
                if role_of:
                    self.set_role(role_of, OK)
                    if not unknown:
                        self.granted(role_of, say)
                        return True
            else:
                self.set_role(known, role)
            say({"PROMOTE": f"Certo, {listing(known)} agora é administrador.", "DEMOTE": f"Certo, {listing(known)} não é mais administrador.",
                 "GRANT": f"Certo, agora posso atender {listing(known)}.", "REVOKE": f"Certo, não vou mais atender {listing(known)}."}[
                {PROMOTE: "PROMOTE", DEMOTE: "DEMOTE", GRANT: "GRANT", REVOKE: "REVOKE"}[rx]]
                + (f" Mas não conheço {listing(unknown)}." if unknown else ""))
            return True
        if re.fullmatch(r"(?:quem|quais pessoas) (?:tem permissao|esta autorizad[oa]|voce pode (?:atender|responder)|pode (?:falar com voce|te usar|mandar em voce)|e (?:o )?administrador)", n):
            ok, wait = [x for x in self.people.all if self.role(x) == OK], [x for x in self.people.all if self.role(x) == WAIT]
            say(f"{listing(self.admins())} é administrador." + (f" Também atendo {listing(ok)}." if ok else "")
                + (f" Sem permissão: {listing(wait)}." if wait else ""))
            return True
        if re.search(r"\b(?:permissao|autoriza\w*)\b", n) and re.search(r"\b(?:da|dar|dou|de|tira|tirar|remove|autoriza\w*)\b", n) and not self.fast.match(n):
            say("Não entendi de quem é a permissão. Diga, por exemplo: dou permissão para a Ana.")   # nunca o LLM: ele diria que já deu
            return True
        return False

    def about_people(self, text, say):
        """Perguntas e pedidos sobre as pessoas conhecidas. Devolve True se respondeu."""
        n = norm(text)
        if self.permissions(n, say):
            return True
        if re.fullmatch(r"(?:voce )?(?:sabe )?(?:quem (?:eu sou|sou eu|esta falando|ta falando)|qual (?:e )?o meu nome|voce me conhece|me conhece)", n):
            say(f"Você é {self.person}." if self.person and self.sure == "sim" else
                f"Acho que você é {self.person}, mas não tenho certeza." if self.person else "Ainda não reconheço a sua voz.")
        elif re.fullmatch(r"(?:quem|quais pessoas|quais vozes) voce (?:ja )?conhece", n):
            names = [x for x in self.people.all if self.people.all[x]["vozes"]]
            say(f"Conheço {listing(names)}." if names else "Ainda não conheço a voz de ninguém.")
        elif m := re.fullmatch(r"(?:esquec[ea]|apag(?:a|ue)) (?:a minha voz|minha voz|quem eu sou|o meu nome|meu nome|a voz (?:do|da|de) (.+))", n):
            who = (self.match(m[1])[0] or [None])[0] if m[1] else self.person
            if not who:
                say("Não tenho essa voz guardada.")
            elif who == self.person and self.sure == "sim" or self.is_admin(say):
                def run():
                    self.people.forget(who, keep=self.role(who) == ADMIN)
                    self.extras.forgotten(who)
                    if self.person == who:
                        self.person = self.extras.person = None
                    return True, "ok"
                raise NeedConfirm(f"apagar a voz, as notas e a agenda de {who}", run)
        elif (day := birthday(n)) is not None:
            if not self.person or self.sure != "sim" and not self.local:
                say("Não reconheci bem a sua voz. Pode repetir com uma frase mais longa?")
            elif not day:
                say("Não entendi a data. Diga, por exemplo: meu aniversário é 5 de março.")
            else:
                self.people.all[self.person]["aniversario"] = day
                self.people.save()
                say(f"Anotado, {self.person}. Não vou esquecer.")
        elif self.person and (m := re.fullmatch(r"(?:oi |ola )?(?:eu )?sou (?:o|a) (.+)", n)) and norm(self.person) not in m[1] and self.match(m[1])[0]:
            say(f"Pela voz, você é {self.person}.")
        elif self.person and re.search(r"\bmeu nome (?:nao e|e|esta errado)\b|^(?:pode )?me cham(?:a|e|ar) de\b", n):
            new = parse_name(re.split(r"\b(?:é|e|de)\b", text, flags=re.I)[-1])
            if new and norm(new) == norm(self.person) and "nao" not in n.split():
                say(f"Eu sei, {self.person}.")
            elif not new or norm(new) == norm(self.person):
                say("Diga, por exemplo: me chama de João.")
            elif self.sure != "sim":
                say("Não reconheci bem a sua voz. Pode repetir com uma frase mais longa?")
            elif self.people.find(new):
                say(f"Já conheço outra pessoa chamada {new}. Escolha um apelido diferente.")
            else:
                self.people.rename(self.person, new)
                self.extras.renamed(self.person, new)
                self.person = self.extras.person = new
                say(f"Certo, {new}.")
        else:
            return False
        return True
