"""Minado de una veta ya alcanzada, en vista aérea y con los nombres de la pantalla apagados.

Sin nombres, la veta se reconoce por la forma: una roca oscura y redonda (~32×33 px) pegada al personaje, que es
otro bloque oscuro más chico. Para confirmar que es una veta (y no una piedra del suelo) se pone el mouse encima,
como a mano: aparece su nombre en verde claro (BGR ~ (93,231,122)) junto al cursor. Recién ahí se hace el clic.

Cada intento termina con un mensaje del chat: «La minería ha resultado satisfactoria.» o el de falla (el azar de si da
el mineral). Con éxito (o si la roca ya no está) sigue el Z hasta 20 veces; con falla se vuelve a minar. Después aprieta Z hasta que sale «Recibido Mineral …».
Con un mob o un texto desconocido cerca no hace clic: espera.
"""
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

import contextlib
import math
import time

import cv2
import numpy as np

from core import aviso_sale, cartel, chat, vista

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


PX_POR_UNIDAD = 45.0                 # px de pantalla por unidad del minimapa con la G sostenida (medido: 5,8 u ≈ 262 px)


def esperada_en_pantalla(pos: Tuple[int, int], veta: Tuple[float, float], rumbo: float,
                         centro: Tuple[int, int] = vista.YO, px_por_u: float = PX_POR_UNIDAD) -> Tuple[int, int]:
    """Dónde debería verse la veta en pantalla: la cámara mira hacia donde mira el personaje, así que lo que está
    adelante queda arriba y lo que está a la derecha, a la derecha. `rumbo` en rad, como lo mide `Camino`."""
    dx, dy = veta[0] - pos[0], veta[1] - pos[1]
    d = math.hypot(dx, dy)
    rel = math.atan2(dy, dx) - rumbo
    return int(round(centro[0] + math.sin(rel) * d * px_por_u)), int(round(centro[1] - math.cos(rel) * d * px_por_u))


def candidatas_roca(frame: np.ndarray, centro: Tuple[int, int] = vista.YO, radio: int = RADIO_ROCA, max_n: int = 6
                    ) -> List[Tuple[int, int]]:
    """Todos los bloques oscuros con tamaño de roca a menos de `radio` del personaje, del más cercano al más lejano.
    Varios umbrales de brillo: la roca sobre piedra o con otra luz es más clara (la forma estricta la descartaba por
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
    return [c for _, c in sorted(halladas)][:max_n]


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


_CATALOGOS_CUERPOS: Optional[list] = None
_USAR_DETECTOR = True                # los tests lo apagan para no depender de un modelo entrenado en la máquina


def cuerpos_por_imagen(frame: np.ndarray, zona: Optional[Tuple[int, int, int, int]] = None) -> List[Tuple[float, float]]:
    """Mobs y personajes reconocidos por su imagen (core/catalogo.py, muestrario de las pruebas): los mobs rosados no
    son más oscuros que el piso y sin nombres no se veían. Sin HUD, chat ni minimapa; el propio personaje no cuenta."""
    global _CATALOGOS_CUERPOS
    if _CATALOGOS_CUERPOS is None:
        from core.catalogo import Catalogo
        _CATALOGOS_CUERPOS = [Catalogo("mobs"), Catalogo("personajes")]
    if frame is None or frame.ndim != 3:
        return []
    alto, ancho = frame.shape[:2]
    x0, y0, x1, y1 = zona or (0, 0, ancho, min(alto, 500))
    if _USAR_DETECTOR:
        from core import detector                               # YOLO entrenado (tools/entrenar_detector.py), si está
        hallados = detector.cuerpos(frame)
        if hallados is not None:
            return [(x, y) for x, y in hallados if x0 <= x < x1 and y0 <= y < y1]
    if not any(cat.muestras() for cat in _CATALOGOS_CUERPOS):
        return []
    puntos = []
    for x, y in manchas_no_piso(frame):                         # buscar en toda la pantalla: 0 % (11/12)
        if not (x0 <= x < x1 and y0 <= y < y1):
            continue
        if abs(x - ancho // 2) < 30 and abs(y - vista.YO[1]) < 45:
            continue                                            # yo
        if ancho >= 780 and (y < 185 and x > 600):
            continue                                            # minimapa
        if any(cat.reconocer(frame, (x, y), umbral=SIMILITUD_CUERPO)[0] for cat in _CATALOGOS_CUERPOS):
            puntos.append((float(x), float(y)))
    return puntos


DIF_NO_PISO = 80                     # diferencia de color (Lab) con el piso de alrededor (80: menos marcas falsas que 60, mismos aciertos)
SIMILITUD_CUERPO = 0.70              # con el muestrario: 57 % de los mobs, 36 % de marcas falsas, 84 ms (capturas del 10/12)


def manchas_no_piso(frame: np.ndarray) -> List[Tuple[int, int]]:
    """Centros de las manchas con tamaño de personaje que se separan del piso por color, claras u oscuras: son los
    candidatos a mob o jugador que después se comparan con el muestrario."""
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    chico = cv2.resize(lab, (lab.shape[1] // 4, lab.shape[0] // 4), interpolation=cv2.INTER_AREA)
    fondo = cv2.resize(cv2.medianBlur(chico, 21), (lab.shape[1], lab.shape[0]), interpolation=cv2.INTER_LINEAR)
    d = cv2.absdiff(lab, fondo).astype(np.int16).sum(axis=2)      # piso de ~84 px: más ancho que un mob parejo
    m = (d > DIF_NO_PISO).astype(np.uint8)
    m = cv2.dilate(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((4, 4), np.uint8)), np.ones((9, 9), np.uint8))
    m[500:] = 0
    n, _, st, cen = cv2.connectedComponentsWithStats(m)
    return [(int(cen[i][0]), int(cen[i][1])) for i in range(1, n)
            if AREA_CUERPO[0] <= st[i][4] <= 3500 and st[i][2] <= 90 and st[i][3] <= 110]


def cuerpos_en_pantalla(frame: np.ndarray) -> List[Tuple[float, float]]:
    """Dónde están parados los personajes (mobs y jugadores). Además de las etiquetas «Lv NN» de `vista.detectar`,
    cuenta cada título celeste («Caballeroso») suelto: con mucha gente encima de una veta los «Lv» se pisan y se funden
    en uno (contaba 3 donde había 8), pero cada jugador sigue mostrando su título. Mi propio título no cuenta."""
    v = vista.detectar(frame)
    cuerpos = [e.cuerpo for e in (*v.mobs, *v.desconocidos)]
    lo = np.array([max(0, c - 40) for c in vista.CELESTE_CLASE], np.uint8)
    hi = np.array([min(255, c + 40) for c in vista.CELESTE_CLASE], np.uint8)
    m = cv2.inRange(frame, lo, hi)
    for x0, y0, x1, y1 in vista.HUD:
        m[y0:y1, x0:x1] = 0
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((3, 7), np.uint8)))
    propio = getattr(v, "propio", None)
    for i in range(1, n):
        x, y, w, h = (int(c) for c in st[i][:4])
        if not (35 <= w <= 110 and 6 <= h <= 16):
            continue
        if propio is not None and abs(y - propio[1]) <= 6 and propio[0] - 5 <= x <= propio[0] + propio[2] + 40:
            continue                                                    # «Caballeroso» al lado de mi «Lv»: soy yo
        c = (x + w / 2, y + h / 2 + vista.CUERPO_BAJO_NOMBRE)
        if all(math.hypot(c[0] - a, c[1] - b) > 25 for a, b in cuerpos):
            cuerpos.append(c)
    for c in cuerpos_por_imagen(frame):                                 # sin nombre: por la imagen del muestrario
        if all(math.hypot(c[0] - a, c[1] - b) > 25 for a, b in cuerpos):
            cuerpos.append(c)
    return cuerpos


OSCURO_CUERPO = 45                   # cuánto más oscuro que el piso de alrededor tiene que ser un píxel para ser «cuerpo»
AREA_CUERPO = (200, 3000)            # px de una mancha con tamaño de personaje (más chico: grietas; más grande: sombras de edificios)


def mascara_cuerpos(frame: np.ndarray) -> Optional[np.ndarray]:
    """Máscara (1 = ocupado) de los personajes por su forma, quietos o no y sin depender de los nombres (van apagados).
    El piso del templo es piedra clara: un jugador o una mascota es una mancha bastante más oscura que el piso que
    la rodea. Las grietas del piso son finas y se van con la apertura. Sin HUD, chat ni minimapa (11/12)."""
    if frame is None or frame.ndim != 3:
        return None
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    d = cv2.subtract(cv2.medianBlur(g, 41), g)
    m = (d > OSCURO_CUERPO).astype(np.uint8)
    m = cv2.dilate(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((4, 4), np.uint8)), np.ones((9, 9), np.uint8))
    alto, ancho = m.shape[:2]
    if alto >= 560 and ancho >= 780:
        m[500:, :] = 0
        m[:185, 600:] = 0
        m[:140, :130] = 0
        m[440:, 740:] = 0
    n, etiquetas, st, _ = cv2.connectedComponentsWithStats(m)
    salida = np.zeros_like(m)
    for i in range(1, n):
        x, y, w, h, area = (int(v) for v in st[i])
        if AREA_CUERPO[0] <= area <= AREA_CUERPO[1] and w <= 90 and h <= 110:
            salida[etiquetas == i] = 1
    return salida


PEGADO_PX = 60                       # a cuántos px del personaje una mancha ya lo está tapando (mob de la traba 02:17: 37 px)
AREA_PEGADO = 350                    # menos que esto, cerca de mí, son sombras de escalones (264 px en la escalera, 11/12)


def cuerpo_pegado(frame: np.ndarray, yo: Tuple[int, int] = vista.YO) -> bool:
    """¿Hay alguien (mob, jugador, mascota) pegado al personaje? Por la forma, sin nombres: con los nombres apagados
    `vista.detectar` no ve a nadie y el camino marcaba como pared la celda donde lo frenaba un mob (11/12).
    La mancha que contiene al propio personaje no cuenta."""
    m = mascara_cuerpos(frame)
    if m is None:
        return False
    n, etiquetas, st, _ = cv2.connectedComponentsWithStats(m)
    alto, ancho = m.shape[:2]
    propia = etiquetas[min(yo[1], alto - 1), min(yo[0], ancho - 1)]
    x0, y0 = max(0, yo[0] - PEGADO_PX), max(0, yo[1] - PEGADO_PX)
    ventana = etiquetas[y0:yo[1] + PEGADO_PX, x0:yo[0] + PEGADO_PX]
    ys, xs = np.mgrid[y0:y0 + ventana.shape[0], x0:x0 + ventana.shape[1]]
    cerca = np.hypot(xs - yo[0], ys - yo[1]) <= PEGADO_PX
    for i in np.unique(ventana[cerca]):
        if i != 0 and i != propia and st[i][4] >= AREA_PEGADO:
            return True
    zona = (yo[0] - PEGADO_PX - 30, yo[1] - PEGADO_PX - 30, yo[0] + PEGADO_PX + 30, yo[1] + PEGADO_PX + 30)
    return any(math.hypot(x - yo[0], y - yo[1]) <= PEGADO_PX for x, y in cuerpos_por_imagen(frame, zona))


PREFIJO = 30                         # columnas de «Veta de » en el texto (iguales en todas las vetas «Veta de …»)
UMBRAL_MOVIMIENTO = 18               # diferencia de gris entre cuadros que cuenta como «alguien se mueve»
GENTE_TAPA = 3                       # con 3 se acepta un cartel ilegible: los nombres apilados se funden y cuentan de menos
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


class Minero:
    """`capturar()` devuelve el cuadro BGR; `mover(x, y)` y `clic(x, y)` actúan en coordenadas de ese cuadro."""

    def __init__(self, capturar: Callable[[], np.ndarray], mover: Callable[[int, int], None],
                 clic: Callable[[int, int], None], dormir: Callable[[float], None],
                 avisar: Callable[[str], None] = print, abortar: Callable[[], bool] = lambda: False,
                 espera: float = 120.0, reintentos: int = 60, espera_mob: float = 3.0, max_esperas_mob: int = 10,
                 centro: Tuple[int, int] = vista.YO, tecla: Optional[Callable[[str], None]] = None,
                 recogido: Optional[Callable[[np.ndarray], bool]] = None, z_max: int = 20, z_cada: float = 0.7,
                 preparar: Optional[Callable[[], None]] = None, paso_espera: float = 1.0,
                 asentar: float = 1.5, nombre_esperado: Optional[str] = None, nombre_fallo: str = "fallo", guardar_desconocido: Optional[Callable[[np.ndarray], str]] = None,
                 girar: Optional[Callable[[str], None]] = None, max_giros: int = 3, teclas_giro: Tuple[str, ...] = ("e", "q"),
                 reposo: Optional[Tuple[int, int]] = None, turno=None,
                 registrar: Optional[Callable[[str, np.ndarray, dict], None]] = None,
                 donde: Optional[Callable[[], Optional[Tuple[int, int]]]] = None,
                 eventos: Optional[Callable[[str, dict], None]] = None,
                 espera_confirmar: float = 45.0, max_sin_confirmar: int = 2, max_duracion: float = 0.0,
                 max_gente_roca: int = 4, radio_gente_roca: float = 70.0,
                 libre_px: float = 38.0, radio_roca_cerca: int = 100,
                 veta_en_minimapa: Optional[Callable[[], Optional[bool]]] = None, giros_rescate: int = 4, catalogo=None,
                 pulso: Optional[Callable[[str, float], None]] = None, servo_pulsos: int = 0, servo_px_ok: float = 60.0,
                 servo_pulso_seg: float = 0.25, servo_giro_seg: float = 0.12, max_huecos: int = 30, espera_hueco: float = 4.0, paso_hueco: float = 2.5, max_reubicar: int = 6,
                 camara: Optional[Callable[[str, float], None]] = None, zoom_revision: bool = False,
                 huecos_por_camara: bool = False, ocupada_roca: float = 0.35,
                 al_confirmar: Optional[Callable[[], None]] = None,
                 juez: Optional[Callable[[np.ndarray, Tuple[int, int]], Optional[bool]]] = None):
        self.juez = juez             # core.juez.es_veta (IA de la 3060): la última palabra si ni el cartel ni el muestrario alcanzan
        self.capturar, self.mover, self.clic, self.dormir = capturar, mover, clic, dormir
        self.avisar, self.abortar = avisar, abortar
        self.espera, self.reintentos, self.espera_mob, self.max_esperas_mob = espera, reintentos, espera_mob, max_esperas_mob
        self.centro = centro
        self.tecla, self.recogido, self.z_max, self.z_cada = tecla, recogido, z_max, z_cada
        self.paso_espera, self.asentar, self._mouse, self.ultimo_nombre = paso_espera, asentar, None, None
        self.nombre_fallo, self.guardar_desconocido = nombre_fallo, guardar_desconocido
        self.turno = turno                                   # core.turno.Turno: se suelta mientras se espera el resultado
        # Un mob parado encima de la veta la tapa o se lleva el clic: girar un poco la cámara la destapa.
        self.girar, self.max_giros, self.teclas_giro, self.reposo = girar, max_giros, teclas_giro, reposo
        # Hay que CONFIRMAR que está minando: el primer mensaje de minería (éxito o falla) tiene que salir en `espera_confirmar` s.
        # Si no sale tras `max_sin_confirmar` clics, el personaje no llega a la roca (gente encima, obstáculo): 'bloqueada'.
        self.espera_confirmar, self.max_sin_confirmar = espera_confirmar, max_sin_confirmar
        self.libre_px, self.max_huecos, self.espera_hueco, self.paso_hueco = libre_px, max_huecos, espera_hueco, paso_hueco
        self.max_reubicar = max_reubicar
        self.radio_roca_cerca = radio_roca_cerca
        self.veta_en_minimapa, self.giros_rescate = veta_en_minimapa, giros_rescate
        self.catalogo = catalogo     # core.catalogo.Catalogo("vetas"): reconocer la roca por imagen si el cartel no se lee
        self.insistir = 10           # clics de más mientras el minimapa siga mostrando la veta, aunque el cartel no se lea
        self.pulso, self.servo_pulsos, self.servo_px_ok = pulso, servo_pulsos, servo_px_ok
        self.servo_pulso_seg, self.servo_giro_seg = servo_pulso_seg, servo_giro_seg
        self.max_duracion = max_duracion                      # tope de tiempo por veta (0 = sin tope)
        self.max_gente_roca, self.radio_gente_roca = max_gente_roca, radio_gente_roca
        # Sin nombres en pantalla no hay etiquetas de jugadores: la gente se ve porque se MUEVE (el golpe del pico) y la roca
        # y el piso no. Con `huecos_por_camara`, si más de `ocupada_roca` del anillo alrededor de la roca se mueve, se busca un hueco.
        self.huecos_por_camara, self.ocupada_roca = huecos_por_camara, ocupada_roca
        self.al_confirmar = al_confirmar        # una vez, con la veta confirmada y antes del 1.er clic (la líder avisa a la seguidora)
        self.camara, self.zoom_revision = camara, zoom_revision      # camara(tecla, segundos): R acerca, F aleja, G sube, T baja
        self.eventos = eventos                  # (nombre, datos): cada transición queda en el diario (eventos.csv)
        self.donde = donde                      # dónde debería verse la veta en pantalla (por posición y rumbo), si se sabe
        self.registrar = registrar              # (motivo, cuadro, contexto): deja el caso en el diario (core/diario.py)
        self.stats = self._stats_nuevas()
        self._sin_cartel = False                # el último _posar no vio ningún cartel de veta (no es que sea otra veta)
        self.nombre_esperado = nombre_esperado      # el nombre que leyó el radar; si el cartel dice otro, no se mina
        self.preparar = preparar            # al empezar: por ejemplo, G sostenida para la vista lo más aérea posible

    @staticmethod
    def _stats_nuevas() -> dict:
        return {"clics": 0, "con_mineral": 0, "fallos": 0, "timeouts": 0, "giros": 0, "z_sin_confirmar": 0, "esperas_mob": 0}

    RADIO_JUGADOR = 60                  # px: un jugador que mina al lado no molesta; solo si está casi encima de la roca

    @staticmethod
    def _alguien_cerca(frame: np.ndarray, radio: float = 90) -> bool:
        """Un mob a menos de `radio` px (90: lo que alcanza a tapar la roca; en esta zona los mobs no atacan, así que uno
        más lejos no es motivo para esperar), o un jugador a menos de `RADIO_JUGADOR`. Con los nombres encendidos hay etiquetas
        de otros jugadores minando al lado todo el tiempo, y esos no son un obstáculo."""
        v = vista.detectar(frame)
        return bool(v.mobs_cerca(radio)) or any(d.distancia() <= Minero.RADIO_JUGADOR for d in v.desconocidos)

    def _veta_a_la_vista(self, frame: np.ndarray, punto: Optional[Tuple[int, int]]) -> bool:
        """Con los nombres encendidos: hay un cartel «Veta de …» (verde claro, se lee por color aunque se pisen otros
        textos) a menos de 70 px de `punto`. Es la señal de que la veta sigue ahí."""
        if punto is None:
            return False
        et = buscar_veta(frame, punto)
        return et is not None and math.hypot(et.centro[0] - punto[0], et.centro[1] - punto[1]) <= 70

    def evento(self, nombre: str, **datos) -> None:
        """Una transición del minero (ver core/situacion.py). Nunca corta el minado."""
        if self.eventos is None:
            return
        try:
            self.eventos(nombre, datos)
        except Exception:
            pass

    def _caso(self, motivo: str, **contexto) -> None:
        """Guarda un cuadro del momento para revisarlo después. Nunca corta el minado."""
        if self.registrar is None:
            return
        try:
            self.registrar(motivo, self.capturar(), {"esperada": self.nombre_esperado, "roca": self._mouse, **contexto})
        except Exception:
            pass

    def recoger(self) -> str:
        """Tras minar con éxito: aprieta Z hasta que `recogido(frame)` confirme que se levantó el objeto.

        'recogido', 'sin_confirmar' (se apretó `z_max` veces y no hay detector que lo confirme o no lo vio) o
        'abortado'. Sin `tecla` no hace nada."""
        if self.tecla is None:
            return "sin_confirmar"
        recogido = self.recogido
        if recogido is None:
            marca = chat.marcar(self.capturar(), "recibido")
            recogido = lambda f: chat.nuevo(f, "recibido", marca)       # noqa: E731
        for k in range(1, self.z_max + 1):
            if self.abortar():
                return "abortado"
            self.tecla("z")
            self.dormir(self.z_cada)
            if recogido(self.capturar()):
                self.avisar(f"Objeto recogido (Z x{k}).")
                return "recogido"
        self.avisar(f"Apreté Z {self.z_max} veces y no confirmé que se recogiera el objeto: sigo minando.")
        self.stats["z_sin_confirmar"] += 1
        self._caso("z_sin_confirmar", z=self.z_max)
        return "sin_confirmar"

    def _exito(self) -> str:
        self.avisar("La veta ya no está: minada.")
        self.recoger()
        return "minada"

    def _roca_estable(self) -> Optional[Tuple[int, int]]:
        """La roca, una vez que la cámara se asentó (tras la G sigue moviéndose un rato): dos lecturas seguidas
        a 0,5 s con la misma posición. None si no hay roca."""
        self.dormir(self.asentar)
        anterior = None
        for _ in range(8):
            roca = buscar_roca(self.capturar(), self.centro)
            if roca is None:
                return None
            if anterior is not None and abs(roca[0] - anterior[0]) <= 3 and abs(roca[1] - anterior[1]) <= 3:
                return roca
            anterior = roca
            self.dormir(0.5)
        return anterior

    def _buscar_con_mouse(self) -> Optional[Tuple[int, int]]:
        """Si la forma no alcanza (roca más clara, pegada a un mob), usa el hit-test del juego: pasa el mouse por los
        puntos alrededor de donde debería estar la veta y se queda con el primero que muestra un cartel «Veta de …»."""
        previsto = self.donde() if self.donde else None
        ancho, alto = 800, 600
        puntos = []
        if previsto is not None:
            puntos = [previsto]
            for radio, n in ((28, 8), (56, 12), (84, 16)):
                puntos += [(int(previsto[0] + radio * math.cos(2 * math.pi * k / n)),
                            int(previsto[1] + radio * math.sin(2 * math.pi * k / n))) for k in range(n)]
        puntos = [p for p in puntos if 20 <= p[0] <= ancho - 20 and 20 <= p[1] <= alto - 80]
        marco = self.capturar()
        candidatas = candidatas_roca(marco, self.centro)             # lo visual primero: los bloques con tamaño de roca
        et = buscar_veta(marco, self.centro)                         # con los nombres encendidos, el cartel está sobre la roca
        if et is not None:
            candidatas = [(int(et.centro[0]), int(et.centro[1]) + 14)] + candidatas
        puntos = candidatas + puntos                              # y recién después, lo previsto por la geometría
        self.avisar(f"La forma estricta no encuentra la roca: pruebo con el mouse {len(candidatas)} bloques candidatos"
                    f" {candidatas} y después alrededor de {previsto}.")
        for p in puntos:
            if self.abortar():
                return None
            self.mover(*p)
            self._mouse = p
            self.dormir(0.35)
            if leer_nombre(self.capturar(), p) is not None:
                self.avisar(f"Cartel de veta con el mouse en {p}.")
                return p
        return None

    def _girar(self, giros: int, limite: Optional[int] = None) -> bool:
        """Gira un poco la cámara (alternando el sentido) para despejar una veta tapada. False si no hay con qué
        o ya se giró el máximo de veces en este intento."""
        limite = self.max_giros if limite is None else limite
        if self.girar is None or giros >= limite:
            return False
        tecla = self.teclas_giro[giros % len(self.teclas_giro)]
        self.avisar(f"Giro un poco la cámara ({tecla.upper()}) por si algo tapa la veta ({giros + 1}/{limite}).")
        self._caso("giro_antes", tecla=tecla, n=giros + 1)
        self.stats["giros"] += 1
        self.girar(tecla)
        self._mouse = None                      # la roca cambió de lugar en la pantalla
        if self.reposo:                         # con el mouse encima el cartel tapa la roca y no se la encuentra
            self.mover(*self.reposo)
        self.dormir(self.asentar)
        self._caso("giro_despues", tecla=tecla, n=giros + 1)
        return True

    def _apuntar(self) -> Tuple[Optional[Tuple[int, int]], str]:
        """Busca la roca, espera si hay un mob cerca y pone el mouse encima para confirmar el nombre de la veta.
        Si el cartel no es el de una veta (¿un mob encima?) gira un poco la cámara y reintenta.
        Devuelve (roca, "") o (None, motivo)."""
        esperas_mob, giros = 0, 0
        while True:
            if self.abortar():
                return None, "abortado"
            roca = self._roca_estable() or self._roca_por_cartel() or self._roca_cerca_de_lo_previsto()
            if roca is None and self.veta_en_minimapa is not None and self.veta_en_minimapa() is False:
                # sin roca a la vista y el minimapa ya no la muestra: se agotó (o se la llevaron). No se pierde tiempo con el mouse ni los giros.
                self.evento("veta_ausente", n=giros)
                self.avisar("La roca no está y el minimapa tampoco muestra la veta: ya no existe, sigo con otra.")
                self._caso("sin_veta", donde="ausente_en_minimapa")
                return None, "sin_veta"
            roca = roca or self._buscar_con_mouse()
            if roca is None and self._girar(giros):             # un árbol o un mob la tapa: otro ángulo la destapa
                giros += 1
                continue
            if roca is None and self.veta_en_minimapa is not None:
                presente = self.veta_en_minimapa()
                if presente:                                    # el minimapa la ve: está, solo no la encuentro → sigo buscando
                    self.evento("verde_sin_roca", n=giros)
                    if self._girar(giros, self.max_giros + self.giros_rescate):
                        giros += 1
                        continue
                elif presente is False:                         # el minimapa tampoco la ve: ya no está
                    self.evento("veta_ausente", n=giros)
                    self.avisar("La roca no está y el minimapa tampoco muestra la veta: ya no existe.")
            if roca is None:
                self.avisar("No veo una roca de veta junto al personaje: no mino.")
                self._caso("sin_veta")
                return None, "sin_veta"
            if self._alguien_cerca(self.capturar()):
                esperas_mob += 1
                if esperas_mob > self.max_esperas_mob:
                    self.avisar("Hay un mob o alguien cerca y no se va: no mino.")
                    self._caso("mob_no_se_va", donde="apuntar")
                    return None, "mob"
                self.stats["esperas_mob"] += 1
                self.evento("mob_cerca", donde="apuntar", n=esperas_mob)
                self.avisar("Hay un mob o alguien cerca: espero para minar.")
                self.dormir(self.espera_mob)
                continue
            roca = self._acercar(roca)
            posada, motivo = self._posar(roca)
            if posada is None and motivo == "no_es_veta" and self._sin_cartel and self._girar(giros):
                giros += 1
                continue
            return posada, motivo

    def _acercar(self, roca: Tuple[int, int]) -> Tuple[int, int]:
        """Servo visual: el minimapa lleva hasta la parada y la imagen hace el último tramo. Con pulsos cortos avanza (W)
        si la roca está adelante o gira (E/Q) si está de costado, mirando la roca después de cada pulso. Si un giro
        la aleja, invierte el sentido; si se pierde de vista, corta. Apagado por defecto (`servo_pulsos` = 0)."""
        if self.pulso is None or self.servo_pulsos <= 0:
            return roca
        signo, previa = 1, math.hypot(roca[0] - self.centro[0], roca[1] - self.centro[1])
        for i in range(self.servo_pulsos):
            dx, dy = roca[0] - self.centro[0], roca[1] - self.centro[1]
            dist = math.hypot(dx, dy)
            if dist <= self.servo_px_ok or self.abortar():
                break
            giro = abs(dx) > 0.6 * abs(dy) and abs(dx) > self.servo_px_ok
            tecla = ("e" if dx * signo > 0 else "q") if giro else "w"
            self.pulso(tecla, self.servo_giro_seg if giro else self.servo_pulso_seg)
            self.dormir(0.4)
            nueva = buscar_roca_cerca(self.capturar(), roca, 140)
            self.evento("servo_pulso", tecla=tecla, n=i + 1, error_px=round(dist))
            if nueva is None:
                break                                               # se perdió de vista: se deja como estaba
            nueva_dist = math.hypot(nueva[0] - self.centro[0], nueva[1] - self.centro[1])
            if giro and nueva_dist > previa + 5:
                signo = -signo                                      # el giro la alejó: era para el otro lado
            roca, previa = nueva, nueva_dist
        return roca

    def _roca_por_cartel(self) -> Optional[Tuple[int, int]]:
        """Con los nombres encendidos, el cartel «Veta de …» está sobre la roca: una sola captura, sin mover el mouse."""
        et = buscar_veta(self.capturar(), self.centro)
        if et is None:
            return None
        punto = (int(et.centro[0]), int(et.centro[1]) + 14)
        self.evento("roca_por_cartel", punto=punto)
        return punto

    def _roca_cerca_de_lo_previsto(self) -> Optional[Tuple[int, int]]:
        """La búsqueda permisiva de la roca alrededor de donde la posición dice que debería estar (el minimapa tiene ±1 u,
        o sea ~45 px). El cartel con el mouse la confirma después, en `_posar`."""
        if self.donde is None:
            return None
        previsto = self.donde()
        if previsto is None:
            return None
        roca = buscar_roca_cerca(self.capturar(), previsto, self.radio_roca_cerca)
        if roca is not None:
            self.evento("roca_cerca_prevista", punto=roca, previsto=previsto)
        return roca

    def _posar(self, roca: Tuple[int, int]) -> Tuple[Optional[Tuple[int, int]], str]:
        previo = self.capturar()                                # la roca sin el cartel encima: para el catálogo de imágenes
        self.mover(*roca)                                       # mouse encima: aparece el nombre
        self._mouse = roca
        self.dormir(0.6)
        marco = self.capturar()
        nombre = leer_nombre(marco, roca)
        if nombre is None and self._tapada_por_gente(marco, roca):
            return roca, ""                                     # minar() ve la gente y busca dónde pararse (_entrar_al_hueco)
        self._sin_cartel = nombre is None
        if nombre is None and self.catalogo is not None:
            # El cartel no se lee (un mob o un jugador encima, nombres apagados): ¿la roca es una veta por la imagen?
            etiqueta, sim = self.catalogo.reconocer(previo, roca, solo=self.nombre_esperado)
            self.evento("imagen_roca", etiqueta=etiqueta, sim=round(sim, 2))
            if etiqueta is not None:
                self.avisar(f"El cartel no se lee, pero por la imagen la roca en {roca} es {etiqueta} ({sim:.2f}): mino.")
                self._sin_cartel = False
                return roca, ""
        if nombre is None and self.juez is not None:
            # Ni el cartel ni el muestrario: le pregunto a la IA de la 3060 si la roca es una veta (1-3 s; None = no está).
            es = self.juez(previo, roca)
            self.evento("juez_roca", es=es)
            if es:
                self.avisar(f"El cartel no se lee, pero la IA ve una veta en {roca}: mino.")
                self._sin_cartel = False
                return roca, ""
        if nombre is None:
            self.avisar(f"Pongo el mouse sobre la roca en {roca} y el cartel no es el de una veta: no mino.")
            self._caso("sin_cartel", roca=roca)
            return None, "no_es_veta"
        if self.nombre_esperado and nombre != "Veta de ?" and nombre != self.nombre_esperado:
            self.avisar(f"El cartel dice «{nombre}» y buscaba «{self.nombre_esperado}»: no mino.")
            self._caso("otra_veta", cartel=nombre, roca=roca)
            return None, "no_es_veta"
        if nombre != self.ultimo_nombre:
            self.avisar(f"Veta confirmada por el nombre: {nombre}.")
            self.ultimo_nombre = nombre
        if self.catalogo is not None and nombre and "?" not in nombre:
            try:
                self.catalogo.guardar(nombre, previo, roca)       # cada confirmación suma una imagen de esa veta
            except Exception:
                pass
        return roca, ""

    def _tapada_por_gente(self, frame: np.ndarray, roca: Tuple[int, int]) -> bool:
        """Con varios jugadores encima de la roca sus nombres tapan el cartel y el mouse se posa sobre ellos: el cartel no
        se lee aunque la veta esté. Si la rodean `GENTE_TAPA` o más y el minimapa la sigue viendo (o se ve el cartel
        verde cerca), es la veta: no se descarta, se busca dónde pararse."""
        if self.max_gente_roca <= 0:
            return False
        gente = self._gente_alrededor(frame, roca)
        if gente < min(self.max_gente_roca, GENTE_TAPA):
            return False
        presente = self.veta_en_minimapa() if self.veta_en_minimapa is not None else None
        if not presente and not self._veta_a_la_vista(frame, roca):
            return False
        self.avisar(f"El cartel no se lee: hay {gente} personajes encima de la roca {roca}, pero la veta está. Busco dónde pararme.")
        self.evento("tapada_por_gente", n=gente, roca=roca)
        self._caso("tapada_por_gente", gente=gente, roca=roca)
        return True

    def _refrescar(self) -> Tuple[Optional[Tuple[int, int]], str]:
        """(posición actual de la roca, "") o (None, motivo): 'agotada', 'mob' o 'abortado'.

        Lee la situación del cuadro (`situacion.leer`) y aplica la tabla de `situacion.decidir_refresco`: el mouse
        sigue sobre la veta; o hay un cartel de veta cerca del personaje (al hacer clic camina hasta la roca y la
        cámara lo sigue: ya no está donde se hizo clic); o hay una roca por forma. Una roca que no se ve NO es una
        veta agotada si hay un mob o un jugador cerca (se puede haber parado encima): se gira o se espera. Recién sin
        nadie cerca y con la veta ausente tres veces seguidas (2 s entre una y otra) se da por agotada."""
        from dataclasses import replace

        from core import situacion
        Accion = situacion.Accion
        ausencias, esperas_mob, giros = 0, 0, 0
        while ausencias < 3:
            if self.abortar():
                return None, "abortado"
            sit = situacion.leer(self.capturar(), self.centro, self._mouse)
            puede_girar = self.girar is not None and giros < self.max_giros
            accion, punto = situacion.decidir_refresco(sit, esperas_mob + 1, self.max_esperas_mob, puede_girar)
            if accion is Accion.POSAR:                         # una roca por forma: hay que ver su cartel con el mouse
                self.evento("roca_vista", punto=punto)
                nueva, _m = self._posar(punto)
                if nueva is not None:
                    return nueva, ""
                if self._sin_cartel and self._girar(giros):    # hay roca pero el cartel no es de veta: ¿un mob encima?
                    giros += 1
                    self.evento("giro_camara", motivo="roca_sin_cartel", n=giros)
                    continue
                accion, punto = situacion.decidir_refresco(replace(sit, roca=None), esperas_mob + 1, self.max_esperas_mob, puede_girar)
            if accion is Accion.SEGUIR:
                self._mouse = punto
                self.evento("veta_a_la_vista", punto=punto)
                return punto, ""
            if accion is Accion.AUSENTE:
                ausencias += 1
                self.evento("veta_ausente", n=ausencias)
                if ausencias < 3:
                    self.dormir(2.0)
                continue
            esperas_mob += 1                                   # RENDIRSE, GIRAR o ESPERAR: hay alguien cerca
            self.evento("mob_cerca", accion=accion.value, n=esperas_mob)
            if accion is Accion.RENDIRSE:
                self.avisar("Hay un mob o alguien sobre la veta y no se va: no la doy por agotada.")
                self._caso("mob_no_se_va", donde="refrescar")
                return None, "mob"
            if accion is Accion.GIRAR and self._girar(giros):  # puede estar encima: otro ángulo la destapa
                giros += 1
                self.evento("giro_camara", motivo="mob_cerca", n=giros)
                continue
            self.stats["esperas_mob"] += 1
            self.avisar("No veo la roca pero hay un mob o alguien cerca (puede estar encima): espero.")
            self.dormir(self.espera_mob)
        self.evento("agotada")
        self._caso("agotada")
        return None, "agotada"

    def _mapa_movimiento(self, n: int = 8, cada: float = 0.25) -> Optional[np.ndarray]:
        """Máscara (1 = ocupado) de lo que se movió en ~2 s con la cámara quieta: los que minan al lado no paran de
        moverse. El propio personaje (centro), el chat y el minimapa no cuentan."""
        if not self.huecos_por_camara:
            return None
        grises = []
        for i in range(n):
            f = self.capturar()
            if f is None or f.ndim != 3:
                return None
            grises.append(cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (5, 5), 0))
            if i < n - 1:
                self.dormir(cada)
        mov = np.zeros_like(grises[0])
        for a, b in zip(grises, grises[1:]):
            mov = np.maximum(mov, cv2.absdiff(a, b))
        m = (mov > UMBRAL_MOVIMIENTO).astype(np.uint8)
        m = cv2.dilate(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)), np.ones((15, 15), np.uint8))
        quietos = mascara_cuerpos(f)                      # los que están parados sin picar no se mueven: se ven por la forma
        if quietos is not None and quietos.shape == m.shape:
            m = np.maximum(m, quietos)
        for x, y in cuerpos_por_imagen(f):                # y los del muestrario (mobs rosados: no son oscuros)
            cv2.circle(m, (int(x), int(y)), 22, 1, -1)
        alto, ancho = m.shape[:2]
        cv2.circle(m, (int(self.centro[0]), int(self.centro[1])), 35, 0, -1)
        if alto >= 560 and ancho >= 780:
            m[500:, :] = 0
            m[:170, 655:] = 0
        return m

    @staticmethod
    def _libre_en(mapa: Optional[np.ndarray], x: int, y: int, r: int = 8) -> bool:
        return mapa is None or not mapa[max(0, y - r):y + r, max(0, x - r):x + r].any()

    def _ocupacion(self, mapa: Optional[np.ndarray], roca: Tuple[int, int]) -> float:
        """Fracción del anillo de picado alrededor de la roca donde hay alguien moviéndose."""
        if mapa is None:
            return 0.0
        puntos = [(int(roca[0] + r * math.cos(k * math.pi / 12)), int(roca[1] + r * math.sin(k * math.pi / 12)))
                  for r in (45, 60) for k in range(24)]
        puntos = [p for p in puntos if 0 <= p[0] < mapa.shape[1] and 0 <= p[1] < mapa.shape[0]]
        return sum(1 for x, y in puntos if not self._libre_en(mapa, x, y)) / max(1, len(puntos))

    def _gente_alrededor(self, frame: np.ndarray, roca: Tuple[int, int]) -> int:
        """Cuántos personajes (jugadores o mobs) hay pegados a la roca: si la rodean no hay lugar para entrar a picar."""
        return sum(1 for cx, cy in cuerpos_en_pantalla(frame) if math.hypot(cx - roca[0], cy - roca[1]) <= self.radio_gente_roca)

    def _hueco_libre(self, frame: np.ndarray, roca: Tuple[int, int], mapa: Optional[np.ndarray] = None) -> Optional[Tuple[int, int]]:
        """Punto de pantalla vacío junto a la roca (a distancia de picado), el más cercano a mí; None si no hay.
        `mapa` (de `_mapa_movimiento`) marca además a los que se mueven aunque no tengan nombre a la vista."""
        cuerpos = cuerpos_en_pantalla(frame)
        alto, ancho = frame.shape[:2]
        mejor, mejor_d = None, 1e9
        for radio in (45, 65):
            for k in range(16):
                ang = k * math.pi / 8
                x, y = int(roca[0] + radio * math.cos(ang)), int(roca[1] + radio * math.sin(ang))
                if not (30 <= x <= ancho - 30 and 60 <= y <= alto - 120):      # fuera de pantalla o sobre el HUD
                    continue
                if any(math.hypot(x - cx, y - cy) < self.libre_px for cx, cy in cuerpos) or not self._libre_en(mapa, x, y):
                    continue
                d = math.hypot(x - self.centro[0], y - self.centro[1])
                if d < mejor_d:
                    mejor, mejor_d = (x, y), d
            if mejor:
                break
        return mejor

    def _entrar_al_hueco(self, roca: Tuple[int, int]) -> Tuple[Optional[Tuple[int, int]], str]:
        """La roca está rodeada: camina a un espacio vacío pegado a ella y la vuelve a ubicar. No abandona la veta:
        si todavía no hay hueco, espera y mira de nuevo."""
        previo: Optional[Tuple[int, int]] = None
        for intento in range(self.max_huecos):
            if self.abortar():
                return None, "abortado"
            hueco = self._hueco_libre(self.capturar(), roca, self._mapa_movimiento())
            if hueco is not None and previo is not None and abs(hueco[0] - previo[0]) + abs(hueco[1] - previo[1]) <= 30:
                self.avisar("El hueco que elijo es donde ya estoy: mino desde acá.")
                return roca, "ok"                        # lo que se mueve al lado es el propio personaje (o su mascota)
            if hueco is None:
                self.avisar("Sin espacio libre junto a la roca: espero a que se abra uno.")
                self.evento("hueco", ok=False, n=intento + 1)
                self.dormir(self.espera_hueco)
                continue
            self.avisar(f"Me meto en el hueco {hueco} junto a la roca {roca}.")
            self.evento("hueco", ok=True, punto=hueco, n=intento + 1)
            self.clic(*hueco)
            self.dormir(self.paso_hueco)
            previo = hueco
            nueva, motivo = self._apuntar()
            if nueva is None:
                return None, motivo
            roca = nueva
            mapa = self._mapa_movimiento()
            if self._ocupacion(mapa, roca) < self.ocupada_roca and self._gente_alrededor(self.capturar(), roca) < self.max_gente_roca:
                return roca, "ok"
            if self._hueco_libre(self.capturar(), roca, mapa) is None:
                return roca, "ok"                        # no hay otro lugar mejor: se mina desde acá
        return roca, "ok"

    def _revisar_de_cerca(self) -> None:
        """Acerca la cámara (R 0,6 s ≈ 2×), anota cuánta gente hay alrededor y deja las capturas en el diario; después
        vuelve a la vista de siempre (F y G tienen tope: siempre queda igual). Por ahora solo observa."""
        self.avisar("Reviso el lugar de cerca: acerco la cámara.")
        try:
            self.camara("r", 0.6)
            self.dormir(0.9)
            frame = self.capturar()
            v = vista.detectar(frame)
            cerca = sum(1 for e in (*v.mobs, *v.desconocidos) if e.distancia(self.centro) <= 160)
            self._caso("zoom_cerca", gente_160px=cerca)
            self.evento("zoom", gente=cerca)
            self.avisar(f"De cerca hay {cerca} personajes alrededor.")
        finally:
            self.camara("f", 3.0)
            self.camara("g", 2.0)
            self.dormir(self.asentar)

    def _animacion(self, a: np.ndarray, b: np.ndarray, radio: int = 45) -> float:
        """Cuánto cambió la imagen alrededor del personaje entre dos cuadros (fracción de píxeles, 0..1): picar mueve el
        cuerpo y el pico; parado, casi nada. Por ahora solo se mide y se anota (eventos.csv, «anim») para fijar un umbral."""
        cx, cy = self.centro
        y0, x0 = max(0, cy - radio), max(0, cx - radio)
        ra, rb = a[y0:cy + radio, x0:cx + radio], b[y0:cy + radio, x0:cx + radio]
        if ra.shape != rb.shape or ra.size == 0:
            return 0.0
        return float((np.abs(ra.astype(int) - rb.astype(int)).max(axis=2) > 40).mean())

    def _esperar_resultado(self, marca: Optional[int], marca_f: Optional[int], anterior: np.ndarray,
                           tope: Optional[float] = None) -> str:
        """Espera, sin tocar nada, uno de los dos mensajes: 'exito', 'fallo', 'timeout' o 'abortado'.

        Minar lleva su tiempo y un clic de más lo corta. «Satisfactoria» y «falló» son los dos resultados del azar
        (si da o no el mineral). Si el texto de falla no se conoce, cualquier texto nuevo que no sea el de éxito
        cuenta como resultado (y se guarda para aprenderlo)."""
        tope = self.espera if tope is None else min(tope, self.espera)
        transcurrido = 0.0
        while transcurrido < tope:
            if self.abortar():
                return "abortado"
            self.dormir(self.paso_espera)
            transcurrido += self.paso_espera
            frame = self.capturar()
            if chat.nuevo(frame, "satisfactoria", marca):
                self.avisar(f"«La minería ha resultado satisfactoria.» ({transcurrido:g} s)")
                return "exito"
            if chat.nuevo(frame, "nada", getattr(self, "_marca_nada", None)):
                self.avisar(f"«Nada para extraer aquí.» ({transcurrido:g} s): el clic no cayó en una veta.")
                return "nada"
            crecio = chat.crecio(anterior, frame)
            # con el chat lleno la línea nueva cae en la misma fila que la anterior: «falló» a la vista y texto que crece = falló
            conocido = chat.nuevo(frame, self.nombre_fallo, marca_f) or (crecio and bool(chat.buscar(frame, self.nombre_fallo)))
            if conocido:
                self.avisar(f"La minería no dio mineral ({transcurrido:g} s).")
                return "fallo"
            if crecio:
                # Otra línea en el chat («X está online», el grupo, un evento): no es el resultado. Se guarda para
                # revisarla y se sigue esperando (antes contaba como falla y cortaba el minado).
                ruta = self.guardar_desconocido(chat.recorte(frame)) if self.guardar_desconocido else ""
                self.avisar(f"Texto nuevo en el chat que no es de minería ({transcurrido:g} s){f': guardado en {ruta}' if ruta else ''}; sigo esperando.")
                self.evento("chat_ajeno", t=transcurrido)
            if transcurrido <= 40:
                self.evento("anim", t=transcurrido, mov=round(self._animacion(anterior, frame), 4))
            anterior = frame
        self.avisar(f"{tope:g} s sin mensaje en el chat: sigo con otro clic.")
        self.stats["timeouts"] += 1
        self._caso("timeout_chat", espera=self.espera)
        return "timeout"

    def minar(self) -> str:
        """Mina la veta hasta que se agota: clic -> espera el mensaje -> clic de nuevo.

        Con «satisfactoria», además del clic aprieta Z (hasta `z_max` veces) hasta «Recibido Mineral …».
        Devuelve 'minada' (se agotó la veta), 'sin_veta', 'no_es_veta', 'mob', 'abortado' o 'tope' (se llegó a
        `reintentos` clics)."""
        self.stats = self._stats_nuevas()
        if self.preparar is not None:
            self.preparar()
        if self.zoom_revision and self.camara is not None:
            self._revisar_de_cerca()
        roca, motivo = self._apuntar()
        if roca is None:
            return motivo
        if self.al_confirmar is not None:
            try:
                self.al_confirmar()
            except Exception:
                pass
        clics, resultado, recogidos, sin_confirmar, confirmado, reubicado, nadas = 0, None, 0, 0, False, 0, 0
        insistencias = 0
        gente = self._gente_alrededor(self.capturar(), roca)
        ocupada = self._ocupacion(self._mapa_movimiento(), roca)
        self.evento("gente_alrededor", n=gente, ocupada=round(ocupada, 2))
        if (self.max_gente_roca > 0 and gente >= self.max_gente_roca) or (self.huecos_por_camara and ocupada >= self.ocupada_roca):
            self.avisar(f"Hay {ocupada:.0%} del contorno de la roca ocupado (gente quieta o picando): busco un hueco para entrar.")
            self._caso("roca_rodeada", gente=gente)
            roca, motivo = self._entrar_al_hueco(roca)
            if roca is None:
                return motivo
        inicio = time.monotonic()
        while clics < self.reintentos:
            if self.abortar():
                return "abortado"
            if self.max_duracion > 0 and time.monotonic() - inicio > self.max_duracion:
                self.avisar(f"Llevo más de {self.max_duracion:g} s en esta veta: sigo con otra.")
                self._caso("tope_tiempo", clics=clics)
                return "tope"
            if resultado is not None:
                nueva, motivo = self._refrescar()
                if nueva is None:
                    if motivo == "mob":
                        return "mob"
                    if motivo == "abortado":
                        return "abortado"
                    if (insistencias < self.insistir and self.veta_en_minimapa is not None
                            and self.veta_en_minimapa() is True):
                        # El cartel no se leyó (otro personaje encima, la cámara girada), pero el minimapa la sigue
                        # mostrando: no está agotada. Dejaba una Lágrima tras 2 clics sin mineral (3060, 11/12).
                        insistencias += 1
                        self.avisar(f"No leo el cartel, pero la veta sigue en el minimapa: sigo picando donde estaba "
                                    f"({insistencias}/{self.insistir}).")
                        self.evento("insisto", n=insistencias)
                        nueva = roca
                    else:
                        if resultado == "exito":
                            self.recoger()
                        self.avisar(f"La veta ya no está: se agotó tras {clics} clics, {recogidos + (resultado == 'exito')} con mineral.")
                        return "minada"
                roca = nueva
            frame = self.capturar()
            x_cartel = aviso_sale.buscar(frame)
            if x_cartel:                                        # un cartel de evento tapa la pantalla y se come el clic
                self.avisar(f"Hay un cartel del juego encima: lo cierro en {x_cartel}.")
                self.evento("cartel", punto=x_cartel)
                self.clic(*x_cartel)
                self.dormir(0.6)
                frame = self.capturar()
            marca, marca_f = chat.marcar(frame, "satisfactoria"), chat.marcar(frame, self.nombre_fallo)
            marca_n = chat.marcar(frame, "nada")
            self._marca_nada = marca_n
            clics += 1
            self.stats["clics"] = clics
            self.avisar(f"Mino: clic en {roca}, clic {clics}.")
            self.evento("clic", punto=roca, n=clics)
            self.clic(*roca)
            self._mouse = roca
            if resultado == "exito":                            # con mineral: se vuelve a minar y se levanta lo que cayó
                recogidos += 1
                self.recoger()
            with (self.turno.libre() if self.turno is not None else contextlib.nullcontext()):   # esperar no usa mouse ni teclado
                resultado = self._esperar_resultado(marca, marca_f, self.capturar(), None if confirmado else self.espera_confirmar)
            self.evento("resultado", valor=resultado, n=clics)
            if resultado == "abortado":
                return "abortado"
            if resultado == "nada":                             # clic en el aire: la veta ya no está ahí; no se repite
                nadas += 1
                self.stats["nada"] = nadas
                if nadas >= 2:
                    self.avisar("Dos veces «Nada para extraer»: la veta ya no está, sigo con otra.")
                    self._caso("nada_para_extraer", clics=clics)
                    return "sin_veta"
                nueva, motivo = self._refrescar()
                if nueva is None:
                    return "minada" if motivo == "agotada" else motivo
                roca, resultado = nueva, None
                continue
            nadas = 0
            if resultado in ("exito", "fallo"):
                confirmado = True
            elif not confirmado:
                sin_confirmar += 1
                if sin_confirmar >= self.max_sin_confirmar and reubicado < self.max_reubicar:
                    reubicado += 1
                    sin_confirmar = 0
                    self.avisar("No confirmo que esté minando: me reubico en otro hueco junto a la roca.")
                    nueva, motivo = self._entrar_al_hueco(roca)
                    if nueva is None:
                        return motivo
                    roca, resultado = nueva, None
                elif sin_confirmar >= self.max_sin_confirmar:
                    self.avisar(f"No confirmo que esté minando tras {sin_confirmar} clics: algo me bloquea (gente encima, obstáculo).")
                    self._caso("bloqueada", clics=clics)
                    return "bloqueada"
            if resultado == "exito":
                self.stats["con_mineral"] += 1
            elif resultado == "fallo":
                self.stats["fallos"] += 1
        self.avisar(f"Llegué al tope de {self.reintentos} clics.")
        self._caso("tope", clics=clics)
        return "tope"
