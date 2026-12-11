"""Turno compartido del mouse y el teclado entre varias instancias del bot (un cliente de Metin2 por instancia).

Hay un solo mouse y un solo foco: solo una instancia a la vez puede caminar, hacer clic o leer la posición (que pide
el mouse sobre la flecha del minimapa). Lo que NO necesita el turno es esperar el resultado de minar: ahí solo se
mira el chat, y es el tiempo que aprovecha el otro cliente.

- `adquirir()` espera el turno (mutex de Windows con nombre, compartido entre procesos) y trae SU ventana al frente.
- `libre()` suelta el turno mientras se espera (minado) y lo vuelve a pedir al salir.
- `ceder()` es cortés: si otra instancia está esperando, le deja el turno un momento. Solo en puntos seguros
  (sin teclas apretadas).
Sin M2_VENTANA_N (una sola instancia) es un no-op: el bot se comporta como siempre.
"""
import contextlib
import ctypes
import os
import time
from typing import Callable, Optional

from core import windows

_ESPERA_FRESCA = 2.0      # una marca de «estoy esperando» vale mientras tenga menos de estos segundos


class Turno:
    def __init__(self, perfil: str, carpeta: str, hwnd: Callable[[], Optional[int]] = lambda: None,
                 nombre: str = "Local\\m2_turno", activo: bool = True,
                 abortar: Callable[[], bool] = lambda: False) -> None:
        self.activo, self.perfil, self.carpeta, self._hwnd, self.abortar = activo, perfil, carpeta, hwnd, abortar
        self._tengo = False
        self.cedido = False       # True mientras espero a propósito sin el turno (minando): no es «perdí el foco»
        self._h = None
        if activo and windows.IS_WINDOWS:
            self._h = ctypes.windll.kernel32.CreateMutexW(None, False, nombre)
            os.makedirs(carpeta, exist_ok=True)

    @property
    def tengo(self) -> bool:
        return self._tengo

    def _marca(self) -> str:
        return os.path.join(self.carpeta, f"quiere_{self.perfil}")

    def _otro_espera(self) -> bool:
        try:
            for f in os.listdir(self.carpeta):
                if f.startswith("quiere_") and f != f"quiere_{self.perfil}":
                    if time.time() - os.path.getmtime(os.path.join(self.carpeta, f)) < _ESPERA_FRESCA:
                        return True
        except OSError:
            pass
        return False

    def adquirir(self, tope: float = 120.0) -> bool:
        """Espera el turno (hasta `tope` s) y trae mi ventana al frente. False si se abortó o venció."""
        if not self.activo or self._h is None:
            return True
        if self._tengo:
            return True
        k32, inicio = ctypes.windll.kernel32, time.time()
        try:
            while time.time() - inicio < tope:
                if self.abortar():
                    return False
                try:
                    with open(self._marca(), "w") as f:      # «estoy esperando»: renueva el aviso
                        f.write(str(time.time()))
                except OSError:
                    pass
                r = k32.WaitForSingleObject(self._h, 200)
                if r in (0, 0x80):                           # WAIT_OBJECT_0 / WAIT_ABANDONED
                    self._tengo = True
                    hw = self._hwnd()
                    if hw:
                        windows.bring_to_front(hw)
                        time.sleep(0.15)
                    return True
            return False
        finally:
            try:
                os.remove(self._marca())
            except OSError:
                pass

    def soltar(self) -> None:
        if self._tengo and self._h is not None:
            ctypes.windll.kernel32.ReleaseMutex(self._h)
        self._tengo = False

    @contextlib.contextmanager
    def libre(self):
        """Suelta el turno mientras se espera sin tocar nada, y lo recupera al salir."""
        tenia = self._tengo
        self.soltar()
        self.cedido = tenia
        try:
            yield
        finally:
            self.cedido = False
            if tenia:
                self.adquirir()

    def ceder(self, pausa: float = 0.5) -> bool:
        """Si otra instancia espera, le deja el turno un momento. Llamar solo sin teclas apretadas.
        True si de verdad lo cedió: el otro pudo mover el mouse y hay que volver a ponerlo donde estaba."""
        if self._tengo and self._otro_espera():
            self.soltar()
            time.sleep(pausa)
            self.adquirir()
            return True
        return False
