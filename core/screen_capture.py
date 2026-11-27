"""Captura de pantalla con mss.

En Windows, una instancia de mss solo sirve en el hilo que la creó (con
mss 10.1, capturar desde otro hilo tira `'_thread._local' object has no
attribute 'srcdc'`). Por eso se crea una instancia por hilo.
"""
import threading
from typing import Any, Dict

import mss
import numpy as np


class ScreenCaptureService:
    def __init__(self, config: Dict[str, Any]) -> None:
        self._local = threading.local()
        self.update_config(config)

    def update_config(self, config: Dict[str, Any]) -> None:
        self.monitor_index = int(config.get("monitor_index", 1))

    def _sct(self):
        sct = getattr(self._local, "sct", None)
        if sct is None:
            sct = self._local.sct = mss.MSS() if hasattr(mss, "MSS") else mss.mss()
        return sct

    def capture_monitor(self) -> np.ndarray:
        """Captura el monitor elegido. Devuelve una imagen BGR contigua."""
        sct = self._sct()
        monitors = sct.monitors
        if not 1 <= self.monitor_index < len(monitors):
            raise ValueError(
                f"monitor_index={self.monitor_index} no existe: hay {len(monitors) - 1} monitor(es)."
            )
        return np.ascontiguousarray(np.array(sct.grab(monitors[self.monitor_index]))[:, :, :3])
