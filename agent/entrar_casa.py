"""Login no Home Assistant pelo navegador. A senha é digitada na página da própria casa; aqui só chega uma autorização, trocada por um token de longa duração.

Só usa a biblioteca padrão, porque roda antes de instalar o resto. Passos: https://developers.home-assistant.io/docs/auth_api"""
import base64, json, os, secrets, socket, ssl, struct, time, urllib.error, urllib.parse, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

WAIT = 300                        # segundos para a pessoa entrar
PAGE = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Helena</title><body style="font:18px 'Segoe UI',sans-serif;background:#1b2140;color:#fbfaff;display:grid;place-items:center;height:100vh;margin:0">
<main style="text-align:center"><h1 style="font-size:28px">{}</h1><p>{}</p></main>"""


class Socket:
    """O mínimo de WebSocket para uma conversa curta em JSON."""

    def __init__(self, base):
        u = urllib.parse.urlparse(base)
        tls = u.scheme == "https"
        self.s = socket.create_connection((u.hostname, u.port or (443 if tls else 80)), 15)
        if tls:
            self.s = ssl.create_default_context().wrap_socket(self.s, server_hostname=u.hostname)
        self.f = self.s.makefile("rb")
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(f"GET /api/websocket HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        if b" 101 " not in self.f.readline():
            raise OSError("o Home Assistant recusou a conexão")
        while self.f.readline().strip():
            pass

    def frame(self, kind, data):
        n, mask = len(data), os.urandom(4)
        size = bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n)
        self.s.sendall(bytes([0x80 | kind]) + size + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def send(self, x):
        self.frame(1, json.dumps(x).encode())

    def recv(self):
        whole = b""
        while True:
            a, b = self.read(2)
            n = b & 127
            n = struct.unpack(">H", self.read(2))[0] if n == 126 else struct.unpack(">Q", self.read(8))[0] if n == 127 else n
            data, kind = self.read(n), a & 15
            if kind == 8:
                raise OSError("o Home Assistant fechou a conexão")
            if kind == 9:
                self.frame(10, data)
            elif kind < 3:
                whole += data
                if a & 128:
                    return json.loads(whole)

    def read(self, n):
        data = self.f.read(n)
        if len(data) != n:
            raise OSError("a conexão caiu")
        return data

    def login(self, token):
        self.recv()
        self.send({"type": "auth", "access_token": token})
        if self.recv().get("type") != "auth_ok":
            raise OSError("a autorização não foi aceita")

    def close(self):
        self.f.close()
        self.s.close()

    def ask(self, number, **x):
        self.send({"id": number, **x})
        while (r := self.recv()).get("id") != number:
            pass
        if not r.get("success"):
            raise OSError(r.get("error", {}).get("message", "o pedido foi recusado"))
        return r["result"]


def post(url, **data):
    with urllib.request.urlopen(url, urllib.parse.urlencode(data).encode(), timeout=15) as r:
        return r.read()


def authorize(base, name, show=webbrowser.open, wait=WAIT):
    """Abre a página de login e espera a volta. Devolve (código, client_id)."""
    state, got = secrets.token_urlsafe(24), {}

    class Back(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            ok = u.path == "/volta" and secrets.compare_digest(q.get("state", ""), state)      # só vale a resposta ao nosso pedido
            if ok:
                got.update(q if q.get("code") else {"error": q.get("error", "recusado")})
            text = PAGE.format("Pronto!" if got.get("code") else "Nada foi autorizado", f"Pode fechar esta página e voltar à janela da {name}.").encode()
            self.send_response(200 if ok else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(text)))
            self.end_headers()
            self.wfile.write(text)

    with HTTPServer(("127.0.0.1", 0), Back) as server:
        server.timeout = 1
        client = f"http://127.0.0.1:{server.server_port}/"
        show(base + "/auth/authorize?" + urllib.parse.urlencode({"client_id": client, "redirect_uri": client + "volta", "state": state, "response_type": "code"}))
        end = time.time() + wait
        while not got:
            if time.time() > end:
                raise RuntimeError("o login não foi concluído em 5 minutos")
            server.handle_request()
    if "code" not in got:
        raise RuntimeError("o acesso não foi autorizado")
    return got["code"], client


def enter(base, name, **options):
    """Devolve um token de longa duração, que a pessoa pode apagar no perfil dela no Home Assistant."""
    try:
        with urllib.request.urlopen(base + "/auth/providers", timeout=10):
            pass
    except urllib.error.HTTPError:
        raise RuntimeError("esse endereço respondeu, mas não parece ser um Home Assistant") from None
    except (OSError, ValueError):
        raise RuntimeError("esse endereço não respondeu") from None
    code, client = authorize(base, name, **options)
    try:
        login = json.loads(post(base + "/auth/token", grant_type="authorization_code", code=code, client_id=client))
        ws = None
        try:
            ws = Socket(base)
            ws.login(login["access_token"])
            pc = os.environ.get("COMPUTERNAME", "PC")
            return ws.ask(1, type="auth/long_lived_access_token", client_name=f"{name} ({pc}, {time.strftime('%d/%m/%Y %H:%M:%S')})", lifespan=3650)
        finally:
            if ws:
                ws.close()
            try:
                post(base + "/auth/revoke", token=login["refresh_token"])     # a sessão do login já cumpriu o papel
            except OSError:
                pass
    except (OSError, ValueError, KeyError) as e:
        raise RuntimeError(f"o login funcionou, mas não consegui criar o token ({e})") from None
