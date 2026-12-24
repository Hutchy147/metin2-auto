"""Abrir una cuenta del juego desde el Gameforge Client (Mateo, 23/12, video del launcher):

    Library → Metin2 → el botón chico con la personita y el nombre de la cuenta elegida (a la izquierda de «Settings», que no se
    toca) → la lista de cuentas (4 por página, «1 / 2»), cada una con su botón de jugar
    a la izquierda del nombre y «Running» a la derecha si ya está abierta.

El launcher es un navegador por dentro y Windows no deja leer sus botones: se lee la imagen con el OCR de Windows (core/ocr.py) y se
hace clic donde está el texto. Todo lo de afuera (captura, OCR, clic, reloj) se pasa al crear el Lanzador, así los tests lo reemplazan.
"""
import logging
import re
import time
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from core import ocr

log = logging.getLogger("launcher")

TITULO = "Gameforge Client"
PROTOCOLO = "gfclient:///"
JUGAR_DX = -79                 # el botón de jugar de cada fila, a la izquierda del nombre (la ruedita, más cerca, no se toca)
PAGINA_DX = {"anterior": 417, "siguiente": 472}      # las flechas, desde el «1 / 2»
PLANTILLA_CERRAR = Path(__file__).resolve().parent.parent / "core_templates" / "launcher" / "cerrar_publicidad.png"
UMBRAL_CERRAR = 0.85           # la X de la publicidad da 0,97-1,00; lo más parecido del resto del launcher, 0,69
CIERRES_MAX = 4                # si con estos clics seguidos en la X la publicidad sigue ahí, frena
LATERAL_X = 262                # a la izquierda de esto está la lista de juegos, no la página
PERSONITA_X = 318              # el dibujo del botón de la cuenta: siempre en el mismo lugar, diga el nombre que diga
ENGRANAJE_DX = 30              # lo que está a menos de esto de «Settings» es su engranaje, no el botón de la cuenta
MENU_Y = 55                    # «Home» y «Library» están en la barra de arriba, hasta esta altura
FILA_DY = 10                   # misma fila: el nombre y su «Running» están a esta distancia en y, como mucho


class Problema(Exception):
    """El launcher no mostró lo que se esperaba: el bot frena y avisa; no sigue tocando a ciegas."""


def cerrar_publicidad(im) -> Optional[Tuple[int, int]]:
    """Dónde está la X redonda de la publicidad que el launcher muestra encima de todo al abrirse (Mateo, 24/12), o None si no
    hay. Se busca la X y no el dibujo, que cambia con cada campaña."""
    import cv2
    x = cv2.imread(str(PLANTILLA_CERRAR))
    if x is None:
        raise Problema(f"falta la imagen {PLANTILLA_CERRAR.name}")
    if im.shape[0] < x.shape[0] or im.shape[1] < x.shape[1]:
        return None
    _, score, _, (px, py) = cv2.minMaxLoc(cv2.matchTemplate(im, x, cv2.TM_CCOEFF_NORMED))
    return (px + x.shape[1] // 2, py + x.shape[0] // 2) if score >= UMBRAL_CERRAR else None


class Lanzador:
    def __init__(self, capturar: Callable, clic: Callable[[int, int], None], leer: Callable = ocr.leer,
                 dormir: Callable[[float], None] = time.sleep, reloj: Callable[[], float] = time.monotonic,
                 aviso: Callable[[str], None] = lambda t: None, espera: float = 40.0,
                 publicidad: Callable = cerrar_publicidad) -> None:
        """`capturar()`: la imagen de la ventana del launcher (o None si no está); `clic(x, y)`: en coordenadas de esa imagen."""
        self.capturar, self.clic, self.leer, self.dormir, self.reloj, self.aviso = capturar, clic, leer, dormir, reloj, aviso
        self.publicidad = publicidad                       # (imagen) → dónde está la X de la publicidad, o None
        self.cerradas = 0                                  # publicidades cerradas hasta ahora
        self.espera = espera                               # el launcher a veces tarda en cargar Library

    # -- ver -----------------------------------------------------------------

    def ver(self) -> List[ocr.Linea]:
        """Lo que se lee en el launcher. Si hay una publicidad encima la cierra primero: puede aparecer en cualquier paso."""
        for intento in range(CIERRES_MAX + 1):
            im = self.capturar()
            if im is None:
                raise Problema("no veo la ventana del launcher (¿minimizada o tapada?)")
            x = self.publicidad(im)
            if not x:
                return self.leer(im)
            if intento < CIERRES_MAX:
                self.aviso("Launcher: cierro la publicidad")
                self.clic(*x)
                self.cerradas += 1
                self.dormir(1.0)
        raise Problema("la publicidad del launcher no se cierra")

    def esperar(self, que: Callable[[List[ocr.Linea]], object], tope: Optional[float] = None):
        fin = self.reloj() + (self.espera if tope is None else tope)
        while True:
            ls = self.ver()
            r = que(ls)
            if r:
                return r, ls
            if self.reloj() >= fin:
                return None, ls
            self.dormir(1.5)

    def tocar(self, ls: List[ocr.Linea], donde: Callable[[List[ocr.Linea]], Optional[ocr.Linea]],
              que: Callable[[List[ocr.Linea]], object]):
        """Clic en `donde` y espera a que aparezca `que`. Si en el medio salió una publicidad, el clic pudo no llegar: lo repite."""
        self.clic(*donde(ls).centro)
        fin = self.reloj() + self.espera
        while True:
            cerradas = self.cerradas
            r, ls = self.esperar(que, tope=0)
            if r or self.reloj() >= fin:
                return r, ls
            if self.cerradas != cerradas:
                otra = donde(ls)
                if otra:
                    self.clic(*otra.centro)
            self.dormir(1.5)

    @staticmethod
    def en_cuentas(ls: List[ocr.Linea]) -> bool:
        """¿Está abierta la lista de cuentas?"""
        return bool(ocr.buscar(ls, "Game account name") and pagina(ls))

    # -- llegar a la lista -----------------------------------------------------

    def ir_a_cuentas(self) -> List[ocr.Linea]:
        ls = self.ver()
        if self.en_cuentas(ls):
            return ls
        if not boton_cuenta(ls):        # todavía no está en la página de Metin2
            # recién abierto, la ventana aparece antes que el menú: se espera (24/12, frenó a los segundos de abrirlo)
            lib, ls = self.esperar(boton_library)
            if not lib:
                raise Problema("no encuentro «Library» en el launcher")
            m, ls = self.tocar(ls, boton_library, boton_metin2)
            if not m:
                raise Problema("el launcher no mostró Metin2 en «Library» (a veces tarda: probá de nuevo)")
            s, ls = self.tocar(ls, boton_metin2, boton_cuenta)
            if not s:
                raise Problema("no aparece el botón de la cuenta en la página de Metin2")
        ok, ls = self.tocar(ls, boton_cuenta, self.en_cuentas)
        if not ok:
            raise Problema("toqué el botón de la cuenta y no se abrió la lista")
        return ls

    # -- la cuenta -----------------------------------------------------------

    def buscar_cuenta(self, nombre: str) -> Tuple[ocr.Linea, List[ocr.Linea]]:
        """La fila de esa cuenta, pasando de página si hace falta. Empieza volviendo a la primera."""
        ls = self.ir_a_cuentas()
        n, total = pagina(ls)
        for _ in range(n - 1):                             # a la página 1
            ls = self._pasar(ls, "anterior")
        vistas = set()
        for _ in range(total):
            fila = fila_de(ls, nombre)
            if fila:
                return fila, ls
            n, total = pagina(ls)
            vistas.add(n)
            if n >= total:
                break
            ls = self._pasar(ls, "siguiente")
        raise Problema(f"no encuentro la cuenta «{nombre}» en la lista del launcher (páginas vistas: {sorted(vistas)})")

    def _pasar(self, ls: List[ocr.Linea], hacia: str) -> List[ocr.Linea]:
        p = ocr.buscar(ls, "/")
        antes = pagina(ls)
        lab = next((l for l in ls if re.fullmatch(r"\s*\d+\s*/\s*\d+\s*", l.texto)), p)
        if lab is None or antes is None:
            raise Problema("no encuentro el número de página de la lista de cuentas")
        self.clic(lab.x + PAGINA_DX[hacia], lab.centro[1])
        ok, ls = self.esperar(lambda l: pagina(l) not in (None, antes), tope=8.0)
        if not ok:
            raise Problema(f"no pude pasar a la página {'anterior' if hacia == 'anterior' else 'siguiente'} de cuentas")
        return ls

    def abrir(self, nombre: str) -> str:
        """Aprieta «jugar» en la fila de esa cuenta. «ya_abierta» si ya decía Running; «lanzada» si después de apretar dice
        Running (o lo va a decir: a veces tarda, y la ventana del juego es lo que espera el bot de todos modos)."""
        fila, ls = self.buscar_cuenta(nombre)
        if corriendo(ls, fila):
            return "ya_abierta"
        self.aviso(f"Launcher: abro «{fila.texto}»")
        self.clic(fila.x + JUGAR_DX, fila.centro[1])
        ok, _ = self.esperar(lambda l: (lambda f: f and corriendo(l, f))(fila_de(l, nombre)), tope=20.0)
        if not ok:
            log.info("Launcher: «%s» todavía no dice Running; espero la ventana igual", nombre)
        return "lanzada"


def boton_library(ls: List[ocr.Linea]) -> Optional[ocr.Linea]:
    """«Library», en el menú de arriba, aunque el OCR la lea junto con «Home»."""
    return next((p for t in ("Library", "Libra") for p in ocr.buscar_palabra(ls, t) if p.y < MENU_Y), None)


def boton_metin2(ls: List[ocr.Linea]) -> Optional[ocr.Linea]:
    return ocr.buscar(ls, "Metin2", exacto=True)


def boton_settings(ls: List[ocr.Linea]) -> Optional[ocr.Linea]:
    """El botón «Settings» de la página de Metin2: no se toca, sirve para ubicar el de la cuenta. El OCR a veces lo junta con el de al lado («• hutchy Settings», 24/12): ahí se
    toma la palabra, pero solo si está en la fila de botones (con «Support», «Shop» o «Forum»), no en una noticia."""
    s = ocr.buscar(ls, "Settings", exacto=True)
    if s:
        return s
    fila = [p for t in ("Support", "Shop", "Forum") for p in ocr.buscar_palabra(ls, t)]
    return next((p for p in ocr.buscar_palabra(ls, "Settings") if any(abs(p.centro[1] - o.centro[1]) <= FILA_DY for o in fila)), None)


def boton_cuenta(ls: List[ocr.Linea]) -> Optional[ocr.Linea]:
    """El botón chico de la personita con el nombre de la cuenta elegida, el primero de la fila: abre la lista con todas (es el que
    toca Mateo en el video). El nombre cambia, así que se ubica por «Settings», que está a su derecha: lo que más a la izquierda
    se lea en esa fila, o la personita si no se leyó nada."""
    s = boton_settings(ls)
    if not s:
        return None
    fila = [p for l in ls for p in (l.palabras or (l,))
            if p.x >= LATERAL_X and p.x + p.w < s.x - ENGRANAJE_DX and abs(p.centro[1] - s.centro[1]) <= FILA_DY]
    return min(fila, key=lambda p: p.x) if fila else ocr.Linea("", PERSONITA_X - 4, s.y, 8, s.h)


def pagina(ls: List[ocr.Linea]) -> Optional[Tuple[int, int]]:
    """El «1 / 2» de la lista de cuentas."""
    for l in ls:
        m = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", l.texto)
        if m and 0 < int(m.group(1)) <= int(m.group(2)) < 50:
            return int(m.group(1)), int(m.group(2))
    return None


def fila_de(ls: List[ocr.Linea], nombre: str) -> Optional[ocr.Linea]:
    """La línea con el nombre exacto de la cuenta (tienda123 no es tienda12345678)."""
    return ocr.buscar(ls, nombre, exacto=True)


def corriendo(ls: List[ocr.Linea], fila: ocr.Linea) -> bool:
    return any(ocr.normal(l.texto) == ocr.normal("Running") and abs(l.centro[1] - fila.centro[1]) <= FILA_DY and l.x > fila.x
               for l in ls)
