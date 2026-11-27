"""Cliente mínimo de la API de bots de Telegram.

Cada llamada revisa la respuesta: si Telegram dice que no (token inválido, chat
equivocado, el bot no tiene permiso), se loguea la descripción del error en
vez de fallar en silencio.
"""
import logging
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
import requests

log = logging.getLogger(__name__)

API_URL = "https://api.telegram.org/bot{token}/{method}"


class TelegramError(RuntimeError):
    pass


class TelegramClient:
    def __init__(self, config: Dict[str, Any]) -> None:
        self.update_config(config)

    def update_config(self, config: Dict[str, Any]) -> None:
        self.token = str(config.get("telegram_bot_token") or "").strip()
        self.chat_id = str(config.get("telegram_chat_id") or "").strip()
        self.enabled = bool(config.get("telegram_enabled", True)) and bool(self.token)
        if config.get("telegram_enabled", True) and not self.token:
            log.warning("Telegram activado pero falta TELEGRAM_BOT_TOKEN en .env: no se mandan avisos.")

    # -- bajo nivel ---------------------------------------------------------

    def call(self, method: str, timeout: float = 15, **kwargs: Any) -> Any:
        """Llama a un método de la API y devuelve `result`, o lanza TelegramError."""
        url = API_URL.format(token=self.token, method=method)
        try:
            r = requests.post(url, timeout=timeout, **kwargs)
        except requests.RequestException as e:
            raise TelegramError(f"{method}: sin conexión con Telegram ({e.__class__.__name__})") from e
        try:
            data = r.json()
        except ValueError as e:
            raise TelegramError(f"{method}: respuesta inválida (HTTP {r.status_code})") from e
        if not data.get("ok"):
            raise TelegramError(f"{method}: {data.get('description', 'error desconocido')} (HTTP {r.status_code})")
        return data["result"]

    def _safe(self, method: str, **kwargs: Any) -> bool:
        if not self.enabled:
            return False
        if not self.chat_id:
            log.warning("Falta TELEGRAM_CHAT_ID en .env: corré `python -m tools.telegram_check`.")
            return False
        try:
            self.call(method, **kwargs)
            return True
        except TelegramError as e:
            log.error("[Telegram] %s", e)
            return False

    # -- alto nivel ---------------------------------------------------------

    def send_message(self, text: str) -> bool:
        return self._safe("sendMessage", data={"chat_id": self.chat_id, "text": text})

    def send_photo(self, frame: np.ndarray, caption: str = "") -> bool:
        ok, buf = cv2.imencode(".jpg", np.ascontiguousarray(frame), [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            log.error("[Telegram] No se pudo codificar la captura.")
            return False
        return self._safe(
            "sendPhoto",
            timeout=30,
            data={"chat_id": self.chat_id, "caption": caption[:1024]},
            files={"photo": ("captura.jpg", buf.tobytes(), "image/jpeg")},
        )

    def get_updates(self, offset: Optional[int] = None, timeout: int = 25) -> List[Dict[str, Any]]:
        """Long polling. Devuelve [] si falla, después de loguear el motivo."""
        if not self.enabled:
            return []
        params: Dict[str, Any] = {"timeout": timeout, "allowed_updates": '["message"]'}
        if offset is not None:
            params["offset"] = offset
        try:
            return self.call("getUpdates", timeout=timeout + 10, data=params)
        except TelegramError as e:
            log.error("[Telegram] %s", e)
            return []

    def is_authorized(self, message: Dict[str, Any]) -> bool:
        """Solo se aceptan comandos del chat configurado."""
        return bool(self.chat_id) and str(message.get("chat", {}).get("id")) == self.chat_id
