import os, re, time, tomllib, unicodedata
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")     # nada de estatísticas de uso para terceiros
ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / "config.local.toml"            # o que é seu: endereço da casa, nomes, gostos. Fica fora do Git.


def merge(base, extra):
    """config.local.toml por cima do config.toml, seção por seção."""
    out = dict(base)
    for k, v in extra.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load():
    cfg = {}
    for f in (ROOT / "config.toml", LOCAL):
        if f.exists():
            try:
                cfg = merge(cfg, tomllib.loads(f.read_text(encoding="utf-8-sig")))
            except tomllib.TOMLDecodeError as e:
                raise SystemExit(f"Erro no arquivo {f.name}: {e}")
    return cfg


CFG = load()
NOME = CFG["ativacao"]["nomes"][0]            # como ela se apresenta


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^\w%+]+", " ", s)).strip()


def env(key: str) -> str:
    if not (ROOT / ".env").exists():
        raise SystemExit("Falta o arquivo .env. Abra o Helena.exe.")
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        k, _, v = line.partition("=")
        if k.strip() == key:
            return v.strip().strip("\"'")
    raise SystemExit(f"{key} não está no .env")


class NeedConfirm(Exception):
    """Ação sensível: quem chama deve perguntar ao usuário e só então executar run()."""

    def __init__(self, what: str, run):
        super().__init__(what)
        self.what, self.run = what, run


class Refused(RuntimeError):
    """Pedido impossível: a explicação já está pronta para ser falada, sem o modelo refrasear."""


def save_json(path, data):
    """Grava num arquivo temporário e troca: queda de energia não corrompe os dados."""
    import json, os
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


LOG = ROOT / "dados/agente.log"


def debug(*a):
    if os.environ.get("AGENTE_DEBUG"):
        log("  [debug]", *a)


def log(*a):
    line = " ".join(map(str, a))
    print(line, flush=True)
    try:
        LOG.parent.mkdir(exist_ok=True)
        if LOG.exists() and LOG.stat().st_size > 1_000_000:
            os.replace(LOG, LOG.with_suffix(".antigo.log"))
        with LOG.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%d/%m %H:%M:%S ") + line.strip() + "\n")
    except OSError:
        pass
