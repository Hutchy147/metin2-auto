"""Mapa de terreno por celdas, armado con las posiciones que lee el minimapa.

Cada celda (CELDA×CELDA unidades del juego) está en uno de estos estados:
- desconocida: no se pasó por ahí (no significa bloqueada).
- pisable: el personaje estuvo ahí.
- bloqueada: se marcó a mano (zona prohibida) o el bot se trabó ahí.
Las zonas prohibidas son polígonos con nombre: portales, bordes, bajadas.
"""
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

CELDA = 4
PISABLE, BLOQUEADA = "p", "b"
APROXIMADAS = "marca_"   # prefijo de las zonas importadas de una imagen pintada a mano


def celda_de(x: float, y: float, tam: int = CELDA) -> Tuple[int, int]:
    return int(x // tam), int(y // tam)


def _dentro(poligono: List[Tuple[int, int]], x: float, y: float) -> bool:
    d = False
    j = len(poligono) - 1
    for i, (xi, yi) in enumerate(poligono):
        xj, yj = poligono[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            d = not d
        j = i
    return d


class Mapa:
    def __init__(self, nombre: str, celda: int = CELDA) -> None:
        self.nombre = nombre
        self.celda = celda
        self.celdas: Dict[Tuple[int, int], str] = {}
        self.zonas: Dict[str, List[Tuple[int, int]]] = {}
        self.pendiente: List[Tuple[int, int]] = []   # vértices de la zona en curso
        self.contorno: List[Tuple[int, int]] = []    # borde exterior del mapa (polígono cerrado)

    def visitar(self, x: int, y: int) -> bool:
        """Marca pisable. Devuelve True si la celda era nueva."""
        c = celda_de(x, y, self.celda)
        if self.celdas.get(c) == PISABLE:
            return False
        self.celdas[c] = PISABLE
        return True

    def bloquear(self, x: int, y: int) -> None:
        self.celdas[celda_de(x, y, self.celda)] = BLOQUEADA

    def marcar_vertice(self, x: int, y: int) -> int:
        self.pendiente.append((x, y))
        return len(self.pendiente)

    def cerrar_zona(self, nombre: Optional[str] = None) -> Optional[str]:
        """Cierra la zona prohibida en curso. Hace falta al menos 3 vértices."""
        if len(self.pendiente) < 3:
            return None
        nombre = nombre or self.nombre_libre("zona")
        self.zonas[nombre] = list(self.pendiente)
        self.pendiente = []
        return nombre

    def nombre_libre(self, base: str = "zona") -> str:
        """`base_1`, `base_2`… el primero que no esté usado (sirve aunque se hayan borrado zonas)."""
        n = 1
        while f"{base}_{n}" in self.zonas:
            n += 1
        return f"{base}_{n}"

    def agregar_zona(self, poligono: List[Tuple[int, int]], nombre: Optional[str] = None) -> Optional[str]:
        """Agrega una zona prohibida ya dibujada. None si tiene menos de 3 vértices."""
        if len(poligono) < 3:
            return None
        nombre = nombre or self.nombre_libre("zona_dibujada")
        self.zonas[nombre] = [(int(x), int(y)) for x, y in poligono]
        return nombre

    def borrar_zona(self, nombre: str) -> bool:
        return self.zonas.pop(nombre, None) is not None

    def cancelar_zona(self) -> None:
        self.pendiente = []

    def en_zona_prohibida(self, x: float, y: float, estricto: bool = False) -> Optional[str]:
        """Nombre de la zona prohibida que contiene el punto, o None.

        Las zonas `marca_*` salen de una imagen pintada a mano (aproximadas): ahí lo ya caminado manda, una celda
        pisada dentro de ellas no cuenta como prohibida. Las demás (portal, escalera, las dibujadas en el visor)
        son exactas y valen siempre. Con `estricto` (al planificar una ruta) las `marca_*` valen también donde se pisó:
        la ruta nunca cruza una línea roja; lo pisado solo sirve para saber dónde estoy.
        """
        pisada = self.celdas.get(celda_de(x, y, self.celda)) == PISABLE
        for n, poli in self.zonas.items():
            if _dentro(poli, x, y) and not (pisada and not estricto and n.startswith(APROXIMADAS)):
                return n
        return None

    def estado(self, x: int, y: int) -> str:
        """'prohibida', 'bloqueada', 'pisable' o 'desconocida'."""
        if self.en_zona_prohibida(x, y):
            return "prohibida"
        e = self.celdas.get(celda_de(x, y, self.celda))
        return {PISABLE: "pisable", BLOQUEADA: "bloqueada"}.get(e, "desconocida")

    def en_contorno(self, x: float, y: float) -> bool:
        return len(self.contorno) >= 3 and _dentro(self.contorno, x, y)

    def interior_pendiente(self) -> List[Tuple[int, int]]:
        """Centros de las celdas dentro del contorno que todavía no se pisaron ni están prohibidas/bloqueadas."""
        if len(self.contorno) < 3:
            return []
        xs = [p[0] for p in self.contorno]
        ys = [p[1] for p in self.contorno]
        out = []
        for cy in range(int(min(ys) // self.celda), int(max(ys) // self.celda) + 1):
            for cx in range(int(min(xs) // self.celda), int(max(xs) // self.celda) + 1):
                x, y = cx * self.celda + self.celda // 2, cy * self.celda + self.celda // 2
                if (cx, cy) not in self.celdas and self.en_contorno(x, y) and not self.en_zona_prohibida(x, y):
                    out.append((x, y))
        return out

    def resumen(self) -> str:
        p = sum(1 for v in self.celdas.values() if v == PISABLE)
        b = sum(1 for v in self.celdas.values() if v == BLOQUEADA)
        extra = f", contorno de {len(self.contorno)} puntos, {len(self.interior_pendiente())} celdas de interior por recorrer" if self.contorno else ""
        return f"{p} celdas pisables, {b} bloqueadas, {len(self.zonas)} zonas prohibidas{extra}"

    def guardar(self, ruta) -> None:
        datos = {
            "nombre": self.nombre,
            "celda": self.celda,
            "celdas": [[cx, cy, v] for (cx, cy), v in sorted(self.celdas.items())],
            "zonas": {n: [list(p) for p in v] for n, v in self.zonas.items()},
            "contorno": [list(p) for p in self.contorno],
        }
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(datos), encoding="utf-8")
        tmp.replace(ruta)

    @staticmethod
    def respaldar(ruta, etiqueta: str = "") -> Optional[Path]:
        """Copia `ruta` a `backups/<nombre>_<fecha>_<etiqueta>.json` junto a ella. None si no existe."""
        import shutil
        import time
        ruta = Path(ruta)
        if not ruta.exists():
            return None
        carpeta = ruta.parent / "backups"
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / f"{ruta.stem}_{time.strftime('%Y%m%d_%H%M%S')}{'_' + etiqueta if etiqueta else ''}{ruta.suffix}"
        shutil.copy2(ruta, destino)
        return destino

    @classmethod
    def cargar(cls, ruta, nombre: str = "mapa") -> "Mapa":
        ruta = Path(ruta)
        if not ruta.exists():
            return cls(nombre)
        d = json.loads(ruta.read_text(encoding="utf-8"))
        m = cls(d.get("nombre", nombre), d.get("celda", CELDA))
        m.celdas = {(cx, cy): v for cx, cy, v in d.get("celdas", [])}
        m.zonas = {n: [tuple(p) for p in v] for n, v in d.get("zonas", {}).items()}
        m.contorno = [tuple(p) for p in d.get("contorno", [])]
        return m

    def ascii(self, ancho: int = 100) -> str:
        """Vista rápida en texto: # bloqueada/prohibida, . pisable, espacio desconocida."""
        if not self.celdas:
            return "(vacío)"
        xs = [c[0] for c in self.celdas]
        ys = [c[1] for c in self.celdas]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        filas = []
        for cy in range(y0, y1 + 1):
            fila = ""
            for cx in range(x0, min(x1, x0 + ancho) + 1):
                e = self.estado(cx * self.celda, cy * self.celda)
                fila += {"pisable": ".", "bloqueada": "#", "prohibida": "x"}.get(e, " ")
            filas.append(fila)
        return "\n".join(filas)
