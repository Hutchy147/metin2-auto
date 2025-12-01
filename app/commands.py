from typing import Dict

from core.inventory import crop_by_template, crop_inventory_from_frame


class Command:
    def execute(self, text: str, services: "Services") -> None:  # type: ignore[name-defined]
        raise NotImplementedError


class ScreenCommand(Command):
    def execute(self, text: str, services: "Services") -> None:  # type: ignore[name-defined]
        frame = services.screen.capture_monitor()
        services.telegram.send_photo(frame, "📸 Captura completa de pantalla")


class ExpCommand(Command):
    def execute(self, text: str, services: "Services") -> None:  # type: ignore[name-defined]
        frame = services.screen.capture_monitor()
        crop = crop_by_template(frame, "nivel_exp.png")
        if crop is None:
            services.telegram.send_message("⚠️ No encontré la barra de EXP en pantalla.")
        else:
            services.telegram.send_photo(crop, "⭐ Progreso de EXP actual")


class InventarioCommand(Command):
    def execute(self, text: str, services: "Services") -> None:  # type: ignore[name-defined]
        frame = services.screen.capture_monitor()
        crop = crop_inventory_from_frame(frame, "inventario_items.png")
        if crop is None:
            services.telegram.send_message("⚠️ No encontré el inventario en pantalla (¿está abierto?).")
        else:
            services.telegram.send_photo(crop, "📦 Inventario actual")


COMMANDS: Dict[str, Command] = {
    "screen": ScreenCommand(),
    "exp": ExpCommand(),
    "inventario": InventarioCommand(),
}


def handle_command(text: str, services: "Services") -> None:  # type: ignore[name-defined]
    cmd_text = text.strip().lower()
    cmd = COMMANDS.get(cmd_text)
    if cmd:
        cmd.execute(text, services)
    else:
        services.telegram.send_message("❓ Comando no reconocido. Usá: exp, inventario, screen")
