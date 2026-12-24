"""Helena em um container (ZimaOS, CasaOS ou qualquer Docker em Linux): usa o microfone e a caixa USB do servidor.

Tudo vem de variáveis: HELENA_CODIGO, HELENA_SALA, HELENA_SENHA (página), HELENA_MICROFONE, HELENA_CAIXA, HELENA_VOLUME e HELENA_GANHO."""
import argparse, hashlib, html, hmac, os, re, socket, subprocess, threading, time
from pathlib import Path
from urllib.parse import parse_qs
import helena_sala as base
from helena_sala import Room, Screen

PORT = 8765
CARD = re.compile(r"^\w+ (\d+): (\S+) \[(.*?)\], \w+ (\d+): .*?\[(.*?)\]", re.M)
PAGE = """<!doctype html><html lang=pt-BR><meta charset=utf-8><meta name=viewport content="width=device-width">%s<title>Helena</title>
<style>body{margin:0;height:100vh;display:grid;place-items:center;background:#1b2140;color:#fff;font:18px system-ui,sans-serif;text-align:center}main{padding:20px;max-width:30em}p{color:#aeb6dc}
input,button{font:inherit;padding:10px 14px;border-radius:10px;border:2px solid #aeb6dc;margin:4px}button{background:#3dd68c;border-color:#3dd68c;color:#10152e;font-weight:600}</style><main>%s</main></html>"""
LOGIN = "<b>Helena</b><p>%s</p><form method=post action=/entrar><input type=password name=senha aria-label=Senha autocomplete=current-password autofocus required> <button>Entrar</button></form>"


def on_usb(card):
    return "/usb" in os.path.realpath(f"/sys/class/sound/card{card}")


def cards(text, usb=on_usb):
    """Placas da saída de "arecord -l" ou "aplay -l", as USB primeiro."""
    out = [{"card": int(c), "dev": int(d), "name": f"{i} {n} {m}", "usb": usb(int(c))} for c, i, n, d, m in CARD.findall(text)]
    return sorted(out, key=lambda x: not x["usb"])


def choose(found, name):
    return next((c for c in found if name.lower() in c["name"].lower()), None)


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10, env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def number(name, default):
    v = os.environ.get(name, "").strip().rstrip("%")
    return min(100, int(v)) if v.isdigit() else default


def levels(card, capture, percent):
    """Um servidor não guarda o volume: a placa USB pode ligar muda ou muito baixa."""
    for c in re.findall(r"^Simple mixer control (.+)$", run("amixer", "-c", str(card)), re.M):
        info = run("amixer", "-c", str(card), "sget", c)
        if capture and "cvolume" in info:
            run("amixer", "-c", str(card), "sset", c, "capture", f"{percent}%", *(["cap"] if "cswitch" in info else []))
        elif not capture and "pvolume" in info and "cvolume" not in info and "mic" not in c.lower():
            run("amixer", "-c", str(card), "sset", c, "playback", f"{percent}%", *(["unmute"] if "pswitch" in info else []))


said = None


def sound():
    """Escolhe as placas e aponta o som padrão para elas. Repetido a cada tentativa: o USB pode mudar de número."""
    global said
    if os.environ.get("HELENA_ALSA") == "manual":       # quem monta o próprio /root/.asoundrc
        return
    ins, outs = cards(run("arecord", "-l")), cards(run("aplay", "-l"))
    mic, out = (choose(x, os.environ.get(v, "").strip()) for x, v in ((ins, "HELENA_MICROFONE"), (outs, "HELENA_CAIXA")))
    now = "Microfone: {}. Caixa: {}.".format(*(x["name"] if x else "não encontrado" for x in (mic, out)))
    if now != said:
        said = now
        print(now, flush=True)
        if not mic or not out:
            print("O servidor mostra estes microfones:", [c["name"] for c in ins] or "nenhum", "e estas caixas:", [c["name"] for c in outs] or "nenhuma", flush=True)
    hw = [f'"plughw:{x["card"]},{x["dev"]}"' if x else '"null"' for x in (mic, out)]
    Path.home().joinpath(".asoundrc").write_text(f"pcm.!default {{ type asym capture.pcm {hw[0]} playback.pcm {hw[1]} }}\n" if mic and out else "")
    if mic:
        levels(mic["card"], True, number("HELENA_GANHO", 80))
    if out:
        levels(out["card"], False, number("HELENA_VOLUME", 80))
    return bool(mic and out)


class Guest(Room):
    def renew(self):
        while sound() is False:
            time.sleep(5)
        super().renew()


class Door:
    """A página dela para os navegadores da casa. Aqui a porta fica aberta na rede, então só entra quem tem a senha."""

    def __init__(self, room, password, why=""):
        self.room, self.password, self.why = room, password, why
        self.key = hmac.new(password.encode(), b"helena " + os.environ.get("HELENA_CODIGO", "").encode(), hashlib.sha256).hexdigest()
        self.wrong, self.since, self.lock = 0, 0.0, threading.Lock()
        self.sock = socket.create_server(("0.0.0.0", PORT))
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                time.sleep(1)
                continue
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    @staticmethod
    def reply(c, status, body="", *extra, head=""):
        b = (PAGE % (head, body)).encode() if body else b""
        c.sendall("\r\n".join([f"HTTP/1.1 {status}", "Content-Type: text/html; charset=utf-8", "Cache-Control: no-store", "X-Frame-Options: DENY", "Connection: close", f"Content-Length: {len(b)}", *extra, "", ""]).encode() + b)

    def login(self, c, body):
        with self.lock:                        # um por vez: senha não se adivinha tentando
            if time.time() - self.since > 60:
                self.wrong = 0
            if self.wrong >= 5:
                return self.reply(c, "429 -", LOGIN % "Muitas tentativas. Espere um minuto.")
            if not hmac.compare_digest((parse_qs(body.decode("utf-8", "replace")).get("senha") or [""])[0].encode(), self.password.encode()):
                self.wrong, self.since = self.wrong + 1, time.time()
                return self.reply(c, "403 -", LOGIN % "Senha errada.")
            self.wrong = 0
        self.reply(c, "303 -", "", "Location: /", f"Set-Cookie: helena={self.key}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000")

    def serve(self, c):
        s = None
        try:
            c.settimeout(90)
            data = b""
            while b"\r\n\r\n" not in data:
                x = c.recv(65536)
                if not x or len(data) > 65536:
                    return
                data += x
            head, _, body = data.partition(b"\r\n\r\n")
            first, *lines = head.decode("latin-1").split("\r\n")
            h = {k.strip().lower(): v.strip() for k, _, v in (x.partition(":") for x in lines)}
            size = int(h.get("content-length") or 0)
            if self.why:
                return self.reply(c, "503 -", f"<b>Helena</b><p>{html.escape(self.why)}</p>")
            if h.get("origin") not in (None, "http://" + h.get("host", "")) or "transfer-encoding" in h:
                return self.reply(c, "403 -")
            if first.startswith("POST /entrar "):
                while len(body) < min(size, 4096) and (x := c.recv(4096)):
                    body += x
                return self.login(c, body)
            if not any(hmac.compare_digest(x.strip().encode(), f"helena={self.key}".encode()) for x in h.get("cookie", "").split(";")):
                return self.reply(c, "401 -", LOGIN % "Digite a senha da página." if first.startswith("GET / ") else "")
            try:
                s = self.room.connect(True)
            except OSError:
                return self.reply(c, "503 -", "<b>Procurando a Helena...</b><p>Confira se o computador principal está ligado e na mesma rede.</p>", head="<meta http-equiv=refresh content=4>")
            # Um pedido por conexão. O principal só aceita a página de quem se apresenta como local; quem conferiu a origem fomos nós.
            h = {k: v for k, v in h.items() if k not in ("cookie", "referer", "connection", "keep-alive", "upgrade")}
            h.update({"host": f"127.0.0.1:{PORT}", "connection": "close"}, **({"origin": f"http://127.0.0.1:{PORT}"} if "origin" in h else {}))
            s.sendall("\r\n".join([first, *(f"{k}: {v}" for k, v in h.items()), "", ""]).encode("latin-1") + body[:size])
            left = size - len(body)
            while left > 0 and (x := c.recv(min(left, 65536))):
                s.sendall(x)
                left -= len(x)
            begun = False
            while x := s.recv(65536):
                if not begun and x[:1] == b"N":
                    return self.reply(c, "503 -", "<b>O código não vale mais.</b><p>Pegue outro no computador principal e troque HELENA_CODIGO neste aplicativo.</p>")
                begun = True
                c.sendall(x)
        except (OSError, ValueError):
            pass
        finally:
            Screen.close(s, c)


def forever(why):
    print(why, flush=True)
    Door(None, "", why)
    while True:
        time.sleep(3600)


def main():
    code, room, password = (os.environ.get(k, "").strip() for k in ("HELENA_CODIGO", "HELENA_SALA", "HELENA_SENHA"))
    if not code:
        forever("Falta o código. No computador principal: ícone da Helena > Conectar outro aparelho. Coloque em HELENA_CODIGO, nas configurações deste aplicativo.")
    base.MIC_RATES, base.OUT_RATES = (48000, 16000), (48000, 24000)     # a conversão daqui é melhor que a do ALSA
    a = argparse.Namespace(codigo=code, sala=room or "Servidor", microfone="", caixa="", webcam=os.environ.get("HELENA_WEBCAM", "sim").strip().lower() != "nao")
    try:
        base.json.loads(base.base64.urlsafe_b64decode(code + "=" * (-len(code) % 4)))["d"]
    except (ValueError, KeyError, TypeError):
        forever("O HELENA_CODIGO está incompleto. Copie de novo do computador principal, inteiro e sem espaços.")
    r = Guest(a)
    Door(r, password, "" if len(password) >= 6 else "O microfone e a caixa funcionam. Para ver a Helena aqui, defina HELENA_SENHA (6 letras ou mais) nas configurações deste aplicativo.")
    r.renew()                                  # espera ligarem o microfone e a caixa
    r.run()


if __name__ == "__main__":
    main()
