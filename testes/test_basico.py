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


class Texto(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(norm("  Não, É  Você! "), "nao e voce")

    def test_nomes(self):
        for said, name in (("Oi, eu sou a Ana.", "Ana"), ("Meu nome é João", "João"), ("Aí!", None), ("Que horas são?", None), ("Sim", None)):
            self.assertEqual(parse_name(said), name, said)


if __name__ == "__main__":
    unittest.main()
