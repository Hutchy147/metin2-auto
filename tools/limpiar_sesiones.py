"""Borra las sesiones del diario ya revisadas.  python -m tools.limpiar_sesiones [--listar] [--todo]

Cada vez que corre el modo Minar se crea `vetas/sesiones/AAAAmmdd_HHMMSS/` con los casos raros, la línea de
tiempo y el resumen. Una vez analizada, esto la borra entera. Sin `--todo` salta la que se está escribiendo
(algo modificado hace menos de 2 minutos). `--listar` solo muestra qué hay y cuánto pesa.
"""
import os
import shutil
import sys
import time

from core.config import BASE_DIR

RAIZ = os.path.join(BASE_DIR, "vetas", "sesiones")
EN_USO_SEG = 120


def tam(carpeta: str):
    total, nuevo = 0, 0.0
    for r, _d, fs in os.walk(carpeta):
        for f in fs:
            p = os.path.join(r, f)
            total += os.path.getsize(p)
            nuevo = max(nuevo, os.path.getmtime(p))
    return total, nuevo


def main() -> None:
    listar, todo = "--listar" in sys.argv, "--todo" in sys.argv
    if not os.path.isdir(RAIZ) or not os.listdir(RAIZ):
        print("No hay sesiones guardadas.")
        return
    liberado = 0
    for nombre in sorted(os.listdir(RAIZ)):
        ruta = os.path.join(RAIZ, nombre)
        if not os.path.isdir(ruta):
            continue
        peso, nuevo = tam(ruta)
        en_uso = time.time() - nuevo < EN_USO_SEG and not todo
        print(f"{nombre}: {peso / 1e6:.1f} MB{'  (en uso: la salto)' if en_uso else ''}")
        if listar or en_uso:
            continue
        shutil.rmtree(ruta)
        liberado += peso
    if not listar:
        print(f"Borrado. Liberé {liberado / 1e6:.1f} MB.")


if __name__ == "__main__":
    main()
