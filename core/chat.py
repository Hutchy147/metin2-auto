"""Lee el chat del juego: qué líneas del sistema son NUEVAS y qué dice cada una (diseño, sección 7.2).

El texto del sistema sale todo del mismo rosa claro, BGR (200,200,255), sin antialias y siempre desde la misma columna.
El color solo sirve para separar el texto del fondo (y del chat de los jugadores, que es de otro color); la clase sale
de comparar la línea con las plantillas de texto de `core_templates/chat/`.

Nada se decide por texto viejo a la vista: `LectorChat` compara la lista de líneas de este cuadro con la del anterior y
devuelve solo las que entraron. No mira la altura de la línea, porque con el chat lleno la nueva cae en la misma fila,
y puede devolver más de una: al terminar un intento entran juntas el resultado y la de los puntos.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import cv2
import numpy as np

DIR = Path(__file__).resolve().parent.parent / "core_templates" / "chat"
COLOR = (200, 200, 255)          # BGR
TOL = 12
REGION = (108, 300, 560, 592)    # x0, y0, x1, y1 donde puede estar el chat (a 800×600)
INICIO = 2                       # columna de la región donde arranca el texto (x = 110 en pantalla)
MAX_DIF = 0.10                   # fracción de píxeles de la plantilla que pueden diferir
MIN_PIXELES = 25                 # menos que esto no es una línea: es una que se está apagando o una mancha
ALTOS = (5, 14)                  # alto en píxeles de una línea de texto (las líneas van cada 15)
MIN_VISIBLE = 60                 # píxeles de la plantilla a la vista para reconocer una línea tapada a medias
PERDIDA_TAPADA = 0.10            # una línea que estaba tapada y se destapa recupera al menos esta fracción
HISTORIA = 60                    # líneas que se recuerdan para no tomar por nuevo lo que reaparece al abrir el chat

PUNTOS, SATISFACTORIA, FALLO, RECIBIDO = "puntos", "satisfactoria", "fallo", "recibido"
NADA, FINALIZADA, NO_ES_TUYO, AJENA = "nada", "finalizada", "no_es_tuyo", "ajena"
CLASES = (PUNTOS, SATISFACTORIA, FALLO, RECIBIDO, NADA, FINALIZADA, NO_ES_TUYO)
OTRO_TEXTO = {"recibido_piedra": RECIBIDO}    # el diamante no es un «Mineral de …»: sale «Recibido Piedra Diamante»

_plantillas: Optional[Dict[str, np.ndarray]] = None


@dataclass
class Linea:
    clase: str
    y: int                       # fila de la pantalla donde empieza
    texto: np.ndarray            # máscara bool del texto, del ancho de la región
    recorte: np.ndarray          # la línea tal como se ve (BGR)


def plantillas() -> Dict[str, np.ndarray]:
    global _plantillas
    if _plantillas is None:
        _plantillas = {}
        for clase in (*CLASES, *OTRO_TEXTO):
            im = cv2.imdecode(np.fromfile(str(DIR / f"{clase}.png"), np.uint8), cv2.IMREAD_GRAYSCALE)
            _plantillas[clase] = im > 127
    return _plantillas


def _correr(m: np.ndarray, alto: int, dy: int) -> np.ndarray:
    """`m` puesta en un lienzo de `alto` filas, corrida `dy` hacia abajo."""
    out = np.zeros((alto, m.shape[1]), bool)
    y0, y1 = max(0, dy), min(alto, dy + m.shape[0])
    if y1 > y0:
        out[y0:y1] = m[y0 - dy:y1 - dy]
    return out


def clasificar(texto: np.ndarray) -> str:
    """Clase de una línea por su texto. Si algo le tapa el principio, se compara lo que queda a la vista."""
    xs = np.nonzero(texto.any(axis=0))[0]
    if not len(xs):
        return AJENA
    desde = max(0, int(xs[0]) - INICIO)
    tapada = desde > 2                                 # una línea entera arranca siempre en la misma columna
    mejor, menor = AJENA, MAX_DIF
    for clase, t in plantillas().items():
        ancho = t.shape[1]
        if tapada and desde >= ancho:
            continue
        ventana = texto[:, INICIO:INICIO + ancho]
        alto = max(ventana.shape[0], t.shape[0]) + 6
        a = _correr(ventana, alto, 3)
        if tapada:
            t = t.copy()
            t[:, :desde] = False
        total = int(t.sum())
        if tapada and total < MIN_VISIBLE:
            continue
        for dy in range(0, 7):
            dif = int((a != _correr(t, alto, dy)).sum()) / total
            if dif <= menor:
                mejor, menor = clase, dif
    return OTRO_TEXTO.get(mejor, mejor)


def leer_lineas(frame: Optional[np.ndarray]) -> List[Linea]:
    """Las líneas del sistema que se ven ahora, de arriba hacia abajo."""
    x0, y0, x1, y1 = REGION
    if frame is None or frame.ndim != 3 or frame.shape[0] < y1 or frame.shape[1] < x1:
        return []
    sub = frame[y0:y1, x0:x1]
    m = cv2.inRange(sub, np.array([max(0, c - TOL) for c in COLOR], np.uint8),
                    np.array([min(255, c + TOL) for c in COLOR], np.uint8)) > 0
    bloques: List[List[int]] = []
    for y in np.nonzero(m.any(axis=1))[0].tolist():
        if bloques and y - bloques[-1][1] <= 2:        # la tilde puede quedar a una fila de la letra
            bloques[-1][1] = y + 1
        else:
            bloques.append([y, y + 1])
    out = []
    for a, b in bloques:
        texto = m[a:b]
        if ALTOS[0] <= b - a <= ALTOS[1] and int(texto.sum()) >= MIN_PIXELES:
            out.append(Linea(clasificar(texto), y0 + a, texto.copy(), sub[max(0, a - 2):b + 2].copy()))
    return out


def _misma(vieja: Linea, nueva: Linea) -> bool:
    """¿Es la misma línea? Exacta, o la vieja que se está apagando o quedó tapada, o una tapada que se destapó.

    No se tolera una diferencia chica cualquiera: «(585/12.000)» y «(586/12.000)» difieren en pocos píxeles y son dos
    intentos distintos."""
    a, b = vieja.texto, nueva.texto
    alto = max(a.shape[0], b.shape[0]) + 6
    fija = _correr(a, alto, 3)
    na, nb = int(a.sum()), int(b.sum())
    for dy in range(0, 7):
        otra = _correr(b, alto, dy)
        comunes = int((fija & otra).sum())
        if comunes == nb:                              # todo lo que se ve ya estaba
            return True
        if comunes == na and na <= nb * (1 - PERDIDA_TAPADA):
            return True
    return False


def _termina_en(lineas: Sequence[Linea], cola: Sequence[Linea]) -> bool:
    """¿`lineas` termina con `cola`?"""
    return len(cola) <= len(lineas) and all(
        _misma(v, n) for v, n in zip(lineas[len(lineas) - len(cola):], cola))


class LectorChat:
    """Dice qué líneas entraron desde el cuadro anterior. `diario` (opcional) recibe el recorte de las ajenas.

    El primer cuadro es la referencia: lo que ya estaba escrito no cuenta como nuevo.

    Límite: dos líneas idénticas seguidas con el chat ya lleno de esa misma línea no se distinguen de ninguna nueva."""

    def __init__(self, diario=None) -> None:
        self.diario = diario
        self._antes: Optional[List[Linea]] = None
        self._historia: List[Linea] = []
        self._ajenas: List[Linea] = []
        self._guardadas = 0

    def leer(self, frame: Optional[np.ndarray]) -> List[Linea]:
        if frame is None:
            return []
        ahora = leer_lineas(frame)
        nuevas = [] if self._antes is None else self._nuevas(ahora)
        self._historia = (self._historia + (ahora if self._antes is None else nuevas))[-HISTORIA:]
        self._antes = ahora
        for linea in nuevas:
            if linea.clase == AJENA:
                self._guardar(linea)
        return nuevas

    def _nuevas(self, ahora: List[Linea]) -> List[Linea]:
        n, antes = len(ahora), self._antes or []
        if antes:
            for k in range(n):                         # las k de abajo son nuevas si el resto ya estaba
                if _termina_en(antes, ahora[:n - k]):
                    return ahora[n - k:]
            if _termina_en(ahora, antes):              # se abrió o se destapó el chat: aparecen viejas arriba
                return []
        for k in range(n):                             # lo mismo contra lo recordado, por si el chat se había vaciado
            vistas = ahora[:n - k]
            # una sola línea suelta puede ser una repetición de verdad, salvo la de puntos, que lleva el número
            if (len(vistas) > 1 or vistas[0].clase == PUNTOS) and _termina_en(self._historia, vistas):
                return ahora[n - k:]
        return ahora

    def _guardar(self, linea: Linea) -> None:
        """Una vez por texto, para aprenderlo después."""
        if self.diario is None or any(_misma(v, linea) for v in self._ajenas):
            return
        self._ajenas = (self._ajenas + [linea])[-HISTORIA:]
        self._guardadas += 1
        self.diario.caso(f"chat_ajena_{self._guardadas}", linea.recorte, y=linea.y)
