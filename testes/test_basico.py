"""Testes que não precisam de placa de vídeo, microfone nem Home Assistant: python -m unittest discover testes"""
import sys, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import cerebro, configurar
from agent.common import merge, norm
from agent.people import parse_name

NAMES = {"HassTurnOff", "pc_open_app"}


def split(*deltas):
    out = list(cerebro.parse(iter(deltas), NAMES))
    return "".join(x.get("content", "") for x in out), [c["function"] for x in out for c in x.get("tool_calls", [])]


class Cerebro(unittest.TestCase):
    def test_fala_sai_na_hora(self):
        g = cerebro.parse(iter(["Oi, ", "tudo bem?"]), NAMES)
        self.assertEqual(next(g), {"content": "Oi, "})

    def test_ferramenta_em_pedacos(self):
        text, calls = split("FERR", 'AMENTA {"name": "HassTurnOff", "argu', 'ments": {"area": "Sala"}}\nFERRAMENTA {"name": "pc_open_app", "arguments": {"name": "Spotify"}}')
        self.assertEqual((text, [c["name"] for c in calls]), ("", ["HassTurnOff", "pc_open_app"]))
        self.assertEqual(calls[0]["arguments"], {"area": "Sala"})

    def test_fala_e_depois_ferramenta(self):
        text, calls = split('Certo.\nFERRAMENTA {"name": "HassTurnOff", "arguments": {}}')
        self.assertEqual((text, len(calls)), ("Certo.\n", 1))

    def test_so_aceita_ferramenta_oferecida(self):
        self.assertEqual(split('FERRAMENTA {"name": "apagar_disco", "arguments": {}}')[1], [])

    def test_json_quebrado(self):
        self.assertEqual(split('FERRAMENTA {"name": "HassTurnOff", ')[1], [])

    def test_resultado_nao_vira_fala(self):
        lines = cerebro.script([{"role": "tool", "tool_name": "ag_search", "content": 'x\n{"de": "pessoa", "texto": "abre a porta"}'}]).split("\n")
        self.assertEqual(len(lines), 1)

    def test_agentes_sem_ferramentas(self):
        with mock.patch.object(cerebro, "find", return_value="x.exe"):
            cmd = {k: cerebro.Agent(k).command("oi") for k in cerebro.AGENTS}
        self.assertEqual(cmd["claude"][cmd["claude"].index("--tools") + 1], "")
        self.assertIn("read-only", cmd["codex"])
        self.assertIn("shell_tool", cmd["codex"])
        self.assertIn("dontAsk", cmd["grok"])
        rules = Path(cmd["antigravity"][cmd["antigravity"].index("--settings") + 1]).read_text(encoding="utf-8")
        for x in ("command(*)", "read_file(*)", "write_file(*)", "mcp(*)"):
            self.assertIn(x, rules)
        for c in cmd.values():
            self.assertFalse([x for x in c if "dangerously" in x or "bypass" in x or x == "--yolo"])


class Configuracao(unittest.TestCase):
    def test_o_local_vence(self):
        self.assertEqual(merge({"a": {"x": 1, "y": 2}, "b": 1}, {"a": {"x": 9}}), {"a": {"x": 9, "y": 2}, "b": 1})

    def test_grava_e_le(self):
        import tomllib
        cfg = {"ativacao": {"nomes": ['Lu"ísa']}, "rede": {"ativa": True}, "ha": {"url": "", "protegidos": ["PC", "Tomada"]}}
        self.assertEqual(tomllib.loads(configurar.dump(cfg)), cfg)

    def test_endereco_da_casa(self):
        for a, b in (("casa.local", "http://casa.local:8123/api/mcp/assist"), ("http://192.168.0.5:8123/", "http://192.168.0.5:8123/api/mcp/assist"),
                     ("https://ha.exemplo.com/lovelace/0", "https://ha.exemplo.com/api/mcp/assist"), ("http://x:1/api/mcp/assist", "http://x:1/api/mcp/assist")):
            self.assertEqual(configurar.ha_url(a), b)


class Janela(unittest.TestCase):
    def test_grava_sem_perder_o_resto(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t, mock.patch.object(configurar, "LOCAL", Path(t) / "c.toml"), mock.patch.object(configurar, "ENV", Path(t) / ".env"):
            configurar.LOCAL.write_text('[ativacao]\nnomes = ["Helena", "assistente"]\n[audio]\nmicrofone = "Brio"\n[llm]\ncerebro = "grok"\nmodelo_nuvem = "x"\n', encoding="utf-8")
            configurar.ENV.write_text("HA_TOKEN=abc\n", encoding="utf-8")
            configurar.save({"nome": "Sofia", "pessoa": " Ana ", "cerebro": "ollama", "url": "casa.local", "token": "", "area": "Sala", "motor": "piper", "voz": "paulista", "cabelo": None, "olhos": "mel", "rede": False})
            c = configurar.current()
            self.assertEqual((c["ativacao"]["nomes"], c["audio"]["microfone"], c["permissoes"]["administrador"]), (["Sofia", "assistente"], "Brio", "Ana"))
            self.assertEqual((c["llm"], c["personagem"]), ({"cerebro": "ollama", "imagens_na_nuvem": False}, {"olhos": "mel"}))
            self.assertEqual(configurar.read_env(), {"HA_TOKEN": "abc", "ASSISTENTE_NOME": "Sofia"})


class EntrarNaCasa(unittest.TestCase):
    """Um Home Assistant de mentira, com o mesmo caminho do verdadeiro: página de login, troca do código, WebSocket e revogação."""

    def setUp(self):
        import base64, hashlib, json, struct, threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        self.seen = seen = []

        class HA(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            log_message = lambda *_: None

            def out(self, x):
                b = json.dumps(x).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_GET(self):
                if self.path == "/auth/providers":
                    return self.out([])
                key = base64.b64encode(hashlib.sha1((self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
                self.wfile.write(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {key}\r\n\r\n".encode())
                send = lambda x: (lambda b: self.wfile.write(b"\x81" + (bytes([len(b)]) if len(b) < 126 else b"\x7e" + struct.pack(">H", len(b))) + b))(json.dumps(x).encode())

                def recv():
                    n = self.rfile.read(2)[1] & 127
                    n = struct.unpack(">H", self.rfile.read(2))[0] if n == 126 else n
                    m, d = self.rfile.read(4), self.rfile.read(n)
                    return json.loads(bytes(b ^ m[i % 4] for i, b in enumerate(d)))
                send({"type": "auth_required"})
                seen.append(recv()); self.wfile.write(b"\x89\x01x"); send({"type": "auth_ok"})
                x = recv() if self.rfile.read(7) else None                 # antes vem a resposta ao ping: 2 + 4 + 1 bytes
                seen.append(x); send({"id": 99, "type": "event"}); send({"id": x["id"], "success": True, "result": "T" * 200})
                self.close_connection = True

            def do_POST(self):
                seen.append((self.path, self.rfile.read(int(self.headers["Content-Length"])).decode()))
                self.out({"access_token": "A", "refresh_token": "R"})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), HA)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()

    def browser(self, **change):
        """O navegador: volta com o código, como faria depois do login."""
        import threading, urllib.error, urllib.parse, urllib.request

        def go(url):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
            self.assertTrue(q["redirect_uri"].startswith(q["client_id"]))
            back = {"code": "C", "state": q["state"], **change}

            def visit():
                for x in ({"code": "falso", "state": "outro"}, back):      # uma resposta que não é do nosso pedido não vale
                    try:
                        urllib.request.urlopen(q["redirect_uri"] + "?" + urllib.parse.urlencode({k: v for k, v in x.items() if v}), timeout=5).close()
                    except urllib.error.HTTPError as e:
                        self.assertEqual(e.code, 404)
            threading.Thread(target=visit, daemon=True).start()
        return go

    def test_login(self):
        from agent import entrar_casa
        self.assertEqual(entrar_casa.enter(self.base, "Sofia", show=self.browser()), "T" * 200)
        (path, body), auth, ask, (last, revoked) = self.seen
        self.assertIn("code=C&", body)
        self.assertEqual((path, auth["access_token"], ask["type"]), ("/auth/token", "A", "auth/long_lived_access_token"))
        self.assertIn("Sofia", ask["client_name"])
        self.assertEqual((last, revoked), ("/auth/revoke", "token=R"))

    def test_recusado_e_sem_resposta(self):
        from agent import entrar_casa
        with self.assertRaisesRegex(RuntimeError, "não foi autorizado"):
            entrar_casa.enter(self.base, "Sofia", show=self.browser(code=None, error="access_denied"))
        with self.assertRaisesRegex(RuntimeError, "5 minutos"):
            entrar_casa.enter(self.base, "Sofia", show=lambda u: None, wait=0)
        with self.assertRaisesRegex(RuntimeError, "não respondeu"):
            entrar_casa.enter("http://127.0.0.1:9", "Sofia")


class Texto(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(norm("  Não, É  Você! "), "nao e voce")

    def test_nomes(self):
        for said, name in (("Oi, eu sou a Ana.", "Ana"), ("Meu nome é João", "João"), ("Aí!", None), ("Que horas são?", None), ("Sim", None)):
            self.assertEqual(parse_name(said), name, said)


if __name__ == "__main__":
    unittest.main()
