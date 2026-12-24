"""Controle nativo do Windows. De propósito, não existe ferramenta de shell."""
import base64, ctypes, io, json, math, re, subprocess, threading, time, urllib.parse, webbrowser
from ctypes import wintypes
from pathlib import Path
from rapidfuzz import fuzz, process
from .common import NeedConfirm, norm
from .deskdive import DeskDive
from .fila import Own

u32 = ctypes.windll.user32
k32 = ctypes.windll.kernel32
VK = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "enter": 0x0D, "esc": 0x1B, "tab": 9,
      "space": 0x20, "backspace": 8, "delete": 0x2E, "up": 0x26, "down": 0x28, "left": 0x25,
      "right": 0x27, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
      **{f"f{i}": 0x6F + i for i in range(1, 13)}}
MEDIA = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2}
SHELLS = {"windowsterminal.exe", "openconsole.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
          "conhost.exe", "wt.exe", "mintty.exe", "regedit.exe"}
RISKY = ("enviar", "send", "comprar", "buy", "pagar", "pay", "excluir", "apagar", "delete", "remover",
         "remove", "finalizar", "checkout", "publicar", "post", "transferir", "confirmar", "instalar",
         "install", "formatar", "submit", "desinstalar", "uninstall", "assinar")


def fn(name, desc, required=(), /, **props):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": list(required)}}}


S, I = {"type": "string"}, {"type": "integer"}
TOOLS = [
    fn("pc_open_app", "Abre um programa instalado neste computador", ["name"], name=S),
    fn("pc_window", "Foca, minimiza, maximiza ou fecha uma janela pelo título ou programa", ["action", "name"],
       action={"type": "string", "enum": ["focus", "minimize", "maximize", "close"]}, name=S),
    fn("pc_list_windows", "Lista as janelas abertas"),
    fn("pc_volume", "Volume deste computador: nível 0-100, ou mudança relativa, ou mudo",
       level=I, change=I, mute={"type": "boolean"}),
    fn("pc_media", "Controla a mídia tocando neste computador", ["action"],
       action={"type": "string", "enum": list(MEDIA)}),
    fn("pc_open_url", "Abre um site no navegador", ["url"], url=S),
    fn("pc_web_search", "Pesquisa no Google (ou youtube) no navegador", ["query"], query=S,
       site={"type": "string", "enum": ["google", "youtube"]}),
    fn("pc_type", "Digita um texto na janela ativa", ["text"], text=S),
    fn("pc_keys", "Pressiona um atalho, ex.: ctrl+t, alt+tab, enter", ["keys"], keys=S),
    fn("pc_click", "Clica em um botão, link ou campo da janela ativa pelo texto visível. Use primeiro.",
       ["name"], name=S),
    fn("pc_click_visual", "Clica em algo da tela pela aparência. Só use se pc_click falhar.", ["description"],
       description=S),
    fn("pc_mouse", "Mexe o mouse: move, rola a página, clique duplo, clique direito ou circle (girar o ponteiro). Mexer o mouse é move, não scroll. target: descrição do que está na tela "
       "(sem target, age onde o mouse está). direction: só para mover um pouco.", ["action"],
       action={"type": "string", "enum": ["move", "scroll_up", "scroll_down", "double_click", "right_click", "circle"]}, target=S,
       direction={"type": "string", "enum": ["left", "right", "up", "down", "center"]}),
    fn("pc_deskdive", "Testa agora se o acesso ao DeskDive (controle de tela e mouse) está funcionando"),
    fn("pc_look", "Olha a tela e responde uma pergunta sobre ela", ["question"], question=S),
    fn("pc_webcam", "Webcam de um computador da casa: olha e conta o que vê, para 'olha pela webcam', 'você me vê?', 'o que eu tenho na mão?'. live=true só mostra ao vivo na tela. "
       "place: cômodo, só se disserem. Câmeras de segurança não são por aqui.", ["question"], question=S, place=S, live={"type": "boolean"}),
    fn("pc_lock", "Bloqueia a tela do computador"),
    fn("pc_power", "Desliga, reinicia ou suspende este computador", ["action"],
       action={"type": "string", "enum": ["shutdown", "restart", "sleep"]}),
]
READ = {"pc_list_windows", "pc_look", "pc_deskdive"}
QUICK = {"pc_volume", "pc_media", "pc_list_windows", "pc_webcam"}     # não dependem da janela que está na frente


def windows():
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        n = u32.GetWindowTextLengthW(h)
        cloaked = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(h), 14, ctypes.byref(cloaked), 4)
        if n and u32.IsWindowVisible(h) and not cloaked.value and not u32.GetWindow(wintypes.HWND(h), 4):
            b = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(h, b, n + 1)
            if b.value != "Program Manager":
                out.append((h, b.value, exe_of(h)))
        return True
    u32.EnumWindows(cb, 0)
    return out


def exe_of(h):
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(wintypes.HWND(h), ctypes.byref(pid))
    k32.OpenProcess.restype = wintypes.HANDLE
    p = k32.OpenProcess(0x1000, False, pid.value)
    if not p:
        return "?"
    b, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
    k32.QueryFullProcessImageNameW(wintypes.HANDLE(p), 0, b, ctypes.byref(n))
    k32.CloseHandle(wintypes.HANDLE(p))
    return Path(b.value).name.lower() or "?"


def foreground():
    u32.GetForegroundWindow.restype = wintypes.HWND
    return u32.GetForegroundWindow()


def tap(*codes):
    for c in codes:
        u32.keybd_event(c, 0, 0, 0)
    for c in reversed(codes):
        u32.keybd_event(c, 0, 2, 0)


class PC:
    said, trace, held = Own(str), Own(list), Own(bool)     # do pedido em andamento
    webcams = None           # webcam.py
    taped = Own()            # lista: em vez de agir, anota o que faria (rotinas.py)

    def __init__(self, vision, dry=False):
        self.dry, self.vision, self.lock = dry, vision, threading.Lock()
        raw = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
                             capture_output=True, encoding="utf-8", timeout=30,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout
        self.apps = {}
        for a in json.loads(raw or "[]"):
            if not norm(a["Name"]).startswith(("uninstall", "desinstalar")):
                self.apps.setdefault(norm(a["Name"]), (a["Name"], a["AppID"]))
        for alias, target in {"bloco de notas": "notepad", "calculadora": "calculator", "navegador": "firefox",
                              "explorador de arquivos": "file explorer", "configuracoes": "settings"}.items():
            if alias not in self.apps and target in self.apps:
                self.apps[alias] = self.apps[target]

    def find_app(self, name, cutoff=86):
        n = norm(name)
        if n in self.apps:
            return self.apps[n]
        starts = [k for k in self.apps if k.startswith(n + " ") or f" {n} " in f" {k} "] if len(n) > 2 else []
        if starts:
            return self.apps[min(starts, key=len)]
        hit = process.extractOne(n, self.apps.keys(), scorer=fuzz.ratio, score_cutoff=cutoff)
        return self.apps[hit[0]] if hit else None

    def call(self, name, args, confirmed=False):
        if name not in {t["function"]["name"] for t in TOOLS}:
            raise RuntimeError(f"ferramenta desconhecida: {name}")
        if name == "pc_web_search" and self.said and not re.search(
                r"google|youtube|navegador|site|video|abr|mostr", norm(self.said)):
            raise RuntimeError("A pessoa não pediu para abrir uma pesquisa. Use ag_search e responda falando.")
        if not confirmed:
            what = self.risky(name, args)
            if what:
                raise NeedConfirm(what, lambda: self.call(name, args, True))
        if self.taped is not None:
            self.taped.append((name, args))
            return True, "ok"
        if name not in QUICK:
            self.hold()
        if self.dry and name not in READ:
            r = True, "ok"
        else:
            r = True, getattr(self, name)(**args) or "ok"
        self.trace.append((name, args, r[1]))
        return r

    def pc_webcam(self, question="", place="", live=False):
        return self.webcams.show(place) if live else self.webcams.look(place, self.said or question)

    def hold(self):
        """Mouse, teclado e janelas são um só: até o pedido acabar, outra conversa não mexe. Senão, um texto cairia na janela errada."""
        if not self.held:
            if not self.lock.acquire(timeout=20):
                raise RuntimeError("O computador está ocupado com o pedido de outra pessoa.")
            self.held = True

    def free(self):
        if self.held:
            self.held = False
            self.lock.release()

    def risky(self, name, a):
        said = norm(self.said)
        if name == "pc_power":
            return {"shutdown": "desligar", "restart": "reiniciar", "sleep": "suspender"}[a["action"]] + " o computador"
        if name in ("pc_click", "pc_click_visual") or name == "pc_mouse" and a.get("action") in ("double_click", "right_click"):
            label = a.get("name") or a.get("description") or a.get("target") or ""
            if any(w in norm(label).split() for w in RISKY):
                return f"clicar em {label}"
        if name == "pc_keys":
            keys = set(norm(a["keys"].replace("+", " ")).split())
            if keys & {"enter", "return", "delete", "del"} and not any(
                    w in said for w in ("enter", "pesquis", "busca", "delete")):
                return f"pressionar {a['keys']}"
        return None

    def _no_shell(self):
        exe = exe_of(foreground())
        if exe in SHELLS:
            raise RuntimeError("Por segurança, não digito em terminais.")

    def pc_open_app(self, name):
        app = self.find_app(name)
        if not app:
            raise RuntimeError(f"Não achei o programa {name}")
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app[1]])
        return f"abrindo {app[0]}"

    def _window(self, name):
        n, best = norm(name), (0, None)
        for w in windows():
            s = max(fuzz.partial_ratio(n, norm(w[1])), fuzz.ratio(n, norm(w[2].removesuffix(".exe"))))
            if s > best[0]:
                best = (s, w)
        if best[0] < 85:
            raise RuntimeError(f"Não achei a janela {name}")
        return best[1]

    def pc_window(self, action, name):
        h, title, _ = self._window(name)
        hw = wintypes.HWND(h)
        if action == "close":
            u32.PostMessageW(hw, 0x10, 0, 0)  # WM_CLOSE: o programa ainda pergunta se quer salvar
        elif action == "minimize":
            u32.ShowWindow(hw, 6)
        else:
            if action == "maximize" or u32.IsIconic(hw):
                u32.ShowWindow(hw, 3 if action == "maximize" else 9)
            tap(0x12)  # o Windows só permite trocar o foco após uma entrada
            u32.SetForegroundWindow(hw)
        return f"{action}: {title}"

    def pc_list_windows(self):
        return "\n".join(f"{t} [{e}]" for _, t, e in windows())

    def pc_volume(self, level=None, change=None, mute=None):
        import comtypes
        from pycaw.pycaw import AudioUtilities
        comtypes.CoInitialize()
        v = AudioUtilities.GetSpeakers().EndpointVolume
        if mute is not None:
            v.SetMute(int(mute), None)
            return "mudo" if mute else "som ligado"
        if level is None:
            level = round(v.GetMasterVolumeLevelScalar() * 100) + (change or 0)
        level = max(0, min(100, int(level)))
        v.SetMasterVolumeLevelScalar(level / 100, None)
        return f"volume em {level}%"

    def pc_media(self, action):
        tap(MEDIA[action])

    def pc_open_url(self, url):
        if "://" not in url:
            url = "https://" + url
        if urllib.parse.urlparse(url).scheme not in ("http", "https"):
            raise RuntimeError("Só abro endereços http ou https.")
        webbrowser.open(url)

    def pc_web_search(self, query, site="google"):
        base = "https://www.youtube.com/results?search_query=" if site == "youtube" else "https://www.google.com/search?q="
        webbrowser.open(base + urllib.parse.quote_plus(query))

    def pc_type(self, text):
        self._no_shell()
        if len(text) > 2000:
            raise RuntimeError("Texto longo demais.")
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            # Quebra de linha viraria Enter, que precisa passar pela confirmação.
            clean = re.sub(r"[{}]", lambda m: "{%s}" % m[0], " ".join(text.split()))
            auto.SendKeys(clean, interval=0.003, waitTime=0)

    def pc_keys(self, keys):
        parts = norm(keys.replace("+", " ")).split()
        parts = [{"control": "ctrl", "escape": "esc", "return": "enter", "del": "delete", "windows": "win"}.get(p, p)
                 for p in parts]
        if "win" in parts and set(parts) & {"r", "x"}:
            raise RuntimeError("Atalho bloqueado por segurança.")
        if not set(parts) & {"alt", "win"}:
            self._no_shell()
        codes = [VK.get(p) or (ord(p.upper()) if len(p) == 1 and p.isascii() and p.isalnum() else None) for p in parts]
        if not codes or None in codes:
            raise RuntimeError(f"Não conheço o atalho {keys}")
        tap(*codes)

    def pc_click(self, name):
        import uiautomation as auto
        self._no_shell()
        want, best, end = norm(name), (0, None), time.time() + 2.5
        kinds = {"ButtonControl", "HyperlinkControl", "MenuItemControl", "TabItemControl", "ListItemControl",
                 "CheckBoxControl", "RadioButtonControl", "EditControl", "ComboBoxControl", "TreeItemControl",
                 "SplitButtonControl"}
        with auto.UIAutomationInitializerInThread():
            root = auto.ControlFromHandle(foreground())
            for c, _ in auto.WalkControl(root, maxDepth=25):
                if time.time() > end:
                    break
                if c.ControlTypeName in kinds and c.Name:
                    s = fuzz.ratio(want, norm(c.Name))
                    if want and f" {want} " in f" {norm(c.Name)} ":
                        s = max(s, 88)
                    if s > best[0] and not c.IsOffscreen:
                        best = (s, c)
                        if s == 100:
                            break
            if best[0] < 80 and (app := self.find_app(name, cutoff=95)):
                return self.pc_open_app(app[0])     # não está na janela, mas é um programa: abre
            if best[0] < 80:
                raise RuntimeError(f"Não achei '{name}' na janela ativa")
            c = best[1]
            label = c.Name
            if any(w in norm(label).split() for w in RISKY) and not any(w in want.split() for w in RISKY):
                raise RuntimeError(f"O botão encontrado é '{label}', que é sensível. Peça por ele pelo nome.")
            p = c.GetInvokePattern() if hasattr(c, "GetInvokePattern") else None
            if p:
                p.Invoke(waitTime=0)
            else:
                c.Click(simulateMove=False, waitTime=0)
            return f"cliquei em {label}"

    def pc_click_visual(self, description):
        with DeskDive() as d:
            x, y = self._locate(d, description)
            text, _ = d.tool("desktop_act", {"action": {"click": {
                "target": {"point": {"x": x, "y": y}}, "button": "left", "count": 1}}}, timeout=40)
            return text[:300]

    def _locate(self, d, description):
        _, img = d.tool("desktop_observe", {"max_size": [1280, 720]})
        if not img:
            raise RuntimeError("O DeskDive não devolveu a imagem da tela.")
        return self.vision.locate(img, description)

    def pc_mouse(self, action, target="", direction=""):
        if target:                                  # leva o mouse até o que foi descrito
            with DeskDive() as d:
                x, y = self._locate(d, target)
            left, top, w, h = (u32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
            u32.SetCursorPos(int(left + x * w), int(top + y * h))
        elif action == "circle":
            p = wintypes.POINT()
            u32.GetCursorPos(ctypes.byref(p))
            for i in range(121):                    # duas voltas em torno de onde está
                a = i / 60 * 2 * math.pi
                u32.SetCursorPos(int(p.x + 130 * (math.cos(a) - 1)), int(p.y + 130 * math.sin(a)))
                time.sleep(0.012)
        elif action == "move":
            if not direction:
                raise RuntimeError("Falta dizer para onde mover o mouse.")
            p, w, h = wintypes.POINT(), u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
            u32.GetCursorPos(ctypes.byref(p))
            dx, dy = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1), "center": (0, 0)}[direction]
            x, y = (w // 2, h // 2) if direction == "center" else (p.x + dx * w // 6, p.y + dy * h // 6)
            u32.SetCursorPos(x, y)
        if action in ("scroll_up", "scroll_down"):
            u32.mouse_event(0x0800, 0, 0, ctypes.c_ulong(600 if action == "scroll_up" else -600), 0)
        elif action in ("double_click", "right_click"):
            down, up = (0x0002, 0x0004) if action == "double_click" else (0x0008, 0x0010)
            for _ in range(2 if action == "double_click" else 1):
                u32.mouse_event(down, 0, 0, 0, 0)
                u32.mouse_event(up, 0, 0, 0, 0)

    def pc_deskdive(self):
        with DeskDive() as d:
            _, img = d.tool("desktop_observe", {"max_size": [320, 180]})
        if not img:
            raise RuntimeError("O DeskDive abriu, mas não devolveu a imagem da tela.")
        return "DeskDive funcionando: vejo a tela e posso clicar e mexer o mouse"

    def pc_look(self, question):
        from PIL import ImageGrab
        im = ImageGrab.grab()
        im.thumbnail((1280, 1280))
        b = io.BytesIO()
        im.convert("RGB").save(b, "JPEG", quality=85)
        return self.vision.ask(base64.b64encode(b.getvalue()).decode(), question)

    def pc_lock(self):
        u32.LockWorkStation()

    def pc_power(self, action):
        if action == "sleep":
            ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
        else:
            subprocess.run(["shutdown", "/s" if action == "shutdown" else "/r", "/t", "5"], check=True)
