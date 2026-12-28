"""Muestra en vivo el canal y cada línea nueva del chat con su clase y la hora.  .venv\\Scripts\\python.exe -m tools.ver_chat

Solo mira la pantalla: no toca teclas ni mouse. Las líneas que no reconoce quedan recortadas en vetas/ver_chat/casos/.
Se corta con Ctrl+C. Como lee cuando el juego está a la vista, no lo tapes con la consola.
"""
import os
import time

from core import canal, chat
from core.config import BASE_DIR, load_config
from core.diario import Diario
from core.screen_capture import ScreenCaptureService

CADA = 0.1      # s entre lecturas


def main() -> None:
    captura = ScreenCaptureService(load_config())
    lector = chat.LectorChat(Diario(os.path.join(str(BASE_DIR), "vetas", "ver_chat", "casos")))
    aviso, primera, en_canal = "", True, None
    print("Leyendo el chat. Ctrl+C para cortar.", flush=True)
    try:
        while True:
            frame = captura.capture()
            alto, ancho = frame.shape[:2]
            problema = ""
            if captura.covered:
                problema = "El juego está tapado por otra ventana: no leo."
            elif (ancho, alto) != (800, 600):
                problema = f"La captura es de {ancho}×{alto} y tiene que ser de 800×600: no leo. ({captura.source})"
            if problema != aviso:
                print(problema or "Leyendo de nuevo.", flush=True)
                aviso = problema
            if not problema:
                if primera:
                    print("Ya estaban:", ", ".join(l.clase for l in chat.leer_lineas(frame)) or "nada", flush=True)
                    primera = False
                ch = canal.leer_canal(frame)
                if ch is not None and ch != en_canal:
                    print(time.strftime("%H:%M:%S"), f"canal CH{ch}", flush=True)
                    en_canal = ch
                for linea in lector.leer(frame):
                    print(time.strftime("%H:%M:%S"), linea.clase, flush=True)
            time.sleep(CADA)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
