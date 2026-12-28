"""Muestras para enseñarle al detector (YOLO) la clase «roca»: cada tanto, un cuadro del juego con la roca que el cartel
«Veta de …» confirmó. Quedan en `datasets/rocas/` (local, no va al repo) en el formato de YOLO, una caja alrededor del punto.
El cuadro es el de antes de pasar el mouse: sin el cartel encima."""
import time
from pathlib import Path
from typing import Callable, Optional, Tuple

import cv2
import numpy as np

from core.config import BASE_DIR

CARPETA = Path(BASE_DIR) / "datasets" / "rocas"
CAJA = (76, 64)                    # px de ancho y alto de la roca a la distancia de picar (cámara desde arriba)


class Muestras:
    def __init__(self, carpeta: Path = CARPETA, cada: float = 20.0, tope: int = 3000, reloj: Callable[[], float] = time.time) -> None:
        self.carpeta, self.cada, self.tope, self.reloj = Path(carpeta), cada, tope, reloj
        self._ultima = float("-inf")
        self._n: Optional[int] = None

    def __call__(self, frame, punto: Tuple[int, int], tipo: str = "") -> bool:
        """Guarda si pasó `cada` desde la última y no se llegó al tope. True si guardó."""
        ahora = self.reloj()
        if not isinstance(frame, np.ndarray) or ahora - self._ultima < self.cada:
            return False
        img, lab = self.carpeta / "images", self.carpeta / "labels"
        if self._n is None:
            self._n = len(list(img.glob("*.jpg"))) if img.exists() else 0
        if self._n >= self.tope:
            return False
        img.mkdir(parents=True, exist_ok=True)
        lab.mkdir(parents=True, exist_ok=True)
        nombre = time.strftime("%Y%m%d_%H%M%S", time.localtime(ahora)) + f"_{punto[0]}_{punto[1]}"
        alto, ancho = frame.shape[:2]
        cx, cy = min(max(punto[0], 0), ancho - 1) / ancho, min(max(punto[1], 0), alto - 1) / alto
        cv2.imwrite(str(img / f"{nombre}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
        (lab / f"{nombre}.txt").write_text(f"0 {cx:.5f} {cy:.5f} {CAJA[0] / ancho:.5f} {CAJA[1] / alto:.5f}\n", encoding="utf-8")
        (self.carpeta / "tipos.csv").open("a", encoding="utf-8").write(f"{nombre},{tipo}\n")
        self._ultima, self._n = ahora, self._n + 1
        return True
