"""Lee el cartel de una veta: `Veta de Oro Blanco(231, 825)`.

El cartel aparece al pasar el mouse por el punto verde del minimapa y queda
pegado al cursor: su borde derecho (el «)») cae siempre 12 px a la izquierda del
punto. Como la fuente es fija, los números se leen con las mismas plantillas de
`core/posicion.py` y el nombre se compara, píxel a píxel, con una biblioteca de
recortes en `core_templates/vetas/<nombre>.png`. Un nombre que no está en la
biblioteca se devuelve como None junto con su recorte, para guardarlo.
"""
from pathlib import Path
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

from core import posicion

DIR_NOMBRES = Path(__file__).resolve().parent.parent / "core_templates" / "vetas"
ERROR_DIGITO = 2           # píxeles distintos tolerados por dígito
TOLERANCIA_NOMBRE = 0.06   # fracción de los píxeles del nombre que pueden diferir
SEPARACION_MAXIMA = 6      # un hueco mayor entre letras ya es otro texto

_nombres: Optional[Dict[str, np.ndarray]] = None


def _leer_png(ruta: Path) -> Optional[np.ndarray]:
    try:
        return cv2.imdecode(np.fromfile(str(ruta), np.uint8), cv2.IMREAD_GRAYSCALE)
    except OSError:
        return None


def mascara(img: np.ndarray) -> np.ndarray:
    b, g, r = (img[:, :, k].astype(int) for k in range(3))
    return (g > 150) & (g - r > 45) & (g - b > 45)


def _digitos() -> Dict[str, list]:
    d: Dict[str, list] = {}
    for e, c in posicion._plantillas():
        d.setdefault(e, []).append(c)
    return d


def _celda(m: np.ndarray, x: int, y: int) -> np.ndarray:
    if x < 0:
        return np.zeros((7, 4), bool)
    return m[y:y + 7, x:x + 4]


def _leer_digito(celda: np.ndarray, parentesis: np.ndarray) -> Optional[str]:
    """Un dígito, ' ' si es el «(» o está vacío, None si no se reconoce."""
    if not celda.any():
        return " "
    if (celda != parentesis).sum() <= ERROR_DIGITO:
        return " "
    err, d = min((int((celda != t).sum()), k) for k, l in _digitos().items() if k != " " for t in l)
    return d if err <= ERROR_DIGITO else None


# El «(» como queda en la celda anterior al primer dígito (medido de un cartel real).
PARENTESIS = np.array([[0, 0, 1, 0]] + [[0, 1, 0, 0]] * 6, dtype=bool)


def cargar_nombres() -> Dict[str, np.ndarray]:
    global _nombres
    if _nombres is None:
        _nombres = {}
        for p in sorted(DIR_NOMBRES.glob("*.png")):
            im = _leer_png(p)
            if im is not None:
                _nombres[p.stem] = im > 127
    return _nombres


def _recorte_nombre(m: np.ndarray, y: int, fin: int) -> Optional[np.ndarray]:
    """Recorta el nombre: de derecha a izquierda desde `fin`, hasta un hueco grande."""
    cols = m[y - 3:y + 11, :fin + 1].any(axis=0)
    if not cols.any():
        return None
    der = int(np.where(cols)[0][-1])
    izq, hueco = der, 0
    for x in range(der, -1, -1):
        if cols[x]:
            izq, hueco = x, 0
        else:
            hueco += 1
            if hueco > SEPARACION_MAXIMA:
                break
    sub = m[y - 3:y + 11, izq:der + 1]
    filas = np.where(sub.any(axis=1))[0]
    return sub[filas[0]:filas[-1] + 1] if len(filas) else None


def _buscar(banda: np.ndarray, fin: int) -> Optional[str]:
    """Busca algún nombre de la biblioteca pegado al borde derecho (`fin`) de la franja del cartel.

    Se busca dentro de la franja y no con un recorte exacto: si hay otro texto verde pegado
    (el nivel de un monstruo, por ejemplo) el recorte salía distinto y no coincidía.
    """
    mejor = None
    for nombre, ref in cargar_nombres().items():
        h, w = ref.shape
        if banda.shape[0] < h or banda.shape[1] < w:
            continue
        res = cv2.matchTemplate(banda.astype(np.float32), ref.astype(np.float32), cv2.TM_SQDIFF)
        minimo, _, ubic, _ = cv2.minMaxLoc(res)
        fraccion = minimo / max(1, int(ref.sum()))
        derecha = ubic[0] + w - 1
        if fraccion <= TOLERANCIA_NOMBRE and abs(derecha - fin) <= 2 and (mejor is None or fraccion < mejor[0]):
            mejor = (fraccion, nombre)
    return mejor[1] if mejor else None


MIN_ANCHO_SUFIJO = 24      # un recorte más angosto que esto no alcanza para distinguir un nombre


def _buscar_sufijo(rec: Optional[np.ndarray]) -> Optional[str]:
    """Un cartel cortado por la izquierda («eta de Lágrima de Cielo», «mante»): el recorte tiene que calzar con el FINAL
    de un solo nombre de la biblioteca. Si calza con más de uno, no se arriesga."""
    if rec is None or rec.shape[1] < MIN_ANCHO_SUFIJO:
        return None
    hits = []
    for nombre, ref in cargar_nombres().items():
        h, w = rec.shape
        if ref.shape[0] < h or ref.shape[1] < w:
            continue
        res = cv2.matchTemplate(ref.astype(np.float32), rec.astype(np.float32), cv2.TM_SQDIFF)
        minimo, _, ubic, _ = cv2.minMaxLoc(res)
        if minimo / max(1, int(rec.sum())) <= TOLERANCIA_NOMBRE and abs(ubic[0] + w - ref.shape[1]) <= 2:
            hits.append(nombre)
    return hits[0] if len(hits) == 1 else None


def leer_cartel(img: np.ndarray, punto: Tuple[float, float]) -> Optional[dict]:
    """`img`: recorte BGR que contiene el cartel; `punto`: (x, y) del cursor en ese recorte.

    Devuelve {"nombre": str|None, "x": int, "y": int, "recorte": bitmap del nombre} o None
    si los números no se leen con seguridad.
    """
    m = mascara(img)
    R = int(punto[0]) - 12
    y = int(punto[1]) + 4
    pa = PARENTESIS
    ys = [_leer_digito(_celda(m, R - o, y), pa) for o in (17, 12, 7)]
    xs = [_leer_digito(_celda(m, R - o, y), pa) for o in (38, 33, 28)]
    if None in ys or None in xs:
        return None
    sx, sy = "".join(xs).strip(), "".join(ys).strip()
    if not (sx.isdigit() and sy.isdigit()):
        return None
    primero = next(R - o for o, d in zip((38, 33, 28), xs) if d != " ")
    fin = primero - 5
    rec = _recorte_nombre(m, y, fin)
    banda = m[y - 3:y + 11, :fin + 1]
    return {"nombre": _buscar(banda, fin) or _buscar_sufijo(rec), "x": int(sx), "y": int(sy), "recorte": rec}


def guardar_nombre(recorte: np.ndarray, nombre: str) -> Path:
    """Agrega un nombre a la biblioteca y lo deja disponible al instante."""
    DIR_NOMBRES.mkdir(parents=True, exist_ok=True)
    p = DIR_NOMBRES / f"{nombre}.png"
    ok, buf = cv2.imencode(".png", recorte.astype(np.uint8) * 255)
    buf.tofile(str(p))
    cargar_nombres()[nombre] = recorte.copy()
    return p
