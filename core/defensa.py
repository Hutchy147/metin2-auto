"""Defensa: qué hace el bot cuando un mob se queda encima de la veta mientras mina.

Hasta ahora el minero esperaba unas vueltas y se rendía con «mob». Acá, en ese caso:
  1. equipa el arma (minando lleva el pico: ver auto_m2/equipo.py);
  2. enciende el auto caza del juego (el mismo del modo 8, ya probado) para que el personaje pelee;
  3. espera a que no quede ningún mob cerca durante `calma` lecturas seguidas (o al tope de tiempo);
  4. APAGA el auto caza y VUELVE A EQUIPAR EL PICO. Si no puede dejarlo todo como estaba no sigue: el
     personaje quedaría cazando solo por el mapa, o sin pico para minar;
  5. el que llama vuelve a la veta y reintenta, hasta `max_defensas` veces.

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
                 calma: int = 3, cada: float = 2.0, reloj: Callable[[], float] = time.monotonic,
                 armar: Callable[[], bool] = lambda: True, picar: Callable[[], bool] = lambda: True) -> None:
        self.capturar, self.encender, self.apagar = capturar, encender, apagar
        self.armar, self.picar = armar, picar
        self.dormir, self.avisar, self.abortar = dormir, avisar, abortar
        self.radio, self.tope, self.calma, self.cada, self.reloj = radio, tope, max(1, calma), cada, reloj

    def hay_mobs(self) -> bool:
        return bool(vista.detectar(self.capturar()).mobs_cerca(self.radio))

    def defender(self) -> str:
        """'sin_mobs' | 'limpio' | 'tope' | 'no_equipo' | 'no_encendio' | 'abortado' | 'no_apago'."""
        if not self.hay_mobs():
            return "sin_mobs"
        self.avisar("Un mob no se va de la veta: equipo el arma y enciendo el auto caza para pelear.")
        if not self._reintentar(self.armar):
            self.avisar("No pude equipar el arma: no peleo.")
            # puede haber quedado a medias: se vuelve al pico (si ya estaba puesto, no hace nada)
            return "no_equipo" if self._reintentar(self.picar) else "no_apago"
        if not self.encender():
            self.avisar("No pude encender el auto caza: no peleo.")
            return "no_encendio" if self._reintentar(self.picar) else "no_apago"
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
            apagado = self._reintentar(self.apagar)
            pico = self._reintentar(self.picar)   # sin el auto caza peleando; el pico vuelve a la mano
        if not (apagado and pico):
            self.avisar("No pude dejar todo como estaba (auto caza apagado y pico puesto): hay que frenar todo.")
            return "no_apago"
        self.avisar(f"Defensa terminada: {resultado}. Auto caza apagado y pico puesto.")
        return resultado

    def _reintentar(self, paso: Callable[[], bool]) -> bool:
        """Lo intenta dos veces: apagar y volver al pico son lo que más importa que salga."""
        for _ in range(2):
            try:
                if paso():
                    return True
            except Exception:
                pass
            self.dormir(1.0)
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
            parar("tras defender no pude apagar el auto caza o volver a equipar el pico")
            return "abortado"
        if d != "limpio":
            break
        if not volver():
            avisar("No pude volver a la veta tras defender.")
            break
        resultado = minar()
    return resultado
