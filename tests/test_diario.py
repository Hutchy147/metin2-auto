import csv
import os
import time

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


def test_la_linea_de_tiempo_guarda_jpeg_livianos(tmp_path):
    d = Diario(str(tmp_path / "s" / "casos"))
    ruta = d.linea(np.random.default_rng(0).integers(0, 255, (600, 800, 3), dtype=np.uint8))
    assert ruta.endswith(".jpg") and os.path.dirname(ruta) == str(tmp_path / "s" / "linea")


def test_nueva_sesion_arma_su_propia_carpeta(tmp_path):
    from core.diario import nueva_sesion
    d = nueva_sesion(str(tmp_path / "sesiones"))
    d.caso("x", np.zeros((10, 10, 3), np.uint8))
    d.veta(veta="v")
    sesion = os.listdir(tmp_path / "sesiones")
    assert len(sesion) == 1
    base = tmp_path / "sesiones" / sesion[0]
    assert (base / "casos" / "casos.csv").exists() and (base / "resumen.csv").exists()


def test_limpiar_sesiones_borra_las_revisadas_y_salta_la_que_esta_en_uso(tmp_path, monkeypatch, capsys):
    from tools import limpiar_sesiones as ls
    monkeypatch.setattr(ls, "RAIZ", str(tmp_path))
    vieja, actual = tmp_path / "vieja", tmp_path / "actual"
    for c in (vieja, actual):
        c.mkdir()
        (c / "a.png").write_bytes(b"x" * 1000)
    hace_rato = time.time() - 3600
    os.utime(vieja / "a.png", (hace_rato, hace_rato))
    monkeypatch.setattr("sys.argv", ["x"])
    ls.main()
    assert not vieja.exists() and actual.exists()
    monkeypatch.setattr("sys.argv", ["x", "--todo"])
    ls.main()
    assert not actual.exists()


def test_nueva_sesion_poda_las_viejas_y_deja_las_ultimas(tmp_path):
    from core.diario import nueva_sesion, podar_sesiones
    for n in ("20260101_000000", "20260102_000000", "20260103_000000", "20260104_000000"):
        (tmp_path / n / "casos").mkdir(parents=True)
        (tmp_path / n / "casos" / "x.png").write_bytes(b"x")
    assert podar_sesiones(str(tmp_path / "no_existe")) == 0
    nueva_sesion(str(tmp_path), conservar=3)  # deja 2 viejas + la nueva
    assert sorted(p.name for p in tmp_path.iterdir()) == ["20260103_000000", "20260104_000000"]


def test_podar_mineria_deja_los_csv_de_las_viejas(tmp_path):
    # 15/12: con muchos reinicios se borraron las corridas del 12 y con ellas los datos de la IA de dónde pararse
    from core.diario import podar_sesiones
    for n in ("20261212_010000", "20261213_010000", "20261215_010000"):
        d = tmp_path / n
        (d / "casos").mkdir(parents=True)
        (d / "casos" / "x.png").write_bytes(b"png")
        (d / "eventos.csv").write_text("hora\n", encoding="utf-8")
        (d / "linea.txt").write_text("x", encoding="utf-8")
    assert podar_sesiones(str(tmp_path), 1, dejar=("eventos.csv",)) == 2
    for n in ("20261212_010000", "20261213_010000"):
        assert sorted(p.name for p in (tmp_path / n).iterdir()) == ["eventos.csv"]
    assert (tmp_path / "20261215_010000" / "casos" / "x.png").exists()
