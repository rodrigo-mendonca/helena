"""Transforma fala em texto com o Whisper: dentro deste processo (padrão) ou no contêiner, com [servicos] docker = true."""
import asyncio, importlib.util, os, threading, time
from pathlib import Path
import numpy as np
from .common import CFG, NOME, ROOT, log

RATE = 16000
LOCAL = not CFG["servicos"]["docker"]
# Só contexto neutro. Nunca ponha comandos, "sim" ou "confirmo" aqui: em ruído, o Whisper repete este texto e poderia aprovar uma ação.
PROMPT = f"Conversa em português do Brasil com a assistente {NOME}."


class Whisper:
    def __init__(self):
        # as bibliotecas da NVIDIA já vieram com o PyTorch da voz: basta mostrar onde estão, sem carregar o PyTorch
        if (s := importlib.util.find_spec("torch")) and s.origin:
            lib = str(Path(s.origin).parent / "lib")
            os.environ["PATH"] = lib + os.pathsep + os.environ["PATH"]
            os.add_dll_directory(lib)
        import ctranslate2
        from faster_whisper import WhisperModel
        gpu = ctranslate2.get_cuda_device_count() > 0
        if not gpu:
            log("Sem placa NVIDIA: vou entender a fala pelo processador, bem mais devagar.")
        self.lock = threading.Lock()
        self.model = WhisperModel(str(ROOT / "models/whisper"), device="cuda" if gpu else "cpu", compute_type="default" if gpu else "int8")

    def __call__(self, pcm):
        with self.lock:
            parts, _ = self.model.transcribe(np.frombuffer(pcm, np.int16).astype(np.float32) / 32768, language="pt", beam_size=1, initial_prompt=PROMPT, vad_filter=True)
            return " ".join(x.text for x in parts).strip()


_local, _making = None, threading.Lock()


def transcribe(pcm: bytes) -> str:
    global _local
    if not LOCAL:
        return remote(pcm)
    with _making:
        _local = _local or Whisper()
    return _local(pcm)


def remote(pcm):
    from wyoming.asr import Transcribe, Transcript
    from wyoming.audio import AudioChunk, AudioStart, AudioStop
    from wyoming.client import AsyncTcpClient

    async def go():
        async with AsyncTcpClient(CFG["stt"]["host"], CFG["stt"]["porta"]) as c:
            await c.write_event(Transcribe(language="pt").event())
            await c.write_event(AudioStart(RATE, 2, 1).event())
            for i in range(0, len(pcm), 8192):
                await c.write_event(AudioChunk(RATE, 2, 1, pcm[i:i + 8192]).event())
            await c.write_event(AudioStop().event())
            while (e := await c.read_event()) is not None:
                if Transcript.is_type(e.type):
                    return Transcript.from_event(e).text.strip()
        return ""
    return asyncio.run(asyncio.wait_for(go(), 10))


def warm_stt():
    """A primeira transcrição demora; gasta essa espera antes de alguém falar."""
    noise = (np.random.default_rng(0).normal(0, 300, RATE * 2)).astype(np.int16).tobytes()
    for i in range(3):
        try:
            return transcribe(noise)
        except Exception as e:
            if i == 2 or LOCAL:
                log("Não consegui ligar o reconhecimento de fala:", repr(e)[:300])
                return
            time.sleep(2)
