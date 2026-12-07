import csv
import os

import numpy as np

from core.diario import Diario


def cuadro():
    return np.full((60, 80, 3), 7, np.uint8)


def test_guarda_el_cuadro_y_una_linea_con_el_contexto(tmp_path):
    d = Diario(str(tmp_path / "casos"))
    ruta = d.caso("sin_cartel", cuadro(), veta="Veta de Cristal", pos=(160, 850))
    assert ruta and os.path.exists(ruta) and ruta.endswith("_sin_cartel.png")
    fila = list(csv.DictReader(open(tmp_path / "casos" / "casos.csv", encoding="utf-8")))[0]
    assert fila["motivo"] == "sin_cartel" and "Veta de Cristal" in fila["contexto"]


def test_el_mismo_motivo_no_se_repite_antes_del_enfriamiento(tmp_path):
    t = [100.0]
    d = Diario(str(tmp_path / "casos"), enfriar=10, reloj=lambda: t[0])
    assert d.caso("mob", cuadro())
    t[0] += 5
    assert d.caso("mob", cuadro()) is None
    assert d.caso("giro", cuadro())            # otro motivo sí
    t[0] += 6
    assert d.caso("mob", cuadro())


def test_tiene_tope_de_archivos_y_borra_los_mas_viejos(tmp_path):
    t = [1_700_000_000.0]
    d = Diario(str(tmp_path / "casos"), max_archivos=3, enfriar=0, reloj=lambda: t[0])
    for i in range(6):
        t[0] += 2
        d.caso(f"m{i}", cuadro())
    pngs = sorted(f for f in os.listdir(tmp_path / "casos") if f.endswith(".png"))
    assert len(pngs) == 3 and pngs[-1].endswith("_m5.png")


def test_nunca_levanta_aunque_no_pueda_escribir(tmp_path):
    archivo = tmp_path / "es_un_archivo"
    archivo.write_text("x")
    d = Diario(str(archivo / "casos"))          # la carpeta no se puede crear
    assert d.caso("x", cuadro()) is None
    d.veta(veta="x")                            # tampoco levanta


def test_resumen_una_fila_por_veta(tmp_path):
    d = Diario(str(tmp_path / "casos"), resumen=str(tmp_path / "resumen.csv"))
    d.veta(veta="Veta de Cristal", resultado="minada", clics=5, giros=1)
    d.veta(veta="Veta de Diamante", resultado="mob", clics=0, giros=3)
    filas = list(csv.DictReader(open(tmp_path / "resumen.csv", encoding="utf-8")))
    assert [f["resultado"] for f in filas] == ["minada", "mob"] and filas[0]["giros"] == "1"
