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
            "riotclientux.exe", "blender.exe", "obs64.exe", "ui32.exe", "launchbox.exe", "bigbox.exe", "losslessscaling.exe", "vroidstudio.exe", "unity.exe", "unity hub.exe",
            "unrealeditor.exe", "crashpad_handler.exe", "crs-handler.exe", "unitycrashhandler64.exe", "unitycrashhandler32.exe", "crashreportclient.exe"}
NOT_DIRS = ("\\epic games\\launcher\\", "\\epic games\\ue_", "\\common\\steamvr\\", "\\common\\steamworks shared\\", "\\oculus\\support\\", "\\rewasd\\", "\\_commonredist\\")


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


def known_games():
    """O que o Windows já reconheceu como jogo (a lista da Game Bar, que vale para qualquer pasta) e as bibliotecas de VR da Meta."""
    import winreg as w
    exes, dirs = set(), set()

    def each(path, value, found):
        try:
            with w.OpenKey(w.HKEY_CURRENT_USER, path) as k:
                for i in range(w.QueryInfoKey(k)[0]):
                    try:
                        with w.OpenKey(k, w.EnumKey(k, i)) as x:
                            if v := str(w.QueryValueEx(x, value)[0]):
                                found(v.lower())
                    except OSError:
                        pass
        except OSError:
            pass
    each(r"System\GameConfigStore\Children", "MatchedExeFullPath", exes.add)
    each(r"Software\Oculus VR, LLC\Oculus\Libraries", "OriginalPath", lambda v: dirs.add(v.rstrip("\\") + "\\software\\"))
    return exes, dirs


def is_game(path, known=((), ())):
    p = path.lower()
    exe = p.rsplit("\\", 1)[-1]
    if exe in {x.lower() for x in CFG.get("jogos", {}).get("programas", [])}:
        return True
    if not p or exe in NOT_GAME or any(d in p for d in NOT_DIRS) or p.startswith(os.environ.get("SYSTEMROOT", r"C:\Windows").lower() + "\\"):
        return False
    return p in known[0] or p.startswith(tuple(known[1])) or any(d in p for d in GAME_DIRS) \
        or exe.endswith(("-win64-shipping.exe", "-wingdk-shipping.exe")) or os.path.exists(path[:-len(exe)] + "UnityPlayer.dll")     # feito na Unreal ou na Unity


class Watch:
    """Liga o modo jogo quando um jogo abre, mesmo sem estar na frente, e sai quando ele fecha."""

    def __init__(self, agent, log):
        self.a, self.log, self.pid, self.path, self.fails = agent, log, None, "", {}
        self.seen, self.gone, self.known, self.fresh = {}, 0, ((), ()), 0.0

    def open_games(self):
        """{pid: programa} dos jogos com janela aberta agora."""
        from .pc import windows
        if time.time() - self.fresh > 30:      # o Windows aprende jogos novos enquanto eles rodam
            self.known, self.fresh = known_games(), time.time()
        return {pid: path for pid, path in {full_path(h) for h, _, _ in windows()} if is_game(path, self.known)}

    def game(self):
        if self.pid and path_of(self.pid) == self.path:
            return
        now = self.open_games()
        self.seen = {pid: self.seen.get(pid, 0) + 1 for pid in now}
        ready = next((pid for pid, n in self.seen.items() if n >= 2), None)     # um atualizador que abre e some não conta
        if self.pid:                           # fechou; mas o iniciador do jogo pode ter aberto o jogo de verdade
            self.gone = 0 if now else self.gone + 1
            if ready:
                self.pid, self.path, self.gone = ready, now[ready], 0
            elif self.gone >= 2:
                self.pid, self.gone = None, 0
                if self.a.gaming == "auto":
                    self.log("[o jogo fechou]")
                    self.a.game_mode(False)
        elif ready:
            self.pid, self.path = ready, now[ready]
            self.log(f"[jogo detectado: {self.path.rsplit(chr(92), 1)[-1]}]")
            if not self.a.gaming:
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
