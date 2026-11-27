import json

import pytest

from app.commands import COMMANDS, handle_command, parse_command
from core import config as config_mod
from core.telegram_client import TelegramClient, TelegramError


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload, self.status_code = payload, status

    def json(self):
        return self.payload


@pytest.mark.parametrize("text,expected", [
    ("exp", "exp"), ("/exp", "exp"), ("/Exp@MiBot", "exp"), ("  /estado ahora ", "estado"), ("", ""),
])
def test_parse_command(text, expected):
    assert parse_command(text) == expected


def test_error_de_telegram_trae_la_descripcion(monkeypatch):
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse({"ok": False, "description": "Unauthorized"}, 401))
    with pytest.raises(TelegramError, match="Unauthorized"):
        TelegramClient({"telegram_bot_token": "x"}).call("getMe")


def test_send_message_devuelve_false_si_falla(monkeypatch):
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse({"ok": False, "description": "chat not found"}, 400))
    tg = TelegramClient({"telegram_bot_token": "x", "telegram_chat_id": "1"})
    assert tg.send_message("hola") is False


def test_sin_token_no_intenta_mandar(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no debería llamar a la API")
    monkeypatch.setattr("requests.post", boom)
    assert TelegramClient({"telegram_bot_token": "", "telegram_chat_id": "1"}).send_message("x") is False


def test_solo_acepta_comandos_del_chat_configurado():
    tg = TelegramClient({"telegram_bot_token": "x", "telegram_chat_id": "42"})
    assert tg.is_authorized({"chat": {"id": 42}})
    assert not tg.is_authorized({"chat": {"id": 666}})
    assert not TelegramClient({"telegram_bot_token": "x", "telegram_chat_id": ""}).is_authorized({"chat": {"id": 42}})


def test_comando_desconocido_responde_ayuda():
    sent = []

    class S:
        telegram = type("T", (), {"send_message": lambda self, t: sent.append(t)})()

    assert handle_command("/cualquiera", S()) is False
    assert "/ayuda" in sent[0]
    assert {"screen", "exp", "inventario", "items", "estado", "ayuda"} <= set(COMMANDS)


def test_save_config_nunca_guarda_secretos(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    monkeypatch.setattr(config_mod, "CONFIG_PATH", str(path))
    config_mod.save_config({"monitor_index": 2, "telegram_bot_token": "secreto", "telegram_chat_id": "123"})
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["monitor_index"] == 2
    assert "telegram_bot_token" not in saved and "telegram_chat_id" not in saved
