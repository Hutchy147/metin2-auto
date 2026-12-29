"""Tablero entre las dos cuentas: la líder anota la veta que está picando y la segunda, que espera en «Elegir Servidor», va a la misma.

Un JSON (control/pareja/tablero.json) escrito de una: nunca se lee a medias."""
import contextlib
import json
import math
import os
import time
from typing import Callable, Optional

VIGENCIA = 20 * 60          # s: pasado eso, una veta anotada se da por vieja
MISMA = 14.0                # u: la misma veta
RECIENTE = 120.0            # s que vale lo que la otra cuenta dijo que no veía
SE_FUE = 99                 # ya la dio por agotada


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

    def sin_verla(self, quien: str, canal: Optional[int], x: Optional[float], y: Optional[float], n: int) -> int:
        """`quien` buscó la roca de esa veta y no la vio `n` veces seguidas (0: la vio; SE_FUE: ya la dejó). Devuelve cuántas lleva la otra
        cuenta con la misma veta. Un archivo por cuenta: ninguna pisa lo que anota la otra."""
        if canal is None or x is None or y is None:
            return 0
        carpeta, mio = os.path.dirname(self.ruta), f"sin_roca_{quien}.json"
        with contextlib.suppress(OSError):                 # es una ayuda: si no se pudo escribir, cada una sigue con lo suyo
            tmp = os.path.join(carpeta, f"{mio}.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"canal": canal, "x": x, "y": y, "n": n, "t": self.reloj()}, f)
            os.replace(tmp, os.path.join(carpeta, mio))
        otra = 0
        for a in os.listdir(carpeta):
            if a.startswith("sin_roca_") and a.endswith(".json") and a != mio:
                with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
                    with open(os.path.join(carpeta, a), encoding="utf-8") as f:
                        d = json.load(f)
                    if d["canal"] == canal and self.reloj() - d["t"] <= RECIENTE and math.hypot(d["x"] - x, d["y"] - y) <= MISMA:
                        otra = max(otra, int(d["n"]))
        return otra

    def cerrar(self, n: Optional[int] = None, agotada: bool = True) -> None:
        """La líder terminó con esa veta (sin número, con la que haya): la segunda ya no sale a buscarla."""
        d = self._leer()
        if d.get("abierta") and n in (None, d.get("id")):
            self._escribir({**d, "abierta": False, "agotada": agotada})
