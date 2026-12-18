"""Le pide al bot (que tiene que estar abierto) que arme la tienda.

    .venv\\Scripts\\python -m tools.tienda              → PRUEBA: carga todo y se detiene antes de publicar
    .venv\\Scripts\\python -m tools.tienda --publicar   → además aprieta el OK final y la publica
"""
import json
import sys
import time

from auto_m2.movil import ordenar
from auto_m2.vigia import AVISOS

TOPE_S = 900


def resultado(desde: float):
    """El aviso final de la tienda posterior a `desde`, o None si todavía no está."""
    try:
        with open(AVISOS, encoding="utf-8") as f:
            for linea in reversed(f.readlines()):
                a = json.loads(linea)
                if a["t"] < desde:
                    return None
                if a["clave"] == "tienda":
                    return a
    except (OSError, ValueError, KeyError):
        pass
    return None


def main(args) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if set(args) - {"--publicar"}:
        print(__doc__)
        return 2
    desde = time.time()
    r = ordenar("tienda", "publicar" if "--publicar" in args else "prueba")
    print(r.get("detalle") or r)
    if not r.get("ok"):
        return 1
    print("Para frenarla: tecla 0 o Pause.")
    while time.time() - desde < TOPE_S:
        time.sleep(1.0)
        a = resultado(desde)
        if a:
            print(a["texto"])
            return 1 if a["grave"] else 0
    print("No terminó a tiempo: mirá automatizador.log")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
