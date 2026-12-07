"""Dibujo del mapa en vivo (lo usan tools/registrar_mapa.py y el modo Mapeo del automatizador)."""
import time

import cv2
import numpy as np

from core.mapa import Mapa

ESCALA = 5            # píxeles de pantalla por celda
MARGEN = 6            # celdas de margen alrededor de lo conocido


def dibujar(mapa: Mapa, pos, grabando: bool, aviso: str, ultimo_aviso: float) -> np.ndarray:
    c = mapa.celda
    puntos = list(mapa.celdas) + [(int(x // c), int(y // c)) for x, y in mapa.contorno + mapa.pendiente]
    for poli in mapa.zonas.values():
        puntos += [(int(x // c), int(y // c)) for x, y in poli]
    if pos:
        puntos.append((int(pos[0] // c), int(pos[1] // c)))
    if not puntos:
        puntos = [(0, 0)]
    x0 = min(p[0] for p in puntos) - MARGEN
    y0 = min(p[1] for p in puntos) - MARGEN
    ancho = max(60, max(p[0] for p in puntos) - x0 + MARGEN + 1)
    alto = max(40, max(p[1] for p in puntos) - y0 + MARGEN + 1)
    img = np.full((alto * ESCALA, ancho * ESCALA, 3), 25, np.uint8)

    def px(x, y):
        return int((x / c - x0) * ESCALA), int((y / c - y0) * ESCALA)

    for x, y in mapa.interior_pendiente():
        a, b = px(x - c // 2, y - c // 2)
        img[b:b + ESCALA, a:a + ESCALA] = (70, 70, 70)
    for (cx, cy), v in mapa.celdas.items():
        a, b = (cx - x0) * ESCALA, (cy - y0) * ESCALA
        img[b:b + ESCALA, a:a + ESCALA] = (80, 170, 80) if v == "p" else (60, 60, 220)
    for n, poli in mapa.zonas.items():
        pts = np.array([px(*p) for p in poli], np.int32)
        cv2.polylines(img, [pts], True, (60, 60, 255), 2)
        cv2.putText(img, n, tuple(pts[0]), 0, 0.4, (80, 200, 255), 1)
    if len(mapa.pendiente) >= 1:
        pts = np.array([px(*p) for p in mapa.pendiente], np.int32)
        cv2.polylines(img, [pts], False, (0, 200, 255), 1)
    if len(mapa.contorno) >= 2:
        cv2.polylines(img, [np.array([px(*p) for p in mapa.contorno], np.int32)], len(mapa.contorno) >= 3 and not grabando, (230, 200, 60), 2)
    if pos:
        cv2.circle(img, px(*pos), 5, (255, 255, 255), -1)
        cv2.circle(img, px(*pos), 7, (0, 0, 0), 1)
    barra = np.zeros((46, img.shape[1], 3), np.uint8)
    cv2.putText(barra, mapa.resumen()[:110], (6, 16), 0, 0.45, (230, 230, 230), 1)
    estado = "GRABANDO CONTORNO (F7 para cerrar)" if grabando else "F7 contorno · F9/F10 zona prohibida · F12 salir"
    cv2.putText(barra, (aviso if time.time() - ultimo_aviso < 4 and aviso else estado)[:110], (6, 36), 0, 0.45,
                (0, 200, 255) if grabando or aviso else (170, 170, 170), 1)
    return np.vstack([barra, img])
