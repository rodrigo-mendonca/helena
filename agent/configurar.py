"""Retaguarda da janela de configuração do Helena.exe (programa/Configurador.cs). Só usa a biblioteca padrão: roda antes de instalar o resto.

Uso: python -m agent.configurar estado | testar CEREBRO | casa | entrar-casa | gravar   (respondem em JSON; os três últimos leem JSON da entrada)
     python -m agent.configurar instalar CEREBRO | entrar CEREBRO    (abertos em uma janela própria, para a pessoa acompanhar)"""
import json, os, re, shutil, subprocess, sys, tomllib, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL, ENV = ROOT / "config.local.toml", ROOT / ".env"
HIDE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
VOICES = {"paulista": "São Paulo", "capital": "São Paulo, capital", "simpatica": "simpática e suave", "calma": "calma", "conversa": "tom de conversa", "brasileira": "neutra"}
HAIR = ("castanho", "ruivo", "preto", "loiro", "rosa", "azul", "roxo", "verde", "prata")
EYES = ("castanho", "mel", "verde", "azul", "cinza", "violeta")


# --- arquivos
def value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    return "[" + ", ".join(map(value, v)) + "]" if isinstance(v, list) else json.dumps(v, ensure_ascii=False)


def dump(cfg):
    out = ["# O que é seu. Vence o config.toml e não vai para o Git. Refaça com o configurador, ou edite aqui."]
    for name, sec in cfg.items():
        if isinstance(sec, dict) and sec:
            out += ["", f"[{name}]"] + [f"{k} = {value(v)}" for k, v in sec.items()]
    return "\n".join(out) + "\n"


def read_env():
    if not ENV.exists():
        return {}
    pairs = (x.partition("=") for x in ENV.read_text(encoding="utf-8-sig").splitlines() if "=" in x and not x.lstrip().startswith("#"))
    return {k.strip(): v.strip() for k, _, v in pairs}


def write(path, text):
    """Guarda a versão anterior ao lado antes de trocar."""
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + ".anterior"))
    path.write_text(text, encoding="utf-8", newline="\n")


# --- este computador
def run(*cmd, timeout=30):
    try:
        return subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=HIDE)
    except (OSError, subprocess.TimeoutExpired):
        return None


def vram():
    r = run("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits")
    if not r or r.returncode or not r.stdout.strip():
        return None, 0
    name, _, mb = r.stdout.splitlines()[0].rpartition(",")
    return name.strip(), round(int(mb) / 1024)


def current():
    return tomllib.loads(LOCAL.read_text(encoding="utf-8-sig")) if LOCAL.exists() else {}


def state():
    """Tudo que a janela precisa mostrar."""
    from . import cerebro
    with ThreadPoolExecutor() as pool:
        gpu, logins = pool.submit(vram), {k: pool.submit(cerebro.logged, k) for k in cerebro.AGENTS if cerebro.find(k)}
        name, gb = gpu.result()
        brains = {k: {"nome": a["nome"], "instalado": k in logins, "login": logins[k].result() if k in logins else False, "imagens": a["imagens"]}
                  for k, a in cerebro.AGENTS.items()}
    return {"placa": name or "", "gb": gb, "livre": shutil.disk_usage(ROOT).free // 2**30, "cerebros": brains, "config": current(),
            "token": bool(read_env().get("HA_TOKEN")), "vozes": VOICES, "cabelos": HAIR, "olhos": EYES}


# --- cérebro
def winget(pkg, name):
    if not shutil.which("winget"):
        print(f"O winget não existe neste Windows. Instale o {name} pelo site oficial e volte ao configurador.")
        return False
    print(f"Instalando o {name} (pacote oficial {pkg})...\n")
    return subprocess.run(["winget", "install", "--id", pkg, "-e", "--source", "winget", "--accept-source-agreements", "--accept-package-agreements"]).returncode == 0


def install(key):
    from . import cerebro
    a = cerebro.AGENTS[key]
    return winget(a["winget"], a["nome"])


def login(key):
    from . import cerebro
    a = cerebro.AGENTS[key]
    print(f"Entre na sua conta do {a['nome']}. O navegador deve abrir; siga o que aparecer aqui.\n")
    subprocess.run([cerebro.find(key), *a["login"]])
    return cerebro.logged(key) is not False


def try_brain(key):
    from . import cerebro
    try:
        return {"ok": True, "texto": "".join(cerebro.Agent(key).stream("Responda em português, em uma frase curta.", "Diga que está funcionando.")).strip()}
    except RuntimeError as e:
        return {"ok": False, "texto": str(e)}


# --- Home Assistant
def ha_url(s):
    s = s.strip().rstrip("/")
    if not re.match(r"https?://", s):
        s = "http://" + s
    host = re.match(r"(https?)://([^/]+)(.*)", s)
    if not host:
        return ""
    scheme, name, path = host.groups()
    if scheme == "http" and ":" not in name:
        name += ":8123"
    return f"{scheme}://{name}{path if path.startswith('/api/mcp') else '/api/mcp/assist'}"


def ha_test(url, token):
    """(funcionou, explicação)."""
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).encode(), {
        "Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            n = len(json.load(r)["result"]["tools"])
        return True, f"conectado, {n} ferramentas liberadas"
    except urllib.error.HTTPError as e:
        return False, {401: "o token não foi aceito", 404: "falta a integração Model Context Protocol Server no Home Assistant"}.get(e.code, f"erro {e.code}")
    except (OSError, ValueError, KeyError) as e:
        return False, f"não respondeu ({getattr(e, 'reason', e)})"


def try_house(x):
    url = ha_url(x.get("url", ""))
    ok, why = ha_test(url, x.get("token") or read_env().get("HA_TOKEN", ""))
    return {"ok": ok, "texto": why, "url": url}


def enter_house(x):
    from .entrar_casa import enter
    url = ha_url(x.get("url", ""))
    try:
        token = enter(url.split("/api/")[0], x.get("nome") or "Helena")
    except RuntimeError as e:
        return {"ok": False, "entrou": False, "texto": str(e), "url": url}
    return {**try_house({"url": url, "token": token}), "entrou": True, "token": token}


def save(x):
    """x: as escolhas da janela. O que ela não mostra continua como estava."""
    cfg, env = current(), read_env()
    sec = lambda n: cfg.setdefault(n, {})
    name = re.sub(r"[^\w -]", "", x["nome"]).strip() or "Helena"
    sec("ativacao")["nomes"] = [name] + [n for n in (sec("ativacao").get("nomes") or [])[1:] if n != name]
    sec("permissoes")["administrador"] = x["pessoa"].strip()
    llm = sec("llm")
    if x["cerebro"] != llm.get("cerebro"):
        llm.pop("modelo_nuvem", None)
    llm.update(cerebro=x["cerebro"], imagens_na_nuvem=bool(x.get("imagens")))
    ha = sec("ha")
    ha["url"] = ha_url(x["url"]) if x.get("url") else ""
    if x.get("area") is not None:
        ha["area_padrao"] = x["area"].strip()
    if x.get("token"):
        env["HA_TOKEN"] = x["token"].strip()
    sec("voz").update(motor=x["motor"], voz=x["voz"])
    sec("personagem").update({k: x[k] for k in ("cabelo", "olhos") if x.get(k)})
    sec("rede")["ativa"] = bool(x.get("rede"))
    env["ASSISTENTE_NOME"] = name
    write(LOCAL, dump(cfg))
    write(ENV, "".join(f"{k}={v}\n" for k, v in env.items()))
    return {"ok": True}


def main(cmd, arg=""):
    if cmd in ("instalar", "entrar"):
        if not (install if cmd == "instalar" else login)(arg):
            input("\nNão deu certo. Enter fecha esta janela.")
            sys.exit(1)
        return
    read = lambda: json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    out = {"estado": state, "testar": lambda: try_brain(arg), "casa": lambda: try_house(read()), "entrar-casa": lambda: enter_house(read()), "gravar": lambda: save(read())}[cmd]()
    print("\n@" + json.dumps(out, ensure_ascii=False))         # a janela lê só a linha que começa com @


if __name__ == "__main__":
    main(*sys.argv[1:])
