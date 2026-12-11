"""Una sola consola para varios clientes: abre una instancia del bot por ventana (A = la de más a la izquierda,
B = la siguiente), las maneja desde acá y muestra sus logs mezclados.

    python -m auto_m2.dual

Comandos:  minar · apagar · estado · salir
A es la líder (busca y anota la veta) y B la seguidora (espera en «Elegir Servidor»); ver config.a.json / config.b.json.
"""
import json
import os
import subprocess
import sys
import threading
import time

from core import windows
from core.config import BASE_DIR

INSTANCIAS = (("a", 0), ("b", 1))       # (perfil, índice de ventana de izquierda a derecha)
CONTROL = os.path.join(BASE_DIR, "control")
_print_lock = threading.Lock()


def _decir(texto: str) -> None:
    with _print_lock:
        print(texto, flush=True)


def _leer(perfil: str, proc: subprocess.Popen) -> None:
    for linea in proc.stdout:
        _decir(f"[{perfil.upper()}] {linea.rstrip()}")
    _decir(f"[{perfil.upper()}] (terminó)")


def _orden(perfil: str, cmd: str, arg: str = "", espera: float = 20.0) -> str:
    """Manda una orden por archivo a una instancia (el mismo protocolo de control/) y espera su respuesta."""
    carpeta = os.path.join(CONTROL, perfil)
    resp = os.path.join(carpeta, "respuesta.json")
    try:
        os.remove(resp)
    except OSError:
        pass
    ident = str(int(time.time() * 1000) % 10_000_000)
    with open(os.path.join(carpeta, "orden.json"), "w", encoding="utf-8") as f:
        json.dump({"id": ident, "t": time.time(), "cmd": cmd, **({"arg": arg} if arg else {})}, f)
    fin = time.time() + espera
    while time.time() < fin:
        time.sleep(0.4)
        try:
            with open(resp, encoding="utf-8") as f:
                r = json.load(f)
            if r.get("id") == ident:
                return f"{'ok' if r.get('ok') else 'error'}: {r.get('detalle')}"
        except (OSError, json.JSONDecodeError):
            pass
    return "sin respuesta"


def main() -> None:
    if os.name == "nt" and not windows.is_elevated() and windows.relaunch_as_admin("auto_m2.dual", BASE_DIR):
        return
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ventanas = [h for h, t in windows.list_windows() if t.strip().lower() == "metin2"]
    if len(ventanas) < len(INSTANCIAS):
        _decir(f"Encontré {len(ventanas)} ventana(s) «METIN2» y hacen falta {len(INSTANCIAS)}. Abrí los dos clientes y reintentá.")
        input("Enter para salir…")
        return
    procesos = {}
    for perfil, n in INSTANCIAS:
        env = dict(os.environ, M2_PERFIL=perfil, M2_VENTANA_N=str(n), M2_SIN_HUD="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        p = subprocess.Popen([sys.executable, "-m", "auto_m2.automatizador"], cwd=BASE_DIR, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        procesos[perfil] = p
        threading.Thread(target=_leer, args=(perfil, p), daemon=True).start()
    _decir("Listo: A = ventana izquierda (líder), B = ventana derecha (seguidora). Comandos: minar · apagar · estado · salir")
    try:
        while True:
            try:
                cmd = input().strip().lower()
            except EOFError:
                break
            if cmd == "salir":
                break
            if cmd == "minar":                       # B primero: se estaciona en la selección mientras A empieza a buscar
                for perfil in ("b", "a"):
                    _decir(f"[{perfil.upper()}] {_orden(perfil, 'prender', 'minar')}")
                    time.sleep(4)
            elif cmd in ("apagar", "estado"):
                for perfil, _n in INSTANCIAS:
                    _decir(f"[{perfil.upper()}] {_orden(perfil, cmd)}")
            elif cmd:
                _decir("Comandos: minar · apagar · estado · salir")
    except KeyboardInterrupt:
        pass
    finally:
        for perfil, p in procesos.items():
            if p.poll() is None:
                _orden(perfil, "apagar", espera=5)
                p.terminate()
        _decir("Cerré las dos instancias.")


if __name__ == "__main__":
    main()
