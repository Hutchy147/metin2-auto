"""Ventana del atún dorado («Cazar atún dorado»): aparece al pescarlo (1 vez por día como máximo) y tapa la pantalla.

Tres botones: «¡Liberarlo!» (buff de peces raros 60 min), «¡Cortarlo en dos!» (abre el pez: almeja, perlas, cofre Kelpie o
caña de carbono 30 días) y «¡Usarlo como cebo!» (buff más fuerte, 5 min). Se detecta por el texto: la ventana es un panel
oscuro semitransparente con letras blancas, así que se binariza y se correlaciona con las plantillas
`core_templates/pesca/atun_*.png` (sacadas de la captura de Mateo del 09/12).
"""
from pathlib import Path
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

DIR = Path(__file__).resolve().parent.parent / "core_templates" / "pesca"
OPCIONES = {"liberar": "liberar", "abrir": "abrir", "cebo": "cebo"}
UMBRAL = 0.75
BLANCO = 170                      # gris mínimo de las letras
_t: Dict[str, np.ndarray] = {}


def _plantilla(nombre: str) -> Optional[np.ndarray]:
    if nombre not in _t:
        ruta = DIR / f"atun_{nombre}.png"
        im = cv2.imdecode(np.fromfile(str(ruta), np.uint8), cv2.IMREAD_GRAYSCALE) if ruta.exists() else None
        _t[nombre] = None if im is None else (im > 127).astype(np.float32)
    return _t[nombre]


def _buscar(mascara: np.ndarray, nombre: str) -> Optional[Tuple[int, int, float]]:
    t = _plantilla(nombre)
    if t is None or mascara.shape[0] < t.shape[0] or mascara.shape[1] < t.shape[1]:
        return None
    r = cv2.matchTemplate(mascara, t, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(r)
    return loc[0] + t.shape[1] // 2, loc[1] + t.shape[0] // 2, float(mx)


def boton(frame: np.ndarray, opcion: str = "abrir") -> Optional[Tuple[int, int]]:
    """Centro (x, y) del botón `opcion` ('liberar' | 'abrir' | 'cebo') si la ventana del atún dorado está en pantalla."""
    if frame is None or frame.ndim != 3 or opcion not in OPCIONES:
        return None
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    m = (g > BLANCO).astype(np.float32)
    titulo = _buscar(m, "titulo")
    if titulo is None or titulo[2] < UMBRAL:
        return None
    b = _buscar(m, opcion)
    if b is None or b[2] < UMBRAL:
        return None
    return b[0], b[1]


def hay_dialogo(frame: np.ndarray) -> bool:
    return boton(frame, "abrir") is not None
