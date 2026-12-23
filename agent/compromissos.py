"""Agenda por pessoa: cada um só ouve e muda a própria. A da casa (who vazio) vale para todos os que têm permissão."""
import re, time
from datetime import date, datetime, timedelta
from .agenda import DAILY, TIME, UNITS, VERB, WEEKDAYS, W, value
from .common import CFG, norm

BEFORE = CFG.get("agenda", {}).get("avisar_antes", 30)      # minutos
MORNING = CFG.get("agenda", {}).get("sem_horario", "08:00")  # quando avisa o que não tem hora
WEEK = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")
NAMES = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
MONTHS = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
MON = "|".join(norm(m) for m in MONTHS)
REPEAT = {"daily": "todo dia", "weekdays": "nos dias úteis", "weekly": "toda semana"}
PRE = r"(?:(?:para|pra|em|n[oa]|d[oae]|neste|nesta|o) )?(?:proxim[oa] (?=segunda|terca|quarta|quinta|sexta|sabado|domingo))?"
DATE = re.compile(rf"\b{PRE}(?:(?P<after>depois de amanha)|(?P<today>hoje)|(?P<tom>amanha)|"
                  rf"dia (?P<d>\d{{1,2}}|primeiro|(?:vinte|trinta) e \w+|{W})(?: (?:de |do |barra )(?P<m>{MON}|\d{{1,2}}))?(?: de (?P<y>20\d\d))?|"
                  rf"(?P<w>{'|'.join(WEEK)})(?: feira)?(?P<next> da semana que vem| da proxima semana)?(?: que vem)?)\b")
EVERY = re.compile(rf"\b(?:tod[oa]s? (?:os |as |o |a )?|(?:as|aos) )(?P<w>{'|'.join(WEEK)})s?(?: feiras?)?\b")
SPAN = re.compile(r"\b(?:(?P<nw>(?:n?a )?semana que vem|(?:n?a )?proxima semana)|(?P<week>(?:n?[ae]?ssa |n?esta |d?n?a |da )semana)|(?P<wend>(?:n[oe]?s?s?[oe]? |d?o |esse |este )?fi(?:m|nal) de semana)|(?P<month>(?:n?esse |n?este |d?o )mes))\b")
PART = re.compile(r"\b(?:de|da|a|pela|na) (manha|tarde|noite)\b")
MINE = r"(?:(?:n?a|d?a) )?(?:minha )?agenda"
HOUSE = re.compile(r"\b(?:(?:n|d)?a )?agenda (?:da (?:nossa )?(?:casa|familia)|de todos|de todo mundo|compartilhada)\b|\b(?:compromissos? )?(?:para|pra) (?:a casa toda|todo mundo|a familia toda)\b")
ADD = re.compile(r"^(?:(?:por favor|voce pode|pode|eu quero|quero|preciso) )*(?P<v>marc(?:a|ar|que)|agend(?:a|ar|e)|anot(?:a|ar|e)|coloc(?:a|ar)|coloque|adicion(?:a|ar|e)|bot(?:a|ar|e)|poe|por|cri(?:a|ar|e)|inclu(?:i|ir|a))\b ?(?:ai |pra mim |para mim )?")
NOT = re.compile(r"\b(?:timer|cronometro|temporizador|alarme|lembrete|aviso|rotina|musica|lista)\b")
NEXT = re.compile(r"(?:(?:helena|e) )?(?:qual|quando|o que)\b.*\bproxim[oa]s? (?:compromissos?|evento|coisa)\b.*|(?:o )?que (?:mais )?(?:eu )?(?:ainda )?tenho (?:depois|agora)(?: disso)?")
LIST = re.compile(r"(?:e |(?:e )?me )?(?:(?:o )?que (?:mais )?(?:(?:eu|a gente|nos) )?(?:ainda )?(?:tenho|temos|tem)(?: (?:marcado|agendado|pra fazer|para fazer|(?:na )?agenda|de compromissos?|de bom))*|"
                  r"(?:como )?(?:(?:e|esta|ta|fica|vai ser) )?(?:a )?(?:minha )?agenda|(?:quais|que) (?:(?:sao|e) )?(?:os )?(?:meus )?compromissos(?: (?:eu )?tenho)?|(?:os )?meus compromissos|"
                  r"(?:eu )?tenho (?:algum compromisso|alguma coisa|algo|compromissos?)(?: marcad[oa]| agendad[oa]| na agenda)?|"
                  r"(?:fal(?:a|e)|diz|diga|le|leia|cont(?:a|e)|mostr(?:a|e)|confere|ver?|abre) (?:pra mim |para mim |me )?(?:(?:a )?(?:minha )?agenda|(?:os )?(?:meus )?compromissos))")
CANCEL = re.compile(r"^(?:por favor |pode )?(desmarc(?:a|ar|que)|cancel(?:a|ar|e)|apag(?:a|ar|ue)|tir(?:a|ar|e)|remov(?:e|er|a)) (?:o |a |os |as |meu |minha )?")
WHEN = re.compile(r"(?:quando|que horas|a que horas|que dia|qual (?:o )?(?:dia|horario)) (?:que )?(?:e|sera|vai ser|ficou|eu tenho|tenho|esta marcad[oa]|do|da) ?(?:o |a |meu |minha )?(.+)")
MOVE = re.compile(r"^(?:por favor |pode )?(?:pass(?:a|ar|e)|mud(?:a|ar|e)|troc(?:a|ar|que)|remarc(?:a|ar|que)|adi(?:a|ar|e)|antecip(?:a|ar|e)|transfer(?:e|ir)|mov(?:e|er)) (?:o |a |meu |minha )?(.+) (?:para|pra) (.+)$")
AFTER = re.compile(r"^(?:(?:helena|oi|olha)[, ]+)?(.+?)[,.;]? (?:e )?(?:anot(?:a|e)|marc(?:a|que)|agend(?:a|e)|coloca|coloque|bota|põe)(?: isso)?(?: (?:aí|ai|pra mim|para mim|por favor|(?:n?a )?(?:minha )?agenda))*[.!]*$", re.I)
FILL = {"o", "a", "os", "as", "um", "uma", "de", "da", "do", "das", "dos", "na", "no", "com", "para", "pra", "meu", "minha", "e", "em"}


def tidy(text):
    """Acerta o que atrapalha a leitura: "15/01", "das 14 às 16" (vale o começo) e "8 da amanhã" (o Whisper troca "manhã")."""
    text = re.sub(r"\b(?:dia )?(\d{1,2})/(\d{1,2})(?:/(20\d\d))?\b", lambda m: f"dia {m[1]} barra {m[2]}" + (f" de {m[3]}" if m[3] else ""), text, flags=re.I)
    text = re.sub(r"\bdas (\S+(?: e \S+)?) (?:até )?(?:às|as) \S+(?: horas)?", r"às \1", text, flags=re.I)
    return re.sub(r"(\d|horas?|\dh) (da|de|pela) amanhã\b", r"\1 \2 manhã", text, flags=re.I)


def day_name(d, today=None):
    n = (d - (today or date.today())).days
    if n in (0, 1, 2):
        return ("hoje", "amanhã", "depois de amanhã")[n]
    s = NAMES[d.weekday()]
    return s if 2 < n < 7 else f"{s}, dia {'primeiro' if d.day == 1 else d.day} de {MONTHS[d.month - 1]}" + (f" de {d.year}" if d.year != (today or date.today()).year else "")


def hour_name(d):
    h = {0: "à meia-noite", 1: "à 1", 12: "ao meio-dia"}.get(d.hour, f"às {d.hour}")
    return h + (f" e {d.minute}" if d.minute else " hora" if d.hour == 1 else " horas" if d.hour not in (0, 12) else "")


def find_day(n, now):
    """A primeira data dita na frase (sem acentos) -> (date, match); (None, None) se não houver."""
    today = now.date()
    if not (m := DATE.search(n)):
        return None, None
    if m["d"]:
        try:
            day = 1 if m["d"] == "primeiro" else value(m["d"])
            month = 0 if not m["m"] else int(m["m"]) if m["m"].isdigit() else MON.split("|").index(m["m"]) + 1
            y = int(m["y"] or today.year)
            if month:
                d = date(y, month, day)
                return (date(y + 1, month, day) if d < today and not m["y"] else d), m
            y, mo = today.year, today.month
            for _ in range(12):                # "dia 31": o próximo mês que tem esse dia
                try:
                    if (d := date(y, mo, day)) >= today:
                        return d, m
                except ValueError:
                    pass
                y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
        except (ValueError, KeyError):
            pass
        return None, None
    if m["w"]:
        if m["next"]:
            return today + timedelta(days=7 - today.weekday() + WEEK.index(m["w"])), m
        gap = (WEEK.index(m["w"]) - today.weekday()) % 7
        return today + timedelta(days=gap or 7), m      # "terça", dito na terça, é a próxima: senão seria "hoje"
    return today + timedelta(days=2 if m["after"] else 1 if m["tom"] else 0), m


def find_time(n):
    """O horário dito -> ((hora, minuto), match). De 1 às 6, sem dizer o período, é de tarde: ninguém marca dentista às 3 da manhã."""
    if len(TIME.findall(n)) != 1:
        return None, None
    t = TIME.search(n)
    if t["x"]:
        return (12 if t["x"] == "meio dia" else 0, 30 if t["xm"] else 0), t
    h, m = value(t["h"]), value(t["m"]) if t["m"] else 0
    p = t["p"] or next((x[1] for x in PART.finditer(n) if x.start() >= t.end() or x.end() <= t.start()), None)
    if p in ("tarde", "noite") and h < 12 or not p and 1 <= h <= 6:
        h += 12
    elif p in ("noite", "madrugada") and h == 12:
        h = 0
    return ((h, m), t) if h < 24 and m < 60 else (None, None)


def span(n, now):
    """Período de uma pergunta -> (início, fim exclusivo, como dizer)."""
    today = now.date()
    if s := SPAN.search(n):
        mon = today - timedelta(days=today.weekday())
        if s["nw"]:
            return mon + timedelta(days=7), mon + timedelta(days=14), "na semana que vem"
        if s["week"]:
            return today, mon + timedelta(days=7), "esta semana"
        if s["wend"]:
            return max(today, mon + timedelta(days=5)), mon + timedelta(days=7), "no fim de semana"
        return today, date(today.year + (today.month == 12), today.month % 12 + 1, 1), "este mês"
    d = find_day(n, now)[0] or today
    return d, d + timedelta(days=1), day_name(d, today)


def understand(text, now=None):
    """"marca dentista quinta às três na agenda" -> {"title", "date", "time", "repeat", "house"}; None se não for claro."""
    now = now or datetime.now()
    text = tidy(text)
    if (m := AFTER.match(text)) and re.match(r"(?:eu )?(?:tenho|preciso|vou|tem|marcaram)\b", norm(m[1])):    # "tenho dentista quinta às três, anota pra mim"
        text = "anota na agenda " + m[1]
    words, flat, owner = text.split(), "", []
    for i, w in enumerate(words):
        if n := norm(w):
            piece = (" " if flat else "") + n
            flat += piece
            owner += [i] * len(piece)
    a = ADD.match(flat)
    named = bool(re.search(r"\b(?:agenda|compromissos?)\b", flat[a.end():])) if a else False
    if not a or NOT.search(flat) or not named and not re.match("marc|agend", a["v"]):
        return None
    gone = set(range(a.end()))

    def cut(m):
        if m:
            gone.update(range(*m.span()))
        return m
    house = bool(cut(HOUSE.search(flat)))
    if other := re.search(r"\bagenda d[aeo] (?!hoje|amanha)\w+", flat):
        if not house:
            return None                        # agenda de outra pessoa: quem responde é fast()
    cut(re.search(rf"\b{MINE}\b", flat[a.end():]) and re.compile(rf"\b{MINE}\b").search(flat, a.end()))
    if len(TIME.findall(flat)) > 1:
        return None
    hm, t = find_time(flat)
    cut(t)
    repeat = None
    if m := cut(WEEKDAYS.search(flat)):
        repeat = "weekdays"
    elif m := cut(DAILY.search(flat)):
        repeat = "daily"
    every = None if repeat else cut(EVERY.search(flat))
    if every:
        repeat, d = "weekly", now.date() + timedelta(days=(WEEK.index(every["w"]) - now.weekday()) % 7)
        if len(re.findall("|".join(WEEK), flat)) > 1:
            return None                        # "toda terça e quinta": são dois, o LLM separa
    elif repeat:
        d = now.date()
    else:
        d, m = find_day(flat, now)
        cut(m)
        if m and DATE.search(flat, m.end()):
            return None
    if not d and not hm:
        return None
    vague = not hm and cut(PART.search(flat))  # "sábado à noite": falta perguntar a hora
    if hm:
        cut(PART.search(flat))
    keep = sorted({owner[i] for i in range(len(flat)) if i not in gone and flat[i] != " "})
    title = " ".join(words[i] for i in keep).strip(" ,.;:!?")
    title = re.sub(r"^(?:(?:um|uma|o|a|que|de|para|pra|eu tenho|tenho|eu preciso|preciso|eu vou|vou|tem|compromisso)\s+)+(?=\S)", "", title, flags=re.I)
    title = re.sub(r"(?:\s+(?:n[ao]|d[aeo]|para|pra|em|e|a|às|as))+$", "", title, flags=re.I).strip(" ,.;:!?")
    if not title or norm(title) in ("compromisso", "um", "uma") or re.fullmatch(r"(?:como )?(?:feito|pronto|concluido)", norm(title)):
        return None
    if not named and re.match(VERB + r"\b", norm(title)) and not re.match(r"\w+eza\b", norm(title)):
        return None                            # "agenda ligar a luz às oito" é uma rotina
    if not d:                                  # só a hora: a próxima vez
        d = now.date() + timedelta(days=now.replace(hour=hm[0], minute=hm[1]) <= now)
    return {"title": title, "date": d.isoformat(), **({"time": "%02d:%02d" % hm} if hm else {}), **({"repeat": repeat} if repeat else {}), **({"house": True} if house else {}), **({"vague": True} if vague else {})}


def moments(e, start, end):
    """As vezes em que o compromisso acontece entre duas datas."""
    t = datetime.fromtimestamp(e["t"])
    if not e.get("repeat"):
        return [t] if start <= t.date() < end else []
    out, d = [], max(start, t.date())
    while d < end:
        if e["repeat"] == "daily" or e["repeat"] == "weekdays" and d.weekday() < 5 or e["repeat"] == "weekly" and d.weekday() == t.weekday():
            out.append(datetime.combine(d, t.time()))
        d += timedelta(days=1)
    return out


def alert(e, after):
    """Quando avisar da próxima vez que ele acontece depois de "after" (timestamp) -> (hora do aviso, hora do compromisso)."""
    day = datetime.fromtimestamp(after).date()
    for d in moments(e, day - timedelta(days=1), day + timedelta(days=9)) if e.get("repeat") else [datetime.fromtimestamp(e["t"])]:
        if d.timestamp() > after or not e.get("repeat"):
            if e.get("allday"):
                h, m = map(int, MORNING.split(":"))
                return d.replace(hour=h, minute=m).timestamp(), d.timestamp()
            return d.timestamp() - e.get("before", BEFORE) * 60, d.timestamp()


class Agenda:
    """Parte de Extras: usa self.d["compromissos"], self.person, self.said e self.lock."""
    half = (None, "", 0)     # (quem, pedido sem a hora, até quando a resposta vale)

    def visible(self):
        """O que quem está falando pode ouvir: o dele e o da casa."""
        return [e for e in self.d["compromissos"] if not e["who"] or e["who"] == self.person]

    def owner_of(self, house):
        if not house and not self.person:
            raise RuntimeError("Não sei quem está falando, então não sei de quem é a agenda. Peça para a pessoa falar por voz e dizer quem é, ou use a agenda da casa.")
        return None if house else self.person

    def search(self, title):
        """Compromissos parecidos com o nome dito. Todas as palavras importantes precisam bater."""
        from rapidfuzz import fuzz
        want = [w for w in norm(title).split() if w not in FILL]
        return [e for e in self.visible() if want and all(any(fuzz.ratio(w, x) >= 80 for x in norm(e["text"]).split()) for w in want)]

    def phrase(self, items, day=True):
        """[(quando, compromisso)] -> "dentista às 15 horas, e reunião às 17 horas"."""
        parts, last = [], None
        for d, e in items:
            when = "" if e.get("allday") else " " + hour_name(d)
            head = f"{day_name(d.date())}, " if day and d.date() != last else ""
            last = d.date()
            parts.append(head + ("lembrete de " if e.get("reminder") else "") + e["text"] + when + (" (da casa)" if not e["who"] and self.person else ""))
        return "; ".join(parts[:-1]) + "; e " * bool(parts[1:]) + parts[-1] if parts else ""

    def between(self, start, end):
        now = datetime.now()
        old = lambda d, e: not e.get("allday") and d < now - timedelta(minutes=30)
        out = [(d, e) for e in self.visible() for d in moments(e, start, end) if not old(d, e)]
        out += [(d, {**x, "reminder": True}) for x in self.d["lembretes"] if x["text"] and x["who"] and x["who"] == self.person and not x.get("commands")
                for d in moments(x, start, end) if not old(d, x)]
        return sorted(out, key=lambda x: x[0])

    def ag_calendar(self, action, title="", date=None, time=None, until=None, repeat=None, house=False, before=None):
        now, said = datetime.now(), norm(tidy(self.said))
        today = now.date()
        E = self.d["compromissos"]
        iso = lambda s: datetime.fromisoformat(str(s)[:10]).date()
        if action == "list":
            if date:
                start = iso(date)
                end = max(iso(until), start) + timedelta(days=1) if until else start + timedelta(days=1)
            else:
                start, end = today, today + timedelta(days=30)
            items = self.between(start, end)
            whose = f"Agenda de {self.person} (a de outras pessoas é particular): " if self.person else "Agenda da casa: "
            return whose + (self.phrase(items[:12]) + (f"; e mais {len(items) - 12}" if items[12:] else "") if items else "nada marcado nesse período.")
        if action in ("cancel", "move"):
            hit = self.search(title)
            if date and action == "cancel" and len(hit) > 1:
                hit = [e for e in hit if moments(e, iso(date), iso(date) + timedelta(days=1))]
            if not hit:
                raise RuntimeError("Não achei esse compromisso. Existem: " + (self.phrase(self.between(today, today + timedelta(days=60))[:12]) or "nenhum"))
            if len(hit) > 1:
                raise RuntimeError("Há mais de um. Pergunte qual: " + self.phrase(sorted(((datetime.fromtimestamp(e["t"]), e) for e in hit), key=lambda x: x[0])))
            e = hit[0]
            if action == "cancel":
                E.remove(e)
                self.drop_calls(e)
                self.save()
                return f"desmarcado: {e['text']}" + (", todas as vezes" if e.get("repeat") else "")
        elif action != "add":
            raise RuntimeError("action precisa ser add, list, cancel ou move.")
        # A data e a hora saem da frase da pessoa quando ela disse só uma: o LLM erra dia da semana.
        d, m = find_day(said, now)
        if m and not DATE.search(said, m.end()) and not EVERY.search(said):
            date = d.isoformat()
        # Dia ou hora que ninguém disse é invenção do LLM. Ao marcar, vale também o que foi dito nas falas anteriores.
        talk = norm(tidy(self.ha.talk)) if action == "add" and isinstance(getattr(self.ha, "talk", None), str) else ""
        spoke = lambda rx: rx.search(said) or rx.search(talk)
        hm, t = find_time(said)
        if hm:
            guess = re.match(r"T?(\d{1,2})", str(time or ""))
            if not (guess and 7 <= int(guess[1]) < 24 and int(guess[1]) % 12 == hm[0] % 12 and not t["p"] and spoke(PART)):   # "sábado à noite" ... "às oito"
                time = "%02d:%02d" % hm
        elif time and not spoke(TIME):
            time = None
            if action == "add" and spoke(PART):
                raise RuntimeError("Não disseram a hora. Pergunte a que horas é.")
        if date and not repeat and not (spoke(DATE) or spoke(EVERY) or spoke(SPAN) or spoke(re.compile(r"\b(?:daqui|dias?|mes|" + MON + r")\b"))):
            date = None
        if time and not (c := re.fullmatch(r"T?(\d{1,2})(?:[:h](\d{2})?)?(?::\d{2})?", str(time).strip())):
            raise RuntimeError("time precisa ser HH:MM.")
        clock = (int(c[1]), int(c[2] or 0)) if time else None
        if action == "move":
            old = datetime.fromtimestamp(e["t"])
            if not date and not clock:
                raise RuntimeError("Faltou o novo dia ou horário. Pergunte.")
            day, allday = iso(date) if date else old.date(), bool(e.get("allday")) and not clock
            clock = clock or (old.hour, old.minute)
        else:
            if not title.strip():
                raise RuntimeError("Faltou o nome do compromisso. Pergunte.")
            if not date and not clock and not repeat:
                raise RuntimeError("Faltou o dia. Pergunte para quando é.")
            day, allday = iso(date) if date else today, not clock
            clock = clock or (0, 0)
            if not date and not allday and now.replace(hour=clock[0], minute=clock[1]) <= now:
                day += timedelta(days=1)
        t = datetime.combine(day, datetime.min.time()).replace(hour=clock[0], minute=clock[1])
        rep = repeat if repeat in REPEAT else None
        if action == "move":
            rep = e.get("repeat")
        if rep and (rep == "weekdays" and t.weekday() > 4 or not allday and t <= now):
            t = datetime.fromtimestamp(self.next_time(t.timestamp(), rep))
        if t.date() < today or not allday and t < now - timedelta(minutes=1):
            raise RuntimeError("Esse dia ou horário já passou. Confira a data atual no contexto ou pergunte.")
        if action == "move":
            self.drop_calls(e)
            e.update(t=t.timestamp())
            e.pop("allday", None)
            new = e
        else:
            new = {"who": self.owner_of(house), "text": title.strip()[:120], "t": t.timestamp()}
        if allday:
            new["allday"] = True
        if rep:
            new["repeat"] = rep
        if before is not None:
            new["before"] = max(0, min(int(before), 7 * 1440))
        self.arm(new)
        clash = [x for d, x in self.between(day, day + timedelta(days=1)) if x is not new and not x.get("reminder") and not x.get("allday") and not allday
                 and x["who"] == new["who"] and abs((d - t).total_seconds()) < 1800]
        if action == "add":
            E.append(new)
        self.save()
        out = ("mudei " if action == "move" else "anotei ") + new["text"] + (" na agenda da casa" if not new["who"] else "")
        out += f" para {day_name(t.date())}" + (", sem horário" if allday else f" {hour_name(t)}") + (f", {REPEAT[rep]}" if rep else "")
        return out + (f". Atenção: no mesmo horário já tem {clash[0]['text']}" if clash else "")

    def arm(self, e):
        """Marca a hora do próximo aviso. Se ela já passou (dentista daqui a 10 minutos), não avisa do que a pessoa acabou de dizer."""
        now = time.time()
        a = alert(e, now)
        if a and a[0] <= now and e.get("repeat"):
            a = alert(e, a[1])
        e["ring"], e["at"] = a if a and a[0] > now else (None, None)

    def drop_calls(self, e):
        self.d["chamando"] = [c for c in self.d["chamando"] if not (c.get("event") and c["who"] == e["who"] and c["text"] == e["text"])]

    def due_events(self, now):
        """Avisos de compromisso que venceram -> lista pronta para "chamando" ou para o anúncio da casa."""
        out, gone = [], [e for e in self.d["compromissos"] if not e.get("repeat") and e["t"] < now - 7 * 86400]
        for e in gone:
            self.d["compromissos"].remove(e)
        for e in self.d["compromissos"]:
            if e.get("ring") and e["ring"] <= now:
                last = e["at"] + (16 * 3600 if e.get("allday") else 900)
                if now < last:                 # o PC estava desligado e o compromisso já passou: não adianta avisar
                    out.append({"t": e["at"], "text": e["text"], "who": e["who"], "repeat": None, "event": True, **({"allday": True} if e.get("allday") else {})})
                e["ring"] = e["at"] = None
                if e.get("repeat"):
                    self.arm(e)
                gone.append(e)
        return out, bool(gone)

    @staticmethod
    def reminder_of(x):
        """"dentista, hoje às 15 horas"."""
        d = datetime.fromtimestamp(x["t"])
        return x["text"] + f", {day_name(d.date())}" + ("" if x.get("allday") else " " + hour_name(d))

    def renamed(self, old, new):
        with self.lock:
            for k in ("compromissos", "lembretes", "avisos", "chamando"):
                for x in self.d[k]:
                    if x["who"] == old:
                        x["who"] = new
            self.save()

    def forgotten(self, name):
        """Esquecer a pessoa apaga também a agenda e os lembretes dela."""
        with self.lock:
            for k in ("compromissos", "lembretes", "avisos", "chamando"):
                self.d[k] = [x for x in self.d[k] if x["who"] != name]
            self.save()

    def calendar(self, text):
        """Os pedidos claros de agenda, sem LLM. Devolve a função que responde, ou None."""
        n, now = norm(tidy(text)), datetime.now()
        house = bool(HOUSE.search(n))
        if m := re.search(r"\b(?:agenda|compromissos?) d[aeo] (.+)", n):
            other = next((p for p in self.people.all if re.search(rf"\b{re.escape(norm(p))}\b", m[1])), None)
            if other and other != self.person and not house:
                return lambda: f"A agenda de cada pessoa é particular. Só quem pode mexer nessa é {other}."
        nobody = "Ainda não sei quem está falando. Fale comigo por voz, para eu abrir a agenda certa."
        if (other := next((p for p in self.people.all if p != self.person and re.match(rf"(?:e )?(?:o )?que (?:a |o )?{re.escape(norm(p))} (?:tem|vai fazer)\b", n)), None)) and (find_day(n, now)[0] or SPAN.search(n) or "marcado" in n):
            return lambda: f"A agenda de cada pessoa é particular. Só quem pode ver essa é {other}."
        who, before, until = self.half
        self.half = (None, "", 0)
        if before and who == self.person and time.time() < until and TIME.search(n) and len(n.split()) <= 8:
            text = f"{before} {text}"          # "sábado à noite" ... "às oito"
        if plan := understand(text, now):
            if plan.pop("vague", None):
                self.half = (self.person, text, time.time() + 60)
                return lambda: self.record("add", f"A que horas é: {plan['title']}?")
            def add():
                if not self.person and not house:
                    return nobody
                self.said = text
                out = self.call("ag_calendar", {"action": "add", **plan})[1]
                e = self.d["compromissos"][-1]
                tell = "" if not e.get("ring") else " Eu aviso no dia." if e.get("allday") else f" Eu aviso {self.lead(e)} antes."
                return out[0].upper() + out[1:] + "." + tell
            return add
        if (m := MOVE.match(n)) and (find_day(m[2], now)[0] or find_time(m[2])[0]) and not re.search(r"\b(?:lembrete|timer|alarme|rotina)\b", n):
            what, to = re.sub(rf"\b{MINE}\b", "", SPAN.sub("", DATE.sub("", TIME.sub("", m[1])))).strip(), m[2]
            if self.search(what):
                def move():
                    self.said = to
                    try:
                        out = self.call("ag_calendar", {"action": "move", "title": what, "date": (find_day(to, now)[0] or "") and find_day(to, now)[0].isoformat()})[1]
                    except RuntimeError as e:
                        return str(e).replace("Pergunte qual:", "Qual deles?").replace(" Confira a data atual no contexto ou pergunte.", "")
                    return out[0].upper() + out[1:] + "."
                return move
        if TIME.search(n):
            return None
        if NEXT.fullmatch(n):
            def following():
                if not self.person:
                    return nobody
                items = self.between(now.date(), now.date() + timedelta(days=60))
                items = [x for x in items if x[0] > now or x[1].get("allday")]
                return self.record("list", f"O próximo é: {self.phrase(items[:1])}." if items else "Você não tem nada marcado.")
            return following
        bare = re.sub(r" +", " ", SPAN.sub("", DATE.sub("", HOUSE.sub("agenda" if house else "", n)))).strip()
        bare = re.sub(r" (?:para|pra|de|da|do|em|na|no)$", "", bare)
        about = bool(re.search(r"\b(?:agenda|compromissos?|marcado|agendado)\b", n))
        if LIST.fullmatch(bare) and (about or DATE.search(n) or SPAN.search(n)) and (about or not re.match(r"(?:e )?(?:o )?que (?:mais )?tem\b", bare)):
            start, end, label = span(n, now)
            if re.search(r"\bcompromissos\b", n) and not (DATE.search(n) or SPAN.search(n)):   # "quais são meus compromissos?"
                end, label = start + timedelta(days=30), "nos próximos dias"

            def tell():
                if not self.person and not house:
                    return nobody
                items = [x for x in self.between(start, end) if not house or not x[1]["who"]]
                label_ = label[0].upper() + label[1:]
                if not items:
                    return self.record("list", f"{label_} não tem nada na agenda da casa." if house else f"{label_} você não tem nada marcado.")
                many = f"; e mais {len(items) - 8}" if items[8:] else ""
                return self.record("list", f"{label_} {'na casa tem' if house else 'você tem'}: {self.phrase(items[:8], (end - start).days > 1)}{many}.")
            return tell
        if m := CANCEL.match(n):
            about = bool(re.search(r"\b(?:agenda|compromissos?)\b", n)) or m[1].startswith("desmarc")
            what = re.sub(rf"\b{MINE}\b|\bcompromissos?\b", "", SPAN.sub("", DATE.sub("", HOUSE.sub("", n[m.end():])))).strip()
            hit = self.search(what) if what else []
            if hit and (about or m[1].startswith("cancel") and not re.search(r"\b(?:lembrete|timer|aviso|alarme|rotina)\b", n)):
                d = find_day(n, now)[0]

                def cancel():
                    try:
                        out = self.call("ag_calendar", {"action": "cancel", "title": what, **({"date": d.isoformat()} if d else {})})[1]
                    except RuntimeError as e:
                        return str(e).replace("Pergunte qual:", "Qual deles?") + "."
                    return out[0].upper() + out[1:] + "."
                return cancel
        if (m := WHEN.fullmatch(n)) and (hit := self.search(m[1])):
            def date_of():
                items = sorted((x for e in hit for x in [(d, e) for d in moments(e, now.date(), now.date() + timedelta(days=400))][:1]), key=lambda x: x[0])
                return self.record("list", (self.phrase(items[:4]) or "Isso já passou")[0].upper() + (self.phrase(items[:4]) or "Isso já passou")[1:] + ".")
            return date_of
        return None

    def record(self, action, out):
        self.trace.append(("ag_calendar", {"action": action}, out))
        return out

    @staticmethod
    def lead(e):
        from .extras import spoken
        return spoken(e.get("before", BEFORE) * 60)
