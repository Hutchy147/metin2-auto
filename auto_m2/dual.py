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


def _job_que_mata_a_los_hijos():
    """Job Object de Windows con KILL_ON_JOB_CLOSE: si el lanzador se cierra (aunque sea con la X de la consola), los
    hijos mueren con él. Devuelve el handle (hay que mantenerlo vivo) o None."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class _BASIC(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class _IO(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("r1", "r2", "r3", "w1", "w2", "w3")]

    class _EXT(ctypes.Structure):
        _fields_ = [("Basic", _BASIC), ("Io", _IO), ("p1", ctypes.c_size_t), ("p2", ctypes.c_size_t), ("p3", ctypes.c_size_t), ("p4", ctypes.c_size_t)]

    k = ctypes.windll.kernel32
    k.CreateJobObjectW.restype = wintypes.HANDLE
    job = k.CreateJobObjectW(None, None)
    info = _EXT()
    info.Basic.LimitFlags = 0x2000                       # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
    return job


def _meter(job, proc) -> None:
    if job:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = wintypes.HANDLE
        h = k.OpenProcess(0x1F0FFF, False, proc.pid)
        k.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(h))


def _grabadora():
    """OBS graba mientras el bot mina (config.json → "obs": {"grabar", "carpeta", "escena"}; graba por defecto)."""
    try:
        with open(os.path.join(BASE_DIR, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f).get("obs") or {}
    except (OSError, ValueError):
        cfg = {}
    if not cfg.get("grabar", True):
        return None
    from core.obs import Grabadora

    def ventanas():
        return [dict(perfil=perfil, **(windows.client_rect(windows.find_window("METIN2", n)) or {}))
                for perfil, n in INSTANCIAS]
    return Grabadora(cfg.get("carpeta"), cfg.get("escena", "metin2"), avisar=_decir, ventanas=ventanas)   # la escena que captura el monitor de los clientes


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
    job = _job_que_mata_a_los_hijos()
    procesos = {}
    for perfil, n in INSTANCIAS:
        env = dict(os.environ, M2_PERFIL=perfil, M2_VENTANA_N=str(n), M2_SIN_HUD="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        p = subprocess.Popen([sys.executable, "-m", "auto_m2.automatizador"], cwd=BASE_DIR, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,   # sin stdin propio: si heredan el del lanzador, se traban mientras él espera en input()
                             stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _meter(job, p)
        procesos[perfil] = p
        threading.Thread(target=_leer, args=(perfil, p), daemon=True).start()
    _decir("Listo: A = ventana izquierda (líder), B = ventana derecha (seguidora). Comandos: minar · apagar · estado · salir")
    obs = _grabadora()
    try:
        while True:
            try:
                cmd = input().strip().lower()
            except EOFError:
                break
            if cmd == "salir":
                break
            if cmd == "minar":                       # B primero: se estaciona en la selección mientras A empieza a buscar
                if obs and not obs.grabando:
                    obs.empezar()
                for perfil in ("b", "a"):
                    _decir(f"[{perfil.upper()}] {_orden(perfil, 'prender', 'minar')}")
                    time.sleep(4)
            elif cmd in ("apagar", "estado"):
                for perfil, _n in INSTANCIAS:
                    _decir(f"[{perfil.upper()}] {_orden(perfil, cmd)}")
                if cmd == "apagar" and obs:
                    obs.parar()
            elif cmd:
                _decir("Comandos: minar · apagar · estado · salir")
    except KeyboardInterrupt:
        pass
    finally:
        for perfil, p in procesos.items():
            if p.poll() is None:
                _orden(perfil, "apagar", espera=5)
                p.terminate()
        if obs:
            obs.parar()
        _decir("Cerré las dos instancias.")


if __name__ == "__main__":
    main()
