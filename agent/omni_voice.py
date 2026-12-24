"""Processo separado da voz OmniVoice. Mesma conversa de qwen_voice.py: entrada em linhas JSON {"id", "text"} ou {"stop": id};
saída com cabeçalho (id, tamanho) + PCM 24 kHz; tamanho 0 = fim, -1 = erro. Gera a frase inteira antes de tocar."""
import os, re, sys


MONTHS = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()


def spoken(t):
    """O que este modelo lê errado: datas e graus."""
    t = re.sub(r"\b(\d{1,2})/(0?[1-9]|1[0-2])\b(?!/?\d)", lambda m: f"{'primeiro' if int(m[1]) == 1 else int(m[1])} de {MONTHS[int(m[2]) - 1]}", t)
    t = re.sub(r"(\d)\s*°\s*C?\b", r"\1 graus", t)
    return re.sub(r"(\d)\s*[°º](?:C\b)?", r"\1 graus", t)


def make():
    os.environ.setdefault("HF_HUB_OFFLINE", "1")    # o modelo já foi baixado; não consulta a internet
    import numpy as np
    import torch
    name, ref, ref_text, steps, pace = sys.argv[1:6]
    try:
        from omnivoice import OmniVoice
        model = OmniVoice.from_pretrained(name, device_map="cuda:0", dtype=torch.float16)
    except OSError:                             # primeira vez neste computador
        os.environ["HF_HUB_OFFLINE"] = "0"
        import huggingface_hub.constants as c
        c.HF_HUB_OFFLINE = False
        model = OmniVoice.from_pretrained(name, device_map="cuda:0", dtype=torch.float16)
    voice = model.create_voice_clone_prompt(ref_audio=ref, ref_text=ref_text)

    def gen(text):
        text = spoken(text)
        x = np.asarray(model.generate(text=text, language="pt", voice_clone_prompt=voice, num_step=int(steps), speed=float(pace),
                                      pad_duration=0.03, fade_duration=0.02)[0], np.float32).ravel()
        loud = np.flatnonzero(np.abs(x) > 0.015)
        if not len(loud):
            return
        x = x[max(0, loud[0] - 720):loud[-1] + 4800]
        level = float(np.sqrt(np.mean(x[np.abs(x) > 0.02] ** 2))) if (np.abs(x) > 0.02).any() else 0.15
        x = np.tanh(x * min(4.0, 0.17 / level))  # todas as frases no mesmo volume
        pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
        for i in range(0, len(pcm), 4800):      # pedaços de 0,2 s: dá para cortar no meio
            yield pcm[i:i + 4800].tobytes()
        if torch.cuda.memory_reserved() > 3 << 30:   # frases de tamanhos diferentes vão acumulando sobras na placa
            torch.cuda.empty_cache()
    return gen


if __name__ == "__main__":
    from .qwen_voice import main
    main(make)
