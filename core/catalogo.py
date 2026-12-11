"""Catálogo de imágenes: reconocer vetas (y después mobs y personajes) por cómo se ven, no solo por el nombre.

Pedido de Mateo (11/12): los nombres van apagados y el cartel de la veta se tapa (un mob encima: la prueba 3 dio por
agotada una Lágrima porque el hover leyó «Lv 53 Arahan Os…»). Las imágenes salen de lo que el propio bot ve, con esta
cámara cenital y este zoom: cada vez que el cartel confirma una veta, se guarda el recorte de la roca con su nombre.
Con eso, cuando el cartel no se lee, la roca se reconoce por la imagen.

Carpeta: core_templates/catalogo/<tipo>/<etiqueta>/*.png (tipo: vetas, mobs, personajes)."""
import os
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from core.config import BASE_DIR

CARPETA = Path(BASE_DIR) / "core_templates" / "catalogo"
LADO = 72                 # px del recorte guardado (la roca y un poco de piso alrededor)
NUCLEO = 48               # px del centro que se busca dentro del recorte nuevo (tolera que la roca esté corrida)
MAX_POR_ETIQUETA = 120    # más muestras no suman: se guardan las primeras y una cada tanto
UMBRAL = 0.62             # similitud mínima (0-1) para decir «es esta»


def _slug(etiqueta: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", etiqueta.lower().replace("á", "a").replace("é", "e").replace("í", "i")
                  .replace("ó", "o").replace("ú", "u").replace("ñ", "n")).strip("_") or "sin_nombre"


def recorte(frame: np.ndarray, punto: Tuple[int, int], lado: int = LADO) -> Optional[np.ndarray]:
    if frame is None or frame.ndim != 3:
        return None
    x, y, r = int(punto[0]), int(punto[1]), lado // 2
    if x - r < 0 or y - r < 0 or x + r > frame.shape[1] or y + r > frame.shape[0]:
        return None
    return frame[y - r:y + r, x - r:x + r].copy()


class Catalogo:
    def __init__(self, tipo: str = "vetas", carpeta: Path = CARPETA) -> None:
        self.tipo, self.base = tipo, Path(carpeta) / tipo
        self._muestras: Optional[Dict[str, List[np.ndarray]]] = None
        self._ultimo_guardado: Dict[str, float] = {}

    # -- muestras --------------------------------------------------------------------------

    def muestras(self) -> Dict[str, List[np.ndarray]]:
        if self._muestras is None:
            self._muestras = {}
            if self.base.is_dir():
                for d in sorted(self.base.iterdir()):
                    etiqueta = (d / "etiqueta.txt").read_text(encoding="utf-8").strip() if (d / "etiqueta.txt").exists() else d.name
                    imgs = [cv2.imread(str(f)) for f in sorted(d.glob("*.png"))]
                    imgs = [i for i in imgs if i is not None]
                    if imgs:
                        self._muestras[etiqueta] = imgs
        return self._muestras

    def guardar(self, etiqueta: str, frame: np.ndarray, punto: Tuple[int, int], cada: float = 30.0) -> Optional[str]:
        """Guarda el recorte de `punto` como una muestra de `etiqueta` (como mucho una cada `cada` s por etiqueta)."""
        ahora = time.time()
        if ahora - self._ultimo_guardado.get(etiqueta, 0.0) < cada:
            return None
        img = recorte(frame, punto)
        if img is None:
            return None
        d = self.base / _slug(etiqueta)
        d.mkdir(parents=True, exist_ok=True)
        if not (d / "etiqueta.txt").exists():
            (d / "etiqueta.txt").write_text(etiqueta, encoding="utf-8")
        existentes = sorted(d.glob("*.png"))
        if len(existentes) >= MAX_POR_ETIQUETA:
            os.remove(existentes[len(existentes) // 2])          # se renueva por el medio: quedan las primeras y las últimas
        ruta = d / f"{time.strftime('%Y%m%d_%H%M%S')}.png"
        n = 1
        while ruta.exists():                                    # varias en el mismo segundo (sembrar desde capturas)
            ruta, n = d / f"{time.strftime('%Y%m%d_%H%M%S')}_{n}.png", n + 1
        cv2.imwrite(str(ruta), img)
        self._ultimo_guardado[etiqueta] = ahora
        if self._muestras is not None:
            self._muestras.setdefault(etiqueta, []).append(img)
        return str(ruta)

    # -- reconocer -------------------------------------------------------------------------

    @staticmethod
    def similitud(nuevo: np.ndarray, muestra: np.ndarray) -> float:
        """Forma (gris, el núcleo de la muestra buscado dentro del recorte nuevo) y color (histograma HSV)."""
        g_n = cv2.cvtColor(nuevo, cv2.COLOR_BGR2GRAY)
        g_m = cv2.cvtColor(muestra, cv2.COLOR_BGR2GRAY)
        c, r = g_m.shape[0] // 2, NUCLEO // 2
        nucleo = g_m[c - r:c + r, c - r:c + r]
        if nucleo.std() < 1e-3 or g_n.shape[0] < nucleo.shape[0]:
            forma = 0.0
        else:
            forma = float(cv2.matchTemplate(g_n, nucleo, cv2.TM_CCOEFF_NORMED).max())
        h_n = cv2.calcHist([cv2.cvtColor(nuevo, cv2.COLOR_BGR2HSV)], [0, 1], None, [18, 8], [0, 180, 0, 256])
        h_m = cv2.calcHist([cv2.cvtColor(muestra, cv2.COLOR_BGR2HSV)], [0, 1], None, [18, 8], [0, 180, 0, 256])
        cv2.normalize(h_n, h_n)
        cv2.normalize(h_m, h_m)
        color = max(0.0, float(cv2.compareHist(h_n, h_m, cv2.HISTCMP_CORREL)))
        return 0.65 * max(0.0, forma) + 0.35 * color

    def buscar(self, frame: np.ndarray, zona: Optional[Tuple[int, int, int, int]] = None, umbral: float = 0.70,
               max_muestras: int = 15) -> List[Tuple[int, int, str, float]]:
        """Dónde aparece algo del catálogo dentro de `zona` (x0, y0, x1, y1): [(x, y, etiqueta, similitud)].
        Para mobs y personajes: los rosados no son más oscuros que el piso y la máscara de cuerpos no los ve; acá se
        buscan por su forma en color: en gris un mob rosado casi no se separa del piso (0,60 contra 0,92 en color).
        Los picos a menos de NUCLEO px se juntan."""
        if frame is None or frame.ndim != 3 or not self.muestras():
            return []
        x0, y0, x1, y1 = zona or (0, 0, frame.shape[1], frame.shape[0])
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(frame.shape[1], x1), min(frame.shape[0], y1)
        if x1 - x0 < NUCLEO or y1 - y0 < NUCLEO:
            return []
        zona_img = np.ascontiguousarray(frame[y0:y1, x0:x1])
        hallados: List[Tuple[int, int, str, float]] = []
        r = NUCLEO // 2
        for etiqueta, imgs in self.muestras().items():
            for m in imgs[-max_muestras:]:
                c = m.shape[0] // 2
                nucleo = np.ascontiguousarray(m[c - r:c + r, c - r:c + r])
                if nucleo.std() < 8:                            # muestra plana (piso): no sirve para buscar
                    continue
                res = cv2.matchTemplate(zona_img, nucleo, cv2.TM_CCOEFF_NORMED)
                ys, xs = np.where(res >= umbral)
                for yy, xx in zip(ys, xs):
                    hallados.append((int(xx) + x0 + r, int(yy) + y0 + r, etiqueta, float(res[yy, xx])))
        hallados.sort(key=lambda h: -h[3])
        juntos: List[Tuple[int, int, str, float]] = []
        for h in hallados:
            if all(abs(h[0] - j[0]) >= NUCLEO or abs(h[1] - j[1]) >= NUCLEO for j in juntos):
                juntos.append(h)
        return juntos

    def reconocer(self, frame: np.ndarray, punto: Tuple[int, int], solo: Optional[str] = None,
                  umbral: float = UMBRAL) -> Tuple[Optional[str], float]:
        """(etiqueta, similitud) de lo que hay en `punto`, o (None, mejor similitud) si nada llega al umbral."""
        nuevo = recorte(frame, punto)
        if nuevo is None:
            return None, 0.0
        mejor, mejor_s = None, 0.0
        for etiqueta, imgs in self.muestras().items():
            if solo and etiqueta != solo:
                continue
            s = max(self.similitud(nuevo, m) for m in imgs[-40:])
            if s > mejor_s:
                mejor, mejor_s = etiqueta, s
        return (mejor, mejor_s) if mejor_s >= umbral else (None, mejor_s)
