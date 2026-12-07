"""Cambiar entre el pico y el arma desde el inventario (tecla «i»), guiándose por capturas de los íconos.

Minando el personaje lleva el pico puesto; para pelear hay que equipar el arma y después volver al pico.
Las capturas de los dos íconos se sacan una vez con `python -m tools.capturar_equipo arma|pico|inventario`
y quedan en `core_templates/equipo/`. El ícono del que NO está equipado se ve en el inventario; el otro
está puesto. Por eso el resultado se verifica solo con esas capturas: al equipar el arma, su ícono tiene
que desaparecer del inventario y aparecer el del pico (el objeto que se cambia vuelve a la mochila).
"""
import logging
import os
import random
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from auto_m2 import humano
from core.config import TEMPLATES_DIR
from core.detection import load_template, match_template

log = logging.getLogger("equipo")

CARPETA = os.path.join(TEMPLATES_DIR, "equipo")
NOMBRES = ("arma", "pico")
UMBRAL = 0.85  # un ícono idéntico da ~1,0; sin él en pantalla, bastante menos


def cargar_plantillas(carpeta: str = CARPETA) -> Dict[str, np.ndarray]:
    """Los íconos que existan en `carpeta` (arma.png, pico.png)."""
    out: Dict[str, np.ndarray] = {}
    for nombre in NOMBRES:
        img = load_template(os.path.join(carpeta, f"{nombre}.png")) if os.path.exists(os.path.join(carpeta, f"{nombre}.png")) else None
        if img is not None:
            out[nombre] = img
    return out


Accion = Callable[[int, int], None]


class Equipo:
    def __init__(self, capturar: Callable[[], np.ndarray], a_pantalla: Callable[[int, int], Optional[Tuple[int, int]]],
                 acciones: Dict[str, Accion], tocar: Callable[[str], None], apartar: Callable[[], None],
                 dormir: Callable[[float], object], avisar: Callable[[str], None], plantillas: Dict[str, np.ndarray],
                 region: Optional[Tuple[int, int, int, int]] = None, orden: Optional[List[str]] = None,
                 umbral: float = UMBRAL, tecla: str = "i", rng=random) -> None:
        self.capturar, self.a_pantalla, self.acciones = capturar, a_pantalla, acciones
        self.tocar, self.apartar, self.dormir, self.avisar = tocar, apartar, dormir, avisar
        self.plantillas, self.region, self.umbral, self.tecla, self.rng = plantillas, region, umbral, tecla, rng
        self.orden = [a for a in (orden or list(acciones)) if a in acciones]

    # -- lectura ------------------------------------------------------------

    def listo(self) -> bool:
        """Están las dos capturas y hay al menos una forma de hacer clic."""
        return all(n in self.plantillas for n in NOMBRES) and bool(self.orden)

    def _buscar(self, nombre: str, frame: np.ndarray) -> Optional[Tuple[int, int]]:
        """Centro (x, y) del ícono en coordenadas del juego, dentro de la ventana del inventario si se marcó."""
        ox, oy = 0, 0
        zona = frame
        if self.region:
            ox, oy, w, h = self.region
            zona = frame[oy:oy + h, ox:ox + w]
        plantilla = self.plantillas[nombre]
        ok, _, (x, y) = match_template(zona, plantilla, self.umbral)
        if not ok:
            return None
        return ox + x + plantilla.shape[1] // 2, oy + y + plantilla.shape[0] // 2

    def _visible(self, frame: np.ndarray) -> bool:
        return any(self._buscar(n, frame) is not None for n in NOMBRES)

    # -- inventario ---------------------------------------------------------

    def _abrir(self) -> bool:
        """Deja el inventario abierto con algún ícono a la vista. «i» alterna: como mucho dos pulsaciones, así si
        no aparecen (otra página) el inventario queda como estaba."""
        if self._visible(self.capturar()):
            return True
        for _ in range(2):
            self.tocar(self.tecla)
            self.dormir(humano.espera(0.8, 1.3, self.rng))
            if self._visible(self.capturar()):
                return True
        return False

    def _cerrar(self) -> None:
        for _ in range(2):
            self.apartar()
            if not self._visible(self.capturar()):
                return
            self.tocar(self.tecla)
            self.dormir(humano.espera(0.6, 1.0, self.rng))

    # -- cambio -------------------------------------------------------------

    def _poner(self, objetivo: str, saliente: str) -> bool:
        """Equipa `objetivo` (su ícono está en el inventario) y deja `saliente` en la mochila."""
        if not self._abrir():
            self.avisar("No veo el inventario ni los íconos del arma y del pico: ¿están en la página que se abre?")
            self._cerrar()
            return False
        try:
            frame = self.capturar()
            pos = self._buscar(objetivo, frame)
            if pos is None:
                if self._buscar(saliente, frame) is not None:   # el pico está en la mochila: el arma ya está puesta
                    return True
                self.avisar(f"No encuentro el ícono de «{objetivo}» en el inventario.")
                return False
            for nombre in self.orden:
                destino = self.a_pantalla(*pos)
                if destino is None:
                    return False
                self.acciones[nombre](*humano.jitter(destino, 2, self.rng))
                self.dormir(humano.espera(0.8, 1.3, self.rng))
                self.apartar()
                self.dormir(0.3)
                frame = self.capturar()
                if self._buscar(objetivo, frame) is None and self._buscar(saliente, frame) is not None:
                    log.info("Equipo: %s puesto con %s", objetivo, nombre)
                    return True
                self.avisar(f"«{nombre}» no equipó el {objetivo}.")
            return False
        finally:
            self._cerrar()

    def armar(self) -> bool:
        """Equipa el arma (el pico vuelve a la mochila)."""
        return self._poner("arma", "pico")

    def picar(self) -> bool:
        """Vuelve a equipar el pico (el arma vuelve a la mochila)."""
        return self._poner("pico", "arma")
