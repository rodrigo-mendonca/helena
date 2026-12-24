"""Rotinas por comando: "quando eu disser hora do cinema, apaga a luz da sala e abre a Netflix".

Onde cada uma fica depende do que ela faz:
- frase da pessoa, só com coisas da casa e cômodo definido: script no Home Assistant, que a assistente aciona;
- frase da pessoa com computador, pesquisa, fala, ação sensível ou "a luz daqui": fica neste PC, como habilidade salva;
- um acontecimento (porta abriu, anoiteceu, alguém chegou): automação no Home Assistant, que funciona com este PC desligado."""
import re, time
from .agenda import DAILY, HOUR, MIN, TIME, VERB as AT_VERB, WEEKDAYS, WEEKLY, value
from .common import CFG, NeedConfirm, Refused, env, log, norm
from .ha import ALEXA, PHOTO, SCRIPT

VERB = AT_VERB[:-1] + r"|põe|ponha|põem|lê|cham(?:a|e|ar)|mand(?:a|e|ar)|deix(?:a|e|ar)|prepar\w+|tranc(?:a|ar|que)|adicion\w+|minimiz\w+|maximiz\w+|reinici\w+|trav(?:a|ar|e)|ped(?:e|ir)|peça|dá|avis(?:a|e|ar)|abra|acorda|recolh\w+)"
AND = re.compile(rf"(?:[,.;]| e| depois| então)+ (?=(?:também )?{VERB}\b)", re.I)
YOU = r"(?:(?:então|aí|daí|é (?:para|pra)|eu quero que|quero que|(?:para|pra)|você|voce|vai) )*"
SAY = re.compile(r"^(?:.{0,40}?\b)?(?:quando|sempre que|toda vez que|se) (?:eu|alguém|a gente) (?:te )?(?:disser|dizer|falar|fala|digo|falo|gritar)(?: (?:a frase|a palavra|o comando|assim|que))?[\s:,]+(.+)$", re.I)
NAMED = re.compile(r"^(?:(?:por favor|quero que você|você pode|pode|eu quero|quero|vamos)[ ,]+)*(?:cri[ae]r?|faz(?:er)?|faça|salv[ae]r?|grav[ae]r?|mont[ae]r?|aprend[ae]r?|adicion[ae]r?|configur[ae]r?) (?:um|uma|o|a)(?: nov[oa])? "
                   r"(?:rotina|comando|skill?|eskil|habilidade|atalho)(?: (?:de voz|por voz|por comando))?\b[\s:,.]*(.*)$", re.I)
CALLED = re.compile(r"^(?:que se chama|chamad[oa](?: de)?|com o nome(?: de)?|de nome)[\s:]+(.+)$", re.I)
GONE = re.compile(r"(?:(?:por favor|pode) )?(?:apag(?:a|ue|ar)|delet(?:a|e|ar)|remov(?:e|a|er)|exclu(?:i|a|ir)|esquec(?:e|a|er)|cancel(?:a|e|ar)) (?:a|o) (?:rotina|comando|habilidade|skill?|automacao|atalho) (?:(?:chamad[oa]|de|do|da) )?(.+)")
LIST = re.compile(r"(?:me )?(?:quais|que|lista|liste|fala|mostra)(?: (?:sao|as|os|minhas|meus|quais))* (?:rotinas|comandos|habilidades|skills|automacoes)(?: (?:eu|voce|a gente|nos|tem|temos|tenho|conhece|sabe|salv\w+|cri\w+|estao|existem|ja|de voz))*")
RESERVED = {"sim", "nao", "confirmo", "confirma", "ok", "ta", "oi", "ola", "obrigado", "obrigada", "valeu", "cancela", "para", "pare", "chega", "terminar", "encerrar"}
COLORS = {"vermelho": "red", "vermelha": "red", "azul": "blue", "verde": "green", "amarelo": "yellow", "amarela": "yellow", "roxo": "purple", "roxa": "purple",
          "rosa": "pink", "laranja": "orange", "branco": "white", "branca": "white", "ciano": "cyan"}
STATES = {"open": ("on", "abrir"), "closed": ("off", "fechar"), "on": ("on", "ligar"), "off": ("off", "desligar"), "unlocked": ("unlocked", "destrancar"),
          "locked": ("locked", "trancar"), "detected": ("on", "perceber movimento"), "clear": ("off", "parar de perceber movimento")}
LOST = ["unavailable", "unknown"]     # sensor que caiu e voltou não é um acontecimento
WAITING = 40                    # segundos esperando a pessoa completar a rotina


def steps_of(text):
    """"apaga a luz da sala e abre a Netflix" -> dois comandos. None se não começa por uma ordem."""
    text = re.sub(rf"^{YOU}", "", text.strip(" ,.:;\"'“”"), flags=re.I)
    if not re.match(rf"(?:também )?{VERB}\b", text, re.I):
        return None
    return [s for p in AND.split(text) if (s := p.strip(" ,.;\"'“”"))][:10]


def parse(text):
    """{"phrases", "commands"} de um pedido para criar uma rotina por frase; o que faltar vem vazio. None se não é isso."""
    text = re.sub(r"\s+", " ", text).strip()
    if m := SAY.search(text):
        body = m[1].strip()
        if q := re.match(r"[\"“'](.+?)[\"”'][\s,.:]*(.*)$", body):
            phrase, rest = q[1], q[2]
        elif c := re.search(rf"[,.:;]+ (?={YOU}{VERB}\b)", body, re.I) or re.search(rf"(?<=\w) (?={YOU}{VERB}\b)", body, re.I):
            phrase, rest = body[:c.start()], body[c.end():]
        else:
            phrase, rest = body, ""
        phrases = [p.strip(" ,.!?;:\"'“”") for p in re.split(r" ou (?:então )?", phrase)]
        commands = steps_of(rest) if rest.strip(" ,.") else []
        return None if commands is None or len(phrase.split()) > 10 else {"phrases": [p for p in phrases if p], "commands": commands}
    if not (m := NAMED.match(text)):
        return None
    n = norm(text)
    if TIME.search(n) or DAILY.search(n) or WEEKDAYS.search(n) or WEEKLY.search(n) or re.search(r"\b(?:quando|sempre que|toda vez|se|assim que|agendada)\b", n):
        return None                            # com hora marcada é da agenda; "quando a porta abrir" é com o modelo
    rest = m[1].strip()
    if c := CALLED.match(rest):
        cut = re.search(rf"[\s,.:;]+(?:(?:que|para|pra|e|ela|ele|deve|vai)[\s,]+)*(?={VERB}\b)", c[1], re.I)
        name, todo = (c[1][:cut.start()], c[1][cut.end():]) if cut else (c[1], "")
        commands = steps_of(todo) if todo else []
        return None if commands is None or len(name.split()) > 6 else {"phrases": [name.strip(" ,.!?\"'“”")], "commands": commands}
    if not rest.strip(" .!?"):
        return {"phrases": [], "commands": []}
    commands = steps_of(re.sub(r"^(?:que|para|pra)[\s,]+", "", rest, flags=re.I))
    return {"phrases": [], "commands": commands} if commands else None


# "quando a porta do quintal abrir depois das dez da noite": sobre a frase sem acentos
EVENT = re.compile(r"^(?:(?:por favor|quero que|eu quero que|cri(?:a|e|ar) (?:uma |um )?(?:rotina|automacao|comando)(?: (?:que|para que|pra que|para|pra))?|faz(?: uma)? (?:rotina|automacao)(?: que)?) )*(?:quando|sempre que|toda vez que|assim que|se) (?:"
    r"(?P<sunset>anoitecer|escurecer|(?:o )?sol se por|for noite|ficar (?:de noite|escuro))|(?P<sunrise>amanhecer|clarear|(?:o )?sol nascer)|"
    r"(?:eu |a gente )?(?:(?P<leave>sair de casa)|(?P<arrive>(?:chegar|voltar) (?:em|para|pra|a) casa))|"
    r"(?:a |o )?(?P<what>(?:temperatura|umidade)(?: \w+){0,4}?) (?:(?:passar|subir|for maior|ficar acima|estiver acima)(?: de| que| do que)?|(?P<below>(?:cair|baixar|descer|for menor|ficar abaixo|estiver abaixo)(?: de| que| do que| para)?)) (?P<n>\d+(?: \d)?)(?: (?:graus?|por cento|%))?|"
    r"(?:a |o |as |os )?(?P<device>\w+(?: \w+){0,6}?) (?:(?P<open>abrir|for abert[oa])|(?P<closed>fechar|for fechad[oa])|(?P<on>ligar|acender|for (?:ligad|aces)[oa])|(?P<off>desligar|apagar|for (?:desligad|apagad)[oa])|"
    r"(?P<unlocked>destrancar|for destrancad[oa])|(?P<locked>trancar|for trancad[oa])|(?P<detected>detectar (?:movimento|alguem|presenca))))\b")
ONLY = re.compile(rf"^ (?P<k>depois|a partir|antes) (?:das|de|da|as) {HOUR}(?: horas?)?(?:{MIN})?(?: (?:da|de) (?P<p>manha|tarde|noite|madrugada))?(?!\w)")


def event(text):
    """("quando", comandos) de um acontecimento claro; None deixa o modelo interpretar."""
    n = norm(text)
    if not (m := EVENT.match(n)):
        return None
    g, end = m.groupdict(), m.end()
    if g["what"]:
        w = {"device": g["what"], "below" if g["below"] else "above": float(g["n"].replace(" ", "."))}
    elif g["device"]:
        w = {"device": g["device"], "state": next(k for k in STATES if g.get(k))}
    else:
        w = {"sun": "sunset" if g["sunset"] else "sunrise"} if g["sunset"] or g["sunrise"] else {"presence": "leave" if g["leave"] else "arrive"}
    if c := ONLY.match(n[end:]):
        h = value(c["h"]) + (12 if c["p"] in ("tarde", "noite") and value(c["h"]) < 12 else 0)
        minute = value(c["m"]) if c["m"] else 0
        if h > 23 or minute > 59:
            return None
        w["before" if c["k"] == "antes" else "after"] = f"{h:02}:{minute:02}"
        end += c.end()
    used, words = len(n[:end].split()), text.split()      # volta à frase original, com os acentos
    while used > 0 and words:
        used -= len(norm(words.pop(0)).split())
    todo = " ".join(words)
    commands = steps_of(todo)
    if not commands or re.search(r"\b(?:depois|antes|a partir|entre) (?:das|as|de|do)\b|\b(?:dias? ute?is|fim de semana|minutos?)\b", norm(todo)):
        return None
    return w, commands


class House:
    """Traduz o que ela faria pela voz em ações do Home Assistant, e cria ou apaga só o que é dela."""

    def __init__(self, ha):
        self.ha, self.ids, self.at = ha, {}, 0.0

    def load(self):
        """O registro diz qual entidade é cada dispositivo: apelido, nome e aparelho. Na dúvida entre duas, nenhuma."""
        if self.ids and time.time() - self.at < 600:
            return
        from .entrar_casa import Socket
        s = Socket(self.ha.base)
        try:
            s.login(env("HA_TOKEN"))
            seen = [k for k, v in s.ask(1, type="homeassistant/expose_entity/list")["exposed_entities"].items() if v.get("conversation")]
            reg = s.ask(2, type="config/entity_registry/get_entries", entity_ids=seen)
            states = {x["entity_id"]: x["attributes"].get("friendly_name") or "" for x in s.ask(3, type="get_states")}
            boxes = {d["id"]: d.get("name_by_user") or d.get("name") or "" for d in s.ask(4, type="config/device_registry/list")}
        finally:
            s.close()
        names = {}
        for i in seen:
            r = reg.get(i) or {}
            own, box = {r.get("name"), r.get("original_name"), states.get(i)}, boxes.get(r.get("device_id"), "")
            names[i] = {norm(x) for x in (*(r.get("aliases") or ()), *own, *(f"{box} {o}" for o in own if o and box)) if x}
        self.ids = {}
        for e in self.ha.entities:
            mine = [norm(x) for x in e["names"]]
            rank = sorted(((sum(n in names[i] for n in mine), i) for i in seen if i.split(".")[0] == e["domain"]), reverse=True)
            if rank and rank[0][0] and (len(rank) == 1 or rank[1][0] < rank[0][0]):
                self.ids[self.key(e)] = rank[0][1]
        self.people = {norm(v): k for k, v in states.items() if k.startswith("person.")}
        self.at = time.time()

    key = staticmethod(lambda e: (e["domain"], tuple(e["names"]), e["area"]))

    def targets(self, a, domains=()):
        """Entidades de uma chamada; None se alguma não for identificada com certeza."""
        as_set = lambda v: {v} if isinstance(v, str) else set(v or ())
        if a.get("floor"):
            return None
        kinds, classes, n = set(domains) or as_set(a.get("domain")), as_set(a.get("device_class")), norm(a.get("name") or "")
        if not n and not kinds and not classes:
            return None
        hit = [e for e in self.ha.entities if (not n or any(norm(x) == n for x in e["names"])) and (not kinds or e["domain"] in kinds)
               and (not classes or e["cls"] in classes) and (not a.get("area") or norm(e["area"]) == norm(a["area"]))]
        if not n:
            hit = [e for e in hit if e["domain"] not in ("sensor", "binary_sensor")]
        ids = [self.ids.get(self.key(e)) for e in hit]
        return hit, ids if ids and all(ids) else None

    def actions(self, calls):
        """Chamadas de ferramenta -> ações do Home Assistant. None se alguma não tiver tradução segura."""
        out = []
        for name, a in calls:
            if name.startswith(SCRIPT):
                if name == PHOTO:
                    return None
                out.append({"action": "script." + name.removeprefix(SCRIPT), "data": a})
                continue
            tool = name.split("__")[-1]
            only = {"HassClimateSetTemperature": ["climate"], "HassLightSet": ["light"], "HassSetPosition": ["cover"], "HassVacuumStart": ["vacuum"], "HassVacuumReturnToBase": ["vacuum"]}.get(tool) \
                or (["media_player"] if name.startswith("media_player__") else [])
            found = self.targets(a, only)
            if not found or not found[1]:
                return None
            by = {}
            for e, i in zip(*found):
                if e["domain"] == "cover" and e["cls"] in ("garage", "gate", "door"):
                    return None
                by.setdefault(e["domain"], []).append(i)
            for d, ids in by.items():
                act = self.service(tool, d, a)
                if not act:
                    return None
                out.append({"action": act[0], "target": {"entity_id": sorted(ids)}, **({"data": act[1]} if act[1] else {})})
        return [{**x, "continue_on_error": True} for x in out] or None     # um aparelho fora do ar não impede o resto

    @staticmethod
    def service(tool, d, a):
        if tool in ("HassTurnOn", "HassTurnOff"):
            on = tool.endswith("On")
            if d in ("light", "switch", "climate", "media_player"):
                return f"{d}.turn_{'on' if on else 'off'}", {}
            return {"cover": ("cover.open_cover" if on else "cover.close_cover", {}), "vacuum": ("vacuum.start" if on else "vacuum.return_to_base", {}),
                    "scene": ("scene.turn_on", {}) if on else None}.get(d)     # fechadura, alarme, válvula: nunca sozinha
        if tool == "HassClimateSetTemperature":
            return "climate.set_temperature", {"temperature": a["temperature"]}
        if tool == "HassSetPosition":
            return "cover.set_cover_position", {"position": a["position"]}
        if tool == "HassLightSet":
            color = norm(str(a.get("color") or ""))
            color = COLORS.get(color, color)
            if color and color not in COLORS.values():
                return None
            data = {k: v for k, v in (("brightness_pct", a.get("brightness")), ("color_temp_kelvin", a.get("temperature")), ("color_name", color)) if v not in (None, "")}
            return ("light.turn_on", data) if data else None
        if tool == "HassSetVolume":
            return "media_player.volume_set", {"volume_level": round(float(a["volume_level"]) / 100, 2)}
        if tool in ("HassMediaPlayerMute", "HassMediaPlayerUnmute"):
            return "media_player.volume_mute", {"is_volume_muted": tool.endswith("PlayerMute")}
        act = {"HassMediaPause": "media_player.media_pause", "HassMediaUnpause": "media_player.media_play", "HassMediaNext": "media_player.media_next_track",
               "HassMediaPrevious": "media_player.media_previous_track", "HassVacuumStart": "vacuum.start", "HassVacuumReturnToBase": "vacuum.return_to_base"}.get(tool)
        return (act, {}) if act else None

    def trigger(self, w, person=None):
        """(gatilho, condições, descrição falada) a partir do que o modelo entendeu."""
        if w.get("sun"):
            rise = w["sun"] == "sunrise"
            t, said = {"trigger": "sun", "event": w["sun"]}, "amanhecer" if rise else "anoitecer"
        elif w.get("presence"):
            who = self.people.get(norm(w.get("device") or person or "")) or next((i for n, i in self.people.items() if person and norm(person) in n.split()), None) \
                or (next(iter(self.people.values())) if len(self.people) == 1 and not w.get("device") else None)
            if not who:
                raise Refused("O Home Assistant não acompanha a localização dessa pessoa.")
            here = w["presence"] == "arrive"
            t = {"trigger": "state", "entity_id": who, **({"to": "home", "not_from": LOST} if here else {"from": "home", "not_to": LOST})}
            said = f"{w.get('device') or person or 'a pessoa'} {'chegar em' if here else 'sair de'} casa"
        elif w.get("device"):
            number = w.get("above") is not None or w.get("below") is not None
            kinds = ("sensor",) if number else ("binary_sensor", "lock", "cover", "light", "switch", "media_player", "climate", "vacuum")
            e = self.ha.find(w["device"], "", kinds)
            if not e or not self.ids.get(self.key(e)):
                raise RuntimeError(f"Não achei o sensor ou dispositivo {w['device']}. Pergunte à pessoa qual é.")
            t, called = {"entity_id": self.ids[self.key(e)]}, e["names"][-1]
            if number:
                t = {"trigger": "numeric_state", **t, **{k: float(w[k]) for k in ("above", "below") if w.get(k) is not None}}
                said = f"{called} " + " e ".join(f"{p} {float(w[k]):g}".replace(".", ",") for k, p in (("above", "passar de"), ("below", "ficar abaixo de")) if w.get(k) is not None)
            else:
                state = norm(str(w.get("state") or "")).replace(" ", "_")
                if state not in STATES:
                    raise RuntimeError("Faltou state: open, closed, on, off, detected, clear, locked ou unlocked.")
                to, verb = STATES[state]
                if e["domain"] == "cover":
                    to = {"on": "open", "off": "closed"}.get(to, to)
                t = {"trigger": "state", **t, **({"from": "off", "not_to": LOST} if to == "on" and e["domain"] in ("media_player", "climate") else {"to": to, "not_from": LOST})}
                said = f"{called} {verb}"
            if w.get("minutes"):
                t["for"] = {"minutes": int(w["minutes"])}
                said += f" e ficar assim por {int(w['minutes'])} minutos"
        elif re.fullmatch(r"\d{1,2}:\d{2}", str(w.get("time") or "")):
            t, said = {"trigger": "time", "at": w["time"].zfill(5) + ":00"}, f"for {w['time']}"
        else:
            raise RuntimeError("Faltou o que dispara a rotina: device com state, sun, presence ou time.")
        cond, more = [], {}
        for k, p in (("after", "depois das"), ("before", "antes das")):
            if re.fullmatch(r"\d{1,2}:\d{2}", str(w.get(k) or "")):
                more[k] = w[k].zfill(5) + ":00"
                said += f", {p} {w[k]}"
        if w.get("days") in ("weekdays", "weekend"):
            more["weekday"] = ["mon", "tue", "wed", "thu", "fri"] if w["days"] == "weekdays" else ["sat", "sun"]
            said += ", nos dias úteis" if w["days"] == "weekdays" else ", no fim de semana"
        if more:
            cond.append({"condition": "time", **more})
        return t, cond, said

    def create(self, kind, name, body, old=None):
        """Grava e devolve o id. Nunca escreve por cima de algo que não foi ela que criou."""
        slug = re.sub(r"\W+", "_", norm(name)).strip("_")[:40] or "rotina"
        i = old
        for k in range(1, 30):
            if i:
                break
            x = f"helena_{slug}" + (f"_{k}" if k > 1 else "")
            i = x if self.ha.http.get(self.url(kind, x)).status_code == 404 else None
        if not i:
            raise RuntimeError("Não consegui um nome livre no Home Assistant.")
        if not self.ha.dry:
            r = self.ha.http.post(self.url(kind, i), json=body)
            if r.status_code in (401, 403):
                raise RuntimeError("A minha chave do Home Assistant não permite criar rotinas. Ela precisa ser de um administrador.")
            if r.status_code != 200:
                raise RuntimeError("O Home Assistant não aceitou a rotina: " + r.text[:120])
        return i

    def url(self, kind, i):
        return f"{self.ha.base}/api/config/{kind}/config/{i}"

    def remove(self, kind, i):
        if not i.startswith("helena_"):
            raise RuntimeError("Essa não fui eu que criei; apague no Home Assistant.")
        if not self.ha.dry and (r := self.ha.http.delete(self.url(kind, i))).status_code not in (200, 404):
            raise RuntimeError(f"O Home Assistant não deixou apagar ({r.status_code}).")

    def run(self, i):
        if not self.ha.dry:
            self.ha.http.post(f"{self.ha.base}/api/services/script/{i}", json={}, timeout=20).raise_for_status()     # script apagado lá: dá erro, e ela faz pelos comandos


class Routines:
    """Parte do Agent que cria, lista, apaga e executa rotinas por voz."""
    recipe = None                # rotina pela metade: {"phrases", "commands", "until"}
    fresh_routine = ("", 0.0)    # a última criada: "e abre a Netflix" logo depois entra nela

    def house_of(self):
        if not hasattr(self.extras, "house"):
            self.extras.house = House(self.ha)
        return self.extras.house

    def about_a_routine(self, text):
        return bool(self.recipe or re.search(r"\b(?:rotinas?|automac\w+|habilidades?|skills?)\b", norm(text)) or parse(text) or event(text) or self.extras.routine_key(text))

    def about_routines(self, text, say):
        """Pedidos sobre rotinas que dispensam o modelo. Devolve True se a fala terminou aqui."""
        n, d = norm(text), self.recipe
        if d:
            self.recipe = None
            if time.time() < d["until"] and n not in ("deixa pra la", "esquece", "nao", "nada", "cancela"):
                if not d["phrases"] and len(n.split()) <= 8 and not parse(text):
                    phrase = re.sub(r"^(?:quando eu (?:disser|falar)|a frase (?:e|é|vai ser)|pode ser|vai ser|é)[\s:,]+", "", text.strip(), flags=re.I)
                    return self.compose([phrase.strip(" ,.!?\"'“”")], d["commands"], say)
                if d["phrases"] and (steps := steps_of(text)):
                    return self.compose(d["phrases"], steps, say)
            elif time.time() < d["until"]:
                say("Tudo bem, deixei para lá.")
                return True
        key, at = self.fresh_routine
        if time.time() - at < 20 and re.match(r"e\b", n) and (steps := steps_of(re.sub(r"^e[\s,]+", "", text.strip(), flags=re.I))) and key in self.extras.d["rotinas"]:
            r = self.extras.recipe(key)
            return self.compose(r["phrases"] or [key], r["commands"] + steps, say)
        if p := parse(text):
            return self.compose(p["phrases"], p["commands"], say)
        if e := event(text):
            try:
                say(self.save_routine(e[1][0], e[1], when=e[0]))
                return True
            except Refused as x:
                say(str(x))
                return True
            except NeedConfirm:
                raise
            except Exception as x:             # não achou o dispositivo pelo nome dito: o modelo procura
                log("  [rotina: passo para o modelo]", str(x)[:120])
        if LIST.fullmatch(n):
            say(self.extras.spoken_routines())
            return True
        if m := GONE.fullmatch(n):
            keys = [k] if (k := self.extras.routine_key(m[1])) else [k for k in self.extras.d["rotinas"] if set(m[1].split()) <= set(k.split())]
            if len(keys) == 1:
                self.extras.ag_routine("delete", keys[0])
                say(f"Apaguei a rotina {keys[0]}.")
            else:
                say(f"Tenho mais de uma assim: {'; '.join(keys[:4])}. Qual delas?" if keys else "Não achei essa rotina. " + self.extras.spoken_routines())
            return True
        return False

    def compose(self, phrases, commands, say):
        self.recipe = {"phrases": phrases, "commands": commands, "until": time.time() + WAITING}
        if not phrases:
            say("Certo. Que frase você vai dizer para eu fazer isso?" if commands else "Vamos lá. Que frase você vai dizer para ativar?")
        elif bad := next((p for p in phrases if norm(p) in RESERVED or len(norm(p)) < 3), None):
            self.recipe["phrases"] = []
            say(f"{bad.capitalize()} eu já uso para outra coisa. Que outra frase você quer?")
        elif not commands:
            say(f"E o que eu faço quando você disser {phrases[0]}?")
        else:
            self.recipe = None
            say(self.save_routine(phrases[0], commands, phrases))
        return True

    def rehearse(self, steps):
        """Descobre o que cada comando faria, sem fazer. Devolve (chamadas da casa ou None, ações que pedem confirmação, usa "a luz daqui")."""
        L, calls, risky, here, local = self.llm, [], [], False, False
        kept = L.hist, L.last, L.ended, L.skipped, L.who, self.text, self.pc.said
        traces = [(t, list(t.trace)) for t in (self.ha, self.pc, self.extras)]
        try:
            for s in steps:
                L.hist, got = [], []
                self.ha.taped = self.pc.taped = self.extras.taped = got
                self.pc.said = self.ha.said = self.extras.said = self.ha.talk = self.text = s
                try:
                    if self.extras.calendar(s):
                        local = True
                        continue
                    run = self.fast.match(s)
                    run() if run else L.turn(s, lambda *_: None, lambda: False, lambda *_: None)
                except NeedConfirm as c:
                    risky.append(c.what)
                    continue
                except Exception as e:
                    log("  [ensaio da rotina]", s, "->", str(e)[:100])
                local |= not got or any(k.startswith(("pc_", "ag_", "camera__")) for k, _ in got)
                calls += got
                for _, a in got:
                    where = next((str(a[k]) for k in ("area", "comodo", "device") if a.get(k)), "")
                    here |= bool(where) and norm(where.replace("_", " ")) not in norm(s) and not any(
                        norm(x) in norm(s) for x in [a.get("name") or ""] if x)
        finally:
            self.ha.taped = self.pc.taped = self.extras.taped = None
            L.hist, L.last, L.ended, L.skipped, L.who, self.text, self.pc.said = kept
            self.ha.said = self.extras.said = self.ha.talk = self.text
            for t, old in traces:
                t.trace[:] = old
        return (None if local or risky else calls), risky, here

    def save_routine(self, name, commands, phrases=(), when=None):
        """Guarda no lugar certo e devolve o que dizer. when: o acontecimento que dispara, para automações."""
        E, H = self.extras, self.house_of()
        key = E.routine_key(name) or re.sub(r"^(?:o|a|rotina) ", "", norm(name))
        old = E.recipe(key) or {}
        calls, risky, here = self.rehearse(commands)
        acts = None
        if calls and CFG["ha"]["url"]:
            try:
                H.load()
                acts = H.actions(calls)
            except Exception as e:
                log("  [rotina: sem o registro do Home Assistant]", repr(e)[:120])
        if when:
            return self.automate(key, commands, when, acts, risky, old)
        new, where = {"commands": commands, "phrases": list(phrases)}, "neste computador"
        if acts and not here:
            try:
                new["script"] = H.create("script", key, {"alias": f"{key.capitalize()} (Helena)", "description": "Criada por voz: " + "; ".join(commands), "sequence": acts, "mode": "single"}, old.get("script"))
                where = "no Home Assistant"
            except Exception as e:
                log("  [rotina fica neste PC]", str(e)[:160])
        self.forget_house({**old, "script": None if old.get("script") == new.get("script") else old.get("script")})
        with E.lock:
            E.d["rotinas"][key] = new
            E.save()
        self.fresh_routine = (key, time.time())
        log(f"  [rotina salva {where}: {key}] {'; '.join(commands)}")
        return f"Combinado, salvei {where}. Quando você disser {phrases[0] if phrases else key}, eu faço: {', '.join(commands)}." \
            + (f" Mas {risky[0]} você vai precisar pedir à parte, por segurança." if risky else "")

    def automate(self, key, commands, when, acts, risky, old):
        if risky:
            raise Refused(f"Por segurança, não crio rotina que faça isto sozinha: {risky[0]}.")
        if not acts:
            raise Refused("Sozinha, sem ninguém pedir, só consigo criar rotinas com dispositivos da casa. Computador, pesquisa e fala funcionam com uma frase de ativação ou com hora marcada.")
        H, E = self.house_of(), self.extras
        t, cond, said = H.trigger(when, self.person)
        if key == norm(commands[0]):           # sem nome dado: o acontecimento entra no nome, senão uma apagaria a outra
            key = norm(f"{commands[0]} quando {said}")
            old = E.recipe(key) or {}
        if any(t.get("entity_id") in (a.get("target") or {}).get("entity_id", ()) for a in acts):
            raise Refused("Essa rotina mexeria no mesmo dispositivo que a dispara, e ficaria se repetindo.")

        def make():
            i = H.create("automation", key, {"alias": f"{key.capitalize()} (Helena)", "description": f"Criada por voz: quando {said}, {'; '.join(commands)}", "triggers": [t], "conditions": cond,
                                             "actions": acts, "mode": "single"}, old.get("automation"))
            self.forget_house({**old, "automation": None})
            with E.lock:
                E.d["rotinas"][key] = {"commands": commands, "phrases": [], "automation": i, "when": said}
                E.save()
            log(f"  [automação criada no Home Assistant: {key}] quando {said}: {'; '.join(commands)}")
            return True, "ok"
        raise NeedConfirm(f"que eu crie no Home Assistant: quando {said}, {', '.join(commands)}", make)

    def forget_house(self, r):
        for kind in ("script", "automation"):
            if r.get(kind):
                try:
                    self.house_of().remove(kind, r[kind])
                except Exception as e:
                    log("  [não apaguei a rotina antiga no Home Assistant]", str(e)[:120])

    def run_routine(self, r, say, cancelled):
        if r.get("script"):
            try:
                self.house_of().run(r["script"])
                log("  [rotina pelo Home Assistant]", r["script"])
                say("Pronto.")
                return
            except Exception as e:
                log("  [o script não rodou; faço pelos comandos]", str(e)[:120])
        self.run_steps(r["commands"], say, cancelled)
