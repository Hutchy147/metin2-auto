from pathlib import Path

import cv2
import numpy as np
import pytest

from core.vista import YO, detectar

DIR = Path(__file__).parent / "fixtures" / "vista"

# Mobs contados a mano en cada captura (cámara lejos, cerca y desde arriba). Una etiqueta cuenta si se
# alcanza a leer su nombre rojo, aunque el «Lv» esté tapado por el HUD o el nombre cortado en el borde.
A_MANO = {"13": 10, "17": 5, "22": 8, "30": 3, "42": 1, "49": 0}


def _img(n):
    im = cv2.imread(str(DIR / f"vista_21-43-{n}.png"))
    assert im is not None and im.shape[:2] == (600, 800)
    return im


@pytest.mark.parametrize("n,esperado", sorted(A_MANO.items()))
def test_cuenta_los_mobs_como_a_mano(n, esperado):
    v = detectar(_img(n))
    assert abs(v.cuenta - esperado) <= 1, f"{n}: detecté {v.cuenta}, a mano {esperado}"
    assert v.cuenta == esperado       # hoy coincide exacto; si deja de pasar, mirar el cambio


@pytest.mark.parametrize("n", sorted(A_MANO))
def test_reconoce_el_propio_y_no_lo_cuenta(n):
    v = detectar(_img(n))
    assert v.propio is not None
    assert v.desconocidos == []                       # en estas capturas no hay otros jugadores
    px, py, _pw, _ph = v.propio
    # mi «Lv» no es el comienzo de ninguna etiqueta de mob (otro rótulo puede dibujarse encima, como en la 22)
    assert all((m.x, m.y) != (px, py) for m in v.mobs)


def test_el_item_rojo_del_suelo_no_es_un_mob():
    v = detectar(_img("13"))          # el ícono rojo del ítem está en (136..160, 176..200)
    assert all(not (m.x < 165 and 130 < m.x + m.w and m.y < 200 and 176 < m.y + m.h) for m in v.mobs)


def test_el_aro_rojo_de_seleccion_no_es_un_mob():
    # vista de arriba: el aro rojo pasa por encima de mi nombre y por los pies; hay un solo mob real
    v = detectar(_img("42"))
    assert v.cuenta == 1 and v.mobs[0].con_nivel
    assert v.mobs[0].x > 500          # el «Jefe Arahan Bestial» de la derecha, no mi nombre ni mis pies


def test_nombre_cortado_en_el_borde_cuenta_sin_nivel():
    v = detectar(_img("13"))
    cortados = [m for m in v.mobs if not m.con_nivel]
    assert len(cortados) == 1 and cortados[0].x <= 2


def test_mobs_cerca_y_lejos():
    assert detectar(_img("22")).hay_alguien_cerca()
    assert len(detectar(_img("22")).mobs_cerca()) == 3
    assert not detectar(_img("49")).hay_alguien_cerca()
    assert all(m.distancia(YO) > 120 for m in detectar(_img("17")).mobs)


def test_un_texto_que_no_es_rojo_queda_como_desconocido():
    im = _img("49").copy()
    cv2.putText(im, "Lv 53", (500, 200), cv2.FONT_HERSHEY_PLAIN, 0.9, (51, 255, 152), 1)
    cv2.putText(im, "OtroJugador", (535, 200), cv2.FONT_HERSHEY_PLAIN, 0.9, (255, 255, 255), 1)
    v = detectar(im)
    assert v.cuenta == 0
    assert len(v.desconocidos) == 1 and v.desconocidos[0].tipo == "desconocido"


def test_ignora_el_hud():
    im = _img("49").copy()
    cv2.putText(im, "Lv 54", (672, 60), cv2.FONT_HERSHEY_PLAIN, 0.9, (51, 255, 152), 1)       # sobre el minimapa
    cv2.putText(im, "Jefe Arahan Bestial", (700, 60), cv2.FONT_HERSHEY_PLAIN, 0.9, (9, 22, 235), 1)
    assert detectar(im).cuenta == 0


def test_entradas_raras_no_rompen():
    assert detectar(None).cuenta == 0
    assert detectar(np.zeros((600, 800, 3), np.uint8)).cuenta == 0
    assert detectar(np.zeros((50, 50), np.uint8)).cuenta == 0


def test_nombres_tapados_por_el_minimapa_y_la_ventana_del_objetivo():
    # captura 35: a mano hay 6 etiquetas de mob; 4 enteras, «Fanático Oscuro S…» asomando entre la ventana del
    # objetivo y el minimapa, y un «Lv 53 A…» con el resto del nombre bajo el minimapa (la «A» se ve en rojo)
    v = detectar(_img("35"))
    assert v.cuenta == 6 and v.desconocidos == []
    assert any(m.y < 12 and 620 < m.x < 640 for m in v.mobs)          # el Fanático de arriba
    assert any(625 < m.x < 640 and 70 < m.y < 85 for m in v.mobs)      # el «Lv 53 A…»


def test_un_lv_suelto_sin_letra_roja_es_desconocido():
    im = _img("49").copy()                                            # sin mobs; dibujo un «Lv» verde pegado al minimapa
    cv2.putText(im, "Lv 53", (630, 90), cv2.FONT_HERSHEY_PLAIN, 0.9, (51, 255, 152), 1, cv2.LINE_AA)
    v = detectar(im)
    assert v.cuenta == 0 and len(v.desconocidos) == 1


def test_el_propio_con_titulo_de_otro_color_no_cuenta_como_desconocido():
    import cv2
    from pathlib import Path
    frame = cv2.imread(str(Path(__file__).parent / "fixtures" / "vista" / "propio_sin_titulo_celeste.png"))
    v = detectar(frame)
    assert v.propio is not None and v.desconocidos == [] and v.mobs == []
