"""Entrena el detector de rocas con las muestras de `datasets/rocas/` (las junta el bot minando, `core/ia_rocas.py`) y lo exporta a
ONNX para que el bot lo use con OpenCV, sin torch (`core/detector_rocas.py`).

Corre con el entorno de la IA, que tiene torch con CUDA:

    .venv-ia\\Scripts\\python.exe -m tools.entrenar_rocas [--epocas 60] [--minimo 150]

Deja `vetas/rocas.onnx` y las métricas en `datasets/corridas/rocas/`.
"""
import argparse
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
    SALIDA.parent.mkdir(exist_ok=True)
    shutil.copy2(onnx, SALIDA)
    print(f"Listo: {SALIDA}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
