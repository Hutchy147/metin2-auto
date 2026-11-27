"""Muestras: capturas reales del juego para revisar y afinar los recortes.

Cada muestra es un PNG de la ventana del juego en `muestras/`, y una línea en
`muestras/muestras.log` con el puntaje de cada recorte sobre esa imagen. Así,
si guardás una muestra justo cuando morís, queda escrito si el aviso habría
saltado (✓) o no, y con cuánto margen.
"""
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from .config import BASE_DIR, TEMPLATES_DIR
from .detection import EVENTS_DEF, load_template, match_template
from .inventory import DEFAULT_THRESHOLD
from .scale import SCALE, read_exp

SAMPLES_DIR = os.path.join(BASE_DIR, "muestras")
LOG_NAME = "muestras.log"

LABELS = {"muerte": "muerte", "desconexion_menu": "desconexión", "teletransporte": "carga"}

# (nombre, archivo, umbral) de cada recorte que se mide
Check = Tuple[str, str, float]


def checks() -> List[Check]:
    out = [(LABELS.get(ev["id"], ev["id"]), ev["file"], float(ev.get("threshold", 0.8))) for ev in EVENTS_DEF]
    out.append(("inventario", "inventario_items.png", DEFAULT_THRESHOLD))
    return out


def score_frame(frame: np.ndarray, templates_dir: str = TEMPLATES_DIR) -> Tuple[Dict[str, Tuple[float, bool]], Optional[float]]:
    """Puntaje de cada recorte (y si pasa su umbral) y el % de EXP, si se ve."""
    SCALE.update(frame)
    scores: Dict[str, Tuple[float, bool]] = {}
    for name, filename, threshold in checks():
        tmpl = load_template(os.path.join(templates_dir, filename))
        if tmpl is None:
            continue
        found, score, _ = match_template(frame, SCALE.apply(tmpl), threshold)
        scores[name] = (score, found)
    exp = read_exp(frame)
    return scores, (exp[1] if exp else None)


def summary(scores: Dict[str, Tuple[float, bool]], exp: Optional[float]) -> str:
    parts = [f"{name} {score:.2f}{' ✓' if found else ''}" for name, (score, found) in scores.items()]
    parts.append(f"EXP {exp:.0f} %" if exp is not None else "sin barra de EXP")
    return " · ".join(parts)


def save_sample(frame: np.ndarray, source: str, covered: bool = False, samples_dir: str = SAMPLES_DIR) -> Tuple[str, str]:
    """Guarda la captura y su línea en el log. Devuelve (ruta, resumen)."""
    os.makedirs(samples_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = os.path.join(samples_dir, f"{stamp}.png")
    cv2.imwrite(path, frame)
    scores, exp = score_frame(frame)
    text = summary(scores, exp)
    if covered:
        text = "TAPADA (no es el juego) · " + text
    line = f"{stamp}.png  escala {SCALE.factor:.2f}  {text}  [{source}]\n"
    with open(os.path.join(samples_dir, LOG_NAME), "a", encoding="utf-8") as f:
        f.write(line)
    return path, text
