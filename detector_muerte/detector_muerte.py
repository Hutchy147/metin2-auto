import os
import time
import threading
from datetime import datetime

import cv2
import numpy as np
import requests
from mss import mss
import winsound

# ============================================================
# CONFIGURACIÓN GENERAL
# ============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Revisión de pantalla (eventos automáticos)
CHECK_INTERVAL_SECONDS = 2      # cada cuántos segundos mirar la pantalla
HEARTBEAT_SECONDS = 60          # cada cuánto escribir que sigue vivo
THRESHOLD = 0.80                # umbral por defecto (se puede sobreescribir por evento)

# Si querés fijar región manual, descomentá:
# MONITOR_REGION = {"left": 0, "top": 0, "width": 1920, "height": 1080}
MONITOR_REGION = None           # None = pantalla completa principal

# Sonido de alerta
SOUND_PATH = os.path.join(BASE_DIR, "alerta.wav")

# Log de eventos
LOG_PATH = os.path.join(BASE_DIR, "eventos.log")

def log_event(text: str) -> None:
    """Guarda eventos en eventos.log."""
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        # No interrumpir la ejecución por problemas de log
        pass

# ============================================================
# CONFIGURACIÓN TELEGRAM
# ============================================================

TELEGRAM_ENABLED = True
TELEGRAM_BOT_TOKEN = "***REMOVED***"
TELEGRAM_CHAT_ID = "***REMOVED***"

BASE_URL = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"

# ============================================================
# DEFINICIÓN DE EVENTOS AUTOMÁTICOS (por templates)
# SOLO cosas importantes: muerte / desconexión / teletransporte
# ============================================================

EVENTS = [
    {
        "id": "muerte",
        "file": "muerte_template.png",
        "message": "⚠️ ALERTA: Tu personaje HA MUERTO.",
        "cooldown": 30,       # 1 alerta cada 30s como máximo
        "send_screenshot": True,
        "threshold": 0.85,    # un poco más exigente
    },
    {
        "id": "desconexion_menu",
        "file": "desconexion_menu.png",
        "message": "❌ Desconectado: apareció el menú de desconexión.",
        "cooldown": 60,
        "send_screenshot": True,
        "threshold": 0.80,
    },
    {
        "id": "teletransporte",
        "file": "teletransporte_carga.png",
        "message": "🔄 Teletransporte / pantalla de carga detectada.",
        "cooldown": 120,      # máx 1 aviso cada 2 min
        "send_screenshot": False,
        "threshold": 0.75,    # algo más tolerante
    },
    # Si algún día querés que inventario/exp tiren alerta sola, se agregan acá.
]

# ============================================================
# COMANDOS DEL BOT → usan templates para recortes
# ============================================================

COMMAND_TEMPLATES = {
    "exp": "nivel_exp.png",            # bolitas de exp
    "inventario": "inventario_items.png",  # header "Inventario"
}

# tamaño aproximado del inventario COMPLETO (ajustar si hace falta)
INVENTORY_WIDTH = 210
INVENTORY_HEIGHT = 466

# ============================================================
# TELEGRAM: UTILIDADES
# ============================================================

def send_telegram_message(text: str) -> None:
    if not TELEGRAM_ENABLED:
        return
    try:
        requests.post(
            f"{BASE_URL}/sendMessage",
            data={"chat_id": TELEGRAM_CHAT_ID, "text": text},
            timeout=10,
        )
    except Exception as e:
        print(f"[Telegram] Error al enviar mensaje: {e}")


def send_telegram_photo(frame: np.ndarray, caption: str = "") -> None:
    if not TELEGRAM_ENABLED:
        return
    try:
        ok, buf = cv2.imencode(".jpg", frame)
        if not ok:
            print("[Telegram] Error al codificar la imagen.")
            return

        requests.post(
            f"{BASE_URL}/sendPhoto",
            data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption},
            files={"photo": ("captura.jpg", buf.tobytes(), "image/jpeg")},
            timeout=20,
        )
    except Exception as e:
        print(f"[Telegram] Error al enviar foto: {e}")


def get_updates(offset=None):
    """Lee mensajes enviados al bot."""
    params = {"timeout": 10}
    if offset is not None:
        params["offset"] = offset
    try:
        r = requests.get(f"{BASE_URL}/getUpdates", params=params, timeout=20)
        return r.json().get("result", [])
    except Exception as e:
        print(f"[Telegram] Error en getUpdates: {e}")
        return []

# ============================================================
# CAPTURA DE PANTALLA
# ============================================================

def get_monitor_region(sct) -> dict:
    """Devuelve la región de pantalla a capturar."""
    if MONITOR_REGION is not None:
        return MONITOR_REGION

    monitor = sct.monitors[1]  # pantalla principal
    region = {
        "left": monitor["left"],
        "top": monitor["top"],
        "width": monitor["width"],
        "height": monitor["height"],
    }
    print(f"[INFO] Usando pantalla completa: {region}")
    return region


def screenshot_region(sct, monitor: dict) -> np.ndarray:
    """Captura la región indicada."""
    img = np.array(sct.grab(monitor))
    return img[:, :, :3]  # BGRA -> BGR


def screenshot_full() -> np.ndarray:
    """Captura pantalla completa (para comandos)."""
    sct = mss()
    monitor = sct.monitors[1]
    img = np.array(sct.grab(monitor))
    return img[:, :, :3]

# ============================================================
# CARGA Y USO DE TEMPLATES
# ============================================================

def load_templates_for_events():
    """Carga templates de los eventos definidos."""
    loaded = []
    for ev in EVENTS:
        path = os.path.join(BASE_DIR, ev["file"])
        template = cv2.imread(path, cv2.IMREAD_COLOR)
        if template is None:
            print(f"[WARN] No se pudo cargar template {ev['file']} (evento {ev['id']}).")
            continue
        print(f"[INFO] Template '{ev['id']}' cargado desde {path}")
        loaded.append((ev, template))
    return loaded


def detect_template(screen: np.ndarray, template: np.ndarray, threshold: float):
    """Devuelve (detectado: bool, score: float, top_left: (x,y))."""
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)
    return max_val >= threshold, max_val, max_loc


def crop_by_template(frame: np.ndarray, template_path: str):
    """
    Busca 'template_path' dentro de 'frame' y devuelve el recorte exacto
    del template. (Se usa para exp).
    """
    tmpl = cv2.imread(template_path, cv2.IMREAD_COLOR)
    if tmpl is None:
        print(f"[WARN] No se pudo leer template {template_path}")
        return None

    found, score, max_loc = detect_template(frame, tmpl, THRESHOLD)
    print(f"[DEBUG] match {os.path.basename(template_path)} score={score:.3f}")

    if not found:
        return None

    h, w = tmpl.shape[:2]
    x, y = max_loc
    return frame[y:y + h, x:x + w]


def crop_inventory_from_frame(frame: np.ndarray, header_template_path: str):
    """
    Usa el header del inventario como ancla y recorta la ventana completa.
    Asume que el header tiene el mismo ancho que el inventario completo.
    """
    tmpl = cv2.imread(header_template_path, cv2.IMREAD_COLOR)
    if tmpl is None:
        print(f"[WARN] No se pudo leer template {header_template_path}")
        return None

    found, score, max_loc = detect_template(frame, tmpl, THRESHOLD)
    print(f"[DEBUG] match inventario header score={score:.3f}")

    if not found:
        return None

    x_header, y_header = max_loc

    # recorte: desde el header hacia abajo el alto completo del inventario
    x0 = x_header
    y0 = y_header
    x1 = x0 + INVENTORY_WIDTH
    y1 = y0 + INVENTORY_HEIGHT

    # seguridad para no salir de la imagen
    h_frame, w_frame = frame.shape[:2]
    x0 = max(0, min(x0, w_frame - 1))
    y0 = max(0, min(y0, h_frame - 1))
    x1 = max(1, min(x1, w_frame))
    y1 = max(1, min(y1, h_frame))

    return frame[y0:y1, x0:x1]

# ============================================================
# LOOP 1: MONITOREO AUTOMÁTICO DE EVENTOS
# ============================================================

def screen_monitor_loop():
    print("[INFO] Iniciando monitor de pantalla (eventos automáticos)...")
    log_event(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Monitor iniciado")

    templates = load_templates_for_events()
    if not templates:
        print("[ERROR] No se cargó ningún template para eventos.")
        log_event("ERROR: no se cargó ningún template para eventos.")
        return

    last_event_time = {ev["id"]: 0.0 for (ev, _) in templates}

    sct = mss()
    monitor_region = get_monitor_region(sct)

    last_heartbeat = 0.0

    try:
        while True:
            frame = screenshot_region(sct, monitor_region)

            # Revisar todos los eventos
            for ev, template in templates:
                ev_id = ev["id"]
                ev_threshold = ev.get("threshold", THRESHOLD)
                detected, score, _ = detect_template(frame, template, ev_threshold)

                if detected:
                    now = time.time()
                    # Cooldown por evento
                    if now - last_event_time[ev_id] >= ev["cooldown"]:
                        last_event_time[ev_id] = now
                        hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                        msg_log = f"[{hora}] Evento '{ev_id}' detectado (score={score:.3f})"
                        print(msg_log)
                        log_event(msg_log)

                        # Sonido
                        try:
                            winsound.PlaySound(
                                SOUND_PATH,
                                winsound.SND_FILENAME | winsound.SND_ASYNC
                            )
                        except Exception as e:
                            print(f"[Sonido] Error al reproducir {SOUND_PATH}: {e}")
                            log_event(f"[{hora}] Error sonido: {e}")

                        # Mensaje Telegram
                        send_telegram_message(ev["message"])

                        # Captura si corresponde
                        if ev.get("send_screenshot", False):
                            send_telegram_photo(frame, ev["message"])

            # Heartbeat
            now = time.time()
            if now - last_heartbeat >= HEARTBEAT_SECONDS:
                hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                hb_msg = f"[HEARTBEAT {hora}] Monitor activo. Plantillas: {len(templates)}"
                print(hb_msg)
                log_event(hb_msg)
                last_heartbeat = now

            time.sleep(CHECK_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print("\n[INFO] Monitor de pantalla detenido por el usuario.")
        log_event(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Monitor detenido por el usuario")


# ============================================================
# LOOP 2: COMANDOS POR TELEGRAM (exp, inventario, screen)
# ============================================================

def bot_commands_loop():
    print("[INFO] Iniciando loop de comandos Telegram...")
    last_update_id = None
    send_telegram_message(
        "🤖 Bot listo. Comandos disponibles: exp, inventario, screen"
    )

    try:
        while True:
            updates = get_updates(last_update_id)

            for upd in updates:
                last_update_id = upd["update_id"] + 1

                msg = upd.get("message")
                if not msg:
                    continue

                text = msg.get("text", "").strip().lower()
                if not text:
                    continue

                print(f"[CMD] {text}")

                if text == "screen":
                    frame = screenshot_full()
                    send_telegram_photo(frame, "📸 Captura completa de pantalla")
                    continue

                if text == "exp":
                    template_path = os.path.join(BASE_DIR, COMMAND_TEMPLATES["exp"])
                    frame = screenshot_full()
                    crop = crop_by_template(frame, template_path)
                    if crop is None:
                        send_telegram_message(
                            "⚠️ No encontré la barra de EXP en pantalla."
                        )
                    else:
                        send_telegram_photo(crop, "⭐ Progreso de EXP actual")
                    continue

                if text == "inventario":
                    header_path = os.path.join(BASE_DIR, COMMAND_TEMPLATES["inventario"])
                    frame = screenshot_full()
                    crop = crop_inventory_from_frame(frame, header_path)
                    if crop is None:
                        send_telegram_message(
                            "⚠️ No encontré el inventario en pantalla (¿está abierto?)."
                        )
                    else:
                        send_telegram_photo(crop, "📦 Inventario actual")
                    continue

                # Comando desconocido
                send_telegram_message(
                    "❓ Comando no reconocido. Usá: exp, inventario, screen"
                )

            time.sleep(1)

    except KeyboardInterrupt:
        print("\n[INFO] Loop de comandos detenido por el usuario.")
        log_event(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Loop de comandos detenido por el usuario")


# ============================================================
# MAIN
# ============================================================

def main():
    print("[INFO] Iniciando sistema completo (monitor + comandos Telegram)...")

    # Hilo para monitoreo automático
    t_monitor = threading.Thread(target=screen_monitor_loop, daemon=True)
    t_monitor.start()

    # En el hilo principal corremos los comandos del bot
    bot_commands_loop()


if __name__ == "__main__":
    main()
