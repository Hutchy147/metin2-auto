"""Arma la tienda privada: canal 1 → personaje → inventario → Paquete → nombre → cada ítem con su precio.

Sale de la demostración de Mateo del 18/12 (`vetas/videos_evento/tienda_2026-12-18/`, con `pasos.md`). Coordenadas del cliente de
800×600, medidas desde el título de cada ventana. Cada paso se confirma mirando la pantalla y cada precio se lee del campo antes de
aceptarlo: ante la menor duda se frena y deja todo como está.

El OK que publica se aprieta con `publicar=True` (el botón «Tienda» del panel; Mateo, 18/12). Sin eso es una prueba: carga todo y se
detiene antes."""
import re
import time
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

import cv2
import numpy as np

from core import ventanas

DIR = Path(__file__).resolve().parent.parent / "core_templates" / "tienda"
# Mateo, 31/12. Si cambia, hay que rehacer core_templates/tienda/nombre_tienda.png (cómo, en docs/tienda.md).
NOMBRE = "Refinados de Lágrimas de Cielo"
NOMBRE_SIN = "Refinados de Lagrimas de Cielo"      # por si el juego no toma la «á» del teclado simulado
NOMBRES = {NOMBRE: "nombre_tienda", NOMBRE_SIN: "nombre_tienda_sin"}
CAMPO_NOMBRE = (-5, 19, 205, 46)        # el campo del cuadro «Nombre de la tienda privada», desde su título
CERRAR = (40, 8)                        # el centro del botón «Cerrar tienda» de la tienda publicada, desde la esquina de su dibujo
# En orden de carga (Mateo, 18/12): se pasa al siguiente cuando se termina el anterior, hasta llenar los slots.
PRODUCTOS: Tuple[Tuple[str, str, int], ...] = (
    ("lagrima", "Lágrima de Cielo", 8_999_999), ("diamante", "Diamante", 8_888_888),
    ("ebano", "Ébano", 4_888_888), ("oro_blanco", "Oro Blanco", 8_999_999))
# Los baúles del rompecabezas de pez (Mateo, 29/12): el dibujo es el mismo y solo el cartelito dice cuál es. clave: (letra, aperturas).
# El precio sale de config.json, `"tienda": {"precios": {"baul_g": …}}`; el que no tiene precio no se carga.
BAUL = "baul"
BAULES: Dict[str, Tuple[str, int]] = {"baul_g": ("g", 3), "baul_m": ("m", 2), "baul_p": ("p", 1)}
LINDO = {**{clave: nombre for clave, nombre, _ in PRODUCTOS}, **{k: f"Baúl de pez ({l.upper()})" for k, (l, _) in BAULES.items()}}
# Otras formas de verse el mismo ítem. El 27/12 los baúles se veían más claros que en el inventario de la tienda, y el 30/12, con ese solo dibujo,
# los 27 que había pasaron por apilados.
VARIANTES = {BAUL: ("baul_claro",)}
UMBRAL_PILA_BAUL = 18.0                 # suelto, hasta 13,8 (recién llegado, con halo); con una cantidad de un dígito, desde 22,8
DIBUJOS = tuple(clave for clave, _, _ in PRODUCTOS) + (BAUL,)
PRECIO = {clave: precio for clave, _, precio in PRODUCTOS}
SLOTS = 40

Punto = Tuple[int, int]
# Dónde se busca el título de cada ventana (x0, y0, x1, y1) y qué hay a cuánto de su esquina.
ZONA = (200, 60, 620, 400)
UMBRAL_TITULO = 0.85
NOMBRE_OK = (64, 58)
TIENDA_SLOT, TIENDA_OK, TIENDA_NOMBRE = (1, 74), (24, 339), (-13, 26)
TIENDA_CERRAR_X = 61                    # su «Cerrar», a la derecha del OK y a un costado de la palabra
PRECIO_OK, PRECIO_CAMPO = (39, 118), (68, 30)
INV_CELDA, INV_PESTANA = (3, 63), (7, 35)
PASO, PASO_PESTANA = 32, 39
COLUMNAS, FILAS_INV, FILAS_TIENDA = 5, 9, 8
REPOSO = (150, 330)                     # el mouse sobre un ítem saca un cartel que tapa las ventanas
UMBRAL_ITEM, VENTAJA = 0.85, 0.05      # medido: el correcto 1,00; el más parecido, 0,88 (Lágrima y Oro Blanco, misma forma)
UMBRAL_PILA = 28.0                      # diferencia media (0..255) en la esquina donde va la cantidad
_t: Dict[str, np.ndarray] = {}


class Frenado(Exception):
    """Lo frenaron (0, Pause, foco perdido): se corta sin tocar nada más."""


class Problema(Exception):
    """La pantalla no es la esperada: se corta y se cuenta qué pasó."""


class Item(NamedTuple):
    clave: str
    pagina: int
    columna: int
    fila: int


def plantilla(nombre: str) -> np.ndarray:
    if nombre not in _t:
        _t[nombre] = cv2.imdecode(np.fromfile(str(DIR / f"{nombre}.png"), np.uint8), cv2.IMREAD_COLOR)
    return _t[nombre]


def _parecido(zona: np.ndarray, t: np.ndarray) -> Tuple[float, Punto]:
    if zona.shape[0] < t.shape[0] or zona.shape[1] < t.shape[1]:
        return 0.0, (0, 0)
    _, mx, _, loc = cv2.minMaxLoc(cv2.matchTemplate(zona, t, cv2.TM_CCOEFF_NORMED))
    return (float(mx) if np.isfinite(mx) else 0.0), loc


def titulo(frame, cual: str) -> Optional[Punto]:
    """Esquina del título de la ventana `nombre`, `tienda` o `precio`; None si no está."""
    x0, y0, x1, y1 = ZONA
    s, (x, y) = _parecido(frame[y0:y1, x0:x1], plantilla(f"titulo_{cual}"))
    return (x0 + x, y0 + y) if s >= UMBRAL_TITULO else None


def _mas(p: Punto, d: Punto) -> Punto:
    return p[0] + d[0], p[1] + d[1]


def centro(esquina: Punto, primera: Punto, columna: int, fila: int) -> Punto:
    return esquina[0] + primera[0] + PASO * columna, esquina[1] + primera[1] + PASO * fila


def que_hay(frame, c: Punto) -> Optional[str]:
    """El dibujo del casillero con centro `c`: uno de `DIBUJOS`, «apilado:<dibujo>» si trae una cantidad, o None."""
    zona = frame[max(0, c[1] - 15):c[1] + 15, max(0, c[0] - 15):c[0] + 15]
    puntos = []
    for clave in DIBUJOS:
        t = plantilla(clave)
        s, loc = _parecido(zona[:-8], t[2:16, 2:-2])      # sin el borde (halo del ítem recién llegado) ni la franja de la cantidad
        puntos.append((s, clave, loc))
    puntos.sort(reverse=True)
    (s, clave, (x, y)), segundo = puntos[0], puntos[1][0]
    if s < UMBRAL_ITEM or s - segundo < VENTAJA:
        return None
    formas = [plantilla(n)[2:-2, 2:-2] for n in (clave, *VARIANTES.get(clave, ()))]
    visto = zona[y:y + formas[0].shape[0], x:x + formas[0].shape[1]]
    if visto.shape != formas[0].shape:
        return None
    esquina = min(np.abs(visto[-8:, -11:].astype(int) - t[-8:, -11:].astype(int)).mean() for t in formas)
    return f"apilado:{clave}" if esquina > (UMBRAL_PILA_BAUL if clave == BAUL else UMBRAL_PILA) else clave


def dibujo(clave: str) -> str:
    return BAUL if clave in BAULES else clave


def que_baul(frame) -> Optional[str]:
    """La clave del baúl cuyo cartelito está a la vista, o None ante cualquier duda. Compara las letras exactas, con la letra del juego: tienen
    que estar el nombre con su (G), (M) o (P) y, debajo, sus aperturas. En los 149 cartelitos del 27/12 el que era dio 1,00 y el más parecido, 0,965.
    Antes lo leía el lector de texto y dejó afuera 14 de 27 («Restante:21», «Resfante», 30/12)."""
    letras = (frame.max(axis=2) > 200).astype(np.uint8) * 255      # el texto brilla 241 o más; lo de atrás, oscurecido, hasta 129

    def donde(zona, nombre: str) -> Optional[Punto]:
        s, p = _parecido(zona, plantilla(nombre)[:, :, 0])
        return p if s >= 0.985 else None
    quedan = {n: p for _, n in BAULES.values() if (p := donde(letras, f"restante_{n}"))}
    if len(quedan) != 1:
        return None
    (n, (x, y)), = quedan.items()
    if x < 36 or y < 72:
        return None
    # El nombre va 28 o 29 px a la izquierda y 67 arriba de las aperturas. Solo ahí: el chat también dice «Baúl de pez dorado (M)».
    alto, ancho = plantilla("cartelito_g").shape[:2]
    arriba = letras[y - 72:y - 62 + alto, x - 36:x - 20 + ancho + 4]
    nombres = {letra for letra, _ in BAULES.values() if donde(arriba, f"cartelito_{letra}")}
    return next((clave for clave, (letra, k) in BAULES.items() if nombres == {letra} and k == n), None)


def precios_de_baules(cfg) -> Dict[str, int]:
    """Los precios puestos en config.json (la sección `tienda`). Vacío o null: sin precio. Uno mal escrito frena: es plata."""
    d = cfg.get("precios") if isinstance(cfg, dict) else None
    r = {}
    for clave, v in (d if isinstance(d, dict) else {}).items():
        if clave not in BAULES:
            raise Problema(f"config.json: no conozco el producto «{clave}» en los precios de la tienda")
        if v in (None, ""):
            continue
        if type(v) is not int or v <= 0:
            raise Problema(f"config.json: el precio de {LINDO[clave]} tiene que ser un número entero, sin puntos ni comillas")
        r[clave] = v
    return r


def ver_inventario(frame, esquina: Punto, pagina: int = 0) -> Tuple[List[Item], int]:
    """Los productos sueltos de la pestaña a la vista y cuántos casilleros tienen productos apilados (esos no se venden)."""
    sueltos, apilados = [], 0
    for fila in range(FILAS_INV):
        for columna in range(COLUMNAS):
            q = que_hay(frame, centro(esquina, INV_CELDA, columna, fila))
            if q and q.startswith("apilado:"):
                apilados += 1
            elif q:
                sueltos.append(Item(q, pagina, columna, fila))
    return sueltos, apilados


def ver_tienda(frame, esquina: Punto) -> List[Optional[str]]:
    """Los 40 slots de la tienda, por filas: el dibujo del producto, "?" si hay algo que no se reconoce, o None si está vacío."""
    r: List[Optional[str]] = []
    for i in range(SLOTS):
        x, y = centro(esquina, TIENDA_SLOT, i % COLUMNAS, i // COLUMNAS)
        q = que_hay(frame, (x, y))
        r.append(q or ("?" if frame[y - 9:y + 9, x - 9:x + 9].mean() > 30 else None))
    return r


def buscar_paquete(frame, esquina: Punto) -> Optional[Punto]:
    mejor, donde = 0.0, None
    for fila in range(FILAS_INV):
        for columna in range(COLUMNAS):
            x, y = centro(esquina, INV_CELDA, columna, fila)
            s, _ = _parecido(frame[y - 15:y + 8, x - 15:x + 15], plantilla("paquete"))
            if s > mejor:
                mejor, donde = s, (x, y)
    return donde if mejor >= UMBRAL_ITEM else None


def pestana_activa(frame, esquina: Punto) -> int:
    """La pestaña I-IV (0-3) que está elegida: es la más clara."""
    luz = []
    for n in range(4):
        x, y = esquina[0] + INV_PESTANA[0] + PASO_PESTANA * n, esquina[1] + INV_PESTANA[1]
        luz.append(float(np.median(frame[y - 7:y + 7, x - 14:x + 14])))
    return int(np.argmax(luz))


# Los números del campo de precio, píxel por píxel (5 px cada uno). El 0, 4, 8 y 9 salen del video del 18/12; los demás, de los yang del
# inventario, que usan la misma letra (el 0 y el 8 calzan exactos). Si en el campo se vieran distintos, no se lee y no se acepta el precio.
DIGITOS = {
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": ("###..", "...#.", "...#.", "..#..", ".#...", "#....", "####."),
    "3": ("###..", "...#.", "...#.", ".##..", "...#.", "...#.", "###.."),
    "5": ("####.", "#....", "#....", "###..", "...#.", "...#.", "###.."),
    "6": (".##..", "#....", "#....", "###..", "#..#.", "#..#.", ".##.."),
    "7": ("####.", "...#.", "..#..", "..#..", ".#...", ".#...", "#...."),
    "0": (".##..", "#..#.", "#..#.", "#..#.", "#..#.", "#..#.", ".##.."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "8": (".##..", "#..#.", "#..#.", ".##..", "#..#.", "#..#.", ".##.."),
    "9": (".##..", "#..#.", "#..#.", ".###.", "...#.", "...#.", ".##.."),
}
_PATRON = {d: np.array([[c == "#" for c in f] for f in filas]) for d, filas in DIGITOS.items()}


def leer_precio(frame, esquina: Punto) -> Optional[int]:
    """El número escrito en el campo Yang. None si está vacío o si algo no se lee exacto."""
    x, y = _mas(esquina, PRECIO_CAMPO)
    luz = cv2.cvtColor(frame[y:y + 7, x:x + 80], cv2.COLOR_BGR2GRAY) > 110
    texto = ""
    for i in range(luz.shape[1] // 5):
        celda = luz[:, 5 * i:5 * i + 5]
        if not celda[:, 2:].any() and (celda[:, 0].all() or not celda.any()):      # el cursor o nada: terminó
            break
        d = next((d for d, p in _PATRON.items() if np.array_equal(celda, p)), None)
        if d is None:
            return None
        texto += d
    return int(texto) if texto else None


def _nombre_escrito(zona, nombre: Optional[str] = None) -> float:
    """Cuánto se parece a `nombre` (sin él, al que más de `NOMBRES`) lo escrito en `zona`, mirando solo las letras (claras) y no el fondo."""
    letras = (zona.min(axis=2) > 165).astype(np.uint8) * 255
    return max(_parecido(letras, plantilla(NOMBRES[n])[:, :, 0])[0] for n in ([nombre] if nombre else NOMBRES))


def cual_nombre(zona, minimo: float) -> Optional[str]:
    """Cuál de `NOMBRES` está escrito: el acento son pocos píxeles, así que gana el más parecido de los dos."""
    s = {n: _nombre_escrito(zona, n) for n in NOMBRES}
    n = max(s, key=s.get)
    return n if s[n] >= minimo else None


def boton_cerrar(frame) -> Optional[Punto]:
    """El centro de «Cerrar tienda», que solo está en la ventana de la propia tienda ya publicada."""
    s, (x, y) = _parecido(frame, plantilla("cerrar_tienda"))
    return (x + CERRAR[0], y + CERRAR[1]) if s >= 0.9 else None


def nombre_bien(frame, esquina: Punto, nombre: str = NOMBRE) -> bool:
    x, y = _mas(esquina, TIENDA_NOMBRE)
    return cual_nombre(frame[y - 2:y + 15, x - 4:x + 152], 0.995) == nombre


def ya_publicada(frame) -> bool:
    """El cartel de la propia tienda, sobre el personaje: ya está abierta al público. También vale el del nombre anterior («refinados
    que sirven»): puede quedar una abierta con ese."""
    if boton_cerrar(frame):                                # su ventana, abierta, tapa el cartel (31/12)
        return True
    zona = frame[150:420, 250:550]
    if _parecido(zona, plantilla("cartel_abierta"))[0] >= 0.85:
        return True
    # En los cuadros de armar la tienda también se lee el nombre, y ahí todavía no está publicada.
    return _nombre_escrito(zona) >= 0.9 and not any(titulo(frame, v) for v in ("nombre", "tienda", "precio"))


def cartel_propio(frame) -> Optional[Punto]:
    """El centro del cartel de la propia tienda publicada, sobre el personaje, si tiene un nombre de los de ahora."""
    if boton_cerrar(frame) or any(titulo(frame, v) for v in ("nombre", "tienda", "precio")):
        return None
    zona = frame[150:420, 250:550]
    n = max(NOMBRES, key=lambda k: _nombre_escrito(zona, k))
    t = plantilla(NOMBRES[n])
    s, (x, y) = _parecido(zona, t)
    return (250 + x + t.shape[1] // 2, 150 + y + t.shape[0] // 2) if _nombre_escrito(zona, n) >= 0.9 and s >= 0.7 else None


PREGUNTA_SI = (18, 37)                  # el botón «Sí» de «¿Deseas cerrar la tienda privada?», desde la esquina de su dibujo. A un costado de la
                                        # palabra: justo encima el botón se apaga y no toma el clic (31/12, 13:02)


def pregunta_cerrar(frame) -> Optional[Punto]:
    """Dónde apretar el «Sí» del cartel que sale al apretar «Cerrar tienda» (visto el 31/12)."""
    s, p = _parecido(frame, plantilla("cerrar_pregunta"))
    return _mas(p, PREGUNTA_SI) if s >= 0.9 else None


PUBLICADA_SLOT = (-64, -279)            # el primer casillero de la tienda publicada, desde el centro de «Cerrar tienda»


def ver_publicada(frame) -> Optional[List[Optional[str]]]:
    """Los 40 casilleros de la propia tienda publicada (como `ver_tienda`), o None si su ventana no está a la vista."""
    b = boton_cerrar(frame)
    if not b:
        return None
    r: List[Optional[str]] = []
    for i in range(SLOTS):
        x, y = centro(b, PUBLICADA_SLOT, i % COLUMNAS, i // COLUMNAS)
        if x < 9 or y < 9:
            return None
        r.append(que_hay(frame, (x, y)) or ("?" if frame[y - 9:y + 9, x - 9:x + 9].mean() > 30 else None))
    return r


def buscar_personaje(frame) -> Optional[Punto]:
    """El renglón de hutchyStore en «Seleccionar personaje»."""
    t = plantilla("personaje")
    s, (x, y) = _parecido(frame[215:500, 40:215], t)
    return (40 + x + t.shape[1] // 2, 215 + y + t.shape[0] // 2) if s >= 0.8 else None


def elegido(frame, p: Punto) -> bool:
    """El renglón elegido tiene fondo rojizo; los otros, gris."""
    b, _, r = frame[p[1] + 8:p[1] + 18, p[0] - 60:p[0] - 34].reshape(-1, 3).mean(0)
    return r - b > 20


def elegir_personaje(capturar: Callable, clic: Callable[[int, int], None], dormir: Callable[[float], None] = time.sleep) -> bool:
    """En «Seleccionar personaje», deja elegido a hutchyStore. False si no lo encuentra o no queda elegido."""
    for _ in range(3):
        f = capturar()
        p = buscar_personaje(f)
        if p and elegido(f, p):
            return True
        if p:
            clic(*p)
        dormir(1.0)
    return False


class NoAgarra(Problema):
    """El arrastre no agarró el ítem y no cambió nada: se puede seguir con otro."""


class Tendero:
    """Todo lo que toca el juego entra por parámetro, así se prueba sin el juego. `clic`, `derecho` y `arrastrar` reciben coordenadas
    del cuadro; `escribir`, un texto. `frenado()` corta todo."""

    def __init__(self, capturar: Callable, clic: Callable[[int, int], None], derecho: Callable[[int, int], None],
                 arrastrar: Callable[[Punto, Punto], None], mover: Callable[[int, int], None], tecla: Callable[[str], None],
                 escribir: Callable[[str], None], avisar: Callable[[str], None] = print,
                 dormir: Callable[[float], None] = time.sleep, reloj: Callable[[], float] = time.time,
                 frenado: Callable[[], bool] = lambda: False, publicar: bool = False, baules: Optional[Dict[str, int]] = None,
                 solo: Tuple[str, ...] = ()) -> None:
        self._capturar, self._clic, self._derecho, self._arrastrar = capturar, clic, derecho, arrastrar
        self._mover, self._tecla, self._escribir = mover, tecla, escribir
        self.avisar, self.dormir, self.reloj, self.frenado = avisar, dormir, reloj, frenado
        self.publicar = publicar is True                 # solo un True explícito
        self.precio = {**PRECIO, **(baules or {})}       # `baules`: solo los que tienen precio (`precios_de_baules`)
        self.solo = solo                                 # si no está vacío, lo único que se carga
        self.cargados: List[Item] = []
        self.nombre = NOMBRE                             # el que quedó escrito (`NOMBRES`)
        self.apilados = 0
        self.afuera: Counter = Counter()                 # por qué quedó afuera cada baúl

    # -- piezas ------------------------------------------------------------------------------

    def _seguir(self) -> None:
        if self.frenado():
            raise Frenado()

    def ver(self):
        self._seguir()
        return self._capturar()

    def clic(self, p: Punto) -> None:
        self._seguir()
        t = titulo(self._capturar(), "tienda")
        if t is not None and not self._publicando:       # en ningún otro momento se hace clic ahí
            x, y = _mas(t, TIENDA_OK)
            if abs(p[0] - x) <= 34 and abs(p[1] - y) <= 14:
                raise Problema("iba a apretar el OK que publica la tienda: freno")
        self._clic(*p)

    _publicando = False

    def reposo(self) -> None:
        self._seguir()
        self._mover(*REPOSO)
        self.dormir(0.3)

    def esperar(self, que: Callable, tope: float = 4.0):
        """Lo primero que devuelva `que(cuadro)` que no sea None/False, o None si se acaba el tiempo."""
        fin = self.reloj() + tope
        while True:
            r = que(self.ver())
            if r is not None and r is not False:
                return r
            if self.reloj() >= fin:
                return None
            self.dormir(0.2)

    # -- pasos -------------------------------------------------------------------------------

    def cerrar(self, guardar: Callable = lambda f: None) -> None:
        """Cierra la tienda publicada: «Cerrar tienda» y el «Sí» de la pregunta. `guardar(cuadro)`: cómo se ve en cada paso."""
        cerrada = lambda g: not pregunta_cerrar(g) and not ya_publicada(g)      # noqa: E731
        f = self.ver()
        t = titulo(f, "tienda")
        if t:                                                # una a medio cargar, que nunca se publicó: se descarta y se empieza de cero
            guardar(f)
            self.clic(_mas(t, (TIENDA_OK[0] + TIENDA_CERRAR_X, TIENDA_OK[1])))
            self.reposo()
            if not self.esperar(lambda g: not titulo(g, "tienda"), 5.0):
                raise Problema("no se cerró la tienda a medio cargar: fijate en la pantalla")
            self.avisar("Tienda: descarté la que había quedado a medio cargar.")
            return
        si = pregunta_cerrar(f)                              # puede haber quedado la pregunta a la vista de antes
        if not si:
            b = boton_cerrar(f)
            if not b:
                raise Problema("no veo el botón «Cerrar tienda»: abrí la ventana de la tienda y probá de nuevo")
            guardar(f)
            self.clic(b)
            self.reposo()
            si = self.esperar(pregunta_cerrar, 4.0)
            if not si and not cerrada(self.ver()):
                raise Problema("apreté «Cerrar tienda» y no salió la pregunta de siempre: fijate en la pantalla")
        for _ in range(2):                                   # un clic en «Sí» se puede perder
            if si:
                self.clic(si)
                self.reposo()
            if self.esperar(lambda g: cerrada(g) or None, 5.0):
                break
            si = pregunta_cerrar(self.ver())
        else:
            raise Problema("contesté que sí y la tienda sigue abierta: fijate en la pantalla")
        self.dormir(1.0)
        guardar(self.ver())
        self.avisar("Tienda: cerré la que estaba publicada.")
        self.dormir(1.5)

    def _poner_nombre(self, t: Punto) -> None:
        """Escribe el nombre y mira el campo antes del OK. Si la «á» no salió, lo borra y va sin acento."""
        x0, y0, x1, y1 = CAMPO_NOMBRE
        for nombre in NOMBRES:
            self._seguir()
            self._escribir(nombre)
            self.dormir(0.4)
            if self.esperar(lambda f: cual_nombre(f[t[1] + y0:t[1] + y1, t[0] + x0:t[0] + x1], 0.9) == nombre, 1.5):
                self.nombre = nombre
                return
            for _ in range(len(nombre) + 3):
                self._seguir()
                self._tecla("backspace")
        raise Problema(f"no pude escribir «{NOMBRE}» en el nombre de la tienda")

    def renovar(self, guardar: Callable = lambda f: None, intentos: int = 3) -> str:
        """Cierra la tienda, arma otra y la publica. Si se traba a mitad de camino, la descarta y empieza de cero (Mateo, 31/12)."""
        for n in range(1, intentos + 1):
            self.cerrar(guardar)
            try:
                return self.armar()
            except Frenado:
                raise
            except Problema as e:                            # solo si quedó la ventana de una sin publicar: si no, decide la persona
                if n == intentos or not titulo(self.ver(), "tienda"):
                    raise
                self.avisar(f"Tienda: {e}. Empiezo de nuevo ({n + 1} de {intentos}).")
        raise Problema("no la pude armar")

    def armar(self) -> str:
        """Con el personaje en el mundo, en el canal 1. Devuelve el resumen; levanta Frenado o Problema."""
        f = self.ver()
        if any(titulo(f, v) for v in ("nombre", "tienda", "precio")):
            raise Problema("ya hay una ventana de la tienda abierta: cerrala y probá de nuevo")
        if pregunta_cerrar(f) or ya_publicada(f):
            raise Problema("la tienda ya está abierta al público: cerrala y probá de nuevo")
        self._abrir_inventario()
        plan = self._plan()
        if not plan:
            raise Problema("no hay nada para vender en el inventario" + self._quedaron())
        self.avisar("Tienda: voy a cargar " + self._cuenta(plan) + ".")
        self._abrir_tienda()
        self.cargados.clear()
        faltan, seguidos = [], 0                             # los que no se dejaron agarrar: se prueban de nuevo al final
        for n, item in enumerate(plan, 1):
            if item.clave in BAULES and self._leer_baul(item) != item.clave:      # segunda lectura, justo antes de ponerle precio
                self.afuera["sin poder confirmar cuál es"] += 1
                continue
            try:
                self._cargar(item, len(self.cargados))
            except NoAgarra as e:                            # Mateo, 31/12: que lo solucione solo y siga
                faltan.append(item)
                seguidos += 1
                if seguidos >= 4:
                    raise Problema(f"no pude agarrar {seguidos} ítems seguidos") from e
                self.avisar(f"Tienda: {e}; sigo con los demás.")
                continue
            seguidos = 0
            self.cargados.append(item)
            if n % 5 == 0 or n == len(plan):
                self.avisar(f"Tienda: {n} de {len(plan)} cargados.")
        sin_agarrar = 0
        for item in faltan:
            try:
                self._cargar(item, len(self.cargados))
                self.cargados.append(item)
            except NoAgarra:
                sin_agarrar += 1
        if sin_agarrar:
            self.afuera["que no pude agarrar con el mouse"] = sin_agarrar
        if not self.cargados:
            raise Problema("no quedó nada cargado" + self._quedaron())
        self._revisar(self.cargados)
        resumen = self._cuenta(self.cargados) + self._quedaron()
        if not self.publicar:
            return f"PRUEBA lista, sin publicar: {resumen}. Revisala y cerrala con «Cerrar»"
        self._publicar()
        self._dejar_a_la_vista()
        return f"Tienda «{self.nombre}» publicada: {resumen}"

    def _cuenta(self, items: List[Item]) -> str:
        c = Counter(i.clave for i in items)
        return ", ".join(f"{c[k]} {LINDO[k]} a {self.precio[k]:,}".replace(",", ".") for k in LINDO if c[k])

    def _quedaron(self) -> str:
        r = [f"{self.apilados} casilleros con ítems apilados"] if self.apilados else []
        r += [f"{n} {'ítems' if 'mouse' in por_que else 'baúles de pez'} {por_que}" for por_que, n in self.afuera.items()]
        return "; dejé afuera " + " y ".join(r) if r else ""

    def _inventario(self, f) -> Optional[Punto]:
        return ventanas.titulo(f, "inventario")

    def _abrir_inventario(self) -> Punto:
        self.reposo()
        for _ in range(3):
            p = self._inventario(self.ver())
            if p:
                return p
            self._seguir()
            self._tecla("i")
            p = self.esperar(self._inventario, 2.5)
            if p:
                return p
        raise Problema("no se abrió el inventario")

    def _pestana(self, n: int) -> bool:
        p = self._inventario(self.ver())
        if not p:
            raise Problema("se cerró el inventario")
        if pestana_activa(self.ver(), p) == n:
            return True
        self.clic((p[0] + INV_PESTANA[0] + PASO_PESTANA * n, p[1] + INV_PESTANA[1]))
        self.reposo()
        return bool(self.esperar(lambda f: pestana_activa(f, p) == n, 2.0))

    def _plan(self) -> List[Item]:
        """Qué se carga y en qué orden: por producto, después por pestaña y casillero, hasta 40."""
        todos: List[Item] = []
        self.apilados = 0
        for n in range(4):
            if not self._pestana(n):
                self.avisar(f"Tienda: no pude abrir la pestaña {n + 1} del inventario; sigo sin ella.")
                continue
            f = self.ver()
            p = self._inventario(f)
            if not p:
                raise Problema("se cerró el inventario")
            sueltos, apilados = ver_inventario(f, p, n)
            todos += [i for i in sueltos if not self.solo or i.clave in self.solo]
            self.apilados += apilados
        baules = [i for i in todos if i.clave == BAUL]
        todos = [i for i in todos if i.clave != BAUL]
        todos += self._elegir_baules(baules, SLOTS - len(todos))
        orden = list(LINDO)
        return sorted(todos, key=lambda i: (orden.index(i.clave), i.pagina, i.fila, i.columna))[:SLOTS]

    def _elegir_baules(self, baules: List[Item], lugar: int) -> List[Item]:
        """Los que tienen precio, con la clave que dice su cartelito, hasta llenar `lugar`. Los demás se cuentan en `afuera`."""
        self.afuera.clear()
        if not baules or lugar <= 0:
            return []
        if not any(k in self.precio for k in BAULES):
            self.afuera["sin precio en config.json"] = len(baules)
            return []
        r: List[Item] = []
        pagina = None
        for i in baules:
            if i.pagina != pagina:
                self.reposo()
                pagina = i.pagina if self._pestana(i.pagina) else None
                inv = self._inventario(self.ver())
                if not inv:
                    raise Problema("se cerró el inventario")
            clave = None
            if pagina is not None:                       # de un baúl al otro, sin volver al medio
                self._mover(*centro(inv, INV_CELDA, i.columna, i.fila))
                clave = self._cartelito()
            if clave is None:
                clave, pagina = self._leer_baul(i), None
            if clave is None:
                self.afuera["que no pude leer"] += 1
            elif clave not in self.precio:
                self.afuera[f"({BAULES[clave][0].upper()}) sin precio"] += 1
            else:
                r.append(i._replace(clave=clave))
                if len(r) == lugar:
                    break
        self.reposo()
        return r

    def _cartelito(self) -> Optional[str]:
        """El baúl que dice el cartelito a la vista, leído igual en dos cuadros seguidos: que no sea el del anterior, que todavía no se fue."""
        antes: List[Optional[str]] = [None]

        def dos_veces(f) -> Optional[str]:
            clave = que_baul(f)
            igual, antes[0] = clave == antes[0], clave
            return clave if igual else None
        return self.esperar(dos_veces, 1.5)

    def _leer_baul(self, item: Item) -> Optional[str]:
        """Apoya el mouse en el baúl y lee su cartelito, sacándolo antes de donde esté."""
        for _ in range(2):
            self.reposo()
            if not self._pestana(item.pagina):
                continue
            inv = self._inventario(self.ver())
            if not inv:
                raise Problema("se cerró el inventario")
            self._mover(*centro(inv, INV_CELDA, item.columna, item.fila))
            clave = self._cartelito()
            self.reposo()
            if clave:
                return clave
        self.avisar(f"Tienda: no sé qué baúl es el de la pestaña {item.pagina + 1}, fila {item.fila + 1}, columna {item.columna + 1}: "
                    "su cartelito no es el de un (G), (M) o (P) sin empezar.")
        return None

    def _abrir_tienda(self) -> None:
        paquete = None
        for n in range(4):
            if self._pestana(n):
                f = self.ver()
                p = self._inventario(f)
                paquete = buscar_paquete(f, p) if p else None
                if paquete:
                    break
        if not paquete:
            raise Problema("no encuentro el Paquete en el inventario")
        self._seguir()
        self._derecho(*paquete)
        t = self.esperar(lambda f: titulo(f, "nombre"), 5.0)
        if not t:
            raise Problema("no salió el cuadro del nombre tras el clic derecho en el Paquete (¿ya hay una tienda abierta?)")
        self.dormir(0.4)
        self._poner_nombre(t)
        self.clic(_mas(t, NOMBRE_OK))
        self.reposo()
        t = self.esperar(lambda f: titulo(f, "tienda"), 5.0)
        if not t:
            raise Problema("no se abrió la ventana de la tienda después del nombre")
        if not self.esperar(lambda f: nombre_bien(f, t, self.nombre), 1.5):
            raise Problema(f"el nombre de la tienda no quedó como «{self.nombre}»")
        if any(ver_tienda(self.ver(), t)):
            raise Problema("la tienda no empezó vacía")

    def _cargar(self, item: Item, n: int) -> None:
        quien = f"{LINDO[item.clave]} ({n + 1})"
        if not self._pestana(item.pagina):
            raise Problema(f"no pude volver a la pestaña {item.pagina + 1} del inventario")
        f = self.ver()
        inv, tienda = self._inventario(f), titulo(f, "tienda")
        if not inv or not tienda:
            raise Problema("se cerró el inventario o la tienda")
        origen = centro(inv, INV_CELDA, item.columna, item.fila)
        destino = centro(tienda, TIENDA_SLOT, n % COLUMNAS, n // COLUMNAS)
        if que_hay(f, origen) != dibujo(item.clave):
            raise Problema(f"en el casillero ya no está {quien}")
        if ver_tienda(f, tienda)[n] is not None:
            raise Problema(f"el slot {n + 1} de la tienda no está vacío")
        for _ in range(3):                                # a veces el arrastre no agarra el ítem (31/12: la 24 de 38)
            self._seguir()
            self._arrastrar(origen, destino)              # Mateo, 18/12: se arrastra
            p = self.esperar(lambda g: titulo(g, "precio"), 2.5)
            if not p:                                     # si el ítem quedó pegado al cursor, un clic lo deja en el slot
                self.clic(destino)
                p = self.esperar(lambda g: titulo(g, "precio"), 2.5)
            if p:
                break
            self.reposo()
            g = self.ver()                                # se repite solo si todo quedó como estaba
            if titulo(g, "tienda") != tienda or ver_tienda(g, tienda)[n] is not None or que_hay(g, origen) != dibujo(item.clave):
                break
        else:
            raise NoAgarra(f"no pude agarrar {quien}")
        if not p:
            raise Problema(f"no salió el cuadro de precio para {quien}")
        precio = self.precio[item.clave]
        if leer_precio(self.ver(), p) not in (None, 0):
            raise Problema("el cuadro de precio no empezó vacío")
        self.dormir(0.3)
        self._seguir()
        self._escribir(str(precio))
        if not self.esperar(lambda g: leer_precio(g, p) == precio, 2.0):
            raise Problema(f"el precio de {quien} no quedó en {precio} (leo {leer_precio(self.ver(), p)}): no lo acepté")
        self.clic(_mas(p, PRECIO_OK))
        self.reposo()
        if not self.esperar(lambda g: titulo(g, "precio") is None, 3.0):
            raise Problema(f"no se cerró el cuadro de precio de {quien}")
        if not self.esperar(lambda g: ver_tienda(g, tienda)[n] == dibujo(item.clave), 3.0):
            raise Problema(f"{quien} no apareció en el slot {n + 1} de la tienda")

    def _revisar(self, plan: List[Item]) -> None:
        self.reposo()
        f = self.ver()
        t = titulo(f, "tienda")
        esperado = [dibujo(i.clave) for i in plan] + [None] * (SLOTS - len(plan))
        if not t or ver_tienda(f, t) != esperado or not nombre_bien(f, t, self.nombre):
            raise Problema("la tienda cargada no coincide con lo planeado")

    def _dejar_a_la_vista(self) -> None:
        """Abre la ventana de la tienda ya publicada con un clic en su cartel: así se ve cuánto queda por vender. Si no se abre, no es un error."""
        try:
            for _ in range(2):
                p = cartel_propio(self.ver())
                if not p:
                    return
                self.clic(p)
                self.reposo()
                if self.esperar(boton_cerrar, 4.0):
                    return
            self.avisar("Tienda: quedó publicada, pero no pude dejar su ventana abierta; sin ella no veo cuándo se vacía.")
        except Frenado:
            pass

    def _publicar(self) -> None:
        """El único lugar que aprieta el OK final."""
        if not self.publicar:
            raise Problema("modo prueba: no se publica")
        if not titulo(self.ver(), "tienda"):
            raise Problema("se cerró la ventana de la tienda")
        apretado = False
        try:
            for _ in range(2):                            # si la ventana sigue abierta, el OK no tomó: una vez más
                t = titulo(self.ver(), "tienda")
                if t:
                    self._publicando = True
                    try:
                        self.clic(_mas(t, TIENDA_OK))
                    finally:
                        self._publicando = False
                    apretado = True
                if self.esperar(lambda f: titulo(f, "tienda") is None, 5.0):
                    break
            else:
                raise Problema("apreté OK dos veces y la ventana de la tienda sigue abierta: no se publicó")
            if not self.esperar(lambda f: ya_publicada(f) or None, 8.0):
                raise Problema("apreté OK y la ventana se cerró, pero no vi el cartel de la tienda: fijate si quedó publicada")
        except Frenado:
            if not apretado:
                raise
            raise Problema("me frenaron justo después de apretar OK: fijate si quedó publicada") from None
