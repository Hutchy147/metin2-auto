"""Busca en YouTube videos de un evento del juego en los idiomas principales del servidor y los «mira»: baja cada video en baja
calidad, saca un cuadro cada tantos segundos, arma hojas de contacto con la hora de cada cuadro y guarda los subtítulos. El video se
borra al terminar: quedan las hojas, los subtítulos y un índice con los enlaces (Mateo, 17/12: «para ver cómo se trabaja el evento»).

    .venv\\Scripts\\python.exe -m tools.videos_youtube buscar [--evento pesca] [--por-busqueda 8]
    .venv\\Scripts\\python.exe -m tools.videos_youtube mirar [--evento pesca] [--por-idioma 2] [--cada 6] [--id VIDEO ...]

Sale en `vetas/videos_evento/<evento>/`: `indice.json` e `indice.md` (enlaces por idioma) y una carpeta por video mirado con
`hoja_NN.jpg`, `subtitulos.txt` e `info.json`. Solo lee YouTube: no toca el juego. Necesita `yt-dlp` y `ffmpeg`.
"""
import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

import cv2
import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "vetas" / "videos_evento"

# Por evento: qué buscar en cada idioma y qué palabras tiene que tener el título para contar (además de «metin»).
EVENTOS: Dict[str, Dict[str, Dict[str, Sequence[str]]]] = {
    "pesca": {
        "es": {"busquedas": ("metin2 evento pesca puzzle", "metin2 puzzle de pesca", "metin2 rompecabezas pesca evento"),
               "palabras": ("pesca", "puzzle", "rompecabezas", "jigsaw", "cofre")},
        "en": {"busquedas": ("metin2 fishing jigsaw event", "metin2 fishing puzzle event", "metin2 jigsaw fish chest"),
               "palabras": ("fishing", "jigsaw", "puzzle", "fish")},
        "ru": {"busquedas": ("metin2 рыбалка пазл", "metin2 ивент рыбалка", "метин2 рыбный пазл ивент"),
               "palabras": ("рыб", "пазл", "ивент", "jigsaw", "fishing")},
        "tr": {"busquedas": ("metin2 balık yapboz etkinliği", "metin2 balık tutma etkinliği", "metin2 yapboz etkinliği balık"),
               "palabras": ("balık", "balik", "yapboz", "jigsaw", "fishing")},
    },
}


def relevante(titulo: str, palabras: Iterable[str]) -> bool:
    """El título habla del juego y de algo del evento."""
    t = (titulo or "").lower()
    return ("metin" in t or "метин" in t) and any(p in t for p in palabras)


def _ydl(opciones: Optional[dict] = None):
    import yt_dlp
    base = {"quiet": True, "no_warnings": True, "noprogress": True}
    return yt_dlp.YoutubeDL({**base, **(opciones or {})})


def buscar(evento: str, por_busqueda: int = 8, buscador=None) -> List[dict]:
    """Corre las búsquedas de cada idioma en YouTube y devuelve los videos relevantes, sin repetir, del más visto al menos."""
    if buscador is None:
        def buscador(q: str) -> List[dict]:
            with _ydl({"extract_flat": True}) as y:
                return y.extract_info(f"ytsearch{por_busqueda}:{q}", download=False).get("entries") or []
    vistos: Dict[str, dict] = {}
    for idioma, d in EVENTOS[evento].items():
        for q in d["busquedas"]:
            for e in buscador(q):
                vid, titulo = e.get("id"), e.get("title") or ""
                if not vid or vid in vistos or not relevante(titulo, d["palabras"]):
                    continue
                vistos[vid] = {"id": vid, "idioma": idioma, "titulo": titulo, "canal": e.get("channel") or e.get("uploader"),
                               "duracion_s": e.get("duration"), "vistas": e.get("view_count"),
                               "url": f"https://www.youtube.com/watch?v={vid}", "busqueda": q}
    return sorted(vistos.values(), key=lambda v: (v["idioma"], -(v["vistas"] or 0)))


def guardar_indice(videos: List[dict], carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "indice.json").write_text(json.dumps(videos, ensure_ascii=False, indent=1), encoding="utf-8")
    lineas = ["# Videos del evento", ""]
    for idioma in dict.fromkeys(v["idioma"] for v in videos):
        lineas += [f"## {idioma}", ""]
        for v in (v for v in videos if v["idioma"] == idioma):
            dur = f"{int(v['duracion_s']) // 60}:{int(v['duracion_s']) % 60:02d}" if v.get("duracion_s") else "?"
            lineas.append(f"- [{v['titulo']}]({v['url']}) · {v.get('canal') or '?'} · {dur} · {v.get('vistas') or '?'} vistas")
        lineas.append("")
    (carpeta / "indice.md").write_text("\n".join(lineas), encoding="utf-8")


def hojas(cuadros: List[np.ndarray], horas: List[float], columnas: int = 4, filas: int = 4, ancho: int = 400) -> List[np.ndarray]:
    """Agrupa los cuadros en hojas de contacto con la hora (m:ss) arriba a la izquierda de cada uno."""
    if not cuadros:
        return []
    alto = int(ancho * cuadros[0].shape[0] / cuadros[0].shape[1])
    por_hoja, salida = columnas * filas, []
    for i in range(0, len(cuadros), por_hoja):
        hoja = np.zeros((alto * filas, ancho * columnas, 3), np.uint8)
        for j, (c, t) in enumerate(zip(cuadros[i:i + por_hoja], horas[i:i + por_hoja])):
            c = cv2.resize(c, (ancho, alto))
            texto = f"{int(t) // 60}:{int(t) % 60:02d}"
            cv2.rectangle(c, (0, 0), (70, 24), (0, 0, 0), -1)
            cv2.putText(c, texto, (5, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
            y, x = divmod(j, columnas)
            hoja[y * alto:(y + 1) * alto, x * ancho:(x + 1) * ancho] = c
        salida.append(hoja)
    return salida


def cuadros_de(video: Path, cada: float) -> (List[np.ndarray], List[float]):
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
    cuadros, horas, t = [], [], 0.0
    while t < total:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, f = cap.read()
        if ok:
            cuadros.append(f)
            horas.append(t)
        t += cada
    cap.release()
    return cuadros, horas


def texto_subtitulos(vtt: str) -> str:
    """De un .vtt a texto con la hora de cada línea, sin las repeticiones de los subtítulos automáticos."""
    salida, ultima, hora = [], None, ""
    for linea in vtt.splitlines():
        m = re.match(r"(\d+):(\d+):(\d+)\.\d+ -->", linea)
        if m:
            h, mi, s = map(int, m.groups())
            hora = f"{h * 60 + mi}:{s:02d}"
            continue
        limpia = re.sub(r"<[^>]+>", "", linea).strip()
        if not limpia or limpia.startswith(("WEBVTT", "Kind:", "Language:")) or limpia == ultima:
            continue
        salida.append(f"[{hora}] {limpia}")
        ultima = limpia
    return "\n".join(salida)


def mirar(v: dict, carpeta: Path, cada: float = 6.0, sueltos: Optional[Sequence[float]] = None) -> Path:
    """Baja el video en baja calidad a una carpeta temporal, guarda hojas y subtítulos, y borra el video. Con `sueltos` (desde,
    hasta, paso en segundos) guarda además esos cuadros enteros, en la mejor calidad, en `sueltos/` (para mirar de cerca)."""
    destino = carpeta / v["id"]
    destino.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="yt_"))
    try:
        formato = "bestvideo[height<=1080][ext=mp4]/best" if sueltos else "worstvideo[height>=360][ext=mp4]/best[height<=480]/worst"
        opciones = {"format": formato, "outtmpl": str(tmp / "v.%(ext)s"),
                    "writesubtitles": True, "writeautomaticsub": True, "subtitlesformat": "vtt",
                    "subtitleslangs": list(dict.fromkeys([v.get("idioma", "en"), "en"])), "sleep_interval_subtitles": 2,
                    # YouTube corta los subtítulos seguido (429): sin ellos igual se miran los cuadros
                    "ignoreerrors": True}
        with _ydl(opciones) as y:
            info = y.extract_info(v["url"], download=True) or {}
        video = next((p for p in tmp.iterdir() if p.suffix in (".mp4", ".webm", ".mkv")), None)
        if video is None:
            raise RuntimeError("no se bajó el video")
        if sueltos:
            desde, hasta, paso = sueltos
            (destino / "sueltos").mkdir(exist_ok=True)
            cap, t = cv2.VideoCapture(str(video)), desde
            while t <= hasta:
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
                ok, f = cap.read()
                if ok:
                    cv2.imwrite(str(destino / "sueltos" / f"t{int(t) // 60}m{t % 60:04.1f}s.jpg"), f, [cv2.IMWRITE_JPEG_QUALITY, 92])
                t += paso
            cap.release()
            return destino
        cuadros, horas = cuadros_de(video, cada)
        for i, h in enumerate(hojas(cuadros, horas), 1):
            cv2.imwrite(str(destino / f"hoja_{i:02d}.jpg"), h, [cv2.IMWRITE_JPEG_QUALITY, 80])
        subs = sorted(tmp.glob("*.vtt"))
        if subs:
            (destino / "subtitulos.txt").write_text(texto_subtitulos(subs[0].read_text(encoding="utf-8", errors="replace")),
                                                   encoding="utf-8")
        (destino / "info.json").write_text(json.dumps({**v, "descripcion": info.get("description"), "cuadros": len(cuadros),
                                                       "cada_s": cada, "subtitulos": subs[0].name if subs else None},
                                                      ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return destino


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("accion", choices=("buscar", "mirar"))
    p.add_argument("--evento", default="pesca", choices=sorted(EVENTOS))
    p.add_argument("--por-busqueda", type=int, default=8, help="resultados que pide a YouTube por búsqueda")
    p.add_argument("--por-idioma", type=int, default=2, help="videos a mirar por idioma (los más vistos del índice)")
    p.add_argument("--cada", type=float, default=6.0, help="segundos entre cuadros")
    p.add_argument("--max-min", type=float, default=20.0, help="no mira videos más largos que esto (minutos)")
    p.add_argument("--id", nargs="*", help="mirar estos videos del índice en vez de los más vistos")
    p.add_argument("--sueltos", nargs=3, type=float, metavar=("DESDE", "HASTA", "PASO"),
                   help="en vez de hojas, cuadros enteros entre esos segundos (en la mejor calidad)")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")    # títulos con emojis o cirílico en la consola de Windows
    carpeta = SALIDA / a.evento
    if a.accion == "buscar":
        videos = buscar(a.evento, a.por_busqueda)
        guardar_indice(videos, carpeta)
        for idioma in EVENTOS[a.evento]:
            print(f"{idioma}: {sum(v['idioma'] == idioma for v in videos)} videos")
        print(f"Índice: {carpeta / 'indice.md'}")
        return 0
    indice = carpeta / "indice.json"
    if not indice.exists():
        print("Primero: buscar")
        return 1
    videos = json.loads(indice.read_text(encoding="utf-8"))
    if a.id:
        elegidos = [v for v in videos if v["id"] in a.id]
    else:
        elegidos = []
        for idioma in EVENTOS[a.evento]:
            cortos = [v for v in videos if v["idioma"] == idioma and (v.get("duracion_s") or 0) <= a.max_min * 60]
            elegidos += sorted(cortos, key=lambda v: -(v.get("vistas") or 0))[:a.por_idioma]
    for v in elegidos:
        try:
            print(f"{v['idioma']} {v['id']} {v['titulo'][:60]} → {mirar(v, carpeta, a.cada, a.sueltos)}")
        except Exception as e:                       # un video caído no frena a los demás
            print(f"{v['idioma']} {v['id']} no se pudo: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
