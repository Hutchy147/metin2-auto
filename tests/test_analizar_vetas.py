import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.analizar_vetas import resumen_vetas, resumen_visitas   # noqa: E402
from core.visitas import COLUMNAS, fila_visita                      # noqa: E402


class V:
    def __init__(self, nombre, x, y):
        self.nombre, self.x, self.y = nombre, x, y


def test_fila_visita_cuenta_lagrimas_y_arma_los_slots():
    fila = fila_visita("CH2", 14.04, [V("Veta de Lágrima de Cielo", 84, 822), V("Veta de Cristal", 129, 794)], ahora=1000.0)
    d = dict(zip(COLUMNAS, fila))
    assert d["canal"] == "CH2" and d["n_vetas"] == 2 and d["lagrimas"] == 1 and d["segundos_leyendo"] == 14.0
    assert d["slots"] == "Veta de Cristal@129,794|Veta de Lágrima de Cielo@84,822" and d["salida_ts"] == 1000


def test_resumen_vetas_separa_el_ruido_de_la_vida():
    filas = [
        {"evento": "desaparece", "minutos_visible": "0.1", "nombre": "", "canal": "CH1", "x": "0", "y": "0"},
        {"evento": "desaparece", "minutos_visible": "9.0", "nombre": "", "canal": "CH1", "x": "0", "y": "0"},
        {"evento": "identificada", "minutos_visible": "", "nombre": "Veta de Lágrima de Cielo", "canal": "CH2", "x": "84", "y": "822"},
        {"evento": "identificada", "minutos_visible": "", "nombre": "Veta de Lágrima de Cielo", "canal": "CH2", "x": "85", "y": "823"},
    ]
    txt = resumen_vetas(filas)
    assert "ruido, no es vida): 1" in txt and "CH2=2" in txt and "1 de 1" in txt


def test_resumen_visitas_vacio_y_con_datos():
    assert "todavía no hay visitas" in resumen_visitas([])
    filas = [{"canal": "CH1", "segundos_leyendo": "14", "lagrimas": "1"}, {"canal": "CH1", "segundos_leyendo": "10", "lagrimas": "0"}]
    assert "CH1: 2 visitas, con lágrima 1 (50 %)" in resumen_visitas(filas)
