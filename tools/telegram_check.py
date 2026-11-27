"""Diagnóstico de Telegram: python -m tools.telegram_check

1. Verifica que TELEGRAM_BOT_TOKEN sea válido (getMe).
2. Si falta TELEGRAM_CHAT_ID, lo busca en los últimos mensajes que recibió el bot.
3. Manda un mensaje de prueba al chat configurado.
"""
import sys

from core.config import load_config
from core.telegram_client import TelegramClient, TelegramError


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    tg = TelegramClient({**cfg, "telegram_enabled": True})

    if not tg.token:
        print("✗ Falta TELEGRAM_BOT_TOKEN. Copiá .env.example a .env y pegá el token de @BotFather.")
        return 1

    try:
        me = tg.call("getMe")
    except TelegramError as e:
        print(f"✗ El token no sirve: {e}")
        print("  Pedí uno nuevo en @BotFather → /mybots → API Token.")
        return 1
    print(f"✓ Token válido: @{me['username']}")

    if not tg.chat_id:
        try:
            updates = tg.call("getUpdates", data={"timeout": 0})
        except TelegramError as e:
            print(f"✗ No pude leer mensajes: {e}")
            print("  Si el bot tiene un webhook configurado, borralo con deleteWebhook.")
            return 1
        chats = {str(u["message"]["chat"]["id"]): u["message"]["chat"] for u in updates if "message" in u}
        if not chats:
            print(f"✗ Falta TELEGRAM_CHAT_ID. Mandale cualquier mensaje a @{me['username']} y volvé a correr esto.")
            return 1
        print("Chats que le escribieron al bot:")
        for cid, chat in chats.items():
            print(f"  TELEGRAM_CHAT_ID={cid}   ({chat.get('first_name') or chat.get('title', '')})")
        print("Copiá la línea que corresponda a tu .env y volvé a correr esto.")
        return 1

    try:
        tg.call("sendMessage", data={"chat_id": tg.chat_id, "text": "✅ metin2-auto: Telegram configurado."})
    except TelegramError as e:
        print(f"✗ No pude mandar al chat {tg.chat_id}: {e}")
        print("  Revisá el número, y que le hayas escrito al bot al menos una vez (/start).")
        return 1
    print(f"✓ Mensaje de prueba enviado al chat {tg.chat_id}. Todo listo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
