"""Diario: lo que el bot ve cuando algo sale raro, para poder revisarlo después con imágenes reales.

Solo escribe en disco (no toca teclas ni mouse), nunca levanta y tiene tope de archivos:
  - `caso(motivo, frame, **contexto)`: guarda el cuadro como PNG en `carpeta` y una línea en `casos.csv`.
  - `veta(**fila)`: una fila por veta trabajada en `resumen.csv` (resultado, clics, fallos, giros…).
Un mismo motivo no se repite antes de `enfriar` segundos, para que un problema que dura no llene el disco.
"""
import csv
import json
import logging
import os
import time
from typing import Callable, Dict, Optional

import numpy as np

log = logging.getLogger("diario")


class Diario:
    def __init__(self, carpeta: str, max_archivos: int = 200, enfriar: float = 3.0,
                 reloj: Callable[[], float] = time.time, resumen: Optional[str] = None) -> None:
        self.carpeta, self.max_archivos, self.enfriar, self.reloj = carpeta, max_archivos, enfriar, reloj
        self.resumen = resumen or os.path.join(os.path.dirname(carpeta.rstrip("/\\")), "resumen.csv")
        self._ultimo: Dict[str, float] = {}

    def caso(self, motivo: str, frame: Optional[np.ndarray], **contexto) -> Optional[str]:
        """Guarda el cuadro. Devuelve la ruta, o None si se omitió o falló."""
        try:
            ahora = self.reloj()
            if ahora - self._ultimo.get(motivo, float("-inf")) < self.enfriar:
                return None
            self._ultimo[motivo] = ahora
            os.makedirs(self.carpeta, exist_ok=True)
            marca = time.strftime("%Y%m%d_%H%M%S", time.localtime(ahora))
            nombre = f"{marca}_{motivo}.png"
            ruta = os.path.join(self.carpeta, nombre)
            if frame is not None:
                import cv2
                cv2.imwrite(ruta, frame)
            self._escribir(os.path.join(self.carpeta, "casos.csv"), ("fecha", "archivo", "motivo", "contexto"),
                           {"fecha": marca, "archivo": nombre if frame is not None else "", "motivo": motivo,
                            "contexto": json.dumps(contexto, ensure_ascii=False, default=str)})
            self._podar()
            return ruta
        except Exception:
            log.exception("No pude guardar el caso %r", motivo)
            return None

    def veta(self, **fila) -> None:
        try:
            os.makedirs(os.path.dirname(self.resumen), exist_ok=True)
            fila.setdefault("fecha", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.reloj())))
            self._escribir(self.resumen, tuple(fila), fila)
        except Exception:
            log.exception("No pude escribir el resumen de la veta")

    @staticmethod
    def _escribir(ruta: str, columnas, fila: dict) -> None:
        nuevo = not os.path.exists(ruta)
        with open(ruta, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
            if nuevo:
                w.writeheader()
            w.writerow(fila)

    def _podar(self) -> None:
        """Se queda con las `max_archivos` capturas más nuevas."""
        pngs = sorted(f for f in os.listdir(self.carpeta) if f.endswith(".png"))
        for viejo in pngs[:max(0, len(pngs) - self.max_archivos)]:
            try:
                os.remove(os.path.join(self.carpeta, viejo))
            except OSError:
                pass
