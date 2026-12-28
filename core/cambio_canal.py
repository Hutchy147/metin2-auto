"""Cambio de canal: Esc → Salir → «Elegir Servidor» → CHn → OK → «Seleccionar personaje» → Jugar → mundo.

Rescatado de la etiqueta `mineria-hasta-2026-12-11`, donde se usó en el juego. Cada paso se confirma mirando la pantalla (plantillas de
`core_templates/canal/`); si algo no aparece, corta y avisa. Las coordenadas son del cliente de 800×600."""
import time
from typing import Callable, Dict, Optional, Tuple

import cv2

from core.canal import CANALES, CARPETA, leer_canal

# (x0, y0, x1, y1) de donde se recortó cada plantilla: se busca ahí, con un margen.
ZONAS: Dict[str, Tuple[int, int, int, int]] = {
    "menu": (305, 160, 495, 215), "servidores": (200, 130, 600, 165),
    "personajes": (10, 30, 140, 55), "mundo": (650, 25, 690, 135),
    "lleno": (272, 275, 530, 295),          # «¡Este canal está lleno! Por favor, selecciona otro.»
    "sesion": (275, 270, 522, 300),         # «No se ha podido abrir el cliente. Por favor, arranca de nuevo el lanzador…»
    "aviso": (371, 311, 429, 331),          # el botón «OK», igual en todos los carteles del juego: reconoce los que no están acá
    "aviso_hundido": (371, 311, 429, 331),  # el mismo, apretado
    "cancelar": (371, 311, 430, 330),       # botón del cuadro «Te estás conectando al servidor» / «Registro en curso…»
}
UMBRAL = 0.6
UMBRAL_OK = 0.75             # el botón «OK» es chico y liso: da 1,00 en los carteles y hasta 0,63 en el resto de las pantallas
MARGEN = 25
SALIR = (400, 358)           # botón «Salir» del menú de Esc (no «Fin del Juego», que cierra el juego)
OK = (523, 490)
ACEPTAR_LLENO = (400, 321)   # botón «OK» del aviso de canal lleno; el de «No se ha podido abrir el cliente» está en el mismo lugar, y el «Cancelar» de «Te estás conectando», también
INTENTOS_SESION = 3          # ese aviso a veces sale una o dos veces y después conecta (Mateo, 18/12)
JUGAR = (355, 547)           # «Entrar» en Seleccionar personaje (se deja el personaje ya elegido)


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


def boton_ok(frame) -> Optional[Tuple[int, int]]:
    """Centro del botón «OK» si hay un cartel puesto, diga lo que diga; None si no. El 28/12 salió uno de cuenta desconectada que no
    estaba en `ZONAS`: el bot no lo veía, los clics de atrás no hacían nada y los intentos fallaban sin que nadie le diera OK."""
    x0, y0, x1, y1 = ZONAS["aviso"]
    x, y = x0 - MARGEN, y0 - MARGEN
    zona = frame[y:y1 + MARGEN, x:x1 + MARGEN]
    for nombre in ("aviso", "aviso_hundido"):
        t = cargar()[nombre]
        if zona.shape[0] < t.shape[0] or zona.shape[1] < t.shape[1]:
            return None
        _, v, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(zona, t, cv2.TM_CCOEFF_NORMED))
        if v >= UMBRAL_OK:
            return x + dx + t.shape[1] // 2, y + dy + t.shape[0] // 2
    return None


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
                 golpeado: Callable[[], bool] = lambda: False, antes_de_jugar: Optional[Callable[[], bool]] = None) -> None:
        self.capturar, self.avisar = capturar, avisar
        self.antes_de_jugar = antes_de_jugar    # en «Seleccionar personaje»: elige el personaje; False si no está
        self.golpeado = golpeado    # le pegan: los golpes cortan la cuenta regresiva de 10 s y el cambio no termina nunca
        self.por_golpes = False     # el último intento se abandonó porque le pegaban (no es culpa del canal)
        self.dormir, self.reloj, self.cancelar = dormir, reloj, cancelar
        self.cancelado = False
        self.comprometido = False   # ya salió del mundo: aunque lo frenen, termina de entrar al canal (15/12 09:05)
        self._clic, self._tecla = clic, tecla
        self.motivo = ""
        self.lleno = False          # el último intento terminó en «canal lleno»
        self.cartel = False         # el último intento terminó en un cartel desconocido (se le dio OK)
        self.al_ver_cartel: Callable = lambda frame: None      # para guardar la captura: así se sabe qué decía
        self.sesion = False         # «No se ha podido abrir el cliente» en todos los intentos: hay que abrir el lanzador a mano

    def _cortar(self) -> bool:
        """Frenar corta el cambio solo antes de apretar «Salir». Después, cortarlo deja al personaje en «Elegir Servidor» y el vigía
        lo toma por desconexión (15/12 09:05: Frenar desde el celular justo al salir): mejor terminar de entrar y frenar en el mundo."""
        return self.cancelar() and not self.comprometido

    def esperar(self, nombre: str, tope: float, umbral: float = UMBRAL) -> bool:
        fin = self.reloj() + tope
        while self.reloj() < fin and not self._cortar():
            if pantalla(self.capturar(), nombre) >= umbral:
                return True
            self.dormir(0.5)
        return False

    def esperar_mundo(self, tope: float) -> bool:
        """Espera el mundo con `es_mundo` y dos lecturas seguidas (una sola puede ser un cuadro de la carga)."""
        fin, seguidas = self.reloj() + tope, 0
        while self.reloj() < fin and not self._cortar():
            seguidas = seguidas + 1 if es_mundo(self.capturar()) else 0
            if seguidas >= 2:
                return True
            self.dormir(0.5)
        return False

    def esperar_uno(self, nombres, tope: float, cartel: bool = False) -> bool:
        """Alguna de esas pantallas o, con `cartel`, cualquier cartel con «OK»."""
        fin = self.reloj() + tope
        while self.reloj() < fin and not self._cortar():
            f = self.capturar()
            if any(pantalla(f, n) >= UMBRAL for n in nombres) or (cartel and boton_ok(f) is not None):
                return True
            self.dormir(0.5)
        return False

    def clic(self, x: int, y: int) -> None:
        """Ningún clic ni tecla sale si ya mandaron a frenar: se corta el recorrido entero."""
        if self._cortar():
            raise _Cancelado()
        self._clic(x, y)

    def tecla(self, nombre: str) -> None:
        if self._cortar():
            raise _Cancelado()
        self._tecla(nombre)

    def _falla(self, texto: str) -> bool:
        self.motivo = texto
        self.avisar(f"Cambio de canal: {texto}")
        return False

    def cambiar(self, canal: int) -> bool:
        """Hace todo el recorrido. Devuelve True si terminó en el mundo. Si lo frenan, corta sin tocar nada más
        (`self.cancelado`)."""
        self.cancelado = self.comprometido = False
        try:
            return self._cambiar(canal)
        except _Cancelado:
            self.cancelado = True
            return self._falla("cancelado: frenaron el bot.")

    def estacionar(self) -> bool:
        """Sale del mundo y se queda en «Elegir Servidor»: ahí espera la segunda cuenta (Mateo, 28/12)."""
        self.cancelado = self.comprometido = self.por_golpes = self.lleno = self.sesion = False
        self.avisar("Segunda cuenta: voy a «Elegir Servidor» a esperar la próxima veta.")
        try:
            return self._a_seleccion()
        except _Cancelado:
            self.cancelado = True
            return self._falla("cancelado: frenaron el bot.")

    def _cambiar(self, canal: int) -> bool:
        self.por_golpes = False
        self.avisar(f"Cambio de canal: voy al CH{canal}.")
        self.lleno = self.sesion = False
        return self._a_seleccion() and self._entrar(canal)

    def _a_seleccion(self) -> bool:
        if pantalla(self.capturar(), "servidores") < UMBRAL:    # si ya está en «Elegir Servidor» (por un canal lleno), se salta
            if pantalla(self.capturar(), "menu") < UMBRAL:       # si el menú ya está abierto, Esc lo cerraría
                for _ in range(4):                                # Esc cierra antes lo que haya abierto: el inventario, el blanco elegido
                    self.tecla("esc")
                    if self.esperar("menu", 3):
                        break
                else:
                    return self._falla("no se abrió el menú de Esc.")
            for _ in range(3):                                    # el botón a veces no responde al primer clic
                self.clic(*SALIR)
                self.comprometido = True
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
                if self.reloj() >= fin or self._cortar():
                    return self._falla("no llegué a «Elegir Servidor».")
                self.dormir(0.5)
        self.comprometido = True                                  # fuera del mundo: de acá se vuelve entrando a un canal
        return True

    def _cerrar_aviso(self) -> bool:
        """Mientras un aviso («canal lleno», «no se ha podido abrir el cliente» o una conexión colgada) sigue puesto no se puede elegir canal, y el
        siguiente parecería fallar por lo mismo."""
        for _ in range(5):
            if not self._hay_aviso():
                return True
            f = self.capturar()
            conocido = any(pantalla(f, n) >= UMBRAL for n in ("lleno", "sesion", "cancelar"))
            self.clic(*(ACEPTAR_LLENO if conocido else boton_ok(f) or ACEPTAR_LLENO))
            self.dormir(1.0)
        return not self._hay_aviso()

    def _hay_aviso(self) -> bool:
        f = self.capturar()
        return boton_ok(f) is not None or any(pantalla(f, n) >= UMBRAL for n in ("lleno", "sesion", "cancelar"))

    def _entrar(self, canal: int) -> bool:
        """Elige el canal y entra. Si sale «No se ha podido abrir el cliente» u otro cartel, le da OK y vuelve a conectar, hasta
        `INTENTOS_SESION` veces en total. Si en el medio lo frenan, no insiste."""
        for intento in range(1, INTENTOS_SESION + 1):
            self.sesion = self.cartel = False
            if self._conectar(canal):
                if intento > 1:
                    self.avisar(f"Cambio de canal: conectó en el intento {intento}.")
                return True
            if not self.sesion and not self.cartel:
                return False
            que = "«No se ha podido abrir el cliente»" if self.sesion else "salió un cartel y le di OK"
            self.avisar(f"Cambio de canal: {que} (intento {intento} de {INTENTOS_SESION}).")
            if self.cancelar():
                break
            if intento < INTENTOS_SESION:
                self.dormir(2.0 if self.sesion else 5.0)
        if self.cartel:                                           # puede ser pasajero (la sesión anterior todavía abierta): se insiste más tarde
            return self._falla("sigue saliendo un cartel al entrar.")
        return self._falla("no se pudo abrir el cliente: hay que abrir el lanzador e iniciar sesión.")

    def _conectar(self, canal: int) -> bool:
        """Un intento: cierra el aviso que haya, elige el canal, OK y Jugar."""
        if not self._cerrar_aviso():
            self.sesion = pantalla(self.capturar(), "sesion") >= UMBRAL
            return False if self.sesion else self._falla("no se cierra el aviso de la selección de canales.")
        x, y = fila_canal(canal)
        self.dormir(0.8)
        self.clic(x, y)
        self.dormir(0.6)
        self.clic(*OK)
        if not self.esperar_uno(("personajes", "lleno", "sesion"), 40, cartel=True):
            return self._falla("no llegué a «Seleccionar personaje».")
        if pantalla(self.capturar(), "sesion") >= UMBRAL:
            self.sesion = True
            return False
        if pantalla(self.capturar(), "lleno") >= UMBRAL:
            self.lleno = True
            self._cerrar_aviso()
            return self._falla(f"el CH{canal} está lleno.")
        f = self.capturar()
        if boton_ok(f) is not None:
            self.cartel = True
            self.al_ver_cartel(f)
            self._cerrar_aviso()
            if pantalla(self.capturar(), "personajes") < UMBRAL:
                return False
            self.cartel = False                                   # estaba encima de «Seleccionar personaje»: ya se puede entrar
        self.dormir(0.8)
        if self.antes_de_jugar is not None and not self.antes_de_jugar():
            return self._falla("no encuentro el personaje.")
        self.clic(*JUGAR)
        if not self.esperar_mundo(60):
            return self._falla("no terminó de cargar el mundo.")
        self.dormir(2.0)
        self.avisar(f"Cambio de canal: listo, estoy en el CH{canal}.")
        if self.cancelar():
            self.avisar("Cambio de canal: me frenaron a la mitad; terminé de entrar y recién ahí freno.")
        return True
