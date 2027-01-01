"""Entrena el detector de rocas con las muestras de `datasets/rocas/` (las junta el bot minando, `core/ia_rocas.py`) y lo exporta a
ONNX para que el bot lo use con OpenCV, sin torch (`core/detector_rocas.py`).

Corre con el entorno de la IA, que tiene torch con CUDA:

    .venv-ia\\Scripts\\python.exe -m tools.entrenar_rocas [--epocas 60] [--minimo 150]

Deja las métricas en `datasets/corridas/rocas/` y lo instala en `vetas/rocas.onnx` solo si le gana a la búsqueda de siempre (y al modelo ya
instalado, si hay): menos pasadas del mouse hasta la roca en las capturas de validación, que no vio al entrenar.
"""
import argparse
import math
import random
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datasets" / "rocas"
SALIDA = RAIZ / "vetas" / "rocas.onnx"


def preparar(semilla: int = 7) -> Path:
    """Reparte por día y hora (no al azar entre cuadros seguidos, que son casi iguales): una de cada cinco tandas va a validación."""
    imgs = sorted((DATOS / "images").glob("*.jpg"))
    tandas = sorted({p.stem[:11] for p in imgs})            # AAAAMMDD_HH: una tanda por hora
    random.Random(semilla).shuffle(tandas)
    val = set(tandas[::5]) if len(tandas) >= 3 else set()
    split = DATOS / "split"
    if split.exists():
        shutil.rmtree(split)
    for p in imgs:
        parte = "val" if p.stem[:11] in val or (not val and hash(p.stem) % 5 == 0) else "train"
        for sub, ext, origen in (("images", ".jpg", p), ("labels", ".txt", DATOS / "labels" / f"{p.stem}.txt")):
            d = split / sub / parte
            d.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origen, d / f"{p.stem}{ext}")
    yaml = DATOS / "datos.yaml"
    yaml.write_text(f"path: {split.as_posix()}\ntrain: images/train\nval: images/val\nnames:\n  0: roca\n", encoding="utf-8")
    return yaml


CERCA = 25            # px: con el mouse así de cerca de la roca sale su cartel
NO_ESTA = 12          # pasadas que cuenta una captura donde no la encontró


def pasadas(puntos, roca) -> int:
    """En qué pasada del mouse se llega a la roca probando `puntos` en orden."""
    return next((i for i, (x, y) in enumerate(puntos[:NO_ESTA - 1], 1) if math.hypot(x - roca[0], y - roca[1]) <= CERCA), NO_ESTA)


def en_orden(frame, ia, radio: float) -> list:
    """Los puntos que probaría el minero (core/minero.py, `_buscar_roca`) sin saber nada de antes: hasta dos de la IA y los bultos oscuros."""
    from core import vetas, vista
    ia = [(x, y) for x, y, _p in ia if math.hypot(x - vista.YO[0], y - vista.YO[1]) <= radio][:2]
    return ia + [c for c in vetas.candidatas_roca(frame, radio=radio) if all(math.hypot(c[0] - x, c[1] - y) > 15 for x, y in ia)]


def comparar(imagenes, detectores) -> dict:
    """{nombre: (pasadas por roca, fracción a la primera, fracción que no la encontró)} de cada detector (None = sin IA)."""
    import cv2
    from core.minero import Config
    radio, cuentas = Config().radio_roca, {n: [] for n in detectores}
    for p in imagenes:
        f, etiqueta = cv2.imread(str(p)), p.parent.parent.parent / "labels" / p.parent.name / f"{p.stem}.txt"
        if f is None or not etiqueta.exists():
            continue
        _c, x, y, *_ = etiqueta.read_text(encoding="utf-8").split()
        roca = (float(x) * f.shape[1], float(y) * f.shape[0])
        for n, d in detectores.items():
            cuentas[n].append(pasadas(en_orden(f, d.detectar(f) if d else [], radio), roca))
    return {n: (sum(c) / len(c), c.count(1) / len(c), c.count(NO_ESTA) / len(c)) for n, c in cuentas.items() if c}


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--epocas", type=int, default=60)
    a.add_argument("--minimo", type=int, default=150)
    args = a.parse_args(argv)
    n = len(list((DATOS / "images").glob("*.jpg")))
    print(f"{n} muestras en {DATOS}")
    if n < args.minimo:
        print(f"Hacen falta {args.minimo}: el bot las junta solo mientras mina.")
        return 0
    from ultralytics import YOLO
    yaml = preparar()
    base = RAIZ / "yolov8n.pt"
    m = YOLO(str(base) if base.exists() else "yolov8n.pt")
    m.train(data=str(yaml), epochs=args.epocas, imgsz=800, batch=16, project=str(RAIZ / "datasets" / "corridas"), name="rocas",
            exist_ok=True, fliplr=0.5, mosaic=0.5, degrees=10, verbose=False, plots=True)
    mejor = RAIZ / "datasets" / "corridas" / "rocas" / "weights" / "best.pt"
    onnx = YOLO(str(mejor)).export(format="onnx", imgsz=800, opset=12, simplify=False)
    from core.detector_rocas import Detector
    detectores = {"sin IA": None, "nuevo": Detector(Path(onnx))}
    if SALIDA.exists():
        detectores["instalado"] = Detector(SALIDA)
    r = comparar(sorted((DATOS / "split" / "images" / "val").glob("*.jpg")), detectores)
    for n, (media, primera, nada) in r.items():
        print(f"{n}: {media:.2f} pasadas del mouse por roca · a la primera {primera:.0%} · no la encontró {nada:.0%}")
    if not r or any(r["nuevo"][0] >= v[0] for n, v in r.items() if n != "nuevo"):
        print("El nuevo no le gana a lo que hay: no se instala.")
        return 0
    SALIDA.parent.mkdir(exist_ok=True)
    shutil.copy2(onnx, SALIDA)
    print(f"Listo: {SALIDA}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
