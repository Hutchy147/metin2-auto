"""Tablero compartido entre instancias del bot: la principal anota la veta que va a minar (canal + coordenadas) y las
demás, que esperan en «Elegir Servidor», entran a ese canal y van a la misma veta.

Un archivo JSON (control/tablero.json) escrito de forma atómica; lo leen todas las instancias."""
import json
import os
import time
from typing import Optional

VIGENCIA = 20 * 60      # una veta anotada vale tanto: pasado eso se da por vieja


class Tablero:
    def __init__(self, carpeta: str, reloj=time.time) -> None:
        self.ruta = os.path.join(carpeta, "tablero.json")
        self.reloj = reloj
        os.makedirs(carpeta, exist_ok=True)

    def _leer(self) -> dict:
        try:
            with open(self.ruta, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return {}

    def _escribir(self, d: dict) -> None:
        tmp = f"{self.ruta}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, self.ruta)

    def publicar(self, canal: int, x: float, y: float, nombre: str) -> int:
        """Anota la veta de la que sale la principal. Devuelve su número (crece de a uno)."""
        d = self._leer()
        n = int(d.get("n", 0)) + 1
        self._escribir({"n": n, "id": n, "canal": int(canal), "x": float(x), "y": float(y), "nombre": nombre,
                        "t": self.reloj(), "abierta": True})
        return n

    def vigente(self) -> Optional[dict]:
        """La veta anotada si sigue abierta y no está vieja; si no, None."""
        d = self._leer()
        if not d.get("abierta") or self.reloj() - float(d.get("t", 0)) > VIGENCIA:
            return None
        return d

    def cerrar(self, id_: int) -> None:
        """La principal terminó con esa veta (agotada, no estaba o se fue): las demás dejan de ir."""
        d = self._leer()
        if d.get("id") == id_ and d.get("abierta"):
            d["abierta"] = False
            self._escribir(d)
