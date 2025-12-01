import os
import threading
import time
from datetime import datetime
from typing import Dict, Any

from core.config import load_config, BASE_DIR
from core.screen_capture import ScreenCaptureService
from core.telegram_client import TelegramClient
from core.detection import EventDetector
from app.commands import handle_command

LOG_PATH = os.path.join(BASE_DIR, "eventos.log")


def log_event(text: str) -> None:
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass


class Services:
    """
    Contenedor simple de servicios para inyectar en comandos y loops.
    """
    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.screen = ScreenCaptureService(config)
        self.telegram = TelegramClient(config)


def monitor_loop(services: Services, detector: EventDetector) -> None:
    cfg = services.config
    check_interval = float(cfg.get("check_interval_seconds", 2.0))
    heartbeat_seconds = int(cfg.get("heartbeat_seconds", 60))

    print("[INFO] Iniciando monitor de pantalla (eventos automáticos)...")
    log_event(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Monitor iniciado")

    last_heartbeat = 0.0

    def on_event(ev_def: Dict[str, Any], score: float, frame) -> None:
        hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        msg_log = f"[{hora}] Evento '{ev_def['id']}' detectado (score={score:.3f})"
        print(msg_log)
        log_event(msg_log)

        message = ev_def.get("message", f"Evento {ev_def['id']} detectado.")
        services.telegram.send_message(message)
        if ev_def.get("send_screenshot", False):
            services.telegram.send_photo(frame, message)

    try:
        while True:
            frame = services.screen.capture_monitor()
            now = time.time()

            detector.process_frame(frame, now, on_event)

            if now - last_heartbeat >= heartbeat_seconds:
                hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                hb_msg = f"[HEARTBEAT {hora}] Monitor activo."
                print(hb_msg)
                log_event(hb_msg)
                last_heartbeat = now

            time.sleep(check_interval)

    except KeyboardInterrupt:
        print("\n[INFO] Monitor detenido por el usuario.")
        log_event(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Monitor detenido por el usuario")


def commands_loop(services: Services) -> None:
    print("[INFO] Iniciando loop de comandos Telegram...")
    services.telegram.send_message("🤖 Bot listo. Comandos disponibles: exp, inventario, screen")
    last_update_id = None
    try:
        while True:
            updates = services.telegram.get_updates(last_update_id, timeout=10)
            for upd in updates:
                last_update_id = upd["update_id"] + 1
                msg = upd.get("message")
                if not msg:
                    continue
                text = msg.get("text", "")
                if not text:
                    continue
                print(f"[CMD] {text}")
                handle_command(text, services)
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[INFO] Loop de comandos detenido por el usuario.")
        log_event(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Loop de comandos detenido por el usuario")


def main() -> None:
    cfg = load_config()
    services = Services(cfg)
    detector = EventDetector()

    t_monitor = threading.Thread(target=monitor_loop, args=(services, detector), daemon=True)
    t_monitor.start()

    commands_loop(services)


if __name__ == "__main__":
    main()
