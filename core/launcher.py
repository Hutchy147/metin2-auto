"""Abrir una cuenta del juego desde el Gameforge Client (Mateo, 23/12, video del launcher):

    Library → Metin2 → «Settings» → «Game account»: la lista de cuentas (4 por página, «1 / 2»), cada una con su botón de jugar
    a la izquierda del nombre y «Running» a la derecha si ya está abierta.

El launcher es un navegador por dentro y Windows no deja leer sus botones: se lee la imagen con el OCR de Windows (core/ocr.py) y se
hace clic donde está el texto. Todo lo de afuera (captura, OCR, clic, reloj) se pasa al crear el Lanzador, así los tests lo reemplazan.
"""
import logging
import re
import time
from typing import Callable, List, Optional, Tuple

from core import ocr

log = logging.getLogger("launcher")

TITULO = "Gameforge Client"
PROTOCOLO = "gfclient:///"
JUGAR_DX = -79                 # el botón de jugar de cada fila, a la izquierda del nombre (la ruedita, más cerca, no se toca)
PAGINA_DX = {"anterior": 417, "siguiente": 472}      # las flechas, desde el «1 / 2»
FILA_DY = 10                   # misma fila: el nombre y su «Running» están a esta distancia en y, como mucho


class Problema(Exception):
    """El launcher no mostró lo que se esperaba: el bot frena y avisa; no sigue tocando a ciegas."""


class Lanzador:
    def __init__(self, capturar: Callable, clic: Callable[[int, int], None], leer: Callable = ocr.leer,
                 dormir: Callable[[float], None] = time.sleep, reloj: Callable[[], float] = time.monotonic,
                 aviso: Callable[[str], None] = lambda t: None, espera: float = 40.0) -> None:
        """`capturar()`: la imagen de la ventana del launcher (o None si no está); `clic(x, y)`: en coordenadas de esa imagen."""
        self.capturar, self.clic, self.leer, self.dormir, self.reloj, self.aviso = capturar, clic, leer, dormir, reloj, aviso
        self.espera = espera                               # el launcher a veces tarda en cargar Library

    # -- ver -----------------------------------------------------------------

    def ver(self) -> List[ocr.Linea]:
        im = self.capturar()
        if im is None:
            raise Problema("no veo la ventana del launcher (¿minimizada o tapada?)")
        return self.leer(im)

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

    @staticmethod
    def en_cuentas(ls: List[ocr.Linea]) -> bool:
        """¿Está abierta la lista de cuentas (Settings → Game account)?"""
        return bool(ocr.buscar(ls, "Game account name") and pagina(ls))

    # -- llegar a la lista -----------------------------------------------------

    def ir_a_cuentas(self) -> List[ocr.Linea]:
        ls = self.ver()
        if self.en_cuentas(ls):
            return ls
        if not ocr.buscar(ls, "Settings", exacto=True):        # todavía no está en la página de Metin2
            lib = ocr.buscar(ls, "Library", exacto=True) or ocr.buscar(ls, "Libra", exacto=True)
            if not lib:
                raise Problema("no encuentro «Library» en el launcher")
            self.clic(*lib.centro)
            m, ls = self.esperar(lambda l: ocr.buscar(l, "Metin2", exacto=True))
            if not m:
                raise Problema("el launcher no mostró Metin2 en «Library» (a veces tarda: probá de nuevo)")
            self.clic(*m.centro)
            s, ls = self.esperar(lambda l: ocr.buscar(l, "Settings", exacto=True))
            if not s:
                raise Problema("no aparece «Settings» en la página de Metin2")
        s = ocr.buscar(ls, "Settings", exacto=True)
        self.clic(*s.centro)
        ok, ls = self.esperar(lambda l: self.en_cuentas(l))
        if not ok:
            raise Problema("no se abrió la lista de cuentas (Settings → Game account)")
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
