"""Servidor de visión de la 3060: carga el detector YOLO una sola vez en la placa y atiende a las dos cuentas.

    .venv-ia\\Scripts\\python -m ia.servidor_vision            (o «Iniciar IA.bat»)

Corre en su propio Python (.venv-ia, con PyTorch + CUDA); el bot no necesita PyTorch: le manda el cuadro en JPEG
por HTTP a 127.0.0.1 y recibe las cajas (core/detector.py). Si el servidor no está, el bot sigue con lo de siempre.

    GET  /salud      → {"ok": true, "modelo": ..., "dispositivo": ..., "clases": [...]}
    POST /detectar   (cuerpo: imagen JPEG/PNG; ?conf=0.45) → {"cajas": [[clase, x, y, ancho, alto, conf], ...], "ms": n}
"""
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import cv2
import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
MODELO = Path(os.getenv("M2_IA_MODELO", RAIZ / "core_templates" / "detector" / "hwang.pt"))
PUERTO = int(os.getenv("M2_IA_PUERTO", "8765"))


class Detector:
    """El modelo YOLO, cargado una vez; un candado porque la placa atiende de a un cuadro."""

    def __init__(self, ruta: Path = MODELO) -> None:
        from ultralytics import YOLO
        import torch
        self.dispositivo = 0 if torch.cuda.is_available() else "cpu"
        self.modelo = YOLO(str(ruta))
        self.clases = [self.modelo.names[i] for i in sorted(self.modelo.names)]
        self.nombre = ruta.name
        self._candado = threading.Lock()
        self.detectar(np.zeros((600, 800, 3), np.uint8), 0.5)        # calienta la placa: el primer cuadro tarda

    def detectar(self, frame: np.ndarray, conf: float) -> list:
        with self._candado:
            r = self.modelo.predict(frame, imgsz=800, conf=conf, device=self.dispositivo, verbose=False)[0]
        out = []
        for (x0, y0, x1, y1), c, p in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist()):
            out.append([self.clases[int(c)], (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, round(float(p), 3)])
        return out


def armar_servidor(detector, puerto: int = PUERTO, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    class Manejador(BaseHTTPRequestHandler):
        def _json(self, codigo: int, datos: dict) -> None:
            cuerpo = json.dumps(datos).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self) -> None:
            if urlparse(self.path).path == "/salud":
                self._json(200, {"ok": True, "modelo": detector.nombre, "dispositivo": str(detector.dispositivo),
                                 "clases": detector.clases})
            else:
                self._json(404, {"error": "no existe"})

        def do_POST(self) -> None:
            url = urlparse(self.path)
            if url.path != "/detectar":
                self._json(404, {"error": "no existe"})
                return
            datos = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            frame = cv2.imdecode(np.frombuffer(datos, np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                self._json(400, {"error": "imagen ilegible"})
                return
            conf = float(parse_qs(url.query).get("conf", ["0.45"])[0])
            t0 = time.perf_counter()
            cajas = detector.detectar(frame, conf)
            self._json(200, {"cajas": cajas, "ms": round((time.perf_counter() - t0) * 1000, 1)})

        def log_message(self, *_a) -> None:                          # sin una línea por cuadro en la consola
            pass

    return ThreadingHTTPServer((host, puerto), Manejador)


def main() -> None:
    if not MODELO.exists():
        print(f"No está el modelo {MODELO}. Entrenalo con: python tools/entrenar_detector.py <datos.yaml>")
        sys.exit(1)
    det = Detector()
    srv = armar_servidor(det)
    print(f"IA lista en http://127.0.0.1:{PUERTO} · modelo {det.nombre} · placa {det.dispositivo} · clases {det.clases}",
          flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
