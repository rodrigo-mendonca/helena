"""Entende pedidos de lembrete e de rotina agendada sem o LLM: "todo dia útil às sete e meia acende a luz do quarto"."""
import re
from datetime import datetime, timedelta
from .common import norm

UNITS = {"uma": 1, "um": 1, "duas": 2, "dois": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10,
         "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14, "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19,
         "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "meia": 30}
W = "|".join(sorted(UNITS, key=len, reverse=True))
DAY = r"(?:segunda|terca|quarta|quinta|sexta|sabado|domingo)s?(?: feiras?)?"
HOUR = rf"(?P<h>\d{{1,2}}|vinte e (?:uma|duas|tres)|{W})"
MIN = rf"(?: ?h ?| e | )(?P<m>\d{{1,2}}|(?:vinte|trinta|quarenta|cinquenta) e (?:um|dois|tres|quatro|cinco|seis|sete|oito|nove)|{W})(?: minutos?)?"
TIME = re.compile(rf"\b(?:(?:para |pra |la pel)?(?:as|a) {HOUR}(?: ?h(?:oras?)?\b)?(?:{MIN})?(?: em ponto)?(?: (?:da|de) (?P<p>manha|tarde|noite|madrugada))?|(?:ao |a |para (?:o |a )?)?(?P<x>meio dia|meia noite)(?: e (?P<xm>meia))?)(?!\w)")
WEEKDAYS = re.compile(r"\b(?:em |nos? )?(?:tod[oa]s? (?:os )?dias? (?:uteis|util)|(?:de )?segunda a sexta(?: feira)?|dias uteis)\b")
DAILY = re.compile(r"\b(?:todo (?:santo )?dia|todos os dias|diariamente|cada dia)\b")
WEEKLY = re.compile(rf"\b(?:tod[oa]s? (?:os |as |o |a )?|(?:as|aos) (?=\w+s\b)){DAY}(?:(?: e|,)? (?:toda |todo )?{DAY})*")
ONCE = re.compile(rf"\b(?:(?:para |pra )?(?:hoje|amanha)(?: de manha| a tarde| a noite)?|(?:nesta |neste |na |no |para |pra ){DAY}(?: que vem)?)\b")
ASK = re.compile(r"^(?:(?:helena|por favor|quero que voce|preciso que voce|voce pode|pode|eu quero|quero|gostaria que voce) )*(?:me lembr(?:a|e|ar)|lembr(?:a|e|ar) me|lembre|me avis(?:a|e|ar)|me cham(?:a|e|ar)|"
                 r"(?:cri(?:a|e|ar)|coloc(?:a|ar)|marc(?:a|ar)|faz|adicion(?:a|ar)|agend(?:a|ar)) (?:um |uma )?(?:lembrete|aviso))\b ?")
MAKE = re.compile(r"^(?:(?:por favor|quero que voce|preciso que voce|voce pode|pode) |(?:cri(?:a|e|ar)|agend(?:a|e|ar)|faz) (?:uma )?rotina ?(?:agendada )?(?:para |pra |que |de )?)+")
VERB = r"(?:me )?(?:acend\w+|apag\w+|lig(?:a|ue|ar)|deslig\w+|abr(?:e|a|ir)|fech\w+|coloc\w+|poe|bota\w*|toc(?:a|ar)|toque|paus\w+|aument\w+|diminu\w+|abaix\w+|fal(?:a|e|ar)|diz|diga|dizer|cont(?:a|e|ar)|le|leia|mostr\w+|pesquis\w+|inici\w+|rod(?:a|ar)|execut\w+|bloque\w+|ajust\w+|limp\w+|ativ\w+)"


# "daqui a 10 minutos": o "a 10" não é uma hora do dia
LATER = re.compile(rf"\b(?:daqui(?: a)?|dentro de|em) (?P<n>meia hora|(?P<v>\d{{1,3}}|{W})(?P<m1> e meia)? (?P<u>minuto|hora)s?(?P<m2> e meia)?)\b")


def value(w):
    return sum(int(x) if x.isdigit() else UNITS[x] for x in w.split(" e "))


def parse(text, now=None):
    """Devolve {"at", "repeat", "text"} ou {"at", "repeat", "commands"}; None se a frase não for um agendamento claro."""
    now = now or datetime.now()
    # Trabalha na versão sem acentos, mas guarda de qual palavra original veio cada pedaço.
    words, flat, owner = text.split(), "", []
    for i, w in enumerate(words):
        n = norm(w)
        if n:
            piece = (" " if flat else "") + n
            flat += piece
            owner += [i] * len(piece)
    if re.search(r"\b(?:timer|cronometro|temporizador|alarme|cancel\w+|quais|quando|se|quanto|que horas)\b", flat):
        return None
    later = LATER.search(flat)
    if len(TIME.findall(flat[:later.start()] + flat[later.end():] if later else flat)) != (0 if later else 1):
        return None
    gone = set()

    def cut(rx):
        m = rx.search(flat)
        if m:
            gone.update(range(*m.span()))
        return m
    t = cut(LATER if later else TIME)
    weekdays = cut(WEEKDAYS)
    daily = not weekdays and cut(DAILY)
    weekly = not weekdays and not daily and cut(WEEKLY)
    once = not (weekdays or daily or weekly) and cut(ONCE)
    ask = None
    kept = [i for i in range(len(flat)) if i not in gone]
    rest = re.sub(r" +", " ", "".join(flat[i] for i in kept)).strip()
    ask = ASK.match(rest) or None
    make = None if ask else MAKE.match(rest)
    drop = (ask or make).end() if ask or make else 0
    keep = sorted({owner[i] for i in kept if flat[i] != " "})
    left, used = [], 0                         # palavras originais que sobraram depois do verbo do pedido
    for i in keep:
        n = norm(words[i])
        if used >= drop:
            left.append(words[i])
        used += len(n) + 1
    body = " ".join(left).strip(" ,.;!?")
    if not body:
        return None
    # --- horário
    if later:
        if weekdays or daily or weekly or once:
            return None
        n = 30 if t["n"] == "meia hora" else (value(t["v"]) + 0.5 * bool(t["m1"] or t["m2"])) * (60 if t["u"] == "hora" else 1)
        out = {"minutes": n}
    elif t["x"]:
        h, m, sure = (12 if t["x"] == "meio dia" else 0), 30 if t["xm"] else 0, True
    else:
        h, m, p = value(t["h"]), value(t["m"]) if t["m"] else 0, t["p"] or next((x for x in ("tarde", "noite") if once and x in once[0]), None)
        sure = bool(p) or h > 12 or h == 0
        if p in ("tarde", "noite") and h < 12:
            h += 12
        elif p in ("noite", "madrugada") and h == 12:
            h = 0
    if not later:
        if h > 23 or m > 59:
            return None
        at = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if once and re.search(r"\bamanha\b", once[0]):
            at += timedelta(days=1)
        elif not (weekdays or daily or weekly) and at <= now and not (once and "hoje" not in once[0]):
            at = at + timedelta(hours=12) if not sure and h <= 11 and at + timedelta(hours=12) > now else at + timedelta(days=1)   # "às três", dito às 14h, é 15h
            if once and at.date() != now.date():
                return None                        # "hoje às 8", mas já passou: deixa o LLM perguntar
        out = {"at": at.strftime("%Y-%m-%dT%H:%M"), "repeat": "weekdays" if weekdays else "daily" if daily else "weekly" if weekly else None}
    if ask:
        body = re.sub(r"^(?:de|do|da|dos|das|sobre|para|pra|pro) (?!mim\b)", "", body, flags=re.I)
        return {**out, "text": body}
    if not re.match(VERB + r"\b", norm(body)):
        return None
    parts = re.split(rf"(?:,| e| depois)+ (?={VERB}\b)", body, flags=re.I)
    return {**out, "commands": [p.strip(" ,.") for p in parts if p.strip(" ,.")]}
