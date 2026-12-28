"""Configuración del proyecto.

- La ventana del juego (M2_VENTANA) se lee de `.env` o de variables de
  entorno; si no, de `game_window` en `config.json`.
- El resto (qué capturar, vida, pausas) vive en `config.json`, que edita el HUD.
"""
import json
import logging
import os
from typing import Any, Dict

from dotenv import load_dotenv

log = logging.getLogger(__name__)

# BASE_DIR = raíz del proyecto (metin2-auto)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Varias instancias a la vez (un personaje por ventana): M2_PERFIL=a|b usa config.<perfil>.json y control/<perfil>/.
PERFIL = os.getenv("M2_PERFIL", "").strip()
# La segunda cuenta de Minar (M2_ROL, auto_m2/pareja.py) usa el mismo config.json que la líder.
CONFIG_PATH = os.path.join(BASE_DIR, f"config.{PERFIL}.json" if PERFIL and not os.getenv("M2_ROL") else "config.json")
ENV_PATH = os.path.join(BASE_DIR, ".env")

TEMPLATES_DIR = os.path.join(BASE_DIR, "core_templates")

SECRET_KEYS: tuple = ()

DEFAULT_CONFIG: Dict[str, Any] = {
    "capture_mode": "ventana",  # "ventana": sigue a la ventana del juego · "monitor": monitor_index entero
    "game_window": "",          # parte del título de la ventana del juego; vacío = M2_VENTANA del .env
    "monitor_index": 1,
}


def ensure_dirs() -> None:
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

    load_dotenv(ENV_PATH)
    if not str(cfg.get("game_window", "")).strip():
        cfg["game_window"] = os.getenv("M2_VENTANA", "metin2").strip()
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
