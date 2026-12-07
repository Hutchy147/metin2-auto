import json

import cv2
import numpy as np

from core.mapa import Mapa
from core.mosaico import Mosaico
from core.visor import ALTO, ANCHO, BARRA, Visor


def _visor(tmp_path, con_terreno=False):
    mapa = Mapa("t")
    for x in range(100, 140, 4):
        mapa.visitar(x, 200)
    ruta = tmp_path / "t.json"
    mapa.guardar(ruta)
    mos = None
    if con_terreno:
        mos = Mosaico()
        mos.x0, mos.y0 = 90, 180
        mos.suma = np.full((60, 80, 3), 90, np.float32)
        mos.cuenta = np.ones((60, 80), np.float32)
        mos.cuadros = 1
    v = Visor(mapa, ruta, mos, avisar=lambda s: None)
    v.cx, v.cy, v.escala = 120.0, 200.0, 4.0
    return v, mapa, ruta


def _clic(v, x, y, derecho=False):
    """Clic en coordenadas del mundo (se pasa a píxeles de la ventana, con la barra de arriba)."""
    sx, sy = v.pantalla(x, y)
    if derecho:
        v.mouse(cv2.EVENT_RBUTTONDOWN, sx, sy + BARRA)
    else:
        v.mouse(cv2.EVENT_LBUTTONDOWN, sx, sy + BARRA)
        v.mouse(cv2.EVENT_LBUTTONUP, sx, sy + BARRA)


def _dibujar_triangulo(v):
    for p in [(110, 190), (130, 190), (120, 210)]:
        _clic(v, *p)


def test_clics_arman_un_poligono_y_enter_lo_guarda_con_respaldo(tmp_path):
    v, mapa, ruta = _visor(tmp_path)
    _dibujar_triangulo(v)
    assert v.poligono == [(110, 190), (130, 190), (120, 210)]
    v.tecla(13)
    assert list(mapa.zonas) == ["zona_dibujada_1"]
    assert mapa.en_zona_prohibida(120, 195) == "zona_dibujada_1"
    assert json.loads(ruta.read_text())["zonas"]["zona_dibujada_1"] == [[110, 190], [130, 190], [120, 210]]
    respaldos = list((tmp_path / "backups").glob("t_*_antes_de_dibujar.json"))
    assert len(respaldos) == 1 and "zonas" in respaldos[0].read_text()
    assert json.loads(respaldos[0].read_text())["zonas"] == {}      # el respaldo es de ANTES


def test_el_respaldo_se_hace_una_sola_vez_por_sesion(tmp_path):
    v, mapa, ruta = _visor(tmp_path)
    _dibujar_triangulo(v)
    v.tecla(13)
    _dibujar_triangulo(v)
    v.tecla(13)
    assert len(list((tmp_path / "backups").glob("*.json"))) == 1
    assert len(mapa.zonas) == 2


def test_menos_de_3_vertices_no_cierra_zona(tmp_path):
    v, mapa, _ = _visor(tmp_path)
    _clic(v, 110, 190)
    _clic(v, 130, 190)
    v.tecla(13)
    assert not mapa.zonas and len(v.poligono) == 2


def test_clic_derecho_saca_vertices_y_despues_borra_la_zona(tmp_path):
    v, mapa, ruta = _visor(tmp_path)
    _dibujar_triangulo(v)
    _clic(v, 0, 0, derecho=True)
    assert len(v.poligono) == 2
    _clic(v, 120, 210)
    v.tecla(13)
    assert len(mapa.zonas) == 1
    _clic(v, 120, 195, derecho=True)                # sin zona en curso: borra la que está debajo
    assert not mapa.zonas
    assert json.loads(ruta.read_text())["zonas"] == {}


def test_clic_derecho_fuera_de_toda_zona_no_borra_nada(tmp_path):
    v, mapa, _ = _visor(tmp_path)
    _dibujar_triangulo(v)
    v.tecla(13)
    _clic(v, 300, 300, derecho=True)
    assert len(mapa.zonas) == 1


def test_u_deshace_alta_y_baja(tmp_path):
    v, mapa, ruta = _visor(tmp_path)
    _dibujar_triangulo(v)
    v.tecla(13)
    v.tecla(ord("u"))
    assert not mapa.zonas and not json.loads(ruta.read_text())["zonas"]
    _dibujar_triangulo(v)
    v.tecla(13)
    _clic(v, 120, 195, derecho=True)
    assert not mapa.zonas
    v.tecla(ord("u"))
    assert len(mapa.zonas) == 1
    v.tecla(ord("u"))
    v.tecla(ord("u"))                                # sin nada que deshacer: no rompe
    assert not mapa.zonas


def test_esc_cancela_la_zona_en_curso(tmp_path):
    v, mapa, _ = _visor(tmp_path)
    _dibujar_triangulo(v)
    v.tecla(27)
    assert not v.poligono and not mapa.zonas


def test_un_arrastre_mueve_la_vista_y_no_pone_vertices(tmp_path):
    v, _, _ = _visor(tmp_path)
    cx0 = v.cx
    sx, sy = ANCHO // 2, ALTO // 2 + BARRA
    v.mouse(cv2.EVENT_LBUTTONDOWN, sx, sy)
    v.mouse(cv2.EVENT_MOUSEMOVE, sx + 40, sy, cv2.EVENT_FLAG_LBUTTON)
    v.mouse(cv2.EVENT_LBUTTONUP, sx + 40, sy)
    assert not v.poligono
    assert abs((cx0 - v.cx) - 40 / v.escala) < 1e-6


def test_el_zoom_deja_fijo_el_punto_bajo_el_mouse(tmp_path):
    v, _, _ = _visor(tmp_path)
    sx, sy = 200, 150
    antes = v.mundo(sx, sy)
    v.zoom(1.25, sx, sy)
    despues = v.mundo(sx, sy)
    assert abs(antes[0] - despues[0]) < 1e-6 and abs(antes[1] - despues[1]) < 1e-6
    assert v.escala > 4.0


def test_render_con_y_sin_terreno(tmp_path):
    for con in (False, True):
        v, mapa, _ = _visor(tmp_path, con_terreno=con)
        mapa.zonas["z"] = [(100, 190), (120, 190), (110, 210)]
        v.pos = (120, 200)
        _clic(v, 105, 195)
        img = v.render()
        assert img.shape == (ALTO + BARRA, ANCHO, 3)
        assert img[BARRA:].std() > 5
    # con el terreno se nota el fondo gris donde hay mosaico y no donde no hay
    v, _, _ = _visor(tmp_path, con_terreno=True)
    a = v.render()
    v.alpha = 0.0
    b = v.render()
    assert np.abs(a.astype(int) - b.astype(int)).sum() > 0


def test_mapa_agrega_y_borra_zonas_con_nombres_unicos():
    m = Mapa("t")
    assert m.agregar_zona([(0, 0), (1, 0)]) is None
    a = m.agregar_zona([(0, 0), (4, 0), (0, 4)])
    b = m.agregar_zona([(0, 0), (4, 0), (0, 4)])
    assert a != b
    assert m.borrar_zona(a) and not m.borrar_zona(a)
    c = m.agregar_zona([(0, 0), (4, 0), (0, 4)])
    assert c == a                                    # el nombre libre más bajo
