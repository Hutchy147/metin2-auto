from typing import Dict, Optional

import numpy as np
from mss import mss

from .config import load_config


class ScreenCaptureService:
    def __init__(self, config: Optional[dict] = None) -> None:
        self.config = config or load_config()
        self.monitor_index = int(self.config.get("monitor_index", 1))
        self._sct = mss()
        self._monitor = self._sct.monitors[self.monitor_index]

    def update_config(self, config: dict) -> None:
        self.config = config
        self.monitor_index = int(self.config.get("monitor_index", 1))
        self._monitor = self._sct.monitors[self.monitor_index]

    def capture_monitor(self) -> np.ndarray:
        """
        Captura el monitor seleccionado (monitor_index).
        Devuelve imagen BGR (sin canal alfa).
        """
        img = self._sct.grab(self._monitor)
        frame = np.array(img)
        return frame[:, :, :3]

    def capture_region(self, region: Dict[str, int]) -> np.ndarray:
        """
        Captura una región arbitraria (dict con keys: left, top, width, height).
        """
        img = self._sct.grab(region)
        frame = np.array(img)
        return frame[:, :, :3]
