"""Diario: lo que el bot ve cuando algo sale raro, para poder revisarlo después con imágenes reales.

Solo escribe en disco (no toca teclas ni mouse), nunca levanta y tiene tope de archivos:
  - `caso(motivo, frame, **contexto)`: guarda el cuadro como PNG en `carpeta` y una línea en `casos.csv`.
  - `veta(**fila)`: una fila por veta trabajada en `resumen.csv` (resultado, clics, fallos, giros…).
  - `linea(frame)`: un cuadro JPEG liviano de la sesión (en `linea/`), para ver cómo fue y no solo lo que falló.
Cada sesión tiene su propia carpeta (ver `nueva_sesion`) y se borra entera una vez revisada
(`python -m tools.limpiar_sesiones`); además, al abrir una sesión nueva se podan las más viejas y quedan las 8 últimas
(`podar_sesiones`). Dentro de una sesión hay un tope de archivos por si el bot queda prendido días. Un mismo motivo no se repite antes de `enfriar` segundos.
"""
import csv
import json
import logging
import os
import shutil
import time
from typing import Callable, Dict, Optional

import numpy as np

log = logging.getLogger("diario")


class Diario:
    def __init__(self, carpeta: str, max_archivos: int = 2000, enfriar: float = 3.0,
                 reloj: Callable[[], float] = time.time, resumen: Optional[str] = None,
                 linea: Optional[str] = None) -> None:
        self.carpeta, self.max_archivos, self.enfriar, self.reloj = carpeta, max_archivos, enfriar, reloj
        self.linea_dir = linea or os.path.join(os.path.dirname(carpeta.rstrip("/\\")), "linea")
        self.resumen = resumen or os.path.join(os.path.dirname(carpeta.rstrip("/\\")), "resumen.csv")
        self._ultimo: Dict[str, float] = {}

    def caso(self, motivo: str, frame: Optional[np.ndarray], **contexto) -> Optional[str]:
        """Guarda el cuadro. Devuelve la ruta, o None si se omitió o falló."""
        try:
            ahora = self.reloj()
            if ahora - self._ultimo.get(motivo, float("-inf")) < self.enfriar:
                return None
            self._ultimo[motivo] = ahora
            os.makedirs(self.carpeta, exist_ok=True)
            marca = time.strftime("%Y%m%d_%H%M%S", time.localtime(ahora))
            nombre = f"{marca}_{motivo}.png"
            ruta = os.path.join(self.carpeta, nombre)
            if frame is not None:
                import cv2
                cv2.imwrite(ruta, frame)
            self._escribir(os.path.join(self.carpeta, "casos.csv"), ("fecha", "archivo", "motivo", "contexto"),
                           {"fecha": marca, "archivo": nombre if frame is not None else "", "motivo": motivo,
                            "contexto": json.dumps(contexto, ensure_ascii=False, default=str)})
            self._podar(self.carpeta, ".png")
            return ruta
        except Exception:
            log.exception("No pude guardar el caso %r", motivo)
            return None

    def evento(self, nombre: str, **datos) -> None:
        """Una transición del minero con su hora (`eventos.csv` de la sesión): la película de lo que pasó."""
        try:
            base = os.path.dirname(self.carpeta.rstrip("/\\"))
            os.makedirs(base, exist_ok=True)
            self._escribir(os.path.join(base, "eventos.csv"), ("hora", "evento", "datos"),
                           {"hora": time.strftime("%H:%M:%S", time.localtime(self.reloj())), "evento": nombre,
                            "datos": json.dumps(datos, ensure_ascii=False, default=str)})
        except Exception:
            log.exception("No pude guardar el evento %r", nombre)

    def linea(self, frame: np.ndarray, calidad: int = 80) -> Optional[str]:
        """Un cuadro de la línea de tiempo (JPEG, ~120 KB)."""
        try:
            import cv2
            os.makedirs(self.linea_dir, exist_ok=True)
            ruta = os.path.join(self.linea_dir, time.strftime("%H%M%S", time.localtime(self.reloj())) + ".jpg")
            cv2.imwrite(ruta, frame, [cv2.IMWRITE_JPEG_QUALITY, calidad])
            self._podar(self.linea_dir, ".jpg")
            return ruta
        except Exception:
            log.exception("No pude guardar el cuadro de la línea de tiempo")
            return None

    def veta(self, **fila) -> None:
        try:
            os.makedirs(os.path.dirname(self.resumen), exist_ok=True)
            fila.setdefault("fecha", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.reloj())))
            self._escribir(self.resumen, tuple(fila), fila)
        except Exception:
            log.exception("No pude escribir el resumen de la veta")

    @staticmethod
    def _escribir(ruta: str, columnas, fila: dict) -> None:
        nuevo = not os.path.exists(ruta)
        with open(ruta, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
            if nuevo:
                w.writeheader()
            w.writerow(fila)

    def _podar(self, carpeta: str, ext: str) -> None:
        """Tope de seguridad: se queda con las `max_archivos` más nuevas de ese tipo."""
        archivos = sorted(f for f in os.listdir(carpeta) if f.endswith(ext))
        for viejo in archivos[:max(0, len(archivos) - self.max_archivos)]:
            try:
                os.remove(os.path.join(carpeta, viejo))
            except OSError:
                pass


def podar_sesiones(raiz: str, conservar: int = 8, dejar: tuple = ()) -> int:
    """Borra las sesiones más viejas de `raiz` (carpetas AAAAmmdd_HHMMSS) y deja las `conservar` últimas. Con `dejar` (nombres de
    archivo) de las viejas se borra todo menos esos archivos: los CSV de la minería pesan poco y son los datos de la IA de dónde
    pararse y de las comparaciones entre días (15/12: con muchos reinicios se perdieron las corridas del 12).
    Nunca levanta: si una carpeta no se puede borrar, sigue. Devuelve cuántas podó."""
    try:
        nombres = sorted(n for n in os.listdir(raiz) if os.path.isdir(os.path.join(raiz, n)))
    except OSError:
        return 0
    borradas = 0
    for n in nombres[:max(0, len(nombres) - conservar)]:
        carpeta = os.path.join(raiz, n)
        try:
            if not dejar:
                shutil.rmtree(carpeta)
            else:
                for e in os.listdir(carpeta):
                    if e in dejar:
                        continue
                    ruta = os.path.join(carpeta, e)
                    shutil.rmtree(ruta) if os.path.isdir(ruta) else os.remove(ruta)
            borradas += 1
        except OSError:
            log.warning("No pude borrar la sesión vieja %s", n)
    return borradas


class DiarioMineria(Diario):
    """El de la minería: `eventos.csv` y `vetas.csv` con columnas fijas (docs/mineria-logica.md, sección 8).

    Los tiempos (elegir→llegar, llegar→pique, pique→resultado, éxito→«Recibido») salen de restar la `hora` de los eventos."""

    EVENTOS = ("hora", "corrida", "canal", "id_veta", "tipo_veta", "estado", "evento", "mensaje", "posicion", "distancia",
               "personajes", "resultado")
    # `entera`: se la vio aparecer y desaparecer; solo en esas `duracion_s` es lo que dura la veta, en las demás es un mínimo
    VETAS = ("id_veta", "tipo_veta", "corrida", "canal", "aparecio", "ultima_vez", "duracion_s", "fin", "entera",
             "piques", "exitos", "fallas", "recolecciones")

    def _fila(self, archivo: str, columnas, datos: dict) -> None:
        try:
            base, canal = os.path.dirname(self.carpeta.rstrip("/\\")), datos.get("canal")
            os.makedirs(base, exist_ok=True)
            self._escribir(os.path.join(base, archivo), columnas,
                           {**datos, "corrida": os.path.basename(base), "canal": f"CH{canal}" if canal else ""})
        except Exception:
            log.exception("No pude escribir en %s", archivo)

    @staticmethod
    def _hora(t: float) -> str:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) + f".{int(t % 1 * 10)}"

    def evento(self, nombre: str, **datos) -> None:
        pos = datos.get("posicion")
        self._fila("eventos.csv", self.EVENTOS, {**datos, "hora": self._hora(self.reloj()), "evento": nombre,
                                                 "posicion": f"{pos[0]},{pos[1]}" if pos else ""})

    def ciclo_veta(self, *, aparecio_hace: float, visto_hace: float, entera: bool, **datos) -> None:
        """Una fila por veta cuando deja de verse (o al cerrar). Los `_hace` son segundos hacia atrás desde ahora."""
        ahora = self.reloj()
        self._fila("vetas.csv", self.VETAS, {
            **datos, "aparecio": self._hora(ahora - aparecio_hace), "ultima_vez": self._hora(ahora - visto_hace),
            "duracion_s": round(aparecio_hace - visto_hace), "entera": "si" if entera else "no"})


def nueva_sesion(raiz: str, reloj: Callable[[], float] = time.time, conservar: int = 8, clase=Diario, dejar: tuple = ()) -> Diario:
    """Un Diario con carpeta propia: raiz/AAAAmmdd_HHMMSS/{casos, linea, resumen.csv}.
    Antes poda las sesiones viejas: quedan las `conservar` últimas (la nueva no cuenta); de las otras, solo los archivos `dejar`."""
    podar_sesiones(raiz, max(0, conservar - 1), dejar)
    base = os.path.join(raiz, time.strftime("%Y%m%d_%H%M%S", time.localtime(reloj())))
    return clase(os.path.join(base, "casos"), resumen=os.path.join(base, "resumen.csv"),
                 linea=os.path.join(base, "linea"), reloj=reloj)
