"""Ícone perto do relógio, início com o Windows, detecção de jogos e recuperação dos serviços."""
import ctypes, os, subprocess, sys, threading, time
from pathlib import Path
from .common import CFG, LOCAL, NOME, ROOT

HIDE = subprocess.CREATE_NO_WINDOW
EXE = ROOT / "Helena.exe"
LINK = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup/Helena (assistente de voz).lnk"
GAME_DIRS = ("\\steamapps\\common\\", "\\epic games\\", "\\xboxgames\\", "\\riot games\\", "\\gog games\\",
             "\\gog galaxy\\games\\", "\\ea games\\", "\\ubisoft game launcher\\games\\", "\\battle.net\\games\\")
NOT_GAME = {"wallpaper32.exe", "wallpaper64.exe", "epicgameslauncher.exe", "riotclientservices.exe", "steamwebhelper.exe",
            "riotclientux.exe", "blender.exe", "obs64.exe", "ui32.exe"}


def open_ui():
    """Mostra a tela, numa janela própria do Edge; sem ele, no navegador padrão."""
    from .ui import URL
    u = ctypes.WinDLL("user32")
    u.FindWindowW.restype = ctypes.c_void_p
    if h := u.FindWindowW("Chrome_WidgetWin_1", NOME):          # já está aberta: só traz para a frente
        u.ShowWindow(ctypes.c_void_p(h), 9)
        u.SetForegroundWindow(ctypes.c_void_p(h))
        return
    edge = next((p for v in ("ProgramFiles(x86)", "ProgramFiles")
                 if (p := Path(os.environ.get(v, "")) / "Microsoft/Edge/Application/msedge.exe").exists()), None)
    if edge:
        subprocess.Popen([str(edge), f"--app={URL}", "--window-size=1280,800"])
    else:
        os.startfile(URL)


def single():
    """Impede dois agentes ouvindo ao mesmo tempo."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    single.handle = k.CreateMutexW(None, False, "Local\\helena-agente-de-voz")
    return ctypes.get_last_error() != 183


def guard(agent):
    """Fecha junto com o Helena.exe que a abriu, ou quando ele pede (para trocar a configuração ou a versão)."""
    k = ctypes.WinDLL("kernel32")
    k.CreateEventW.restype = k.OpenProcess.restype = ctypes.c_void_p
    handles = [k.CreateEventW(None, False, False, "Local\\helena-fechar")]
    if (pid := os.environ.get("HELENA_PAI", "")).isdigit() and (p := k.OpenProcess(0x100000, False, int(pid))):
        handles.append(p)

    def wait():
        k.WaitForMultipleObjects(len(handles), (ctypes.c_void_p * len(handles))(*handles), False, 0xFFFFFFFF)
        agent.quit()
    threading.Thread(target=wait, daemon=True).start()


def autostart(on=None):
    if on is True:
        q = lambda p: str(p).replace("'", "''")
        exe, args = (EXE, "--inicio") if EXE.exists() else (sys.executable, "-X utf8 -m agent --inicio")   # sem o Helena.exe: rodando do código
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{q(LINK)}');$s.TargetPath='{q(exe)}';"
                        f"$s.Arguments='{args}';$s.WorkingDirectory='{q(ROOT)}';$s.IconLocation='{q(ROOT / 'web/logo.ico')}';$s.WindowStyle=7;$s.Save()"], check=True, creationflags=HIDE)
    elif on is False and LINK.exists():
        LINK.unlink()
    return LINK.exists()


def full_path(h):
    from .pc import k32, wintypes, u32
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(wintypes.HWND(h), ctypes.byref(pid))
    return pid.value, path_of(pid.value)


def path_of(pid):
    from .pc import k32, wintypes
    k32.OpenProcess.restype = wintypes.HANDLE
    p = k32.OpenProcess(0x1000, False, pid)
    if not p:
        return ""
    b, n, code = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024), wintypes.DWORD()
    k32.QueryFullProcessImageNameW(wintypes.HANDLE(p), 0, b, ctypes.byref(n))
    k32.GetExitCodeProcess(wintypes.HANDLE(p), ctypes.byref(code))
    k32.CloseHandle(wintypes.HANDLE(p))
    return b.value if code.value == 259 else ""      # 259: ainda rodando


def is_game(path):
    exe = path.lower().rsplit("\\", 1)[-1]
    extra = {x.lower() for x in CFG.get("jogos", {}).get("programas", [])}
    return exe in extra or exe not in NOT_GAME and any(d in path.lower() for d in GAME_DIRS)


class Watch:
    """Liga o modo jogo quando um jogo fica em primeiro plano e sai quando ele fecha."""

    def __init__(self, agent, log):
        self.a, self.log, self.pid, self.path, self.seen, self.fails = agent, log, None, "", 0, {}

    def game(self):
        from .pc import foreground
        if self.pid:
            if path_of(self.pid) != self.path:
                self.pid = None
                if self.a.gaming == "auto":
                    self.a.game_mode(False)
            return
        h = foreground()
        pid, path = full_path(h) if h else (0, "")
        self.seen = self.seen + 1 if is_game(path) else 0
        if self.seen >= 3:
            self.pid, self.path, self.seen = pid, path, 0
            if not self.a.gaming:
                self.log(f"[jogo detectado: {path.rsplit(chr(92), 1)[-1]}]")
                self.a.game_mode(True, "auto")

    def services(self):
        from . import escuta, ollama, preparar
        checks = {}
        if not escuta.LOCAL:
            checks["reconhecimento de fala"] = lambda: preparar.answers(CFG["stt"]["porta"])
        if preparar.BRAIN:
            checks["Ollama"] = ollama.alive
        for name, test in checks.items():
            if test():
                if self.fails.get(name, 0) >= 2:
                    self.log(f"[{name} voltou]")
                    if name != "Ollama":
                        threading.Thread(target=escuta.warm_stt, daemon=True).start()
                self.fails[name] = 0
                continue
            n = self.fails[name] = self.fails.get(name, 0) + 1
            if n == 2 or n > 2 and n % 10 == 0:
                self.log(f"[{name} parou; religando]")
                preparar.up(quiet=True) if preparar.DOCKER else ollama.ensure()

    def loop(self):
        i = 0
        while True:
            time.sleep(1)
            i += 1
            for every, f in ((1, lambda: self.a.extras.tick(i % 20 == 0)), (3, self.game if CFG.get('jogos', {}).get('automatico', True) else lambda: None), (15, self.services),
                             (10, self.a.speaker.revive)):
                if i % every == 0:
                    try:
                        f()
                    except Exception as e:
                        self.log("Falha na tarefa de fundo:", repr(e)[:200])


COLORS = {"espera": "#7a8089", "ouvindo": "#2fb573", "pensando": "#3d8bfd", "falando": "#f0a030", "mudo": "#d64545", "jogo": "#8b5cf6"}
LABEL = {"espera": "esperando o nome", "ouvindo": "ouvindo", "pensando": "pensando", "falando": "falando",
         "mudo": "microfone desligado", "jogo": "modo jogo"}


def tray(agent, name):
    import pystray
    from PIL import Image, ImageDraw

    def draw(state):
        im = Image.new("RGBA", (64, 64))
        d = ImageDraw.Draw(im)
        d.ellipse((2, 2, 62, 62), fill=COLORS[state])
        for x, h in ((17, 15), (24.5, 5), (32, 10), (39.5, 5), (47, 15)):   # o H da logo, em ondas de som
            d.rounded_rectangle((x - 2.5, 32 - h, x + 2.5, 32 + h), 2.5, fill="white")
        if state == "mudo":
            d.line((14, 14, 50, 50), fill="white", width=5)
        return im
    images = {s: draw(s) for s in COLORS}
    I = pystray.MenuItem
    bg = lambda f: lambda *_: threading.Thread(target=f, daemon=True).start()

    def leave(icon, _):
        icon.stop()
        agent.quit()
    def people():
        """Marcada: ela atende. Aqui só dá para bloquear; liberar exige a voz do administrador."""
        for x in list(agent.people.all):
            boss = agent.role(x) == "administrador"
            yield I(x + (" (administrador)" if boss else ""),
                    lambda *_, x=x: agent.set_role([x], "bloqueado"),
                    checked=lambda _, x=x: agent.served(x), enabled=not boss and agent.role(x) == "permitido")
    icon = pystray.Icon("helena", images["espera"], name, pystray.Menu(
        I(f"Abrir a tela da {name}", lambda *_: open_ui(), enabled=lambda _: bool(agent.ui)),
        I("Desligar microfone", lambda *_: agent.toggle_mic(), checked=lambda _: agent.muted, default=True),
        I("Modo jogo", bg(lambda: agent.game_mode(not agent.gaming)), checked=lambda _: bool(agent.gaming)),
        I("Conectar outro aparelho...", lambda *_: agent.net.guide(), visible=lambda _: hasattr(agent, "net")),
        I("Quem ela atende", pystray.Menu(people)),
        I("Ensinar a voz do administrador", bg(agent.teach)),
        I("Iniciar com o Windows", lambda *_: autostart(not autostart()), checked=lambda _: autostart()),
        I("Abrir registro", lambda *_: os.startfile(ROOT / "dados/agente.log")),
        I("Configurar de novo...", lambda *_: subprocess.Popen([str(EXE), "--configurar"], cwd=ROOT), visible=lambda _: EXE.exists()),
        I("Abrir configuração", lambda *_: subprocess.Popen(["notepad.exe", str(LOCAL if LOCAL.exists() else ROOT / "config.toml")])),
        I("Sair", leave)))

    def refresh():
        last = None
        while True:
            s = agent.state()
            if s != last:
                icon.icon, icon.title, last = images[s], f"{name}: {LABEL[s]}", s
            time.sleep(0.25)
    icon.run_detached()
    threading.Thread(target=refresh, daemon=True).start()
    return icon
