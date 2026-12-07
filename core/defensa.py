"""Defensa: qué hace el bot cuando un mob se queda encima de la veta mientras mina.

Hasta ahora el minero esperaba unas vueltas y se rendía con «mob». Acá, en ese caso:
  1. enciende el auto caza del juego (el mismo del modo 8, ya probado) para que el personaje pelee;
  2. espera a que no quede ningún mob cerca durante `calma` lecturas seguidas (o al tope de tiempo);
  3. APAGA el auto caza. Si no puede apagarlo no sigue: el personaje quedaría cazando solo por el mapa;
  4. el que llama vuelve a la veta y reintenta, hasta `max_defensas` veces.

Solo pelea contra mobs (nombre rojo). Un jugador cerca no dispara la defensa.
"""
import time
from typing import Callable, Optional

import numpy as np

from core import vista

RADIO = 250  # px desde el personaje: igual que `_refrescar` del minero


class Defensa:
    def __init__(self, capturar: Callable[[], np.ndarray], encender: Callable[[], bool], apagar: Callable[[], bool],
                 dormir: Callable[[float], object], avisar: Callable[[str], None],
                 abortar: Callable[[], bool] = lambda: False, radio: float = RADIO, tope: float = 90.0,
                 calma: int = 3, cada: float = 2.0, reloj: Callable[[], float] = time.monotonic) -> None:
        self.capturar, self.encender, self.apagar = capturar, encender, apagar
        self.dormir, self.avisar, self.abortar = dormir, avisar, abortar
        self.radio, self.tope, self.calma, self.cada, self.reloj = radio, tope, max(1, calma), cada, reloj

    def hay_mobs(self) -> bool:
        return bool(vista.detectar(self.capturar()).mobs_cerca(self.radio))

    def defender(self) -> str:
        """'sin_mobs' | 'limpio' | 'tope' | 'no_encendio' | 'abortado' | 'no_apago'."""
        if not self.hay_mobs():
            return "sin_mobs"
        self.avisar("Un mob no se va de la veta: enciendo el auto caza para pelear.")
        if not self.encender():
            self.avisar("No pude encender el auto caza: no peleo.")
            return "no_encendio"
        resultado, tranquilo, inicio = "tope", 0, self.reloj()
        try:
            while self.reloj() - inicio < self.tope:
                if self.abortar():
                    resultado = "abortado"
                    break
                self.dormir(self.cada)
                tranquilo = 0 if self.hay_mobs() else tranquilo + 1
                if tranquilo >= self.calma:
                    resultado = "limpio"
                    break
        finally:
            apagado = self._apagar()
        if not apagado:
            return "no_apago"
        self.avisar(f"Defensa terminada: {resultado}. Auto caza apagado.")
        return resultado

    def _apagar(self) -> bool:
        """Reintenta una vez: es lo que más importa que salga."""
        for _ in range(2):
            try:
                if self.apagar():
                    return True
            except Exception:
                pass
            self.dormir(1.0)
        self.avisar("No pude apagar el auto caza: hay que frenar todo.")
        return False


def minar_defendiendo(minar: Callable[[], str], defender: Callable[[], str], volver: Callable[[], bool],
                      parar: Callable[[str], None], max_defensas: int = 2,
                      avisar: Callable[[str], None] = lambda _t: None) -> str:
    """Mina; si lo interrumpe un mob, defiende, vuelve a la veta y reintenta. Devuelve el último resultado de `minar`."""
    resultado = minar()
    defensas = 0
    while resultado == "mob" and defensas < max_defensas:
        defensas += 1
        d = defender()
        avisar(f"Defensa {defensas}/{max_defensas}: {d}")
        if d == "no_apago":
            parar("el auto caza quedó encendido tras defender y no pude apagarlo")
            return "abortado"
        if d != "limpio":
            break
        if not volver():
            avisar("No pude volver a la veta tras defender.")
            break
        resultado = minar()
    return resultado
