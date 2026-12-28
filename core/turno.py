"""Turno del mouse y el teclado entre dos bots, uno por cliente del juego (Mateo, 28/12: minar con dos cuentas a la vez).

Hay un solo mouse y un solo foco: el que camina, hace clic o lee la posición tiene el turno. Picando no hace falta: solo se mira el chat, y es
el rato que aprovecha la otra cuenta (medido en 12 h de Minar: junto a la veta se pica 260 min y se usa el mouse unos 100).

El turno es un byte trabado de un archivo: Windows lo suelta solo si el proceso se muere, así un bot colgado y cerrado no deja al otro esperando.
Adentro de un proceso lo comparten sus hilos (el minero y la poción): se cuentan los usos y se suelta con el último."""
import contextlib
import os
import threading
import time
from typing import Callable, Iterator

FRESCA = 2.0                # s que vale el aviso «estoy esperando» de la otra cuenta
CADA = 0.05                 # s entre intentos


class Turno:
    def __init__(self, carpeta: str, nombre: str, *, al_tomar: Callable[[], bool] = lambda: True, puede: Callable[[], bool] = lambda: True,
                 dormir: Callable[[float], None] = time.sleep, reloj: Callable[[], float] = time.monotonic) -> None:
        """`al_tomar`: trae mi ventana adelante; False si no pudo (y entonces no se toma). `puede`: False mientras la persona está en otra cosa."""
        os.makedirs(carpeta, exist_ok=True)
        self.carpeta, self.nombre = carpeta, nombre
        self.al_tomar, self.puede, self.dormir, self.reloj = al_tomar, puede, dormir, reloj
        self._l = threading.RLock()
        self._usos = 0
        self._fijo = False                                 # el uso largo, el del minero (`tomar` / `soltar`)
        self._fd = None
        self._desde = 0.0
        self.esperado = 0.0                                # s que esperó el minero en total: no los cuenta en sus topes

    # -- lo que usa el minero ------------------------------------------------
    @property
    def tengo(self) -> bool:
        return self._fijo

    @property
    def en_uso(self) -> bool:
        """Algún hilo de este bot lo tiene ahora."""
        return self._usos > 0

    def tomar(self, parado: Callable[[], bool] = lambda: False) -> bool:
        """Espera el turno. False si lo pararon antes."""
        if self._fijo:
            return True
        t0 = self.reloj()
        self._fijo = self._entrar(parado)
        self.esperado += self.reloj() - t0
        return self._fijo

    def soltar(self) -> None:
        if self._fijo:
            self._fijo = False
            self._salir()

    def ceder(self, parado: Callable[[], bool] = lambda: False, minimo: float = 3.0) -> bool:
        """Si la otra cuenta espera y ya lo tuve `minimo` s, se lo dejo y lo vuelvo a pedir. Sin teclas apretadas. True si lo dejó: el mouse
        quedó en cualquier lado. Si en el medio lo pararon, `tengo` queda en False."""
        if not self._fijo or self.reloj() - self._desde < minimo or not self.otra_espera():
            return False
        self.soltar()
        fin = self.reloj() + 1.0
        while self.otra_espera() and self.reloj() < fin and not parado():      # hasta que lo agarre
            self.dormir(CADA)
        self.tomar(parado)
        return True

    @contextlib.contextmanager
    def prestado(self, parado: Callable[[], bool] = lambda: False) -> Iterator[bool]:
        """El turno por un momento (una tecla, un clic). Da False si lo pararon esperando: entonces no hay que tocar nada."""
        ok = self._entrar(parado)
        try:
            yield ok
        finally:
            if ok:
                self._salir()

    # -- la traba -----------------------------------------------------------
    def _entrar(self, parado: Callable[[], bool]) -> bool:
        aviso = float("-inf")
        try:
            while not parado():
                with self._l:
                    if self._usos:
                        self._usos += 1
                        return True
                    if self.puede() and self._trabar():
                        if self.al_tomar():
                            self._usos, self._desde = 1, self.reloj()
                            return True
                        self._destrabar()
                if self.puede() and time.time() - aviso > FRESCA / 4:
                    aviso = time.time()
                    self._avisar()
                self.dormir(CADA)
            return False
        finally:
            if aviso > 0:
                with contextlib.suppress(OSError):
                    os.remove(self._marca())

    def _salir(self) -> None:
        with self._l:
            self._usos -= 1
            if self._usos == 0:
                self._destrabar()

    def _trabar(self) -> bool:
        import msvcrt
        fd = os.open(os.path.join(self.carpeta, "turno.lock"), os.O_RDWR | os.O_CREAT)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        return True

    def _destrabar(self) -> None:
        import msvcrt
        fd, self._fd = self._fd, None
        if fd is not None:
            with contextlib.suppress(OSError):
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            os.close(fd)

    # -- «estoy esperando» ----------------------------------------------------
    def _marca(self) -> str:
        return os.path.join(self.carpeta, f"quiere_{self.nombre}")

    def _avisar(self) -> None:
        with contextlib.suppress(OSError), open(self._marca(), "w") as f:
            f.write("1")

    def otra_espera(self) -> bool:
        with contextlib.suppress(OSError):
            for a in os.listdir(self.carpeta):
                if a.startswith("quiere_") and a != f"quiere_{self.nombre}":
                    with contextlib.suppress(OSError):
                        if time.time() - os.path.getmtime(os.path.join(self.carpeta, a)) < FRESCA:
                            return True
        return False
