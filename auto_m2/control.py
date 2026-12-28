"""Control por archivo: una forma de darle órdenes al bot desde afuera, para probarlo sin tocar el teclado.

El juego y el bot corren como administrador y un programa común (como Claude) no puede mandarles teclas.
En cambio sí puede escribir un archivo. Con `"control": {"activo": true}` en config.json el bot mira
`control/orden.json` cada medio segundo; cuando aparece, la ejecuta, la borra y deja el resultado en
`control/respuesta.json`. Está APAGADO por defecto, solo acepta una lista cerrada de órdenes (nada de
comandos ni teclas libres), ignora las órdenes de más de 60 s y anota cada una en el log.

    {"id": "1", "t": 1733600000.0, "cmd": "estado"}
    {"id": "2", "t": 1733600001.0, "cmd": "equipo", "arg": "armar"}

Órdenes: estado, prender <modo>, apagar, panico, captura, equipo armar|picar, giro e|q|a|d, ir x,y (con Minar prendido, camina sin minar), inventario, canal 1-6 (cambia de canal), camara r|f|g|t [seg] (zoom/altura), salir.
"""
import json
import logging
import os
import threading
import time
from typing import Any, Callable, Dict, Optional

from core.config import BASE_DIR, PERFIL

log = logging.getLogger("control")

CARPETA = os.path.join(BASE_DIR, "control", PERFIL) if PERFIL else os.path.join(BASE_DIR, "control")
VENCE_SEG = 60.0

Manejador = Callable[[Optional[str]], Any]


class Rechazo(RuntimeError):
    """La orden no se puede hacer ahora (está cambiando de canal, no está en el juego…). Se contesta sin ensuciar el log."""


class Control:
    def __init__(self, manejadores: Dict[str, Manejador], carpeta: str = CARPETA, periodo: float = 0.5,
                 reloj: Callable[[], float] = time.time) -> None:
        self.manejadores, self.carpeta, self.periodo, self.reloj = manejadores, carpeta, periodo, reloj
        self.orden = os.path.join(carpeta, "orden.json")
        self.respuesta = os.path.join(carpeta, "respuesta.json")
        self._fin = threading.Event()

    def procesar(self, orden: Any) -> Dict[str, Any]:
        """Ejecuta una orden ya leída y devuelve la respuesta. Nunca levanta."""
        r: Dict[str, Any] = {"id": None, "ok": False, "detalle": ""}
        try:
            if not isinstance(orden, dict):
                r["detalle"] = "la orden no es un objeto JSON"
                return r
            r["id"] = orden.get("id")
            cmd, arg = orden.get("cmd"), orden.get("arg")
            edad = self.reloj() - float(orden.get("t", 0))
            if edad > VENCE_SEG:
                r["detalle"] = f"orden vencida ({edad:.0f} s)"
            elif cmd not in self.manejadores:
                r["detalle"] = f"orden desconocida: {cmd!r}. Válidas: {', '.join(sorted(self.manejadores))}"
            else:
                log.warning("Control: %s %s", cmd, arg or "")
                r["detalle"] = self.manejadores[cmd](None if arg is None else str(arg))
                r["ok"] = True
        except Rechazo as e:
            log.warning("Control: no ahora (%s)", e)
            r["detalle"] = str(e)
        except Exception as e:   # la orden falló: se cuenta, no se cae el bot
            log.exception("Falló la orden de control")
            r["detalle"] = f"error: {e}"
        r["t"] = self.reloj()
        return r

    def revisar(self) -> Optional[Dict[str, Any]]:
        """Un ciclo: si hay una orden la ejecuta, la borra y escribe la respuesta."""
        if not os.path.exists(self.orden):
            return None
        try:
            with open(self.orden, encoding="utf-8") as f:
                orden = json.load(f)
        except (OSError, ValueError):
            orden = None
            try:
                if time.time() - os.path.getmtime(self.orden) < 2.0:   # se está escribiendo: se reintenta en el próximo ciclo
                    return None
            except OSError:
                return None
        try:
            os.remove(self.orden)
        except OSError:
            pass
        resp = self.procesar(orden)
        try:
            with open(self.respuesta, "w", encoding="utf-8") as f:
                json.dump(resp, f, ensure_ascii=False, default=str)
        except OSError:
            log.exception("No pude escribir la respuesta")
        return resp

    def _bucle(self) -> None:
        os.makedirs(self.carpeta, exist_ok=True)
        while not self._fin.wait(self.periodo):
            self.revisar()

    def iniciar(self) -> None:
        threading.Thread(target=self._bucle, name="control", daemon=True).start()

    def cerrar(self) -> None:
        self._fin.set()
