"""Detector de rocas entrenado (`tools/entrenar_rocas.py`), con OpenCV: el bot no necesita torch. Solo ordena dónde probar primero
con el mouse: el cartel «Veta de …» sigue siendo el que confirma, así que un error del detector cuesta una pasada del mouse, no un clic.
Sin `vetas/rocas.onnx`, `detectar` devuelve una lista vacía y todo sigue como antes."""
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

from core.config import BASE_DIR

RUTA = Path(BASE_DIR) / "vetas" / "rocas.onnx"
LADO = 800


class Detector:
    def __init__(self, ruta: Path = RUTA, confianza: float = 0.35) -> None:
        self.red = cv2.dnn.readNetFromONNX(str(ruta))
        self.confianza = confianza

    def detectar(self, frame: np.ndarray) -> List[Tuple[int, int, float]]:
        """(x, y, confianza) del centro de cada roca, de la más segura a la menos."""
        h, w = frame.shape[:2]
        lienzo = np.zeros((LADO, LADO, 3), np.uint8)
        lienzo[:h, :w] = frame[:LADO, :LADO]
        blob = cv2.dnn.blobFromImage(lienzo, 1 / 255.0, (LADO, LADO), swapRB=True, crop=False)
        self.red.setInput(blob)
        sal = self.red.forward()[0]                        # (5, N): cx, cy, w, h, puntaje
        sal = sal.T if sal.shape[0] < sal.shape[1] else sal
        cajas, puntajes = [], []
        for cx, cy, bw, bh, p in sal[:, :5]:
            if p >= self.confianza and cx < w and cy < h:
                cajas.append([int(cx - bw / 2), int(cy - bh / 2), int(bw), int(bh)])
                puntajes.append(float(p))
        quedan = cv2.dnn.NMSBoxes(cajas, puntajes, self.confianza, 0.45) if cajas else []
        r = [(cajas[i][0] + cajas[i][2] // 2, cajas[i][1] + cajas[i][3] // 2, puntajes[i]) for i in np.array(quedan).flatten()]
        return sorted(r, key=lambda t: -t[2])


_cargado: Optional[Detector] = None
_probado = False


def detector() -> Optional[Detector]:
    global _cargado, _probado
    if not _probado:
        _probado = True
        try:
            _cargado = Detector() if RUTA.exists() else None
        except cv2.error:
            _cargado = None
    return _cargado


def detectar(frame) -> List[Tuple[int, int, float]]:
    d = detector()
    return d.detectar(frame) if d is not None and isinstance(frame, np.ndarray) else []
