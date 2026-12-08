import json
import os

from auto_m2.control import Control


def control(tmp_path, t=[1000.0], **man):
    return Control(man, carpeta=str(tmp_path), reloj=lambda: t[0]), t


def escribir(tmp_path, **orden):
    with open(tmp_path / "orden.json", "w", encoding="utf-8") as f:
        json.dump(orden, f)


def test_ejecuta_una_orden_conocida_borra_el_archivo_y_responde(tmp_path):
    c, _ = control(tmp_path, estado=lambda a: {"modo": None})
    escribir(tmp_path, id="1", t=1000.0, cmd="estado")
    r = c.revisar()
    assert r["ok"] and r["id"] == "1" and r["detalle"] == {"modo": None}
    assert not os.path.exists(tmp_path / "orden.json")
    assert json.load(open(tmp_path / "respuesta.json", encoding="utf-8"))["ok"] is True


def test_una_orden_fuera_de_la_lista_se_rechaza(tmp_path):
    ejecutado = []
    c, _ = control(tmp_path, estado=lambda a: ejecutado.append(a))
    escribir(tmp_path, id="2", t=1000.0, cmd="powershell", arg="calc")
    r = c.revisar()
    assert not r["ok"] and "desconocida" in r["detalle"] and ejecutado == []


def test_una_orden_vieja_no_se_ejecuta(tmp_path):
    ejecutado = []
    c, t = control(tmp_path, panico=lambda a: ejecutado.append(1))
    escribir(tmp_path, id="3", t=900.0, cmd="panico")        # hace 100 s
    r = c.revisar()
    assert not r["ok"] and "vencida" in r["detalle"] and ejecutado == []


def test_pasa_el_argumento_al_manejador(tmp_path):
    c, _ = control(tmp_path, equipo=lambda a: f"equipo {a}")
    escribir(tmp_path, id="4", t=1000.0, cmd="equipo", arg="armar")
    assert c.revisar()["detalle"] == "equipo armar"


def test_un_manejador_que_explota_no_tira_el_bot(tmp_path):
    def explota(a):
        raise RuntimeError("sin juego")
    c, _ = control(tmp_path, giro=explota)
    escribir(tmp_path, id="5", t=1000.0, cmd="giro", arg="e")
    r = c.revisar()
    assert not r["ok"] and "sin juego" in r["detalle"]


def test_un_archivo_que_no_es_json_se_descarta_con_respuesta(tmp_path):
    c, _ = control(tmp_path, estado=lambda a: 1)
    (tmp_path / "orden.json").write_text("{no es json", encoding="utf-8")
    assert c.revisar() is None                       # recién escrito: puede estar a medias, se espera
    viejo = os.path.getmtime(tmp_path / "orden.json") - 10
    os.utime(tmp_path / "orden.json", (viejo, viejo))
    r = c.revisar()
    assert not r["ok"] and not os.path.exists(tmp_path / "orden.json")


def test_sin_archivo_no_hace_nada(tmp_path):
    c, _ = control(tmp_path, estado=lambda a: 1)
    assert c.revisar() is None
