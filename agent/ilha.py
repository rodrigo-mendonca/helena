"""O que aparece na ilha, a pílula no topo do monitor quando a tela está minimizada. Quem desenha é o Helena.exe (programa/Ilha.cs), que lê estas linhas da nossa saída."""
import json, os, sys, threading, time
from .common import CFG, NOME, debug

LABEL = {"espera": "", "ouvindo": "Ouvindo", "pensando": "Pensando...", "falando": "Falando", "mudo": "Microfone desligado", "jogo": "Modo jogo"}
ALERT = 8                      # segundos que um aviso fica à vista


def frame(ui):
    a, s = ui.a, ui.status()
    now, text, level = time.time(), LABEL[s["state"]], 0.0
    if s["state"] == "falando":
        m = ui.msgs[-1] if ui.msgs else None
        text = m["lines"][-1] if m and m["who"] == "helena" and m["lines"] else text
        level = a.speaker.level
    elif s["state"] == "ouvindo":
        level = ui.mic
        if s["learn"]:
            text = "Leia: " + s["learn"]["line"]
        elif s["asking"]:
            text = "Diga “confirmo” ou “cancela”"
        elif s["person"]:
            text = f"Ouvindo {s['person']}"
    elif ui.notice and now - ui.notice[1] < ALERT:
        text = ui.notice[0]
    return {"nome": NOME, "estado": s["state"], "texto": text[:160], "nivel": round(min(1, level), 2)}


def start(ui):
    if not os.environ.get("HELENA_PAI") or not CFG["interface"].get("ilha", True):
        return

    def loop():
        last = None
        while True:
            time.sleep(0.07)
            try:
                if (x := frame(ui)) != last:
                    last = x
                    sys.stdout.write("@" + json.dumps(x, ensure_ascii=False) + "\n")
                    sys.stdout.flush()
            except Exception as e:
                debug("ilha:", repr(e))
    threading.Thread(target=loop, daemon=True).start()
