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
VOY = 180.0                 # s que vale «voy a esta veta»: picando se renueva en cada intento


def misma(canal, x, y, canal2, x2, y2) -> bool:
    """¿Es la misma veta?"""
    return canal == canal2 and None not in (x, y, x2, y2) and math.hypot(x - x2, y - y2) <= MISMA


def destino(t: dict, hechas) -> Optional[tuple]:
    """A dónde va la segunda: (x, y, tipo). Primero a la otra Lágrima de ese canal, si hay (Mateo, 29/12: una cuenta a cada una); si no, a la de la
    líder. `hechas`: [(canal, x, y)] de las que ya terminó. None si no queda ninguna."""
    for v in (t.get("otra"), t):
        if v and not any(misma(t["canal"], v["x"], v["y"], *h) for h in hechas):
            return v["x"], v["y"], v["tipo"]
    return None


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

    def publicar(self, canal: int, x: float, y: float, tipo: str, otra: Optional[tuple] = None) -> int:
        """Anota la veta y devuelve su número. Si es la última que se anotó (la dejó porque le pegaban y volvió), es el mismo.
        `otra`: (x, y, tipo) de otra Lágrima que la líder ve en ese canal."""
        d = self._leer()
        fresca = self.reloj() - float(d.get("t", 0)) <= VIGENCIA
        misma = fresca and d.get("canal") == canal and not d.get("agotada") and math.hypot(d["x"] - x, d["y"] - y) <= MISMA
        n = int(d.get("id", 0)) + (0 if misma else 1)
        self._escribir({"id": n, "canal": int(canal), "x": x, "y": y, "tipo": tipo, "t": self.reloj(), "abierta": True, "agotada": False,
                        "otra": dict(zip(("x", "y", "tipo"), otra)) if otra else None})
        return n

    def vigente(self) -> Optional[dict]:
        d = self._leer()
        return d if d.get("abierta") and self.reloj() - float(d.get("t", 0)) <= VIGENCIA else None

    def la_pica(self, canal: Optional[int], x: Optional[float], y: Optional[float]) -> bool:
        """¿La líder tiene abierta esa veta? La anota cuando la pica y la cierra cuando la deja."""
        d = self.vigente()
        return d is not None and misma(canal, x, y, d["canal"], d["x"], d["y"])

    def voy(self, quien: str, canal: Optional[int], x: Optional[float], y: Optional[float]) -> None:
        """`quien` va a esa veta o la está picando; sin `x`, a ninguna."""
        carpeta = os.path.dirname(self.ruta)
        with contextlib.suppress(OSError):
            tmp = os.path.join(carpeta, f"voy_{quien}.json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"canal": canal, "x": x, "y": y, "t": self.reloj()}, f)
            os.replace(tmp, os.path.join(carpeta, f"voy_{quien}.json"))

    def de_la_otra(self, quien: str, canal: Optional[int], x: Optional[float], y: Optional[float]) -> bool:
        """¿La otra cuenta va a esa veta o la está picando?"""
        carpeta = os.path.dirname(self.ruta)
        for a in os.listdir(carpeta):
            if a.startswith("voy_") and a.endswith(".json") and a != f"voy_{quien}.json":
                with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
                    with open(os.path.join(carpeta, a), encoding="utf-8") as f:
                        d = json.load(f)
                    if self.reloj() - d["t"] <= VOY and misma(canal, x, y, d["canal"], d["x"], d["y"]):
                        return True
        return False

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

    def la_dejo(self, quien: str, canal: Optional[int], x: Optional[float], y: Optional[float]) -> Optional[float]:
        """Hace cuántos s la otra cuenta dio por terminada esa veta, o None. Solo mira."""
        carpeta = os.path.dirname(self.ruta)
        for a in os.listdir(carpeta):
            if a.startswith("sin_roca_") and a.endswith(".json") and a != f"sin_roca_{quien}.json":
                with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
                    with open(os.path.join(carpeta, a), encoding="utf-8") as f:
                        d = json.load(f)
                    hace = self.reloj() - d["t"]
                    if d["n"] >= SE_FUE and hace <= RECIENTE and misma(canal, x, y, d["canal"], d["x"], d["y"]):
                        return hace
        return None

    def cerrar(self, n: Optional[int] = None, agotada: bool = True) -> None:
        """La líder terminó con esa veta (sin número, con la que haya): la segunda ya no sale a buscarla."""
        d = self._leer()
        if d.get("abierta") and n in (None, d.get("id")):
            self._escribir({**d, "abierta": False, "agotada": agotada})
