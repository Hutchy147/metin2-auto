"""Orden del inventario mientras se pesca (pedido de Mateo, 27/12): reponer los gusanos en F1, matar los peces sacados (clic derecho)
y tirar al piso los que quedan muertos. Puro: pantalla, mouse y lector de texto se inyectan.

Tirar al piso no tiene vuelta atrás. Por eso hay tres seguros, y si uno falla no se tira:
1. Solo se arrastra una casilla con el dibujo de un pez muerto conocido, o cuyo cartelito dice que es un pez común muerto.
2. El juego pregunta «¿Deseas tirar Lucioperca Muerto?»: se lee el cartel y solo se da «Sí» si nombra un pez COMÚN muerto.
3. Con cualquier otro texto, o si no se puede leer, se da «No» y no se tira nada más en toda la corrida.

Las especies que no están en las plantillas se aprenden solas: el mouse se apoya en el ítem y se lee su cartelito. Un pez vivo dice
«Altura: 29.76cm»; uno muerto se llama «… Muerto». A esos, antes de cada clic derecho se les vuelve a leer el cartelito.
"""
import re
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from core import pantalla_puzzle, pesca, tienda, ventanas

DIR = Path(__file__).resolve().parent.parent / "core_templates" / "pesca" / "inventario"
VIVOS = ("lucioperca", "lucioperca_grande", "mandarin", "anguila")
MUERTOS = ("lucioperca_muerto", "mandarin_muerto")
GUSANO = "gusano"
# Lo que se mata y se tira: los 15 peces comunes de la wiki oficial (salen sin Libro de pesca y asados valen poco). En español, de
# es-wiki «Items de Pesca» y del foro oficial; algunos tienen más de un nombre según la versión. Un pez que no esté acá se conserva.
COMUNES = ("lucioperca", "lucioperca grande", "pez mandarin", "carpa", "salmon", "carpa herbivora", "carpa de hierba", "trucha de arroyo",
           "trucha de rio", "trucha arco iris", "trucha arcoiris", "anguila", "gardi", "perca", "tenchi", "tenca", "barbo", "pez gato", "siluro",
           "pez loto")
# Los que necesitan el Libro (yabby +100 % de EXP, carpa dorada +50 %, resistencias, daño) y el cebo: jamás, aunque se lean mal al lado.
CONSERVAR = ("dorad", "de colores", "yabb", "yavi", "langosta", "cangrejo", "miracielo", "skygazer", "chana", "serpiente", "eperlano", "shiri",
             "ayu", "espejo", "locha", "atun", "pequen")
CASILLA0, PASO, LADO, COLUMNAS, FILAS = (-13, 47), 32, 30, 5, 9     # desde la esquina del título del inventario
SI, NO = (360, 316), (440, 316)                                    # botones del cartel (800×600, siempre centrado)
TEXTO = (265, 274, 535, 297)
MITAD = 0.6
MAX_DIF = 14.0                                                     # diferencia media por píxel del dibujo; ver tests
_plantillas: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}

Punto = Tuple[int, int]
Linea = Tuple[str, float, float]                                   # (texto, x del centro, y del centro)


def _plantilla(nombre: str) -> Tuple[np.ndarray, np.ndarray]:
    if nombre not in _plantillas:
        t = cv2.imdecode(np.fromfile(str(DIR / f"{nombre}.png"), np.uint8), cv2.IMREAD_COLOR).astype(np.int16)
        m = t.max(axis=2) > 75                                     # solo el dibujo: el fondo cambia (halo del ítem nuevo)
        m[:3], m[-3:], m[:, :3], m[:, -3:] = False, False, False, False
        if nombre == GUSANO:
            m[19:] = False                                         # abajo va la cantidad
        _plantillas[nombre] = (t, m)
    return _plantillas[nombre]


def parecido(celda: np.ndarray, nombre: str) -> float:
    """Cuánto se aparta la casilla del dibujo `nombre` (0 = igual), mirando solo los píxeles del dibujo."""
    t, m = _plantilla(nombre)
    c = celda.astype(np.int16)
    return float(np.abs(c - t)[m].mean())


def que_es(celda: np.ndarray) -> Optional[str]:
    """El nombre del ítem conocido que hay en la casilla, o None si está vacía o no es seguro."""
    d = sorted((parecido(celda, n), n) for n in (*VIVOS, *MUERTOS, GUSANO))
    return d[0][1] if d[0][0] <= MAX_DIF and d[1][0] - d[0][0] >= 6 else None


@dataclass
class Inventario:
    pagina: int
    casillas: Dict[Punto, str]                                     # (columna, fila) -> nombre, solo lo reconocido
    esquina: Punto
    otras: Dict[Punto, np.ndarray] = field(default_factory=dict)   # casillas con algo que no está en las plantillas

    def centro(self, c: Punto) -> Punto:
        return (self.esquina[0] + CASILLA0[0] + PASO * c[0] + LADO // 2, self.esquina[1] + CASILLA0[1] + PASO * c[1] + LADO // 2)

    def libres(self) -> int:
        """Casillas vacías de la página."""
        return COLUMNAS * FILAS - len(self.casillas) - len(self.otras)

    def de(self, *nombres: str) -> List[Punto]:
        return sorted((c for c, n in self.casillas.items() if n in nombres), key=lambda c: (c[1], c[0]))


def _titulo_tapado(frame) -> Optional[Punto]:
    """El sobrecito de un susurro nuevo tapa el final del título (27/12, en pleno corte): alcanza con su primera mitad."""
    t = ventanas._plantilla("inventario")
    if t is None:
        return None
    x0, y0, x1, y1 = ventanas.ZONA
    _, mx, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(frame[y0:y1, x0:x1], t[:, :int(t.shape[1] * MITAD)], cv2.TM_CCOEFF_NORMED))
    return (x0 + x, y0 + y) if mx >= 0.9 else None


def leer(frame) -> Optional[Inventario]:
    """Lo reconocido en la página abierta del inventario; None si está cerrado."""
    if not isinstance(frame, np.ndarray) or frame.shape[:2] != (600, 800):
        return None
    e = ventanas.titulo(frame, "inventario") or _titulo_tapado(frame)
    if not e:
        return None
    hay, otras = {}, {}
    for f in range(FILAS):
        for c in range(COLUMNAS):
            x, y = e[0] + CASILLA0[0] + PASO * c, e[1] + CASILLA0[1] + PASO * f
            z = frame[y:y + LADO, x:x + LADO] if x >= 0 and y >= 0 else None
            if z is not None and z.shape[:2] == (LADO, LADO):
                n = que_es(z)
                if n:
                    hay[c, f] = n
                elif int((z[3:19, 4:26].max(axis=2) > 75).sum()) > 12:
                    otras[c, f] = z.copy()
    return Inventario(tienda.pestana_activa(frame, e), hay, e, otras)


def mismo_dibujo(a: np.ndarray, b: np.ndarray) -> bool:
    """¿Es el mismo ítem? Compara el dibujo sin el borde (halo) ni la cantidad."""
    x, y = a[3:19, 4:26].astype(np.int16), b[3:19, 4:26].astype(np.int16)
    mx, my = x.max(axis=2) > 75, y.max(axis=2) > 75
    m = mx & my                                                    # el halo del ítem nuevo agrega claros: se mide contra el de menos claros
    return int(m.sum()) > 0.85 * max(1, min(int(mx.sum()), int(my.sum()))) and float(np.abs(x - y)[m].mean()) <= MAX_DIF


def filas(lineas: List[Linea]) -> List[Tuple[str, float]]:
    """Junta lo leído a la misma altura, de izquierda a derecha: [(texto normalizado, y)] de arriba a abajo."""
    out: List[List[Linea]] = []
    for t in sorted(lineas, key=lambda k: k[2]):
        if out and abs(t[2] - out[-1][0][2]) <= 6:
            out[-1].append(t)
        else:
            out.append([t])
    return [(normal(" ".join(k[0] for k in sorted(f, key=lambda k: k[1]))), f[0][2]) for f in out]


def que_dice(lineas: List[Linea], comunes: Tuple[str, ...] = COMUNES) -> str:
    """Lo que es un ítem según su cartelito: "vivo" o "muerto" si es un pez común; "conservar" si es otro pez; "otro" si no es un pez;
    "" si no se entiende. El nombre es el renglón justo arriba de la descripción («Un pez…»): así no cuentan los carteles del piso."""
    todo = normal(" ".join(t for t, _x, _y in lineas))
    if not todo:
        return ""
    ancla = next((x for t, x, _y in lineas if re.search(r"altura ?\d+ ?\d* ?cm$", normal(t))), None)
    if ancla is None:                                              # uno muerto: «Salmón Muerto» con su descripción centrada justo abajo
        for t, x, y in lineas:
            m = re.fullmatch(r"([a-z ]+) muert[oa]", normal(t))
            if m and any(8 < y2 - y <= 27 and abs(x2 - x) <= 30 and len(normal(t2)) > 12 for t2, x2, y2 in lineas):
                return "muerto" if m.group(1) in comunes else "conservar"
        return "otro"
    # lo que cae en el ancho del cartelito, sin lo del inventario que se ve detrás (título, pestañas, cantidades, nivel)
    fs = filas([k for k in lineas if abs(k[1] - ancla) <= 105 and not re.fullmatch(r"|.|[iv ]+|inventario|\d+|lv \d+\w*( \w+){0,2}", normal(k[0]))])
    if any(c in t for t, _y in fs for c in CONSERVAR):
        return "conservar"
    for (nombre, y), (desc, y2) in zip(fs, fs[1:]):
        if y2 - y <= 27 and re.search(r"\bl?una? (pez|pescado|ejemplar)\b", desc):
            return "vivo" if nombre in comunes else "conservar"
    return ""


def cartel_abierto(frame) -> bool:
    """¿Está el cartel «¿Deseas tirar…?»? Se busca ese texto, así no se confunde con los otros carteles de Sí y No."""
    if not isinstance(frame, np.ndarray) or frame.shape[:2] != (600, 800):
        return False
    if "cartel" not in _plantillas:
        t = cv2.imdecode(np.fromfile(str(DIR / "deseas_tirar.png"), np.uint8), cv2.IMREAD_COLOR)
        _plantillas["cartel"] = (t, t)
    x0, y0, x1, y1 = TEXTO
    return float(cv2.matchTemplate(frame[y0:y1, x0:x1], _plantillas["cartel"][0], cv2.TM_CCOEFF_NORMED).max()) >= 0.85


def toca_corte(corte, desde: float, ahora: float) -> bool:
    """¿Pasó la hora de corte («2026-12-27 19:30») mientras se pescaba? Si la pesca se prendió después de esa hora, no corta."""
    try:
        hora = time.mktime(time.strptime(str(corte), "%Y-%m-%d %H:%M"))
    except ValueError:
        return False
    return desde < hora <= ahora


def cerca_de_corte(corte, ahora: float, margen: float = 900.0) -> bool:
    """¿Falta poco (15 min) para la hora de corte? Entonces, si la pesca se frena sola, se pasa igual a los baúles."""
    try:
        hora = time.mktime(time.strptime(str(corte), "%Y-%m-%d %H:%M"))
    except ValueError:
        return False
    return 0 <= hora - ahora <= margen


def normal(texto: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def se_puede_tirar(texto: str, comunes: Tuple[str, ...] = COMUNES) -> bool:
    """El cartel completo: «deseas tirar <pez común> muerto». Nada más vale."""
    m = re.fullmatch(r"deseas tirar ([a-z ]+) muert[oa]( \d+)?", normal(texto))
    return m is not None and m.group(1) in comunes


@dataclass
class Config:
    cada: int = 0                       # rondas entre limpiezas (0 = nunca: solo pesca, pedido de Mateo el 1/1/2027)
    reponer: bool = True                # pasar gusanos a F1 cuando se vacía
    matar: bool = True
    tirar: bool = True
    max_tirar: int = 0                  # tope de peces tirados por corrida (0 = sin tope; 1 para la primera prueba)
    piso: Punto = (470, 400)            # dónde soltar: campo libre, lejos del inventario y del cartel
    piso2: Punto = (520, 460)           # si en el primero no sale el cartel (hay un jugador parado ahí)
    espera: float = 2.0                 # s para que el juego responda a cada gesto
    max_gestos: int = 60
    tambien: Tuple[str, ...] = ()       # otros peces que Mateo quiera matar y tirar (nombre exacto), desde config.json
    min_libres: int = 4                 # con esta cantidad de casillas libres (o menos) limpia ya: lleno, el juego no deja pescar (27/12)
    max_miradas: int = 10               # ítems desconocidos que se miran por página en cada limpieza


@dataclass
class Resultado:
    matados: int = 0
    tirados: int = 0
    repuestos: int = 0
    motivo: Optional[str] = None        # por qué no se tira más


class Limpieza:
    def __init__(self, *, ver: Callable[[], object], mover: Callable[[int, int], None], clic: Callable[[int, int], None],
                 clic_der: Callable[[int, int], None], arrastrar: Callable[[Punto, Punto], None],
                 leer_texto: Optional[Callable[[object], List[Linea]]], parado: Callable[[], bool], config: Optional[Config] = None,
                 dormir: Callable[[float], None] = time.sleep, reloj: Callable[[], float] = time.monotonic,
                 aviso: Callable[[str], None] = lambda _m: None, evento: Callable[..., None] = lambda *_a, **_k: None,
                 caso: Callable[..., None] = lambda *_a, **_k: None, memoria: Optional[Path] = None) -> None:
        self.ver, self.mover, self.clic, self.clic_der, self.arrastrar = ver, mover, clic, clic_der, arrastrar
        self.leer_texto, self.parado, self.cfg = leer_texto, parado, config or Config()
        self.dormir, self.reloj, self.aviso, self.evento, self.caso = dormir, reloj, aviso, evento, caso
        self.res = Resultado()
        self.comunes = COMUNES + tuple(normal(n) for n in self.cfg.tambien)
        self.memoria = memoria                                         # archivo donde se acuerda de una corrida a la otra
        self.aprendido: List[Tuple[np.ndarray, str]] = self._recordar()      # (dibujo, qué es) de lo que no está en las plantillas

    def _recordar(self) -> List[Tuple[np.ndarray, str]]:
        try:
            with np.load(self.memoria) as m:
                if m["dibujos"].shape[1:] == (LADO, LADO, 3) and len(m["dibujos"]) == len(m["es"]):
                    return [(d, str(e)) for d, e in zip(m["dibujos"], m["es"])]
        except Exception:                                              # no hay archivo, o está roto: se aprende de nuevo
            pass
        return []

    def _guardar(self) -> None:
        if self.memoria is None or not self.aprendido:
            return
        try:
            Path(self.memoria).parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(self.memoria, dibujos=np.stack([d for d, _ in self.aprendido]), es=np.array([e for _, e in self.aprendido]))
        except OSError:
            pass

    def poco_lugar(self) -> bool:
        i = leer(self.ver())
        return i is not None and i.pagina == 0 and i.libres() <= self.cfg.min_libres

    def _sabe(self, z: np.ndarray) -> Optional[str]:
        return next((q for d, q in self.aprendido if mismo_dibujo(d, z)), None)

    def _cartelito(self, inv: Inventario, c: Punto) -> str:
        """Apoya el mouse en la casilla y dice qué es según su cartelito."""
        x, y = inv.centro(c)
        self.mover(x, y)
        q, lineas = "", []
        for _ in range(2):
            self.dormir(0.4)
            if self.parado() or self.leer_texto is None:
                return ""
            lineas = self.leer_texto(self.ver()[max(0, y - 135):y + 150, max(0, x - 190):x + 150])
            q = que_dice(lineas, self.comunes)
            if q in ("vivo", "muerto", "conservar"):
                break
        self.evento("cartelito", casilla=c, es=q, texto=" | ".join(t for t, _x, _y in lineas)[:200])
        return q

    def _desconocido(self, inv: Inventario, intentos: Dict[Punto, int]) -> bool:
        """Se ocupa de un ítem sin plantilla. True si hizo algo."""
        for c, z in sorted(inv.otras.items(), key=lambda k: (k[0][1], k[0][0])):
            q = self._sabe(z)
            if q is None:
                if self._miradas <= 0 or intentos.get(c, 0):
                    continue
                self._miradas -= 1
                q = self._cartelito(inv, c)
                if self.parado():
                    return False
                if not q:                                          # no se entendió: se vuelve a mirar en la próxima limpieza
                    intentos[c] = 1
                    return True
                self.aprendido.append((z, q))
                self._guardar()
                if q == "conservar":
                    self.caso("pez_conservado", self.ver(), casilla=c)
                    self.aviso("hay un pez que no está en la lista de los comunes: lo dejo en el inventario")
                return True
            tope = bool(self.cfg.max_tirar) and self.res.tirados >= self.cfg.max_tirar
            if intentos.get(c, 0) >= 2:
                continue
            if q == "vivo" and self.cfg.matar:
                intentos[c] = intentos.get(c, 0) + 1
                # el clic derecho usa el ítem: se confirma justo antes
                if self._cartelito(inv, c) == "vivo" and self._matar(inv, c):
                    intentos.pop(c, None)                          # lo que quedó ahí es otra cosa: se mira de nuevo
                return True
            if q == "muerto" and self.cfg.tirar and not tope and not self.res.motivo:
                intentos[c] = intentos.get(c, 0) + 1
                self._tirar(inv, c, self.cfg.piso if intentos[c] == 1 else self.cfg.piso2)
                return True
        return False

    def _mirar(self) -> Optional[Inventario]:
        """El inventario con el mouse apartado (el cartelito del ítem tapa casillas), leído dos veces igual."""
        self.mover(*self.cfg.piso)
        antes = None
        for _ in range(6):
            self.dormir(0.15)
            if self.parado():
                return None
            i = leer(self.ver())
            if i is not None and antes is not None and i.pagina == antes.pagina and i.casillas == antes.casillas:
                return i
            antes = i
        return None

    def _esperar(self, cond: Callable[[object], bool]) -> bool:
        t0 = self.reloj()
        while self.reloj() - t0 < self.cfg.espera and not self.parado():
            if cond(self.ver()):
                return True
            self.dormir(0.1)
        return False

    # -- la carnada --
    def reponer(self, tecla: str) -> bool:
        """F1 vacía: arrastra ahí un montón de gusanos de la página abierta. True si la casilla quedó con algo."""
        if not self.cfg.reponer or tecla not in pesca.ACCESO_X or pesca.acceso_vacio(self.ver(), tecla) is not True:
            return False
        for inv in self._paginas():
            if self._poner(inv, tecla):
                return True
        return False

    def _paginas(self):
        """La página abierta y después las otras; al final vuelve a la que estaba."""
        inv = self._mirar()
        if inv is None:
            return
        primera, ultima = inv.pagina, inv.pagina
        try:
            yield inv
            for n in (n for n in range(4) if n != primera):
                if self.parado() or cartel_abierto(self.ver()):
                    return
                inv = self._ir(inv, n)
                if inv is None:
                    ultima = -1
                    return
                ultima = n
                yield inv
        finally:
            if ultima != primera and not self.parado() and not cartel_abierto(self.ver()):
                i = self._mirar()
                if i is not None:
                    self._ir(i, primera)

    def _ir(self, inv: Inventario, n: int) -> Optional[Inventario]:
        self.clic(inv.esquina[0] + tienda.INV_PESTANA[0] + tienda.PASO_PESTANA * n, inv.esquina[1] + tienda.INV_PESTANA[1])
        self.dormir(0.3)
        i = self._mirar()
        return i if i is not None and i.pagina == n else None

    def _poner(self, inv: Inventario, tecla: str) -> bool:
        for c in inv.de(GUSANO)[:3]:
            if self.parado() or pesca.acceso_vacio(self.ver(), tecla) is not True:
                break
            self.arrastrar(inv.centro(c), (pesca.ACCESO_X[tecla] + 15, 584))
            if self._esperar(lambda f: pesca.acceso_vacio(f, tecla) is False):
                self.res.repuestos += 1
                self.evento("gusanos_repuestos", casilla=c, tecla=tecla)
                self.aviso(f"puse gusanos del inventario en {tecla.upper()}")
                return True
            self.evento("gusanos_no_entraron", casilla=c)
        return False

    # -- los peces --
    def _cerrar_rompecabezas(self) -> None:
        """Con la ventana del rompecabezas abierta el juego aclara el inventario y no se reconoce nada: «No» a su cartel y la cruz."""
        for _ in range(3):
            l = pantalla_puzzle.leer(self.ver())
            if l is None or self.parado():
                return
            self.clic(*(l.no if l.dialogo and l.no else l.boton if l.dialogo else l.desde((181, 3))))
            self.dormir(0.7)

    def limpiar(self, solo_abierta: bool = False) -> None:
        """Mata los peces vivos y tira los muertos, página por página (o solo la que está abierta, si hay apuro)."""
        m0, t0 = self.res.matados, self.res.tirados
        self._cerrar_rompecabezas()
        for inv in self._paginas():
            self._limpiar_pagina(inv.pagina)
            if solo_abierta:
                break
        m, t = self.res.matados - m0, self.res.tirados - t0
        if m or t:
            self.aviso(f"limpieza: {m} peces matados, {t} tirados al piso")

    def _limpiar_pagina(self, pagina: int) -> None:
        intentos: Dict[Punto, int] = {}
        self._miradas = self.cfg.max_miradas
        for _ in range(self.cfg.max_gestos):
            if self.parado() or cartel_abierto(self.ver()):
                break
            inv = self._mirar()
            if inv is None or inv.pagina != pagina:
                break
            tope = bool(self.cfg.max_tirar) and self.res.tirados >= self.cfg.max_tirar
            vivos = [c for c in inv.de(*VIVOS) if intentos.get(c, 0) < 2] if self.cfg.matar else []
            muertos = [c for c in inv.de(*MUERTOS) if intentos.get(c, 0) < 2] \
                if self.cfg.tirar and not tope and not self.res.motivo and self.leer_texto else []
            if vivos:
                c = vivos[0]
                intentos[c] = intentos.get(c, 0) + 1
                if self._matar(inv, c):
                    intentos.pop(c, None)
            elif muertos:
                c = muertos[0]
                intentos[c] = intentos.get(c, 0) + 1
                self._tirar(inv, c, self.cfg.piso if intentos[c] == 1 else self.cfg.piso2)
            elif self.leer_texto is None or not self._desconocido(inv, intentos):
                break

    def _matar(self, inv: Inventario, c: Punto) -> bool:
        self.clic_der(*inv.centro(c))
        self.dormir(0.5)
        d = self._mirar()
        ok = d is not None and d.pagina == inv.pagina
        if ok and c in inv.casillas:
            ok = d.casillas.get(c) != inv.casillas[c]
        elif ok:
            ok = c not in d.otras or not mismo_dibujo(d.otras[c], inv.otras[c])
        self.evento("pez_matado" if ok else "pez_no_murio", casilla=c, pez=inv.casillas.get(c, "aprendido"))
        self.res.matados += ok
        return ok

    def _tirar(self, inv: Inventario, c: Punto, piso: Punto) -> bool:
        self.arrastrar(inv.centro(c), piso)
        if not self._esperar(cartel_abierto):
            self.evento("sin_cartel", casilla=c)
            return False
        self.dormir(0.15)
        f = self.ver()
        x0, y0, x1, y1 = TEXTO
        texto = " ".join(t for t, _x, _y in sorted(self.leer_texto(f[y0:y1, x0:x1]), key=lambda k: k[1]))
        if self.parado():
            return False
        if not (cartel_abierto(f) and se_puede_tirar(texto, self.comunes)):
            self.res.motivo = f"el cartel decía «{texto}»"
            self.caso("no_tirado", f, texto=texto, casilla=c)
            self.evento("no_tirado", texto=texto, casilla=c)
            self.aviso(f"no tiré nada: {self.res.motivo}; no tiro más peces hasta que prendas Pesca de nuevo")
            self._cerrar(NO)
            return False
        ok = self._cerrar(SI)
        self.dormir(0.8)                                           # el ítem tarda en irse de la casilla (27/12: lo arrastraba de nuevo)
        self.evento("pez_tirado" if ok else "cartel_no_cerro", texto=texto, casilla=c)
        self.res.tirados += ok
        return ok

    def _cerrar(self, boton: Punto) -> bool:
        for _ in range(3):
            self.clic(*boton)
            if self._esperar(lambda f: not cartel_abierto(f)):
                return True
            if self.parado():
                break
        return False
