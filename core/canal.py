"""Cambio de canal: Esc → Salir → «Elegir Servidor» → CHn → OK → «Seleccionar personaje» → Jugar → mundo.

Cada paso se confirma mirando la pantalla (plantillas de core_templates/canal/); si algo no aparece, corta y avisa.
Las coordenadas son del cliente de 800×600 (medidas del video del 07/12)."""
import time
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

import cv2

CARPETA = Path(__file__).resolve().parent.parent / "core_templates" / "canal"
# (x0, y0, x1, y1) de donde se recortó cada plantilla: se busca ahí, con un margen.
ZONAS: Dict[str, Tuple[int, int, int, int]] = {
    "menu": (305, 160, 495, 215), "servidores": (200, 130, 600, 165),
    "personajes": (10, 30, 140, 55), "mundo": (650, 25, 690, 135),
    "lleno": (272, 275, 530, 295),          # «¡Este canal está lleno! Por favor, selecciona otro.»
}
UMBRAL = 0.6
MARGEN = 25
SALIR = (400, 358)           # botón «Salir» del menú de Esc (no «Fin del Juego», que cierra el juego)
OK = (523, 490)
ACEPTAR_LLENO = (400, 321)   # botón «OK» del aviso de canal lleno
JUGAR = (355, 547)           # «Entrar» en Seleccionar personaje (se deja el personaje ya elegido)
CANALES = 6


def fila_canal(n: int) -> Tuple[int, int]:
    """Clic sobre CHn en «Elegir Servidor»: las filas van cada 17 px desde CH1."""
    if not 1 <= n <= CANALES:
        raise ValueError(f"canal de 1 a {CANALES}")
    return 500, 178 + 17 * (n - 1)


def pantalla(frame, nombre: str, plantillas: Optional[Dict[str, "cv2.Mat"]] = None) -> float:
    """Parecido (0..1) de la plantilla `nombre` con su zona del cuadro."""
    t = (plantillas or cargar())[nombre]
    x0, y0, x1, y1 = ZONAS[nombre]
    h, w = frame.shape[:2]
    a, b = max(0, y0 - MARGEN), max(0, x0 - MARGEN)
    zona = frame[a:min(h, y1 + MARGEN), b:min(w, x1 + MARGEN)]
    if zona.shape[0] < t.shape[0] or zona.shape[1] < t.shape[1]:
        return 0.0
    return float(cv2.matchTemplate(zona, t, cv2.TM_CCOEFF_NORMED).max())


_cache: Dict[str, "cv2.Mat"] = {}


def cargar() -> Dict[str, "cv2.Mat"]:
    if not _cache:
        for n in ZONAS:
            _cache[n] = cv2.imread(str(CARPETA / f"{n}.png"))
    return _cache


class _Cancelado(Exception):
    pass


UMBRAL_MUNDO_FLOJO = 0.45


def es_mundo(frame, plantillas: Optional[Dict[str, "cv2.Mat"]] = None) -> bool:
    """¿Se ve el mundo del juego? El minimapa cambia de contenido y la plantilla «mundo» da entre 0,41 y 0,87 con el
    mundo cargado: con score flojo (≥0,45) vale si ninguna pantalla de menús (Esc, servidores, personajes, lleno) se ve,
    y el cartel «Iberia, CHn» legible también alcanza."""
    if frame is None:
        return False
    m = pantalla(frame, "mundo", plantillas)
    if m >= UMBRAL:
        return True
    if m >= UMBRAL_MUNDO_FLOJO and all(pantalla(frame, n, plantillas) < UMBRAL
                                       for n in ("menu", "servidores", "personajes", "lleno")):
        return True
    try:
        return leer_canal(frame) is not None
    except Exception:
        return False


class Cambiador:
    def __init__(self, capturar: Callable, clic: Callable[[int, int], None], tecla: Callable[[str], None],
                 avisar: Callable[[str], None] = print, dormir: Callable[[float], None] = time.sleep,
                 reloj: Callable[[], float] = time.time, cancelar: Callable[[], bool] = lambda: False,
                 golpeado: Callable[[], bool] = lambda: False) -> None:
        self.capturar, self.avisar = capturar, avisar
        self.golpeado = golpeado    # le pegan: los golpes cortan la cuenta regresiva de 10 s y el cambio no termina nunca
        self.por_golpes = False     # el último intento se abandonó porque le pegaban (no es culpa del canal)
        self.dormir, self.reloj, self.cancelar = dormir, reloj, cancelar
        self.cancelado = False
        self._clic, self._tecla = clic, tecla
        self.motivo = ""
        self.lleno = False          # el último intento terminó en «canal lleno»

    def esperar(self, nombre: str, tope: float, umbral: float = UMBRAL) -> bool:
        fin = self.reloj() + tope
        while self.reloj() < fin and not self.cancelar():
            if pantalla(self.capturar(), nombre) >= umbral:
                return True
            self.dormir(0.5)
        return False

    def esperar_mundo(self, tope: float) -> bool:
        """Espera el mundo con `es_mundo` y dos lecturas seguidas (una sola puede ser un cuadro de la carga)."""
        fin, seguidas = self.reloj() + tope, 0
        while self.reloj() < fin and not self.cancelar():
            seguidas = seguidas + 1 if es_mundo(self.capturar()) else 0
            if seguidas >= 2:
                return True
            self.dormir(0.5)
        return False

    def esperar_uno(self, nombres, tope: float) -> bool:
        fin = self.reloj() + tope
        while self.reloj() < fin and not self.cancelar():
            f = self.capturar()
            if any(pantalla(f, n) >= UMBRAL for n in nombres):
                return True
            self.dormir(0.5)
        return False

    def clic(self, x: int, y: int) -> None:
        """Ningún clic ni tecla sale si ya mandaron a frenar: se corta el recorrido entero."""
        if self.cancelar():
            raise _Cancelado()
        self._clic(x, y)

    def tecla(self, nombre: str) -> None:
        if self.cancelar():
            raise _Cancelado()
        self._tecla(nombre)

    def _falla(self, texto: str) -> bool:
        self.motivo = texto
        self.avisar(f"Cambio de canal: {texto}")
        return False

    def cambiar(self, canal: int) -> bool:
        """Hace todo el recorrido. Devuelve True si terminó en el mundo. Si lo frenan, corta sin tocar nada más
        (`self.cancelado`)."""
        self.cancelado = False
        try:
            return self._cambiar(canal)
        except _Cancelado:
            self.cancelado = True
            return self._falla("cancelado: frenaron el bot.")

    def _cambiar(self, canal: int) -> bool:
        self.por_golpes = False
        self.avisar(f"Cambio de canal: voy al CH{canal}.")
        self.lleno = False
        return self._a_seleccion() and self._entrar(canal)

    def estacionar(self) -> bool:
        """Sale del mundo hasta «Elegir Servidor» y se queda ahí, sin entrar a ningún canal (espera la orden)."""
        self.cancelado = False
        try:
            self.avisar("Estaciono el personaje en «Elegir Servidor».")
            return self._a_seleccion()
        except _Cancelado:
            self.cancelado = True
            return self._falla("cancelado: frenaron el bot.")

    def entrar(self, canal: int) -> bool:
        """Desde «Elegir Servidor»: elige el canal y entra al mundo."""
        self.cancelado = False
        try:
            self.avisar(f"Entro al CH{canal} desde la selección.")
            self.lleno = False
            return self._entrar(canal)
        except _Cancelado:
            self.cancelado = True
            return self._falla("cancelado: frenaron el bot.")

    def _a_seleccion(self) -> bool:
        if pantalla(self.capturar(), "servidores") < UMBRAL:    # si ya está en «Elegir Servidor» (por un canal lleno), se salta
            if pantalla(self.capturar(), "menu") < UMBRAL:       # si el menú ya está abierto, Esc lo cerraría
                for _ in range(2):                                # un reintento por si se perdió la tecla
                    self.tecla("esc")
                    if self.esperar("menu", 3):
                        break
                else:
                    return self._falla("no se abrió el menú de Esc.")
            for _ in range(3):                                    # el botón a veces no responde al primer clic
                self.clic(*SALIR)
                self.dormir(1.5)
                if pantalla(self.capturar(), "menu") < UMBRAL:
                    break
            fin = self.reloj() + 30                               # 10 s de cuenta regresiva y la carga
            while True:
                if pantalla(self.capturar(), "servidores") >= UMBRAL:
                    break
                if self.golpeado():
                    self.por_golpes = True
                    if pantalla(self.capturar(), "menu") >= UMBRAL:
                        self.tecla("esc")                          # el menú abierto no deja caminar para escaparse
                    return self._falla("me están pegando: los golpes cortan la cuenta regresiva, lo dejo.")
                if self.reloj() >= fin or self.cancelar():
                    return self._falla("no llegué a «Elegir Servidor».")
                self.dormir(0.5)
        return True

    def _entrar(self, canal: int) -> bool:
        x, y = fila_canal(canal)
        self.dormir(0.8)
        self.clic(x, y)
        self.dormir(0.6)
        self.clic(*OK)
        if not self.esperar_uno(("personajes", "lleno"), 40):
            return self._falla("no llegué a «Seleccionar personaje».")
        if pantalla(self.capturar(), "lleno") >= UMBRAL:
            self.clic(*ACEPTAR_LLENO)
            self.lleno = True
            self.dormir(1.0)
            return self._falla(f"el CH{canal} está lleno.")
        self.dormir(0.8)
        self.clic(*JUGAR)
        if not self.esperar_mundo(60):
            return self._falla("no terminó de cargar el mundo.")
        self.dormir(2.0)
        self.avisar(f"Cambio de canal: listo, estoy en el CH{canal}.")
        return True


# -- en qué canal estoy: el dígito de «Iberia, CHn» (debajo del minimapa). Se aprende solo: cada vez que el cambiador
# confirma un canal guarda el recorte de su dígito, y desde ahí se reconoce.
DIGITO = (751, 142, 764, 154)       # x0, y0, x1, y1 en el cliente de 800×600


def _recorte(frame):
    x0, y0, x1, y1 = DIGITO
    return cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)


def aprender_canal(frame, n: int) -> None:
    cv2.imwrite(str(CARPETA / f"digito_{n}.png"), _recorte(frame))


def leer_canal(frame, umbral: float = 0.85) -> Optional[int]:
    """El número de canal que dice el cartel, o None si no se parece a ninguno aprendido."""
    r = _recorte(frame)
    mejor, canal = umbral, None
    for n in range(1, CANALES + 1):
        p = CARPETA / f"digito_{n}.png"
        t = cv2.imread(str(p), 0) if p.exists() else None
        if t is None or t.shape != r.shape:
            continue
        s = float(cv2.matchTemplate(r, t, cv2.TM_CCOEFF_NORMED).max())
        if s > mejor:
            mejor, canal = s, n
    return canal
