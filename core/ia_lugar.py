"""IA que elige dónde pararse alrededor de la roca (Mateo: «más adelante lo decide la IA»).

Aprende de los intentos que anota el minero (`intento_lugar` en `eventos.csv`): desde qué punto del anillo hizo clic en la roca,
cuánto se movía la imagen en cada uno de los 16 puntos y si terminó picando (llegó un resultado del chat) o no (trabado, no
golpeó, se fue acercando). Es una regresión logística chica: corre en microsegundos y se entrena con `tools/entrenar_lugar.py`.
Sin modelo, o con pocos datos, manda la regla de `lugar.elegir`.
"""
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

from core.config import BASE_DIR

PUNTOS = 16
RUTA = Path(BASE_DIR) / "vetas" / "modelo_lugar.json"      # local: sale de los registros de esta PC
NOMBRES = ("aca", "costados", "segundos", "gente", "vuelta", "abajo", "derecha", "quieto")


def _vuelta(a: int, b: int) -> int:
    return (b - a + PUNTOS // 2) % PUNTOS - PUNTOS // 2


def rasgos(fr: Sequence[float], k: int, desde: int) -> List[float]:
    """Lo que mira el modelo para el punto `k`. `fr`: fracción que se mueve en cada punto del anillo; `desde`: dónde está parado."""
    f = lambda i: min(1.0, float(fr[i % PUNTOS]) / 0.3)        # 0,3 ya es alguien entero
    a = k * 2 * math.pi / PUNTOS
    return [f(k), max(f(k - 1), f(k + 1)), max(f(k - 2), f(k + 2)), sum(f(i) for i in range(PUNTOS)) / PUNTOS,
            abs(_vuelta(desde, k)) / (PUNTOS / 2), math.sin(a), math.cos(a), 1.0 if k == desde else 0.0]


def _sig(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


@dataclass
class Modelo:
    pesos: List[float]                 # uno por rasgo y el último es el sesgo
    n: int = 0                         # intentos con que se entrenó
    costo_vuelta: float = 0.04         # cuánta probabilidad vale cada punto de vuelta: caminar también es tiempo

    def prob(self, fr: Sequence[float], k: int, desde: int) -> float:
        x = rasgos(fr, k, desde)
        return _sig(sum(w * v for w, v in zip(self.pesos, x)) + self.pesos[-1])

    def mejor(self, lugares, desde: int, libres: Iterable[int]) -> Optional[int]:
        fr = [l.fraccion for l in lugares]
        return max(libres, key=lambda k: (self.prob(fr, k, desde) - self.costo_vuelta * abs(_vuelta(desde, k)), -abs(_vuelta(desde, k))),
                   default=None)

    def conviene_moverse(self, lugares, desde: int, libres: Iterable[int], margen: float = 0.25) -> Optional[int]:
        """Otro punto libre que pica bastante más seguro que quedarse: entonces se va ahí aunque el suyo esté libre."""
        k = self.mejor(lugares, desde, libres)
        if k is None or k == desde:
            return None
        fr = [l.fraccion for l in lugares]
        return k if self.prob(fr, k, desde) - self.prob(fr, desde, desde) >= margen else None

    def guardar(self, ruta: Path = RUTA) -> None:
        ruta.write_text(json.dumps({"pesos": self.pesos, "n": self.n, "rasgos": list(NOMBRES) + ["sesgo"]}, indent=1), encoding="utf-8")


def cargar(ruta: Path = RUTA, minimo: int = 30) -> Optional[Modelo]:
    try:
        d = json.loads(Path(ruta).read_text(encoding="utf-8"))
        m = Modelo([float(w) for w in d["pesos"]], int(d.get("n", 0)))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return m if m.n >= minimo and len(m.pesos) == len(NOMBRES) + 1 else None


def entrenar(X: List[List[float]], y: List[int], l2: float = 0.05, vueltas: int = 3000, paso: float = 0.3) -> Modelo:
    """Regresión logística con L2, por descenso de gradiente. Pocos datos y desparejos: la L2 la mantiene cerca de 0."""
    n, d = len(X), len(NOMBRES)
    w = [0.0] * (d + 1)
    pos = sum(y) / n if n else 0.5
    w[-1] = math.log(max(pos, 1e-3) / max(1 - pos, 1e-3))
    for _ in range(vueltas):
        g = [0.0] * (d + 1)
        for x, t in zip(X, y):
            e = _sig(sum(a * b for a, b in zip(w, x)) + w[-1]) - t
            for i in range(d):
                g[i] += e * x[i]
            g[-1] += e
        for i in range(d):
            w[i] -= paso * (g[i] / n + l2 * w[i])
        w[-1] -= paso * g[-1] / n
    return Modelo(w, n)


def texto(k: int, desde: int, fr: Sequence[float]) -> str:
    """Lo que se anota en `eventos.csv` (sin comas: las separa con `;`)."""
    return f"k={k} desde={desde} fr={';'.join(f'{v:.3f}' for v in fr)}"


def leer(mensaje: str):
    """La inversa de `texto`: (k, desde, fr) o None."""
    try:
        d = dict(p.split("=", 1) for p in mensaje.split())
        fr = [float(v) for v in d["fr"].split(";")]
        return (int(d["k"]), int(d["desde"]), fr) if len(fr) == PUNTOS else None
    except (ValueError, KeyError):
        return None
