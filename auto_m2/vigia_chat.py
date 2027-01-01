"""Lee el chat del juego con OCR (RapidOCR) y avisa cuando alguien habla de bots.

El 15/12 a las 01:16 un jugador escribió «pinches bots» mientras el bot picaba una Lágrima: es la señal más clara de que alguien
puede reportar. No depende de los nombres de los jugadores (están apagados): mira solo el texto. Cada línea de jugador (las que
tienen «:») queda además en vetas/chat_jugadores.csv para revisar después.

RapidOCR se instala aparte (requirements-ocr.txt, con --no-deps: trae su propio OpenCV y chocaría con el del bot). Si no está, el
vigía no arranca y el bot sigue igual.
"""
import csv
import logging
import os
import re
import threading
import time
import unicodedata
from typing import Callable, Dict, List, Optional, Tuple

from core.config import BASE_DIR

log = logging.getLogger("vigia_chat")

ZONA = (100, 440, 620, 568)                 # x0, y0, x1, y1 en el cuadro 800x600: las últimas líneas del chat, arriba de la barra
PALABRAS = re.compile(r"\b(bots?|bote\w*|botting|macros?|hack\w*|cheat\w*|gm|reporta?\w*|ban(ea\w*|eo|ned)?)\b", re.IGNORECASE)
MIN_CONFIANZA = 0.8
RECUERDA_S = 600.0                          # una línea que sigue en pantalla no avisa dos veces
REGISTRO = os.path.join(BASE_DIR, "vetas", "chat_jugadores.csv")


def normalizar(t: str) -> str:
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


# El anuncio del servidor que busca GMs («As aplicações GM e Moderator estão abertas», 15/12 09:00) nombra al GM sin hablar de bots
RECLUTAMIENTO = re.compile(r"aplica|candidat|recrut|reclut|inscri|postula|abert|abiert", re.IGNORECASE)
FUERTES = re.compile(r"\b(bots?|bote\w*|botting|macros?|hack\w*|cheat\w*|ban(ea\w*|eo|ned)?)\b", re.IGNORECASE)

# El cartel «Fragm. de piedra dragón» de un objeto del piso, leído cortado, empezaba en «gm.» y daba la alarma (31/12, 02:37)
FRAGMENTO = re.compile(r"^\W*(f?r?a)?gm\W+(de\s+)?piedra", re.IGNORECASE)

# Anuncio automático del servidor: «¡comprar Yang a bots arruina la economía del servidor y tu cuenta será suspendida!» (31/12, 04:00)
# y su versión en portugués, partida en renglones: «comprar yang a bots arruína a economia do servidor / e irá resultar num ban na tua conta!»
ANUNCIO = re.compile(r"^\W*[il1]?\s*comprar yang a bots|^\W*e?\s*ira resultar num ban na tua conta", re.IGNORECASE)


def habla_de_bots(linea: str) -> bool:
    t = FRAGMENTO.sub("", normalizar(linea))
    if not PALABRAS.search(t) or ANUNCIO.search(t):
        return False
    return not RECLUTAMIENTO.search(t) or bool(FUERTES.search(t))


def motor_ocr():
    """El lector de RapidOCR, o None si no está instalado."""
    try:
        from rapidocr import RapidOCR
    except ImportError:
        return None
    logging.getLogger("RapidOCR").setLevel(logging.WARNING)
    return RapidOCR(params={"Global.use_cls": False, "Global.log_level": "warning"})


class VigiaChat:
    def __init__(self, capturar: Callable[[], object], avisar: Callable[[str, object], None], ocr=None,
                 activo: Callable[[], bool] = lambda: True, periodo: float = 3.0, reloj: Callable[[], float] = time.time,
                 registro: Optional[str] = REGISTRO, iconos: Optional[Callable[[object], List[str]]] = None,
                 avisar_icono: Optional[Callable[[str, object], None]] = None) -> None:
        """`iconos(frame)` = los íconos de aviso visibles (core/iconos.py); `avisar_icono` se llama cuando uno aparece."""
        from core.iconos import Aparicion
        self.capturar, self.avisar, self.ocr, self.activo = capturar, avisar, ocr, activo
        self.iconos, self.avisar_icono, self._aparicion = iconos, avisar_icono, Aparicion()
        self.periodo, self.reloj, self.registro = periodo, reloj, registro
        self._vistas: Dict[str, float] = {}
        self._fin = threading.Event()
        self._hilo: Optional[threading.Thread] = None

    def leer(self, frame) -> List[Tuple[str, float]]:
        x0, y0, x1, y1 = ZONA
        r = self.ocr(frame[y0:y1, x0:x1])
        return [(t, float(s)) for t, s in zip(r.txts or (), r.scores or ()) if s >= MIN_CONFIANZA and len(t.strip()) >= 4]

    def revisar(self, frame) -> List[str]:
        """Las líneas nuevas que hablan de bots (y anota las de jugadores)."""
        ahora = self.reloj()
        self._vistas = {k: t for k, t in self._vistas.items() if ahora - t < RECUERDA_S}
        alertas = []
        for texto, _s in self.leer(frame):
            clave = normalizar(texto)
            if clave in self._vistas:
                continue
            self._vistas[clave] = ahora
            if ":" in texto:
                self._anotar(texto)
            elif "copos" in clave:                           # el baúl de los muñecos de nieve: que quede en el registro si se juntó
                log.info("Chat: %s", texto)
            if habla_de_bots(texto):
                alertas.append(texto)
        return alertas

    def _anotar(self, texto: str) -> None:
        if not self.registro:
            return
        try:
            nuevo = not os.path.exists(self.registro)
            with open(self.registro, "a", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                if nuevo:
                    w.writerow(["hora", "texto"])
                w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), texto])
        except OSError:
            pass

    def _bucle(self) -> None:
        while not self._fin.wait(self.periodo):
            if not self.activo():
                continue
            try:
                f = self.capturar()
                if f is None:
                    continue
                if self.ocr is not None:
                    for linea in self.revisar(f):
                        self.avisar(linea, f)
                if self.iconos and self.avisar_icono:
                    for nombre in self._aparicion.nuevos(self.iconos(f)):
                        self.avisar_icono(nombre, f)
            except Exception:                                # el OCR no puede tirar abajo al bot
                log.exception("Falló la lectura del chat")
                self._fin.wait(30)

    def iniciar(self) -> None:
        self._hilo = threading.Thread(target=self._bucle, name="vigia_chat", daemon=True)
        self._hilo.start()

    def cerrar(self) -> None:
        self._fin.set()
