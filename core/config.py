import json
import os
from typing import Dict, Any

# BASE_DIR = raíz del proyecto (metin2-auto)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

# Carpetas de templates
ITEMS_DIR = os.path.join(BASE_DIR, "item_templates")
TEMPLATES_DIR = os.path.join(BASE_DIR, "core_templates")

DEFAULT_CONFIG: Dict[str, Any] = {
    "monitor_index": 1,
    "telegram_enabled": True,
    "check_interval_seconds": 2.0,
    "heartbeat_seconds": 60,
    "telegram_bot_token": "",   # completar en config.json
    "telegram_chat_id": "",     # completar en config.json
    "items": []                 # lista de ítems a trackear
}


def ensure_dirs() -> None:
    os.makedirs(ITEMS_DIR, exist_ok=True)
    os.makedirs(TEMPLATES_DIR, exist_ok=True)


def load_config() -> Dict[str, Any]:
    """
    Lee config.json (si existe) y lo mezcla con DEFAULT_CONFIG.
    Devuelve siempre un dict con todas las claves esperadas.
    """
    ensure_dirs()
    if not os.path.exists(CONFIG_PATH):
        return DEFAULT_CONFIG.copy()

    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return DEFAULT_CONFIG.copy()

    cfg = DEFAULT_CONFIG.copy()
    cfg.update(data)

    if "items" not in cfg or not isinstance(cfg["items"], list):
        cfg["items"] = []

    return cfg


def save_config(cfg: Dict[str, Any]) -> None:
    """
    Guarda cfg en config.json.
    """
    ensure_dirs()
    to_save = DEFAULT_CONFIG.copy()
    to_save.update(cfg)
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(to_save, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[CONFIG] Error al guardar config.json: {e}")
