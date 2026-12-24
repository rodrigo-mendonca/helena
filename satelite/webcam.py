"""A webcam deste aparelho. Só abre quando alguém pede, fecha em seguida e não grava nada em disco.
Usada pelo computador principal (agent/webcam.py) e pelos convidados (helena_sala.py). Precisa do pacote av."""
import glob, os, time

WARM = 1.0                                     # segundos até a câmera acertar a luz


class NoCamera(RuntimeError):
    pass


def cameras(name=""):
    """[(nome, endereço)]. As virtuais (OBS, óculos de VR) só entram se o nome delas estiver na configuração."""
    try:
        import av
    except ImportError:
        return []
    if os.name != "nt":
        out = []
        for f in sorted(glob.glob("/dev/video*"), key=lambda f: (len(f), f)):
            try:
                with open(f"/sys/class/video4linux/{os.path.basename(f)}/name", encoding="utf-8") as x:
                    label = x.read().strip()
            except OSError:
                label = f
            if not label.startswith(("bcm2835", "rpi", "pisp", "unicam")):     # peças internas do Raspberry, não câmeras
                out.append((label, f))
    else:
        try:
            out = [(d.description, d.name) for d in av.enumerate_input_devices("dshow")
                   if "video" in (getattr(d, "media_types", None) or ["video"]) and "\\wave_" not in d.name and (name or d.name.startswith("@device_pnp"))]
        except Exception:
            out = []
    return [c for c in out if name.lower() in c[0].lower()]


def _open(where):
    import av
    kind, path = ("dshow", "video=" + where) if os.name == "nt" else ("v4l2", where)
    last = None
    for size in ({"video_size": "1280x720", "framerate": "30"}, {"video_size": "640x480"}, {}):
        try:
            return av.open(path, format=kind, options={**size, **({"rtbufsize": "64M"} if os.name == "nt" else {})})
        except Exception as e:                 # a câmera não tem este tamanho, ou está ocupada
            last = e
    raise last


def frames(seconds=0, name="", going=lambda: True, wide=640, rate=6):
    """Imagens JPEG. seconds = 0: uma foto só, em tamanho cheio. Senão, um vídeo leve por esse tempo."""
    found, box, last = cameras(name), None, None
    if not found:
        raise NoCamera("não achei nenhuma webcam ligada")
    for _, where in found:
        try:
            box = _open(where)
            break
        except Exception as e:
            last = e
    if box is None:
        raise NoCamera("a webcam não abriu; outro programa pode estar usando, ou o sistema não deu permissão") from last
    try:
        start, sent, pen, n = time.time(), 0.0, None, 0
        for f in box.decode(video=0):
            now = time.time()
            if not going() or seconds and now - start > seconds:
                return
            if now - start < (0 if seconds else WARM) or now - sent < 1 / rate:
                continue
            w = min(f.width, wide if seconds else 1280) // 2 * 2
            f = f.reformat(w, round(f.height * w / f.width) // 2 * 2, "yuvj420p")
            pen, n = pen or _pen(f), n + 1
            f.pts, f.time_base = n, pen.time_base
            data = b"".join(bytes(p) for p in pen.encode(f))
            sent = now
            if data:
                yield data
                if not seconds:
                    return
    finally:
        box.close()


def _pen(f):
    from fractions import Fraction
    import av
    c = av.CodecContext.create("mjpeg", "w")
    c.width, c.height, c.pix_fmt, c.time_base = f.width, f.height, "yuvj420p", Fraction(1, 30)
    c.options = {"qmin": "4", "qmax": "6"}
    c.thread_count = 1                         # cada imagem sai na hora
    return c
