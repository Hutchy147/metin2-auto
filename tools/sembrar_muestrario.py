"""Siembra el muestrario de mobs y personajes (core/catalogo.py) desde capturas viejas con los nombres prendidos.

El nombre dice qué es cada uno; el recorte se guarda con los carteles tapados, porque en vivo van apagados.
El cuerpo se ubica por su mancha oscura debajo del cartel (CUERPO_BAJO_NOMBRE no coincide con todos los zooms).

    python tools/sembrar_muestrario.py sembrar scratchpad_capturas/*.png
    python tools/sembrar_muestrario.py medir scratchpad_capturas/*.png     # siembra la mitad y prueba en la otra
"""
import math
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import vista  # noqa: E402
from core.catalogo import Catalogo, LADO  # noqa: E402
from core.minado import mascara_cuerpos  # noqa: E402

LEJOS_DE_MI = 70        # px: el propio personaje no se siembra
SEPARADOS = 45          # px: dos cuerpos más cerca que esto se mezclan en el recorte


def _en_hud(x: float, y: float) -> bool:
    m = LADO // 2
    return any(x0 - m <= x <= x1 + m and y0 - m <= y <= y1 + m for x0, y0, x1, y1 in vista.HUD)


def _cuerpo(mascara: np.ndarray, e: vista.Etiqueta) -> Optional[Tuple[int, int]]:
    """Centro de la mancha oscura que hay debajo del cartel."""
    cx = int(e.x + e.w / 2)
    x0, x1 = max(0, cx - 35), min(mascara.shape[1], cx + 35)
    y0, y1 = e.y + e.h, min(mascara.shape[0], e.y + e.h + 70)
    ys, xs = np.nonzero(mascara[y0:y1, x0:x1])
    if len(xs) < 150:
        return None
    return int(xs.mean()) + x0, int(ys.mean()) + y0


def _sin_carteles(frame: np.ndarray, v: vista.Vista) -> np.ndarray:
    m = np.zeros(frame.shape[:2], np.uint8)
    cajas = [(e.x, e.y, e.w, e.h) for e in (*v.mobs, *v.desconocidos)]
    if v.propio is not None:
        cajas.append(v.propio)
    for x, y, w, h in cajas:
        m[max(0, y - 3):y + h + 3, max(0, x - 3):x + w + 3] = 255
    return cv2.inpaint(frame, m, 5, cv2.INPAINT_TELEA)


def cuerpos_con_nombre(frame: np.ndarray) -> List[Tuple[str, Tuple[int, int]]]:
    """[(«mobs»|«personajes», (x, y))] de los que tienen cartel, sin el propio ni los del HUD."""
    v = vista.detectar(frame)
    masc = mascara_cuerpos(frame)
    hallados = []
    for tipo, etiquetas in (("mobs", v.mobs), ("personajes", v.desconocidos)):
        for e in etiquetas:
            c = _cuerpo(masc, e)
            if c is None or _en_hud(*c) or math.hypot(c[0] - vista.YO[0], c[1] - vista.YO[1]) < LEJOS_DE_MI:
                continue
            hallados.append((tipo, c))
    return hallados


def sembrar(rutas: List[Path], carpeta: Optional[Path] = None) -> dict:
    cats = {t: Catalogo(t, carpeta=carpeta) if carpeta else Catalogo(t) for t in ("mobs", "personajes")}
    cuenta = {"mobs": 0, "personajes": 0}
    for r in rutas:
        f = cv2.imread(str(r))
        if f is None:
            continue
        hallados = cuerpos_con_nombre(f)
        limpio = _sin_carteles(f, vista.detectar(f))
        for tipo, c in hallados:
            if any(o is not c and math.hypot(c[0] - o[0], c[1] - o[1]) < SEPARADOS for _t, o in hallados):
                continue
            etiqueta = "mob" if tipo == "mobs" else "jugador"
            if cats[tipo].guardar(etiqueta, limpio, c, cada=0):
                cuenta[tipo] += 1
    return cuenta


def medir(rutas: List[Path]) -> None:
    import core.minado as minado
    pares, impares = rutas[::2], rutas[1::2]
    with tempfile.TemporaryDirectory() as tmp:
        print("sembradas", sembrar(pares, Path(tmp)))
        minado._CATALOGOS_CUERPOS = [Catalogo("mobs", carpeta=Path(tmp)), Catalogo("personajes", carpeta=Path(tmp))]
        vistos = reales = acertados = falsos = 0
        for r in impares:
            f = cv2.imread(str(r))
            if f is None:
                continue
            verdad = [c for _t, c in cuerpos_con_nombre(f)]
            limpio = _sin_carteles(f, vista.detectar(f))           # como en vivo: sin nombres
            hallados = minado.cuerpos_por_imagen(limpio)
            reales += len(verdad)
            vistos += len(hallados)
            acertados += sum(any(math.hypot(h[0] - c[0], h[1] - c[1]) < 35 for h in hallados) for c in verdad)
            falsos += sum(all(math.hypot(h[0] - c[0], h[1] - c[1]) >= 35 for c in verdad) for h in hallados)
        print(f"capturas de prueba {len(impares)}: cuerpos con nombre {reales}, encontrados por imagen "
              f"{acertados} ({acertados / max(1, reales):.0%}); marcas sin cuerpo con nombre {falsos} de {vistos}")


if __name__ == "__main__":
    modo, *args = sys.argv[1:]
    rutas = sorted(Path(a) for a in args)
    if modo == "medir":
        medir(rutas)
    else:
        print(sembrar(rutas))
