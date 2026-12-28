"""Ver la veta en la vista aérea, con los nombres de la pantalla apagados. Solo detección: no mueve ni hace clic.

Sin nombres, la veta se reconoce por la forma: una roca oscura y redonda (~32×33 px). Para confirmar que es una veta se
pone el mouse encima, como a mano: aparece «Veta de …» en verde claro junto al cursor.
Rescatado de `core/minado.py` (etiqueta mineria-hasta-2026-12-11), sin la clase `Minero`.
"""
import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import numpy as np

from core import cartel, vista

VERDE_VETA = (93, 231, 122)        # BGR del texto «Veta de …»
TOL = 28


@dataclass
class EtiquetaVeta:
    x: int
    y: int
    w: int
    h: int

    @property
    def centro(self) -> Tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2


def buscar_veta(frame: np.ndarray, cerca_de: Tuple[int, int] = vista.YO) -> Optional[EtiquetaVeta]:
    """La etiqueta «Veta de …» más cercana a `cerca_de` (por defecto, al personaje), o None."""
    if frame is None or frame.ndim != 3:
        return None
    lo = np.array([max(0, c - TOL) for c in VERDE_VETA], np.uint8)
    hi = np.array([min(255, c + TOL) for c in VERDE_VETA], np.uint8)
    m = cv2.inRange(frame, lo, hi)
    for x0, y0, x1, y1 in vista.HUD:
        m[y0:y1, x0:x1] = 0
    unida = cv2.dilate(m, np.ones((3, 11), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(unida)
    cajas: List[EtiquetaVeta] = []
    for i in range(1, n):
        x, y, w, h = (int(v) for v in st[i][:4])
        if 45 <= w - 10 <= 130 and 7 <= h <= 14 and int((m[y:y + h, x:x + w] > 0).sum()) >= 60:
            cajas.append(EtiquetaVeta(x + 5, y, w - 10, h))
    if not cajas:
        return None
    return min(cajas, key=lambda c: (c.centro[0] - cerca_de[0]) ** 2 + (c.centro[1] - cerca_de[1]) ** 2)


ROCA_LADO = (24, 100)              # px de ancho y alto de la roca: de 32 (cámara lejos) a 68 (G sostenida, lo más cerca)
ROCA_AREA_MIN = 500                # el personaje es otro bloque oscuro, de ~330 px de área
RADIO_ROCA = 330                   # px alrededor del personaje donde se busca


def buscar_roca(frame: np.ndarray, cerca_de: Tuple[int, int] = vista.YO, radio: int = RADIO_ROCA
                ) -> Optional[Tuple[int, int]]:
    """Centro (x, y) de la roca oscura y redonda más grande a menos de `radio` de `cerca_de`, o None."""
    if frame is None or frame.ndim != 3:
        return None
    oscuro = (frame.max(axis=2) < 55).astype(np.uint8)
    alto, ancho = frame.shape[:2]
    if alto >= 560 and ancho >= 780:                            # cuadro completo: la barra de abajo y el minimapa son oscuros
        oscuro[530:, :] = 0
        oscuro[:170, 655:] = 0
    n, _, st, cen = cv2.connectedComponentsWithStats(oscuro)
    mejor, mejor_a = None, 0
    for i in range(1, n):
        x, y, w, h, area = (int(v) for v in st[i])
        if x <= 1 or y <= 1 or x + w >= ancho - 1 or y + h >= alto - 1:
            continue                                            # cortada por el borde: un árbol o un edificio, no la roca
        if not (ROCA_LADO[0] <= w <= ROCA_LADO[1] and ROCA_LADO[0] <= h <= ROCA_LADO[1]):
            continue
        if area < ROCA_AREA_MIN or area < 0.4 * w * h or not 0.75 <= w / h <= 1.35:
            continue
        cx, cy = x + w // 2, y + h // 2
        d = ((cx - cerca_de[0]) ** 2 + (cy - cerca_de[1]) ** 2) ** 0.5
        if d <= radio and area > mejor_a:                       # la más grande: el personaje es otro bloque oscuro, más chico
            mejor, mejor_a = (cx, cy), area
    return mejor


def _rocas_por_color(frame: np.ndarray, centro: Tuple[int, int], radio: int) -> List[Tuple[int, int]]:
    """Bultos oscuros que no son verdes, del más cercano al más lejano. A la sombra de un árbol la roca tiene el mismo
    brillo que las hojas y por umbral de brillo se funde con ellas; por color se separa."""
    f = frame.astype(np.int16)
    b, g, r = f[..., 0], f[..., 1], f[..., 2]
    m = ((f.max(axis=2) < 110) & (g - r < 4) & (g - b < 40)).astype(np.uint8)
    if frame.shape[0] >= 560 and frame.shape[1] >= 780:
        m[530:, :] = 0
        m[:170, 655:] = 0
    n, _, st, _c = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)))
    halladas = []
    for x, y, w, h, area in ([int(v) for v in s] for s in st[1:n]):
        if not (24 <= w <= 100 and 24 <= h <= 100) or area < 0.4 * w * h or not 0.55 <= w / h <= 1.8:
            continue
        c = (x + w // 2, y + h // 2)
        d = math.hypot(c[0] - centro[0], c[1] - centro[1])
        if 30 <= d <= radio:
            halladas.append((d, c))
    return [c for _, c in sorted(halladas)]


def aros(frame: np.ndarray, centro: Tuple[int, int] = vista.YO, radio: int = RADIO_ROCA) -> List[Tuple[int, int]]:
    """Centros de los aros naranjas que el juego dibuja alrededor de la veta elegida: tres arcos, en un cuadrado de unos 44 px.
    Se ve aunque un mob tape parte de la roca."""
    if frame is None or frame.ndim != 3:
        return []
    f = frame.astype(np.int16)
    m = ((f[..., 2] > 170) & (f[..., 2] - f[..., 1] > 90) & (f[..., 0] < 90)).astype(np.uint8)
    if frame.shape[0] >= 560 and frame.shape[1] >= 780:
        m[530:, :] = 0
        m[:170, 655:] = 0
    n, _, st, _c = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)))
    arcos = [tuple(int(v) for v in s) for s in st[1:n] if s[4] >= 25 and s[2] <= 56 and s[3] <= 56]
    halladas: List[Tuple[float, Tuple[int, int]]] = []
    for x, y, w, h, _a in arcos:
        juntos = [o for o in arcos if math.hypot(o[0] + o[2] / 2 - x - w / 2, o[1] + o[3] / 2 - y - h / 2) <= 42]
        x0, y0 = min(o[0] for o in juntos), min(o[1] for o in juntos)
        x1, y1 = max(o[0] + o[2] for o in juntos), max(o[1] + o[3] for o in juntos)
        c = ((x0 + x1) // 2, (y0 + y1) // 2)
        d = math.hypot(c[0] - centro[0], c[1] - centro[1])
        if 36 <= x1 - x0 <= 54 and 36 <= y1 - y0 <= 54 and d <= radio and all(c != o for _, o in halladas):
            halladas.append((d, c))
    return [c for _, c in sorted(halladas)]


def candidatas_roca(frame: np.ndarray, centro: Tuple[int, int] = vista.YO, radio: int = RADIO_ROCA, max_n: int = 6
                    ) -> List[Tuple[int, int]]:
    """Todos los bloques oscuros con tamaño de roca a menos de `radio` del personaje: primero los que se separan del pasto por color
    y después los demás, cada grupo del más cercano al más lejano. Varios umbrales de brillo: la roca sobre piedra o con otra luz es más clara (la forma estricta la descartaba por
    9 px de área). Los mobs también pasan; los descarta el cartel con el mouse. Se acerca a la veta, así que la roca
    suele ser la más cercana."""
    if frame is None or frame.ndim != 3:
        return []
    alto, ancho = frame.shape[:2]
    halladas: List[Tuple[float, Tuple[int, int]]] = []
    for umbral in (55, 70, 85, 100):
        oscuro = (frame.max(axis=2) < umbral).astype(np.uint8)
        if alto >= 560 and ancho >= 780:
            oscuro[530:, :] = 0
            oscuro[:170, 655:] = 0
        n, _, st, _c = cv2.connectedComponentsWithStats(oscuro)
        for i in range(1, n):
            x, y, w, h, area = (int(v) for v in st[i])
            if x <= 1 or y <= 1 or x + w >= ancho - 1 or y + h >= alto - 1:
                continue
            if not (28 <= w <= 100 and 28 <= h <= 100) or area < 350 or area < 0.15 * w * h or not 0.55 <= w / h <= 1.8:
                continue
            c = (x + w // 2, y + h // 2)
            d = math.hypot(c[0] - centro[0], c[1] - centro[1])
            if 30 <= d <= radio and all(math.hypot(c[0] - o[0], c[1] - o[1]) > 25 for _, o in halladas):
                halladas.append((d, c))                    # el personaje (d < 30) no cuenta; un duplicado de otro umbral, tampoco
    color = _rocas_por_color(frame, centro, radio)
    resto = [c for _, c in sorted(halladas) if all(math.hypot(c[0] - o[0], c[1] - o[1]) > 25 for o in color)]
    return (color + resto)[:max_n]


class BultosQuietos:
    """Los bultos con tamaño de roca que llevan un rato sin moverse ni cambiar, para pasarles el mouse una vez. Un mob respira o camina;
    una roca no. Solo sirve con el personaje y la cámara quietos: si se mueven, `olvidar`."""
    CADA, QUIETO, OLVIDO = 0.5, 3.0, 300.0                 # s: entre miradas, sin cambiar para creer que es una roca, y hasta volver a mirarlo
    LADO, CAMBIO = 12, 0.10                                # medio lado del parche que se compara, y cuánto puede cambiar

    def __init__(self) -> None:
        self.olvidar()

    def olvidar(self) -> None:
        self._vistos: List[dict] = []
        self._miro = float("-inf")

    def _parche(self, gris: np.ndarray, p: Tuple[int, int]) -> np.ndarray:
        return gris[p[1] - self.LADO:p[1] + self.LADO, p[0] - self.LADO:p[0] + self.LADO]

    def mirar(self, frame: np.ndarray, ahora: float, radio: int) -> Optional[Tuple[int, int]]:
        """El bulto quieto más cercano que falta revisar, o None."""
        if frame is None or frame.ndim != 3 or ahora - self._miro < self.CADA:
            return None
        self._miro, gris = ahora, cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        siguen = []
        for b in self._vistos:                             # se compara el lugar, no el bulto: con alguien al lado el bulto cambia de forma
            parche = self._parche(gris, b["punto"])
            if float((cv2.absdiff(parche, b["parche"]) > 18).mean()) <= self.CAMBIO:
                siguen.append(b)
        self._vistos = siguen
        for p in candidatas_roca(frame, radio=radio, max_n=10):
            parche = self._parche(gris, p)
            if parche.shape == (2 * self.LADO, 2 * self.LADO) and all(math.hypot(p[0] - b["punto"][0], p[1] - b["punto"][1]) > 20 for b in self._vistos):
                self._vistos.append({"punto": p, "parche": parche.copy(), "desde": ahora, "revisado": float("-inf")})
        listos = [b for b in self._vistos if ahora - b["desde"] >= self.QUIETO and ahora - b["revisado"] >= self.OLVIDO]
        return min((b["punto"] for b in listos), key=lambda p: math.hypot(p[0] - vista.YO[0], p[1] - vista.YO[1]), default=None)

    def revisado(self, punto: Tuple[int, int], ahora: float) -> None:
        for b in self._vistos:
            if b["punto"] == punto:
                b["revisado"] = ahora

    def sigue(self, punto: Tuple[int, int]) -> bool:
        return any(b["punto"] == punto for b in self._vistos)


def buscar_roca_cerca(frame: np.ndarray, previsto: Tuple[int, int], radio: int = 100) -> Optional[Tuple[int, int]]:
    """La roca cerca de donde debería estar, más permisiva que `buscar_roca`: varios umbrales de brillo (la roca sobre
    piedra o con otra luz es más clara y se parte o se pega a un mob) y proporciones más flojas. Se queda con el
    bloque más cercano al punto previsto. El cartel con el mouse la confirma después."""
    if frame is None or frame.ndim != 3:
        return None
    alto, ancho = frame.shape[:2]
    mejor, mejor_d = None, 1e9
    for umbral in (55, 70, 85):
        oscuro = (frame.max(axis=2) < umbral).astype(np.uint8)
        if alto >= 560 and ancho >= 780:
            oscuro[530:, :] = 0
            oscuro[:170, 655:] = 0
        n, _, st, cen = cv2.connectedComponentsWithStats(oscuro)
        for i in range(1, n):
            x, y, w, h, area = (int(v) for v in st[i])
            if x <= 1 or y <= 1 or x + w >= ancho - 1 or y + h >= alto - 1:
                continue
            if not (28 <= w <= 100 and 28 <= h <= 100) or area < 350 or area < 0.15 * w * h or not 0.55 <= w / h <= 1.8:
                continue
            cx, cy = x + w // 2, y + h // 2
            if abs(cx - frame.shape[1] // 2) < 30 and abs(cy - vista.YO[1]) < 40:
                continue                                        # el personaje mismo
            d = math.hypot(cx - previsto[0], cy - previsto[1])
            if d <= radio and d < mejor_d:
                mejor, mejor_d = (cx, cy), d
    return mejor


PREFIJO = 30                         # columnas de «Veta de » en el texto (iguales en todas las vetas «Veta de …»)
DIF_NOMBRE = 0.08                    # fracción de píxeles del texto que pueden diferir


def _dif(a: np.ndarray, b: np.ndarray) -> float:
    """Diferencia entre dos textos alineados por arriba o por la base (una tilde, como la É, suma filas arriba)."""
    w = min(a.shape[1], b.shape[1])
    mejor = 1e9
    for arriba in (True, False):
        h = min(a.shape[0], b.shape[0])
        aa = a[:h, :w] if arriba else a[a.shape[0] - h:, :w]
        bb = b[:h, :w] if arriba else b[b.shape[0] - h:, :w]
        mejor = min(mejor, float((aa != bb).sum()) / max(1, int(bb.sum())))
    return mejor


def leer_nombre(frame: np.ndarray, punto: Tuple[int, int], radio: int = 45) -> Optional[str]:
    """El nombre de la veta cuyo cartel está junto al cursor (que está sobre `punto`), o None.

    El texto de los carteles es de la misma tipografía que las plantillas de `core_templates/vetas`, así que se lo
    compara píxel a píxel: un nombre conocido se devuelve tal cual; una veta nueva («Veta de …» con otro nombre)
    se devuelve como «Veta de ?». Cualquier otro cartel (un enemigo, un jugador) devuelve None."""
    et = buscar_veta(frame, punto)
    if et is None or ((et.centro[0] - punto[0]) ** 2 + (et.centro[1] - punto[1]) ** 2) ** 0.5 > radio:
        return None
    y0, x0 = max(0, et.y - 3), max(0, et.x - 5)
    m = cartel.mascara(frame[y0:et.y + et.h + 3, x0:et.x + et.w + 5])
    ys, xs = np.nonzero(m)
    if xs.size < 40:
        return None
    t = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    nombres = cartel.cargar_nombres()
    for nombre, plantilla in nombres.items():
        if abs(t.shape[1] - plantilla.shape[1]) <= 1 and abs(t.shape[0] - plantilla.shape[0]) <= 3 and _dif(t, plantilla) <= DIF_NOMBRE:
            return nombre
    prefijo = nombres.get("Veta de Amatista")
    if prefijo is None:
        prefijo = next((v for k, v in nombres.items() if k.startswith("Veta de")), None)
    if prefijo is not None and t.shape[1] >= PREFIJO + 8 and _dif(t[:, :PREFIJO], prefijo[:, :PREFIJO]) <= DIF_NOMBRE:
        return "Veta de ?"
    return None


def confirma_nombre(frame: np.ndarray, punto: Tuple[int, int], radio: int = 45) -> bool:
    """¿El cartel junto al cursor es el nombre de una veta?"""
    return leer_nombre(frame, punto, radio) is not None
