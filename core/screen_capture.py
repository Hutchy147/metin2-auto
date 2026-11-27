"""Captura de pantalla con mss.

Dos formas de elegir qué mirar (`capture_mode` en config.json):
- "ventana" (por defecto): busca la ventana del juego por su título y captura
  solo su área, esté en el monitor que esté. Si la movés de pantalla, la sigue.
  Si no la encuentra (cerrada o minimizada), cae al monitor elegido.
- "monitor": captura siempre el monitor `monitor_index` entero.

Ojo: se captura lo que se VE en esa parte de la pantalla. El juego dibuja con
DirectX, así que no se puede leer su imagen si otra ventana lo tapa. Por eso,
si está tapado, `covered` queda en True y el monitor no analiza esa captura.

En Windows, una instancia de mss solo sirve en el hilo que la creó (con
mss 10.1, capturar desde otro hilo tira `'_thread._local' object has no
attribute 'srcdc'`). Por eso se crea una instancia por hilo.
"""
import logging
import threading
from typing import Any, Dict, List, Optional

import mss
import numpy as np

from . import windows

log = logging.getLogger(__name__)


class ScreenCaptureService:
    def __init__(self, config: Dict[str, Any]) -> None:
        windows.enable_dpi_awareness()
        self._local = threading.local()
        self._last_source: Optional[str] = None
        self.source = ""  # qué se capturó la última vez, para mostrarlo
        self.covered = False  # la ventana del juego está tapada por otra
        self.update_config(config)

    def update_config(self, config: Dict[str, Any]) -> None:
        self.mode = str(config.get("capture_mode", "ventana"))
        self.game_window = str(config.get("game_window", "")).strip()
        self.monitor_index = int(config.get("monitor_index", 1))

    def _sct(self):
        sct = getattr(self._local, "sct", None)
        if sct is None:
            sct = self._local.sct = mss.MSS() if hasattr(mss, "MSS") else mss.mss()
        return sct

    def monitors(self) -> List[Dict[str, int]]:
        """Monitores como los numera mss: el 0 es el escritorio completo."""
        return list(self._sct().monitors)

    def _window_region(self, monitors) -> Optional[Dict[str, int]]:
        hwnd = windows.find_window(self.game_window)
        rect = windows.client_rect(hwnd) if hwnd else None
        if not rect:
            return None
        rect = windows.clip_to(rect, monitors[0])
        if not rect:
            return None
        where = windows.monitor_of(rect, monitors)
        self.covered = windows.visible_fraction(hwnd, rect) < 0.75
        self.source = (
            f"ventana «{windows.window_title(hwnd)}» {rect['width']}×{rect['height']}"
            + (f" en el monitor {where}" if where else "")
            + (" (TAPADA por otra ventana: lo que se ve no es el juego)" if self.covered else "")
        )
        return rect

    def capture(self) -> np.ndarray:
        """Captura según la config. Devuelve una imagen BGR contigua."""
        sct = self._sct()
        monitors = sct.monitors
        self.covered = False
        region = self._window_region(monitors) if self.mode == "ventana" else None

        if region is None:
            if not 1 <= self.monitor_index < len(monitors):
                raise ValueError(
                    f"monitor_index={self.monitor_index} no existe: hay {len(monitors) - 1} monitor(es)."
                )
            region = monitors[self.monitor_index]
            self.source = f"monitor {self.monitor_index} entero ({region['width']}×{region['height']})"
            if self.mode == "ventana":
                self.source = f"no encontré la ventana «{self.game_window}»: uso el {self.source}"

        if self.source != self._last_source:  # loguear solo cuando cambia
            log.info("Capturando: %s", self.source)
            self._last_source = self.source
        return np.ascontiguousarray(np.array(sct.grab(region))[:, :, :3])
