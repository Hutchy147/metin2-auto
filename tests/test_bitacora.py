import csv

from core.bitacora import Bitacora
from core.mapa import Mapa


class Reloj:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def mapa():
    m = Mapa("t")
    m.zonas["escalera_x"] = [(100, 100), (120, 100), (120, 120), (100, 120)]
    return m


def filas(carpeta, nombre):
    return list(csv.DictReader(open(f"{carpeta}/{nombre}", encoding="utf-8")))


def test_roza_una_zona_se_anota_una_vez_por_ventana(tmp_path):
    r = Reloj()
    b = Bitacora(str(tmp_path), mapa(), reloj=r)
    b.posicion((95, 110))                      # a 5 u del borde
    b.posicion((96, 110))                      # misma ventana: no repite
    r.t += 10
    b.posicion((110, 110))                     # adentro
    ev = filas(tmp_path, "eventos.csv")
    assert [e["tipo"] for e in ev] == ["cerca_de_zona", "dentro_de_zona"]
    assert ev[0]["detalle"] == "escalera_x"


def test_lejos_de_todo_no_hay_evento_y_el_trazo_va_cada_2_s(tmp_path):
    r = Reloj()
    b = Bitacora(str(tmp_path), mapa(), reloj=r)
    for i in range(5):
        b.posicion((10 + i, 10))
        r.t += 1.0
    assert not (tmp_path / "eventos.csv").exists()
    assert len(filas(tmp_path, "trazo.csv")) == 3


def test_el_resumen_cuenta_eventos_y_zonas(tmp_path):
    b = Bitacora(str(tmp_path), mapa(), reloj=Reloj())
    b.evento("aviso", "hola")
    b.posicion((110, 110))
    b.cerrar("frenado")
    txt = (tmp_path / "resumen.md").read_text(encoding="utf-8")
    assert "aviso: 1" in txt and "escalera_x: 1 veces" in txt
