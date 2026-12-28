"""Caminar hasta una coordenada del mapa con WASD, guiándose por la posición del minimapa.

En este cliente W avanza hacia donde mira el personaje y A/D lo hacen GIRAR (no se
desplaza de costado). Como no se sabe hacia dónde mira en coordenadas del mapa, se mide:
  - al calibrar: se avanza con W (rumbo y velocidad) y se gira con D un rato para medir
    cuántos grados por segundo gira y para qué lado;
  - al caminar: se gira hacia el destino, se avanza un tramo corto, y con lo que se movió
    se vuelve a medir el rumbo. Así se corrige solo.

Seguridad: si la ruta recta cruza una zona prohibida (portal, escalera, acantilado) se planifica un rodeo
sobre la grilla del mapa (A*, `planificar`) y se camina por tramos; si no hay rodeo, se rechaza. Mientras camina
se frena si el próximo tramo entra en una zona.
Si no avanza (árbol, estructura), anota la celda como bloqueada y rodea. Pero si en ese momento hay un
mob o un jugador cerca (`cerca()`, que mira la vista 3D), no lo anota: el que lo frenó fue él, no el terreno.
Espera unos segundos y reintenta; solo se rinde ("trabado_por_mob") si sigue trabado tras varias esperas.
"""
import heapq
import math
import random
import time
from typing import Callable, Dict, List, Optional, Set, Tuple

Punto = Tuple[float, float]
GIRO_MAX = 1.6          # s que se mantiene Q/E de una vez, como mucho

AIRE = 15.0          # unidades que se intenta dejar hasta un carrusel


def _norma(v: Punto) -> float:
    return math.hypot(v[0], v[1])


def _angulo(v: Punto) -> float:
    return math.atan2(v[1], v[0])


def _envolver(a: float) -> float:
    """Ángulo en (-π, π]."""
    while a > math.pi:
        a -= 2 * math.pi
    while a <= -math.pi:
        a += 2 * math.pi
    return a


class Camino:
    def __init__(self, leer: Callable[[], Optional[Tuple[int, int]]], apretar: Callable[[str], None],
                 soltar: Callable[[str], None], mapa=None, dormir: Callable[[float], None] = time.sleep,
                 reloj: Callable[[], float] = time.monotonic, abortar: Callable[[], bool] = lambda: False,
                 avisar: Callable[[str], None] = print, cerca: Callable[[], bool] = lambda: False,
                 espera_mob: float = 3.0, max_esperas_mob: int = 5) -> None:
        self.cerca, self.espera_mob, self.max_esperas_mob = cerca, espera_mob, max_esperas_mob
        self._leer_crudo, self._apretar, self._soltar, self.mapa = leer, apretar, soltar, mapa
        self.dormir, self.reloj, self.abortar, self.avisar = dormir, reloj, abortar, avisar
        self.rumbo: Optional[float] = None      # hacia dónde mira, en radianes del mapa
        self._t_rumbo = -1e9                    # cuándo se midió el rumbo por última vez
        self.teclas_marcha: Optional[Tuple[str, str]] = None   # (derecha, izquierda): giran personaje y cámara con la W apretada
        self.giro_marcha = 0.0                  # rad/s con la tecla derecha de `teclas_marcha` (con signo, + = como D)
        self.giro_d = 0.0                       # rad/s con D apretada (con signo)
        self.velocidad = 0.0                    # unidades por segundo con W
        self._presionadas: Set[str] = set()
        # Caminar «humano» (ver _ir_humano): apunta a un punto adelantado de la ruta, con deriva en el rumbo.
        self.humano = False
        self.solo_marcha = False                # solo W + Q/E: no se mide ni se usa A/D
        # «Ruta primero» (ver viajar): se traza la ruta entera, se muestra, y recién ahí se camina con W + Q/E.
        self.ruta_primero = False
        self.al_planear: Optional[Callable[[Optional[Punto], List[Punto]], None]] = None   # (pos, ruta): para dibujarla
        self.espera_ruta = 0.0                  # segundos que la ruta queda a la vista antes de arrancar
        self.alejarse: Tuple[str, ...] = ()     # zonas con las que conviene no rozarse (los carruseles): la ruta se abre si no alarga mucho
        self._lejania: Dict[Tuple[int, int], float] = {}       # `_a_zona` ya calculado, cada media unidad
        self._aire = 0.0                        # a cuántas unidades de esas zonas se intenta pasar en el plan en curso
        self.margen_atajo = 3.0                 # unidades que un atajo de la ruta deja a las esquinas de las zonas
        self.hay_mobs: Optional[Callable[[], bool]] = None   # con mobs cerca, una traba no es pared: se espera y no se marca el mapa
        self.trabas: dict = {}                  # celda → veces que se trabó ahí sin mobs: recién a la 2.ª se marca bloqueada
        self.al_trabarse: Optional[Callable[[dict], None]] = None   # recibe el contexto de cada traba (para guardar captura y datos)
        self.medir_imagen: Optional[Callable[[], float]] = None   # cuánto cambió la imagen desde la última vez (0 = idéntica)
        self.cambios_imagen: List[float] = []   # los últimos valores medidos caminando: datos para calibrar la visión en tiempo real
        self.traba_por_imagen = 0.0             # umbral: con la W apretada, 2 lecturas seguidas bajo esto = traba (0 = apagado)
        self.espera_mobs = 15.0                 # segundos máx. que se espera a que se vayan antes de reintentar
        self.ceder: Optional[Callable[[], None]] = None   # con dos clientes: deja el turno al otro si espera (Turno.ceder)
        self.ceder_cada = 4.0                   # s de marcha entre cortesías
        self.alguien_espera: Callable[[], bool] = lambda: True      # si nadie espera el mouse, no se corta la marcha
        self.max_reinicios = 3                  # veces que se vuelve a empezar (zona prohibida, traba)
        self.medir_giro: Optional[Callable[[str, float], Optional[float]]] = None   # (tecla, segundos) → rad girados (+ como D)
        self.destrabe: Optional[Callable[[], bool]] = None   # cómo salir de una traba; sin esto, S y girar con D (`liberar`)
        self.vale: Optional[Callable[[Punto], bool]] = None   # puntos por donde se puede pasar, además de las zonas (no cambiar de sección)
        self.azar = random.Random()
        self.foto: Optional[Callable] = None   # el cuadro de ahora, y cuánto giró la vista entre dos: con eso los giros parado se miden
        self.giro_entre: Callable = lambda a, b: None
        self.viento_rad = 0.45                  # amplitud de la deriva del rumbo (rad); ~6 u de desvío cada 100
        self.hesitacion = 0.05                  # probabilidad por vuelta de soltar la W un instante
        from core.filtro_pos import FiltroPos
        self.filtro = FiltroPos(leer, reloj, lambda: "w" in self._presionadas, lambda: self.velocidad, lambda: self.rumbo)
        self.leer = self.filtro.leer            # todas las lecturas pasan por el filtro (saltos imposibles, predicción corta)

    @property
    def adelante(self):   # compatibilidad: «calibrado» si ya hay rumbo
        return self.rumbo

    # -- teclas -------------------------------------------------------------

    def _teclas(self, quiero: Set[str]) -> None:
        for t in self._presionadas - quiero:
            self._soltar(t)
        for t in quiero - self._presionadas:
            self._apretar(t)
        self._presionadas = set(quiero)

    def soltar_todo(self) -> None:
        self._teclas(set())

    def _mantener(self, teclas: Set[str], segundos: float) -> None:
        self._teclas(teclas)
        self.dormir(segundos)
        self.soltar_todo()

    def _leer_estable(self, intentos: int = 6) -> Optional[Tuple[int, int]]:
        for _ in range(intentos):
            p = self.leer()
            if p is not None:
                return p
            self.dormir(0.1)
        return None

    def _avanzar(self, segundos: float) -> Optional[Tuple[Optional[Tuple[int, int]], Optional[Tuple[int, int]]]]:
        """Avanza con W y devuelve (antes, después); None si no se leyó la posición."""
        a = self._leer_estable()
        if a is None:
            return None
        self._mantener({"w"}, segundos)
        self.dormir(0.2)
        return a, self._leer_estable()

    # -- calibración --------------------------------------------------------

    def calibrar_solo_w(self, avance: float = 1.2) -> bool:
        """Calibración mínima para caminar con W + Q/E: un tramo con la W apretada da el rumbo y la velocidad. No toca A/D
        (la calibración por D fallaba con «D casi no giró» y daba la velocidad al doble cuando la lectura salía mal)."""
        try:
            r = self._avanzar(avance)
            if not r or r[1] is None:
                self.avisar("Calibración: no leo la posición")
                return False
            v = (r[1][0] - r[0][0], r[1][1] - r[0][1])
            if _norma(v) < 4:
                self.avisar(f"Calibración: casi no avanzó con W ({v}). ¿Hay algo adelante, o el personaje está frenado?")
                return False
        finally:
            self.soltar_todo()
        self.rumbo, self._t_rumbo = _angulo(v), self.reloj()
        self.velocidad = _norma(v) / avance
        self.avisar(f"Calibrado con W: ~{self.velocidad:.0f} unidades/s, rumbo {math.degrees(self.rumbo):.0f}°.")
        return True

    def calibrar(self, avance: float = 1.2, giro: float = 0.6) -> bool:
        """Avanza (rumbo y velocidad), gira un poco con D y vuelve a avanzar (cuánto y para dónde gira)."""
        try:
            r1 = self._avanzar(avance)
            if not r1 or r1[1] is None:
                self.avisar("Calibración: no leo la posición")
                return False
            v1 = (r1[1][0] - r1[0][0], r1[1][1] - r1[0][1])
            if _norma(v1) < 4:
                self.avisar(f"Calibración: casi no avanzó con W ({v1}). ¿Hay algo adelante, o el personaje está frenado?")
                return False
            self._mantener({"d"}, giro)
            self.dormir(0.2)
            r2 = self._avanzar(avance)
            if not r2 or r2[1] is None:
                return False
            v2 = (r2[1][0] - r2[0][0], r2[1][1] - r2[0][1])
            if _norma(v2) < 4:
                self.avisar(f"Calibración: no avanzó la segunda vez ({v2}).")
                return False
        finally:
            self.soltar_todo()
        a1, a2 = _angulo(v1), _angulo(v2)
        delta = _envolver(a2 - a1)
        if abs(delta) < math.radians(8):
            self.avisar(f"Calibración: D casi no giró al personaje ({math.degrees(delta):.0f}°). Repetí en un lugar despejado.")
            return False
        self.rumbo, self._t_rumbo = a2, self.reloj()
        self.giro_d = delta / giro
        self.velocidad = (_norma(v1) + _norma(v2)) / 2 / avance
        self.avisar(f"Calibrado: ~{self.velocidad:.0f} unidades/s · D gira {math.degrees(self.giro_d):+.0f}°/s")
        return True

    # -- ruta ---------------------------------------------------------------

    def _prohibida_en(self, p: Punto, estricto: bool = False) -> Optional[str]:
        return self.mapa.en_zona_prohibida(p[0], p[1], estricto) if self.mapa else None

    def _adentro(self, p: Punto) -> Optional[str]:
        """La zona donde está parado. Con `vale` también cuentan las `marca_*` ya pisadas: el plan no sale de ellas, y si lo
        empujaron adentro se quedaba sin ninguna ruta."""
        return self._prohibida_en(p, self.vale is not None)

    def ruta_cruza_zona(self, a: Punto, b: Punto) -> Optional[str]:
        """Nombre de la zona prohibida que cruza el tramo recto a→b, o None."""
        largo = _norma((b[0] - a[0], b[1] - a[1]))
        # cada 1,5 unidades: una zona angosta (la línea de un acantilado, de 3 a 5 unidades) no se puede saltar
        for i in range(int(largo // 1.5) + 2):
            t = min(1.0, i * 1.5 / largo) if largo else 1.0
            z = self._prohibida_en((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), True)
            if z:
                return z
        return None

    def _despejado(self, a: Punto, b: Punto, margen: float = 10.0) -> bool:
        """El tramo a→b y una franja de `margen` unidades a cada lado no tocan ninguna zona prohibida ni celda bloqueada."""
        largo = _norma((b[0] - a[0], b[1] - a[1]))
        if largo < 1e-6:
            return True
        ux, uy = (b[0] - a[0]) / largo, (b[1] - a[1]) / largo
        for i in range(int(largo // 3) + 2):
            d = min(largo, i * 3.0)
            cx, cy = a[0] + ux * d, a[1] + uy * d
            for lado in (-margen, 0.0, margen):
                x, y = cx - uy * lado, cy + ux * lado
                if self._prohibida_en((x, y), True) or (self.mapa and self.mapa.celdas.get((int(x // self.mapa.celda), int(y // self.mapa.celda))) == "b"):
                    return False
        return True

    def _hay_alguien_cerca(self) -> bool:
        try:
            return bool(self.cerca())
        except Exception:        # un fallo de la vista nunca debe frenar el camino ni marcar a ciegas
            return False

    def _girar(self, radianes: float) -> None:
        """Gira `radianes` (positivo = como D) apretando A o D el tiempo que corresponda."""
        if abs(self.giro_d) < 1e-6:
            return
        tiempo = min(abs(radianes / self.giro_d), 1.6)
        tecla = "d" if (radianes > 0) == (self.giro_d > 0) else "a"
        self._mantener({tecla}, tiempo)
        self.rumbo = _envolver(self.rumbo + math.copysign(tiempo * abs(self.giro_d), radianes))

    # -- caminar ------------------------------------------------------------

    # -- planificación de rodeos ---------------------------------------------

    def _a_zona(self, p: Punto) -> float:
        """Unidades hasta la más cercana de las zonas `alejarse`, con un error de un cuarto. 0 = adentro."""
        if not self.alejarse:
            return float("inf")
        k = (round(p[0] * 2), round(p[1] * 2))
        if k not in self._lejania:
            self._lejania[k] = self._medir_a_zona((k[0] / 2, k[1] / 2))
        return self._lejania[k]

    def _medir_a_zona(self, p: Punto) -> float:
        mejor = float("inf")
        for n in self.alejarse:
            poli = self.mapa.zonas.get(n) if self.mapa else None
            if not poli:
                continue
            if self._prohibida_en(p, True) == n:
                return 0.0
            for (x1, y1), (x2, y2) in zip(poli, list(poli[1:]) + [poli[0]]):
                dx, dy = x2 - x1, y2 - y1
                t = min(1.0, max(0.0, ((p[0] - x1) * dx + (p[1] - y1) * dy) / ((dx * dx + dy * dy) or 1.0)))
                mejor = min(mejor, math.hypot(p[0] - x1 - dx * t, p[1] - y1 - dy * t))
        return mejor

    def _cerca_en(self, a: Punto, b: Punto) -> float:
        """Lo más cerca que pasa el tramo de una zona `alejarse`."""
        n = max(1, int(_norma((b[0] - a[0], b[1] - a[1])) // 2))
        return min(self._a_zona((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)) for i in range(n + 1))

    def _celda_libre(self, cx: int, cy: int) -> bool:
        """Una celda es transitable si ninguna de 9 muestras dentro de ella cae en una zona prohibida (así una línea
        angosta no se cuela entre centros de celdas) y no está marcada como bloqueada."""
        c = self.mapa.celda
        for fx in (0.5, 2.0, 3.5):
            for fy in (0.5, 2.0, 3.5):
                if self.mapa.en_zona_prohibida(cx * c + fx * c / 4, cy * c + fy * c / 4, True):
                    return False
        return self.mapa.celdas.get((cx, cy)) != "b"

    def _pisado(self, a: Punto, b: Punto, tramo_libre: float = 10.0) -> bool:
        """El atajo recto solo pasa por celdas ya caminadas (salvo las primeras y últimas `tramo_libre` unidades):
        lo no pisado puede ser un acantilado que el mapa no marca. Con un mapa casi vacío no se exige."""
        mapa = self.mapa
        if sum(1 for v in mapa.celdas.values() if v == "p") < 50:
            return True
        largo = math.hypot(b[0] - a[0], b[1] - a[1])
        n = int(largo // 2)
        for i in range(1, n):
            t = i * 2.0
            if t < tramo_libre or largo - t < tramo_libre:
                continue
            x, y = a[0] + (b[0] - a[0]) * t / largo, a[1] + (b[1] - a[1]) * t / largo
            if mapa.celdas.get((int(x // mapa.celda), int(y // mapa.celda))) != "p":
                return False
        return True

    def planificar(self, a: Punto, b: Punto, max_nodos: int = 40000) -> Optional[List[Punto]]:
        """Puntos intermedios para ir de a a b sin entrar en una zona prohibida (el último es b), o None."""
        if not self.mapa:
            return None
        c = self.mapa.celda
        ini, fin = (int(a[0] // c), int(a[1] // c)), (int(b[0] // c), int(b[1] // c))
        if not self._celda_libre(*fin):
            return None
        xs = [k[0] for k in self.mapa.celdas] + [ini[0], fin[0]]
        ys = [k[1] for k in self.mapa.celdas] + [ini[1], fin[1]]
        for poli in self.mapa.zonas.values():
            xs += [int(p[0] // c) for p in poli]
            ys += [int(p[1] // c) for p in poli]
        x0, x1, y0, y1 = min(xs) - 6, max(xs) + 6, min(ys) - 6, max(ys) + 6
        libre: Dict[Tuple[int, int], bool] = {}

        def ok(k: Tuple[int, int]) -> bool:
            if k not in libre:
                libre[k] = x0 <= k[0] <= x1 and y0 <= k[1] <= y1 and (k == ini or self._celda_libre(*k))
            return libre[k]

        vecinos = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))

        def paso(k: Tuple[int, int]) -> float:     # lo ya caminado es lo más seguro; pegado a una zona, lo menos
            base = 1.0 if self.mapa.celdas.get(k) == "p" else 3.5    # terreno nunca pisado: puede ser un acantilado
            pegada = any(x0 <= k[0] + dx <= x1 and y0 <= k[1] + dy <= y1 and not ok((k[0] + dx, k[1] + dy))
                         for dx, dy in vecinos)
            aire = max(0.0, 1.0 - self._a_zona((k[0] * c + c / 2, k[1] * c + c / 2)) / self._aire) if self._aire else 0.0
            return base + (2.5 if pegada else 0.0) + 4.0 * aire      # el rumbo se desvía: conviene dejar un margen

        abierto = [(0.0, 0.0, ini)]
        costo = {ini: 0.0}
        padre: Dict[Tuple[int, int], Tuple[int, int]] = {}
        while abierto and len(costo) < max_nodos:
            _, g, k = heapq.heappop(abierto)
            if k == fin:
                break
            if g > costo.get(k, 1e18):
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = (k[0] + dx, k[1] + dy)
                if not ok(n) or (dx and dy and not (ok((k[0] + dx, k[1])) and ok((k[0], k[1] + dy)))):
                    continue                                             # nada de cortar esquinas
                g2 = g + paso(n) * (1.414 if dx and dy else 1.0)
                if g2 < costo.get(n, 1e18):
                    costo[n], padre[n] = g2, k
                    h = math.hypot(fin[0] - n[0], fin[1] - n[1])
                    heapq.heappush(abierto, (g2 + h, g2, n))
        if fin not in padre and fin != ini:
            return None
        celdas = [fin]
        while celdas[-1] != ini:
            celdas.append(padre[celdas[-1]])
        celdas.reverse()
        pts = [(k[0] * c + c / 2, k[1] * c + c / 2) for k in celdas[1:]]
        pts = pts[:-1] + [b] if pts else [b]
        # atajos: de cada punto, saltar al más lejano que se vea en línea recta sin tocar una zona
        out, ancla, i = [], a, 0
        while i < len(pts):
            j = len(pts) - 1
            while j > i and (self.ruta_cruza_zona(ancla, pts[j]) or not self._despejado(ancla, pts[j], self.margen_atajo)
                             or not self._pisado(ancla, pts[j]) or self._arrima(ancla, pts[i:j + 1])):
                j -= 1                                      # el atajo no puede rozar una esquina: margen de 3 unidades
            out.append(pts[j])
            ancla, i = pts[j], j + 1
        return out

    def _arrima(self, a: Punto, tramo: List[Punto]) -> bool:
        """El atajo pasaría más cerca de un carrusel que el camino que reemplaza."""
        if not self._aire or len(tramo) < 2:
            return False
        return self._cerca_en(a, tramo[-1]) < min(self._aire, min(self._a_zona(p) for p in [a] + tramo)) - 1.0

    def ir_a(self, destino: Punto, tolerancia: float = 6.0, tiempo_max: float = 90.0, max_trabas: int = 4) -> str:
        """'llego', 'ruta_prohibida', 'trabado', 'trabado_por_mob', 'sin_posicion', 'timeout', 'abortado' o 'sin_calibrar'.

        Si la recta cruza una zona prohibida, rodea por la ruta que planifica; si no hay rodeo, 'ruta_prohibida'."""
        if self.rumbo is None:
            return "sin_calibrar"
        if self.ruta_primero:
            return self.viajar(destino, tolerancia, tiempo_max)
        pos = self._leer_estable()
        if pos is None:
            return "sin_posicion"
        inicio = self.reloj()
        for ronda in range(3):
            zona = self.ruta_cruza_zona(pos, destino)
            if not zona:
                r = self._ir_recto(destino, tolerancia, tiempo_max - (self.reloj() - inicio), max_trabas)
                if r == "ruta_prohibida" and ronda < 2:         # la recta pasa pegada a una zona y el rumbo se arrimó: se replanifica
                    pos = self._leer_estable()
                    if pos is None:
                        return "sin_posicion"
                    continue
                return r
            pasos = self.planificar(pos, destino)
            if not pasos:
                self.avisar(f"La ruta recta cruza «{zona}» y no encuentro cómo rodearla: no salgo.")
                return "ruta_prohibida"
            self.avisar(f"La recta cruza «{zona}»: rodeo en {len(pasos)} tramos." if ronda == 0
                        else f"Replanifico desde donde quedé: {len(pasos)} tramos.")
            if self.humano and self.teclas_marcha and self.giro_marcha and self.velocidad > 0:
                r = self._ir_humano(pasos, tolerancia, tiempo_max - (self.reloj() - inicio))
                if r in ("llego", "abortado", "timeout", "sin_posicion"):
                    return r
                self.avisar(f"El caminar suave terminó en «{r}»: replanifico y sigo con el modo de corrección.")
                pos = self._leer_estable()
                if pos is None:
                    return "sin_posicion"
                pasos = self.planificar(pos, destino) or pasos
            for k, wp in enumerate(pasos):
                ultimo = k == len(pasos) - 1
                r = self._ir_recto(wp, tolerancia if ultimo else 5.0, tiempo_max - (self.reloj() - inicio), max_trabas)
                if r == "llego":
                    continue
                if r == "ruta_prohibida" and ronda < 2:         # el rumbo se desvió hacia la zona: se replanifica
                    pos = self._leer_estable()
                    if pos is None:
                        return "sin_posicion"
                    break
                return r
            else:
                return "llego"
        return "ruta_prohibida"

    def liberar(self, intentos: int = 6) -> bool:
        """Salir de una esquina o de un choque: prueba avanzar y, si no se mueve, gira cada vez más y reintenta.
        True si logró moverse al menos 3 unidades."""
        giro = 0.45
        for _ in range(intentos):
            if self.abortar():
                return False
            a = self._leer_estable()
            if a is None:
                return False
            self._mantener({"w"}, 0.8)
            self.dormir(0.15)
            b = self._leer_estable()
            if b is not None and _norma((b[0] - a[0], b[1] - a[1])) >= 3.0:
                self.rumbo, self._t_rumbo = _angulo((b[0] - a[0], b[1] - a[1])), self.reloj()
                return True
            self._mantener({"d"}, giro)                     # sin avanzar: se gira un poco más cada vez
            giro += 0.25
        return False

    def calibrar_marcha(self, derecha: str = "e", izquierda: str = "q", dur: float = 0.6) -> bool:
        """Mide cuánto giran Q/E con la W apretada (personaje y cámara) y para qué lado. Si no se puede, queda apagado."""
        try:
            r1 = self._avanzar(1.0)
            if not r1 or r1[1] is None:
                return False
            v1 = (r1[1][0] - r1[0][0], r1[1][1] - r1[0][1])
            if _norma(v1) < 3:
                return False
            self._mantener({"w", derecha}, dur)
            self.dormir(0.2)
            r2 = self._avanzar(1.0)
            if not r2 or r2[1] is None:
                return False
            v2 = (r2[1][0] - r2[0][0], r2[1][1] - r2[0][1])
            if _norma(v2) < 3:
                return False
        finally:
            self.soltar_todo()
        delta = _envolver(_angulo(v2) - _angulo(v1))
        if abs(delta) < math.radians(8):
            self.avisar(f"Calibración Q/E: casi no giró ({math.degrees(delta):.0f}°): sigo con A/D.")
            return False
        self.teclas_marcha, self.giro_marcha = (derecha, izquierda), delta / dur
        self.rumbo, self._t_rumbo = _angulo(v2), self.reloj()
        self.avisar(f"Calibrado Q/E con la W apretada: {derecha.upper()} gira {math.degrees(self.giro_marcha):+.0f}°/s")
        return True

    def calibrar_giro_imagen(self) -> bool:
        """Mide cuánto giran D y E PARADO, con la rotación de la imagen (`medir_giro`), sin leer posiciones. Cada tecla se
        prueba con dos duraciones: la diferencia cancela la demora de la tecla. Pisa `giro_d` y, si Q/E giran, `giro_marcha`.
        Después mide el rumbo con un paso corto. False si no hay medidor o no se pudo medir (todo queda como estaba)."""
        if self.medir_giro is None:
            return False
        corto, largo = 0.3, 0.6

        def tasa(tecla: str) -> Optional[float]:
            a = self.medir_giro(tecla, corto)
            self.dormir(0.3)
            b = self.medir_giro(tecla, largo)
            self.dormir(0.3)
            if a is None or b is None:
                return None
            if abs(b) <= abs(a) or a * b <= 0:              # el giro largo tiene que ser mayor y del mismo lado que el corto
                return None
            t = (b - a) / (largo - corto)
            return t if abs(math.degrees(t)) >= 15 else None

        def creible(medido: Optional[float], previo: float) -> Optional[float]:
            """La imagen puede fallar (empedrado repetido, cámara en movimiento): si contradice en signo o en más de
            2,5 veces a lo que ya se midió por posición, se descarta."""
            if medido is None or abs(previo) < 1e-6:
                return medido
            return medido if medido * previo > 0 and 0.4 <= medido / previo <= 2.5 else None

        e = creible(tasa("e"), self.giro_marcha)
        d = creible(tasa("d"), self.giro_d) if not self.solo_marcha else None
        if d is None and e is None:
            self.avisar("Giro por imagen: no pude medir; sigo con la calibración por posición.")
            self._t_rumbo = float("-inf")                    # probar las teclas lo hizo girar: el rumbo guardado ya no vale
            return False
        msg = "Giro medido por imagen:"
        if d is not None:
            self.giro_d = d
            msg += f" D {math.degrees(d):+.0f}°/s"
        if e is not None:
            self.teclas_marcha, self.giro_marcha = ("e", "q"), e
            msg += f" E {math.degrees(e):+.0f}°/s"
        self.avisar(msg)
        r = self._avanzar(1.0)                               # el giro cambió el rumbo: se vuelve a medir
        if r and r[1] is not None and _norma((r[1][0] - r[0][0], r[1][1] - r[0][1])) >= 3:
            self.rumbo, self._t_rumbo = _angulo((r[1][0] - r[0][0], r[1][1] - r[0][1])), self.reloj()
        else:
            self._t_rumbo = float("-inf")                    # rumbo viejo: los modos suaves lo miden con un paso corto
        return True

    def _tecla_marcha(self, radianes: float) -> str:
        """La tecla (de `teclas_marcha`) que gira `radianes` (positivo = como D)."""
        derecha, izquierda = self.teclas_marcha
        return derecha if (radianes > 0) == (self.giro_marcha > 0) else izquierda

    def _girar_marcha(self, radianes: float, con_w: bool = False) -> None:
        """Gira con Q/E el ángulo pedido; con `con_w` sigue avanzando mientras gira."""
        if not self.teclas_marcha or abs(self.giro_marcha) < 1e-6:
            return
        tiempo, previo = min(abs(radianes / self.giro_marcha), GIRO_MAX), self.rumbo
        antes = self.foto() if self.foto is not None and not con_w else None
        self._teclas({self._tecla_marcha(radianes)} | ({"w"} if con_w else set()))
        self.dormir(tiempo)
        self._teclas({"w"} if con_w else set())
        self.rumbo = _envolver(previo + math.copysign(tiempo * abs(self.giro_marcha), radianes))
        if antes is not None:                              # parado, lo que giró de verdad se ve en la imagen
            self.dormir(0.2)
            giro = self.giro_entre(antes, self.foto())
            if giro is not None and abs(_envolver(previo + giro - self.rumbo)) < math.radians(45):      # más que eso: midió mal
                self.rumbo = _envolver(previo + giro)

    def _marcha_lista(self) -> bool:
        return bool(self.teclas_marcha and abs(self.giro_marcha) > 1e-6 and self.velocidad > 0 and self.rumbo is not None)

    def viajar(self, destino: Punto, tolerancia: float = 6.0, tiempo_max: float = 90.0) -> str:
        """Ruta primero, después el viaje. Traza la ruta ENTERA (A* con las zonas prohibidas), se la pasa a `al_planear`
        para que se dibuje, espera `espera_ruta` s y recién ahí camina con la W apretada y Q/E para girar (nada de A/D,
        nada de recalcular en el camino). Si entra en una zona prohibida o se traba, sale, y vuelve a empezar desde
        donde quedó (hasta `max_reinicios` veces).
        'llego', 'ruta_prohibida', 'trabado', 'sin_posicion', 'timeout', 'abortado' o 'sin_calibrar'."""
        if not self._marcha_lista():
            self.avisar("Falta calibrar W + Q/E: no camino.")
            return "sin_calibrar"
        inicio, resultado = self.reloj(), "trabado"
        for intento in range(self.max_reinicios + 1):
            if self.abortar():
                return "abortado"
            pos = self._leer_estable()
            if pos is None:
                return "sin_posicion"
            if _norma((destino[0] - pos[0], destino[1] - pos[1])) <= tolerancia:
                return "llego"
            if self._adentro(pos):
                self.avisar(f"Estoy dentro de «{self._adentro(pos)}»: salgo antes de seguir.")
                if not self._salir_de_zona(pos):
                    return "ruta_prohibida"
                pos = self._leer_estable()
                if pos is None:
                    return "sin_posicion"
            ruta = self._trazar(pos, destino)
            if self.al_planear:
                try:
                    self.al_planear(pos, ruta or [])
                except Exception:        # el dibujo nunca debe frenar el viaje
                    pass
            if not ruta:
                self.avisar("No encuentro una ruta que evite las zonas prohibidas: no salgo.")
                return "ruta_prohibida"
            self.avisar(f"Ruta lista: {len(ruta)} tramo{'s' if len(ruta) != 1 else ''}, "
                        f"{sum(_norma((b[0] - a[0], b[1] - a[1])) for a, b in zip([pos] + ruta, ruta)):.0f} u."
                        + (f" Arranco en {self.espera_ruta:.0f} s." if self.espera_ruta else ""))
            falta = self.espera_ruta
            while falta > 1e-6:                  # la ruta queda a la vista; se puede abortar mientras tanto
                if self.abortar():
                    return "abortado"
                paso = min(0.25, falta)
                self.dormir(paso)
                falta -= paso
            resultado = self._ir_humano(ruta, tolerancia, tiempo_max - (self.reloj() - inicio))
            self.soltar_todo()
            if resultado in ("llego", "abortado", "timeout", "sin_posicion"):
                return resultado
            if intento < self.max_reinicios:
                self.avisar(f"El viaje terminó en «{resultado}»: vuelvo a empezar desde donde quedé ({intento + 1}/{self.max_reinicios}).")
            else:
                self.avisar(f"El viaje terminó en «{resultado}» y ya reintenté {self.max_reinicios} veces: dejo este destino.")
            if resultado == "trabado_directo" and self.al_trabarse is not None:
                try:
                    q = self._leer_estable(2)
                    self.al_trabarse({"pos": q, "rumbo_grados": None if self.rumbo is None else round(math.degrees(self.rumbo)),
                                      "destino": destino, "intento": intento + 1,
                                      "cambio_imagen": list(self.cambios_imagen),
                                      "mobs": bool(self.hay_mobs and self.hay_mobs()),
                                      "celda_bloqueada": bool(q and self.mapa and self.mapa.estado(int(q[0]), int(q[1])) == "bloqueada"),
                                      "zona": (self._prohibida_en(q) if q else None)})
                except Exception:
                    pass
            if resultado == "trabado_directo" and self.hay_mobs is not None and self.hay_mobs():
                self.avisar("Hay mobs encima: espero a que se vayan antes de reintentar (no marco el mapa).")
                falta = self.espera_mobs
                while falta > 0 and not self.abortar() and self.hay_mobs():
                    self.dormir(1.0)
                    falta -= 1.0
                if self.hay_mobs() and not self.abortar():        # siguen ahí: no se espera parado, se esquiva de costado
                    self._lado = -getattr(self, "_lado", -1)
                    self.avisar("Siguen encima: doy un paso al costado y replanifico.")
                    self._mantener({"d" if self._lado > 0 else "a"}, 0.9)
                    self.rumbo = None
                continue
            p_traba, rumbo_traba, evidente = None, self.rumbo, False
            if resultado == "trabado_directo":
                # Antes de destrabar (que deja el rumbo sin medir): dónde y hacia dónde empujaba, y si la traba es evidente.
                p_traba = self._leer_estable() if self.mapa else None
                evidente = self._quieta_la_imagen()      # imagen quieta con la W apretada y sin mobs: es una pared
                self._destrabar()                # sin esto se reintentaba parado contra la misma pared (8 veces seguidas)
            if resultado == "trabado_directo" and self.mapa and p_traba is not None and rumbo_traba is not None:
                x, y = p_traba[0] + math.cos(rumbo_traba) * 5, p_traba[1] + math.sin(rumbo_traba) * 5
                c = (int(x // self.mapa.celda), int(y // self.mapa.celda))
                self.trabas[c] = self.trabas.get(c, 0) + 1
                if self.trabas[c] >= (1 if evidente else 2):   # sin imagen quieta una traba puede ser un empujón: espera a la 2.ª
                    self.mapa.bloquear(x, y)
                    self.avisar(f"Marco la celda ({int(x // self.mapa.celda)}, {int(y // self.mapa.celda)}) como bloqueada "
                                f"({'imagen quieta' if evidente else 'traba repetida'}).")
        return "ruta_prohibida" if resultado == "ruta_prohibida" else "trabado"

    def _quieta_la_imagen(self) -> bool:
        """Visión rápida: caminando libre la imagen cambia 20-45 (medido en el juego) y contra una pared o un mob, 0-4.
        Dos lecturas seguidas bajo el umbral con la W apretada es una traba, sin esperar la lectura lenta de la posición."""
        if self.traba_por_imagen <= 0 or len(self.cambios_imagen) < 3:
            return False
        return all(v < self.traba_por_imagen for v in self.cambios_imagen[-2:])

    def _destrabar(self) -> None:
        """Antes de replanificar: retrocede un poco (S) y busca salir girando, y deja el rumbo sin medir."""
        if self.abortar():
            return
        if self.destrabe is not None:
            self.destrabe()                  # se ocupa del rumbo
            return
        self._mantener({"s"}, 0.7)
        self.liberar(3)
        self.rumbo = None

    def _trazar(self, a: Punto, b: Punto) -> Optional[List[Punto]]:
        """La ruta de `a` a `b`: recta si está despejada, si no la del planificador. None si no hay, o si pasa por donde no `vale`."""
        ruta = self._trazar_por_zonas(a, b)
        return None if ruta and self.vale is not None and not all(map(self.vale, ruta)) else ruta

    def _trazar_por_zonas(self, a: Punto, b: Punto) -> Optional[List[Punto]]:
        """La normal y, si pasa cerca de una zona `alejarse`, otra más abierta: se usa la más abierta que no alargue más de un 15 %."""
        ruta = self._trazar_corta(a, b)
        if not ruta or not self.mapa or not any(n in self.mapa.zonas for n in self.alejarse):
            return ruta
        cerca = lambda r: min(self._cerca_en(x, y) for x, y in zip([a] + r, r))
        mide = lambda r: sum(_norma((y[0] - x[0], y[1] - x[1])) for x, y in zip([a] + r, r))
        hay = cerca(ruta)
        if hay >= min(AIRE, self._a_zona(a), self._a_zona(b)):             # si sale de al lado o va al lado, hasta ahí no se puede pedir más
            return ruta
        tope = mide(ruta) * 1.15 + 4
        try:
            for self._aire in (AIRE, AIRE * 0.6):
                otra = self._trazar_corta(a, b)
                if otra and mide(otra) <= tope and cerca(otra) > hay and (self.vale is None or all(map(self.vale, otra))):
                    return otra
        finally:
            self._aire = 0.0
        return ruta

    def _trazar_corta(self, a: Punto, b: Punto) -> Optional[List[Punto]]:
        if not self.mapa:
            return [b]
        if not self._aire and not self.ruta_cruza_zona(a, b) and self._despejado(a, b, 4.0):
            return [b]
        try:
            for margen in (7.0, 5.0, 3.0):         # con la deriva del rumbo, cuanto más lejos de las esquinas mejor
                self.margen_atajo = margen
                ruta = self.planificar(a, b)
                if ruta and all(self._despejado(x, y, min(margen, 4.0)) for x, y in zip([a] + ruta, ruta)):
                    return ruta
            return self.planificar(a, b)
        finally:
            self.margen_atajo = 3.0

    def recto(self, destino: Punto, tolerancia: float = 3.0, tiempo_max: float = 25.0) -> str:
        """Camina derecho a `destino` sin planificar ni respetar zonas: para un paso angosto ya conocido (la escalera del
        acantilado), que el plan con márgenes da por cerrado y rodea por cientos de unidades."""
        try:
            return self._ir_humano([destino], tolerancia, tiempo_max, permitir_zona=True)
        finally:
            self.soltar_todo()

    def _salir_de_zona(self, pos: Punto, intentos: int = 3) -> bool:
        """Sale de una zona prohibida hacia el exterior más cercano (gira con Q/E y camina con la W). En el borde del
        sifón el personaje queda trabado contra la estructura (la W no lo mueve): si una salida no funciona, retrocede
        y prueba otra en otra dirección (3060, 11/12: se quedaba quieta adentro y el viaje daba ruta_prohibida)."""
        probadas: List[float] = []
        for _ in range(max(1, intentos)):
            if self.abortar():
                return False
            elegido = None
            for radio in (3.0, 5.0, 8.0, 12.0, 18.0, 26.0):
                candidatos = []
                for k in range(16):
                    ang = k * math.pi / 8
                    if any(abs(_envolver(ang - a)) < math.pi / 3 for a in probadas):
                        continue                                    # para ese lado ya no se pudo
                    q = (pos[0] + math.cos(ang) * radio, pos[1] + math.sin(ang) * radio)
                    if (self.vale is None or self.vale(q)) and not self._adentro(q) and not self.ruta_cruza_zona(q, (q[0] + math.cos(ang) * 3, q[1] + math.sin(ang) * 3)):
                        candidatos.append((abs(_envolver(ang - (self.rumbo or 0.0))), ang, radio))   # el que menos obliga a girar
                if candidatos:
                    elegido = min(candidatos)
                    break
            if elegido is None:
                return False
            _, ang, radio = elegido
            probadas.append(ang)
            # 3 u más allá del borde y con poca tolerancia: con el punto justo en el borde «llegaba» sin caminar
            q = (pos[0] + math.cos(ang) * (radio + 3.0), pos[1] + math.sin(ang) * (radio + 3.0))
            self._ir_humano([q], 1.5, 25.0, permitir_zona=True)
            self.soltar_todo()
            p = self._leer_estable()
            if p is not None and not self._adentro(p):
                return True
            self._destrabar()
            p = self._leer_estable()
            if p is None:
                return False
            if not self._adentro(p):
                return True
            pos = p
        return False

    def _frenado(self, tolerancia: float) -> float:
        """Distancia al destino desde la que se frena a pulsos: la tolerancia más lo que se avanza mientras la lectura
        llega (la posición leída ya es vieja, ~1 s a 6 u/s) y se decide."""
        return tolerancia + max(self.velocidad, 1.0) * 2.2

    def _aproximar(self, destino: Punto, tolerancia: float, tiempo_max: float) -> str:
        """Último tramo a pulsos: suelta la W, lee y camina solo lo que falta (con margen). La lectura tarda ~1 s y a 6 u/s
        eso son 6 u de más: con la W apretada se pasaba de largo, chocaba con la roca y daba vueltas.
        'llego', 'abortado', 'sin_posicion', 'timeout' o 'trabado_directo'."""
        inicio, sin_avance, previa, pulso = self.reloj(), 0, None, None
        self.soltar_todo()
        for _ in range(12):
            if self.abortar():
                return "abortado"
            if self.reloj() - inicio > tiempo_max:
                return "timeout"
            self.dormir(0.15)
            p = self._leer_estable()
            if p is None:
                return "sin_posicion"
            if self.mapa:
                self.mapa.visitar(*p)
            if previa is not None and pulso:               # lo que avanzó el último pulso da el rumbo real
                mov = (p[0] - previa[0], p[1] - previa[1])
                if _norma(mov) < 1.0:
                    sin_avance += 1
                    if sin_avance >= 2:
                        return "trabado_directo"
                else:
                    sin_avance = 0
                    # La posición viene en enteros: en un pulso de 1 o 2 u el ángulo sale hasta 45° mal, y arrancaba torcido. Pesa
                    # según lo que avanzó (2 u, 10 %; 8 u, 64 %); el resto es el rumbo que ya se llevaba por los giros.
                    peso = 0.01 / (0.01 + 0.36 / (mov[0] ** 2 + mov[1] ** 2))
                    dif = _envolver(_angulo(mov) - self.rumbo)
                    self.rumbo = _angulo(mov) if abs(dif) > math.radians(75) else _envolver(self.rumbo + peso * dif)
                    self._t_rumbo = self.reloj()
            v = (destino[0] - p[0], destino[1] - p[1])
            dist = _norma(v)
            if dist <= tolerancia:
                return "llego"
            err = _envolver(_angulo(v) - self.rumbo)
            if abs(err) > math.radians(12):
                self._girar_marcha(err)
            pulso = min(0.8, max(0.2, 0.7 * (dist - tolerancia * 0.8) / max(self.velocidad, 1.0)))
            previa = p
            if not self._caminar_tiempo(pulso):
                return "abortado"
        return "trabado_directo"

    def _ir_guiado(self, destino: Punto, tolerancia: float, tiempo_max: float) -> str:
        """Camino despejado con Q/E: gira hacia el destino y camina con la W SIEMPRE apretada, corrigiendo el rumbo
        con toques cortos de Q/E (como se juega a mano), sin frenar. Lee la posición cada ~0,5 s solo para saber
        el rumbo real. Frena al llegar o apenas se aleja (se pasó de largo).
        'llego', 'abortado', 'sin_posicion', 'timeout' o 'trabado_directo'."""
        inicio = self.reloj()
        pos = self._leer_estable()
        if pos is None:
            return "sin_posicion"
        try:
            if self.rumbo is None or self.reloj() - self._t_rumbo > 15.0:      # rumbo viejo: un paso corto para medirlo
                if not self._caminar_tiempo(0.8):
                    return "abortado"
                self.dormir(0.15)
                b = self._leer_estable()
                if b is None:
                    return "sin_posicion"
                self._visitar_tramo(pos, b)
                if _norma((b[0] - pos[0], b[1] - pos[1])) < 2.0:
                    return "trabado_directo"
                self.rumbo, self._t_rumbo, pos = _angulo((b[0] - pos[0], b[1] - pos[1])), self.reloj(), b
            v = (destino[0] - pos[0], destino[1] - pos[1])
            mejor = _norma(v)
            if mejor <= tolerancia:
                return "llego"
            error = _envolver(_angulo(v) - self.rumbo)
            if abs(error) > math.radians(25):                  # un giro grande se hace parado, antes de arrancar
                self._girar_marcha(error)
            self._teclas({"w"})
            historia, sin_avance = [(self.reloj(), pos)], 0
            while True:
                if self.abortar():
                    return "abortado"
                if self.reloj() - inicio > tiempo_max:
                    return "timeout"
                self.dormir(0.5)
                p = self.leer() or self._leer_estable(4)
                if p is None:
                    return "sin_posicion"
                if self.mapa:
                    self.mapa.visitar(*p)
                historia.append((self.reloj(), p))
                historia = historia[-4:]
                if self.medir_imagen is not None:
                    try:
                        self.cambios_imagen = (self.cambios_imagen + [round(float(self.medir_imagen()), 2)])[-8:]
                    except Exception:
                        pass
                if self._quieta_la_imagen():
                    return "trabado_directo"
                dist = _norma((destino[0] - p[0], destino[1] - p[1]))
                if dist <= tolerancia:
                    return "llego"
                if dist > mejor + 2.5 and mejor <= tolerancia * 2.5:
                    return "llego"
                mejor = min(mejor, dist)
                if dist <= self._frenado(tolerancia):          # cerca: el resto, a pulsos, para no pasarse
                    return self._aproximar(destino, tolerancia, tiempo_max - (self.reloj() - inicio))
                t0, p0 = historia[0]
                if self.reloj() - t0 < 0.9:
                    continue
                mov = (p[0] - p0[0], p[1] - p0[1])
                if _norma(mov) < max(1.5, self.velocidad * (self.reloj() - t0) * 0.3):
                    sin_avance += 1
                    if sin_avance >= 2:
                        return "trabado_directo"
                    continue
                sin_avance = 0
                real = _angulo(mov)
                self.rumbo, self._t_rumbo = real, self.reloj()
                err = _envolver(_angulo((destino[0] - p[0], destino[1] - p[1])) - real)
                if abs(err) > math.radians(4) and dist > tolerancia * 1.5:
                    self._girar_marcha(max(-1.0, min(1.0, err)), con_w=True)          # un toque de Q/E sin soltar la W
                    historia = [(self.reloj(), p)]
        finally:
            self.soltar_todo()

    @staticmethod
    def _punto_adelantado(pos: Punto, ruta: List[Punto], i: int, ld: float) -> Punto:
        """El punto que está `ld` unidades por delante de `pos` siguiendo la ruta desde el waypoint `i`."""
        restante, actual = ld, pos
        for k in range(i, len(ruta)):
            seg = (ruta[k][0] - actual[0], ruta[k][1] - actual[1])
            largo = _norma(seg)
            if largo >= restante and largo > 0:
                f = restante / largo
                return (actual[0] + seg[0] * f, actual[1] + seg[1] * f)
            restante -= largo
            actual = ruta[k]
        return ruta[-1]

    def _ir_humano(self, ruta: List[Punto], tolerancia: float, tiempo_max: float, permitir_zona: bool = False) -> str:
        """Camina la ruta como una persona con el teclado: la W sigue apretada de punta a punta (también al pasar por
        los puntos intermedios) y el rumbo se corrige hacia un punto ADELANTADO de la ruta (pure pursuit), con una deriva
        suave y una zona muerta variable, no con giros exactos a intervalos fijos. A veces suelta la W un instante.
        'llego', 'abortado', 'sin_posicion', 'timeout', 'ruta_prohibida' o 'trabado_directo'."""
        inicio, destino = self.reloj(), ruta[-1]
        pos = self._leer_estable()
        if pos is None:
            return "sin_posicion"
        try:
            if self.rumbo is None or self.reloj() - self._t_rumbo > 15.0:      # rumbo viejo: un paso corto para medirlo
                if not self._caminar_tiempo(0.8):
                    return "abortado"
                self.dormir(0.15)
                b = self._leer_estable()
                if b is None:
                    return "sin_posicion"
                self._visitar_tramo(pos, b)
                if _norma((b[0] - pos[0], b[1] - pos[1])) < 2.0:
                    return "trabado_directo"
                self.rumbo, self._t_rumbo, pos = _angulo((b[0] - pos[0], b[1] - pos[1])), self.reloj(), b
            mejor = _norma((destino[0] - pos[0], destino[1] - pos[1]))
            if mejor <= tolerancia:
                return "llego"
            pos, estado = self._orientar(lambda p: self._meta(p, ruta), pos)         # gira, da un paso corto y verifica hacia dónde mira de verdad
            if estado != "ok":
                return estado
            self._teclas({"w"})
            historia, sin_avance, viento, i = [(self.reloj(), pos)], 0, 0.0, self._siguiente(pos, ruta, 0, tolerancia)
            s3, s5 = math.sqrt(3), math.sqrt(5)
            while True:
                if self.abortar():
                    return "abortado"
                if self.reloj() - inicio > tiempo_max:
                    return "timeout"
                if self.ceder is not None and self.reloj() - getattr(self, "_t_ceder", inicio) >= self.ceder_cada and self.alguien_espera():
                    self._t_ceder = self.reloj()
                    self._teclas(set())                        # el otro cliente espera para hacer su clic: sin teclas apretadas
                    self.ceder()
                    self._teclas({"w"})
                    historia = [(self.reloj(), historia[-1][1])]
                self.dormir(self.azar.uniform(0.3, 0.55))
                p = self.leer() or self._leer_estable(4)
                if p is None:
                    return "sin_posicion"
                if self.mapa:
                    self.mapa.visitar(*p)
                historia = (historia + [(self.reloj(), p)])[-4:]
                if self.medir_imagen is not None:
                    try:
                        self.cambios_imagen = (self.cambios_imagen + [round(float(self.medir_imagen()), 2)])[-8:]
                    except Exception:
                        pass
                if self._quieta_la_imagen():
                    return "trabado_directo"
                dist = _norma((destino[0] - p[0], destino[1] - p[1]))
                if dist <= tolerancia:
                    return "llego"
                if dist > mejor + 2.5 and mejor <= tolerancia * 2.5:
                    return "llego"
                mejor = min(mejor, dist)
                if dist <= self._frenado(tolerancia):          # cerca: el resto, a pulsos, para no pasarse
                    return self._aproximar(destino, tolerancia, tiempo_max - (self.reloj() - inicio))
                i = self._siguiente(p, ruta, i, tolerancia)    # pasó un punto intermedio: sigue sin frenar
                t0, p0 = historia[0]
                if self.reloj() - t0 < 0.8:
                    continue
                mov = (p[0] - p0[0], p[1] - p0[1])
                if _norma(mov) < max(1.5, self.velocidad * (self.reloj() - t0) * 0.3):
                    sin_avance += 1
                    if sin_avance >= 2:
                        return "trabado_directo"
                    continue
                sin_avance = 0
                real = _angulo(mov)
                self.rumbo, self._t_rumbo = real, self.reloj()
                medida = _norma(mov) / max(0.3, self.reloj() - t0)    # velocidad real con la W apretada, tramo recto
                if 0.3 * self.velocidad <= medida <= 3.0 * self.velocidad:
                    self.velocidad = 0.8 * self.velocidad + 0.2 * medida   # la calibración inicial puede salir al doble
                ld = min(max(self.velocidad * 0.9 + 4.0, 6.0), 24.0)
                objetivo = self._punto_adelantado(p, ruta, i, min(ld, dist))
                # Deriva del rumbo (la idea de WindMouse aplicada al ángulo): ruido suave que se apaga al llegar.
                amortiguar = min(1.0, dist / 14.0)
                viento = viento / s3 + self.azar.uniform(-1.0, 1.0) * self.viento_rad * amortiguar / s5
                if self.mapa and not self._despejado(p, objetivo, 5.0):
                    viento = 0.0                               # pegado a una zona la deriva no se usa: es lo que lo metía adentro
                apuntado = _envolver(_angulo((objetivo[0] - p[0], objetivo[1] - p[1])) + viento - real)
                if self.mapa and not permitir_zona:            # nunca hacia una zona prohibida (salvo para salir de una)
                    adelante = (p[0] + math.cos(real) * self.velocidad * 0.9, p[1] + math.sin(real) * self.velocidad * 0.9)
                    zona = self.ruta_cruza_zona(p, adelante)
                    if zona:
                        self.avisar(f"Me frené: el próximo tramo entra en «{zona}».")
                        return "ruta_prohibida"
                if abs(apuntado) > math.radians(70):           # muy desviado: corregir andando es un círculo de 15 u. Frena y se orienta
                    self._teclas(set())
                    p, estado = self._orientar(lambda q: self._meta(q, ruta[i:]), p)
                    if estado != "ok":
                        return estado
                    self._teclas({"w"})
                    historia = [(self.reloj(), p)]
                elif abs(apuntado) > math.radians(self.azar.uniform(2.5, 6.0)) and dist > tolerancia * 1.5:
                    self._girar_marcha(max(-0.7, min(0.7, apuntado)), con_w=True)
                    historia = [(self.reloj(), p)]
                elif dist > tolerancia * 3 and self.azar.random() < self.hesitacion:
                    self._teclas(set())                        # un respiro: suelta la W un instante
                    self.dormir(self.azar.uniform(0.08, 0.3))
                    self._teclas({"w"})
                    historia = [(self.reloj(), p)]
        finally:
            self.soltar_todo()

    @staticmethod
    def _siguiente(p: Punto, ruta: List[Punto], i: int, tolerancia: float = 6.0) -> int:
        """El punto de la ruta al que hay que apuntar: se saltan los que ya pasó, por cerca o porque quedaron atrás."""
        while i < len(ruta) - 1:
            a, b = ruta[i], ruta[i + 1]
            atras = (p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1]) > 0
            cerca = _norma((a[0] - p[0], a[1] - p[1]))
            if cerca > max(tolerancia, 6.0) and not (atras and cerca <= 12.0):
                break
            i += 1
        return i

    def _meta(self, p: Punto, ruta: List[Punto]) -> Punto:
        """Hacia dónde mirar antes de arrancar: 12 u adelante por la ruta. A 4 u, el paso corto lo pasaba de largo y daba la vuelta."""
        i = self._siguiente(p, ruta, 0)
        meta = self._punto_adelantado(p, ruta, i, 12.0)
        return ruta[i] if self.ruta_cruza_zona(p, meta) else meta

    def _orientar(self, meta: Callable[[Punto], Punto], pos: Punto, tolerancia_grados: float = 20.0, intentos: int = 3) -> Tuple[Optional[Punto], str]:
        """Deja al personaje mirando hacia `meta(pos)` ANTES de arrancar la marcha larga. Gira lo que dice la calibración, da un
        paso corto, mide hacia dónde mira de verdad (por cuánto se movió) y, si falta, corrige. De paso aprende la tasa real
        de giro: la calibrada puede estar al doble o a la mitad (se midió de 39 a 96 °/s), y con la tasa mal el giro
        a ciegas lo mandaba 70° desviado contra un pilar. Devuelve (posición, estado): 'ok', 'abortado', 'sin_posicion'
        o 'trabado_directo' (el paso corto no lo movió)."""
        for _ in range(intentos):
            hacia = meta(pos)
            error = _envolver(_angulo((hacia[0] - pos[0], hacia[1] - pos[1])) - self.rumbo)
            if abs(error) <= math.radians(tolerancia_grados):
                break
            antes = self.rumbo
            self._girar_marcha(error)
            if not self._caminar_tiempo(0.7):
                return pos, "abortado"
            self.dormir(0.15)
            b = self._leer_estable()
            if b is None:
                return None, "sin_posicion"
            self._visitar_tramo(pos, b)
            if _norma((b[0] - pos[0], b[1] - pos[1])) < 2.0:
                return pos, "trabado_directo"
            real = _angulo((b[0] - pos[0], b[1] - pos[1]))
            hecho = _envolver(real - antes)                     # lo que giró de verdad con lo que se pidió
            # contra lo que se mandó girar, no contra lo que faltaba: un giro cortado por GIRO_MAX no es que gire más lento
            ratio = hecho / math.copysign(min(abs(error), GIRO_MAX * abs(self.giro_marcha)), error)
            # con la tasa medida por imagen no se aprende de un paso corto: la posición en enteros la estropeaba (50 °/s pasaban a 30)
            if self.medir_giro is None and abs(error) >= 0.3 and 0.25 <= ratio <= 3.0 and self.giro_marcha:
                self.giro_marcha *= 1.0 + 0.6 * (ratio - 1.0)   # acerca la tasa a la real sin tirarse de un golpe
            self.rumbo, self._t_rumbo, pos = real, self.reloj(), b
        return pos, "ok"

    def _visitar_tramo(self, a: Punto, b: Punto) -> None:
        """Marca como pisadas las celdas del tramo recto a→b (entre dos lecturas no se lee nada)."""
        if not self.mapa:
            return
        largo = _norma((b[0] - a[0], b[1] - a[1]))
        for i in range(int(largo // 2) + 2):
            t = min(1.0, i * 2.0 / largo) if largo else 1.0
            self.mapa.visitar(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    def _caminar_tiempo(self, segundos: float) -> bool:
        """Mantiene la W `segundos` sin leer nada (mirando solo si lo mandan a frenar). False si abortaron."""
        self._teclas({"w"})
        try:
            falta = segundos
            while falta > 1e-6:
                if self.abortar():
                    return False
                paso = min(0.5, falta)
                self.dormir(paso)
                falta -= paso
        finally:
            self.soltar_todo()
        return True

    def _ir_directo(self, destino: Punto, tolerancia: float, tiempo_max: float, rondas: int = 4) -> str:
        """Camino despejado: la ruta se calcula ANTES de moverse y se recorre sin medir todo el tiempo.

        Con la posición actual y el destino saca el rumbo y cuánto caminar (distancia / velocidad calibrada),
        gira una vez y camina con la W sostenida, midiendo la posición UNA vez por tramo: el primero es corto (un
        giro nunca es exacto), el resto es el camino que falta. Si quedó lejos, un tramo de corrección con la velocidad ya medida; si quedó cerca, termina (no gira ni vuelve).
        'llego', 'abortado', 'sin_posicion', 'timeout' o 'trabado_directo' (no avanzó: lo resuelve `_ir_recto`)."""
        inicio = self.reloj()
        pos = self._leer_estable()
        if pos is None:
            return "sin_posicion"
        cerca = tolerancia * 1.5                                # después del 1.er tramo, a esto o menos se da por llegado
        for ronda in range(rondas):
            v = (destino[0] - pos[0], destino[1] - pos[1])
            dist = _norma(v)
            if dist <= tolerancia or (ronda > 0 and dist <= cerca):
                return "llego"
            if self.reloj() - inicio > tiempo_max:
                return "timeout"
            if self.ceder is not None and ronda > 0:
                self.ceder()                                    # entre tramos (sin teclas): el otro cliente puede hacer su clic
            if self.rumbo is None or self.reloj() - self._t_rumbo > 15.0:      # rumbo viejo: se mide con un paso corto
                if not self._caminar_tiempo(0.8):
                    return "abortado"
                self.dormir(0.15)
                b = self._leer_estable()
                if b is None:
                    return "sin_posicion"
                self._visitar_tramo(pos, b)
                mov = (b[0] - pos[0], b[1] - pos[1])
                if _norma(mov) < 2.0:
                    return "trabado_directo"
                self.rumbo, self._t_rumbo, pos = _angulo(mov), self.reloj(), b
                v = (destino[0] - pos[0], destino[1] - pos[1])
                dist = _norma(v)
                if dist <= tolerancia:
                    return "llego"
            rumbo_buscado = _angulo(v)
            error = _envolver(rumbo_buscado - self.rumbo)
            rumbo_previo, giro_pedido = self.rumbo, 0.0
            if abs(error) > math.radians(3):
                self._girar(error)
                giro_pedido = error
            tiempo = min(12.0, max(0.4, (dist - (0 if ronda == 0 else tolerancia * 0.5)) / self.velocidad))
            if ronda == 0 and dist > 25:
                tiempo *= 0.35        # el giro nunca es exacto: un primer tramo corto, se mide una vez y se reapunta
            if not self._caminar_tiempo(tiempo):
                return "abortado"
            self.dormir(0.2)
            nueva = self._leer_estable()
            if nueva is None:
                return "sin_posicion"
            self._visitar_tramo(pos, nueva)
            mov = (nueva[0] - pos[0], nueva[1] - pos[1])
            hecho = _norma(mov)
            if hecho < max(2.0, self.velocidad * tiempo * 0.3):
                return "trabado_directo"
            real = _angulo(mov)
            if abs(giro_pedido) > math.radians(25):             # cuánto giró de verdad vs. cuánto se pidió: se aprende
                ratios = [(_envolver(real - rumbo_previo) + k * 2 * math.pi) / giro_pedido for k in (-1, 0, 1)]
                ratios = [r for r in ratios if 0.5 <= r <= 2.0]
                if ratios:
                    self.giro_d *= min(ratios, key=lambda r: abs(r - 1))
            self.rumbo, self._t_rumbo = real, self.reloj()                  # el rumbo real, medido
            self.velocidad = 0.5 * self.velocidad + 0.5 * hecho / (tiempo + 0.2)
            pos = nueva
        return "llego" if _norma((destino[0] - pos[0], destino[1] - pos[1])) <= cerca else "trabado_directo"

    def _ir_recto(self, destino: Punto, tolerancia: float = 6.0, tiempo_max: float = 90.0, max_trabas: int = 4) -> str:
        """Camina en línea recta hasta `destino`, corrigiendo el rumbo; no rodea zonas (eso es `ir_a`)."""
        pos = self._leer_estable()
        if pos is None:
            return "sin_posicion"
        zona = self.ruta_cruza_zona(pos, destino)
        if zona:
            self.avisar(f"La ruta recta cruza «{zona}»: no salgo.")
            return "ruta_prohibida"
        if (self.velocidad > 0 and _norma((destino[0] - pos[0], destino[1] - pos[1])) > tolerancia + 3
                and self._despejado(pos, destino) and not self._hay_alguien_cerca()):
            if self.teclas_marcha and self.giro_marcha:
                r = (self._ir_humano([destino], tolerancia, tiempo_max) if self.humano
                     else self._ir_guiado(destino, tolerancia, tiempo_max))
            else:
                r = self._ir_directo(destino, tolerancia, tiempo_max)
            if r != "trabado_directo":
                return r
            self.avisar("El camino directo no avanza: sigo con el modo de corrección.")
        inicio, trabas, esperas = self.reloj(), 0, 0
        try:
            while True:
                if self.abortar():
                    return "abortado"
                if self.reloj() - inicio > tiempo_max:
                    return "timeout"
                pos = self._leer_estable(8)
                if pos is None:
                    return "sin_posicion"
                if self.mapa:
                    self.mapa.visitar(*pos)
                v = (destino[0] - pos[0], destino[1] - pos[1])
                dist = _norma(v)
                if dist <= tolerancia:
                    return "llego"
                u = (v[0] / dist, v[1] / dist)
                seg = 0.9 if dist > 30 else 0.5
                # camino despejado: tramos largos con la W sostenida (menos frena-arranca, más natural)
                libre = (self.velocidad > 0 and dist > 14 and self._despejado(pos, destino)
                         and not self._hay_alguien_cerca())
                if libre:
                    seg = min(4.0, max(0.9, (dist - tolerancia) / self.velocidad * 0.85))
                zona = self.ruta_cruza_zona(pos, (pos[0] + u[0] * self.velocidad * (seg + 0.3),
                                                  pos[1] + u[1] * self.velocidad * (seg + 0.3)))
                if zona:
                    self.avisar(f"Me frené: el próximo tramo entra en «{zona}».")
                    return "ruta_prohibida"
                error = _envolver(_angulo(v) - self.rumbo)
                rumbo_previo, pedido = self.rumbo, 0.0
                if abs(error) > math.radians(6 if libre else 14):
                    self._girar(error)
                    pedido = error
                r = self._avanzar(seg)
                if r is None or r[1] is None:
                    return "sin_posicion"
                mov = (r[1][0] - r[0][0], r[1][1] - r[0][1])
                if _norma(mov) >= max(1.5, self.velocidad * seg * 0.3):
                    real = _angulo(mov)
                    if abs(pedido) > math.radians(20):    # cuánto giró de verdad vs. cuánto se pidió: se aprende
                        # (parado gira distinto que caminando: con la velocidad medida al revés daba vueltas alrededor del destino)
                        ratios = [(_envolver(real - rumbo_previo) + k * 2 * math.pi) / pedido for k in (-1, 0, 1)]
                        ratios = [x for x in ratios if 0.3 <= x <= 4.0]
                        if ratios:
                            self.giro_d *= min(ratios, key=lambda x: abs(x - 1))
                    self.rumbo, self._t_rumbo = real, self.reloj()          # rumbo real, medido
                    continue
                if self._hay_alguien_cerca():
                    esperas += 1
                    self.avisar(f"Trabado por mob en {pos} ({esperas}/{self.max_esperas_mob}): no marco bloqueo, espero y reintento.")
                    if esperas >= self.max_esperas_mob:
                        return "trabado_por_mob"
                    self.dormir(self.espera_mob)
                    continue
                trabas += 1
                if self.mapa:
                    self.mapa.bloquear(pos[0] + u[0] * 6, pos[1] + u[1] * 6)
                self.avisar(f"Trabado en {pos} ({trabas}/{max_trabas}): giro y rodeo.")
                if trabas >= max_trabas:
                    return "trabado"
                self._girar(math.radians(75) * (1 if trabas % 2 else -1))
                self._mantener({"w"}, 1.0)
        finally:
            self.soltar_todo()
