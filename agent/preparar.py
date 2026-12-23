"""Deixa tudo pronto antes de abrir: baixa os modelos que faltam, conferindo o conteúdo, e o Ollama."""
import hashlib, os, shutil, socket, subprocess, sys, time, urllib.request, zipfile
from pathlib import Path
from . import ollama
from .common import CFG, ROOT

DOCKER, BRAIN = CFG["servicos"]["docker"], CFG["llm"].get("cerebro", "ollama") == "ollama"
HIDE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GH, HF = "https://raw.githubusercontent.com/", "https://huggingface.co/"
PIPER = HF + "brunodbarros/piper-tts-pt_BR-helena-medium/resolve/6788f423a3b8af669f19b7155b5070df3d35c00e/pt_BR-helena-medium.onnx"
WHISPER = HF + "mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf/"
OLLAMA = ("ollama.zip", "https://github.com/ollama/ollama/releases/download/v0.40.25/ollama-windows-amd64.zip", "200af8fb0c11526e1f35fff6302edd18908e571da77d30a228eeed49a73b0ec1")
# destino: (endereço, SHA-256). Origem e licença de cada um em CREDITOS.md.
FILES = {
    "models/vad/silero_vad.onnx": (GH + "snakers4/silero-vad/57053ec6ef95ab4704d380e3ff5b98c2f093586c/src/silero_vad/data/silero_vad.onnx",
                                   "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"),
    "models/pessoas/resnet221.onnx": ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/wespeaker_en_voxceleb_resnet221_LM.onnx",
                                      "e6a9d43b06333420cf01b36c98b0c9b07ed3b07ed401c2eb164c1dd5577b3803"),
    "models/piper/pt_BR-helena-medium.onnx": (PIPER, "4b0c1da4abe96fdecbf3c581d4f14d6411fdc0600838b824453680387b36a5e4"),
    "models/piper/pt_BR-helena-medium.onnx.json": (PIPER + ".json", "092da5f6762e5533e3eea407ed5e8c5e21a589f5a11f2bcc4ef1455ffd1981d0"),
    "web/helena.vrm": (GH + "madjin/vrm-samples/e16eb187100149a315ad92c3c9968f1d5baa6c7d/vroid/stable/AvatarSample_A.vrm", "b86b0b8a66d48911431d6f920a5211a974226f83aa672eca3f3dfade58ac346e"),
    "web/androide.vrm": (GH + "madjin/vrm-samples/e16eb187100149a315ad92c3c9968f1d5baa6c7d/vroid/beta/Vita.vrm", "f2bf78f28a24e2f75f5ca0b6c3b646654c394e4b03592dfaa0d0633ef0972b4d"),
    "web/cabelo.vrm": (GH + "pixiv/three-vrm/5a3242b66124386c32b085c6693d9059040e72e5/packages/three-vrm/examples/models/VRM1_Constraint_Twist_Sample.vrm",
                       "12c2b97e95e700783a6a550dc0eee2d7880aeedccef9ae67bc4c5a2f0f2631a2"),
}

if not DOCKER:
    FILES.update({
        "models/whisper/config.json": (WHISPER + "config.json", "b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e"),
        "models/whisper/preprocessor_config.json": (WHISPER + "preprocessor_config.json", "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711"),
        "models/whisper/tokenizer.json": (WHISPER + "tokenizer.json", "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd"),
        "models/whisper/vocabulary.json": (WHISPER + "vocabulary.json", "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1"),
        "models/whisper/model.bin": (WHISPER + "model.bin", "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"),
    })


def fetch(dest, url, digest):
    f, part = ROOT / dest, ROOT / (dest + ".baixando")
    f.parent.mkdir(parents=True, exist_ok=True)
    h, got = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(url, timeout=30) as r, part.open("wb") as out:
            size = int(r.headers.get("Content-Length") or 0)
            while b := r.read(1 << 20):
                out.write(b)
                h.update(b)
                got += len(b)
                print(f"\r  {dest}: {got >> 20} de {size >> 20} MB" if size else f"\r  {dest}: {got >> 20} MB", end="", flush=True)
        print()
        if h.hexdigest() != digest:
            raise RuntimeError(f"{dest} veio diferente do esperado e foi descartado. Se continuar, avise em Issues.")
        os.replace(part, f)
    finally:
        part.unlink(missing_ok=True)


def files():
    need = {d: x for d, x in FILES.items() if not (ROOT / d).exists()}   # o que já existe fica: pode ser seu
    if need:
        print("Baixando os modelos que faltam:", flush=True)
    for d, (url, digest) in need.items():
        fetch(d, url, digest)


def docker():
    ok = lambda: subprocess.run(["docker", "info"], capture_output=True, creationflags=HIDE).returncode == 0
    if not ok():
        app = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Docker/Docker/Docker Desktop.exe"
        if not app.exists():
            raise RuntimeError("O Docker Desktop não está instalado. Abra o configurador para instalar.")
        print("Iniciando o Docker Desktop...", flush=True)
        os.startfile(app)
        end = time.time() + 300
        while not ok():
            if time.time() > end:
                raise RuntimeError("O Docker Desktop não ficou pronto em 5 minutos. Abra-o e veja se ele pede algo.")
            time.sleep(3)


def ours(name):
    """O contêiner foi criado por esta pasta?"""
    r = subprocess.run(["docker", "inspect", name, "--format", '{{index .Config.Labels "com.docker.compose.project.working_dir"}}'],
                       capture_output=True, encoding="utf-8", errors="replace", creationflags=HIDE)
    return r.returncode == 0 and os.path.normcase(os.path.normpath(r.stdout.strip())) == os.path.normcase(str(ROOT))


def answers(port):
    try:
        socket.create_connection(("127.0.0.1", port), 2).close()
        return True
    except OSError:
        return False


def needed():
    return {"wyoming-whisper": 10300, **({"ollama": 11434} if BRAIN else {})}


def up(quiet=False):
    """Só com docker = true. Liga o que falta; um Ollama (ou Whisper) que a pessoa já tenha na mesma porta é aproveitado, sem mexer nele."""
    names = [n for n, port in needed().items() if ours(n) or not answers(port)]
    if names:
        subprocess.run(["docker", "compose", "--progress", "plain", "up", "-d", *names], cwd=ROOT, check=not quiet, creationflags=HIDE,
                       stderr=subprocess.DEVNULL if quiet else subprocess.STDOUT, stdout=subprocess.DEVNULL if quiet else None, timeout=120 if quiet else None)


def portable_ollama():
    pack, new = ROOT / OLLAMA[0], ROOT / "ollama.novo"
    print("O Ollama não está neste PC. Baixando a versão portátil oficial:", flush=True)
    fetch(*OLLAMA)
    print("Preparando o Ollama...", flush=True)
    shutil.rmtree(new, ignore_errors=True)
    with zipfile.ZipFile(pack) as z:
        z.extractall(new)
    pack.unlink()
    os.replace(new, ROOT / "ollama")


def services():
    if DOCKER:
        docker()
        print("Ligando os serviços do Docker (a primeira vez baixa cerca de 28 GB)...", flush=True)
        up()
        for _ in range(60):
            if not BRAIN or ollama.alive():
                break
            time.sleep(1)
    elif BRAIN and not ollama.alive() and not ollama.find():
        portable_ollama()
    if BRAIN:
        if not (ollama.alive() or ollama.ensure()):
            raise RuntimeError("O Ollama não respondeu. Veja dados/ollama.log.")
        ollama.pull()


if __name__ == "__main__":
    try:
        files()
        if "--so-arquivos" not in sys.argv:
            services()
    except subprocess.CalledProcessError:
        print("\nO Docker não conseguiu ligar os serviços. O motivo está nos detalhes.")
        sys.exit(1)
    except (RuntimeError, OSError) as e:
        print("\n" + str(e))
        sys.exit(1)
