from pathlib import Path

import cv2
import numpy as np

from core import pesca

FX = Path(__file__).parent / "fixtures" / "pesca"


def _img(n):
    return cv2.imread(str(FX / f"mini_{n}.png"))


def test_pez_en_posiciones_vistas_en_el_video():
    for n, (x, y) in {"016": (196, 149), "032": (108, 101), "040": (183, 95), "056": (156, 152)}.items():
        p = pesca.pez(_img(n))
        assert p is not None and abs(p[0] - x) <= 4 and abs(p[1] - y) <= 4, (n, p)


def test_sin_pez_en_agua_vacia():
    im = np.zeros((480, 640, 3), np.uint8)
    im[:] = (230, 125, 15)
    assert pesca.pez(im) is None


def test_la_mira_roja_no_es_pez():
    im = np.zeros((480, 640, 3), np.uint8)
    im[:] = (230, 125, 15)
    cv2.circle(im, (150, 120), 7, (0, 0, 220), 2)
    assert pesca.pez(im) is None


def test_circulo_devuelve_bool_o_none():
    assert pesca.circulo_blanco(None) is None
    assert isinstance(pesca.circulo_blanco(_img("032")), bool)


def test_contador_en_cuadros_reales():
    for n in (0, 1, 2):
        im = cv2.imread(str(FX / f"cuenta_{n}.png"))
        assert pesca.ventana_abierta(im) and pesca.contador(im) == n


def test_sin_ventana_no_hay_contador_ni_barra():
    im = np.zeros((480, 640, 3), np.uint8)
    assert not pesca.ventana_abierta(im) and pesca.contador(im) is None and pesca.barra(im) is None


def test_hit_amarillo_en_cuadros_reales():
    assert not pesca.hit(cv2.imread(str(FX / "cuenta_0.png")))
    assert pesca.hit(cv2.imread(str(FX / "cuenta_1.png")))
    assert pesca.hit(cv2.imread(str(FX / "cuenta_2.png")))
    assert not pesca.hit(np.zeros((480, 640, 3), np.uint8))


def test_intento_completo_hasta_el_3_de_3_en_cuadros_reales():
    """Video del 08/12 23:21: tres «Hit» y la ventana se cierra sola con el pez ya capturado."""
    for n in ("hit1", "hit2", "hit3"):
        im = cv2.imread(str(FX / f"final_{n}.png"))
        assert pesca.ventana_abierta(im) and pesca.hit(im), n
    cerrada = cv2.imread(str(FX / "final_cerrada.png"))
    assert not pesca.ventana_abierta(cerrada) and not pesca.hit(cerrada)
    assert pesca.contador(cerrada) is None


def test_en_vivo_el_juego_es_800x600_y_las_coordenadas_vuelven_a_ese_tamano():
    """La captura real es de 800x600; las regiones se midieron en 640x480. Mismo cuadro agrandado = mismo pez, ×1,25."""
    base = _img("032")
    vivo = cv2.resize(base, (800, 600), interpolation=cv2.INTER_CUBIC)
    p0, p1 = pesca.pez(base), pesca.pez(vivo)
    assert p1 is not None and abs(p1[0] - p0[0] * 1.25) <= 6 and abs(p1[1] - p0[1] * 1.25) <= 6, (p0, p1)
    assert pesca.ventana_abierta(vivo)
    cuenta = cv2.resize(cv2.imread(str(FX / "cuenta_2.png")), (800, 600), interpolation=cv2.INTER_CUBIC)
    assert pesca.contador(cuenta) == 2 and pesca.hit(cv2.resize(cv2.imread(str(FX / "final_hit1.png")), (800, 600)))


def test_captura_en_vivo_la_linea_del_borde_no_es_un_pez():
    """Regresión del 08/12 23:47: en vivo (800x600) la línea fina del marco del agua se leía como pez en (222, 92)."""
    im = cv2.imread(str(FX / "vivo_sin_pez.png"))
    assert pesca.ventana_abierta(im) and pesca.pez(im) is None


def test_captura_en_vivo_pez_con_el_circulo_rosado():
    im = cv2.imread(str(FX / "vivo_pez_rosa.png"))
    p = pesca.pez(im)
    assert p is not None and abs(p[0] - 220) <= 8 and abs(p[1] - 185) <= 8, p
    assert pesca.circulo_blanco(im) is False                  # pez adentro = rosado


def test_el_pez_pequeno_se_encuentra_en_cualquier_slot_del_inventario():
    from core import inventario
    b = cv2.imread(str(FX / "inventario_con_peces.png"))
    region = (0, 0, 191, 356)
    assert inventario.buscar(b, region=region) is not None
    parche = b[84:116, 115:147].copy()
    vac = b.copy()
    vac[84:116, 115:147] = b[148:180, 19:51]                      # casilla vacía donde estaba
    assert inventario.buscar(vac, region=region) is None          # sin pez pequeño (hay otros peces) no hay falso positivo
    for fila in (0, 2, 4, 7):
        for col in (0, 2, 4):
            cx, cy = 35 + 32 * col, 68 + 32 * fila
            im = vac.copy()
            im[cy - 16:cy + 16, cx - 16:cx + 16] = parche
            r = inventario.buscar(im, region=region)
            assert r is not None and abs(r[0] - cx) <= 3 and abs(r[1] - cy) <= 3, (fila, col, r)


def test_el_pez_pequeno_con_brillo_de_item_nuevo_tambien_se_encuentra():
    from core import inventario
    region = (0, 0, 191, 356)
    b = cv2.imread(str(FX / "inventario_pez_con_brillo.png"))     # captura real del bot, 09/12 00:18: halo blanco-azulado
    r = inventario.buscar(b, region=region)
    assert r is not None and abs(r[0] - 103) <= 4 and abs(r[1] - 111) <= 4      # 3.ª casilla de la fila nueva
    assert inventario.buscar(b, region=region, margen=0) is None  # sin recortar el borde el halo lo tapaba (el bug)


def test_en_las_capturas_vivas_sin_pez_pequeno_no_hay_falso_positivo():
    from core import inventario
    assert inventario.pez_pequeno(cv2.imread(str(FX / "vivo_sin_pez.png"))) is None


def test_ventana_del_atun_dorado_se_detecta_y_se_elige_el_boton():
    from core import atun
    d = cv2.imread(str(FX / "atun_dorado_dialogo.png"))
    assert atun.boton(d, "abrir") == (361, 150) or all(abs(a - b) <= 2 for a, b in zip(atun.boton(d, "abrir"), (361, 150)))
    x1, y1 = atun.boton(d, "liberar")
    x2, y2 = atun.boton(d, "cebo")
    assert 25 <= (y2 - y1) <= 70 and atun.boton(d, "otra") is None


def test_el_atun_dorado_no_depende_de_donde_aparezca_ni_da_falsos_positivos():
    from core import atun
    d = cv2.imread(str(FX / "atun_dorado_dialogo.png"))
    bg = cv2.imread(str(FX / "vivo_sin_pez.png")).copy()
    reg = bg[20:348, 40:762]
    reg[:] = (reg * 0.35).astype(np.uint8)
    m = cv2.cvtColor(d, cv2.COLOR_BGR2GRAY) > 150
    reg[m] = d[m]
    x, y = atun.boton(bg, "abrir")
    assert abs(x - 401) <= 2 and abs(y - 170) <= 2          # el mismo botón desplazado (40, 20)
    for n in ("vivo_sin_pez", "vivo_pez_rosa", "inventario_con_peces", "final_cerrada", "cuenta_1"):
        assert atun.boton(cv2.imread(str(FX / f"{n}.png")), "abrir") is None, n
