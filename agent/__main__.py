import argparse, os, queue, random, re, threading, time, wave
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from rapidfuzz import fuzz
from .common import CFG, NeedConfirm, debug, log, norm
from .llm import is_command
from .access import Identity
from .calling import Calling
from .rotinas import Routines
from .fila import Own

YES = {"sim", "confirmo", "confirma", "confirmado"}
NAMES = [norm(n) for n in CFG["ativacao"]["nomes"]]
END = {norm(x) for x in CFG["ativacao"]["encerrar"]}
STOP = {"para", "pare", "cancela", "silencio", "chega", "nada", "deixa", "para de falar",
        "pa", "parar", "parou", "para ai", "para para", "espera", "espera ai", "calma", "quieta", "chega chega"}


# "Obrigado" sozinho encerra. Com um pedido junto ("obrigado, agora apaga a luz"), não.
HELLO = ("Oi{}, que bom te ouvir! Em que eu posso ajudar?", "Oi{}! Pode falar, tô te ouvindo.", "Oi{}, tudo bem? O que você precisa?")
THANKS = re.compile(r"(?:(?:ah|ok|okay|ta|ta bom|ta bem|ta certo|esta bem|esta bom|certo|beleza|perfeito|otimo|legal|entendi|tudo bem|isso|so isso|era isso|era so isso|nao|muito|muitissimo|entao|valeu) )*"
                    r"(?:(?:muito )?(?:obrigad[oa]|brigad[oa]|agradecid[oa])|valeu)(?: (?:mesmo|viu|demais|por enquanto|por tudo|pela ajuda|ta|tchau|valeu|muito obrigad[oa]))*")


# O Whisper aprendeu com legendas da internet e, em ruído, às vezes "ouve" isto. Já abriu um site sozinho.
SUBTITLES = re.compile(r"\bacesse o (?:nosso )?(?:site|canal)\b|\blegendas? (?:pela|por|da|e)\b.*\b(?:comunidade|amara|legenda\w*|transcri\w+)\b|\binscrev\w+(?: se)? (?:no|em nosso) canal\b|"
                       r"\bobrigad[oa] por assistir\b|\bamara org\b|\b(?:ative|ativem) o sininho\b|\bdeix\w+ (?:o )?seu like\b")


def phantom(n, voice):
    """Frase que ninguém disse: típica de legenda, ou com palavras demais para a voz que houve. voice: (assinatura, segundos) ou None se < 0,35 s."""
    return bool(SUBTITLES.search(n)) or len(n.split()) >= 4 and (not voice or len(n.split()) / voice[1] > 9)


def like(n, options):
    """Aceita pequenos erros de transcrição em palavras soltas ("seminar" por "terminar")."""
    return n in options or len(n) >= 6 and any(len(o) >= 6 and fuzz.ratio(n, o) >= 80 for o in options)


def split_name(text):
    """("Oi Helena, apaga a luz") -> (True, "apaga a luz"). O nome precisa estar no começo."""
    words = text.split()
    for i in range(min(3, len(words))):
        for n in NAMES:
            size = len(n.replace("-", " ").split())
            if fuzz.ratio(n, norm(" ".join(words[i:i + size]))) >= 80 and all(
                    norm(w) in ("oi", "ei", "hey", "ola", "o", "a", "ok", "e") for w in words[:i]):
                return True, " ".join(words[i + size:]).strip(" ,.!?")
    return False, text


# Frase que claramente continua: "apaga a luz do...". Espera o resto antes de agir.
OPEN_END = re.compile(r"\b(?:o|a|os|as|do|da|dos|das|de|no|na|nos|nas|em|e|para|pra|pro|com|um|uma|que|quando|por|ate|ou|se)$")
GHOSTS = {"obrigado", "obrigada", "muito obrigado", "oi", "claro", "ah", "e", "hum", "ta", "tchau tchau", "amem", "legendas"}


class Reopen(Exception):
    """O microfone precisa ser aberto de novo."""


class Agent(Routines, Calling, Identity):
    serving = Own()          # na conversa principal: quem fez o pedido que esta thread está atendendo

    def __init__(self, dry=False, mute=False):
        from . import deskdive, extras as exmod, pc as pcmod
        from .audio import Speaker
        from .fast import Fast
        from .ha import HA
        from .llm import LLM
        from .people import People
        from .webcam import Webcams
        self.ha = HA(dry)
        self.pc = pcmod.PC(None, dry)
        try:
            self.ha.known = self.ha.tools() if CFG["ha"]["url"] else []
        except Exception as e:
            log("Sem as ferramentas do Home Assistant:", repr(e))
        if CFG["ha"]["url"] and not (self.ha.known and self.ha.entities) and not dry:
            threading.Thread(target=self.wait_home, daemon=True).start()
        self.mine = [t for t in pcmod.TOOLS + exmod.TOOLS if deskdive.find() or t["function"]["name"] not in ("pc_deskdive", "pc_click_visual")]
        self.llm = LLM(self.ha, self.pc, self.ha.known + self.mine)
        self.ha.vision = self.llm
        self.people = People(dry=dry)
        self.extras = self.llm.extras = exmod.Extras(self.ha, self.people, self.announce, dry)
        self.llm.context = self.context
        self.pc.vision = self.llm
        self.fast = Fast(self.ha, self.pc)
        self.speaker = Speaker(mute)
        self.main, self.room, self.rooms = self, None, {}   # rooms: aparelhos em outros cômodos (rooms.py)
        self.wake_lock = threading.Lock()
        self.woke = (0.0, None, "")            # quem atendeu o último "Helena", e o que ouviu
        self.pc.webcams = Webcams(self)
        self.fresh()
        self.extras.summon = self.summon

        self.extras.page = lambda *a: (self.serving or self).page(*a)

    def fresh(self):
        """O que é próprio de cada conversa: a deste PC ou a de um aparelho em outro cômodo."""
        self.pending = None      # (ação, prazo)
        self.turn_id = 0
        self.hush = 0            # turno que a pessoa interrompeu: termina a ação, mas calado
        self.active = False      # sessão de voz aberta
        self.init_identity()
        self.init_calling()
        self.muted = False
        self.mic_name = ""       # microfone que está sendo usado
        self.sound = self.missed = 0.0   # último som captado; última fala sem o nome
        self.gaming = None       # None, "manual" ou "auto"
        self.busy = False
        self.icon = self.ui = None
        self.msg = 0             # fala que está sendo atendida, para a tela
        self.recording = [False]  # há uma fala sendo gravada agora
        self.mode_lock = threading.Lock()
        self.turn_lock = threading.RLock()     # um pedido por vez em cada conversa; entre elas, só o que é pesado tem fila (fila.py)

    # --- pessoas
    def context(self):
        now = time.localtime()
        from .fast import DIAS
        c = f"a pessoa está em: {self.room}; " if self.room else ""
        c += f"{DIAS[now.tm_wday]}, {time.strftime('%Y-%m-%d %H:%M', now)}; quem fala: {self.person or 'desconhecido'}"
        c += self.where()
        if self.person:
            notes = self.people.all.get(self.person, {}).get("notas")
            c += f"; notas: {' | '.join(notes)}" if notes else ""
        return f"[contexto: {c}]\n"

    # --- estado, avisos e modo jogo
    def state(self):
        return "mudo" if self.muted else "falando" if self.speaker.now else "pensando" if self.busy else \
            "ouvindo" if self.active else "jogo" if self.gaming else "espera"

    def announce(self, text, loud, room=None):
        """room: cômodo onde o timer foi pedido; toca só lá, se estiver conectado."""
        from .extras import quiet_now
        log("  [aviso]", text)
        there = [r for r in self.rooms.values() if r.online() and room in (None, r.room)]
        if loud or not quiet_now():
            for r in there:
                r.speaker.say(text)
        if self.ui:                            # aparece na tela mesmo no horário de silêncio
            self.ui.show("alarm" if loud else "alert", "bell" if loud else "warn", text)
        for r in there:
            if r.ui:
                r.ui.show("alarm" if loud else "alert", "bell" if loud else "warn", text)
        if self.icon:
            try:
                self.icon.notify(text, CFG["ativacao"]["nomes"][0])
            except Exception as e:
                log("Falha na notificação:", repr(e))
        if (loud or not quiet_now()) and not (room and there):
            self.speaker.say(text)

    def toggle_mic(self):
        self.muted = not self.muted
        log("[microfone desligado]" if self.muted else "[microfone ligado]")
        if self.muted:
            self.active, self.pending, self.naming = False, None, None

    def wait_home(self):
        """Abriu com o Home Assistant fora do ar: tenta de novo até ele voltar."""
        while not (self.ha.known and self.ha.entities):
            time.sleep(30)
            self.sync_home()

    def sync_home(self):
        """Relê os acessos do Home Assistant: o que você liberar lá vale sem reiniciar. Devolve True se mudou."""
        if not CFG["ha"]["url"]:
            return False
        try:
            if not self.ha.refresh():
                return False
            for a in {self, *self.rooms.values()}:
                if getattr(a, "llm", None):
                    a.llm.reload(self.ha.known + self.mine)
                a.fast.areas = {norm(e["area"]): e["area"] for e in self.ha.entities if e["area"]}
            log(f"[Home Assistant: acessos atualizados, {len(self.ha.known)} ferramentas, {len(self.ha.entities)} dispositivos]")
            return True
        except Exception as e:
            log("Falha ao reler o Home Assistant:", repr(e))
            return False

    def game_mode(self, on, how="manual"):
        with self.mode_lock:
            if bool(self.gaming) == on:
                return
            if on:
                self.gaming = how
                self.llm.keep = "30s"          # se precisar do LLM durante o jogo, devolve a memória logo
                self.llm.unload()
                self.speaker.light(True)
                self.speaker.say("Modo jogo ativado. Memória da placa liberada.")
            else:
                self.speaker.say("Saindo do modo jogo.")
                self.speaker.wait()
                self.speaker.light(False)
                self.llm.keep = "24h"
                self.llm.warm()
                self.gaming = None
                self.speaker.say("Pronto, voltei ao normal.")

    def quit(self):
        self.speaker.stop()
        if hasattr(self.speaker.engine, "close"):
            self.speaker.engine.close()
        os._exit(0)

    notice = threading.Timer(0, print)         # aviso de demora do pedido em andamento

    def handle(self, text, t0=None, called=False, voice=False):
        """called: a pessoa disse o nome, então pode ser um pedido novo.
        voice: assinatura da voz (None se curta demais); False em comandos por texto."""
        self.busy, self.last_voice = True, time.time()
        try:
            with self.turn_lock:
                self.extras.person, self.extras.room, self.extras.agent = self.person, self.room, self
                self.people.mic = self.room or ""
                self.main.serving = self       # a tela que mostra o que está sendo feito
                self.speaker.work(True)
                try:
                    return self._handle(text, t0, called, voice)
                finally:
                    self.main.serving = None
                    self.notice.cancel()
                    self.speaker.work(False)
                    self.pc.free()
        finally:
            self.busy = False

    def _handle(self, text, t0, called, voice):
        t0 = t0 or time.time()
        self.turn_id += 1
        me = self.turn_id
        cancelled = lambda: me != self.turn_id
        hushed = lambda: cancelled() or self.hush == me
        said = []
        self.speaker.on_first = lambda: log(f"  [primeira fala em {time.time() - t0:.2f}s]")

        def say(s):
            if not hushed():
                if self.greet and self.person and s in ("Pronto.", "Abrindo.", "Fechando.", "Feito.", "Bloqueado."):
                    s = f"{s[:-1]}, {self.person}."
                self.greet = False
                if s in ("Pronto.", "Feito."):  # sempre a mesma palavra soa como máquina
                    s = random.choice(("Prontinho.", "Pronto, tá feito.", "Claro, já fiz.", "Tá bom, feito.", "Prontinho, tudo certo."))
                log("  <", s)
                said.append(s)
                self.speaker.say(s)
        # Passou de 3 s sem dizer nada: avisa que está cuidando do pedido.
        busy = "Só um instantinho, estou olhando a câmera." if re.search(r"\b(?:foto|camera|imagem|web ?c[ah]\w*)\b", norm(text)) else "Só um instantinho, já estou vendo pra você."
        self.notice.cancel()
        self.notice = threading.Timer(3, lambda: said or say(busy))
        self.notice.daemon = True
        self.notice.start()
        named, text = split_name(text)
        called = called or named
        # O Whisper às vezes escreve "vinte e dois" como "20 e 2".
        text = re.sub(r"\b([2-9]0) (?:e|de) ([1-9])\b", lambda m: str(int(m[1]) + int(m[2])), text)
        self.msg = t0
        self.voice, self.local = voice or None, voice is False   # local: digitado neste computador
        n = norm(text)
        self.ha.trace.clear()
        self.pc.trace.clear()
        self.extras.trace.clear()
        try:
            self.text = text
            if self.calling and self.answer(n, called, voice, say):
                return said
            if self.relay and not called and n:
                self.replied(text, say)
                self.leave()
                return said
            if self.naming and not self.pending and self.introduce(text, voice, say):
                todo, self.todo = self.todo, None
                return said + self._handle(todo, t0, True, voice) if todo else said
            if not self.local and not self.gate(n, called, voice, say):
                return said
            if self.deliver(say) and not n:    # ficou um recado de quando a pessoa não respondeu
                return said
            if not n and called:               # só "Helena"
                party = self.person and self.birthday_of(self.person)
                say(f"Feliz aniversário, {self.person}! Em que eu posso te ajudar?" if party else random.choice(HELLO).format(f", {self.person}" if self.person else ""))
                self.greet = False
                return said
            if not self.pending and not self.about_a_routine(text):     # o corretor trocava "rotina" por "cortina"
                text, doubt = self.fast.fix(text)
                n = norm(text)
                if doubt:
                    self.pending = (lambda: (True, "\n" + doubt), time.time() + 20)
                    say(f"Não tenho certeza do que ouvi. Você quis dizer: {doubt}?")
                    return said
            self.pc.said = self.ha.said = self.extras.said = self.ha.talk = text
            self.ha.area = self.fast.area
            if self.pending:
                run, until = self.pending
                self.pending = None
                words = n.split()
                if time.time() < until and words and len(words) <= 4 and "nao" not in words \
                        and (words[0] in YES or like(n, {"confirmo"})):
                    ok, out = run()
                    if out.startswith("\n"):   # era uma dúvida de transcrição: agora executa o pedido
                        return self._handle(out.strip(), t0, True, voice)
                    log("  confirmado ->", out[:160])
                    reply = "Feito." if ok else "Não consegui."
                    self.llm.remember(text, reply, self.trace())
                    say(reply)
                    return said
                if not words or words[0] in ("nao", "cancela", "deixa", "para"):
                    say("Cancelado.")
                    return said
                if time.time() < until and not called:   # nunca trata a resposta como um novo comando
                    self.pending = (run, until)
                    say("Desculpa, não entendi. É só dizer confirmo ou não.")
                    return said
            if not n or n in STOP:
                return said
            if self.thanks(n):                 # digitado na tela
                self.close(say, "De nada")
                return said
            if n in ("modo jogo", "ativa modo jogo", "ativar modo jogo", "liga o modo jogo"):
                self.game_mode(True)
                return said
            if n in ("sair do modo jogo", "sai do modo jogo", "desativa modo jogo", "desativa o modo jogo",
                     "desliga o modo jogo", "encerra o modo jogo", "termina o modo jogo", "modo normal"):
                self.game_mode(False)
                return said
            if re.search(r"\b(?:confere|verifica|atualiza|ve|olha|mudei|liberei|testa)\b.*\b(?:acessos?|home assistant|ferramentas)\b", n) and "deskdive" not in n:
                new = self.main.sync_home()
                s = {t["function"]["name"] for t in self.ha.known}
                can = [w for k, w in (("script__alexa_comando", "tocar música nas Alexas"), ("script__falar_mensagem_personalizada", "falar pela Alexa"),
                                      ("script__camera_tirar_foto", "mostrar as câmeras"), ("vacuum__HassVacuumStart", "usar os aspiradores")) if k in s]
                say(("Atualizei. " if new else "Conferi, e está em dia. ") + "Consigo " + ", ".join(can[:-1]) + (" e " if can[1:] else "") + (can[-1] if can else "controlar a casa") + ".")
                return said
            if self.about_routines(text, say):
                return said
            if self.intercom(text, say):
                return said
            if self.about_people(text, say):
                return said
            if r := self.extras.routine(text):
                self.run_routine(r, say, cancelled)
                return said
            if re.fullmatch(r"(?:(?:ainda )?nao (?:deu certo|funcionou|tocou|foi|aconteceu nada)|(?:tenta|tente|faz|faca|pode tentar)(?: de novo| outra vez| novamente))(?: (?:tenta|tente|faz) (?:de novo|outra vez|novamente))?", n) \
                    and (again := self.llm.last_action()):
                log("  [repetindo a última ação]", *again)
                ok, out = (self.pc if again[0].startswith("pc_") else self.ha).call(*again)
                self.llm.remember(text, "Tentei de novo.", [(*again, out)])
                say("Tentei de novo agora. Deu certo?" if ok else "Tentei de novo, mas não foi aceito.")
                return said
            run = self.extras.fast(text) or self.fast.match(text)
            if run:
                log("  [rápido]")
                out = run()
                self.llm.remember(text, out or "Feito.", self.trace())
                if out:
                    say(out)
            else:
                log("  [LLM]")
                self.llm.turn(text, say, cancelled if is_command(text) else hushed, log)
                if self.llm.ended and not cancelled():
                    self.close(say)
        except NeedConfirm as c:
            if hushed():
                log("  [pergunta descartada: a pessoa já falou outra coisa]")
                return said
            self.pending = (c.run, time.time() + 20)
            say(f"Quer mesmo {c.what}? Diga confirmo ou não.")
        except Exception as e:
            log("  ERRO:", repr(e))
            say("Tive um problema com o modelo de linguagem. Pode repetir?" if "Ollama" in str(e) else "Tive um problema: " + str(e)[:120]
                if isinstance(e, RuntimeError) else "Tive um problema aqui dentro. Já anotei no registro.")
        return said

    def run_steps(self, steps, say, cancelled=lambda: False, tell=False):
        """Executa os comandos de uma rotina. tell: fala as respostas (previsão, notícias), não só "Pronto"."""
        log("  [rotina]", "; ".join(steps))
        failed, told = [], []
        def speak(x):
            told.append(x)
            say(x) if tell else log("   ", x)
        for s in steps:
            if cancelled():
                return
            try:
                self.pc.said = self.ha.said = self.extras.said = self.text = s
                asks = not is_command(s)       # "me fala a previsão": a resposta é o que a pessoa quer ouvir
                tell_it = (lambda x: (told.append(x), say(x))) if asks else speak
                if run := self.extras.calendar(s):
                    tell_it(run())
                elif run := self.fast.match(s):
                    if (out := run()) and asks:
                        tell_it(out)
                else:
                    self.llm.turn(s, tell_it, cancelled, log)
            except NeedConfirm as c:
                failed.append(f"{c.what} precisa ser pedido à parte")
            except Exception as e:
                log("  ERRO:", repr(e))
                failed.append(f"não consegui: {s}")
        self.llm.ended = False
        if failed or not (told and (tell or not is_command(steps[-1]))):
            say("Pronto." if not failed else "Fiz o resto, mas " + "; ".join(failed) + ".")

    def trace(self):
        return self.ha.trace + self.pc.trace + self.extras.trace

    def thanks(self, n):
        """Agradeceu e pronto. No meio de um cadastro, de um chamado ou de um recado, é só uma resposta."""
        return bool(THANKS.fullmatch(n)) and not (self.naming or self.calling or self.relay)

    def close(self, say, bye="Até mais"):
        self.pending, self.active = None, False
        say(f"{bye}, {self.person}." if self.person else f"{bye}.")
        self.reset_identity()
        self.calling = self.guest = self.relay = None
        log(f"[sessão encerrada; diga {CFG['ativacao']['nomes'][0]} para voltar]")

    def voice_loop(self):
        """Três etapas em paralelo: o microfone separa as falas, o Whisper transcreve, o executor age.
        Assim dá para falar o próximo comando enquanto o anterior ainda roda."""
        import numpy as np
        import sounddevice as sd
        from .audio import Ear, Echo, transcribe
        pool = ThreadPoolExecutor(2)
        A = CFG["ativacao"]
        mic, clips, jobs = queue.Queue(), queue.Queue(), queue.Queue()
        quiet_max = max(2, round(A["silencio_ms"] / 80))
        half = []                              # começo de uma frase ainda incompleta: [(texto, áudio, nome dito)]
        echo = None
        if CFG["audio"].get("cancelar_eco", True) and not self.speaker.mute and not self.room:
            try:
                echo = self.speaker.echo = Echo()
            except Exception as e:
                log("Cancelamento de eco indisponível:", repr(e)[:200])
        ears = Ear(self.speaker, echo)

        def ear(data, *_):
            item = ears.capture(np.frombuffer(bytes(data), np.int16))
            if item[0].any():
                self.sound = time.time()
            if not self.muted:
                mic.put(item)
                if self.ui:
                    x = (item[1] if item[1] is not None and item[2] else item[0]).astype(np.float32)
                    self.ui.mic = min(1.0, float(np.sqrt(np.mean(x * x))) / 3000)

        self.mic_in = mic                      # nos outros cômodos, o som chega pela rede
        speaking = self.recording

        def interrupt():
            self.turn_id += 1
            self.speaker.stop()
            self.speaker.set_hold(False)
            while not jobs.empty():
                jobs.get_nowait()

        def hear():
            self.people.mic = self.room or ""
            while True:
                try:
                    pcm, t0, over, barged = clips.get(timeout=0.25 if half else None)
                except queue.Empty:
                    if time.time() - half[0][1] > 2.2 and not speaking[0] and clips.empty():
                        rest, _, named, voice, t1 = half.pop()   # não continuou: age com o que tem
                        jobs.put((rest, t1, named, voice))
                    continue
                fresh = False
                try:
                    voice = pool.submit(self.people.embed, pcm) if self.active else None
                    text = transcribe(pcm)
                    named, rest = split_name(text)
                    self.raw = rest
                    n = norm(rest)
                    if norm(text) and not self.active and not named and time.time() - self.missed > 30:
                        self.missed = time.time()
                        where = f"{self.room}: " if self.room else ""
                        log(f"[{where}ouvi uma fala, mas não o meu nome]")   # sem o conteúdo
                    if not norm(text) or (not self.active and not named):
                        continue               # fora da sessão, nada é registrado nem executado
                    if not named and n not in STOP and (over and not barged or over and self.speaker.said(rest)):
                        debug("descartado por eco:", text)
                        continue               # é a própria voz saindo na caixa de som
                    if phantom(n, voice.result() if voice else self.people.embed(pcm)):
                        log("[ruído que parecia uma frase; ignorei]")
                        continue
                    if barged and over and not named and n in GHOSTS:
                        debug("descartado, palavra fantasma:", text)
                        continue               # o Whisper inventa isto a partir de restos de som
                    if voice and not named and not self.naming and self.stranger(voice.result(), n):
                        debug("descartado, outra voz:", text)
                        continue               # TV ou visita: nem interrompe a resposta
                    if named and not self.active and not self.first(rest):
                        continue               # outro aparelho por perto já atendeu
                    fresh = True
                    log(f"\n> {f'[{self.room}] ' if self.room else ''}{text}   [voz->texto {time.time() - t0:.2f}s]")
                    if self.ui:
                        self.ui.heard(t0, text)
                    if (like(n, END) or self.thanks(n)) and not (self.active and self.extras.routine(rest)):
                        interrupt()
                        self.close(self.speaker.say, "De nada" if self.thanks(n) else "Até mais")
                        continue
                    if named and not self.active:
                        self.opened, self.active = time.time(), True
                        log("[sessão aberta]")
                        threading.Thread(target=self.main.sync_home, daemon=True).start()
                    voice = voice.result() if voice else self.people.embed(pcm)
                    if half:                   # junta com o começo que ficou esperando
                        first, _, named0, v0, t1 = half.pop()
                        rest, named = f"{first.rstrip(' .,…')} {rest}".strip(), named or named0
                        voice = max((v for v in (v0, voice) if v), key=lambda v: v[1], default=None)
                        n = norm(rest)
                        log(f"  [frase completa] {rest}")
                        if self.ui:
                            self.ui.drop(t1)
                            self.ui.heard(t0, rest)
                    elif len(n.split()) > 1 and n not in STOP and not self.pending and not self.naming and not self.calling \
                            and OPEN_END.search(n):
                        half.append((rest, time.time(), named, voice, t0))
                        continue
                    if n in STOP and not self.pending:
                        self.recipe = None
                        interrupt()            # calar não exige permissão nem resposta
                        if not self.naming and not self.awaiting:
                            continue
                    self.hush = self.turn_id   # o pedido anterior termina, mas sem falar por cima
                    self.speaker.stop()
                    if barged and over and not named and len(n.split()) <= 2 and not self.pending \
                            and not self.naming and not self.calling and not self.fast.match(rest):
                        continue               # palavra solta por cima da fala: só queria silêncio
                    if n or named:
                        jobs.put((rest, t0, named, voice))
                except Exception as e:
                    log("Falha ao ouvir:", repr(e))
                    if self.active:
                        self.speaker.say("Desculpa, não consegui te entender. O reconhecimento de voz falhou.")
                finally:
                    if not fresh and barged:
                        self.speaker.resume()  # tosse, ruído ou eco: continua de onde parou
                    self.speaker.set_hold(False)

        def act():
            while True:
                self.handle(*jobs.get())

        for f in (hear, act):
            threading.Thread(target=f, daemon=True).start()
        first = True
        if self.room:
            return self._listen(sd, np, ear, mic, clips, ears, quiet_max, speaking, None)
        while True:                            # reabre o microfone se ele for desconectado
            try:
                self._listen(sd, np, ear, mic, clips, ears, quiet_max, speaking, first)
            except Reopen:
                self._reset_audio(sd)
                first = None
                continue
            except (sd.PortAudioError, SystemExit, queue.Empty) as e:
                log("Microfone indisponível; tentando de novo em 5 s:", str(e)[:150] or "sem áudio")
            first = False
            time.sleep(5)
            self._reset_audio(sd)

    def first(self, text=""):
        """Dois aparelhos ouviram o mesmo "Helena"? Só o primeiro responde. Pedidos diferentes são de pessoas diferentes."""
        m = self.main
        with m.wake_lock:
            t, who, heard = m.woke
            if time.time() - t < 2 and who is not self and not (norm(text) and norm(heard) and fuzz.partial_ratio(norm(text), norm(heard)) < 60):
                return False
            m.woke = (time.time(), self, text)
            return True

    def _reset_audio(self, sd):
        """Faz o PortAudio enxergar os dispositivos de agora. Nunca no meio de uma fala dela."""
        with self.speaker.cv:
            if not self.speaker.now and not self.speaker.ticking:
                sd._terminate()
                sd._initialize()

    def _listen(self, sd, np, ear, mic, clips, ears, quiet_max, speaking, first):
        from contextlib import nullcontext
        from .audio import FRAME, RATE, default_mic, device
        A = CFG["ativacao"]
        fixed = CFG["audio"]["microfone"]      # vazio: segue o padrão do Windows, mesmo que ele mude
        using, name = (None, self.room) if self.room else default_mic()
        name = fixed or name
        with nullcontext() if self.room else sd.RawInputStream(RATE, FRAME, dtype="int16", channels=1, device=device(fixed, "input"), callback=ear):
            if name != self.mic_name and not self.room:
                log("Microfone:", name or "padrão do Windows")
            self.mic_name, self.sound, checked = name, time.time(), time.time()
            if first is not None:
                log("Microfone de volta." if not first else f"Pronto. Diga '{A['nomes'][0]}' para começar e 'terminar' para encerrar a sessão. Ctrl+C fecha.")
            before, rec, still, run = deque(maxlen=4), None, 0, 0
            while True:
                try:
                    item = mic.get(timeout=5)
                except queue.Empty:
                    if self.muted or self.room:
                        rec = None
                        speaking[0] = False
                        continue
                    raise
                if not self.room and rec is None and time.time() - checked > 2 and not self.speaker.now:
                    checked = time.time()
                    if not fixed and default_mic()[0] not in (using, None):
                        raise Reopen
                    if checked - self.sound > 20 and not self.active:
                        raise Reopen           # só zeros: headset que desligou e voltou deixa a conexão antiga surda
                speaking[0] = rec is not None
                frame, voice = ears.speech(item)
                run = run + 1 if voice else 0
                if run >= 2 and self.active and item[2]:
                    self.speaker.duck()        # um pouco mais baixo enquanto confirma. Um estalo ou uma sílaba solta não mexe no volume
                if rec is None:
                    if voice:
                        rec, voiced, quiet, over, barged = [*before, frame], 1, 0, self.speaker.talking(), False
                    before.append(frame)
                    still += 1
                    if still % 60 == 0 and not voice:   # evita o detector viciar no silêncio
                        ears.reset()
                    continue
                rec.append(frame)
                before.append(frame)
                voiced, quiet = voiced + voice, 0 if voice else quiet + 1
                over = over or voice and self.speaker.talking()
                if self.active and not barged and voiced >= 3:
                    barged = True              # ~0,25 s de voz de verdade: cala e espera
                    if over:
                        rec = rec[-7:]         # descarta o eco gravado antes da pessoa falar
                    self.speaker.set_hold(True)
                    self.speaker.cut()
                if quiet >= quiet_max or len(rec) * 0.08 > A["max_fala_s"]:
                    debug(f"trecho {len(rec) * .08:.1f}s voz={voiced} sobre={over} corte={barged}") if self.active else None
                    if voiced >= 2:            # menos de 160 ms é estalo, não fala
                        clips.put((np.concatenate(rec).tobytes(), time.time() - quiet * 0.08, over, barged))
                    elif barged:
                        self.speaker.resume()
                        self.speaker.set_hold(False)
                    rec, still = None, 0
                    ears.reset()


def main():
    p = argparse.ArgumentParser(prog="agent")
    p.add_argument("--texto", action="append", help="envia um comando por texto (pode repetir)")
    p.add_argument("--wav", action="append", help="envia um WAV 16 kHz mono")
    p.add_argument("--simular", action="store_true", help="não executa ações, só mostra")
    p.add_argument("--mudo", action="store_true")
    p.add_argument("--inicio", action="store_true", help="aberto junto com o Windows: não abre a tela")
    a = p.parse_args()
    from . import system
    test = bool(a.texto or a.wav or a.simular)
    if not test and not system.single():
        log("A assistente já está aberta. Veja o ícone perto do relógio.")
        if not a.inicio and CFG.get("interface", {}).get("ativa", True):
            system.open_ui()
        return
    t = time.time()
    agent = Agent(a.simular, a.mudo)
    if not test:
        system.guard(agent)
    log("Carregando o modelo (a primeira vez de todas leva alguns minutos)...")
    from . import ollama, pesquisa, preparar
    from .audio import warm_stt
    if preparar.BRAIN and not preparar.DOCKER:
        ollama.ensure()
    warm_stt()
    try:
        agent.llm.warm()
        threading.Thread(target=pesquisa.server.ready, daemon=True).start()   # a primeira pesquisa não espera o MCP abrir
    except Exception as e:
        log("O modelo ainda não respondeu:", repr(e)[:200])
    log(f"Carregado em {time.time() - t:.1f}s: {len(agent.ha.entities)} dispositivos, {len(agent.pc.apps)} programas.")
    if a.texto or a.wav:
        from .audio import transcribe
        for x in a.texto or []:
            log(f"\n> {x}")
            agent.handle(x)
            agent.speaker.wait()
        for f in a.wav or []:
            with wave.open(f) as w:
                pcm = w.readframes(w.getnframes())
            t0 = time.time()
            text = transcribe(pcm)
            log(f"\n> {text}   [voz->texto {time.time() - t0:.2f}s]")
            agent.handle(text, t0)
            agent.speaker.wait()
        return
    if CFG.get("interface", {}).get("ativa", True):
        try:
            from . import ui
            agent.ui = ui.UI(agent, CFG["ativacao"]["nomes"][0])
            log("Tela:", ui.URL)
            if not test:
                from . import ilha
                ilha.start(agent.ui)
            if not test and not a.inicio and ui.C.get("abrir", True):
                system.open_ui()
        except Exception as e:
            log("Tela indisponível:", repr(e)[:200])
    if not test:
        try:
            if CFG.get("rede", {}).get("ativa"):
                from .rooms import Server
                agent.net = Server(agent)
        except Exception as e:
            log("Outros cômodos indisponíveis:", repr(e)[:200])
        try:
            agent.icon = system.tray(agent, CFG["ativacao"]["nomes"][0])
        except Exception as e:
            log("Ícone indisponível:", repr(e)[:200])
    threading.Thread(target=system.Watch(agent, log).loop, daemon=True).start()
    try:
        agent.voice_loop()
    except KeyboardInterrupt:
        log("Encerrado.")


if __name__ == "__main__":
    main()
