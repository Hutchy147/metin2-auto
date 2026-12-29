"""Arma la tienda privada: canal 1 → personaje → inventario → Paquete → nombre → cada ítem con su precio.

Sale de la demostración de Mateo del 18/12 (`vetas/videos_evento/tienda_2026-12-18/`, con `pasos.md`). Coordenadas del cliente de
800×600, medidas desde el título de cada ventana. Cada paso se confirma mirando la pantalla y cada precio se lee del campo antes de
aceptarlo: ante la menor duda se frena y deja todo como está.

El OK que publica se aprieta con `publicar=True` (el botón «Tienda» del panel; Mateo, 18/12). Sin eso es una prueba: carga todo y se
detiene antes."""
import re
import time
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

import cv2
import numpy as np

from core import ventanas

DIR = Path(__file__).resolve().parent.parent / "core_templates" / "tienda"
NOMBRE = "refinados que sirven"         # si cambia, hay que rehacer core_templates/tienda/nombre_tienda.png
# En orden de carga (Mateo, 18/12): se pasa al siguiente cuando se termina el anterior, hasta llenar los slots.
PRODUCTOS: Tuple[Tuple[str, str, int], ...] = (
    ("lagrima", "Lágrima de Cielo", 8_999_999), ("diamante", "Diamante", 8_888_888),
    ("ebano", "Ébano", 4_888_888), ("oro_blanco", "Oro Blanco", 8_999_999))
# Los baúles del rompecabezas de pez (Mateo, 29/12): el dibujo es el mismo y solo el cartelito dice cuál es. clave: (letra, aperturas).
# El precio sale de config.json, `"tienda": {"precios": {"baul_g": …}}`; el que no tiene precio no se carga.
BAUL = "baul"
BAULES: Dict[str, Tuple[str, int]] = {"baul_g": ("g", 3), "baul_m": ("m", 2), "baul_p": ("p", 1)}
LINDO = {**{clave: nombre for clave, nombre, _ in PRODUCTOS}, **{k: f"Baúl de pez ({l.upper()})" for k, (l, _) in BAULES.items()}}
DIBUJOS = tuple(clave for clave, _, _ in PRODUCTOS) + (BAUL,)
PRECIO = {clave: precio for clave, _, precio in PRODUCTOS}
SLOTS = 40

Punto = Tuple[int, int]
# Dónde se busca el título de cada ventana (x0, y0, x1, y1) y qué hay a cuánto de su esquina.
ZONA = (200, 60, 620, 400)
UMBRAL_TITULO = 0.85
NOMBRE_OK = (64, 58)
TIENDA_SLOT, TIENDA_OK, TIENDA_NOMBRE = (1, 74), (24, 339), (-13, 26)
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
    t = plantilla(clave)[2:-2, 2:-2]
    visto = zona[y:y + t.shape[0], x:x + t.shape[1]]
    if visto.shape != t.shape:
        return None
    esquina = np.abs(visto[-8:, -11:].astype(int) - t[-8:, -11:].astype(int)).mean()
    return f"apilado:{clave}" if esquina > UMBRAL_PILA else clave


def dibujo(clave: str) -> str:
    return BAUL if clave in BAULES else clave


def que_baul(lineas) -> Optional[str]:
    """La clave del baúl según su cartelito, o None ante cualquier duda. Tienen que coincidir la letra del nombre y las aperturas: el 27/12 se
    leyó «Baúl de pez dorado (G) … tres valiosas … Restante:3» y «(M) … dos valiosas … Restante: 2». `lineas`: [(texto, x, y)]."""
    textos = ["".join(c for c in unicodedata.normalize("NFD", str(l[0]).lower()) if unicodedata.category(c) != "Mn").strip() for l in lineas]
    letras = {m.group(1) for t in textos if (m := re.fullmatch(r"baul de pez dorado ?\(([a-z0-9])\)", t))}
    quedan = {m.group(1) for t in textos for m in re.finditer(r"restante ?: ?(\d+)", t)}
    dichas = {n for n, p in ((3, "tres"), (2, "dos")) if any(re.search(rf"\b{p}\b", t) for t in textos)}
    for clave, (letra, n) in BAULES.items():
        if letras == {letra} and quedan == {str(n)} and dichas <= {n}:
            return clave
    return None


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


def nombre_bien(frame, esquina: Punto) -> bool:
    x, y = _mas(esquina, TIENDA_NOMBRE)
    t = plantilla("nombre_tienda")
    return _parecido(frame[y - 3:y + t.shape[0] + 3, x - 3:x + t.shape[1] + 3], t)[0] >= 0.9


def ya_publicada(frame) -> bool:
    """El cartel de la propia tienda, sobre el personaje: ya está abierta al público."""
    return _parecido(frame[150:420, 250:550], plantilla("cartel_abierta"))[0] >= 0.85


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


class Tendero:
    """Todo lo que toca el juego entra por parámetro, así se prueba sin el juego. `clic`, `derecho` y `arrastrar` reciben coordenadas
    del cuadro; `escribir`, un texto. `frenado()` corta todo."""

    def __init__(self, capturar: Callable, clic: Callable[[int, int], None], derecho: Callable[[int, int], None],
                 arrastrar: Callable[[Punto, Punto], None], mover: Callable[[int, int], None], tecla: Callable[[str], None],
                 escribir: Callable[[str], None], avisar: Callable[[str], None] = print,
                 dormir: Callable[[float], None] = time.sleep, reloj: Callable[[], float] = time.time,
                 frenado: Callable[[], bool] = lambda: False, publicar: bool = False, baules: Optional[Dict[str, int]] = None,
                 leer_texto: Optional[Callable[[np.ndarray], list]] = None) -> None:
        self._capturar, self._clic, self._derecho, self._arrastrar = capturar, clic, derecho, arrastrar
        self._mover, self._tecla, self._escribir = mover, tecla, escribir
        self.avisar, self.dormir, self.reloj, self.frenado = avisar, dormir, reloj, frenado
        self.publicar = publicar is True                 # solo un True explícito
        self.precio = {**PRECIO, **(baules or {})}       # `baules`: solo los que tienen precio (`precios_de_baules`)
        self.leer_texto = leer_texto                     # imagen → [(texto, x, y)]; sin él, los baúles quedan afuera
        self.cargados: List[Item] = []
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

    def armar(self) -> str:
        """Con el personaje en el mundo, en el canal 1. Devuelve el resumen; levanta Frenado o Problema."""
        f = self.ver()
        if any(titulo(f, v) for v in ("nombre", "tienda", "precio")):
            raise Problema("ya hay una ventana de la tienda abierta: cerrala y probá de nuevo")
        if ya_publicada(f):
            raise Problema("la tienda ya está abierta al público: cerrala y probá de nuevo")
        self._abrir_inventario()
        plan = self._plan()
        if not plan:
            raise Problema("no hay nada para vender en el inventario" + self._quedaron())
        self.avisar("Tienda: voy a cargar " + self._cuenta(plan) + ".")
        self._abrir_tienda()
        for n, item in enumerate(plan, 1):
            if item.clave in BAULES and self._leer_baul(item) != item.clave:      # segunda lectura, justo antes de ponerle precio
                self.afuera["sin poder confirmar cuál es"] += 1
                continue
            self._cargar(item, len(self.cargados))
            self.cargados.append(item)
            if n % 5 == 0 or n == len(plan):
                self.avisar(f"Tienda: {n} de {len(plan)} cargados.")
        if not self.cargados:
            raise Problema("no quedó nada cargado" + self._quedaron())
        self._revisar(self.cargados)
        resumen = self._cuenta(self.cargados) + self._quedaron()
        if not self.publicar:
            return f"PRUEBA lista, sin publicar: {resumen}. Revisala y cerrala con «Cerrar»"
        self._publicar()
        return f"Tienda publicada: {resumen}"

    def _cuenta(self, items: List[Item]) -> str:
        c = Counter(i.clave for i in items)
        return ", ".join(f"{c[k]} {LINDO[k]} a {self.precio[k]:,}".replace(",", ".") for k in LINDO if c[k])

    def _quedaron(self) -> str:
        r = [f"{self.apilados} casilleros con ítems apilados"] if self.apilados else []
        r += [f"{n} baúles de pez {por_que}" for por_que, n in self.afuera.items()]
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
            todos += sueltos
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
        if self.leer_texto is None:
            self.afuera["sin leer (falta el lector de texto)"] = len(baules)
            return []
        r: List[Item] = []
        for i in baules:
            clave = self._leer_baul(i)
            if clave is None:
                self.afuera["que no pude leer"] += 1
            elif clave not in self.precio:
                self.afuera[f"({BAULES[clave][0].upper()}) sin precio"] += 1
            else:
                r.append(i._replace(clave=clave))
                if len(r) == lugar:
                    break
        return r

    def _leer_baul(self, item: Item) -> Optional[str]:
        """Apoya el mouse en el baúl y lee su cartelito. Antes lo saca de ahí: que no quede a la vista el cartelito del anterior."""
        textos: List[str] = []
        for _ in range(3):
            if not self._pestana(item.pagina):
                continue
            self.reposo()
            inv = self._inventario(self.ver())
            if not inv:
                raise Problema("se cerró el inventario")
            x, y = centro(inv, INV_CELDA, item.columna, item.fila)
            self._mover(x, y)
            self.dormir(0.5)
            lineas = self.leer_texto(self.ver()[max(0, y - 135):y + 150, max(0, x - 190):x + 150])
            self.reposo()
            clave = que_baul(lineas)
            if clave:
                return clave
            textos = [str(l[0]) for l in lineas]
        self.avisar(f"Tienda: no sé qué baúl es el de la pestaña {item.pagina + 1}, fila {item.fila + 1}, columna {item.columna + 1}: "
                    f"leí «{' | '.join(textos)[:200]}».")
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
        self._seguir()
        self._escribir(NOMBRE)
        self.dormir(0.4)
        self.clic(_mas(t, NOMBRE_OK))
        self.reposo()
        t = self.esperar(lambda f: titulo(f, "tienda"), 5.0)
        if not t:
            raise Problema("no se abrió la ventana de la tienda después del nombre")
        if not self.esperar(lambda f: nombre_bien(f, t), 1.5):
            raise Problema(f"el nombre de la tienda no quedó como «{NOMBRE}»")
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
        self._seguir()
        self._arrastrar(origen, destino)                  # Mateo, 18/12: se arrastra
        p = self.esperar(lambda g: titulo(g, "precio"), 2.5)
        if not p:                                         # si el ítem quedó pegado al cursor, un clic lo deja en el slot
            self.clic(destino)
            p = self.esperar(lambda g: titulo(g, "precio"), 2.5)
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
        if not t or ver_tienda(f, t) != esperado or not nombre_bien(f, t):
            raise Problema("la tienda cargada no coincide con lo planeado")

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
