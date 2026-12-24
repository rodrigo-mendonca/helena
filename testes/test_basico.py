"""Testes que não precisam de placa de vídeo, microfone nem Home Assistant: python -m unittest discover testes"""
import io, json, sys, threading, time, unittest
from pathlib import Path
from datetime import datetime
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
from agent import agenda, audio, calling, cerebro, compromissos, configurar, extras, fast, ha, interfone, llm, pesquisa, rooms, rotinas, ui, webcam
from agent import ha as ha_mod
from agent import __main__ as principal, people as pessoas
from agent.common import merge, norm
from agent.fila import Line, Own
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


class AgendaPorPessoa(unittest.TestCase):
    NOW = datetime(2026, 12, 22, 10, 0)            # terça

    def setUp(self):
        self.said = []
        people = mock.Mock(all={"Ana": {}, "Bia": {}})
        self.x = extras.Extras(mock.Mock(), people, lambda text, loud, room=None: self.said.append(text), dry=True)

    def ask(self, who, text):
        self.x.person, self.x.said = who, text
        run = self.x.calendar(text)
        return run() if run else None

    def test_entende(self):
        for text, want in {
            "Marca dentista quinta às três": ("dentista", "2026-12-24", "15:00", None),
            "Marca uma reunião com o João amanhã às 10 e meia na minha agenda": ("reunião com o João", "2026-12-23", "10:30", None),
            "Agenda consulta da Bia dia 5 de janeiro às 9 da manhã": ("consulta da Bia", "2027-01-05", "09:00", None),
            "Anota na agenda aniversário da vó dia 30": ("aniversário da vó", "2026-12-30", None, None),
            "Coloca na agenda jantar hoje às 8 da noite": ("jantar", "2026-12-22", "20:00", None),
            "Marca inglês toda quinta às 19 horas": ("inglês", "2026-12-24", "19:00", "weekly"),
            "Marca reunião das 14 às 16 na sexta": ("reunião", "2026-12-25", "14:00", None),
            "Marca médico 15/01 às 8:30": ("médico", "2027-01-15", "08:30", None),
            "Tenho consulta com o cardiologista na próxima segunda, às dez da manhã, anota pra mim": ("consulta com o cardiologista", "2026-12-28", "10:00", None),
            "Marca pilates na terça às 9": ("pilates", "2026-12-29", "09:00", None),
            "Marca almoço ao meio-dia de sábado": ("almoço", "2026-12-26", "12:00", None),
        }.items():
            p = compromissos.understand(text, self.NOW) or {}
            self.assertEqual((p.get("title"), p.get("date"), p.get("time"), p.get("repeat")), want, text)
        self.assertTrue(compromissos.understand("Marca jantar sexta às 20 na agenda da casa", self.NOW)["house"])

    def test_nao_e_agenda(self):
        for text in ("Coloca a luz da sala em 50", "Todo dia às 7 acende a luz", "Me lembra de tirar o lixo amanhã às 8", "Marca um timer de 10 minutos",
                     "Agenda para ligar a TV às 8", "Marca o item como feito", "Cancela a música", "O que tem na sala?", "Qual a próxima música?", "O que você tem hoje?", "Marca dentista"):
            self.assertIsNone(self.ask("Ana", text), text)

    def test_cada_um_ve_a_sua(self):
        self.ask("Ana", "Marca dentista amanhã às 15")
        self.ask("Bia", "Marca terapia amanhã às 16")
        self.ask("Bia", "Marca jantar amanhã às 20 na agenda da casa")
        a, b = self.ask("Ana", "O que eu tenho amanhã?"), self.ask("Bia", "Como está minha agenda de amanhã?")
        self.assertTrue("dentista" in a and "jantar" in a and "terapia" not in a, a)
        self.assertTrue("terapia" in b and "jantar" in b and "dentista" not in b, b)
        self.assertIn("particular", self.ask("Ana", "O que tem na agenda da Bia amanhã?"))
        self.assertIsNone(self.ask("Ana", "Desmarca a terapia"))
        with self.assertRaises(RuntimeError) as e:
            self.x.call("ag_calendar", {"action": "cancel", "title": "terapia"})
        self.assertNotIn("terapia", str(e.exception))
        self.assertNotIn("dentista", self.ask("Bia", "O que tem na agenda da casa esta semana?") or "dentista")
        self.assertIn("dentista", self.ask("Ana", "Quais são meus compromissos?"))
        self.assertIn("não sei quem", self.ask(None, "O que eu tenho amanhã?"))

    def test_lembretes_dos_outros(self):
        self.x.person, self.x.said = "Ana", ""
        self.x.call("ag_reminder", {"action": "set", "minutes": 60, "text": "presente da Bia"})
        self.x.person = "Bia"
        self.assertEqual(self.x.call("ag_reminder", {"action": "list"})[1], "Nenhum lembrete.")
        with self.assertRaises(RuntimeError):
            self.x.call("ag_reminder", {"action": "cancel"})
        self.assertEqual(len(self.x.d["lembretes"]), 1)

    def test_muda_e_desmarca(self):
        self.ask("Ana", "Marca dentista amanhã às 15")
        self.x.said = "muda o dentista para as 16"
        self.assertIn("amanhã às 16", self.x.call("ag_calendar", {"action": "move", "title": "dentista", "time": "04:00"})[1])
        self.assertIn("16", self.ask("Ana", "Que horas é o dentista?"))
        self.assertIn("mesmo horário", self.ask("Ana", "Marca reunião amanhã às 16"))
        self.assertIn("Desmarcado", self.ask("Ana", "Desmarca o dentista"))
        self.assertEqual([e["text"] for e in self.x.d["compromissos"]], ["reunião"])

    def test_nao_inventa_hora(self):
        self.x.ha.talk = self.x.said = "Marca cinema no sábado à noite"
        self.x.person = "Ana"
        with self.assertRaisesRegex(RuntimeError, "Pergunte a que horas"):
            self.x.call("ag_calendar", {"action": "add", "title": "cinema", "date": "2026-12-26", "time": "20:00"})
        self.assertIn("A que horas", self.ask("Ana", "Marca teatro na sexta à noite"))
        self.assertIn("teatro para sexta às 20 horas" if datetime.now().weekday() not in (2, 3) else "teatro para", self.ask("Ana", "Às oito"))
        self.x.said, self.x.ha.talk = "às oito", "Marca cinema no sábado à noite às oito"
        self.assertIn("às 20 horas", self.x.call("ag_calendar", {"action": "add", "title": "cinema", "date": "2099-12-26", "time": "20:00"})[1])
        self.assertIn("amanhã às 20 horas", self.ask("Ana", "Passa o cinema para amanhã"))
        self.assertIn("particular", self.ask("Ana", "O que a Bia tem na semana que vem?"))

    def test_avisa_antes(self):
        self.x.summon = lambda: None
        self.ask("Ana", "Marca dentista amanhã às 15")
        self.ask("Ana", "Marca yoga todo dia às 15")
        self.ask("Ana", "Marca jantar amanhã às 15 na agenda da casa")
        at = self.x.d["compromissos"][0]["t"]
        with mock.patch.object(extras.time, "time", lambda: at - 31 * 60):
            self.x.d["chamando"].clear()
            self.x.tick(False)
            self.assertFalse([c for c in self.x.d["chamando"] if c["text"] == "dentista"])
        with mock.patch.object(extras.time, "time", lambda: at - 29 * 60):
            for _ in range(3):
                self.x.tick(False)
        self.assertEqual(sorted(c["text"] for c in self.x.d["chamando"] if c["t"] == at), ["dentista", "yoga"])
        self.assertEqual(len(self.said), 1)
        self.assertIn("jantar", self.said[0])
        self.assertGreater(self.x.d["compromissos"][1]["ring"], at)          # a yoga já espera o dia seguinte

    def test_muda_nome_e_esquece(self):
        self.ask("Ana", "Marca dentista amanhã às 15")
        self.x.renamed("Ana", "Aninha")
        self.assertIn("dentista", self.ask("Aninha", "O que eu tenho amanhã?"))
        self.x.forgotten("Aninha")
        self.assertEqual(self.x.d["compromissos"], [])


class Texto(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(norm("  Não, É  Você! "), "nao e voce")

    def test_nomes(self):
        for said, name in (("Oi, eu sou a Ana.", "Ana"), ("Meu nome é João", "João"), ("Aí!", None), ("Que horas são?", None), ("Sim", None), ("Vai pra cozinha.", None), ("Maria Clara", "Maria Clara")):
            self.assertEqual(parse_name(said), name, said)


class Fila(unittest.TestCase):
    def test_uma_por_vez_na_ordem(self):
        line, order, using, most = Line(), [], [0], [0]

        def go(i):
            with line.turn():
                using[0] += 1
                most[0] = max(most[0], using[0])
                time.sleep(.02)
                order.append(i)
                using[0] -= 1
        T = []
        for i in range(5):
            T.append(threading.Thread(target=go, args=(i,)))
            T[-1].start()
            time.sleep(.004)
        [t.join() for t in T]
        self.assertEqual((order, most[0]), ([0, 1, 2, 3, 4], 1))

    def test_desiste_e_avisa_que_demora(self):
        line, told = Line(), []
        with line.turn():
            end = time.time() + .2
            with line.turn(lambda: time.time() > end, late=lambda: told.append(1), after=.05) as mine:
                self.assertFalse(mine)
        self.assertEqual(told, [1])
        with line.turn() as mine:              # quem desistiu não prende a fila
            self.assertTrue(mine)

    def test_urgente_passa_na_frente(self):
        line, order = Line(), []

        def go(name, rank):
            with line.turn(rank=lambda: rank):
                order.append(name)
        with line.turn():
            T = [threading.Thread(target=go, args=a) for a in (("adiantada", 1), ("agora", 0))]
            for t in T:
                t.start()
                time.sleep(.02)
        [t.join() for t in T]
        self.assertEqual(order, ["agora", "adiantada"])

    def test_cada_conversa_com_o_seu(self):
        class X:
            who, trace = Own(), Own(list)
        x, seen = X(), []
        x.who = "Ana"
        x.trace.append(1)
        t = threading.Thread(target=lambda: seen.append((x.who, x.trace)))
        t.start()
        t.join()
        self.assertEqual((seen, x.who, x.trace), ([(None, [])], "Ana", [1]))


class Sensores(unittest.TestCase):
    HOUSE = "Live Context: ...\n" + "\n".join(f"- names: {n}\n  domain: {d}\n  state: '{s}'\n  areas: {a}\n  attributes:\n    device_class: {c}" for n, d, s, a, c in (
        ("Sensor 1, Porta do escritório", "binary_sensor", "on", "Escritorio", "door"), ("Porta da sala", "lock", "locked", "Sala", ""),
        ("Janela da sala", "binary_sensor", "off", "Sala", "window"), ("Portão da rua", "binary_sensor", "off", "Garagem", "door"), ("Chuva", "binary_sensor", "on", "", "moisture")))

    def test_portas_e_janelas(self):
        ha = mock.Mock(entities=[], call=lambda *a, **k: (True, json.dumps({"result": self.HOUSE})))
        f = fast.Fast.__new__(fast.Fast)
        f.ha, f.areas = ha, {"sala": "Sala", "banheiro": "Banheiro"}
        ask = lambda s: (r := f._openings(norm(s))) and r()
        self.assertEqual(ask("Quais portas estão abertas?"), "A porta do escritório está aberta. O resto está fechado.")
        self.assertEqual(ask("Você não tem acesso à porta do escritório?"), "A porta do escritório está aberta.")
        f.areas["casa"] = "Casa"
        self.assertEqual(ask("Me fala quais portas da casa estão abertas agora"), "A porta do escritório está aberta. O resto está fechado.")
        self.assertEqual(ask("Tem alguma janela aberta?"), "Está tudo fechado.")
        self.assertEqual(ask("A janela do banheiro está aberta?"), "Não tenho sensor de porta nem de janela no Banheiro.")
        for s in ("Fecha a porta da sala", "Me avisa quando a porta da sala for aberta", "A persiana está aberta?"):
            self.assertIsNone(ask(s), s)

    def test_a_tela_nao_atrapalha(self):
        got = []
        target = mock.Mock()
        target.call = lambda name, args, confirmed=False, raw=False: got.append(raw) or (True, "ok")
        u = ui.UI.__new__(ui.UI)
        u.a, u.acts, u.emit, u.did = mock.Mock(serving=None), 0, mock.Mock(), mock.Mock()
        u._watch(target)
        self.assertEqual(target.call("homeassistant__GetLiveContext", {}, raw=True), (True, "ok"))
        self.assertEqual(got, [True])

    def test_obrigado_encerra(self):
        for s in ("Obrigado.", "Muito obrigada!", "Tá bom, obrigado.", "Valeu!", "Obrigado, viu?", "Era só isso, obrigado.", "Ok, muito obrigado mesmo"):
            self.assertTrue(principal.THANKS.fullmatch(norm(s)), s)
        for s in ("Obrigado, agora apaga a luz.", "Fala obrigado para a Júlia", "Não", "Tá bom", "Isso"):
            self.assertFalse(principal.THANKS.fullmatch(norm(s)), s)

    def test_frase_que_ninguem_disse(self):
        P = lambda s, sec: principal.phantom(norm(s), (None, sec) if sec else None)
        for s, sec in (("Acesse o nosso site www.exemplo.info", 0), ("Legendas pela comunidade Amara.org", 2), ("Obrigado por assistir!", 1), ("Me fala quais portas estão abertas", 0.4)):
            self.assertTrue(P(s, sec), s)
        for s, sec in (("Helena", 0), ("Obrigado.", 0), ("Quais portas estão abertas?", 1.0), ("Acessa o site do banco", 1.2), ("Apaga a luz da sala", 0.8)):
            self.assertFalse(P(s, sec), s)

    def test_daqui_a_pouco(self):
        now = pesquisa.datetime(2026, 5, 20, 20, 0)
        P = lambda s: agenda.parse(s, now)
        self.assertEqual(P("Me lembra de tirar o lixo daqui a 10 minutos."), {"minutes": 10, "text": "tirar o lixo"})
        self.assertEqual(P("Daqui a uma hora e meia me lembra de desligar o forno"), {"minutes": 90, "text": "desligar o forno"})
        self.assertEqual(P("Em meia hora apaga a luz do quarto"), {"minutes": 30, "commands": ["apaga a luz do quarto"]})
        self.assertEqual(P("Me lembra de tirar o lixo às 10 da noite")["at"], "2026-05-20T22:00")

    def test_consulta_enxuta(self):
        out = ha.brief(json.dumps({"result": self.HOUSE}))
        self.assertIn("Porta do escritório [Escritorio] binary_sensor: aberta", out)
        self.assertEqual(ha.brief("outra coisa"), "outra coisa")

    def test_cabe_na_memoria_do_modelo(self):
        L = llm.LLM.__new__(llm.LLM)
        L.brain = mock.Mock(base=llm.CFG["llm"]["contexto"] - 2000)
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "antiga"}, {"role": "assistant", "content": "x" * 3000},
                {"role": "user", "content": "nova"}, {"role": "tool", "content": "y" * 9000}]
        L.fit(msgs)
        self.assertEqual([m["content"][:5] for m in msgs[:2]], ["s", "nova"])
        self.assertLess(len(msgs[2]["content"]), 4200)


class Consulta(unittest.TestCase):
    def test_estado_da_casa_exige_consulta(self):
        look = lambda s: bool(llm.HOUSE.search(norm(s)) or llm.SCENE.search(norm(s)))
        for s in ("Quais portas da casa estão abertas agora?", "A luz da cozinha está acesa?", "Tem alguma janela aberta?", "Qual a temperatura da sala?",
                  "Eu quero que você me descreva o que está na imagem.", "O que você está vendo na câmera da sala?", "Tem alguém na câmera do portão?"):
            self.assertTrue(look(s), s)
        for s in ("Me fala uma curiosidade sobre o mar.", "Qual a temperatura do Sol?", "Quem foi Santos Dumont?", "Obrigado.", "Que horas são?"):
            self.assertFalse(look(s), s)


class Espera(unittest.TestCase):
    class Voice:
        rate, whole = 24000, True

        def __init__(self, delay):
            self.delay = delay

        def stream(self, text):
            time.sleep(self.delay)
            yield b"\x10\x00" * 2400

    def speaker(self, delay=0.0):
        got = []

        class Out:
            def write(self, b):
                got.append((time.time(), b[:2] == b"\x10\x00"))     # (quando, é voz?)
                time.sleep(len(b) / 48000)
            stop = close = abort = lambda self: None
        with mock.patch.object(audio, "WAIT_SOUND", 0.3):
            s = audio.Speaker(mute=True, engine=self.Voice(delay))
        s.open_out, s.mute = lambda rate: Out(), False
        return s, got

    def test_som_enquanto_trabalha(self):
        with mock.patch.object(audio, "WAIT_SOUND", 0.3):
            s, got = self.speaker()
            start = time.time()
            s.work(True)
            time.sleep(0.7)
            s.say("Pronto.")
            s.work(False)
            s.wait()
            time.sleep(0.4)
        self.assertGreater(got[0][0] - start, 0.25)
        self.assertFalse(got[0][1])                                # primeiro o som, depois a voz
        first = next(i for i, x in enumerate(got) if x[1])
        self.assertTrue(all(x[1] for x in got[first + 1:]))        # começou a falar: o som parou, e não volta depois

    def test_resposta_rapida_nao_tem_som(self):
        with mock.patch.object(audio, "WAIT_SOUND", 0.3):
            s, got = self.speaker()
            s.work(True)
            s.say("Pronto.")
            s.work(False)
            s.wait()
            time.sleep(0.5)
        self.assertTrue(got and all(x[1] for x in got))

    def test_texto_longo_sai_frase_a_frase(self):
        s, _ = self.speaker()
        s.set_hold(True)
        s.say("A imagem mostra uma rua com carros estacionados ao lado, às 10.30 da manhã. Há também uma cerca de metal. O céu está nublado.")
        self.assertEqual(len(s.todo), 3)


class Pesquisa(unittest.TestCase):
    def test_nao_abre_aparelho_da_casa(self):
        for u in ("http://127.0.0.1:8123", "http://[::1]/", "file:///c:/x", "", "http://" + ".".join(("10", "0", "0", "2"))):
            self.assertFalse(pesquisa.public(u), u)

    def test_data_da_noticia(self):
        now = pesquisa.datetime(2026, 5, 20, 15, 30, tzinfo=pesquisa.timezone.utc)
        self.assertEqual(pesquisa.dated({"date": "2026-05-19T12:10:00+00:00"}, now), "19/05")
        self.assertEqual(pesquisa.dated({"date": "2026-05-04T15:30:00+00:00"}, now), "última semana")   # "há 16 horas" lido como 16 dias
        self.assertEqual(pesquisa.dated({}, now), "última semana")

    def test_fica_so_o_que_interessa(self):
        page = """[Início][1] [Dólar][2] [Bolsa][3] [Dólar turismo][4] [Assine][5]

O dólar fechou em alta nesta terça, cotado a R$ 5,10, segundo o Banco Central.

Receita de bolo de cenoura com cobertura de chocolate para o lanche da tarde.

[1]: https://exemplo.com/dolar"""
        self.assertEqual(pesquisa.best("cotação do dólar hoje", page, 900), "O dólar fechou em alta nesta terça, cotado a R$ 5,10, segundo o Banco Central.")


class Inatividade(unittest.TestCase):
    def talk(self, **more):
        a = calling.Calling.__new__(calling.Calling)
        a.__dict__.update({"active": True, "busy": False, "speaker": mock.Mock(now=None, talking=lambda: False), "awake": 0.0, "last_voice": 0.0, "opened": 100.0, "recording": [False],
                           "guest": None, "calling": None, "relay": None, "pending": None, "naming": None, "awaiting": None, "reset_identity": lambda: None, **more})
        return a

    def test_encerra_depois_de_15_s(self):
        with mock.patch.object(calling, "DOZE", 15):
            a = self.talk()
            a.doze(114)
            self.assertTrue(a.active)
            a.speaker.now = "falando"           # uma resposta longa não conta como silêncio
            a.doze(130)
            a.speaker.now = None
            a.doze(144)
            self.assertTrue(a.active)
            a.doze(146)
            self.assertFalse(a.active)

    def test_nao_encerra_no_meio(self):
        with mock.patch.object(calling, "DOZE", 15):
            for k, v in (("recording", [True]), ("pending", (None, 125)), ("naming", {"until": 125}), ("awaiting", ("Ana", 125)), ("relay", {"until": 1}), ("busy", True)):
                a = self.talk(**{k: v})
                a.doze(120)
                self.assertTrue(a.active, k)
            a = self.talk(recording=[True])     # TV ligada sem parar: encerra assim mesmo
            a.doze(131)
            self.assertFalse(a.active)


class RotinaPorComando(unittest.TestCase):
    def test_entende_o_pedido(self):
        for t, phrases, commands in (
                ("Quando eu disser hora do cinema, apaga a luz da sala e abre a Netflix.", ["hora do cinema"], ["apaga a luz da sala", "abre a Netflix"]),
                ("Quando eu falar bom dia casa acende a luz do quarto", ["bom dia casa"], ["acende a luz do quarto"]),
                ("Se eu disser boa noite ou vou dormir, desliga a TV", ["boa noite", "vou dormir"], ["desliga a TV"]),
                ("Cria uma rotina chamada foco que abre o Spotify", ["foco"], ["abre o Spotify"]),
                ("Quando eu disser cheguei", ["cheguei"], []), ("Cria uma rotina", [], []),
                ("Cria um comando para apagar a luz da sala", [], ["apagar a luz da sala"])):
            self.assertEqual(rotinas.parse(t), {"phrases": phrases, "commands": commands}, t)
        for t in ("Quando a porta abrir, acende a luz", "Todo dia às oito apaga a luz", "Cria uma rotina agendada todo dia às oito apaga a luz", "Apaga a luz da sala", "Quando você nasceu?"):
            self.assertIsNone(rotinas.parse(t), t)

    def test_acontecimentos_sem_o_modelo(self):
        for t, when, commands in (
                ("Quando a porta do quintal abrir depois das dez da noite, acende a luz do quintal", {"device": "porta do quintal", "state": "open", "after": "22:00"}, ["acende a luz do quintal"]),
                ("Cria uma rotina que quando amanhecer desliga a luz do quintal", {"sun": "sunrise"}, ["desliga a luz do quintal"]),
                ("Quando anoitecer, acende a luz da varanda e fecha a persiana da sala.", {"sun": "sunset"}, ["acende a luz da varanda", "fecha a persiana da sala"]),
                ("Quando eu sair de casa, apaga a luz da sala", {"presence": "leave"}, ["apaga a luz da sala"]),
                ("Sempre que a temperatura do escritório passar de 28,5 graus, liga o ar do escritório", {"device": "temperatura do escritorio", "above": 28.5}, ["liga o ar do escritório"]),
                ("Quando a TV da sala desligar, apaga a luz da sala", {"device": "tv da sala", "state": "off"}, ["apaga a luz da sala"])):
            self.assertEqual(rotinas.event(t), (when, commands), t)
        for t in ("Quando a porta abriu?", "Me avisa quando a porta abrir", "Quando eu disser cheguei, acende a luz", "Quando anoitece hoje?", "Quando a porta abrir, acende a luz por 5 minutos"):
            self.assertIsNone(rotinas.event(t), t)

    def house(self):
        ha = ha_mod.HA.__new__(ha_mod.HA)
        E = lambda name, domain, area, cls="": {"name": name, "names": [name], "domain": domain, "area": area, "cls": cls}
        ha.entities, ha.dry, ha.protected = [E("Luz da sala", "light", "Sala"), E("Porta da sala", "lock", "Sala"), E("Portão", "cover", "Garagem", "garage"), E("Porta do quintal", "binary_sensor", "Quintal", "door")], True, set()
        H = rotinas.House(ha)
        H.ids, H.people = {H.key(e): f"{e['domain']}.x{i}" for i, e in enumerate(ha.entities)}, {"ana": "person.ana"}
        return ha, H

    def test_so_traduz_o_que_e_seguro(self):
        _, H = self.house()
        off = lambda **a: H.actions([("intent__HassTurnOff", a)])
        self.assertEqual(off(area="Sala", domain=["light"])[0]["target"], {"entity_id": ["light.x0"]})
        for a in ({"name": "Porta da sala"}, {"name": "Portão"}, {"area": "Garagem", "domain": ["cover"]}, {"name": "Não existe"}, {}):
            self.assertIsNone(off(**a), a)

    def test_o_que_dispara(self):
        _, H = self.house()
        t, cond, said = H.trigger({"device": "Porta do quintal", "state": "open", "after": "22:00"})
        self.assertEqual((t["entity_id"], t["to"], cond[0]["after"], said), ("binary_sensor.x3", "on", "22:00:00", "Porta do quintal abrir, depois das 22:00"))
        self.assertEqual(H.trigger({"presence": "leave"}, "Ana")[0]["from"], "home")
        with self.assertRaises(RuntimeError):
            H.trigger({"device": "Porta do quintal"})

    def test_so_apaga_o_que_criou(self):
        with self.assertRaises(RuntimeError):
            self.house()[1].remove("automation", "1766290945946")

    def test_trancar_nao_destranca(self):
        ha, _ = self.house()
        for said, model, what in (("tranca a porta da sala", "intent__HassTurnOff", "trancar Porta da sala"), ("destranca a porta da sala", "intent__HassTurnOn", "destrancar Porta da sala")):
            ha.said = said
            with self.assertRaises(ha_mod.NeedConfirm) as c:
                ha.call(model, {"name": "Porta da sala"})
            self.assertEqual(c.exception.what, what)

    def test_acha_pela_frase(self):
        x = extras.Extras(None, None, None, dry=True)
        x.d["rotinas"] = {"cinema": ["apaga a luz"], "chegada": {"commands": ["acende a luz"], "phrases": ["cheguei em casa"]}}
        for t in ("ativa a rotina cinema", "Cinema", "roda o modo cinema"):
            self.assertEqual(x.routine(t)["commands"], ["apaga a luz"], t)
        self.assertEqual(x.routine("Cheguei em casa!")["commands"], ["acende a luz"])
        self.assertIsNone(x.routine("apaga a luz"))


class SemPermissao(unittest.TestCase):
    def setUp(self):
        P = pessoas.People.__new__(pessoas.People)
        P.lock, P.save, P.dry = threading.RLock(), lambda: None, True
        voz = lambda *v: [{"s": 3.0, "v": list(v)}] * 4
        P.all = {"Pedro": {"papel": "administrador", "notas": [], "vozes": voz(1, 0, 0)}, "Júlia": {"papel": "bloqueado", "notas": [], "vozes": voz(0, 1, 0)}}
        a = self.a = principal.Agent.__new__(principal.Agent)
        a.people, a.ui, a.extras, a.required, a.local, a.msg, a.voice, a.sure = P, None, mock.Mock(), True, False, 0, None, None
        a.pending = None
        a.reset_identity()
        a.recent, a.active, self.out = None, True, []

    def speak(self, text, v, called=False):
        self.a.text = self.a.raw = text
        self.out.clear()
        ok = self.a.gate(norm(text), called, (np.array(v, np.float32) / np.linalg.norm(v), 2.0), self.out.append)
        return ok, list(self.out)

    def test_nome_parecido_nao_cria_outra_pessoa(self):
        v = lambda *x: (np.array(x, np.float32) / np.linalg.norm(x), 2.0)
        self.assertEqual(self.a.misheard("Túlia", [v(0, .4, 1)]), "Júlia")
        self.assertIsNone(self.a.misheard("Túlia", [v(0, 0, 1)]))       # outra voz: é outra pessoa
        self.assertIsNone(self.a.misheard("Pietro", [v(1, 0, 0)]))      # nunca vira quem tem permissão
        self.a.register("Túlia", [v(0, .4, 1)], self.out.append)
        self.assertEqual((sorted(self.a.people.all), self.a.role("Júlia")), (["Júlia", "Pedro"], "bloqueado"))

    def test_nao_convida_para_ignorar(self):
        self.assertIn("não posso atender", self.speak("apaga a luz", (0, 1, 0), True)[1][0])
        self.assertEqual(self.speak("", (0, .3, 1), True), (False, ["Júlia ainda não tem permissão. Pedro, se for você, pode falar."]))
        self.assertEqual(self.speak("apaga a luz", (0, 1, 0)), (False, []))
        self.assertEqual(self.speak("apaga a luz", (1, 0, 0)), (True, []))      # o administrador continua sendo atendido


class Voz(unittest.TestCase):
    def test_um_perfil_por_aparelho(self):
        P = pessoas.People.__new__(pessoas.People)
        P.lock, P.save = threading.RLock(), lambda: None
        unit = lambda *v: np.array(v, np.float32) / np.linalg.norm(v)
        head, bar, other = unit(1, 0, 0), unit(.55, .83, 0), unit(.3, 0, 1)
        P.all = {"Ana": {"papel": "administrador", "notas": [], "vozes": [{"s": 3.0, "v": [1, 0, 0]} for _ in range(20)]}}
        self.assertLess(P.score("Ana", (bar, 2.0)), 0.6)
        P.mic = "Cozinha"
        P.learn("Ana", [(bar, 3.0)])
        self.assertLess(P.score("Ana", (bar, 2.0)), 0.6)           # uma amostra só ainda não basta
        P.learn("Ana", [(bar, 3.0), (bar, 3.0)])
        self.assertGreater(P.score("Ana", (bar, 2.0)), 0.95)
        self.assertGreater(P.score("Ana", (head, 2.0)), 0.95)
        self.assertLess(P.score("Ana", (other, 2.0)), 0.45)
        P.mic = ""                                                 # neste PC, nada mudou
        self.assertLess(P.score("Ana", (bar, 2.0)), 0.6)
        self.assertEqual(sum("mic" not in s for s in P.all["Ana"]["vozes"]), 20)


class Eco(unittest.TestCase):
    def test_eco_tirado_no_principal(self):
        e = audio.Ear.__new__(audio.Ear)
        e.raw = e.clean = mock.Mock(speech=lambda x: True)
        raw, rest, person = (np.full(audio.FRAME, v, np.int16) for v in (2000, 100, 900))
        self.assertFalse(e.speech((raw, rest, True, -1.0))[1])     # sobra do eco
        self.assertTrue(e.speech((raw, person, True, -1.0))[1])    # alguém falando por cima


class Interfone(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(interfone, "seen", dict)
        p.start()
        self.addCleanup(p.stop)

    def house(self):
        class A(interfone.Intercom):
            def __init__(self, room):
                self.room, self.person, self.active, self.muted, self.guest, self.relay, self.ui = room, None, False, False, None, None, None
                self.speaker, self.llm, self.people = mock.Mock(), mock.Mock(hist=[]), mock.Mock(all={"Júlia": {}, "Pedro": {}})

            def leave(self):
                self.guest, self.active = None, False

            def others(self):
                return [a for a in everyone if a is not self]
        everyone = [A("Escritorio"), A("Sala"), A("Quarto")]
        everyone[0].main = everyone[1].main = everyone[2].main = None
        everyone[0].person = "Pedro"
        return everyone
    said = staticmethod(lambda a: [c.args[0] for c in a.speaker.say.call_args_list])

    def test_chama_e_traz_a_resposta(self):
        office, room, bed = self.house()
        self.assertTrue(office.intercom("Chama a Júlia na sala.", office.speaker.say))
        self.assertEqual(self.said(room), ["Júlia, Pedro está te chamando no Escritorio."])
        self.assertEqual((self.said(office), self.said(bed), room.active, bed.active), (["Chamei Júlia na Sala."], [], True, False))
        room.replied("Já vou.", room.speaker.say)
        self.assertEqual(self.said(office)[-1], "Júlia respondeu na Sala: Já vou.")
        self.assertIsNone(room.relay)

    def test_recado_na_casa_toda(self):
        office, room, bed = self.house()
        self.assertTrue(office.intercom("Fala para a Júlia que o jantar está pronto", office.speaker.say))
        self.assertEqual(self.said(room), ["Júlia, recado de Pedro: o jantar está pronto."])
        self.assertEqual(self.said(room), self.said(bed))
        room.replied("Tá bom", room.speaker.say)
        self.assertIsNone(bed.relay)           # respondeu em um: os outros param de esperar

    def test_como_as_pessoas_falam(self):
        for s, heard in (("Chama a Julia na sala pra mim.", "Júlia, Pedro está te chamando no Escritorio."), ("Chama Júlia na sala.", "Júlia, Pedro está te chamando no Escritorio."),
                         ("É pra você chamar a Júlia na sala.", "Júlia, Pedro está te chamando no Escritorio."), ("Eu quero que você chama ela na sala.", "Júlia, Pedro está te chamando no Escritorio."), ("Eu falei pra você avisar a Júlia na sala que eu cheguei", "Júlia, recado de Pedro: eu cheguei.")):
            office, room, _ = self.house()
            office.llm.hist = [[{"role": "user", "content": "Chama Julia na sala."}]]
            self.assertTrue(office.intercom(s, office.speaker.say), s)
            self.assertEqual(self.said(room), [heard])

    def test_aparelho_desligado(self):
        office, _, _ = self.house()
        with mock.patch.object(interfone, "seen", lambda: {"Cozinha": 1}):
            self.assertTrue(office.intercom("Chama a Júlia na cozinha", office.speaker.say))
            self.assertIn("seus aparelhos desligados: Cozinha", office.where())
        self.assertEqual(self.said(office), ["O meu aparelho da cozinha está desligado ou sem conexão agora. Também estou no Quarto e na Sala."])

    def test_pergunta_o_recado(self):
        for s in ("Manda mensagem na sala.", "Não, Alexa. Eu quero que você fale na sala. Helena da sala.", "Manda um recado para a Júlia na sala"):
            office, room, _ = self.house()
            self.assertTrue(office.intercom(s, office.speaker.say), s)
            self.assertEqual((self.said(office), self.said(room)), (["Qual é o recado?"], []))
            self.assertTrue(office.intercom("O jantar está pronto.", office.speaker.say))
            self.assertIn("ecado de Pedro: O jantar está pronto.", self.said(room)[0])
        office, room, _ = self.house()
        self.assertTrue(office.intercom("Manda uma mensagem na sala dizendo que eu cheguei", office.speaker.say))
        self.assertEqual(self.said(room), ["Recado de Pedro: eu cheguei."])
        self.assertFalse(office.intercom("Manda mensagem para o João", office.speaker.say))

    def test_sabe_onde_esta(self):
        office, _, bed = self.house()
        with mock.patch.object(interfone, "seen", lambda: {"Cozinha": 1, "Escritorio": 1}):
            for s in ("Vem aqui, você tá aí na sala, não tá?", "Você está na cozinha?", "Você tá no escritório?"):
                self.assertTrue(office.intercom(s, office.speaker.say), s)
        self.assertEqual(self.said(office), ["Sim, também estou na Sala.", "O meu aparelho da cozinha está desligado ou sem conexão agora. Também estou no Quarto e na Sala.", "Sim, estou no Escritorio."])
        bed.room = "Escritorio"                # outro aparelho no mesmo cômodo: quem pede já está ouvindo
        office.page("Júlia")
        self.assertEqual(self.said(bed), [])

    def test_nome_mal_ouvido(self):
        office, room, _ = self.house()
        self.assertTrue(office.intercom("Chama a lista na sala.", office.speaker.say))
        self.assertEqual((self.said(room), self.said(office)), (["Pedro está te chamando no Escritorio."], ["Chamei na Sala."]))

    def test_sem_resposta(self):
        office, room, _ = self.house()
        office.page("Júlia", "sala")
        room.relay_late(time.time() + 60)
        self.assertEqual((self.said(office), room.active), (["Júlia não respondeu."], False))

    def test_o_que_nao_e_chamado(self):
        office, room, _ = self.house()
        for s in ("Chama um táxi", "Chama o elevador", "Me avisa que horas são", "Fala que horas são", "Fala para mim que dia é hoje", "Como se chama o filme",
                  "Chama a Júlia na garagem", "Avisa que o jantar está pronto"):
            self.assertFalse(office.intercom(s, office.speaker.say), s)
        self.assertEqual(self.said(room), [])

    def test_conversa_em_andamento_so_recebe(self):
        office, room, _ = self.house()
        room.active = True
        office.page("Júlia", "sala", "vem jantar")
        self.assertIsNone(room.relay)


class Servidor(unittest.TestCase):
    """O container (satelite/container.py) escolhe as placas pela saída do arecord e do aplay."""
    LIST = """**** List of CAPTURE Hardware Devices ****
card 0: PCH [HDA Intel PCH], device 0: ALC897 Analog [ALC897 Analog]
  Subdevices: 1/1
card 2: Device [USB PnP Sound Device], device 0: USB Audio [USB Audio]
  Subdevices: 1/1
"""

    def setUp(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "satelite"))
        with mock.patch.dict(sys.modules, {"sounddevice": mock.MagicMock()}):
            import container
        self.c = container

    def test_compose(self):
        root = Path(__file__).resolve().parent.parent
        text = (root / "satelite/compose.yaml").read_text(encoding="utf-8")
        self.assertIn(f'version: "{(root / "VERSAO").read_text().strip()}"', text)
        for k in ("HELENA_CODIGO", "HELENA_SENHA"):          # o principal preenche estes dois
            self.assertEqual(text.count(f'{k}: ""'), 1)

    def test_usb_primeiro(self):
        found = self.c.cards(self.LIST, usb=lambda n: n == 2)
        self.assertEqual([(x["card"], x["dev"]) for x in found], [(2, 0), (0, 0)])
        self.assertEqual(self.c.choose(found, "")["card"], 2)
        self.assertEqual(self.c.choose(found, "alc897")["card"], 0)
        self.assertIsNone(self.c.choose(found, "jabra"))
        self.assertIsNone(self.c.choose(self.c.cards(""), ""))


class Webcam(unittest.TestCase):
    """Aparelhos de mentira; a imagem também."""

    def setUp(self):
        from types import SimpleNamespace as N
        from PIL import Image
        def jpeg(color):
            b = io.BytesIO()
            Image.effect_noise((320, 180), 60 if color else 1).point(lambda v: v if color else 2).convert("RGB").save(b, "JPEG")
            return b.getvalue()
        self.jpeg, test = jpeg, self
        class Eye:
            NoCamera, has, dark = type("NoCamera", (RuntimeError,), {}), True, False
            def cameras(self, name=""):
                return [("Teste", "x")] if self.has else []
            def frames(self, seconds=0, name="", going=lambda: True):
                yield jpeg(not self.dark)
        def device(room, place, cam=None):
            said = []
            live = N(live=None, photos=[], photo=lambda label, b: test.shown.append((room, label)), camera=lambda n, s=None: test.shown.append((room, n)))
            return N(room=room, place=lambda: place, online=lambda: True, cam=cam, said=said, speaker=N(say=said.append), person="Ana", ui=live, serving=None)
        self.shown = []
        self.eye, self.main = Eye(), device(None, "Escritório")
        self.sala, self.tablet = device("Sala", "Sala", N(has=True, frames=lambda s, g: iter([jpeg(True)]))), device("Tablet", "Escritório", N(has=False))
        self.main.rooms = {"Sala": self.sala, "Tablet": self.tablet}
        self.main.llm = N(ask=lambda img, q: "Vejo um teste.")
        self.w = webcam.Webcams(self.main, self.eye)

    def test_entende_o_pedido(self):
        for text, want in (("Olha pela webcam", ("look", "")), ("O que você está vendo na webcam?", ("look", "")), ("Mostra a webcam da sala", ("show", "Sala")), ("Abre a web cam", ("show", "")),
                           ("Você consegue me ver?", ("look", "")), ("O que eu tenho na mão?", ("look", "")), ("O que eu tô te mostrando?", ("look", "")), ("Tira uma foto minha", ("look", "")), ("Fecha a webcam", ("close", "")),
                           ("Mostra a câmera do computador", ("show", "computador")), ("Quem está na webcam do quarto?", ("look", "quarto")), ("Quero ver a webcam", ("show", "")),
                           ("Dá uma olhada pela câmera do meu PC e me diz a cor do objeto redondo", ("look", "meu pc")), ("Mostra a câmera da rua", None), ("O que você vê na tela?", None), ("Quando a webcam ligar, acende a luz", None), ("Abre a persiana", None)):
            self.assertEqual(self.w.said(norm(text)), want, text)

    def test_escolhe_a_camera(self):
        w = self.w
        self.assertIs(w.pick(), self.main)
        self.assertIs(w.pick("sala"), self.sala)
        self.main.serving = self.sala
        self.assertIs(w.pick(), self.sala)
        self.assertIs(w.pick("computador principal"), self.main)
        self.main.serving = self.tablet                # sem câmera, no mesmo cômodo do principal
        self.assertIs(w.pick(), self.main)
        with self.assertRaisesRegex(RuntimeError, "Não tenho webcam no quarto"):      # nunca abre outra no lugar
            w.pick("quarto")
        self.eye.has = False
        self.assertIs(w.pick(), self.sala)
        self.sala.cam.has = False
        with self.assertRaisesRegex(RuntimeError, "Não achei nenhuma webcam"):
            w.pick()

    def test_avisa_no_outro_comodo(self):
        self.assertEqual(self.w.look("", "o que você vê?"), "Vejo um teste.")
        self.assertEqual((self.main.said, self.sala.said), ([], []))
        self.w.look("sala")
        self.assertEqual(self.sala.said, ["Aviso: Ana abriu a webcam daqui."])
        self.w.show("sala")
        self.assertEqual(len(self.sala.said), 2)
        self.assertEqual(self.shown, [(None, "Webcam: computador principal"), (None, "Webcam: Sala"), (None, "Webcam: Sala")])     # na tela de quem pediu

    def test_imagem_escura(self):
        self.eye.dark = True
        self.assertIn("tampa", self.w.look())

    def test_pela_rede(self):
        """Convidado de verdade (helena_sala.Room.film) e principal de verdade (Remote), ligados por filas."""
        import importlib, queue
        from types import ModuleType, SimpleNamespace as N
        try:
            import sounddevice
        except (ImportError, OSError):
            sys.modules["sounddevice"] = ModuleType("sounddevice")
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "satelite"))
        sala = importlib.import_module("helena_sala")
        big = bytes(range(256)) * 500                  # 128 mil bytes: três pedaços
        g = sala.Room.__new__(sala.Room)
        g.q, g.on, g.eye, g.shows, g.lens = queue.Queue(60), True, True, set(), threading.Lock()
        opened = []
        def frames(seconds=0, going=lambda: True):
            opened.append(1)
            try:
                while going():
                    yield big
                    if not seconds:
                        return
                    time.sleep(0.02)
            finally:
                opened.pop()
        link = N(alive=True, put=lambda k, d=b"": g.asked(d))
        r = webcam.Remote(link, True)
        def pump():
            while link.alive:
                try:
                    k, d = g.q.get(timeout=0.1)
                except queue.Empty:
                    continue
                self.assertLessEqual(len(d), rooms.MAX)
                r.feed(d)
        threading.Thread(target=pump, daemon=True).start()
        with mock.patch.object(sala.webcam, "frames", frames):
            self.assertEqual(list(r.frames()), [big])
            live = r.frames(60)
            self.assertEqual([next(live) for _ in range(3)], [big] * 3)
            live.close()                               # fechou a tela: a câmera de lá apaga
            end = time.time() + 2
            while opened and time.time() < end:
                time.sleep(0.01)
            self.assertEqual((opened, r.waiting), ([], {}))
            g.eye = False
            with self.assertRaisesRegex(RuntimeError, "desligada"):
                list(r.frames())
            self.assertEqual(opened, [])
        link.alive = False


class ChamadoNaCasa(unittest.TestCase):
    """O lembrete pergunta em todos os aparelhos; quem responde em um segue só nele."""

    def setUp(self):
        from types import SimpleNamespace as N
        self.store = N(lock=threading.RLock(), save=lambda: None, d={"chamando": []}, person=None, reminder_of=lambda x: x["text"], routine=lambda c: None)
        main = None
        def device(room):
            a = calling.Calling.__new__(calling.Calling)
            a.said, a.room, a.extras, a.ran = [], room, self.store, []
            a.main = main or a
            a.rooms = {}
            a.people = N(all={"Ana": {"vozes": []}})
            a.speaker = N(now=None, say=a.said.append, stop=lambda: a.said.append("(parou)"), talking=lambda: False)
            a.recording, a.busy, a.active, a.person, a.pending, a.muted, a.icon, a.ui = [False], False, False, None, None, False, None, None
            a.naming = a.awaiting = None
            a.online, a.served, a.reset_identity = lambda: True, lambda who: True, lambda: setattr(a, "person", None)
            a.run_steps = lambda steps, say, tell: a.ran.extend(steps)
            a.init_calling()
            return a
        self.pc = main = device(None)
        self.office, self.sala = device("Escritorio"), device("Sala")
        self.pc.rooms = {"Escritorio": self.office, "Sala": self.sala}
        self.all = [self.pc, self.office, self.sala]

    def remind(self, **more):
        self.store.d["chamando"].append({"who": "Ana", "text": "beber água", "t": time.time(), "tries": 0, "next": time.time(), "ringing": False, **more})
        self.pc.summon()

    ASK = "Ana, você está aí?"

    def test_pergunta_em_todos_e_segue_em_um(self):
        self.remind()
        self.assertEqual([a.said for a in self.all], [[self.ASK]] * 3)
        self.assertTrue(self.sala.answer("estou", False, None, self.sala.speaker.say))
        self.assertIn("beber água", self.sala.said[-1])
        self.assertEqual([a.said for a in (self.pc, self.office)], [[self.ASK, "(parou)"]] * 2)
        self.assertEqual([a.active for a in self.all], [False, False, True])         # a conversa continua só na sala
        for _ in range(3):
            self.pc.summon()
        self.assertEqual(sum(a.said.count(self.ASK) for a in self.all), 3)

    def test_ocupado_entra_depois_sem_segurar_os_outros(self):
        self.pc.recording[0] = True                    # barulho no microfone do PC
        self.remind()
        self.assertEqual([a.said for a in self.all], [[], [self.ASK], [self.ASK]])
        self.pc.recording[0] = False
        self.pc.summon()
        self.pc.summon()
        self.assertEqual([a.said for a in self.all], [[self.ASK]] * 3)

    def test_aparelho_que_acabou_de_conectar(self):
        room = self.pc.rooms.pop("Sala")
        self.remind()
        self.pc.rooms["Sala"] = room
        self.pc.summon()
        self.assertEqual(room.said, [self.ASK])

    def test_saiu_do_escritorio_ha_pouco(self):
        self.office.active, self.office.person, self.office.last_voice = True, "Ana", time.time() - 20
        self.remind()
        self.assertEqual([a.said for a in self.all], [[self.ASK]] * 3)

    def test_no_meio_da_conversa(self):
        self.office.active, self.office.person, self.office.last_voice = True, "Ana", time.time() - 3
        self.remind()
        self.assertIn("beber água", self.office.said[0])                             # está falando com ela: conta direto
        self.assertEqual((self.pc.said, self.sala.said), ([], []))

    def test_rotina_no_meio_da_conversa_roda(self):
        self.office.active, self.office.person, self.office.last_voice = True, "Ana", time.time() - 3
        self.remind(commands=["apaga a luz"])
        self.assertEqual(self.office.said, [self.ASK])
        self.office.answer("sim", False, None, self.office.speaker.say)
        self.assertEqual(self.office.ran, ["apaga a luz"])

    def test_nao_interrompe_outra_pessoa(self):
        self.sala.active, self.sala.person, self.sala.last_voice = True, "Pedro", time.time() - 3
        self.remind()
        self.assertEqual([a.said for a in self.all], [[self.ASK], [self.ASK], []])

    def test_mais_tarde_para_em_todos(self):
        self.remind()
        self.sala.answer("agora nao", False, None, self.sala.speaker.say)
        self.pc.summon()
        self.assertEqual(sum(a.said.count(self.ASK) for a in self.all), 3)
        self.assertFalse(any(a.calling for a in self.all))
        self.assertGreater(self.store.d["chamando"][0]["next"], time.time() + 500)

    def test_sem_resposta_chama_de_novo(self):
        self.remind()
        for a in self.all:
            a.calling["until"] = 0
        self.pc.ring["until"] = 0
        for _ in range(3):
            self.pc.summon()
        self.assertFalse(any(a.calling or a.active for a in self.all))
        self.store.d["chamando"][0]["next"] = time.time()
        self.pc.summon()
        self.assertEqual([a.said.count(self.ASK) for a in self.all], [2, 2, 2])


class ModoJogoSozinho(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace as N
        from agent import system
        self.system, self.modes = system, []
        agent = N(gaming=None)
        agent.game_mode = lambda on, how="manual": (self.modes.append(on), setattr(agent, "gaming", how if on else None))
        self.agent, self.w = agent, system.Watch(agent, lambda *a: None)
        self.open = {}
        self.w.open_games = lambda: dict(self.open)
        p = mock.patch.object(system, "path_of", lambda pid: self.open.get(pid, ""))
        p.start()
        self.addCleanup(p.stop)

    def steps(self, n):
        for _ in range(n):
            self.w.game()

    def test_reconhece(self):
        game = lambda p: self.system.is_game(p, ({r"d:\jogos\aventura\jogo.exe"}, {"s:\\vr\\software\\"}))
        for p in (r"D:\Jogos\Aventura\jogo.exe", r"X:\Windows\Nome\Nome-Win64-Shipping.exe", r"D:\Jogos\Nome\Windows\Nome\Binaries\Win64\Nome-Win64-Shipping.exe", r"S:\VR\Software\estudio-nome\Nome.exe", r"X:\SteamLibrary\steamapps\common\Nome\Nome.exe", r"X:\qualquer\Nome\Binaries\Win64\Nome-Win64-Shipping.exe"):
            self.assertTrue(game(p), p)
        for p in ("", r"C:\Program Files (x86)\Epic Games\Launcher\Portal\EpicGamesLauncherMigrate.exe", r"X:\steamapps\common\SteamVR\bin\vrmonitor.exe", r"X:\steamapps\common\wallpaper_engine\wallpaper64.exe",
                  r"C:\Program Files\Oculus\Support\oculus-client\Client.exe", r"C:\Program Files\Navegador\navegador.exe", r"C:\LaunchBox\Core\LaunchBox.exe"):
            self.assertFalse(game(p), p)

    def test_liga_e_desliga(self):
        self.steps(3)
        self.open = {7: "a.exe"}
        self.steps(2)
        self.assertEqual(self.modes, [True])
        self.steps(5)
        self.open = {}
        self.steps(2)
        self.assertEqual(self.modes, [True, False])

    def test_iniciador_abre_o_jogo(self):
        self.open = {7: "iniciador.exe"}
        self.steps(2)
        self.open = {}
        self.steps(1)
        self.open = {8: "jogo.exe"}
        self.steps(6)
        self.assertEqual(self.modes, [True])
        self.assertEqual(self.w.pid, 8)

    def test_abre_e_some(self):
        self.open = {7: "atualizador.exe"}
        self.steps(1)
        self.open = {}
        self.steps(3)
        self.assertEqual(self.modes, [])

    def test_quem_saiu_a_mao_nao_volta(self):
        self.open = {7: "a.exe"}
        self.steps(2)
        self.agent.game_mode(False)
        self.steps(5)
        self.assertEqual(self.modes, [True, False])


if __name__ == "__main__":
    unittest.main()
