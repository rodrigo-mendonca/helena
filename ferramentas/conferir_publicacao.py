"""Confere se algo pessoal ou secreto iria para o GitHub. Rode antes de publicar: python ferramentas/conferir_publicacao.py

Olha exatamente os arquivos que o Git levaria e procura os seus segredos, nomes e endereços. Não envia nem altera nada."""
import json, os, re, subprocess, sys, tempfile, tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = re.compile(r"(^|/)(\.env|config\.local\.toml|dados/.*|voz\.log|.*\.(pem|key|p12|senha|log|anterior))$")
PATTERNS = {"chave privada": r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "token (JWT)": r"eyJ[\w-]{15,}\.[\w-]{15,}\.[\w-]{10,}",
            "chave de API": r"\b(?:sk-[A-Za-z0-9_-]{20,}|xai-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|AIza[\w-]{30,})", "pasta de usuário": r"(?i)[a-z]:[\\/]+users[\\/]+(?!public)\w+",
            "e-mail": r"\b[\w.+-]+@(?!raspberrypi\.local|users\.noreply)[\w-]+\.[a-z]{2,}\b", "endereço da rede": r"\b(?:192\.168\.(?!0\.)\d+\.\d+|10\.\d+\.\d+\.\d+)\b"}


def files():
    """O que o Git levaria, mesmo que o repositório ainda não exista (usa um índice temporário fora do projeto)."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        git = ["git", f"--git-dir={ROOT / '.git'}"] if (ROOT / ".git").exists() else ["git", f"--git-dir={t}/g"]
        if len(git[1]) and not (ROOT / ".git").exists():
            subprocess.run(["git", "init", "-q", "--bare", f"{t}/g"], check=True)
        out = subprocess.run([*git, f"--work-tree={ROOT}", "ls-files", "-z", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, check=True).stdout
    return sorted({x for x in out.decode().split("\0") if x and (ROOT / x).is_file()})


def mine():
    """Palavras suas, tiradas dos arquivos locais: {palavra: de onde}."""
    out = {}
    if (ROOT / ".env").exists():
        for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
            k, _, v = line.partition("=")
            if v.strip() and k.strip() != "ASSISTENTE_NOME" and len(v.strip()) > 7:
                out[v.strip()] = f".env ({k.strip()})"
    if (ROOT / "config.local.toml").exists():
        c = tomllib.loads((ROOT / "config.local.toml").read_text(encoding="utf-8-sig"))
        if u := c.get("ha", {}).get("url"):
            out[re.sub(r"^\w+://|[:/].*$", "", u)] = "endereço do Home Assistant"
        if a := c.get("permissoes", {}).get("administrador"):
            out[a] = "nome do administrador"
    if (ROOT / "dados/pessoas.json").exists():
        for n in json.loads((ROOT / "dados/pessoas.json").read_text(encoding="utf-8")):
            out[n] = "pessoa conhecida"
    if u := os.environ.get("USERNAME"):
        out.setdefault(u, "usuário do Windows")
    out.pop("homeassistant.local", None)
    return {k: v for k, v in out.items() if len(k) > 2}


def owner():
    """O dono do repositório no GitHub já é público: aparece no endereço do projeto."""
    r = subprocess.run(["git", "config", "remote.origin.url"], cwd=ROOT, capture_output=True, text=True)
    m = re.search(r"github\.com[:/]([\w-]+)/", r.stdout)
    return m[1] if m else None


def main():
    words, bad, total, names, public = mine(), [], 0, files(), owner()
    for name in names:
        f = ROOT / name
        size = f.stat().st_size
        total += size
        if FORBIDDEN.search(name) and name != ".env.example":
            bad.append(f"{name}: este arquivo não deve ser publicado")
        if size > 50 * 2**20:
            bad.append(f"{name}: {size >> 20} MB; o GitHub recusa acima de 100 MB")
        raw = f.read_bytes()
        if b"\0" in raw[:8000] or name in ("web/vendor.js", "ferramentas/conferir_publicacao.py"):
            continue
        for i, line in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
            line = line.replace(public, "") if public else line
            for w, why in words.items():
                if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", line, re.I):
                    bad.append(f"{name}:{i}: {why}")
            for why, rx in PATTERNS.items():
                if re.search(rx, line):
                    bad.append(f"{name}:{i}: {why}")
    print(f"{len(names)} arquivos, {total / 2**20:.1f} MB")
    print("\n".join(bad) if bad else "Nada pessoal ou secreto encontrado.")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
