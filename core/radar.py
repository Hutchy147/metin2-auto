"""Radar de vetas: lee los puntos verdes del minimapa y lleva el registro.

El minimapa está centrado en el personaje y 1 px = 2 unidades del mapa (medido
con los carteles de 3 vetas del 05/12: escala 1,976, centro (731,4; 69,1)). Un punto verde es una veta; su nombre
solo aparece al pasar el mouse por encima, así que el radar guarda el recorte
del cartel de cada veta nueva para leerlo después.
"""
import csv
import math
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from core import cartel as cartel_mod

import cv2
import numpy as np

CENTRO = (731.4, 69.1)           # marcador del jugador en el minimapa (px de la ventana 800×600)
CURSOR_CASA = (731, 68)          # dónde se para el mouse para leer la posición (el cartel sale pegado al cursor)
UNIDADES_POR_PX = 2.0
RADIO_PX = 52                    # el círculo útil del minimapa
ROI = (676, 8, 114, 100)         # x, y, ancho, alto de donde se buscan los puntos
CROP_CARTEL = (400, 0, 400, 160)  # minimapa + cartel + «Iberia, CHn»; ancho a la izquierda: el cartel cuelga a la izquierda del cursor y se cortaba
MISMA_VETA = 14                  # unidades: dos lecturas más cerca que esto son la misma veta
ESPERA_ENTRE_HOVERS = 8.0         # s mínimos entre dos pasadas del mouse por el minimapa
MISMA_VETA_EXACTA = 24           # una veta ya leída del cartel: el cálculo desde el minimapa difiere unas unidades
DESVIOS_RELECTURA = [(0, 0), (3, 0), (-3, 0), (0, 3), (0, -3), (0, 0)]   # px del minimapa en cada intento de leer
MAX_INTENTOS_LECTURA = 6         # veces que se reintenta leer el nombre de una veta antes de dejarla
AUSENTE_TRAS = 3                 # escaneos seguidos sin verla para darla por desaparecida


def puntos_verdes(frame: np.ndarray) -> List[Tuple[float, float]]:
    """Centros (px de la ventana) de los puntos verdes compactos del minimapa.

    El cartel de nombre también es verde pero está hecho de trazos finos: la
    erosión los borra y solo quedan los cuadrados.
    """
    x0, y0, w, h = ROI
    roi = frame[y0:y0 + h, x0:x0 + w]
    b, g, r = (roi[:, :, k].astype(int) for k in range(3))
    m = ((g > 120) & (g - r > 50) & (g - b > 75) & (r < 140) & (b < 160)).astype(np.uint8)   # oscuro (G≈154) o brillante (G≈245)
    n, lab, st, cen = cv2.connectedComponentsWithStats(m)
    if n - 1 > 12:
        return []
    out = []

    def agregar(px, py):
        px, py = px + x0, py + y0
        if math.hypot(px - CENTRO[0], py - CENTRO[1]) <= RADIO_PX:
            out.append((float(px), float(py)))

    for i in range(1, n):
        ancho, alto, area = st[i][2], st[i][3], st[i][4]
        if area < 3:
            continue
        if ancho <= 5 and alto <= 5:                      # un punto suelto
            if area >= 0.55 * ancho * alto:
                agregar(*cen[i])
        elif ancho <= 12 and alto <= 12 and area >= 12:   # varios pegados (dos cuadrados en diagonal)
            solo = (lab == i).astype(np.uint8)
            _, _, st2, cen2 = cv2.connectedComponentsWithStats(cv2.erode(solo, np.ones((2, 2), np.uint8)))
            for j in range(1, len(st2)):
                if st2[j][2] <= 4 and st2[j][3] <= 4:
                    agregar(*cen2[j])
    return out


def a_mundo(jugador: Tuple[int, int], punto: Tuple[float, float]) -> Tuple[int, int]:
    """Coordenadas del mapa de un punto del minimapa, dado dónde está el jugador."""
    return (round(jugador[0] + (punto[0] - CENTRO[0]) * UNIDADES_POR_PX),
            round(jugador[1] + (punto[1] - CENTRO[1]) * UNIDADES_POR_PX))


@dataclass
class Veta:
    id: int
    x: int
    y: int
    visto: float
    primero: float
    ausente: int = 0
    nombre: str = ""
    visitada: bool = False   # el bot ya fue (o lo intentó) hasta ella
    exacta: bool = False     # x, y salen del cartel y no del cálculo desde el minimapa
    intentos: int = 0        # veces que se pasó el mouse para leer su nombre


# Cuánto vale cada veta para elegir a cuál ir primero (por parte del nombre, sin mayúsculas ni tildes). Se pisa con
# `radar.prioridad` en config.json. Decisión de Mateo (07/12/2026): de mejor a menor lágrima, ébano, diamante, oro blanco;
# el resto NO sirve y no se va a buscar (valor 0). Una veta sin nombre leído («(nombre nuevo)») vale 1: se va a mirar.
VALORES = {"lagrima de cielo": 4, "ebano": 3, "diamante": 2, "oro blanco": 1}
BONUS_POR_VALOR = 150.0   # unidades de mapa que «compensa» recorrer por cada punto de valor


def _plano(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn").lower()


def valor_de(nombre: str, valores: Optional[Dict[str, float]] = None) -> float:
    """Valor de una veta por su nombre; 0 = no sirve (no se va). Sin nombre leído, 1."""
    if not nombre or nombre.startswith("("):
        return 1.0
    plano = _plano(nombre)
    for clave, valor in (VALORES if valores is None else valores).items():
        if _plano(clave) in plano:
            return float(valor)
    return 0.0


def elegir_veta(pendientes: List["Veta"], pos: Tuple[float, float], valores: Optional[Dict[str, float]] = None,
                bonus: float = BONUS_POR_VALOR) -> Optional["Veta"]:
    """La veta a la que conviene ir: puntaje = valor × bonus − distancia. Las de valor 0 no se eligen (None si no queda
    ninguna). Con valores iguales es la más cercana."""
    utiles = [v for v in pendientes if valor_de(v.nombre, valores) > 0]
    if not utiles:
        return None

    def puntaje(v: "Veta") -> float:
        return valor_de(v.nombre, valores) * bonus - ((v.x - pos[0]) ** 2 + (v.y - pos[1]) ** 2) ** 0.5
    return max(utiles, key=puntaje)


class Registro:
    """Sigue las vetas entre escaneos y escribe `vetas.csv` (aparece / desaparece)."""

    COLUMNAS = ["hora", "evento", "id", "nombre", "x", "y", "jugador_x", "jugador_y", "canal", "minutos_visible", "recorte"]

    def __init__(self, ruta: Path, canal: str = "") -> None:
        self.ruta, self.canal = Path(ruta), canal
        self.vetas: List[Veta] = []
        self._ids = 0
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        if self.ruta.exists() and (self.ruta.read_text(encoding="utf-8").splitlines() or [""])[0].strip() != ",".join(self.COLUMNAS):
            self.ruta.replace(self.ruta.with_name(f"{self.ruta.stem}_anterior{self.ruta.suffix}"))   # formato viejo
        if not self.ruta.exists():
            with self.ruta.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(self.COLUMNAS)

    def _escribir(self, ahora, evento, v, jugador, minutos="", recorte=""):
        with self.ruta.open("a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ahora)), evento, v.id, v.nombre,
                                    v.x, v.y, jugador[0], jugador[1], self.canal, minutos, recorte])

    def identificada(self, v: Veta, nombre: str, x: int, y: int, jugador, ahora: float, recorte: str = "") -> None:
        """La veta se leyó del cartel: nombre y coordenada exacta."""
        v.nombre, v.x, v.y, v.exacta = nombre, x, y, True
        self._escribir(ahora, "identificada", v, jugador, recorte=recorte)

    def actualizar(self, jugador: Tuple[int, int], posiciones: List[Tuple[int, int]],
                   ahora: float) -> Tuple[List[Veta], List[Veta]]:
        """Devuelve (nuevas, desaparecidas) de este escaneo."""
        vistas = set()
        nuevas = []
        for (x, y) in posiciones:
            cerca = [v for v in self.vetas if math.hypot(v.x - x, v.y - y) <= (MISMA_VETA_EXACTA if v.exacta else MISMA_VETA)]
            if cerca:
                v = min(cerca, key=lambda v: math.hypot(v.x - x, v.y - y))
                v.visto, v.ausente = ahora, 0
                vistas.add(v.id)
            else:
                self._ids += 1
                v = Veta(self._ids, x, y, ahora, ahora)
                self.vetas.append(v)
                vistas.add(v.id)
                nuevas.append(v)
                self._escribir(ahora, "aparece", v, jugador)
        idas = []
        for v in list(self.vetas):
            if v.id in vistas:
                continue
            v.ausente += 1
            if v.ausente >= AUSENTE_TRAS:
                self.vetas.remove(v)
                idas.append(v)
                self._escribir(ahora, "desaparece", v, jugador, round((v.visto - v.primero) / 60, 1))
        return nuevas, idas


class Radar:
    """Un ciclo: lee posición, detecta vetas, registra, y (si se puede) identifica las nuevas."""

    def __init__(self, capturar: Callable[[], np.ndarray], registro: Registro,
                 leer_posicion: Callable, hover: Optional[Callable[[Tuple[float, float]], Optional[np.ndarray]]] = None,
                 carpeta_recortes: Optional[Path] = None, avisar: Callable[[str], None] = print) -> None:
        self.capturar, self.registro, self.leer_posicion = capturar, registro, leer_posicion
        self.hover, self.avisar = hover, avisar
        self.ultimo_jugador: Optional[Tuple[int, int]] = None   # última posición leída
        self.ultimo_hover = float("-inf")
        self.pendientes: List[Veta] = []     # vetas leídas del cartel a las que todavía no se fue
        self.carpeta = Path(carpeta_recortes) if carpeta_recortes else None

    def ciclo(self, ahora: Optional[float] = None) -> Dict:
        ahora = time.time() if ahora is None else ahora
        frame = self.capturar()
        leida = self.leer_posicion(frame)
        if leida is not None:
            self.ultimo_jugador = leida
        base = self.ultimo_jugador or (0, 0)   # sin posición, coordenadas relativas a (0, 0)
        puntos = puntos_verdes(frame)
        nuevas, idas = self.registro.actualizar(base, [a_mundo(base, p) for p in puntos], ahora)
        # Las que quedaron sin leer (otra apareció a menos de ESPERA_ENTRE_HOVERS, o el cartel no salió) se reintentan.
        sin_leer = [v for v in self.registro.vetas if not v.exacta and v not in nuevas and v.intentos < MAX_INTENTOS_LECTURA]
        for v in nuevas + sin_leer:
            if v in nuevas:
                dnde = f"en ({v.x}, {v.y})" if self.ultimo_jugador else f"en ({v.x}, {v.y}) relativo a vos (no leo tu posición)"
                self.avisar(f"VETA nueva #{v.id} {dnde}")
            if self.hover and puntos and ahora - self.ultimo_hover >= ESPERA_ENTRE_HOVERS:
                self.ultimo_hover = ahora
                v.intentos += 1
                px = min(puntos, key=lambda p: math.hypot(a_mundo(base, p)[0] - v.x, a_mundo(base, p)[1] - v.y))
                dx, dy = DESVIOS_RELECTURA[(v.intentos - 1) % len(DESVIOS_RELECTURA)]
                px = (px[0] + dx, px[1] + dy)      # en la relectura, un poco al costado: si una mascota está parada encima
                img = self.hover(px)               # de la veta, su cartel tapa el de la veta justo sobre el punto
                if img is None:
                    continue
                nombre_img = ""
                if self.carpeta is not None:
                    self.carpeta.mkdir(parents=True, exist_ok=True)
                    nombre_img = f"veta_{time.strftime('%Y%m%d_%H%M%S', time.localtime(ahora))}_{v.id}.png"
                    cv2.imwrite(str(self.carpeta / nombre_img), img)
                lectura = cartel_mod.leer_cartel(img, (px[0] - CROP_CARTEL[0], px[1] - CROP_CARTEL[1]))
                if lectura is None:
                    self.avisar(f"  cartel guardado ({nombre_img}) pero no pude leerlo")
                    if v.intentos >= MAX_INTENTOS_LECTURA:     # agotó los intentos: queda «sin nombre» y se va a ver (excepción)
                        self.registro.identificada(v, "(nombre nuevo)", v.x, v.y, base, ahora, nombre_img)
                        self.pendientes.append(v)
                    continue
                nombre = lectura["nombre"]
                if nombre is None and lectura["recorte"] is not None and self.carpeta is not None:
                    nuevos = self.carpeta / "nombres_nuevos"
                    nuevos.mkdir(parents=True, exist_ok=True)
                    cv2.imwrite(str(nuevos / nombre_img), lectura["recorte"].astype(np.uint8) * 255)
                if nombre is None and v.intentos < MAX_INTENTOS_LECTURA:
                    # Un cartel del juego («Evento … ha comenzado», el nombre del mapa) tapa medio nombre al entrar al canal:
                    # no se la da por leída; se vuelve a pasar el mouse en ESPERA_ENTRE_HOVERS s, cuando ya se fue.
                    self.avisar(f"  no reconozco el nombre ({nombre_img}): la vuelvo a leer en unos segundos ({v.intentos}/{MAX_INTENTOS_LECTURA})")
                    continue
                self.registro.identificada(v, nombre or "(nombre nuevo)", lectura["x"], lectura["y"], base, ahora, nombre_img)
                self.pendientes.append(v)
                self.avisar(f"  {nombre or 'NOMBRE NUEVO: mirá ' + nombre_img} en ({lectura['x']}, {lectura['y']})")
        for v in idas:
            if v in self.pendientes:
                self.pendientes.remove(v)
            self.avisar(f"VETA #{v.id} ({v.x}, {v.y}) desapareció tras {(v.visto - v.primero) / 60:.1f} min")
        return {"jugador": leida, "puntos": len(puntos), "nuevas": nuevas, "idas": idas}
