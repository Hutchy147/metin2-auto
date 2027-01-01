"""El bot arma solo el «Rompecabezas de pez»: abre cajas y pone o descarta cada ficha según la tabla exacta de `core.puzzle_pesca`.

Pura: la pantalla, el mouse y el reloj se inyectan (como `core/pescador.py`). Nunca da por hecho un clic: después de cada uno espera
ver el resultado, y en cada vuelta vuelve a leer el tablero. Los carteles se confirman solo si son el que espera («añadir» al poner,
«dejar caer» al descartar, «utilizar» al abrir una caja); cualquier otro se contesta «No». Si algo no sale 3 veces seguidas, frena.

La caja de lujo no la usa: su ficha todavía no se vio en este servidor (27/12/2026)."""
import random
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from core import pantalla_puzzle as Q
from core import puzzle_pesca as P
from core.evento_pesca import tipo_cofre

Punto = Tuple[int, int]


@dataclass
class Config:
    espera: float = 4.0              # s para ver el efecto de un clic (medido el 27/12: hasta 0,7 s)
    espera_cofre: float = 15.0       # s desde la última ficha hasta el cartel del baúl (medido: 1,5 s)
    cada: float = 0.08               # s entre dos miradas
    max_fallos: int = 3
    max_cajas: int = 0               # frena después de abrir esta cantidad; 0 = sin límite


@dataclass
class Resultado:
    cajas: int = 0
    puestas: int = 0
    descartadas: int = 0
    cofres: List[Dict] = field(default_factory=list)
    salidas: Dict[str, int] = field(default_factory=dict)
    motivo_parada: Optional[str] = None


class Armador:
    def __init__(self, *, ver: Callable[[], object], mouse: Callable[[], Punto], mover: Callable[[int, int], None],
                 clic: Callable[[int, int], None], clic_der: Callable[[int, int], None], arrastrar: Callable[[Punto, Punto], None],
                 abrir_eventos: Callable[[], None], parado: Callable[[], bool], config: Optional[Config] = None,
                 dormir: Callable[[float], None] = time.sleep, reloj: Callable[[], float] = time.monotonic, rng=random,
                 aviso: Callable[[str], None] = lambda _m: None, evento: Callable[..., None] = lambda *_a, **_k: None,
                 caso: Callable[..., None] = lambda *_a, **_k: None) -> None:
        self.ver, self.mouse, self.mover, self.clic, self.clic_der = ver, mouse, mover, clic, clic_der
        self.arrastrar, self.abrir_eventos, self.parado = arrastrar, abrir_eventos, parado
        self.cfg, self.dormir, self.reloj, self.rng = config or Config(), dormir, reloj, rng
        self.aviso, self.evento, self.caso = aviso, evento, caso
        self.res = Resultado()
        self.frame = None
        self.tablero: Optional[int] = None       # el último leído sin nada encima
        self._listas = 0                         # veces seguidas que cerró la lista de eventos
        self.intentos: Optional[int] = None      # del tablero en curso; None si no lo empezó el bot

    # -- mirar ----------------------------------------------------------------
    def leer(self) -> Optional[Q.Lectura]:
        self.frame = self.ver()
        return Q.leer(self.frame, self.mouse())

    def esperar(self, condicion: Callable[[Optional[Q.Lectura]], object], tope: Optional[float] = None):
        """Mira hasta que `condicion(lectura)` dé algo verdadero dos veces seguidas (e igual); None si vence el tiempo o lo frenan."""
        t0, antes = self.reloj(), None
        while not self.parado() and self.reloj() - t0 < (tope or self.cfg.espera):
            r = condicion(self.leer())
            if r and r == antes:
                return r
            antes = r
            self.dormir(self.cfg.cada)
        return None

    def _tocar(self, p: Punto, r: int = 3) -> None:
        self.clic(p[0] + self.rng.randint(-r, r), p[1] + self.rng.randint(-r, r))

    def _confirmar(self, cual: str, tope: Optional[float] = None) -> bool:
        """Espera el cartel `cual` y le da «Sí» (u OK). Otro cartel no se confirma. El juego a veces no toma el clic (visto el 27/12:
        2 de 126 cajas): si al segundo el mismo cartel sigue ahí, lo toca de nuevo."""
        boton = self.esperar(lambda l: l and l.dialogo == cual and l.boton, tope)
        if not boton:
            return False
        for _ in range(3):
            self.dormir(self.rng.uniform(0.05, 0.2))
            self._tocar(boton)
            if self.esperar(lambda l: l is not None and l.dialogo != cual, 1.0):
                return True
        return False

    # -- la ventana -----------------------------------------------------------
    def abrir_ventana(self) -> bool:
        """Con la ventana cerrada: Ctrl+E → «ROMPECABEZAS DE PEZ» → «Empezar» (la ayuda sale la primera vez)."""
        for _ in range(2):
            if self.parado():
                return False
            if self.esperar(lambda l: l is not None, 1.0):     # una ficha en la mano puede tapar «Cantidad» un instante: no está cerrada
                return True
            if not self._boton("evento") and not self._boton("empezar"):
                self.abrir_eventos()
            for _paso in range(2):
                b = self._esperar_boton()
                if b == "tablero":
                    return True
                if b is None:
                    break
                self._tocar(b[1])
                self.dormir(0.6)
            if self.esperar(lambda l: l is not None):
                return True
        return False

    def _ficha_en_mano(self) -> Optional[tuple]:
        """¿Hay una ficha colgada del mouse? La saca del tablero (sin clic) para verla sola y leer las celdas: (pieza, tablero) o None.
        Con la última caja de la pila el recuadro queda vacío y no avisa que hay una ficha (27/12)."""
        l = self.leer()
        if l is None or l.dialogo:
            return None
        self.mover(*l.desde(Q.AFUERA))
        self.dormir(0.4)

        def mira(k):
            m = self.mouse()
            p = Q.color(self.frame, *m)
            if not k or k.dialogo or p not in P.PIEZAS or not Q.forma_visible(self.frame, p, m) or any(c == "?" for f in k.celdas for c in f):
                return None
            return p, sum(P.bit(c, f) for f, fila in enumerate(k.celdas) for c, v in enumerate(fila) if v)
        r = self.esperar(mira, 1.5)
        self.evento("ficha_en_mano", es=r)
        return r

    def _acomodar(self) -> None:
        """Antes de empezar: cierra la lista de eventos si tapa, resuelve un «dejar caer» a medias y lleva la ventana a su lugar."""
        l = self.leer()
        if l is None:
            return
        if self._boton("evento"):
            self.abrir_eventos()                           # la misma tecla la cierra
            self.dormir(0.8)
            l = self.leer()
        if l and l.dialogo == "soltar":                    # una ficha que quedó en la mano: se descarta y se sigue
            self.evento("descarte_pendiente")
            self._tocar(l.boton)
            self.dormir(1.0)
            l = self.leer()
        if l and not l.dialogo and l.caja != "en_mano" and max(abs(l.origen[0] - Q.LUGAR[0]), abs(l.origen[1] - Q.LUGAR[1])) > 15:
            a = l.desde(Q.TITULO)
            self.arrastrar(a, (a[0] + Q.LUGAR[0] - l.origen[0], a[1] + Q.LUGAR[1] - l.origen[1]))
            self.dormir(0.8)
            l = self.leer()
            self.evento("ventana_movida", ahora=l and l.origen)

    def _boton(self, nombre: str) -> Optional[Punto]:
        p = Q.buscar(self.frame, nombre)
        return Q.centro(nombre, p) if p else None

    def _esperar_boton(self):
        t0 = self.reloj()
        while not self.parado() and self.reloj() - t0 < self.cfg.espera:
            if self.leer():
                return "tablero"
            for n in ("empezar", "evento"):
                c = self._boton(n)
                if c:
                    return n, c
            self.dormir(self.cfg.cada)
        return None

    def cargar_caja(self, l: Q.Lectura) -> bool:
        """El recuadro quedó vacío (se terminó la pila): arrastra otra desde el inventario abierto."""
        pilas = Q.pilas_en_inventario(self.frame)
        if not pilas:
            return False
        self.evento("cargar_pila", pilas=len(pilas))
        self.arrastrar(pilas[0], l.desde(Q.CAJA))
        self.mover(*l.desde(Q.QUIETO))
        return bool(self.esperar(lambda k: k and k.caja == "lista"))

    # -- una caja ---------------------------------------------------------------
    def _abrir_caja(self, l: Q.Lectura) -> Optional[str]:
        self._tocar(l.desde(Q.CAJA), 5)
        if not self._confirmar("utilizar"):
            return None

        def ficha(k):
            if k and k.caja == "en_mano" and k.pieza in P.PIEZAS and Q.forma_visible(self.frame, k.pieza, self.mouse()):
                return k.pieza
            return None
        pieza = self.esperar(ficha)
        if not pieza:                                      # la última caja de la pila: el recuadro queda vacío con la ficha en la mano
            r = self._ficha_en_mano()
            pieza = r[0] if r and r[1] == self.tablero else None
        if pieza:
            self.res.cajas += 1
            self.res.salidas[pieza] = self.res.salidas.get(pieza, 0) + 1
            if self.intentos is not None:
                self.intentos += 1
        return pieza

    def _resolver(self, l: Q.Lectura, pieza: str, tablero: int) -> bool:
        d = P.sugerir(tablero, pieza)
        self.evento("ficha", pieza=pieza, tablero=tablero, **d)
        if d["accion"] == "descartar":
            self.clic_der(*self.mouse())
            if not self._confirmar("soltar") or not self.esperar(lambda k: k and not k.dialogo and k.caja in ("lista", "vacia")):
                return False
            self.res.descartadas += 1
            return True
        self.clic(*l.punto(d["columna"], d["fila"]))
        if not self._confirmar("anadir"):
            return False
        nuevo = tablero | P.desde_celdas(d["celdas"])
        if nuevo == P.LLENO:
            self.res.puestas += 1
            return self._cobrar()
        if not self.esperar(lambda k: k and k.tablero == nuevo):
            return False
        self.res.puestas += 1
        return True

    def _cobrar(self) -> bool:
        """Tablero lleno: el juego muestra «Success» y después el cartel del baúl, con OK."""
        if not self.esperar(lambda l: l and l.dialogo == "ok", self.cfg.espera_cofre):
            return False
        cofre = {"intentos": self.intentos, "cofre": tipo_cofre(self.intentos) if self.intentos else None}
        self.res.cofres.append(cofre)
        self.evento("cofre", **cofre)
        self.caso("cofre", self.frame)
        self.aviso(f"tablero {len(self.res.cofres)} completo" + (f" en {self.intentos} intentos: baúl {cofre['cofre']}" if self.intentos else ""))
        self.dormir(self.rng.uniform(0.2, 0.5))
        self.intentos = 0
        return self._confirmar("ok") and bool(self.esperar(lambda l: l and not l.dialogo and l.tablero is not None))

    def paso(self) -> str:
        """Una caja entera. Devuelve "bien", "fallo" o el motivo para frenar."""
        l = self.leer()
        if l is None:
            if self.abrir_ventana():
                self._acomodar()
                return "bien"
            return "no pude abrir la ventana del rompecabezas (¿sigue el evento?)"
        if self._boton("evento"):
            # la lista de eventos (Ctrl+E) quedó abierta encima: tapaba el cartel y frenó con 183 cajas sin abrir (27/12, 19:36)
            self.evento("lista_de_eventos_encima")
            self.abrir_eventos()                           # la misma tecla la cierra
            self.dormir(0.8)
            self._listas += 1
            return "bien" if self._listas <= 3 else "fallo"      # no gasta los intentos, salvo que no se cierre
        self._listas = 0
        if l.dialogo == "ok":
            self._tocar(l.boton)
            self.dormir(0.5)
            return "fallo"
        if l.dialogo:                                      # un cartel que no pedí yo: «No»
            self._tocar(l.no)
            self.dormir(0.5)
            return "fallo"
        if l.caja == "en_mano":                            # quedó una ficha en la mano
            pieza = l.pieza
            if self.tablero is None or pieza not in P.PIEZAS or not Q.forma_visible(self.frame, pieza, self.mouse()):
                r = self._ficha_en_mano()
                if r and r[1] != P.LLENO:
                    self.tablero = r[1]
                    return "bien" if self._resolver(l, *r) else "fallo"
                return "hay una ficha en la mano que no puedo resolver: ponela o descartala y volvé a prenderme"
            return "bien" if self._resolver(l, pieza, self.tablero) else "fallo"
        tablero = self.esperar(lambda k: k and k.tablero is not None and (k.tablero + 1, k.caja), 1.0)
        if tablero is None:                                # el cartelito de la caja tapa el tablero: saco el mouse
            self.mover(*l.desde(Q.QUIETO))
            tablero = self.esperar(lambda k: k and k.tablero is not None and (k.tablero + 1, k.caja))
        if tablero is None:
            return "fallo"
        self.tablero, caja = tablero[0] - 1, tablero[1]
        if self.tablero == 0:
            self.intentos = 0
        if self.tablero == P.LLENO:
            return "bien" if self._cobrar() else "fallo"
        if caja == "vacia":
            if self.esperar(lambda k: k and k.caja == "lista", 2.0):
                return "bien"
            l = self.leer()
            if l is None:
                return "fallo"
            r = self._ficha_en_mano()
            if r and r[1] != P.LLENO:                      # la ficha de la última caja
                self.tablero = r[1]
                return "bien" if self._resolver(l, *r) else "fallo"
            return "bien" if self.cargar_caja(l) else "no quedan cajas a la vista en el inventario"
        if caja != "lista":
            return "fallo"
        pieza = self._abrir_caja(l)
        if not pieza:
            return "fallo"
        return "bien" if self._resolver(l, pieza, self.tablero) else "fallo"

    def correr(self) -> Resultado:
        fallos = 0
        P.valores()                                        # carga la tabla antes de tocar nada
        self._acomodar()
        while not self.parado():
            if self.cfg.max_cajas and self.res.cajas >= self.cfg.max_cajas:
                self.res.motivo_parada = f"abrí las {self.res.cajas} cajas pedidas"
                break
            r = self.paso()
            if self.parado():
                break
            if r == "bien":
                fallos = 0
                continue
            if r == "fallo":
                fallos += 1
                self.evento("fallo", seguidos=fallos)
                self.caso("puzzle_fallo", self.frame)
                if fallos < self.cfg.max_fallos:
                    self.dormir(0.5)
                    continue
                r = f"{fallos} pasos seguidos no salieron como esperaba"
            self.res.motivo_parada = r
            break
        return self.res
