import numpy as np

from core.catalogo import Catalogo


def _escena(seed, roca_color=(40, 60, 120), en=(300, 250)):
    rng = np.random.default_rng(seed)
    f = np.clip(rng.normal(150, 10, (600, 800, 3)), 0, 255).astype(np.uint8)       # piso claro
    x, y = en
    f[y - 15:y + 15, x - 20:x + 20] = roca_color                                     # la roca
    f[y - 8:y + 2, x - 6:x + 10] = (20, 200, 220)                                    # su veta de color
    return f


def test_guarda_la_roca_confirmada_y_despues_la_reconoce_sin_cartel(tmp_path):
    c = Catalogo("vetas", carpeta=tmp_path)
    assert c.guardar("Veta de Lágrima de Cielo", _escena(0), (300, 250))
    otra_vez = Catalogo("vetas", carpeta=tmp_path)                    # se lee del disco
    etiqueta, sim = otra_vez.reconocer(_escena(1, en=(500, 300)), (502, 297))   # otra escena, la roca algo corrida
    assert etiqueta == "Veta de Lágrima de Cielo", sim


def test_no_confunde_piso_ni_otra_cosa_con_la_veta(tmp_path):
    c = Catalogo("vetas", carpeta=tmp_path)
    c.guardar("Veta de Lágrima de Cielo", _escena(0), (300, 250))
    vacio = _escena(2)
    assert c.reconocer(vacio, (600, 450))[0] is None                           # piso sin nada
    mob = _escena(3, roca_color=(180, 90, 200), en=(500, 300))                # algo rosado, otra forma de color
    mob[290:310, 494:510] = (180, 90, 200)
    assert c.reconocer(mob, (500, 300))[0] is None


def test_solo_compara_con_la_veta_buscada_y_limita_guardados(tmp_path):
    c = Catalogo("vetas", carpeta=tmp_path)
    assert c.guardar("Veta de Ébano", _escena(0), (300, 250))
    assert c.guardar("Veta de Ébano", _escena(1), (300, 250)) is None          # menos de 30 s: no repite
    assert c.reconocer(_escena(4), (300, 250), solo="Veta de Diamante")[0] is None
