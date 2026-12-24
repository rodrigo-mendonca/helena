"""Cliente do MCP do Home Assistant (HTTP, sem estado) com travas de segurança."""
import base64, io, json, re
from urllib.parse import urlsplit
import httpx
from rapidfuzz import fuzz
from .common import CFG, NeedConfirm, env, norm, log
from .fila import Own

LIVE = "camera__ao_vivo"  # nosso: a transmissão da câmera na tela da assistente
OPENING = {"door", "window", "garage_door", "opening", "garage"}


def devices(text):
    """O GetLiveContext como lista: [{"names", "domain", "state", "area", "class", "more"}]."""
    try:
        text = json.loads(text)["result"]
    except (ValueError, KeyError, TypeError):
        pass
    out = []
    for item in re.split(r"(?:^|\n)- names: ", str(text))[1:]:
        lines = [x.strip() for x in item.split("\n")]
        d = {k: v.strip(" '\"") for k, _, v in (x.partition(":") for x in lines[1:]) if v}
        out.append({"names": [n.strip(" '\"") for n in lines[0].split(", ")], "domain": d.pop("domain", ""), "state": d.pop("state", ""),
                    "area": d.pop("areas", ""), "class": d.pop("device_class", ""), "more": {k: v for k, v in d.items() if k != "attributes"}})
    return out


def brief(text):
    """O mesmo conteúdo em um terço do tamanho, com portas e janelas já traduzidas: cabe na memória do modelo."""
    L = devices(text)
    if not L:
        return text
    say = lambda d: {"on": "aberta", "off": "fechada"}.get(d["state"], d["state"]) if d["class"] in OPENING and d["domain"] == "binary_sensor" else d["state"]
    return "\n".join(f"{d['names'][-1]} [{d['area'] or 'sem área'}] {d['domain']}: {say(d)}" + "".join(f", {k} {v}" for k, v in d["more"].items()) for d in L)


READ = {"llm__GetDateTime", "homeassistant__GetLiveContext", "todo__get_items"}
USE = READ | {
    "climate__HassClimateSetTemperature", "intent__HassTurnOn", "intent__HassTurnOff",
    "intent__HassSetPosition", "light__HassLightSet", "media_player__HassMediaUnpause",
    "media_player__HassMediaPause", "media_player__HassMediaNext", "media_player__HassSetVolume",
    "todo__HassListAddItem", "vacuum__HassVacuumStart", "vacuum__HassVacuumReturnToBase",
    "vacuum__HassVacuumCleanArea", "intent__HassStopMoving", "media_player__HassMediaPrevious",
    "media_player__HassSetVolumeRelative", "media_player__HassMediaPlayerMute", "media_player__HassMediaPlayerUnmute",
    "todo__HassListCompleteItem", "todo__HassListRemoveItem", LIVE,
}
SCRIPT = "script__"      # todo script exposto à voz no Home Assistant pode ser usado
ALEXA, SPEAK, PHOTO = SCRIPT + "alexa_comando", SCRIPT + "falar_mensagem_personalizada", SCRIPT + "camera_tirar_foto"
# Num comando para a Alexa, num script ou numa cena, isto sempre pede confirmação.
DANGER = re.compile(r"\b(?:garage\w*|portao|portoes|porta|portas|fechadura\w*|destranc\w*|alarme de seguranca|desarm\w*|compr\w*|pedido|encomend\w*|"
                    r"pagar?|liga para|liga pra|ligar para|telefon\w*|mensagem para)\b")
SENSITIVE_DOMAINS = {"lock", "alarm_control_panel", "switch"}
SENSITIVE_CLASSES = {"outlet", "switch", "garage", "gate", "door", "restart", "update", "water", "gas"}

PT = {"switch": "tomadas e interruptores", "outlet": "tomadas e interruptores", "light": "luzes",
      "climate": "ar-condicionado", "cover": "persianas", "media_player": "TVs e caixas de som", "vacuum": "aspirador",
      "lock": "fechaduras", "alarm_control_panel": "alarme", "garage": "garagem", "gate": "portão", "door": "portas",
      "water": "água", "gas": "gás"}

HINT = {"intent__HassTurnOff": " TV: domain media_player com o nome ou a área; desligar não é pausar.",
        "intent__HassTurnOn": " TV: domain media_player com o nome ou a área.",
        "vacuum__HassVacuumStart": " Só para começar a limpar; nunca para parar.",
        ALEXA: " Música, rádio, notícias ou parar o som em uma Alexa: sempre por aqui, ex.: 'toca sertanejo', 'para a música'. Sem cômodo dito, use o da pessoa.",
        SPEAK: " Para a Alexa falar uma frase ou recado. Em device, use a do cômodo pedido ou, se não disserem, a do cômodo da pessoa.",
        PHOTO: " Só quando pedirem FOTO ou perguntarem o que há lá; para mostrar a câmera use camera__ao_vivo. A foto aparece sozinha na tela e você recebe a descrição; nunca leia o link.",
        SCRIPT + "vou_jogar": "Prepara a casa para jogar. Só quando a pessoa disser que vai jogar.",
        "vacuum__HassVacuumReturnToBase": " Use também quando pedirem para parar, pausar ou recolher o aspirador."}


def slim(schema):
    """Remove enums gigantes: menos tokens por pedido."""
    if isinstance(schema, dict):
        return {k: slim(v) for k, v in schema.items() if not (k == "enum" and len(v) > 6)}
    return [slim(x) for x in schema] if isinstance(schema, list) else schema


class HA:
    trace, said, talk, area = Own(list), Own(str), Own(str), Own(lambda: CFG["ha"]["area_padrao"])     # do pedido em andamento: últimas falas da pessoa e o cômodo dela

    taped = Own()            # lista: em vez de agir, anota o que faria (rotinas.py)

    def __init__(self, dry=False):
        self.dry = dry
        self.vision = self.on_photo = self.on_live = None   # quem descreve e quem mostra as câmeras
        self.cams = {}                            # cômodo -> entidade da câmera
        self.known = []
        self.http = httpx.Client(timeout=10, headers={
            **({"Authorization": f"Bearer {env('HA_TOKEN')}"} if CFG["ha"]["url"] else {}),
            "Accept": "application/json, text/event-stream"})
        try:
            self.entities = self.load_entities() if CFG["ha"]["url"] else []   # sem endereço: funciona sem a casa
        except Exception as e:                    # fora do ar: abre assim mesmo e tenta de novo depois
            self.entities = []
            log("Home Assistant fora do ar; abrindo sem a casa:", repr(e))
        self.protected = {norm(n) for n in CFG["ha"]["protegidos"]}

    def rpc(self, method, params):
        if not CFG["ha"]["url"]:
            raise RuntimeError("O Home Assistant não está configurado. Abra o configurador")
        r = self.http.post(CFG["ha"]["url"], json={
            "jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        r.raise_for_status()
        body = r.json()
        if "error" in body:
            raise RuntimeError(body["error"].get("message", "erro do Home Assistant"))
        return body["result"]

    def tools(self):
        out = [{"type": "function", "function": {
            "name": t["name"], "description": t["description"][:260] + HINT.get(t["name"], ""),
            "parameters": t["inputSchema"] if t["name"].startswith(SCRIPT) else slim(t["inputSchema"])}}
            for t in self.rpc("tools/list", {})["tools"] if t["name"] in USE or t["name"].startswith(SCRIPT)]
        photo = next((t["function"] for t in out if t["function"]["name"] == PHOTO), None)
        if photo:
            cams = photo["parameters"].get("properties", {}).get("camera", {}).get("enum", [])
            self.cams = self._cameras(cams)
            if self.cams:
                out.append({"type": "function", "function": {"name": LIVE, "description": "Mostra uma câmera AO VIVO na tela. Use quando pedirem para mostrar, abrir ou ver a câmera.",
                    "parameters": {"type": "object", "properties": {"camera": {"type": "string", "enum": list(self.cams)}}, "required": ["camera"]}}})
        return out

    @property
    def base(self):
        u = urlsplit(CFG["ha"]["url"])
        return f"{u.scheme}://{u.netloc}"

    def _cameras(self, names):
        """Quais câmeras existem: as mesmas do script de foto exposto à voz, com a entidade que ele usa."""
        try:
            text = self.http.get(f"{self.base}/api/config/script/config/{PHOTO.removeprefix(SCRIPT)}").json()
            text = json.dumps(text, ensure_ascii=False)
            hit = {n: re.search(rf'"{re.escape(n)}": \[?"(camera\.[a-z0-9_]+)"', text) for n in names}
            return {n: m[1] for n, m in hit.items() if m}
        except (httpx.HTTPError, ValueError):
            return {}

    def stream(self, camera):
        """Transmissão MJPEG da câmera, para usar com "with"."""
        return self.http.stream("GET", f"{self.base}/api/camera_proxy_stream/{self.cams[camera]}", timeout=httpx.Timeout(15, connect=5))

    def options(self, tool, field):
        """Valores aceitos num campo de um script, ex.: os cômodos com Alexa."""
        t = next((t["function"] for t in self.known if t["function"]["name"] == tool), None)
        return t["parameters"].get("properties", {}).get(field, {}).get("enum", []) if t else []

    def refresh(self):
        """Relê o que o Home Assistant libera. Devolve True se mudou algo."""
        tools, entities = self.tools(), self.load_entities()
        old = (json.dumps(self.known, sort_keys=True), {(e["name"], e["area"]) for e in self.entities})
        self.known, self.entities = tools, entities
        return old != (json.dumps(tools, sort_keys=True), {(e["name"], e["area"]) for e in entities})

    def load_entities(self):
        text = self._call("homeassistant__GetLiveContext", {})[1]
        try:
            text = json.loads(text)["result"]
        except (ValueError, KeyError, TypeError):
            pass
        out = []
        for block in re.split(r"^- names: ", text, flags=re.M)[1:]:
            get = lambda k: (re.search(rf"^\s+{k}: (.+)$", block, re.M) or [None, ""])[1].strip("'\" ")
            if get("state") != "unavailable":
                names = [n for n in block.splitlines()[0].strip("'\" ").split(", ") if n]
                # O último nome é o apelido dado no Home Assistant; o primeiro pode ser aparelho + canal.
                out.append({"name": names[-1], "names": names, "domain": get("domain"),
                            "area": get("areas"), "cls": get("device_class")})
        return out

    def _call(self, name, args):
        r = self.rpc("tools/call", {"name": name, "arguments": args})
        return not r.get("isError"), "\n".join(c.get("text", "") for c in r.get("content", []))

    def find(self, name, area="", domains=()):
        """O dispositivo que a pessoa quis dizer, mesmo com o nome um pouco diferente ("Banheiro Led do banheiro")."""
        pool = [e for e in self.entities if not domains or e["domain"] in domains]
        exact = [e for e in pool if any(norm(n) == norm(name) for n in e["names"])]
        if exact:
            return next((e for e in exact if norm(e["area"]) == norm(area)), exact[0])
        words = lambda s: " ".join(sorted({w for w in norm(s).split() if w not in ("do", "da", "de", "dos", "das", "o", "a", "no", "na")}))
        want = words(name)
        rank = sorted(((max(max(fuzz.ratio(want, words(n)), fuzz.ratio(want, words(f"{n} {e['area']}"))) for n in e["names"]), i)
                       for i, e in enumerate(pool)), reverse=True)
        if rank and rank[0][0] >= 88 and (len(rank) == 1 or rank[1][0] < rank[0][0] - 3):
            return pool[rank[0][1]]
        return None

    def locks(self, a):
        """A chamada mexe numa fechadura?"""
        n, d = norm(a.get("name") or ""), a.get("domain") or []
        return "lock" in ([d] if isinstance(d, str) else d) or bool(n) and any(e["domain"] == "lock" and any(norm(x) == n for x in e["names"]) for e in self.entities)

    def risky(self, name, a):
        """Descreve o risco da chamada, ou None se for rotineira."""
        if name == ALEXA and DANGER.search(norm(a.get("comando") or "")):
            return f"mandar a Alexa: {a['comando']}"
        if name.startswith(SCRIPT) and name not in (ALEXA, SPEAK, PHOTO) and DANGER.search(norm(name.replace("_", " "))):
            return f"rodar {name.removeprefix(SCRIPT).replace('_', ' ')}"
        if name == "intent__HassTurnOn" and any(e["domain"] in ("scene", "script") and DANGER.search(norm(e["name"])) for e in self.entities
                                                if norm(e["name"]) == norm(a.get("name") or "")):
            return f"acionar {a['name']}"
        if name not in ("intent__HassTurnOn", "intent__HassTurnOff", "intent__HassSetPosition"):
            return None
        as_set = lambda v: {v} if isinstance(v, str) else set(v or [])
        domains, classes = as_set(a.get("domain")), as_set(a.get("device_class"))
        n = norm(a.get("name") or "")
        hits = [e for e in self.entities if n and any(norm(x) == n for x in e["names"])
                and (not a.get("area") or norm(e["area"]) == norm(a["area"]))]
        off = name.endswith("TurnOff")
        verb = ("destrancar" if off else "trancar") if self.locks(a) else "desligar" if off else "acionar"
        if off and n and (not hits or any(norm(x) in self.protected for e in hits for x in e["names"])):
            return f"{verb} {a['name']}"
        if not n and (domains & SENSITIVE_DOMAINS or classes & SENSITIVE_CLASSES):
            what = sorted({PT.get(x, x) for x in domains | classes})
            where = a.get("area") or a.get("floor")
            return f"{verb} {', '.join(what)} {'em ' + where if where else 'da casa toda'}"
        if (domains & {"lock", "alarm_control_panel"} or classes & {"garage", "gate", "door"}
                or any(e["domain"] in ("lock", "alarm_control_panel") or
                       (e["domain"] == "cover" and e["cls"] in ("garage", "gate", "door")) for e in hits)):
            return f"{verb} {a.get('name') or 'fechaduras, portões ou alarme'}"
        return None

    def call(self, name, args, confirmed=False, raw=False):
        if name not in USE and not name.startswith(SCRIPT):
            raise RuntimeError(f"ferramenta não permitida: {name}")
        args = {k: v for k, v in args.items() if v not in (None, "", [])}
        if name in ("intent__HassTurnOn", "intent__HassTurnOff") and not args.get("name") \
                and not args.get("domain") and not args.get("device_class"):
            args["domain"] = ["light"]  # "desliga tudo" nunca inclui tomadas
        if args.get("name") and not name.startswith((SCRIPT, "todo__")):
            as_list = args.get("domain") or ({"climate": ["climate"], "vacuum": ["vacuum"], "light": ["light"], "media_player": ["media_player"]}.get(name.split("__")[0]) or [])
            e = self.find(args["name"], args.get("area", ""), [as_list] if isinstance(as_list, str) else as_list)
            if e:
                args["name"] = e["name"]
                if args.get("area") and e["area"]:
                    args["area"] = e["area"]
        said = norm(self.said)
        # Numa fechadura, TurnOn tranca e TurnOff destranca; o modelo troca os dois. Vale o que a pessoa disse.
        if name in ("intent__HassTurnOn", "intent__HassTurnOff") and self.locks(args):
            lock, free = re.search(r"\b(?:tranc\w+|fech\w+)\b", said), re.search(r"\b(?:destranc\w+|abr\w+|liber\w+)\b", said)
            if bool(lock) != bool(free):
                name = "intent__HassTurnOn" if lock else "intent__HassTurnOff"
        # "para o aspirador" é parar; "coloca o aspirador para limpar" não é.
        if name.endswith("VacuumStart") and re.search(r"^(?:para|pare|parar|pausa|desliga|recolhe|chega)\b|\b(?:pare|parar|recolhe|pausa|desliga|chega) (?:o|de)\b", said) \
                and not re.search(r"\b(?:inici\w*|comec\w*|para (?:fazer|limpar|aspirar))\b", said):
            raise RuntimeError("A pessoa quer PARAR o aspirador. Use vacuum__HassVacuumReturnToBase.")
        if name.endswith("SetTemperature") and re.search(r"\b(desliga|desligar|desligue)\b", norm(self.said)):
            raise RuntimeError("A pessoa quer DESLIGAR o ar. Use intent__HassTurnOff com o nome do ar-condicionado.")
        if name in (ALEXA, SPEAK) and not confirmed:
            self._room(name, args)
        what = None if confirmed else self.risky(name, args)
        if what:
            raise NeedConfirm(what, lambda: self.call(name, args, True))
        if self.taped is not None and name not in READ:
            self.taped.append((name, args))
            r = True, "ok"
        elif self.dry and name not in READ:
            r = True, "ok"
        else:
            if name == PHOTO:
                r = True, self._photo(args)
            elif name == LIVE:
                if args.get("camera") not in self.cams:
                    raise RuntimeError("Não conheço essa câmera. Tenho: " + ", ".join(self.cams))
                if not self.on_live:
                    raise RuntimeError("A tela está desligada.")
                self.on_live(args["camera"])
                r = True, f"Câmera {args['camera']} ao vivo na tela."
            else:
                r = self._call(name, args)
                if name == "homeassistant__GetLiveContext" and r[0] and not raw:
                    r = True, brief(r[1])
        self.trace.append((name, args, r[1]))
        return r

    def _room(self, name, args):
        """Se a pessoa não disse em qual Alexa, vale a do cômodo em que ela está, não um palpite do modelo."""
        field = "comodo" if name == ALEXA else "device"
        talk, options = f" {norm(self.talk + ' ' + self.said)} ", self.options(name, field)
        rooms = [norm(r) for r in self.options(ALEXA, "comodo")]
        said = [r for r in rooms if f" {r} " in talk] or re.search(r"\b(?:casa toda|casa inteira|toda a casa|todo mundo|todos)\b", talk)
        if not said and (mine := next((o for o in options if norm(self.area) in norm(o.replace("_", " ").replace(".", " "))), None)):
            args[field] = mine

    def _photo(self, args):
        """Fotografa, mostra na tela e devolve a descrição. Pede a imagem direto à câmera, sem gravar nada.
        O script, que grava na pasta privada /media, só é usado se a câmera não responder assim."""
        info, r = {"camera": args.get("camera", "")}, None
        if info["camera"] in self.cams:
            try:
                r = self.http.get(f"{self.base}/api/camera_proxy/{self.cams[info['camera']]}", timeout=12)
            except httpx.HTTPError:
                r = None
        if r is None or r.status_code != 200 or not r.content:
            ok, out = self._call(PHOTO, args)
            if not ok:
                raise RuntimeError(f"A câmera {info['camera']} não respondeu.")
            info = json.loads(out)
            info = info.get("result", info)
            path = urlsplit(info["url"]).path
            if not path.startswith("/media/local/") or ".." in path:
                raise RuntimeError("O Home Assistant devolveu um endereço de foto inesperado.")
            r = self.http.get(self.base + path, timeout=10)  # pasta privada: exige a chave, enviada só ao servidor configurado
            r.raise_for_status()
        from PIL import Image
        im = Image.open(io.BytesIO(r.content)).convert("RGB")
        im.thumbnail((1280, 1280))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=85)
        if self.on_photo:
            self.on_photo(f"Câmera: {info.get('camera', '')}", b.getvalue())
        see = self.vision.ask(base64.b64encode(b.getvalue()).decode(), f"Foto da câmera de segurança '{info.get('camera', '')}'. "
                              f"A pessoa pediu: \"{self.said}\". Descreva o que aparece.") if self.vision else ""
        return f"A foto de {info.get('camera', 'câmera')} está na tela. O que aparece: {see}"

    def playing(self):
        """Caixas de som e TVs tocando agora: [(nome, área)]."""
        ok, text = self._call("homeassistant__GetLiveContext", {"domain": ["media_player"]})
        try:
            text = json.loads(text)["result"]
        except (ValueError, KeyError, TypeError):
            pass
        out = []
        for b in re.split(r"^- names: ", text, flags=re.M)[1:]:
            if re.search(r"^\s+state: '?playing", b, re.M):
                area = (re.search(r"^\s+areas: (.+)$", b, re.M) or [None, ""])[1].strip("'\" ")
                out.append((b.splitlines()[0].strip("'\" ").split(", ")[-1], area))
        return out

    def summary(self):
        skip = {"sensor", "binary_sensor"}
        areas = {}
        for e in self.entities:
            if e["domain"] not in skip:
                areas.setdefault(e["area"] or "sem área", set()).add(f"{e['name']} ({e['domain']})")
        sensors = sorted({f"{e['name']} ({e['area'] or 'sem área'})" for e in self.entities
                          if e["cls"] in ("temperature", "humidity", "door", "window", "motion")})
        return "\n".join(f"{a}: " + "; ".join(sorted(v)) for a, v in sorted(areas.items())) \
            + "\nSensores (só leitura): " + "; ".join(sensors)
