from typing import Optional, List, Dict, Any

import cv2
import numpy as np
import requests

from .config import load_config


class TelegramClient:
    def __init__(self, config: Optional[dict] = None) -> None:
        self.config = config or load_config()
        self.enabled = bool(self.config.get("telegram_enabled", True))
        self.token = str(self.config.get("telegram_bot_token") or "PON_TU_TOKEN")
        self.chat_id = str(self.config.get("telegram_chat_id") or "PON_TU_CHAT_ID")
        self.base_url = f"https://api.telegram.org/bot{self.token}"

    def update_config(self, config: dict) -> None:
        self.config = config
        self.enabled = bool(self.config.get("telegram_enabled", True))
        self.token = str(self.config.get("telegram_bot_token") or "PON_TU_TOKEN")
        self.chat_id = str(self.config.get("telegram_chat_id") or "PON_TU_CHAT_ID")
        self.base_url = f"https://api.telegram.org/bot{self.token}"

    def send_message(self, text: str) -> None:
        if not self.enabled:
            return
        try:
            requests.post(
                f"{self.base_url}/sendMessage",
                data={"chat_id": self.chat_id, "text": text},
                timeout=10,
            )
        except Exception as e:
            print(f"[Telegram] Error al enviar mensaje: {e}")

    def send_photo(self, frame: np.ndarray, caption: str = "") -> None:
        if not self.enabled:
            return
        try:
            ok, buf = cv2.imencode(".jpg", frame)
            if not ok:
                print("[Telegram] Error al codificar imagen.")
                return
            files = {
                "photo": ("captura.jpg", buf.tobytes(), "image/jpeg"),
            }
            data = {"chat_id": self.chat_id, "caption": caption}
            requests.post(
                f"{self.base_url}/sendPhoto",
                data=data,
                files=files,
                timeout=20,
            )
        except Exception as e:
            print(f"[Telegram] Error al enviar foto: {e}")

    def get_updates(self, offset: Optional[int] = None, timeout: int = 10) -> List[Dict[str, Any]]:
        if not self.enabled:
            return []
        params: Dict[str, Any] = {"timeout": timeout}
        if offset is not None:
            params["offset"] = offset
        try:
            r = requests.get(f"{self.base_url}/getUpdates", params=params, timeout=timeout + 5)
            data = r.json()
            return data.get("result", [])
        except Exception as e:
            print(f"[Telegram] Error en getUpdates: {e}")
            return []
