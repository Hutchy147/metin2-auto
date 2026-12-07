"""Pasa a zonas prohibidas lo que Mateo pintó de rojo sobre el mosaico del terreno.

Uso:
  python -m tools.zonas_desde_imagen <imagen_editada.png> [--mapa templo_hwang]          # solo muestra qué haría
  python -m tools.zonas_desde_imagen <imagen_editada.png> [--mapa templo_hwang] --aplicar  # guarda (con respaldo)

La imagen es una copia de `mapas/<mapa>_terreno.png` (1 px = 1 unidad; el píxel (0,0) es el origen que dice
`<mapa>_terreno.json`). Si la recortaste, se busca dónde calza sobre el mosaico (sin tocar la escala).
Rojo = no se puede pisar. Cada mancha roja pasa a ser una zona `marca_N`; las líneas finas se engrosan
`--grosor` px (0 por defecto: el trazo tal cual; el hueco de una escalera dibujado a mano es angosto) para que una ruta no pueda «saltarlas» entre dos muestras. Volver a importar reemplaza las `marca_*` anteriores: no se duplican. Los agujeros dentro de una
mancha se ignoran. El verde no se usa. Son zonas APROXIMADAS: una celda ya caminada dentro de una `marca_*`
se permite (lo caminado manda, ver `Mapa.en_zona_prohibida`). Las zonas que no son `marca_*` (portal, escalera, las dibujadas en el
visor) no se tocan.
"""
import json
import sys
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np

from core.mapa import Mapa

PREFIJO = "marca"
MIN_PX = 12            # una mancha más chica que esto (px) es ruido del pincel


def mascara_roja(img: np.ndarray, estricto: bool = True) -> np.ndarray:
    """Rojo del pincel. `estricto` = rojo puro (255,0,0); si no, también el rojo de un trazo suavizado."""
    b, g, r = (img[:, :, k].astype(int) for k in range(3))
    if estricto:
        return ((r >= 225) & (g <= 45) & (b <= 45)).astype(np.uint8)
    return ((r >= 150) & (g <= 110) & (b <= 110) & (r - g >= 70) & (r - b >= 70)).astype(np.uint8)


def alinear(img: np.ndarray, ref: np.ndarray, holgura_y: int = 6) -> Tuple[int, int, float]:
    """(dx, dy, error): dónde calza `img` (recortada) sobre `ref`, mirando solo lo que no es rojo."""
    if img.shape[0] > ref.shape[0] + 2 * holgura_y or img.shape[1] > ref.shape[1]:
        raise ValueError("la imagen es más grande que el mosaico")
    mask = (1 - cv2.dilate(mascara_roja(img, estricto=False), np.ones((3, 3), np.uint8))).astype(np.float32)
    a, h, w = img.astype(np.float32), img.shape[0], img.shape[1]
    mejor = None
    for dy in range(-holgura_y, ref.shape[0] - h + holgura_y + 1):
        y0, y1 = max(0, dy), min(ref.shape[0], h + dy)
        if y1 - y0 < h // 2:
            continue
        for dx in range(0, ref.shape[1] - w + 1):
            sub = ref[y0:y1, dx:dx + w].astype(np.float32)
            m = mask[y0 - dy:y1 - dy]
            e = float((((sub - a[y0 - dy:y1 - dy]) ** 2).sum(axis=2) * m).sum() / max(1.0, m.sum()))
            if mejor is None or e < mejor[0]:
                mejor = (e, dx, dy)
    return mejor[1], mejor[2], mejor[0]


def poligonos(img: np.ndarray, ox: int, oy: int, minimo: int = MIN_PX, grosor: int = 0,
              estricto: bool = True) -> List[List[Tuple[int, int]]]:
    """Contornos de las manchas rojas, en coordenadas del mundo. `grosor` engorda cada trazo esos px."""
    m = cv2.morphologyEx(mascara_roja(img, estricto), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    if grosor:
        m = cv2.dilate(m, np.ones((2 * grosor + 1, 2 * grosor + 1), np.uint8))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cs:
        if cv2.contourArea(c) < minimo and len(c) < minimo:
            continue
        aprox = cv2.approxPolyDP(c, 0.7, True)[:, 0, :]
        if len(aprox) < 3:
            continue
        out.append([(int(ox + x), int(oy + y)) for x, y in aprox])
    return out


def aplicar(mapa: Mapa, polis: List[List[Tuple[int, int]]]) -> List[str]:
    """Reemplaza las zonas `marca_*` por `polis`. Devuelve los nombres nuevos."""
    for n in [n for n in mapa.zonas if n.startswith(PREFIJO + "_")]:
        mapa.borrar_zona(n)
    return [mapa.agregar_zona(p, mapa.nombre_libre(PREFIJO)) for p in polis]


def main(argv: List[str]) -> None:
    mapa_nombre = "templo_hwang"
    if "--mapa" in argv:
        k = argv.index("--mapa")
        mapa_nombre = argv[k + 1]
        del argv[k:k + 2]
    guardar = "--aplicar" in argv
    argv = [a for a in argv if a != "--aplicar"]
    grosor = 0
    if "--grosor" in argv:
        k = argv.index("--grosor")
        grosor = int(argv[k + 1])
        del argv[k:k + 2]
    if not argv:
        raise SystemExit(__doc__)
    img = cv2.imread(argv[0])
    if img is None:
        raise SystemExit(f"No pude abrir {argv[0]}")
    base = Path(__file__).resolve().parent.parent / "mapas"
    meta = json.loads((base / f"{mapa_nombre}_terreno.json").read_text())
    ref = cv2.imread(str(base / f"{mapa_nombre}_terreno.png"))
    dx = dy = 0
    if ref is not None and ref.shape != img.shape:
        try:
            dx, dy, err = alinear(img, ref)
        except ValueError as e:
            raise SystemExit(f"{e}: no la agrandes ni cambies la escala.")
        if err > 6:
            raise SystemExit(f"No calza sobre el mosaico (error {err:.0f}): ¿cambiaste la escala o editaste el fondo?")
        print(f"La imagen mide {img.shape[1]}×{img.shape[0]} (el mosaico {ref.shape[1]}×{ref.shape[0]}): calza en dx={dx}, dy={dy} (error {err:.1f}).")
    polis = poligonos(img, meta["ox"] + dx, meta["oy"] + dy, grosor=grosor)
    print(f"{len(polis)} manchas rojas -> zonas prohibidas:")
    for i, p in enumerate(polis, 1):
        xs, ys = [q[0] for q in p], [q[1] for q in p]
        print(f"  {PREFIJO}_{i}: {len(p)} vértices, x {min(xs)}–{max(xs)}, y {min(ys)}–{max(ys)}")
    if not guardar:
        print("(no guardé nada: agregá --aplicar)")
        return
    ruta = base / f"{mapa_nombre}.json"
    copia = Mapa.respaldar(ruta, "antes_de_importar_marcas")
    mapa = Mapa.cargar(ruta, mapa_nombre)
    nombres = aplicar(mapa, polis)
    mapa.guardar(ruta)
    print(f"Guardado en {ruta.name} ({', '.join(nombres)}). Respaldo: {copia.name if copia else '(no había mapa)'}")


if __name__ == "__main__":
    main(sys.argv[1:])
