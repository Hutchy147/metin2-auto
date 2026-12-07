"""Revisa que todo esté listo antes de probar en vivo (solo lee: no manda teclas ni clics).  python -m tools.preflight"""
import os
import sys

from core import windows
from core.config import BASE_DIR, TEMPLATES_DIR, load_config

OK, MAL, AVISO = "✅", "❌", "⚠️"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cfg, fallos = load_config(), 0

    def linea(estado, texto):
        nonlocal fallos
        fallos += estado == MAL
        print(f"{estado} {texto}")

    hwnd = windows.find_window(str(cfg.get("game_window", "metin2")))
    linea(OK if hwnd else MAL, "ventana del juego abierta")
    if hwnd:
        r = windows.client_rect(hwnd)
        linea(OK if r and (r["width"], r["height"]) == (800, 600) else MAL,
              f"resolución del juego {r and (r['width'], r['height'])} (tiene que ser 800×600)")
        linea(OK if not windows.is_minimized(hwnd) else MAL, "ventana no minimizada")
        from core.screen_capture import ScreenCaptureService
        from core.scale import read_exp, SCALE
        from core import vista
        frame = ScreenCaptureService(cfg).capture()
        SCALE.update(frame)
        linea(OK if read_exp(frame) else AVISO, "barra de EXP a la vista (ancla del HUD)")
        v = vista.detectar(frame)
        linea(OK, f"detector de mobs funciona ({len(v.mobs)} mobs, {len(v.desconocidos)} desconocidos en pantalla)")
    for nombre in ("arma", "pico"):
        linea(OK if os.path.exists(os.path.join(TEMPLATES_DIR, "equipo", f"{nombre}.png")) else AVISO,
              f"captura del {nombre} (python -m tools.capturar_equipo {nombre}) — sin ella la defensa queda apagada")
    linea(OK if isinstance(cfg.get("equipo"), dict) and cfg["equipo"].get("region") else AVISO,
          "zona del inventario (python -m tools.capturar_equipo inventario)")
    ruta_mapa = os.path.join(BASE_DIR, "mapas", f"{cfg.get('mapa', 'templo_hwang')}.json")
    linea(OK if os.path.exists(ruta_mapa) else MAL, f"mapa {os.path.basename(ruta_mapa)}")
    linea(OK if (cfg.get("control") or {}).get("activo") else AVISO, "control por archivo activo (para que Claude pueda probar)")
    linea(OK if cfg.get("minar_modo") == "radar" else AVISO, f"minar_modo = {cfg.get('minar_modo')!r} (para minar tiene que ser 'radar')")
    print(f"\n{'Todo listo.' if not fallos else f'{fallos} cosa(s) por arreglar antes de probar.'}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
