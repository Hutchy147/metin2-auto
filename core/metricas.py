"""Métricas de una sesión de Minar, sacadas de eventos.csv: sirven para comparar corridas con los mismos números.

Uso:  python -m core.metricas vetas/sesiones/<fecha> [...]
"""
import csv
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict

_PATRONES = {
    "exitos": r"resultado satisfactoria",
    "fallos": r"no dio mineral",
    "nada_para_extraer": r"Nada para extraer",
    "cartel_cerrado": r"cartel del juego encima",
    "vetas_iniciadas": r"clic 1\.",
    "vetas_agotadas": r"se agotó tras",
    "vetas_con_gente": r"mob o alguien sobre la veta",
    "trabas": r"^Traba #",
    "trabas_por_gente": r"^Traba #.*mobs=sí",
    "cambios_de_canal": r"Cambio de canal: listo",
    "viajes_llego": r"Resultado de caminar a .*: llego",
    "viajes_no_llego": r"Resultado de caminar a .*: (?!llego)",
    "dentro_de_zona": None,
}


def de_sesion(carpeta: Path) -> Dict[str, float]:
    """Cuenta los eventos de la sesión y calcula minutos y ritmos (por hora)."""
    c: Counter = Counter()
    horas = []
    ruta = Path(carpeta) / "eventos.csv"
    if not ruta.exists():
        return {}
    with open(ruta, encoding="utf-8", newline="") as f:
        for fila in csv.reader(f):
            if len(fila) < 5:
                continue
            horas.append(fila[0])
            if fila[4] == "dentro_de_zona":
                c["dentro_de_zona"] += 1
            texto = fila[5] if len(fila) > 5 else ""
            for nombre, pat in _PATRONES.items():
                if pat and re.search(pat, texto):
                    c[nombre] += 1
    minutos = _minutos(horas)
    out: Dict[str, float] = {k: c.get(k, 0) for k in _PATRONES}
    out["minutos"] = round(minutos, 1)
    h = max(minutos, 1e-9) / 60
    for k in ("exitos", "vetas_iniciadas", "trabas", "dentro_de_zona"):
        out[f"{k}_por_hora"] = round(out[k] / h, 1) if minutos else 0
    return out


def _minutos(horas) -> float:
    def seg(h):
        try:
            a, b, s = (int(x) for x in h.split(":"))
            return a * 3600 + b * 60 + s
        except ValueError:
            return None
    s = [x for x in map(seg, horas) if x is not None]
    return (max(s) - min(s)) / 60 if len(s) > 1 else 0.0


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p)
        for k, v in de_sesion(Path(p)).items():
            print(f"  {k}: {v}")
