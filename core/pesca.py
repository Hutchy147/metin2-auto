"""Lector del minijuego de pesca (ventana «Pesca», cliente 640x480).

Medido en el video del 08/12 (docs/pesca.md §4): el agua ocupa x≈83–300, y≈63–240. El pez es una silueta
BGR ≈ (120,85,45): azul bajo, verde bajo y casi sin rojo; el agua tiene el azul > 200. La mira del mouse es un aro
rojo (rojo alto), por eso se descarta con el canal R. El círculo grande se ve blanco o rosado.
"""
from typing import Optional, Tuple

import cv2
import numpy as np

AGUA = (88, 68, 286, 214)        # x0, y0, x1, y1 del agua sin la barra, el contador ni el NPC de la derecha
CONTADOR = (148, 0, 198, 25)     # parte del área (relativa al agua) tapada por el cartel «n/3»
AREA_PEZ = (40, 600)             # px de la silueta
LADO_PEZ = (4, 45)                # lado mayor y menor admitidos de la caja del pez (la línea fina del borde del agua mide ~200×3)

BASE = (640, 480)                 # resolución en la que se midió todo (el video de OBS salió reducido; el juego corre a 800x600)


def _norm(frame: np.ndarray) -> Tuple[np.ndarray, float, float]:
    """Lleva el cuadro a 640x480 (donde están medidas las regiones). Devuelve (cuadro, factor_x, factor_y) para volver."""
    h, w = frame.shape[:2]
    if (w, h) == BASE:
        return frame, 1.0, 1.0
    return cv2.resize(frame, BASE, interpolation=cv2.INTER_AREA), w / BASE[0], h / BASE[1]



def pez(frame: np.ndarray) -> Optional[Tuple[int, int]]:
    """Centro (x, y) del pez en coordenadas del juego, o None si no se ve."""
    if frame is None or frame.ndim != 3:
        return None
    frame, fx, fy = _norm(frame)
    x0, y0, x1, y1 = AGUA
    sub = frame[y0:y1, x0:x1]
    m = ((sub[..., 0] < 150) & (sub[..., 1] < 110) & (sub[..., 2] < 90)).astype(np.uint8)
    cx0, cy0, cx1, cy1 = CONTADOR
    m[cy0:cy1, cx0:cx1] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))     # borra las líneas finas del marco del agua (si no, el pez pegado a ellas se funde)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, _l, st, c = cv2.connectedComponentsWithStats(m)
    cand = [(int(st[i, 4]), i) for i in range(1, n) if AREA_PEZ[0] <= st[i, 4] <= AREA_PEZ[1]
            and LADO_PEZ[0] <= min(st[i, 2], st[i, 3]) and max(st[i, 2], st[i, 3]) <= LADO_PEZ[1]
            and max(st[i, 2], st[i, 3]) <= 4 * min(st[i, 2], st[i, 3])]
    if not cand:
        return None
    _a, i = max(cand)
    return int(round((float(c[i][0]) + x0) * fx)), int(round((float(c[i][1]) + y0) * fy))


def circulo_blanco(frame: np.ndarray) -> Optional[bool]:
    """True si el círculo grande se ve blanco (~450 px casi blancos), False si rosado (~20); None si no hay ventana."""
    if frame is None or frame.ndim != 3:
        return None
    frame, _fx, _fy = _norm(frame)
    x0, y0, x1, y1 = AGUA
    hsv = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    n = int(((hsv[..., 1] < 60) & (hsv[..., 2] > 235)).sum())
    return n > 200


# --- ventana, contador y barra (medidos en el video del 08/12, cuadros de 640x480) ---------------------------------
from pathlib import Path
from typing import Dict

DIR = Path(__file__).resolve().parent.parent / "core_templates" / "pesca"
DIGITO = (269, 72, 280, 85)       # x0, y0, x1, y1 del número antes de « / 3»
BARRA = (125, 222, 278, 233)      # x0, y0, x1, y1 de la barra de tiempo
_digitos: Optional[Dict[int, np.ndarray]] = None


def ventana_abierta(frame: np.ndarray) -> bool:
    """True si la ventana «Pesca» está en pantalla: el agua azul (B alto, R bajo) llena su centro."""
    if frame is None or frame.ndim != 3 or frame.shape[0] < 240 or frame.shape[1] < 300:
        return False
    frame, _fx, _fy = _norm(frame)
    w = frame[100:200, 100:250]
    return float(((w[..., 0] > 180) & (w[..., 2] < 60)).mean()) > 0.5


def _plantillas() -> Dict[int, np.ndarray]:
    global _digitos
    if _digitos is None:
        _digitos = {}
        for p in sorted(DIR.glob("digito_*.png")):
            im = cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_GRAYSCALE)
            if im is not None:
                _digitos[int(p.stem.split("_")[1])] = (im > 127).astype(np.uint8)
    return _digitos


def contador(frame: np.ndarray) -> Optional[int]:
    """El «n» de «n / 3» (0, 1, 2…), o None si no hay ventana o no se reconoce. El 3 todavía no se vio en el video."""
    if not ventana_abierta(frame):
        return None
    frame, _fx, _fy = _norm(frame)
    x0, y0, x1, y1 = DIGITO
    g = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    m = (g > 150).astype(np.uint8)
    mejor, dif_mejor = None, 1e9
    for n, t in _plantillas().items():
        if t.shape != m.shape:
            continue
        dif = int((t != m).sum())
        if dif < dif_mejor:
            mejor, dif_mejor = n, dif
    return mejor if dif_mejor <= 0.30 * float(m.size) else None


def barra(frame: np.ndarray) -> Optional[Tuple[float, bool]]:
    """(fracción llena 0–1, está_roja) de la barra de tiempo, o None sin ventana. Amarilla al principio, roja al acabarse."""
    if not ventana_abierta(frame):
        return None
    frame, _fx, _fy = _norm(frame)
    x0, y0, x1, y1 = BARRA
    sub = frame[y0:y1, x0:x1].astype(np.int16)
    amar = (sub[..., 2] > 170) & (sub[..., 1] > 170) & (sub[..., 0] < 90)
    roja = (sub[..., 2] > 150) & (sub[..., 1] < 80) & (sub[..., 0] < 80)
    lleno = (amar | roja).mean(axis=0) > 0.5
    return float(lleno.mean()), bool(roja.sum() > amar.sum())


def hit(frame: np.ndarray) -> bool:
    """True si se ve el «Hit» amarillo que aparece sobre el pez al acertar (100–137 px amarillos; 0 en el resto de los cuadros)."""
    if not ventana_abierta(frame):
        return False
    frame, _fx, _fy = _norm(frame)
    x0, y0, x1, y1 = AGUA
    sub = frame[y0:y1, x0:x1].astype(np.int16)
    cx0, cy0, cx1, cy1 = CONTADOR
    sub[cy0:cy1, cx0:cx1] = 0
    return int(((sub[..., 2] > 220) & (sub[..., 1] > 190) & (sub[..., 0] < 90)).sum()) > 40


# --- la carnada en el acceso rápido (Mateo, 27/12: que avise cuando se queda sin carnada) -------------------------------------------
ACCESO_X = {"4": 412, "f1": 457, "f2": 490, "f3": 522, "f4": 554}      # borde izquierdo de cada casilla de la barra (800×600)


def acceso_vacio(frame, tecla: str) -> Optional[bool]:
    """¿La casilla de esa tecla (4, F1 a F4) está vacía? Mira debajo del rótulo: un objeto o su número se ven claros, y vacía es casi
    negra. None si no se puede saber (otra tecla u otro tamaño de pantalla)."""
    x = ACCESO_X.get(str(tecla).lower())
    if x is None or not isinstance(frame, np.ndarray) or frame.shape[:2] != (600, 800):
        return None
    if int((frame[568:577, x + 1:x + 14].min(axis=2) > 170).sum()) < 12:      # no se ve el rótulo: la barra está tapada o es otra pantalla
        return None
    claros = int((frame[577:594, x + 6:x + 27].max(axis=2) > 95).sum())
    return claros < 8
