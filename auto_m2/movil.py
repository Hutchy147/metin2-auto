"""Panel para el celular: una página chica (se instala como app) que muestra qué está haciendo el bot y le da unas pocas órdenes.

Corre aparte del bot (`movil.bat`), así puede decir «el bot está cerrado» y, más adelante, abrir el juego y el bot. No toca el juego
por su cuenta: todo lo que hace pasa por el control por archivo del bot (`auto_m2/control.py`), con su lista cerrada de órdenes.
La única excepción es «Apagar PC» (`apagar_pc`): con confirmación, cierra los clientes del juego y apaga Windows.

Seguridad: solo atiende direcciones de la red de la casa (192.168.x, 10.x, 172.16-31.x) o de Tailscale (100.64/10), nunca de
internet, y cada pedido trae un código (`movil.token` en config.json; si falta se crea uno y queda en control/movil_token.txt). No
guarda ni pide contraseñas del juego.

    .venv\\Scripts\\python -m auto_m2.movil            → http://<ip de la PC>:8766/?t=<código>
"""
import csv
import glob
import hmac
import ipaddress
import json
import re
import logging
import os
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from core import cuenta_comun
from core.config import BASE_DIR

log = logging.getLogger("movil")

PUERTO = 8766
UI = os.path.join(BASE_DIR, "ui", "movil")
CONTROL = os.path.join(BASE_DIR, "control")
MINERIA = os.path.join(BASE_DIR, "vetas", "mineria")
REDES = [ipaddress.ip_network(r) for r in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "::1/128")]
# Órdenes que acepta desde el celular (el bot además tiene su propia lista cerrada).
MODOS = {"minar": "Minar", "pesca": "Pesca", "puzzle": "Cajas de pez", "exp": "Autocaza", "banderolas": "Banderolas"}
TIPOS = {"text/html": ".html", "application/manifest+json": ".webmanifest", "text/javascript": ".js", "image/png": ".png", "image/svg+xml": ".svg", "font/ttf": ".ttf"}
FUENTES = os.path.join(BASE_DIR, "ui", "fuentes")
_orden_lock = threading.Lock()


def cargar_config() -> Dict[str, Any]:
    try:
        with open(os.path.join(BASE_DIR, "config.json"), encoding="utf-8") as f:
            return json.load(f).get("movil", {}) or {}
    except (OSError, ValueError):
        return {}


def token() -> str:
    t = cargar_config().get("token")
    if t:
        return str(t)
    ruta = os.path.join(CONTROL, "movil_token.txt")
    try:
        with open(ruta, encoding="utf-8") as f:
            t = f.read().strip()
    except OSError:
        t = ""
    if len(t) < 16:
        t = secrets.token_urlsafe(18)
        os.makedirs(CONTROL, exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(t)
    return t


def permitida(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    if getattr(a, "ipv4_mapped", None):
        a = a.ipv4_mapped
    return any(a in r for r in REDES if r.version == a.version)


def _hay_otra_orden(ruta: str, vieja: float = 3.0) -> bool:
    """Hay una orden recién dejada. Una de hace más de `vieja` segundos quedó huérfana: el bot las levanta en medio segundo."""
    try:
        return time.time() - os.path.getmtime(ruta) < vieja
    except OSError:
        return False


def ordenar(cmd: str, arg: Optional[str] = None, espera: float = 12.0, carpeta: str = CONTROL) -> Dict[str, Any]:
    """Deja la orden para el bot y espera su respuesta. Si el bot no está corriendo, contesta `{"ok": False, "cerrado": True}`."""
    with _orden_lock:
        oid = f"movil-{time.time():.3f}"
        orden = {"id": oid, "t": time.time(), "cmd": cmd}
        if arg is not None:
            orden["arg"] = arg
        ruta, resp = os.path.join(carpeta, "orden.json"), os.path.join(carpeta, "respuesta.json")
        tmp = f"{ruta}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(orden, f)
        fin = time.time() + espera
        while time.time() < fin and _hay_otra_orden(ruta):     # la de otro programa que el bot no leyó: pisarla la pierde (31/12, 12:58)
            time.sleep(0.05)
        os.replace(tmp, ruta)
        while time.time() < fin:
            time.sleep(0.15)
            try:
                with open(resp, encoding="utf-8") as f:
                    r = json.load(f)
            except (OSError, ValueError):
                continue
            if r.get("id") == oid:
                return r
        try:                                               # nadie la tomó: el bot está cerrado o sin control
            with open(ruta, encoding="utf-8") as f:
                mia = json.load(f).get("id") == oid
            if mia:
                os.remove(ruta)
        except (OSError, ValueError):
            pass
        return {"ok": False, "cerrado": True, "detalle": "el bot no contesta (¿está cerrado?)"}


# --- lo que se lee de los registros de minería -------------------------------------------------------------------------------

INTERESANTES = {"veta_identificada", "llegada", "deja_veta", "desaparecio", "canal", "recorrido", "ventana_equipamiento",
                "sin_roca", "desbloqueo", "pasito", "trabado", "muerte", "ia_lugar"}


def ultima_corrida(carpeta: str = MINERIA) -> Optional[str]:
    cs = [c for c in glob.glob(os.path.join(carpeta, "2*")) if os.path.isfile(os.path.join(c, "eventos.csv"))]
    return max(cs) if cs else None


def resumen_mineria(carpeta: Optional[str] = None, ahora: Optional[float] = None) -> Dict[str, Any]:
    carpeta = carpeta or ultima_corrida()
    if not carpeta:
        return {"corrida": None}
    ruta = os.path.join(carpeta, "eventos.csv")
    filas: List[Dict[str, str]] = []
    try:
        with open(ruta, encoding="utf-8", newline="") as f:
            filas = list(csv.DictReader(f))
    except OSError:
        pass
    r: Dict[str, Any] = {"corrida": os.path.basename(carpeta), "exitos": 0, "fallos": 0, "recibidos": 0, "eventos": [],
                         "canal": None, "estado": None, "veta": None, "pos": None, "ultimo": None, "hace": None}
    veta_actual = None
    for fila in filas:
        ev, msg = fila.get("evento", ""), fila.get("mensaje", "")
        if fila.get("canal"):
            r["canal"] = fila["canal"]
        if fila.get("estado"):
            r["estado"] = fila["estado"]
        if fila.get("posicion"):
            r["pos"] = fila["posicion"]
        if fila.get("tipo_veta"):
            veta_actual = fila["tipo_veta"]
        if ev == "chat":
            r["exitos"] += msg == "satisfactoria"
            r["fallos"] += msg == "fallo"
            r["recibidos"] += msg == "recibido"
        if ev == "deja_veta" or (ev == "recorrido" and not fila.get("tipo_veta")):
            veta_actual = None
        if ev in INTERESANTES or (ev == "chat" and msg in ("satisfactoria", "fallo")):
            r["eventos"].append({"hora": fila.get("hora", "")[11:19], "canal": fila.get("canal", ""), "veta": fila.get("tipo_veta", ""),
                                 "evento": ev, "mensaje": msg, "resultado": fila.get("resultado", "")})
        r["ultimo"] = fila.get("hora")
    r["veta"] = veta_actual
    from core import lagrima                               # cuánta Lágrima hay en el inventario de cada cuenta (la cuenta el bot)
    guardado = []
    for nombre, archivo in (("Principal", "lagrima.json"), ("Segunda", "lagrima_segunda.json")):
        try:
            with open(os.path.join(CONTROL, archivo), encoding="utf-8") as f:
                guardado.append((nombre, json.load(f)))
        except (OSError, ValueError):
            pass
    r["lagrima"] = lagrima.juntas(guardado, time.strftime("%Y-%m-%d"))
    r["eventos"] = r["eventos"][-25:][::-1]
    if r["ultimo"]:
        try:
            t = time.mktime(time.strptime(r["ultimo"][:19], "%Y-%m-%d %H:%M:%S"))
            r["hace"] = round((ahora or time.time()) - t)
        except ValueError:
            pass
    return r


def avisos(ruta: str = os.path.join(CONTROL, "avisos.jsonl"), cuantos: int = 10) -> List[Dict[str, Any]]:
    """Los últimos avisos del bot (muerte, desconexión, «hablan de bots en el chat»…), el más nuevo primero."""
    try:
        with open(ruta, encoding="utf-8") as f:
            lineas = f.readlines()[-cuantos:]
    except OSError:
        return []
    r = []
    for l in reversed(lineas):
        try:
            r.append(json.loads(l))
        except ValueError:
            pass
    return r


def ventanas(modo: Optional[str] = None, del_bot: Optional[str] = None, cerrada: bool = False,
             cuentas: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """Qué se ve en cada ventana del juego (auto_m2/clientes.py). Lo mira el panel, sin pasar por el bot; del bot solo sale cuál
    es la suya (`del_bot`), si se cerró (`cerrada`) y de qué cuenta es cada una que abrió él (`cuentas`: ventana → cuenta)."""
    from auto_m2 import clientes
    from core.config import load_config
    try:
        cfg = load_config()
        vs = clientes.listar(str(cfg.get("game_window") or "metin2"), modo, cfg.get("hp_bar"), del_bot=del_bot, cerrada=cerrada)
        for v in vs:
            if (cuentas or {}).get(v["id"]):
                v["nombre"] = str(cuentas[v["id"]])
        return vs
    except Exception:
        log.exception("No pude mirar las ventanas del juego")
        return []


def foto_ventana(ident: str):
    from auto_m2 import clientes
    from core.config import load_config
    try:
        return clientes.foto(str(load_config().get("game_window") or "metin2"), ident)
    except Exception:
        log.exception("No pude capturar la ventana %s", ident)
        return None


_comun: Optional[cuenta_comun.Comun] = None
_comun_lock = threading.Lock()


def banderolas_comun() -> Optional[cuenta_comun.Comun]:
    """La cuenta de Banderolas de todas las PC, si en esta se puso la meta (`banderolas.meta_comun` en config.json)."""
    global _comun
    try:
        with open(os.path.join(BASE_DIR, "config.json"), encoding="utf-8") as f:
            meta = int((json.load(f).get("banderolas") or {}).get("meta_comun", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        meta = _comun.meta if _comun else 0                # la están guardando justo ahora: vale la de antes
    if meta <= 0:
        return None
    with _comun_lock:
        if _comun is None:
            _comun = cuenta_comun.Comun(os.path.join(CONTROL, "banderolas_comun.json"))
        _comun.meta = meta
        return _comun


def estado_completo() -> Dict[str, Any]:
    bot = ordenar("estado", espera=3.0)
    e = {"bot": "cerrado" if bot.get("cerrado") else ("ok" if bot.get("ok") else "error"), "detalle": bot.get("detalle"),
         "mineria": resumen_mineria(), "hora": time.strftime("%H:%M:%S")}
    d = bot.get("detalle") if isinstance(bot.get("detalle"), dict) else {}
    for k in ("modo", "modo_id", "pausa", "cifras"):
        e[k] = d.get(k)
    e["foco"] = d.get("foco")
    e["vida"] = d.get("vida")
    e["pantalla"] = d.get("pantalla")
    e["modos"] = MODOS
    e["ventanas"] = ventanas(e["modo"], d.get("ventana"), bool(d.get("ventana_cerrada")), d.get("ventanas_cuentas"))
    e["cuentas"] = d.get("cuentas") or []
    e["avisos"] = avisos()
    comun = banderolas_comun()
    e["banderolas"] = comun.estado() if comun else None
    e["ahora"] = time.time()
    return e


# --- servidor ----------------------------------------------------------------------------------------------------------------

class Manejador(BaseHTTPRequestHandler):
    server_version = "AutoM2Movil/1"
    clave: str = ""

    def log_message(self, fmt: str, *args) -> None:   # al log, no a la consola
        log.info("%s %s", self.client_address[0], fmt % args)

    def _enviar(self, codigo: int, cuerpo: bytes, tipo: str = "application/json; charset=utf-8", cache: bool = False) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "max-age=300" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _json(self, obj: Any, codigo: int = 200) -> None:
        self._enviar(codigo, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _autorizado(self) -> bool:
        if not permitida(self.client_address[0]):
            return False
        q = parse_qs(urlparse(self.path).query)
        dado = self.headers.get("X-Token") or (q.get("t") or [""])[0]
        return bool(dado) and hmac.compare_digest(dado.encode(), self.clave.encode())

    def _archivo(self, nombre: str, carpeta: str = UI) -> None:
        ruta = os.path.normpath(os.path.join(carpeta, nombre))
        if not ruta.startswith(os.path.normpath(carpeta) + os.sep) or not os.path.isfile(ruta):
            return self._enviar(404, b"{}")
        ext = os.path.splitext(ruta)[1]
        tipo = next((t for t, e in TIPOS.items() if e == ext), "application/octet-stream")
        with open(ruta, "rb") as f:
            self._enviar(200, f.read(), tipo + ("; charset=utf-8" if tipo.startswith("text") else ""), cache=ext in (".png", ".ttf"))

    def _imagen(self, ruta: str) -> None:
        import cv2
        self._jpg(cv2.imread(ruta) if os.path.isfile(ruta) else None)

    def _jpg(self, im, chica: bool = False) -> None:
        import cv2
        if im is None:
            return self._json({"ok": False, "detalle": "no hay imagen"}, 404)
        if chica:
            im = cv2.resize(im, (400, round(400 * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 70 if chica else 82])
        self._enviar(200, buf.tobytes(), "image/jpeg")

    def do_GET(self) -> None:
        if not permitida(self.client_address[0]):
            return self._enviar(403, b"{}")
        camino = urlparse(self.path).path
        if camino in ("/", "/index.html"):
            return self._archivo("index.html")
        if camino in ("/manifest.webmanifest", "/sw.js", "/icono.png", "/icono.svg"):
            return self._archivo(camino[1:])
        if re.fullmatch(r"/iconos/[a-z_]+\.png", camino):      # los íconos de los botones: no dicen nada de la cuenta
            return self._archivo(camino[1:])
        if re.fullmatch(r"/fuentes/[A-Za-z-]+\.ttf", camino):
            return self._archivo(camino[9:], FUENTES)
        if not self._autorizado():
            return self._json({"ok": False, "detalle": "falta el código"}, 401)
        if camino == "/api/estado":
            return self._json(estado_completo())
        if camino == "/api/pantalla":
            r = ordenar("captura", espera=8.0)
            return self._imagen(os.path.join(CONTROL, "captura.png")) if r.get("ok") else self._json(r, 503)
        if camino == "/api/ventana":            # la captura de una ventana del juego, la del bot o la otra
            q = parse_qs(urlparse(self.path).query)
            return self._jpg(foto_ventana((q.get("id") or [""])[0]), chica="chica" in q)
        if camino == "/api/inventario":
            return self._imagen(os.path.join(CONTROL, "inventario.png"))
        return self._enviar(404, b"{}")

    def _es_otra_pc(self) -> bool:
        """El código de la cuenta de Banderolas: no abre nada más que `/api/banderolas`."""
        return permitida(self.client_address[0]) and hmac.compare_digest((self.headers.get("X-Token") or "").encode(), cuenta_comun.codigo(self.clave).encode())

    def do_POST(self) -> None:
        camino = urlparse(self.path).path
        if not (self._autorizado() or camino == "/api/banderolas" and self._es_otra_pc()):
            return self._json({"ok": False, "detalle": "falta el código"}, 401)
        try:
            largo = min(int(self.headers.get("Content-Length") or 0), 4096)
            cuerpo = json.loads(self.rfile.read(largo) or b"{}")
        except (ValueError, OSError):
            cuerpo = {}
        if camino == "/api/banderolas":         # el total de cada PC (core/cuenta_comun.py)
            comun = banderolas_comun()
            if not comun:
                return self._json({"ok": False, "detalle": "falta banderolas.meta_comun en la PC del panel"}, 404)
            try:
                return self._json(comun.reportar(cuerpo if isinstance(cuerpo, dict) else {}))
            except ValueError as e:
                return self._json({"ok": False, "detalle": str(e)}, 400)
        if camino == "/api/inventario":         # {"ventana": id}: el de la ventana que se está mirando (la tienda); si no, el del bot
            ventana = str(cuerpo.get("ventana") or "")
            r = ordenar("ver_inventario", ventana if ventana.isdigit() else None, espera=15.0)
            return self._json(r, 200 if r.get("ok") else 503)
        if camino == "/api/prender":
            modo = str(cuerpo.get("modo", ""))
            if modo not in MODOS:
                return self._json({"ok": False, "detalle": "modo desconocido"}, 400)
            return self._json(ordenar("prender", modo))
        if camino == "/api/frenar":
            return self._json(ordenar("apagar"))
        if camino == "/api/jugar":              # el juego quedó en «Seleccionar personaje»: apretar «Jugar»
            return self._json(ordenar("jugar", espera=75.0))
        if camino == "/api/puzzle":             # evento de pesca: dónde poner la pieza que salió (no toca el juego)
            return self._json(sugerir_pieza(cuerpo))
        if camino == "/api/iniciar":            # abre el bot si está cerrado (abrir el juego con el launcher viene más adelante)
            r = arrancar_bot()
            return self._json(r, 200 if r.get("ok") else 503)
        if camino == "/api/reiniciar":          # cierra y abre el bot y este panel, para que tomen una versión nueva
            r = reiniciar(cuerpo)
            self._json(r, 200 if r.get("ok") else 409)
            if r.get("ok"):
                threading.Thread(target=_relevar_panel, daemon=True).start()
            return None
        if camino == "/api/cuenta":             # abrir una cuenta del launcher: {"nombre": "hutchy"}; el bot la pone en cola
            nombre = str(cuerpo.get("nombre") or "")
            if not re.fullmatch(r"[\w.\-]{1,40}", nombre):
                return self._json({"ok": False, "detalle": "falta el nombre de la cuenta"}, 400)
            return self._json(ordenar("abrir_cuenta", nombre, espera=10.0))
        if camino == "/api/apagar_pc":          # frena el bot, cierra el juego y apaga Windows; solo con {"confirmar": "apagar"}
            r = apagar_pc(cuerpo)
            return self._json(r, 200 if r.get("ok") else 400)
        return self._enviar(404, b"{}")


def sugerir_pieza(cuerpo: Dict[str, Any]) -> Dict[str, Any]:
    """Asistente del rompecabezas de pez (Eventos → Pesca): `{"celdas": [[col, fila], ...] llenas, "pieza": "rojo"}`."""
    from core import puzzle_pesca
    try:
        tablero = puzzle_pesca.desde_celdas(cuerpo.get("celdas") or [])
        return {"ok": True, **puzzle_pesca.sugerir(tablero, str(cuerpo.get("pieza", "")))}
    except (ValueError, TypeError) as e:
        return {"ok": False, "detalle": str(e)}


_arranque_lock = threading.Lock()


def bot_vivo(espera: float = 3.0) -> bool:
    """¿Contesta el bot? Se le pregunta el estado por el control por archivo."""
    r = ordenar("estado", espera=espera)
    return bool(r.get("ok")) and not r.get("cerrado")


def _lanzar_bot() -> None:
    """Abre el bot sin consola, suelto de este proceso (sigue andando aunque se cierre el panel). Hereda los permisos del panel:
    abierto con iniciar.bat, como administrador, que es lo que necesita para mandarle teclas al juego."""
    import subprocess
    exe = os.path.join(BASE_DIR, ".venv", "Scripts", "pythonw.exe")
    subprocess.Popen([exe, "-m", "auto_m2.automatizador"], cwd=BASE_DIR, close_fds=True,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))


def arrancar_bot(espera: float = 30.0, lanzar=None, vivo=None, dormir=time.sleep, reloj=time.monotonic) -> Dict[str, Any]:
    """«Iniciar» del celular (Mateo, 15/12): si el bot está cerrado lo abre y espera a que conteste. No prende ningún modo. Si ya
    estaba abierto no hace nada; y si dos pedidos llegan juntos, el bot mismo no deja abrir una segunda instancia."""
    lanzar, vivo = lanzar or _lanzar_bot, vivo or bot_vivo
    with _arranque_lock:
        if vivo():
            return {"ok": True, "detalle": "El bot ya estaba abierto."}
        try:
            lanzar()
        except OSError as e:
            log.exception("No pude abrir el bot")
            return {"ok": False, "detalle": f"no pude abrir el bot: {e}"}
        fin = reloj() + espera
        while reloj() < fin:
            dormir(2.0)
            if vivo():
                return {"ok": True, "detalle": "Bot abierto. Elegí el modo y tocá Prender."}
        return {"ok": False, "detalle": "abrí el bot pero todavía no contesta; mirá la PC"}


# --- reiniciar (Mateo, 27/12: «no veo la versión nueva»: se había reiniciado el bot, pero este panel seguía con el código de la mañana)

def reiniciar(cuerpo: Dict[str, Any], orden=None, arrancar=None, dormir=time.sleep) -> Dict[str, Any]:
    """Cierra el bot y lo abre de nuevo, sin prender ningún modo. Con un modo andando pide {"confirmar": true}."""
    orden, arrancar = orden or ordenar, arrancar or arrancar_bot
    r = orden("estado", espera=4.0)
    modo = (r.get("detalle") or {}).get("modo") if r.get("ok") and isinstance(r.get("detalle"), dict) else None
    if modo and cuerpo.get("confirmar") is not True:
        return {"ok": False, "detalle": f"está andando {modo}"}
    if not r.get("cerrado"):
        orden("salir", espera=8.0)
        for _ in range(10):                                # hasta que se cierre: el bot no deja abrir una segunda instancia
            dormir(1.0)
            if orden("estado", espera=1.5).get("cerrado"):
                break
        else:
            return {"ok": False, "detalle": "el bot no se cerró; mirá la PC"}
        dormir(1.0)
    r = arrancar()
    return {"ok": True, "detalle": "Bot y panel reiniciados." if r.get("ok") else f"Reinicié el panel, pero {r.get('detalle')}"}


def _relevar_panel() -> None:
    """Abre otro panel, que espera a que este se cierre, y se cierra. Hereda los permisos de este."""
    import subprocess
    time.sleep(1.0)                                        # que la respuesta llegue al celular
    exe = os.path.join(BASE_DIR, ".venv", "Scripts", "pythonw.exe")
    try:
        subprocess.Popen([exe, "-m", "auto_m2.movil"], cwd=BASE_DIR, close_fds=True, env={**os.environ, "M2_RELEVO": "1"},
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    except OSError:
        log.exception("No pude abrir el panel nuevo: sigo con este")
        return
    os._exit(0)


# --- apagar la PC (Mateo, 22/12: la apaga desde el celular y la prende el servidor de la casa por Wake-on-LAN) ---------------------

CONFIRMAR_APAGADO = "apagar"     # lo tiene que mandar el celular, con todas las letras: un pedido vacío o repetido por error no apaga
ESPERA_APAGADO = 15              # segundos que da Windows antes de apagar: el celular alcanza a recibir la respuesta


def pids_del_juego(titulo: str, ventanas=None, pid_de=None) -> List[int]:
    """Los procesos de las ventanas cuyo título es exactamente el del juego («METIN2»). Exacto a propósito: «metin2-auto» (el
    Explorador o el editor) no se cierra nunca."""
    from core import windows
    ventanas = windows.list_windows() if ventanas is None else ventanas
    pid_de = pid_de or windows.window_pid
    pids = {pid_de(h) for h, t in ventanas if t.strip().lower() == titulo.strip().lower()}
    return sorted(pids - {0, os.getpid()})


def _cerrar_juego() -> int:
    """Cierra todos los clientes del juego. Los termina directo: el juego pregunta «¿Salir?» y no hay nadie para contestar."""
    import signal
    from core.config import load_config
    pids = pids_del_juego(str(load_config().get("game_window") or "metin2"))
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)                   # en Windows es TerminateProcess
        except OSError:
            log.exception("No pude cerrar el juego (pid %s)", pid)
    return len(pids)


def _apagar_windows() -> None:
    """`shutdown /s` es un apagado completo, aunque el inicio rápido esté prendido: así la placa de red queda esperando el
    paquete de Wake-on-LAN."""
    import subprocess
    subprocess.run(["shutdown", "/s", "/t", str(ESPERA_APAGADO), "/c", "Apagado pedido desde el celular (panel del bot)"],
                   check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def apagar_pc(cuerpo: Dict[str, Any], orden=None, cerrar_juego=None, apagar=None) -> Dict[str, Any]:
    """«Apagar PC» del celular: frena el modo, cierra el bot y el juego, y apaga Windows. Si algo de lo anterior falla, apaga
    igual (Windows cierra todo de todos modos); si no puede apagar, lo dice."""
    import subprocess
    if cuerpo.get("confirmar") != CONFIRMAR_APAGADO:
        return {"ok": False, "detalle": "falta confirmar el apagado"}
    orden, cerrar_juego, apagar = orden or ordenar, cerrar_juego or _cerrar_juego, apagar or _apagar_windows
    log.warning("Apagado de la PC pedido desde el celular")
    pasos = []
    r = orden("apagar", espera=10.0)
    if r.get("cerrado"):
        pasos.append("el bot ya estaba cerrado")
    else:
        pasos.append("bot frenado" if r.get("ok") else f"no pude frenar el bot ({r.get('detalle')})")
        orden("salir", espera=5.0)
    try:
        n = cerrar_juego()
        pasos.append(f"juego cerrado ({n} ventana{'s' if n != 1 else ''})" if n else "no había juego abierto")
    except Exception as e:
        log.exception("No pude cerrar el juego")
        pasos.append(f"no pude cerrar el juego ({e})")
    try:
        apagar()
    except (OSError, subprocess.SubprocessError) as e:
        log.exception("No pude apagar Windows")
        return {"ok": False, "detalle": "; ".join(pasos) + f"; no pude apagar Windows: {e}"}
    return {"ok": True, "detalle": "; ".join(pasos) + f". Windows se apaga en {ESPERA_APAGADO} s."}


def ip_local() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.0.1", 9))                  # no manda nada: solo elige la interfaz de la red de la casa
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


class _Servidor(ThreadingHTTPServer):
    allow_reuse_address = False     # en Windows SO_REUSEADDR deja que un segundo panel abra el mismo puerto: que falle


def _una_sola_instancia() -> None:
    """iniciar.bat abre el panel cada vez: si ya hay uno, el nuevo se cierra sin hacer nada."""
    if os.name != "nt":
        return
    import ctypes
    k = ctypes.windll.kernel32
    for intento in range(20):
        h = k.CreateMutexW(None, False, "Local\\m2_panel_movil")
        if k.GetLastError() != 183:                                      # ERROR_ALREADY_EXISTS
            break
        k.CloseHandle(h)
        if not os.environ.get("M2_RELEVO") or intento == 19:             # con relevo espera a que se cierre el anterior
            raise SystemExit(0)
        time.sleep(0.5)
    os.environ.pop("M2_RELEVO", None)
    globals()["_MUTEX"] = h


def servir(puerto: Optional[int] = None, host: str = "0.0.0.0") -> Tuple[ThreadingHTTPServer, str]:
    """`host` 127.0.0.1 en las pruebas: escuchar en la red hace saltar el cartel del firewall de Windows encima del juego (15/12)."""
    puerto = int(cargar_config().get("puerto") or PUERTO) if puerto is None else int(puerto)
    Manejador.clave = token()
    srv = _Servidor((host, puerto), Manejador)
    srv.daemon_threads = True
    return srv, f"http://{ip_local()}:{puerto}/?t={Manejador.clave}"


def main() -> None:
    _una_sola_instancia()
    logging.basicConfig(filename=os.path.join(BASE_DIR, "movil.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    from core import windows
    windows.enable_dpi_awareness()                         # con el escalado de Windows, sin esto las capturas salen corridas
    srv, url = servir()
    with open(os.path.join(CONTROL, "movil_url.txt"), "w", encoding="utf-8") as f:
        f.write(url + "\n")
    if banderolas_comun():                                 # para copiar en las otras PC: solo sirve para la cuenta
        with open(os.path.join(CONTROL, "banderolas_codigo.txt"), "w", encoding="utf-8") as f:
            f.write(cuenta_comun.codigo(Manejador.clave) + "\n")
    log.warning("Panel del celular en %s", url.split("?")[0])
    print(url, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
