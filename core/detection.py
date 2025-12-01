import os
from typing import Callable, List, Tuple, Dict, Any

import cv2
import numpy as np

from .config import TEMPLATES_DIR

# Definición de eventos automáticos
EVENTS_DEF: List[Dict[str, Any]] = [
    {
        "id": "muerte",
        "file": "muerte_template.png",
        "message": "⚠️ ALERTA: Tu personaje HA MUERTO.",
        "cooldown": 30,
        "send_screenshot": True,
        "threshold": 0.85,
    },
    {
        "id": "desconexion_menu",
        "file": "desconexion_menu.png",
        "message": "❌ Desconectado: apareció el menú de desconexión.",
        "cooldown": 60,
        "send_screenshot": True,
        "threshold": 0.80,
    },
    {
        "id": "teletransporte",
        "file": "teletransporte_carga.png",
        "message": "🔄 Teletransporte / pantalla de carga detectada.",
        "cooldown": 120,
        "send_screenshot": False,
        "threshold": 0.75,
    },
]


def _detect_template(screen: np.ndarray, template: np.ndarray, threshold: float) -> Tuple[bool, float, Tuple[int, int]]:
    """
    Devuelve (detectado, score, top_left).
    """
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)
    return max_val >= threshold, float(max_val), max_loc


class EventDetector:
    """
    Carga templates de eventos y controla cooldown por evento.
    """

    def __init__(self, events_def: List[Dict[str, Any]] = None) -> None:
        self.events_def = events_def or EVENTS_DEF
        self._events_templates: List[Tuple[Dict[str, Any], np.ndarray]] = []
        self._last_event_time: Dict[str, float] = {}
        self._load_templates()

    def _load_templates(self) -> None:
        self._events_templates.clear()
        self._last_event_time.clear()
        for ev in self.events_def:
            path = os.path.join(TEMPLATES_DIR, ev["file"])
            template = cv2.imread(path, cv2.IMREAD_COLOR)
            if template is None:
                print(f"[WARN] No se pudo cargar template {ev['file']} (evento {ev['id']}).")
                continue
            print(f"[INFO] Template evento '{ev['id']}' cargado desde {path}")
            self._events_templates.append((ev, template))
            self._last_event_time[ev["id"]] = 0.0

    def process_frame(
        self,
        frame: np.ndarray,
        now: float,
        callback: Callable[[Dict[str, Any], float, np.ndarray], None],
    ) -> None:
        """
        Procesa un frame: para cada evento detectado (respetando cooldown),
        llama al callback(event_def, score, frame).
        """
        for ev, template in self._events_templates:
            threshold = float(ev.get("threshold", 0.8))
            detected, score, _ = _detect_template(frame, template, threshold)
            if not detected:
                continue

            last_t = self._last_event_time.get(ev["id"], 0.0)
            if now - last_t < float(ev.get("cooldown", 30)):
                continue

            self._last_event_time[ev["id"]] = now
            callback(ev, score, frame)
