"""Configuración del proyecto.

- Los secretos (token y chat de Telegram) se leen de `.env` o de variables de
  entorno. Nunca se guardan en `config.json`.
- El resto (qué capturar, intervalos, ítems) vive en `config.json`, que edita el HUD.
"""
import json
import logging
import os
from typing import Any, Dict

from dotenv import load_dotenv

log = logging.getLogger(__name__)

# BASE_DIR = raíz del proyecto (metin2-auto)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
ENV_PATH = os.path.join(BASE_DIR, ".env")

ITEMS_DIR = os.path.join(BASE_DIR, "item_templates")
TEMPLATES_DIR = os.path.join(BASE_DIR, "core_templates")

SECRET_KEYS = ("telegram_bot_token", "telegram_chat_id")

DEFAULT_CONFIG: Dict[str, Any] = {
    "capture_mode": "ventana",  # "ventana": sigue a la ventana del juego · "monitor": monitor_index entero
    "game_window": "",          # parte del título de la ventana del juego; vacío = M2_VENTANA del .env
    "monitor_index": 1,
    "telegram_enabled": True,
    "check_interval_seconds": 2.0,
    "heartbeat_seconds": 60,
    "items": [],  # ítems a buscar en el inventario: {id, name, template, tracked}
}


def ensure_dirs() -> None:
    os.makedirs(ITEMS_DIR, exist_ok=True)
    os.makedirs(TEMPLATES_DIR, exist_ok=True)


def load_config() -> Dict[str, Any]:
    """Devuelve la config completa: config.json + defaults + secretos del .env."""
    ensure_dirs()
    cfg = dict(DEFAULT_CONFIG)

    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except (OSError, json.JSONDecodeError) as e:
            log.warning("config.json ilegible (%s); uso los valores por defecto.", e)

    if not isinstance(cfg.get("items"), list):
        cfg["items"] = []

    load_dotenv(ENV_PATH)
    if not str(cfg.get("game_window", "")).strip():
        cfg["game_window"] = os.getenv("M2_VENTANA", "metin2").strip()
    # El .env manda. Si quedó un token viejo en config.json, se usa solo como
    # respaldo y se borra en el próximo guardado.
    cfg["telegram_bot_token"] = os.getenv("TELEGRAM_BOT_TOKEN", cfg.get("telegram_bot_token", "")).strip()
    cfg["telegram_chat_id"] = os.getenv("TELEGRAM_CHAT_ID", str(cfg.get("telegram_chat_id", ""))).strip()
    return cfg


def save_config(cfg: Dict[str, Any]) -> None:
    """Guarda config.json sin los secretos."""
    ensure_dirs()
    to_save = {k: v for k, v in {**DEFAULT_CONFIG, **cfg}.items() if k not in SECRET_KEYS}
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(to_save, f, ensure_ascii=False, indent=2)


def update_config_keys(**values: Any) -> None:
    """Cambia solo esas claves de config.json, sin tocar el resto."""
    current: Dict[str, Any] = {}
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                current = json.load(f)
        except (OSError, json.JSONDecodeError):
            current = {}
    current.update(values)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in current.items() if k not in SECRET_KEYS}, f, ensure_ascii=False, indent=2)
