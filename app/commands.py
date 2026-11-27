"""Comandos que se le mandan al bot por Telegram.

Acepta `/exp`, `exp` y `/exp@NombreDelBot` (lo que manda Telegram desde el
menú de comandos en un grupo).
"""
import time
from typing import TYPE_CHECKING, Callable, Dict

import cv2

from core.inventory import count_items, crop_inventory_from_frame
from core.scale import read_exp

if TYPE_CHECKING:
    from app.detector_app import Services

Handler = Callable[["Services"], None]


def cmd_screen(s: "Services") -> None:
    frame = s.screen.capture()
    s.telegram.send_photo(frame, f"📸 Captura: {s.screen.source}")


def cmd_exp(s: "Services") -> None:
    exp = read_exp(s.screen.capture())
    if exp is None:
        s.telegram.send_message("⚠️ No encontré la barra de EXP en pantalla.")
        return
    crop, percent, levels = exp
    esferas = " · ".join(f"{round(v * 100)} %" for v in levels)
    s.telegram.send_photo(cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST),
                          f"⭐ EXP: ≈ {percent:.0f} % del nivel\nEsferas: {esferas}")


def _inventory(s: "Services"):
    inv = crop_inventory_from_frame(s.screen.capture(), "inventario_items.png")
    if inv is None:
        s.telegram.send_message("⚠️ No encontré el inventario. ¿Está abierto?")
    return inv


def cmd_inventario(s: "Services") -> None:
    inv = _inventory(s)
    if inv is not None:
        s.telegram.send_photo(inv, "📦 Inventario")


def cmd_items(s: "Services") -> None:
    tracked = [i for i in s.config.get("items", []) if i.get("tracked", True)]
    if not tracked:
        s.telegram.send_message("No hay ítems trackeados. Agregalos desde el HUD, pestaña «Ítems».")
        return
    inv = _inventory(s)
    if inv is None:
        return
    counts = count_items(inv, tracked)
    lines = [f"• {name}: {n} casillero(s)" for name, n in counts.items()]
    s.telegram.send_message("🎒 Ítems en el inventario visible:\n" + "\n".join(lines))


def cmd_estado(s: "Services") -> None:
    minutos = int((time.time() - s.started_at) // 60)
    eventos = ", ".join(f"{k}: {v}" for k, v in s.event_counts.items()) or "ninguno"
    ultima = time.strftime("%H:%M:%S", time.localtime(s.last_capture_at)) if s.last_capture_at else "todavía no"
    s.telegram.send_message(
        f"🟢 Monitor activo hace {minutos} min\n"
        f"Última captura: {ultima}\n"
        f"Mirando: {s.screen.source or 'todavía nada'}\n"
        f"Eventos detectados: {eventos}"
    )


def cmd_ayuda(s: "Services") -> None:
    s.telegram.send_message(HELP_TEXT)


COMMANDS: Dict[str, Handler] = {
    "screen": cmd_screen,
    "exp": cmd_exp,
    "inventario": cmd_inventario,
    "items": cmd_items,
    "estado": cmd_estado,
    "ayuda": cmd_ayuda,
    "start": cmd_ayuda,
}

HELP_TEXT = (
    "🤖 Comandos:\n"
    "/estado — si el monitor sigue vivo y qué detectó\n"
    "/screen — captura de lo que está mirando el monitor\n"
    "/exp — barra de experiencia y el % del nivel\n"
    "/inventario — ventana del inventario\n"
    "/items — cuántos casilleros ocupa cada ítem trackeado"
)


def parse_command(text: str) -> str:
    """'/Exp@MiBot extra' -> 'exp'."""
    word = text.strip().split(maxsplit=1)[0] if text.strip() else ""
    return word.lstrip("/").split("@", 1)[0].lower()


def handle_command(text: str, services: "Services") -> bool:
    handler = COMMANDS.get(parse_command(text))
    if handler is None:
        services.telegram.send_message("❓ No conozco ese comando. Mandá /ayuda.")
        return False
    handler(services)
    return True
