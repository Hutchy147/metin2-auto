"""La cuenta de Banderolas entre todas las PC (Mateo, 1/1/2027: una sola meta para las tres, a la vista en el panel del celular).

Cada bot manda al panel de la PC principal **su total**, nunca de a una: un aviso repetido o perdido no cambia la suma. El panel las suma y contesta
cuántas llevan las otras y cuál es la meta. Sin panel (apagado, sin red), cada bot sigue con lo último que supo y se pone al día cuando vuelve.

`Enlace` es el lado del bot; `Comun`, el del panel (auto_m2/movil.py, `/api/banderolas`).
"""
import hashlib
import json
import logging
import os
import threading
import time
import urllib.request
from typing import Any, Callable, Dict, Optional

log = logging.getLogger(__name__)

CADA_S = 10.0                    # cada cuánto se ponen al día
ATRASADA_S = 90.0                # una PC que hace más que esto que no avisa figura sin conexión
MAX_PCS = 12


def hoy() -> str:
    return time.strftime("%Y-%m-%d")


def codigo(clave: str) -> str:
    """El código que usan las otras PC: sale del código del panel, pero solo sirve para la cuenta (no maneja el bot ni deja ver la pantalla)."""
    return hashlib.sha256(b"banderolas:" + clave.encode()).hexdigest()[:20]


def guardar(ruta: str, datos: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta + ".tmp", "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False)
    os.replace(ruta + ".tmp", ruta)


class Comun:
    """Lo que juntó cada PC, guardado en la del panel."""

    def __init__(self, ruta: str, meta: int = 0, reloj: Callable[[], float] = time.time, dia: Callable[[], str] = hoy) -> None:
        self.ruta, self.meta, self._reloj, self._dia, self._lock = ruta, meta, reloj, dia, threading.Lock()
        self._pcs: Dict[str, Dict[str, Any]] = {}
        try:
            with open(ruta, encoding="utf-8") as f:
                self._pcs = {str(k): {"nombre": str(v["nombre"]), "total": int(v["total"]), "hoy": int(v["hoy"]), "fecha": str(v["fecha"]),
                                      "t": float(v["t"])} for k, v in json.load(f).items()}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            # no hace falta avisar más: cada PC vuelve a mandar su total en unos segundos
            log.warning("Banderolas: no pude leer la cuenta común; la rearmo con lo que mande cada PC.")

    def reportar(self, d: Dict[str, Any]) -> Dict[str, Any]:
        """Anota el total de una PC y le contesta la suma. ValueError si lo que mandó no tiene sentido."""
        try:
            ident, nombre, total, de_hoy = str(d["id"]), str(d.get("nombre") or "PC")[:24], int(d["total"]), int(d.get("hoy") or 0)
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError("faltan datos") from e
        if not (4 <= len(ident) <= 40 and ident.isalnum() and 0 <= de_hoy <= total <= 1_000_000):
            raise ValueError("datos imposibles")
        with self._lock:
            if ident not in self._pcs and len(self._pcs) >= MAX_PCS:
                raise ValueError("demasiadas PC")
            self._pcs[ident] = {"nombre": nombre, "total": total, "hoy": de_hoy, "fecha": self._dia(), "t": self._reloj()}
            try:
                guardar(self.ruta, self._pcs)
            except OSError:
                log.exception("Banderolas: no pude guardar la cuenta común")
            return {"ok": True, "total": sum(p["total"] for p in self._pcs.values()), "meta": self.meta}

    def estado(self) -> Dict[str, Any]:
        """Para la pantalla del celular."""
        with self._lock:
            pcs = [{"nombre": p["nombre"], "total": p["total"], "hoy": p["hoy"] if p["fecha"] == self._dia() else 0,
                    "conectada": self._reloj() - p["t"] <= ATRASADA_S, "t": p["t"]} for p in self._pcs.values()]
        return {"meta": self.meta, "total": sum(p["total"] for p in pcs), "hoy": sum(p["hoy"] for p in pcs),
                "pcs": sorted(pcs, key=lambda p: -p["total"])}


def pedir(url: str, clave: str, datos: Dict[str, Any], espera: float = 4.0) -> Dict[str, Any]:
    req = urllib.request.Request(url, data=json.dumps(datos).encode("utf-8"), headers={"X-Token": clave, "Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=espera) as r:      # es la red de la casa: sin proxy
        return json.loads(r.read(65536))


class Enlace:
    """Le cuenta al panel lo que junta esta PC y sabe cuánto falta entre todas. `cuenta` es la de esta PC (core/recolector.Cuenta)."""

    def __init__(self, cuenta: Any, url: str = "", clave: str = "", nombre: str = "PC", meta_propia: int = 0,
                 pedir: Callable[..., Dict[str, Any]] = pedir, al_llegar: Callable[[], None] = lambda: None) -> None:
        self.cuenta, self.url, self.clave, self.nombre = cuenta, url, clave, nombre
        self._meta_propia, self._pedir, self._al_llegar = meta_propia, pedir, al_llegar
        self.conectado: Optional[bool] = None
        self._faltaba = False

    @property
    def comun(self) -> bool:
        """Hay una meta entre todas (aunque ahora no haya red: vale la última que mandó el panel)."""
        return bool(self.url) and self.cuenta.meta > 0

    @property
    def meta(self) -> int:
        return self.cuenta.meta if self.comun else self._meta_propia

    def total(self) -> int:
        return self.cuenta.total + (self.cuenta.otras if self.comun else 0)

    def llego(self) -> bool:
        return 0 < self.meta <= self.total()

    def sincronizar(self) -> bool:
        if not self.url:
            return False
        mio = self.cuenta.total
        try:
            r = self._pedir(self.url, self.clave, {"id": self.cuenta.ident, "nombre": self.nombre, "total": mio, "hoy": self.cuenta.de_hoy()})
            otras, meta = int(r["total"]) - mio, int(r["meta"])
            if otras < 0 or meta < 0:
                raise ValueError("el panel contestó cualquier cosa")
        except Exception as e:                             # sin red, panel cerrado, código mal: sigue con lo último que supo
            if self.conectado is not False:
                log.warning("Banderolas: no puedo hablar con el panel (%s). Sigo contando acá y me pongo al día cuando vuelva.", e)
            self.conectado = False
            return False
        self.cuenta.de_las_otras(otras, meta)
        if not self.conectado:
            log.info("Banderolas: cuenta común al día, %d de %d entre todas.", self.total(), self.meta)
        self.conectado = True
        return True

    def correr(self, esperar: Callable[[float], Any]) -> None:
        """Hilo: se pone al día cada tanto y avisa una vez, cuando la cuenta pasa la meta. `esperar` devuelve True para terminar."""
        while True:
            self.sincronizar()
            if self.llego():
                if self._faltaba:
                    self._al_llegar()
                self._faltaba = False
            elif self.meta:
                self._faltaba = True
            if esperar(CADA_S):
                return
