"""Fases del radar con deadline: si una fase dura más que su tope, algo la tiene colgada.

Es cooperativa: no mata nada, solo dice «venció»; quien la mira (un hilo vigía) decide qué hacer (soltar teclas,
avisar, frenar). Puro y con reloj inyectado, para probarlo sin el juego."""
import time
from typing import Callable, Dict, Optional

LEER, CAMINAR, MINAR, CANAL, BASE = "leer", "caminar", "minar", "canal", "base"
ESPERA = "espera"                                    # la seguidora estacionada esperando a la líder: sin tope

# Topes por defecto (s). «caminar» > 2 × tiempo_max (90 s con reintento); «minar» ≥ la vida máxima de una veta (15 min).
DEADLINES = {LEER: 90.0, CAMINAR: 200.0, MINAR: 1000.0, CANAL: 150.0, BASE: 200.0, ESPERA: 0.0}


class Fases:
    def __init__(self, deadlines: Optional[Dict[str, float]] = None, reloj: Callable[[], float] = time.monotonic) -> None:
        self.deadlines = {**DEADLINES, **(deadlines or {})}
        self.reloj = reloj
        self.fase, self.desde = LEER, reloj()
        self.avisos = 0                                  # cuántas veces venció esta misma fase seguida

    def entrar(self, fase: str) -> None:
        self.fase, self.desde, self.avisos = fase, self.reloj(), 0

    def segundos(self) -> float:
        return self.reloj() - self.desde

    def vencida(self) -> bool:
        """True cada vez que la fase actual pasa de nuevo su tope (1×, 2×, 3×…): cuenta en `avisos`."""
        tope = self.deadlines.get(self.fase, 0.0)
        if tope > 0 and self.segundos() > tope * (self.avisos + 1):
            self.avisos += 1
            return True
        return False
