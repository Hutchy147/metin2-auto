"""Sondeo del terreno: camina en línea recta a puntos todavía no pisados y anota dónde se traba.

El mapa de zonas prohibidas salió de una imagen pintada a mano (aproximada). Esto lo mide con el personaje: para
cada punto de una grilla que el mapa no sabe si se pisa, camina derecho (sin esquivar zonas), lee dónde quedó y, si
no llegó, anota el choque (posición, dirección en que empujaba, captura). Con esos choques más el video se redibujan
las zonas con exactitud.

Salida en `mapas/sondeo/<fecha>/`:
  pasos.csv       un renglón por punto: hora (unix), destino, dónde empezó y terminó, resultado, mobs cerca
  obstaculos.csv  un renglón por choque: dónde quedó, hacia dónde empujaba y la celda estimada del obstáculo
  caso_N.png      captura del juego en cada choque
  estado.json     avance (se lee desde afuera para saber cómo va)

Seguridad: nunca camina cerca de un portal (zonas `portal*`: teletransportan) y se corta si la posición salta de golpe.
"""
import csv
import json
import math
import os
import time
from typing import Callable, List, Optional, Tuple

Punto = Tuple[float, float]
PREFIJOS_PELIGRO = ("portal",)
MARGEN_PELIGRO = 12.0          # unidades que se guardan de un portal, al apuntar y por el camino
MISMO_LUGAR = 12.0              # unidades (una celda): dos fallos tan juntos son el mismo choque (deslizarse por un muro no es movimiento)
AVANCE_MIN = 12.0               # unidades que tiene que acercarse al destino para no contar como choque
LATERAL = 10.0                  # unidades del paso al costado que se prueba antes de dar un choque por real
ZONA_CHOQUE = 30.0              # unidades: no se prueban puntos tan cerca de un lugar donde ya se chocó (acantilado/muro conocido)
PROFUNDIDAD_MURO = 36.0         # unidades más allá del destino fallido que se descartan (cono de 37°)
TIEMPO_LATERAL = 10.0           # segundos máximos para cada tramo del desvío
REPETIDOS_PARA_ESCAPAR = 2     # fallos repetidos en el mismo lugar antes de intentar liberarse
MAX_ESCAPES = 4                # escapes seguidos sin llegar a ningún punto: se corta
SALTO_TELEPORT = 45.0          # unidades de salto entre dos lecturas que no puede ser caminando


def _dentro(poligono, x: float, y: float) -> bool:
    d, j = False, len(poligono) - 1
    for i, (xi, yi) in enumerate(poligono):
        xj, yj = poligono[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            d = not d
        j = i
    return d


def _cerca_de_poligono(poligono, x: float, y: float, margen: float) -> bool:
    if _dentro(poligono, x, y):
        return True
    n = len(poligono)
    for i in range(n):
        (ax, ay), (bx, by) = poligono[i], poligono[(i + 1) % n]
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L))
        if math.hypot(x - (ax + t * dx), y - (ay + t * dy)) <= margen:
            return True
    return False


def zonas_peligrosas(mapa) -> List[list]:
    return [p for n, p in mapa.zonas.items() if n.startswith(PREFIJOS_PELIGRO)]


def pasa_por_peligro(mapa, a: Punto, b: Punto, margen: float = MARGEN_PELIGRO) -> bool:
    """¿El tramo a→b toca (a menos de `margen`) una zona de portal?"""
    zonas = zonas_peligrosas(mapa)
    if not zonas:
        return False
    largo = math.hypot(b[0] - a[0], b[1] - a[1])
    for i in range(int(largo // 2) + 2):
        t = min(1.0, i * 2.0 / largo) if largo else 0.0
        x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        if any(_cerca_de_poligono(z, x, y, margen) for z in zonas):
            return True
    return False


def objetivos(mapa, paso: int = 12, margen: int = 12) -> List[Punto]:
    """Puntos de una grilla sobre el mapa conocido que el mapa todavía no sabe si se pisan (ni caminados ni portal)."""
    pts = [(c[0] * mapa.celda, c[1] * mapa.celda) for c in mapa.celdas]
    if len(mapa.contorno) >= 3:
        pts += list(mapa.contorno)
    if not pts:
        return []
    x0, x1 = min(p[0] for p in pts) - margen, max(p[0] for p in pts) + margen
    y0, y1 = min(p[1] for p in pts) - margen, max(p[1] for p in pts) + margen
    zonas = zonas_peligrosas(mapa)
    out = []
    y = y0
    while y <= y1:
        x = x0
        while x <= x1:
            pisable = mapa.celdas.get((int(x // mapa.celda), int(y // mapa.celda))) == "p"
            if not pisable and not any(_cerca_de_poligono(z, x, y, MARGEN_PELIGRO) for z in zonas):
                out.append((float(x), float(y)))
            x += paso
        y += paso
    return out


def cargar_probados(carpeta: str, filas: Optional[int] = None) -> List[Punto]:
    """Destinos ya probados en una corrida anterior (`pasos.csv`), solo las primeras `filas` si se indica."""
    ruta = os.path.join(carpeta, "pasos.csv")
    if not os.path.exists(ruta):
        return []
    with open(ruta, newline="", encoding="utf-8") as f:
        filas_csv = list(csv.DictReader(f))[:filas]
    return [(float(r["dest_x"]), float(r["dest_y"])) for r in filas_csv]


def cargar_choques(carpeta: str, filas: Optional[int] = None) -> List[Punto]:
    """Dónde terminó cada punto que NO se alcanzó en una corrida anterior (los lugares donde ya hay un muro o acantilado)."""
    ruta = os.path.join(carpeta, "pasos.csv")
    if not os.path.exists(ruta):
        return []
    with open(ruta, newline="", encoding="utf-8") as f:
        filas_csv = list(csv.DictReader(f))[:filas]
    return [(float(r["fin_x"]), float(r["fin_y"])) for r in filas_csv
            if r.get("fin_x") and r.get("resultado") not in ("llego", "salto", "portal_cerca")]


def siguiente(pendientes: List[Punto], desde: Punto) -> Optional[Punto]:
    return min(pendientes, key=lambda p: math.hypot(p[0] - desde[0], p[1] - desde[1])) if pendientes else None


class Sondeo:
    def __init__(self, camino, mapa, carpeta: str, avisar: Callable[[str], None] = print,
                 abortar: Callable[[], bool] = lambda: False, captura: Optional[Callable[[str], None]] = None,
                 hay_mobs: Optional[Callable[[], bool]] = None, reloj: Callable[[], float] = time.time,
                 paso: int = 12, tiempo_punto: float = 25.0, tolerancia: float = 4.0, max_sin_posicion: int = 5,
                 probados: Optional[List[Punto]] = None, choques_previos: Optional[List[Punto]] = None) -> None:
        self.probados = set(probados or [])
        self.zonas_choque: List[Punto] = list(choques_previos or [])
        self.camino, self.mapa, self.carpeta = camino, mapa, carpeta
        self.avisar, self.abortar, self.captura, self.hay_mobs, self.reloj = avisar, abortar, captura, hay_mobs, reloj
        self.paso, self.tiempo_punto, self.tolerancia, self.max_sin_posicion = paso, tiempo_punto, tolerancia, max_sin_posicion
        self.hechos = 0
        self.choques = 0
        self.escapes = 0
        self.descartados = 0
        self.motivo_fin = ""
        os.makedirs(carpeta, exist_ok=True)

    # -- archivos ----------------------------------------------------------------
    def _csv(self, nombre: str, cabecera: List[str], fila: list) -> None:
        ruta = os.path.join(self.carpeta, nombre)
        nuevo = not os.path.exists(ruta)
        with open(ruta, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if nuevo:
                w.writerow(cabecera)
            w.writerow(fila)

    def _estado(self, total: int, pos, fin: bool = False) -> None:
        with open(os.path.join(self.carpeta, "estado.json"), "w", encoding="utf-8") as f:
            json.dump({"hechos": self.hechos, "total": total, "choques": self.choques, "pos": pos, "t": self.reloj(),
                       "fin": fin, "motivo": self.motivo_fin}, f)

    # -- el sondeo -----------------------------------------------------------------
    def correr(self) -> str:
        pend = [p for p in objetivos(self.mapa, self.paso)
                if not any(math.hypot(p[0] - q[0], p[1] - q[1]) < self.paso / 2 for q in self.probados)]
        total = len(pend)
        self.avisar(f"Sondeo: {total} puntos por probar (grilla de {self.paso} u).")
        sin_pos = 0
        pos = self.camino._leer_estable()
        ult, repet, reintentados, diferidos, lado = None, 0, set(), [], 1
        while (pend or diferidos) and not self.abortar():
            if not pend:
                pend, diferidos = diferidos, []          # al final se reintentan los que se saltearon
                self.avisar(f"Sondeo: reintento {len(pend)} puntos salteados.")
            if pos is None:
                sin_pos += 1
                if sin_pos >= self.max_sin_posicion:
                    return self._fin(total, pos, "sin_posicion")
                self.camino.dormir(1.0)
                pos = self.camino._leer_estable()
                continue
            sin_pos = 0
            libres = [q for q in pend if not any(math.hypot(q[0] - c[0], q[1] - c[1]) <= ZONA_CHOQUE for c in self.zonas_choque)]
            self.descartados += len(pend) - len(libres)
            pend = libres
            if not pend and not diferidos:
                break
            if not pend:
                continue
            destino = siguiente(pend, pos)
            pend.remove(destino)
            if pasa_por_peligro(self.mapa, pos, destino):
                self._csv("pasos.csv", CAB_PASOS, [round(self.reloj(), 1), *map(round, destino), *pos, "", "", "portal_cerca", 0, False])
                continue
            t0 = self.reloj()
            r = self.camino._ir_directo(destino, self.tolerancia, self.tiempo_punto)
            self.camino.soltar_todo()
            self.camino.dormir(0.4)
            fin = self.camino._leer_estable()
            mobs = bool(self.hay_mobs and self.hay_mobs())
            self.hechos += 1
            if fin is not None and math.hypot(fin[0] - pos[0], fin[1] - pos[1]) > SALTO_TELEPORT and r != "llego" and \
                    math.hypot(fin[0] - destino[0], fin[1] - destino[1]) > SALTO_TELEPORT:
                self._csv("pasos.csv", CAB_PASOS, [round(t0, 1), *map(round, destino), *pos, *fin, "salto", round(self.reloj() - t0, 1), mobs])
                return self._fin(total, fin, "salto_de_posicion")
            llego = fin is not None and math.hypot(fin[0] - destino[0], fin[1] - destino[1]) <= self.tolerancia * 1.6
            self._csv("pasos.csv", CAB_PASOS, [round(t0, 1), *map(round, destino), *pos, *(fin or ("", "")),
                                               "llego" if llego else r, round(self.reloj() - t0, 1), mobs])
            if fin is not None and not llego and r not in ("abortado", "sin_posicion"):
                # Atasco: varios fallos seguidos desde el mismo lugar no son obstáculos nuevos, es el personaje clavado.
                avance = math.hypot(pos[0] - destino[0], pos[1] - destino[1]) - math.hypot(fin[0] - destino[0], fin[1] - destino[1])
                repet = repet + 1 if ult is not None and math.hypot(fin[0] - ult[0], fin[1] - ult[1]) <= MISMO_LUGAR else 0
                ult = fin
                if repet == 0:
                    lado = -lado
                    if avance < AVANCE_MIN and self._lateral(fin, destino, lado):
                        self.avisar(f"Sondeo: en {tuple(fin)} era un enganche, no un muro: pasó de costado.")
                        self.escapes = 0
                        repet, ult = 0, None
                        pos = self.camino._leer_estable() or fin
                        self.mapa.visitar(int(pos[0]), int(pos[1]))
                        self._estado(total, pos)
                        continue
                    self._choque(fin, destino, r, mobs)
                self.zonas_choque.append(fin)
                if avance < AVANCE_MIN:
                    tras = self._tras_el_muro(pend, fin, destino)
                    if tras:
                        pend = [q for q in pend if q not in tras]
                        self.descartados += len(tras)
                        self.avisar(f"Sondeo: {len(tras)} puntos quedan del otro lado del muro en {tuple(fin)}: los descarto.")
                if destino not in reintentados and repet >= 1:
                    reintentados.add(destino)
                    diferidos.append(destino)                # se saltea y se prueba al final, ya liberado
                self._retroceder(fin)                        # sale del choque y mide hacia dónde quedó mirando
                if repet >= REPETIDOS_PARA_ESCAPAR:
                    self.escapes += 1
                    self.avisar(f"Sondeo: clavado en {tuple(fin)} ({repet + 1} fallos seguidos): intento liberarme ({self.escapes}).")
                    if self.escapes > MAX_ESCAPES:
                        return self._fin(total, fin, "atascado")
                    cerca = [q for q in pend if math.hypot(q[0] - fin[0], q[1] - fin[1]) <= self.paso * 2]
                    if cerca:                                # lo vecino casi seguro falla igual: se deja para el final
                        diferidos.extend(cerca)
                        pend = [q for q in pend if q not in cerca]
                    self._retroceder(fin, 2.2)
                    self.camino.liberar(8)
                    repet = 1                                # `ult` queda: si sigue ahí, no se anota otra vez
                fin = self.camino._leer_estable() or fin
            elif llego:
                repet, ult = 0, None
                self.escapes = 0

            if fin is not None:
                self.mapa.visitar(int(fin[0]), int(fin[1]))
            pos = fin or self.camino._leer_estable()
            self._estado(total, pos)
        return self._fin(total, pos, "abortado" if self.abortar() else "terminado")

    def _tras_el_muro(self, pend: List[Punto], fin: Punto, destino: Punto) -> List[Punto]:
        """Pendientes en el cono que empuja el personaje, hasta PROFUNDIDAD_MURO: están del otro lado del muro y probarlos
        solo gasta escapes (el sondeo se quedaba empujando contra el mismo muro punto tras punto)."""
        dx, dy = destino[0] - fin[0], destino[1] - fin[1]
        L = math.hypot(dx, dy) or 1.0
        dx, dy = dx / L, dy / L
        out = []
        for q in pend:
            vx, vy = q[0] - fin[0], q[1] - fin[1]
            d = math.hypot(vx, vy)
            if 0 < d <= L + PROFUNDIDAD_MURO and (vx * dx + vy * dy) / d >= 0.8:
                out.append(q)
        return out

    def _lateral(self, fin: Punto, destino: Punto, lado: int) -> bool:
        """Se corre de costado y vuelve a apuntar al destino. Si llega, el choque era un enganche y no un muro."""
        dx, dy = destino[0] - fin[0], destino[1] - fin[1]
        L = math.hypot(dx, dy) or 1.0
        lat = (fin[0] - dy / L * LATERAL * lado, fin[1] + dx / L * LATERAL * lado)
        if pasa_por_peligro(self.mapa, fin, lat) or pasa_por_peligro(self.mapa, lat, destino):
            return False
        try:
            self.camino._ir_directo(lat, self.tolerancia, TIEMPO_LATERAL)
            self.camino.soltar_todo()
            r = self.camino._ir_directo(destino, self.tolerancia, min(TIEMPO_LATERAL, self.tiempo_punto))
            self.camino.soltar_todo()
            self.camino.dormir(0.4)
            f2 = self.camino._leer_estable()
        except Exception:
            return False
        return f2 is not None and math.hypot(f2[0] - destino[0], f2[1] - destino[1]) <= self.tolerancia * 1.6

    def _retroceder(self, antes: Optional[Punto], segundos: float = 1.5) -> None:
        """Camina hacia atrás para salir del choque. Retroceder no gira al personaje, así que el movimiento da hacia dónde
        mira: el rumbo queda medido y fresco (si no, al siguiente punto el primer paso de prueba va de nuevo contra la pared)."""
        self.camino._mantener({"s"}, segundos)
        self.camino.soltar_todo()
        self.camino.dormir(0.3)
        despues = self.camino._leer_estable()
        if antes is not None and despues is not None and math.hypot(despues[0] - antes[0], despues[1] - antes[1]) >= 2.0:
            self.camino.rumbo = math.atan2(antes[1] - despues[1], antes[0] - despues[0])
            self.camino._t_rumbo = getattr(self.camino, "reloj", time.monotonic)()

    def _choque(self, fin: Punto, destino: Punto, r: str, mobs: bool) -> None:
        dx, dy = destino[0] - fin[0], destino[1] - fin[1]
        L = math.hypot(dx, dy) or 1.0
        dx, dy = dx / L, dy / L
        bx, by = fin[0] + dx * 3.0, fin[1] + dy * 3.0
        self.choques += 1
        self._csv("obstaculos.csv", CAB_OBST, [round(self.reloj(), 1), *fin, round(dx, 3), round(dy, 3), round(bx, 1), round(by, 1), r, mobs])
        if self.captura:
            try:
                self.captura(os.path.join(self.carpeta, f"caso_{self.choques}.png"))
            except Exception:
                pass
        self.avisar(f"Sondeo: choque #{self.choques} en {tuple(fin)} empujando hacia ({dx:+.2f}, {dy:+.2f}); {r}{', con mobs' if mobs else ''}.")

    def _fin(self, total: int, pos, motivo: str) -> str:
        self.motivo_fin = motivo
        self._estado(total, pos, fin=True)
        self.avisar(f"Sondeo terminado: {motivo}. {self.hechos} puntos, {self.choques} choques.")
        return motivo


CAB_PASOS = ["t", "dest_x", "dest_y", "ini_x", "ini_y", "fin_x", "fin_y", "resultado", "seg", "mobs"]
CAB_OBST = ["t", "x", "y", "dir_x", "dir_y", "obst_x", "obst_y", "resultado", "mobs"]
