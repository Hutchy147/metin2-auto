"""Tablero entre las dos cuentas: la líder anota la veta que está picando y la segunda, que espera en «Elegir Servidor», va a la misma.

Un JSON (control/pareja/tablero.json) escrito de una: nunca se lee a medias."""
import json
import math
import os
import time
from typing import Callable, Optional

VIGENCIA = 20 * 60          # s: pasado eso, una veta anotada se da por vieja
MISMA = 14.0                # u: la misma veta


class Tablero:
    def __init__(self, carpeta: str, reloj: Callable[[], float] = time.time) -> None:
        self.ruta, self.reloj = os.path.join(carpeta, "tablero.json"), reloj
        os.makedirs(carpeta, exist_ok=True)

    def _leer(self) -> dict:
        try:
            with open(self.ruta, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _escribir(self, d: dict) -> None:
        tmp = f"{self.ruta}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        for n in range(5):                                 # la otra cuenta puede tenerlo abierto justo ahora
            try:
                os.replace(tmp, self.ruta)
                return
            except PermissionError:
                time.sleep(0.02 * (n + 1))
        os.replace(tmp, self.ruta)

    def publicar(self, canal: int, x: float, y: float, tipo: str) -> int:
        """Anota la veta y devuelve su número. Si es la última que se anotó (la dejó porque le pegaban y volvió), es el mismo."""
        d = self._leer()
        fresca = self.reloj() - float(d.get("t", 0)) <= VIGENCIA
        misma = fresca and d.get("canal") == canal and not d.get("agotada") and math.hypot(d["x"] - x, d["y"] - y) <= MISMA
        n = int(d.get("id", 0)) + (0 if misma else 1)
        self._escribir({"id": n, "canal": int(canal), "x": x, "y": y, "tipo": tipo, "t": self.reloj(), "abierta": True, "agotada": False})
        return n

    def vigente(self) -> Optional[dict]:
        d = self._leer()
        return d if d.get("abierta") and self.reloj() - float(d.get("t", 0)) <= VIGENCIA else None

    def cerrar(self, n: Optional[int] = None, agotada: bool = True) -> None:
        """La líder terminó con esa veta (sin número, con la que haya): la segunda ya no sale a buscarla."""
        d = self._leer()
        if d.get("abierta") and n in (None, d.get("id")):
            self._escribir({**d, "abierta": False, "agotada": agotada})
