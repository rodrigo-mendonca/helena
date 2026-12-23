"""Liga o Ollama direto no Windows, sem Docker. Usa o que a pessoa já tiver; senão, a versão portátil oficial em ollama/."""
import ctypes, json, os, shutil, subprocess, threading, time, urllib.error, urllib.parse, urllib.request
from ctypes import wintypes
from pathlib import Path
from .common import CFG, ROOT

HIDE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
URL, MODEL = CFG["llm"]["url"].rstrip("/"), CFG["llm"]["modelo"]
OURS = ROOT / "ollama/ollama.exe"
_lock, _job = threading.Lock(), None


def alive():
    try:
        urllib.request.urlopen(URL + "/api/version", timeout=3).close()
        return True
    except OSError:
        return False


def find():
    own = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
    return next((str(p) for p in (OURS, own) if p.is_file()), None) or shutil.which("ollama.exe")


def ensure(wait=60):
    """Responde? Se não, liga. O que ligamos fecha junto com este programa e devolve a memória da placa."""
    global _job
    with _lock:
        if alive():
            return True
        exe = find()
        if not exe or urllib.parse.urlparse(URL).hostname not in ("127.0.0.1", "localhost"):
            return False
        env = {**os.environ, "OLLAMA_HOST": urllib.parse.urlparse(URL).netloc, "OLLAMA_KEEP_ALIVE": "24h", "OLLAMA_FLASH_ATTENTION": "1",
               "OLLAMA_KV_CACHE_TYPE": "q8_0", "OLLAMA_NUM_PARALLEL": "1", "OLLAMA_MAX_LOADED_MODELS": "1"}
        if exe == str(OURS):
            env["OLLAMA_MODELS"] = str(ROOT / "models/ollama")       # tudo na nossa pasta: sai junto ao desinstalar
        (ROOT / "dados").mkdir(exist_ok=True)
        with open(ROOT / "dados/ollama.log", "wb") as out:
            p = subprocess.Popen([exe, "serve"], env=env, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=out, creationflags=HIDE)
        _job = _job or job()
        ctypes.WinDLL("kernel32").AssignProcessToJobObject(wintypes.HANDLE(_job), wintypes.HANDLE(int(p._handle)))
        end = time.time() + wait
        while time.time() < end and p.poll() is None:
            if alive():
                return True
            time.sleep(.3)
        return False


def job():
    """Grupo que o Windows encerra quando este processo termina, mesmo que ele caia."""
    class Limits(ctypes.Structure):          # JOBOBJECT_EXTENDED_LIMIT_INFORMATION; só o campo flags interessa
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD), ("a", ctypes.c_size_t * 2), ("b", wintypes.DWORD), ("c", ctypes.c_size_t),
                    ("d", wintypes.DWORD * 2), ("io", ctypes.c_uint64 * 6), ("e", ctypes.c_size_t * 4)]
    k = ctypes.WinDLL("kernel32")
    k.CreateJobObjectW.restype = wintypes.HANDLE
    h, x = k.CreateJobObjectW(None, None), Limits(flags=0x2000)
    k.SetInformationJobObject(wintypes.HANDLE(h), 9, ctypes.byref(x), ctypes.sizeof(x))
    return h


def pull():
    """Baixa o modelo de linguagem, se ainda não existe."""
    call = lambda path, timeout: urllib.request.urlopen(urllib.request.Request(URL + path, json.dumps({"model": MODEL}).encode(), {"Content-Type": "application/json"}), timeout=timeout)
    try:
        call("/api/show", 20).close()
        return
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    print(f"Baixando o modelo {MODEL}...", flush=True)
    last = None
    with call("/api/pull", 600) as r:
        for line in r:
            x = json.loads(line)
            if "error" in x:
                raise RuntimeError("O Ollama não conseguiu baixar o modelo: " + x["error"])
            if x.get("total") and (now := (x.get("completed", 0) >> 20, x["total"] >> 20)) != last:
                last = now
                print(f"  {MODEL}: {now[0]} de {now[1]} MB", flush=True)
