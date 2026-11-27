"""Monitor de pantalla + bot de Telegram.

Dos hilos:
- monitor: captura la pantalla cada N segundos y avisa si detecta un evento.
- comandos: escucha los mensajes del chat autorizado y responde.

Se corre desde la raíz del proyecto:  python -m app.detector_app
"""
import logging
import os
import sys
import threading
import time
from collections import Counter
from datetime import datetime
from typing import Any, Dict, Optional

from app.commands import HELP_TEXT, handle_command
from core.config import BASE_DIR, load_config
from core.detection import EventDetector
from core.screen_capture import ScreenCaptureService
from core.telegram_client import TelegramClient

LOG_PATH = os.path.join(BASE_DIR, "eventos.log")
log = logging.getLogger("detector")


def setup_logging() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(), logging.FileHandler(LOG_PATH, encoding="utf-8")],
    )


class Services:
    """Lo que comparten los dos hilos y los comandos."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.screen = ScreenCaptureService(config)
        self.telegram = TelegramClient(config)
        self.started_at = time.time()
        self.last_capture_at: Optional[float] = None
        self.event_counts: Counter = Counter()
        self.stop = threading.Event()


COVERED_WARN_SECONDS = 60


def monitor_loop(services: Services, detector: EventDetector) -> None:
    cfg = services.config
    interval = float(cfg.get("check_interval_seconds", 2.0))
    heartbeat = int(cfg.get("heartbeat_seconds", 60))
    last_heartbeat = 0.0
    consecutive_errors = 0
    covered_since: Optional[float] = None  # desde cuándo está tapado el juego
    covered_warned = False

    def on_event(ev: Dict[str, Any], score: float, frame) -> None:
        services.event_counts[ev["id"]] += 1
        log.info("Evento '%s' detectado (score=%.3f)", ev["id"], score)
        message = ev.get("message", f"Evento {ev['id']}")
        hora = datetime.now().strftime("%H:%M:%S")
        if ev.get("send_screenshot"):
            services.telegram.send_photo(frame, f"{message}\n🕒 {hora}")
        else:
            services.telegram.send_message(f"{message}\n🕒 {hora}")

    log.info("Monitor iniciado (cada %.1fs, captura por %s «%s»).", interval, cfg.get("capture_mode"),
             cfg.get("game_window") if cfg.get("capture_mode") == "ventana" else cfg.get("monitor_index"))
    while not services.stop.is_set():
        try:
            frame = services.screen.capture()
            services.last_capture_at = now = time.time()
            if services.screen.covered:
                # Lo capturado no es el juego: analizarlo daría falsos negativos.
                covered_since = covered_since or now
                if not covered_warned and now - covered_since >= COVERED_WARN_SECONDS:
                    services.telegram.send_message(
                        "🙈 La ventana del juego está tapada hace más de un minuto: "
                        "así no puedo ver si pasa algo. Traela al frente.")
                    covered_warned = True
            else:
                if covered_warned:
                    services.telegram.send_message("👀 Ya veo el juego otra vez.")
                covered_since, covered_warned = None, False
                detector.process_frame(frame, now, on_event)
            consecutive_errors = 0
        except Exception:
            # Un error en una captura no tiene que matar el monitor.
            consecutive_errors += 1
            log.exception("Falló una vuelta del monitor (%d seguidas).", consecutive_errors)
            if consecutive_errors == 5:
                services.telegram.send_message("⚠️ El monitor falló 5 veces seguidas. Revisá eventos.log.")

        now = time.time()
        if now - last_heartbeat >= heartbeat:
            log.info("Heartbeat: monitor activo.")
            last_heartbeat = now
        services.stop.wait(interval)


def commands_loop(services: Services) -> None:
    tg = services.telegram
    if not tg.enabled:
        log.warning("Telegram desactivado: solo corre el monitor (se loguea en eventos.log).")
        while not services.stop.wait(1):  # con timeout para que Ctrl+C corte en Windows
            pass
        return

    # Descarta los mensajes viejos que quedaron en cola mientras el bot estaba apagado.
    pending = tg.get_updates(timeout=0)
    offset = pending[-1]["update_id"] + 1 if pending else None

    tg.send_message("🤖 Bot listo.\n\n" + HELP_TEXT)
    log.info("Escuchando comandos de Telegram…")
    while not services.stop.is_set():
        updates = tg.get_updates(offset)
        if not updates:
            services.stop.wait(1)  # si hubo error, no martillar la API
        for upd in updates:
            offset = upd["update_id"] + 1
            msg = upd.get("message") or {}
            text = msg.get("text", "")
            if not text:
                continue
            if not tg.is_authorized(msg):
                log.warning("Comando ignorado de un chat no autorizado (%s).", msg.get("chat", {}).get("id"))
                continue
            log.info("Comando: %s", text)
            try:
                handle_command(text, services)
            except Exception:
                log.exception("Falló el comando %r", text)
                tg.send_message("⚠️ Ese comando falló. Revisá eventos.log.")


def main() -> None:
    setup_logging()
    services = Services(load_config())
    detector = EventDetector()
    threading.Thread(target=monitor_loop, args=(services, detector), daemon=True, name="monitor").start()
    try:
        commands_loop(services)
    except KeyboardInterrupt:
        pass
    finally:
        services.stop.set()
        log.info("Detenido.")


if __name__ == "__main__":
    main()
