"""Ventanas del juego que tapan lo que el bot necesita ver, reconocidas por su título. La «Ventana de equipamiento» (se abre con el
inventario, tecla I) tapa el minimapa, donde se leen la posición y las vetas, y el chat (Mateo, 15/12). El «Inventario» queda
abajo de ella, con su propia cruz."""
from pathlib import Path
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

DIR = Path(__file__).resolve().parent.parent / "core_templates"
PLANTILLAS = {"equipamiento": "ventana_equipamiento.png", "inventario": "ventana_inventario.png"}
CRUZ = {"equipamiento": (142, 9), "inventario": (137, 9)}       # de la esquina del título al centro de su cruz
EQUIPO = [(x, y) for y in (69, 100, 130, 161) for x in (15, 52, 89, 127)]      # de la esquina del título al centro de cada casilla
ZONA = (560, 0, 800, 600)          # x0, y0, x1, y1: las dos viven a la derecha
UMBRAL = 0.8                       # medido el 15/12: abiertas 1,0, cerradas o tapadas ≤ 0,36
_t: Dict[str, Optional[np.ndarray]] = {}


def _plantilla(nombre: str) -> Optional[np.ndarray]:
    if nombre not in _t:
        ruta = DIR / PLANTILLAS[nombre]
        _t[nombre] = cv2.imdecode(np.fromfile(str(ruta), np.uint8), cv2.IMREAD_COLOR) if ruta.exists() else None
    return _t[nombre]


def titulo(frame, nombre: str) -> Optional[Tuple[int, int]]:
    """Esquina superior izquierda del título de la ventana `nombre` en el cuadro, o None si no está abierta."""
    t = _plantilla(nombre)
    if t is None or not isinstance(frame, np.ndarray) or frame.ndim != 3:
        return None
    x0, y0, x1, y1 = ZONA
    sub = frame[y0:y1, x0:x1]
    if sub.shape[0] < t.shape[0] or sub.shape[1] < t.shape[1]:
        return None
    _, mx, _, (lx, ly) = cv2.minMaxLoc(cv2.matchTemplate(sub, t, cv2.TM_CCOEFF_NORMED))
    return (x0 + lx, y0 + ly) if mx >= UMBRAL else None


def abierta(frame, nombre: str) -> bool:
    return titulo(frame, nombre) is not None


def cruz(frame, nombre: str) -> Optional[Tuple[int, int]]:
    """Centro de la cruz que cierra la ventana `nombre` (coordenadas del cuadro), o None si no está abierta."""
    p = titulo(frame, nombre)
    return (p[0] + CRUZ[nombre][0], p[1] + CRUZ[nombre][1]) if p else None


def recorte_inventario(frame) -> Optional[np.ndarray]:
    """El panel del inventario solo, desde su título hasta la última fila, agrandado para verlo en el celular."""
    p = titulo(frame, "inventario")
    if p is None:
        return None
    x, y = p
    r = frame[max(0, y - 6):min(frame.shape[0], y + 345), max(0, x - 22):min(frame.shape[1], x + 157)]
    return cv2.resize(r, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)


def tapa_el_minimapa(frame) -> Optional[Tuple[int, int]]:
    """La cruz de la ventana de equipamiento si está arriba, encima del minimapa; None si no está o la corrieron a otro lado."""
    c = cruz(frame, "equipamiento")
    return c if c and c[1] < 170 else None


def equipamiento_abierto(frame) -> bool:
    return abierta(frame, "equipamiento")
