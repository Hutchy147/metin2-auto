"""Grabación con OBS al arrancar el bot (Mateo: siempre que se arranca el bot, también la grabación).

Por obs-websocket 5 (`obsws_python`). La contraseña se lee de la configuración del propio OBS y no se guarda en ningún
lado. Mientras graba, OBS usa la carpeta y la escena del bot; al parar devuelve las que tenía, porque el mismo OBS se usa
para otros proyectos. Si OBS no está abierto o falta `obsws_python`, avisa y el bot sigue sin grabar."""
import json
import os
import time
from pathlib import Path
from typing import Callable, Optional


def _config_websocket() -> dict:
    ruta = Path(os.environ.get("APPDATA", "")) / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


class Grabadora:
    def __init__(self, carpeta: Optional[str] = None, escena: Optional[str] = None,
                 avisar: Callable[[str], None] = print, cliente=None,
                 ventanas: Optional[Callable[[], list]] = None) -> None:
        self.carpeta = carpeta or str(Path.home() / "Videos" / "Metin2")
        self.escena, self.avisar, self.cliente = escena, avisar, cliente
        self._carpeta_previa: Optional[str] = None
        self._escena_previa: Optional[str] = None
        self.grabando = False
        self.ventanas, self._ventanas = ventanas, None     # dónde estaba cada cliente: se guarda al lado del video

    def _conectar(self):
        if self.cliente is None:
            import obsws_python
            cfg = _config_websocket()
            self.cliente = obsws_python.ReqClient(host="localhost", port=int(cfg.get("server_port", 4455)),
                                                  password=cfg.get("server_password", ""), timeout=5)
        return self.cliente

    def empezar(self) -> bool:
        try:
            c = self._conectar()
            if c.get_record_status().output_active:
                self.avisar("OBS ya estaba grabando: sigo con esa grabación.")
                return True
            os.makedirs(self.carpeta, exist_ok=True)
            self._carpeta_previa = c.get_record_directory().record_directory
            c.set_record_directory(self.carpeta)
            if self.escena:
                previa = c.get_current_program_scene().current_program_scene_name
                if previa != self.escena:
                    try:
                        c.set_current_program_scene(self.escena)
                        self._escena_previa = previa
                    except Exception:
                        self.avisar(f"⚠️ OBS no tiene la escena «{self.escena}»: grabo la que está ({previa}).")
            if self.ventanas:
                try:
                    self._ventanas = self.ventanas()
                except Exception:
                    self._ventanas = None
            c.start_record()
            self.grabando = True
            self.avisar(f"OBS: grabando en {self.carpeta}.")
            return True
        except Exception as e:                       # OBS cerrado, sin websocket o sin obsws_python: el bot sigue igual
            self.avisar(f"⚠️ No pude arrancar la grabación de OBS ({type(e).__name__}): el bot sigue sin grabar.")
            return False

    def parar(self, espera: float = 5.0) -> Optional[str]:
        """Para la grabación que arrancó esta grabadora y devuelve la ruta del video."""
        if not self.grabando:
            return None
        ruta = None
        try:
            c = self._conectar()
            ruta = getattr(c.stop_record(), "output_path", None)
            self.avisar(f"OBS: grabación guardada{' en ' + ruta if ruta else ''}.")
            if ruta and self._ventanas:                # para recortar cada cliente del video sin adivinar posiciones
                try:
                    Path(ruta + ".ventanas.json").write_text(json.dumps(
                        {"clientes": self._ventanas, "nota": "área cliente en coordenadas de pantalla; la escena "
                         "«metin2» graba el monitor principal, que arranca en (0, 0)"}, ensure_ascii=False, indent=1),
                        encoding="utf-8")
                except OSError:
                    pass
            hasta = time.monotonic() + espera          # mientras cierra el archivo, OBS no deja cambiar la carpeta (error 500)
            while time.monotonic() < hasta and c.get_record_status().output_active:
                time.sleep(0.2)
        except Exception as e:
            self.avisar(f"⚠️ No pude parar la grabación de OBS ({type(e).__name__}).")
        self.grabando = False
        for que, previa, poner in (("carpeta", self._carpeta_previa, "set_record_directory"),
                                   ("escena", self._escena_previa, "set_current_program_scene")):
            if not previa:
                continue
            try:
                getattr(self.cliente, poner)(previa)
            except Exception as e:
                self.avisar(f"⚠️ No pude devolverle a OBS la {que} de antes ({previa}): {type(e).__name__}.")
        return ruta
