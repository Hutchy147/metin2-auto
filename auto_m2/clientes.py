"""Todas las ventanas del juego que hay abiertas, para el panel del celular (Mateo, 18/12: «si hay dos pantallas, la pantalla de cada
uno»). Solo mira: saca la captura de cada ventana y dice qué se ve (cazando, tienda abierta, eligiendo canal…). No usa al bot ni al
mouse, así que anda igual con el bot ocupado o cerrado.
"""
import logging
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from core import windows

log = logging.getLogger("clientes")
TAPADA = 0.75                       # menos visible que esto: lo que se captura es, en parte, otra ventana


def ventanas_del_juego(titulo: str) -> List[int]:
    """Las ventanas del juego, de izquierda a derecha y las minimizadas al final. El título tiene que ser exacto («METIN2»): así no
    entra el Explorador en «metin2-auto». Si ninguna es exacta, las que lo contienen."""
    todas = [(h, t) for h, t in windows.list_windows() if windows.title_matches(t, titulo)]
    exactas = [h for h, t in todas if t.strip().lower() == titulo.strip().lower()]

    def orden(h: int):
        r = windows.client_rect(h)
        return (r is None, r["left"] if r else 0, h)
    return sorted(exactas or [h for h, _ in todas], key=orden)


def _captura(rect: Dict[str, int]) -> np.ndarray:
    import mss
    with (mss.MSS() if hasattr(mss, "MSS") else mss.mss()) as s:       # una por pedido: cada uno llega en un hilo distinto
        return np.ascontiguousarray(np.array(s.grab(rect))[:, :, :3])


def _monitor(rect: Dict[str, int]) -> Optional[int]:
    import mss
    with (mss.MSS() if hasattr(mss, "MSS") else mss.mss()) as s:
        return windows.monitor_of(rect, s.monitors)


def que_se_ve(frame, hp_bar=None) -> Dict[str, Any]:
    """`{"clase", "titulo", "detalle", "vida"}` de una captura. clase: ok, espera (menús, tienda) o mal (afuera del juego)."""
    from core import cambio_canal as cc
    from core import tienda, ventanas
    from core.canal import leer_canal
    from core.vitals import read_bar
    r: Dict[str, Any] = {"clase": "espera", "titulo": "No reconozco la pantalla", "detalle": "", "vida": None}
    if frame is None or frame.shape[0] < 600 or frame.shape[1] < 800:
        return r
    se_ve = lambda n: cc.pantalla(frame, n) >= cc.UMBRAL                # noqa: E731
    for n, texto in (("sesion", "No se pudo conectar"), ("lleno", "Canal lleno"), ("cancelar", "Conectando…"),
                     ("personajes", "Eligiendo personaje"), ("servidores", "Eligiendo canal")):
        if se_ve(n):
            return {**r, "clase": "espera" if n == "cancelar" else "mal", "titulo": texto, "detalle": "fuera del juego"}
    if tienda.ya_publicada(frame):
        detalle = ""
        inv = ventanas.titulo(frame, "inventario")
        if inv:                                                          # lo que se vende desaparece del inventario
            nombres = {**tienda.LINDO, tienda.BAUL: "Baúl de pez"}       # cuál es solo lo dice el cartelito
            quedan = [i.clave for i in tienda.ver_inventario(frame, inv)[0]]
            detalle = "en el inventario: " + (", ".join(f"{quedan.count(k)} {n}" for k, n in nombres.items() if k in quedan)
                                              or "nada para vender")
        return {**r, "clase": "ok", "titulo": "Tienda abierta", "detalle": detalle}
    if cc.es_mundo(frame):
        canal = leer_canal(frame)
        return {"clase": "ok", "titulo": "En el juego", "detalle": f"CH{canal}" if canal else "",
                "vida": read_bar(frame, hp_bar) if hp_bar else None}
    return r


CERRADA = {"id": "bot-cerrado", "nombre": "Juego del bot", "monitor": None, "bot": True, "tapada": False, "imagen": False,
           "clase": "mal", "titulo": "Juego del bot: cerrado", "detalle": "se cerró; el bot no toca el otro cliente", "vida": None}


def listar(titulo: str, modo: Optional[str] = None, hp_bar=None, capturar: Callable = _captura, del_bot: Optional[str] = None,
           cerrada: bool = False) -> List[Dict[str, Any]]:
    """Una entrada por ventana del juego. `modo`: lo que está haciendo el bot; se le pone a la ventana que maneja. `del_bot`: esa
    ventana, como la dice el bot (la que fijó al prender el modo); `cerrada`: el bot tenía una y se cerró (22/12), y entonces va
    una tarjeta más que lo dice."""
    hs = ventanas_del_juego(titulo)
    if del_bot:
        del_bot = int(del_bot) if str(del_bot).isdigit() else None
    elif modo and not cerrada:                                           # bot viejo, que no dice cuál es la suya: la cuenta de antes
        del_bot = windows.find_window(titulo)
    r = []
    for n, h in enumerate(hs, 1):
        v: Dict[str, Any] = {"id": str(h), "nombre": f"Ventana {n}", "monitor": None, "bot": h == del_bot, "tapada": False,
                             "imagen": False}
        rect = windows.client_rect(h)
        if rect is None:
            v.update(clase="mal", titulo="Minimizada", detalle="abrila en la PC para verla", vida=None)
        else:
            try:
                v["monitor"] = _monitor(rect)
                v["tapada"] = windows.visible_fraction(h, rect) < TAPADA
                if v["tapada"]:
                    v.update(clase="espera", titulo="Tapada por otra ventana", detalle="no puedo ver qué hace", vida=None)
                else:
                    v.update(que_se_ve(capturar(rect), hp_bar), imagen=True)
            except Exception:
                log.exception("No pude mirar la ventana %s", h)
                v.update(clase="mal", titulo="No pude mirarla", detalle="", vida=None)
        if v["bot"] and modo:
            v["titulo"], v["detalle"] = str(modo), " · ".join(x for x in ("En el juego" != v["titulo"] and v["titulo"], v["detalle"]) if x)
        r.append(v)
    if cerrada:
        r.append(dict(CERRADA))
    return r


def foto(titulo: str, ident: str, capturar: Callable = _captura):
    """La captura de una de las ventanas del juego, o None. Solo de las del juego y solo si se ve: nunca otra cosa de la PC."""
    h = next((h for h in ventanas_del_juego(titulo) if str(h) == str(ident)), None)
    rect = windows.client_rect(h) if h else None
    if rect is None or windows.visible_fraction(h, rect) < TAPADA:
        return None
    return capturar(rect)
