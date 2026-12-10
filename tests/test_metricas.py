from core import metricas


def test_cuenta_exitos_y_trabas_por_gente(tmp_path):
    (tmp_path / "eventos.csv").write_text(
        '10:00:00,CH1,1,1,aviso,«La minería ha resultado satisfactoria.» (1 s)\n'
        '10:30:00,CH1,1,1,aviso,"Traba #1 en (1, 1) rumbo 6° hacia (2, 2): cambio_imagen=[1], mobs=sí, zona=-."\n', encoding="utf-8")
    m = metricas.de_sesion(tmp_path)
    assert m["exitos"] == 1 and m["trabas_por_gente"] == 1 and m["minutos"] == 30.0
