"""Várias conversas ao mesmo tempo com uma placa de vídeo só: o que é pesado tem fila, e cada conversa guarda o próprio estado."""
import contextlib, threading, time


class Line:
    """Fila justa para um recurso pesado (o modelo, a voz). Quem espera pode desistir, e a vez passa entre as conversas."""

    def __init__(self, size=1):
        self.size, self.cv, self.waiting, self.using, self.n = size, threading.Condition(), [], 0, 0

    @contextlib.contextmanager
    def turn(self, cancelled=lambda: False, rank=lambda: 0, late=None, after=2.5):
        """Entrega True na sua vez, ou False se cancelled() antes disso. rank: menor passa na frente.
        late: chamada uma vez, se a espera passar de `after` segundos."""
        with self.cv:
            self.n += 1
            me, start = (rank, self.n), time.time()
            self.waiting.append(me)
        mine = False
        try:
            while not mine and not cancelled():
                with self.cv:
                    if self.using < self.size and min(self.waiting, key=lambda x: (x[0](), x[1])) is me:
                        self.waiting.remove(me)
                        self.using += 1
                        mine = True
                        self.cv.notify_all()
                        break
                    self.cv.wait(0.05)         # curto: percebe logo quem desistiu
                if late and time.time() - start > after:
                    late, tell = None, late
                    tell()
            yield mine
        finally:
            with self.cv:
                if mine:
                    self.using -= 1
                elif me in self.waiting:
                    self.waiting.remove(me)
                self.cv.notify_all()


class Own:
    """Atributo com um valor para cada thread. Cada conversa atende os pedidos na própria thread, então o que uma
    está fazendo (quem fala, o que disse, quais ferramentas usou) nunca se mistura com a outra."""

    def __init__(self, make=lambda: None):
        self.make, self.slot = make, "_own_"

    def __set_name__(self, cls, name):
        self.slot += name

    def _here(self, obj):
        return obj.__dict__.setdefault(self.slot, threading.local())

    def __get__(self, obj, cls=None):
        if obj is None:
            return self
        here = self._here(obj)
        if not hasattr(here, "v"):
            here.v = self.make()
        return here.v

    def __set__(self, obj, value):
        self._here(obj).v = value
