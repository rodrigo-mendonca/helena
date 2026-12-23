"""Clique visual pelo MCP do DeskDive. Abre sob demanda: ele aceita um só controlador por vez."""
import json, os, queue, shutil, subprocess, threading, time
from pathlib import Path
from .common import CFG


def find():
    """Caminho do DeskDive (opcional). Sem ele, só o clique pela aparência fica de fora."""
    usual = Path(os.environ.get("LOCALAPPDATA", "")) / "DeskDive/bin/deskdive.exe"
    return CFG.get("deskdive", {}).get("exe") or (str(usual) if usual.is_file() else shutil.which("deskdive"))


class DeskDive:
    def __enter__(self):
        exe = find()
        if not exe:
            raise RuntimeError("O DeskDive não está instalado")
        self.p = subprocess.Popen([exe, "mcp", "--headless"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
                                  errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
        self.q, self.err, self.n = queue.Queue(), [], 0
        threading.Thread(target=self._pump, daemon=True).start()
        threading.Thread(target=lambda: self.err.extend(self.p.stderr), daemon=True).start()
        try:
            self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "agente-voz", "version": "1"}})
        except Exception:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        try:
            self.p.stdin.close()
            self.p.wait(2)
        except Exception:
            self.p.kill()

    def _pump(self):
        for line in self.p.stdout:
            self.q.put(line)
        self.q.put(None)

    def rpc(self, method, params, timeout=20):
        self.n += 1
        try:
            self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}) + "\n")
            self.p.stdin.flush()
        except OSError:
            pass  # o motivo aparece no stderr, tratado abaixo
        end = time.time() + timeout
        while time.time() < end:
            try:
                line = self.q.get(timeout=max(0.05, end - time.time()))
            except queue.Empty:
                break
            if line is None:
                time.sleep(0.1)
                msg = "".join(self.err)
                if "already holds" in msg:
                    raise RuntimeError("O DeskDive está em uso por outro programa, provavelmente o OpenBot.")
                raise RuntimeError("O DeskDive fechou: " + msg[-200:])
            m = json.loads(line)
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(m["error"].get("message"))
                return m["result"]
        raise RuntimeError("O DeskDive não respondeu.")

    def tool(self, name, args, timeout=20):
        r = self.rpc("tools/call", {"name": name, "arguments": args}, timeout)
        text = " ".join(c.get("text", "") for c in r["content"] if c["type"] == "text")
        if r.get("isError"):
            if "paused" in text:
                raise RuntimeError("O DeskDive pausou porque o mouse ou o teclado foi usado. Tente de novo sem mexer.")
            raise RuntimeError(text[:300])
        return text, next((c["data"] for c in r["content"] if c["type"] == "image"), None)
