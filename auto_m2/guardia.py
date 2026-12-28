"""Guardia: corta el bot cuando algo sale mal, sin depender de los bucles del bot.

Un hilo aparte, cada ~0,5 s:
- si el juego pierde el foco mientras corre el modo radar (que hace clic y camina con W/A/D),
  suelta todas las teclas y corta (el bot queda en pausa y sigue si volvés, `Bot.perdio_foco`): si no, tecleaba en otra ventana;
- si quedan teclas apretadas y no hay ningún modo andando («huérfanas»: un hilo se colgó o
  murió a mitad de un tramo), las suelta.

Cada parada queda escrita en `paradas.log` con su causa (lo que el log común no resume).
El modo 8 (autocaza) no sostiene teclas: el guardia no lo corta por perder el foco.
"""
import logging
import os
import threading
import time
from typing import Callable, Optional

from core.config import BASE_DIR

log = logging.getLogger("guardia")

PARADAS_LOG = os.path.join(BASE_DIR, "paradas.log")


def registrar_parada(causa: str, modo: Optional[str] = None, ruta: Optional[str] = None) -> None:
    """Anota «fecha | modo | causa». Nunca levanta: un disco lleno no puede impedir la parada."""
    ruta = ruta or PARADAS_LOG
    linea = f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {modo or '-'} | {causa}\n"
    log.warning("Parada (%s): %s", modo or "sin modo", causa)
    try:
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(linea)
    except OSError:
        log.exception("No pude escribir %s", ruta)


class Guardia:
    """`activo()` da el id del modo andando (o None), `es_radar(id)` dice si ese modo hace clic y
    camina, `foco()` si el juego tiene el foco, `apretadas()` las teclas que el bot dejó apretadas,
    `soltar()` las suelta y `parar(causa)` frena el bot."""

    def __init__(self, *, activo: Callable[[], Optional[str]], es_radar: Callable[[str], bool],
                 foco: Callable[[], bool], apretadas: Callable[[], set], soltar: Callable[[], None],
                 parar: Callable[[str], None], periodo: float = 0.5, lecturas: int = 2,
                 gracia: float = 10.0, reloj: Callable[[], float] = time.monotonic) -> None:
        self._activo, self._es_radar, self._foco = activo, es_radar, foco
        self._apretadas, self._soltar, self._parar = apretadas, soltar, parar
        self.periodo, self.lecturas, self.gracia, self._reloj = periodo, max(1, lecturas), gracia, reloj
        self._sin_foco = 0
        self._huerfanas = 0
        self._visto: Optional[str] = None   # modo que vimos andando por última vez
        self._desde = 0.0                    # cuándo empezó
        self._fin = threading.Event()

    def revisar(self) -> Optional[str]:
        """Un ciclo. Devuelve la causa si cortó algo, si no None."""
        activo = self._activo()
        ahora = self._reloj()
        if activo != self._visto:
            self._visto, self._desde = activo, ahora
        self._sin_foco = 0 if self._foco() else self._sin_foco + 1
        apretadas = self._apretadas()

        # Teclas huérfanas: apretadas sin ningún modo que las sostenga.
        self._huerfanas = self._huerfanas + 1 if (apretadas and activo is None) else 0
        if self._huerfanas >= self.lecturas:
            causa = f"teclas huérfanas apretadas ({', '.join(sorted(apretadas))}): las suelto"
            self._soltar()
            self._huerfanas = 0
            registrar_parada(causa)
            return causa

        # Foco perdido con el modo radar (clic y W/A/D). Al recién prenderlo desde el HUD el foco
        # está en el HUD unos segundos: hay una gracia.
        if (activo and self._es_radar(activo) and self._sin_foco >= self.lecturas
                and ahora - self._desde >= self.gracia):
            causa = "el juego perdió el foco"
            self._soltar()
            self._parar(causa)
            self._soltar()  # por si el bucle alcanzó a apretar algo entre las dos
            self._sin_foco = 0
            return causa
        return None

    def _bucle(self) -> None:
        while not self._fin.wait(self.periodo):
            try:
                self.revisar()
            except Exception:
                log.exception("Falló un ciclo del guardia")

    def iniciar(self) -> None:
        threading.Thread(target=self._bucle, name="guardia", daemon=True).start()

    def cerrar(self) -> None:
        self._fin.set()
