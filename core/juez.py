"""Juez de visión local (Ollama en la 3060): para las decisiones dudosas, no para cada cuadro.

Le muestra un recorte al modelo de visión y le hace una pregunta cerrada; contesta una de las opciones dadas
(salida JSON forzada) o None si Ollama no está, tarda de más o contesta otra cosa. El que llama decide qué hacer con
None: siempre la vía de antes. Tarda ~1-3 s, así que se usa solo donde el bot ya iba a esperar.

    M2_OLLAMA_URL   (por defecto http://127.0.0.1:11434)
    M2_JUEZ_MODELO  (por defecto qwen2.5vl:3b: entra en los 8 GB de la 3060 Ti junto con los dos clientes)
"""
import base64
import json
import os
import time
import urllib.request
from typing import Optional, Sequence, Tuple

import cv2
import numpy as np

URL = os.getenv("M2_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
MODELO = os.getenv("M2_JUEZ_MODELO", "qwen2.5vl:3b")
TIEMPO_MAX_S = 8.0
REINTENTO_S = 60.0

_caido_hasta = 0.0
_modelo_ok: Optional[bool] = None
ultimo: dict = {}                    # la última consulta (pregunta, respuesta, ms): para el log y el panel


def _post(ruta: str, datos: dict, tiempo: float) -> Optional[dict]:
    global _caido_hasta
    if time.monotonic() < _caido_hasta:
        return None
    try:
        req = urllib.request.Request(URL + ruta, data=json.dumps(datos).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=tiempo) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        _caido_hasta = time.monotonic() + REINTENTO_S
        return None


def disponible() -> bool:
    """Ollama contesta y tiene el modelo bajado."""
    global _modelo_ok, _caido_hasta
    if time.monotonic() < _caido_hasta:
        return False
    try:
        with urllib.request.urlopen(URL + "/api/tags", timeout=1.0) as r:
            nombres = [m.get("name", "") for m in json.loads(r.read().decode("utf-8")).get("models", [])]
    except Exception:
        _caido_hasta = time.monotonic() + REINTENTO_S
        return False
    _modelo_ok = any(n == MODELO or n.split(":")[0] == MODELO for n in nombres)
    return _modelo_ok


def recorte(frame: np.ndarray, punto: Tuple[int, int], lado: int = 160) -> Optional[np.ndarray]:
    if frame is None or frame.ndim != 3:
        return None
    x, y = int(punto[0]), int(punto[1])
    r = lado // 2
    alto, ancho = frame.shape[:2]
    x0, y0, x1, y1 = max(0, x - r), max(0, y - r), min(ancho, x + r), min(alto, y + r)
    if x1 - x0 < 16 or y1 - y0 < 16:
        return None
    return frame[y0:y1, x0:x1]


def preguntar(imagen: np.ndarray, pregunta: str, opciones: Sequence[str], tiempo: float = TIEMPO_MAX_S) -> Optional[str]:
    """Una de `opciones`, o None si no hay juez o contesta otra cosa."""
    if imagen is None:
        return None
    ok, png = cv2.imencode(".png", imagen)
    if not ok:
        return None
    t0 = time.perf_counter()
    r = _post("/api/chat", {
        "model": MODELO,
        "stream": False,
        "keep_alive": "30m",
        "options": {"temperature": 0},
        "format": {"type": "object", "properties": {"respuesta": {"type": "string", "enum": list(opciones)}},
                   "required": ["respuesta"]},
        "messages": [{"role": "user", "content": f"{pregunta} Contestá solo con una de: {', '.join(opciones)}.",
                      "images": [base64.b64encode(png.tobytes()).decode("ascii")]}],
    }, tiempo)
    respuesta = None
    if r is not None:
        try:
            respuesta = json.loads(r["message"]["content"]).get("respuesta")
        except (KeyError, TypeError, ValueError):
            respuesta = None
    if respuesta not in opciones:
        respuesta = None
    ultimo.update(pregunta=pregunta, respuesta=respuesta, ms=round((time.perf_counter() - t0) * 1000))
    return respuesta


def es_veta(frame: np.ndarray, punto: Tuple[int, int]) -> Optional[bool]:
    """¿Lo que hay en `punto` es una veta de mineral (roca con cristales incrustados)? None si no hay juez."""
    r = preguntar(recorte(frame, punto),
                  "Captura de un juego (Metin2) vista desde arriba. En el centro de la imagen, ¿hay una roca grande con "
                  "cristales o gemas incrustadas (una veta de mineral para minar)? Personajes, monstruos, piso y "
                  "paredes no cuentan.", ("si", "no"))
    return None if r is None else r == "si"
