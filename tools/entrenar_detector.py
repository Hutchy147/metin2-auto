"""Entrena el detector de mobs y jugadores (YOLO, corre en la placa de la 3060) con el set de tools/dataset_detector.py.

    .venv-ia\Scripts\python tools/entrenar_detector.py datasets/hwang/datos.yaml   # ~20-30 min en la 3060 Ti
    .venv-ia\Scripts\python tools/entrenar_detector.py datasets/hwang/datos.yaml --probar   # 1 época

Deja el modelo en core_templates/detector/hwang.pt, que es donde lo busca core/detector.py.
"""
import argparse
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "core_templates" / "detector" / "hwang.pt"

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("datos")
    ap.add_argument("--epocas", type=int, default=120)
    ap.add_argument("--probar", action="store_true")
    a = ap.parse_args()
    from ultralytics import YOLO

    modelo = YOLO("yolov8n.pt")                       # el más chico: ~10 ms por cuadro, alcanza para 3 clases
    r = modelo.train(data=a.datos, epochs=1 if a.probar else a.epocas, imgsz=800, batch=8, device=0,
                     project=str(RAIZ / "datasets" / "corridas"), name="hwang", exist_ok=True,
                     fliplr=0.5, mosaic=1.0, hsv_h=0.01, degrees=0, patience=30)
    mejor = Path(r.save_dir) / "weights" / "best.pt"
    if a.probar:
        print("prueba ok:", mejor)
        sys.exit(0)
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(mejor, DESTINO)
    print("modelo:", DESTINO)
    print(YOLO(str(DESTINO)).val(data=a.datos, imgsz=800, device=0).results_dict)
