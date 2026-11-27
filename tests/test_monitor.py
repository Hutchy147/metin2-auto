import threading
from collections import Counter

import numpy as np

from app import detector_app


class FakeScreen:
    def __init__(self, covered):
        self.covered = covered
        self.source = "prueba"


class FakeServices:
    def __init__(self, covered):
        self.config = {"check_interval_seconds": 0.01, "heartbeat_seconds": 999}
        self.screen = FakeScreen(covered)
        self.telegram = type("T", (), {"send_message": lambda *a: True, "send_photo": lambda *a: True})()
        self.stop = threading.Event()
        self.event_counts = Counter()
        self.last_capture_at = None

        def capture():
            self.stop.set()  # una sola vuelta
            return np.zeros((10, 10, 3), np.uint8)
        self.screen.capture = capture


class SpyDetector:
    def __init__(self):
        self.frames = 0

    def process_frame(self, frame, now, callback):
        self.frames += 1
        return []


def test_si_el_juego_esta_tapado_no_analiza_la_captura():
    det = SpyDetector()
    detector_app.monitor_loop(FakeServices(covered=True), det)
    assert det.frames == 0


def test_si_el_juego_se_ve_analiza_la_captura():
    det = SpyDetector()
    detector_app.monitor_loop(FakeServices(covered=False), det)
    assert det.frames == 1
