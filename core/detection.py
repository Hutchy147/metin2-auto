"""Detección de eventos por template matching (OpenCV).

Cada evento es una imagen chica (un recorte de la pantalla del juego) que se
busca en la captura completa. Si la similitud supera el umbral, el evento
se dispara, y no se repite hasta que pase su cooldown.
"""
import logging
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from .config import TEMPLATES_DIR
from .scale import SCALE

log = logging.getLogger(__name__)

EVENTS_DEF: List[Dict[str, Any]] = [
    {
        "id": "muerte",
        "file": "muerte_template.png",
        "message": "⚠️ ALERTA: tu personaje murió.",
        "cooldown": 30,
        "send_screenshot": True,
        "threshold": 0.75,
    },
    {
        "id": "desconexion_menu",
        "file": "desconexion_menu.png",
        "message": "❌ Desconectado: apareció el menú de desconexión.",
        "cooldown": 60,
        "send_screenshot": True,
        "threshold": 0.75,
    },
    # Plantillas de Iberia (video del 05/12): menú «Volver a Empezar en la Ciudad»
    # (0,97–1,0 con el menú, ≤0,41 sin él) y la pantalla «Elegir Servidor» del login.
    {
        "id": "muerte",
        "file": "muerte_iberia.png",
        "etiqueta": "muerte (Iberia)",
        "nativo": True,  # recortada a píxeles reales: no se reescala
        "message": "⚠️ ALERTA: tu personaje murió.",
        "cooldown": 30,
        "send_screenshot": True,
        "threshold": 0.85,
    },
    {
        "id": "desconexion_menu",
        "file": "servidores_iberia.png",
        "etiqueta": "desconexión (Iberia)",
        "nativo": True,
        "message": "❌ Desconectado: volvió a la pantalla de selección de servidor.",
        "cooldown": 60,
        "send_screenshot": True,
        "threshold": 0.85,
    },
    {
        "id": "teletransporte",
        "file": "teletransporte_carga.png",
        "message": "🔄 Teletransporte o pantalla de carga.",
        "cooldown": 120,
        "send_screenshot": False,
        "threshold": 0.70,
    },
]
# Umbrales: en el juego normal (sin el evento en pantalla) los recortes dan
# entre 0.12 y 0.42, medido con capturas reales a 800×600.

Match = Tuple[bool, float, Tuple[int, int]]


def load_template(path: str) -> Optional[np.ndarray]:
    tmpl = cv2.imread(path, cv2.IMREAD_COLOR)
    if tmpl is None:
        log.warning("No se pudo cargar el template %s", path)
    return tmpl


def match_template(screen: np.ndarray, template: np.ndarray, threshold: float) -> Match:
    """Devuelve (detectado, score, esquina_superior_izquierda)."""
    th, tw = template.shape[:2]
    sh, sw = screen.shape[:2]
    if th > sh or tw > sw:  # el template no entra en la captura
        return False, 0.0, (0, 0)
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)
    return max_val >= threshold, float(max_val), max_loc


class EventDetector:
    """Carga los templates de eventos y lleva el cooldown de cada uno."""

    def __init__(self, events_def: Optional[List[Dict[str, Any]]] = None, templates_dir: str = TEMPLATES_DIR) -> None:
        self.events: List[Tuple[Dict[str, Any], np.ndarray]] = []
        self._last_fired: Dict[str, float] = {}
        for ev in events_def or EVENTS_DEF:
            tmpl = load_template(os.path.join(templates_dir, ev["file"]))
            if tmpl is not None:
                self.events.append((ev, tmpl))
        log.info("Eventos cargados: %s", ", ".join(ev["id"] for ev, _ in self.events) or "ninguno")

    def process_frame(
        self,
        frame: np.ndarray,
        now: float,
        callback: Callable[[Dict[str, Any], float, np.ndarray], None],
    ) -> List[str]:
        """Llama a callback(evento, score, frame) por cada evento detectado
        fuera de su cooldown. Devuelve los ids disparados."""
        SCALE.update(frame)
        fired = []
        for ev, tmpl in self.events:
            detected, score, _ = match_template(frame, tmpl if ev.get("nativo") else SCALE.apply(tmpl), float(ev.get("threshold", 0.8)))
            if not detected:
                continue
            if now - self._last_fired.get(ev["id"], float("-inf")) < float(ev.get("cooldown", 30)):
                continue
            self._last_fired[ev["id"]] = now
            fired.append(ev["id"])
            callback(ev, score, frame)
        return fired
