"""Set de entrenamiento limpio desde un video de la recorrida con los nombres prendiéndose y apagándose.

Un cuadro CON nombres dice dónde está cada mob o jugador (tools/dataset_detector.py::etiquetas); el cuadro SIN nombres
más cercano en el tiempo (menos de `--hueco` s) es la imagen que se guarda: limpia, como se ve en vivo, sin las
manchas de borrar carteles. Los nombres se prenden y apagan a mano durante la recorrida, cada pocos segundos.

    python tools/dataset_desde_video.py datasets/recorrida_png/a --salida datasets/recorrida   (cuadros PNG: lo mejor)
    python tools/dataset_desde_video.py <video.mp4> --perfil a --salida datasets/recorrida   (video: la compresión
        puede borrar los carteles; probar antes con pocos segundos)

El área de cada cliente sale de <video>.ventanas.json (lo deja core/obs.py al grabar).
"""
import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import vista  # noqa: E402
from tools.dataset_detector import CLASES, etiquetas  # noqa: E402

MIN_CARTELES = 2         # con menos carteles que esto el cuadro cuenta como «sin nombres»


def _area(video: Path, perfil: str) -> Optional[Tuple[int, int, int, int]]:
    p = Path(str(video) + ".ventanas.json")
    if not p.exists():
        return None
    datos_json = json.loads(p.read_text(encoding="utf-8"))
    for v in (datos_json.get("clientes", []) if isinstance(datos_json, dict) else datos_json):
        datos = v if isinstance(v, dict) else {}
        if datos.get("perfil") == perfil and {"left", "top", "width", "height"} <= datos.keys():
            return datos["left"], datos["top"], datos["width"], datos["height"]
    return None


def _cuadros(video: Path, perfil: str, cada: float):
    if video.is_dir():                                   # cuadros PNG de tools/capturar_recorrida.py (nombre = ms)
        for p in sorted(video.glob("*.png")):
            f = cv2.imread(str(p))
            if f is not None:
                yield int(p.stem) / 1000.0, (f if f.shape[:2] == (600, 800) else cv2.resize(f, (800, 600)))
        return
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    paso = max(1, int(round(fps * cada)))
    area = _area(video, perfil)
    i = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if i % paso == 0:
            ok, f = cap.retrieve()
            if ok:
                if area:
                    x, y, w, h = area
                    f = f[y:y + h, x:x + w]
                if f.shape[:2] != (600, 800):
                    f = cv2.resize(f, (800, 600))
                yield i / fps, f
        i += 1
    cap.release()


def armar(video: Path, perfil: str, salida: Path, cada: float = 0.2, hueco: float = 0.4, val: float = 0.2) -> dict:
    con: List[Tuple[float, list]] = []
    sin: List[Tuple[float, np.ndarray]] = []
    for t, f in _cuadros(video, perfil, cada):
        v = vista.detectar(f)
        if len(v.mobs) + len(v.desconocidos) >= MIN_CARTELES:
            con.append((t, etiquetas(f)))
        elif not v.mobs and not v.desconocidos:
            sin.append((t, f))
    cuenta = {"train": 0, "val": 0, "cajas": [0] * len(CLASES), "con_nombres": len(con), "sin_nombres": len(sin)}
    usados = set()
    for n, (t, cajas) in enumerate(con):
        cerca = min(range(len(sin)), key=lambda k: abs(sin[k][0] - t), default=None)
        if cerca is None or abs(sin[cerca][0] - t) > hueco or cerca in usados:
            continue
        usados.add(cerca)
        parte = "val" if n % int(1 / val) == 0 else "train"
        nombre = f"{video.stem}_{perfil}_{int(t * 1000):08d}"
        (salida / "images" / parte).mkdir(parents=True, exist_ok=True)
        (salida / "labels" / parte).mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(salida / "images" / parte / f"{nombre}.jpg"), sin[cerca][1], [cv2.IMWRITE_JPEG_QUALITY, 92])
        filas = []
        for clase, (x0, y0, x1, y1) in cajas:
            filas.append(f"{clase} {(x0 + x1) / 1600:.5f} {(y0 + y1) / 1200:.5f} {(x1 - x0) / 800:.5f} {(y1 - y0) / 600:.5f}")
            cuenta["cajas"][clase] += 1
        (salida / "labels" / parte / f"{nombre}.txt").write_text("\n".join(filas) + "\n", encoding="utf-8")
        cuenta[parte] += 1
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "datos.yaml").write_text(
        f"path: {salida.resolve().as_posix()}\ntrain: images/train\nval: images/val\nnames:\n"
        + "".join(f"  {i}: {c}\n" for i, c in enumerate(CLASES)), encoding="utf-8")
    return cuenta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--perfil", default="a")
    ap.add_argument("--salida", default="datasets/recorrida")
    ap.add_argument("--cada", type=float, default=0.2, help="segundos entre cuadros analizados")
    ap.add_argument("--hueco", type=float, default=0.4, help="máximo entre el cuadro con nombres y el limpio")
    a = ap.parse_args()
    print(armar(Path(a.video), a.perfil, Path(a.salida), a.cada, a.hueco))
