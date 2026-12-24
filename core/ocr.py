"""Leer texto de una captura con el OCR que trae Windows (Windows.Media.Ocr, sin instalar nada). Lo usa el launcher de Gameforge
(core/launcher.py): su ventana es un navegador por dentro y Windows no deja leer sus botones, así que se leen de la imagen.

Se llama a PowerShell (que habla con WinRT) con la imagen en un archivo; tarda ~1-2 s, alcanza para los menús del launcher.
"""
import json
import logging
import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np

log = logging.getLogger("ocr")

_SCRIPT = r"""
param([string]$ruta, [string]$idioma)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($op, $tipo) { $t = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(); $t.Result }
$f = Esperar ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ruta)) ([Windows.Storage.StorageFile])
$s = Esperar ($f.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$d = Esperar ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
$b = Esperar ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$e = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($idioma))
if ($e -eq $null) { $e = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
$r = Esperar ($e.RecognizeAsync($b)) ([Windows.Media.Ocr.OcrResult])
$s.Dispose()
$lineas = @(foreach ($l in $r.Lines) {
    $ws = @($l.Words)
    $x0 = ($ws | ForEach-Object { $_.BoundingRect.X } | Measure-Object -Minimum).Minimum
    $y0 = ($ws | ForEach-Object { $_.BoundingRect.Y } | Measure-Object -Minimum).Minimum
    $x1 = ($ws | ForEach-Object { $_.BoundingRect.X + $_.BoundingRect.Width } | Measure-Object -Maximum).Maximum
    $y1 = ($ws | ForEach-Object { $_.BoundingRect.Y + $_.BoundingRect.Height } | Measure-Object -Maximum).Maximum
    $ps = @($ws | ForEach-Object { $b = $_.BoundingRect; [pscustomobject]@{ t = $_.Text; x = $b.X; y = $b.Y; w = $b.Width; h = $b.Height } })
    [pscustomobject]@{ t = $l.Text; x = $x0; y = $y0; w = $x1 - $x0; h = $y1 - $y0; p = $ps }
})
[Console]::OutputEncoding = [Text.Encoding]::UTF8
ConvertTo-Json -InputObject $lineas -Compress -Depth 5
"""


@dataclass
class Linea:
    texto: str
    x: int
    y: int
    w: int
    h: int
    palabras: Tuple["Linea", ...] = ()       # cada palabra con su lugar: el OCR a veces junta dos botones vecinos en una línea

    @property
    def centro(self):
        return self.x + self.w // 2, self.y + self.h // 2


def preparar(imagen: np.ndarray, escala: float = 2.0) -> np.ndarray:
    """Agranda y pasa a gris: el launcher tiene letra chica y clara sobre fondo oscuro; así el OCR la lee mejor."""
    import cv2
    g = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY) if imagen.ndim == 3 else imagen
    g = cv2.resize(g, None, fx=escala, fy=escala, interpolation=cv2.INTER_CUBIC)
    return 255 - g                                          # letra oscura sobre fondo claro


def leer(imagen: np.ndarray, escala: float = 2.0, idioma: str = "es-ES", timeout: float = 20.0) -> List[Linea]:
    """Las líneas de texto de la imagen, con su lugar en píxeles de la imagen original. Lista vacía si el OCR no anduvo."""
    import cv2
    fd, ruta = tempfile.mkstemp(suffix=".png", prefix="ocr_")
    os.close(fd)
    guion = ruta[:-4] + ".ps1"
    try:
        cv2.imwrite(ruta, preparar(imagen, escala))
        with open(guion, "w", encoding="utf-8-sig") as f:
            f.write(_SCRIPT)
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", guion, ruta, idioma],
                           capture_output=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        salida = r.stdout.decode("utf-8", "replace").strip()
        if r.returncode != 0 or not salida:
            log.warning("OCR: no anduvo (%s): %s", r.returncode, r.stderr.decode("utf-8", "replace")[-300:])
            return []
        datos = json.loads(salida)
        if isinstance(datos, dict):
            datos = [datos]

        def linea(d, palabras=()) -> Linea:
            return Linea(str(d["t"]), int(d["x"] / escala), int(d["y"] / escala), int(d["w"] / escala), int(d["h"] / escala), palabras)

        return [linea(d, tuple(linea(p) for p in d.get("p") or [])) for d in datos or [] if d and d.get("t")]
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        log.warning("OCR: no anduvo: %s", e)
        return []
    finally:
        for p in (ruta, guion):
            try:
                os.remove(p)
            except OSError:
                pass


def normal(texto: str) -> str:
    """Para comparar nombres: sin espacios ni mayúsculas, y con las confusiones típicas del OCR (0/o, 1/l/I)."""
    t = "".join(texto.lower().split())
    return t.translate(str.maketrans({"0": "o", "1": "l", "i": "l", "|": "l"}))


def buscar_palabra(lineas: List[Linea], texto: str) -> List[Linea]:
    """Todas las palabras que son exactamente ese texto, aunque la línea tenga otras al lado."""
    q = normal(texto)
    return [p for l in lineas for p in (l.palabras or (l,)) if normal(p.texto) == q]


def buscar(lineas: List[Linea], texto: str, exacto: bool = False) -> Optional[Linea]:
    """La primera línea que es (o contiene) ese texto."""
    q = normal(texto)
    for l in lineas:
        n = normal(l.texto)
        if (n == q) if exacto else (q in n):
            return l
    return None
