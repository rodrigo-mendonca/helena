"""Processo separado da voz Qwen3-TTS: assim a geração nunca atrasa o microfone, e
encerrar o processo devolve toda a memória da GPU.
Entrada: linhas JSON {"id", "text"} ou {"stop": id}. Saída: cabeçalho (id, tamanho) + PCM 24 kHz;
tamanho 0 = fim, -1 = erro."""
import json, os, queue, struct, sys, threading


def make():
    import numpy as np
    from faster_qwen3_tts import FasterQwen3TTS
    model_name, ref, ref_text = sys.argv[1:4]
    model = FasterQwen3TTS.from_pretrained(model_name, max_seq_len=700)

    def gen(text):
        limit = min(560, 40 + len(text) * 2)    # impede a voz de continuar sem fim
        started = False
        for audio, _, _ in model.generate_voice_clone_streaming(
                text=text, language="Portuguese", ref_audio=ref, ref_text=ref_text,
                chunk_size=4, temperature=0.8, max_new_tokens=limit):
            x = np.asarray(audio, np.float32).ravel()
            if not started:                     # às vezes ela respira antes de falar: corta o silêncio do começo
                loud = np.flatnonzero(np.abs(x) > 0.012)
                if not len(loud):
                    continue
                started, x = True, x[max(0, loud[0] - 960):]
            yield (np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes()

    return gen


def main(make=make):
    """make: carrega o modelo e devolve a função que gera a voz de um texto."""
    out = os.fdopen(os.dup(1), "wb", buffering=0)
    os.dup2(2, 1)                               # avisos das bibliotecas não sujam o áudio
    gen = make()
    for t in ("Aquecendo a voz.", "Pronto, já estou aqui para ajudar."):
        for _ in gen(t):
            pass
    jobs, stopped = queue.Queue(), [0]

    def read():
        for line in sys.stdin.buffer:
            m = json.loads(line)
            if "stop" in m:
                stopped[0] = max(stopped[0], m["stop"])
            else:
                jobs.put(m)
        os._exit(0)                             # o agente fechou
    threading.Thread(target=read, daemon=True).start()
    out.write(struct.pack("<ii", 0, 0))         # pronto
    while True:
        j = jobs.get()
        try:
            if j["id"] > stopped[0]:
                for pcm in gen(j["text"]):
                    if j["id"] <= stopped[0]:
                        break
                    out.write(struct.pack("<ii", j["id"], len(pcm)) + pcm)
            out.write(struct.pack("<ii", j["id"], 0))
        except Exception as e:
            print("ERRO", repr(e), file=sys.stderr, flush=True)
            out.write(struct.pack("<ii", j["id"], -1))


if __name__ == "__main__":
    main()
