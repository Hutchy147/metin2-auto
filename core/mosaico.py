"""Mosaico del terreno armado con recortes del minimapa.

El minimapa (siempre alejado, 1 px = 2 unidades) dibuja el terreno visto desde
arriba y está centrado en el personaje. Cada vez que se lee la posición (x, y)
se pega el recorte en un lienzo de 1 px = 1 unidad (el recorte se agranda x2),
ignorando todo lo que no es terreno: el cartel de posición, el cursor del juego
(puntero con ojo turquesa, siempre sobre la flecha), el marcador del personaje y los puntos de vetas.

Verificado con el video del 06/12 (21-16-20): el terreno del minimapa se corre
exactamente lo que dice la posición (error <= 1 px), así que no hay desfase
entre la posición y la imagen.

Desde videos: python -m tools.mosaico <salida.png> <video.mp4> [video2.mp4 ...] [--cada N]
"""
import json
import sys
from pathlib import Path
from typing import Iterable, Optional, Tuple

import cv2
import numpy as np

from core.posicion import leer_posicion
from core.radar import CENTRO, UNIDADES_POR_PX

R = 46                                   # radio útil del minimapa (px de la ventana)
LADO = 2 * R + 4                         # recorte cuadrado alrededor del centro
UP = int(round(UNIDADES_POR_PX))         # unidades por px del minimapa (2)


# Forma del cursor del juego (puntero + ojo turquesa) respecto del jugador, en px de la ventana (dx, dy).
# Medida con 39 cuadros del video del 06/12: lo único que no cambia mientras el terreno se mueve es esta cuña.
CURSOR_POLI = [(-5, -5), (34, 6), (36, 28), (24, 34), (8, 32)]


def _origen() -> Tuple[int, int]:
    return int(round(CENTRO[0])) - LADO // 2, int(round(CENTRO[1])) - LADO // 2


def mascara_terreno(frame: np.ndarray) -> np.ndarray:
    """True donde el recorte (LADO×LADO) es terreno limpio."""
    ox, oy = _origen()
    tile = frame[oy:oy + LADO, ox:ox + LADO]
    yy, xx = np.mgrid[0:LADO, 0:LADO]
    # coordenadas respecto del jugador
    dx = xx + ox + 0.5 - CENTRO[0]
    dy = yy + oy + 0.5 - CENTRO[1]
    ok = dx * dx + dy * dy <= R * R
    ok &= ~((np.abs(dx) < 9) & (np.abs(dy) < 9))          # el personaje
    # el cursor del juego está siempre sobre la flecha: el modo 7 deja el mouse ahí para que aparezca el cartel
    # de posición, así que sale en todos los cuadros. Se tapa su forma, no un rectángulo.
    cur = np.zeros((LADO, LADO), np.uint8)
    pts = np.array([(round(CENTRO[0] + x - ox), round(CENTRO[1] + y - oy)) for x, y in CURSOR_POLI], np.int32)
    cv2.fillPoly(cur, [pts], 1)
    ok &= cur == 0
    ok &= ~((dx < -2) & (dy > -2) & (dy < 13))             # cartel de posición (a la izquierda)
    b, g, r = (tile[:, :, k].astype(int) for k in range(3))
    verde = (g > 110) & (g - r > 35) & (g - b > 45)        # puntos de vetas
    azul = (b > 200) & (b - r > 60)                        # texto del cartel
    mal = cv2.dilate((verde | azul).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    ok &= ~mal
    return ok


class Mosaico:
    """Lienzo de 1 px = 1 unidad. Acumula suma y cuenta (se puede seguir sumando)."""

    def __init__(self) -> None:
        self.x0 = self.y0 = 0
        self.suma = np.zeros((0, 0, 3), np.float32)
        self.cuenta = np.zeros((0, 0), np.float32)
        self.cuadros = 0

    # ---- lienzo
    def _asegurar(self, x0: int, y0: int, x1: int, y1: int) -> None:
        if self.suma.size == 0:
            self.x0, self.y0 = x0, y0
            self.suma = np.zeros((y1 - y0, x1 - x0, 3), np.float32)
            self.cuenta = np.zeros((y1 - y0, x1 - x0), np.float32)
            return
        nx0, ny0 = min(self.x0, x0), min(self.y0, y0)
        nx1 = max(self.x0 + self.suma.shape[1], x1)
        ny1 = max(self.y0 + self.suma.shape[0], y1)
        if (nx0, ny0, nx1, ny1) == (self.x0, self.y0, self.x0 + self.suma.shape[1], self.y0 + self.suma.shape[0]):
            return
        suma = np.zeros((ny1 - ny0, nx1 - nx0, 3), np.float32)
        cuenta = np.zeros((ny1 - ny0, nx1 - nx0), np.float32)
        a, b = self.y0 - ny0, self.x0 - nx0
        suma[a:a + self.suma.shape[0], b:b + self.suma.shape[1]] = self.suma
        cuenta[a:a + self.cuenta.shape[0], b:b + self.cuenta.shape[1]] = self.cuenta
        self.x0, self.y0, self.suma, self.cuenta = nx0, ny0, suma, cuenta

    # ---- alta
    def agregar(self, pos: Tuple[float, float], frame: np.ndarray) -> bool:
        if frame is None or frame.shape[:2] != (600, 800):
            return False
        ox, oy = _origen()
        tile = frame[oy:oy + LADO, ox:ox + LADO]
        ok = mascara_terreno(frame)
        if ok.sum() < 400:
            return False
        grande = cv2.resize(tile, None, fx=UP, fy=UP, interpolation=cv2.INTER_LINEAR).astype(np.float32)
        okg = cv2.resize(ok.astype(np.uint8), None, fx=UP, fy=UP, interpolation=cv2.INTER_NEAREST) > 0
        # el jugador está en (CENTRO - origen)*UP dentro del recorte agrandado
        cx = (CENTRO[0] - ox) * UP
        cy = (CENTRO[1] - oy) * UP
        px = int(round(pos[0] - cx))
        py = int(round(pos[1] - cy))
        h, w = okg.shape
        self._asegurar(px, py, px + w, py + h)
        a, b = py - self.y0, px - self.x0
        self.suma[a:a + h, b:b + w][okg] += grande[okg]
        self.cuenta[a:a + h, b:b + w][okg] += 1
        self.cuadros += 1
        return True

    def agregar_frame(self, frame: np.ndarray) -> Optional[Tuple[int, int]]:
        pos = leer_posicion(frame)
        if pos and self.agregar(pos, frame):
            return pos
        return None

    # ---- salida
    def imagen(self) -> np.ndarray:
        c = np.maximum(self.cuenta, 1)[:, :, None]
        out = (self.suma / c).clip(0, 255).astype(np.uint8)
        out[self.cuenta == 0] = (20, 20, 20)
        return out

    def guardar(self, ruta) -> None:
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(ruta), self.imagen())
        np.savez_compressed(ruta.with_suffix(".npz"), suma=self.suma, cuenta=self.cuenta)
        ruta.with_suffix(".json").write_text(json.dumps(
            {"ox": self.x0, "oy": self.y0, "unidades_por_px": 1, "cuadros": self.cuadros}, indent=1))

    @staticmethod
    def respaldar(ruta, etiqueta: str = "") -> Optional[Path]:
        """Copia el .png, .npz y .json del terreno a `backups/` junto a ellos. None si no hay nada."""
        import shutil
        import time
        ruta = Path(ruta)
        if not ruta.with_suffix(".npz").exists():
            return None
        carpeta = ruta.parent / "backups"
        carpeta.mkdir(parents=True, exist_ok=True)
        base = f"{ruta.stem}_{time.strftime('%Y%m%d_%H%M%S')}{'_' + etiqueta if etiqueta else ''}"
        for ext in (".png", ".npz", ".json"):
            if ruta.with_suffix(ext).exists():
                shutil.copy2(ruta.with_suffix(ext), carpeta / f"{base}{ext}")
        return carpeta / f"{base}.png"

    @classmethod
    def cargar(cls, ruta) -> "Mosaico":
        ruta = Path(ruta)
        m = cls()
        z = ruta.with_suffix(".npz")
        meta = ruta.with_suffix(".json")
        if z.exists() and meta.exists():
            d = np.load(z)
            j = json.loads(meta.read_text())
            m.suma, m.cuenta = d["suma"], d["cuenta"]
            m.x0, m.y0, m.cuadros = j["ox"], j["oy"], j.get("cuadros", 0)
        return m
