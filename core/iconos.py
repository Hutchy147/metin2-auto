"""Íconos de aviso del juego: cualquier recorte PNG en core_templates/avisos/ se busca en pantalla, y se avisa cuando aparece.

Pensado para la cartita del mensaje directo (Mateo, 15/12): cuando tenga una captura de cómo se ve, se recorta el ícono y se
guarda como core_templates/avisos/mensaje_directo.png. No hace falta tocar código: los recortes se vuelven a leer si cambia la
carpeta. El nombre del archivo es la clave del aviso.
"""
from pathlib import Path
from typing import Dict, List, Optional

import cv2
import numpy as np

DIR = Path(__file__).resolve().parent.parent / "core_templates" / "avisos"
UMBRAL = 0.85
TEXTOS = {"mensaje_directo": "✉️ Te llegó un mensaje directo en el juego."}
_cache: Dict[str, object] = {"firma": None, "plantillas": {}}


def _firma(carpeta: Path) -> Optional[tuple]:
    try:
        return tuple(sorted((p.name, p.stat().st_mtime) for p in carpeta.glob("*.png")))
    except OSError:
        return None


def plantillas(carpeta: Path = DIR) -> Dict[str, np.ndarray]:
    f = _firma(carpeta)
    if f != _cache["firma"]:
        _cache["firma"] = f
        _cache["plantillas"] = {p.stem: im for p in carpeta.glob("*.png")
                                if (im := cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_COLOR)) is not None}
    return _cache["plantillas"]


def visibles(frame, carpeta: Path = DIR, umbral: float = UMBRAL) -> List[str]:
    """Los íconos de aviso que están en pantalla ahora."""
    if not isinstance(frame, np.ndarray) or frame.ndim != 3:
        return []
    r = []
    for nombre, t in plantillas(carpeta).items():
        if frame.shape[0] >= t.shape[0] and frame.shape[1] >= t.shape[1]:
            if float(cv2.matchTemplate(frame, t, cv2.TM_CCOEFF_NORMED).max()) >= umbral:
                r.append(nombre)
    return r


def texto(nombre: str) -> str:
    return TEXTOS.get(nombre, f"🔔 Apareció en pantalla: {nombre.replace('_', ' ')}.")


class Aparicion:
    """Avisa solo cuando un ícono aparece (no mientras sigue puesto)."""

    def __init__(self) -> None:
        self.antes: set = set()

    def nuevos(self, ahora: List[str]) -> List[str]:
        n = [x for x in ahora if x not in self.antes]
        self.antes = set(ahora)
        return n
