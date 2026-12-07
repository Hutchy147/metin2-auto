import numpy as np

from core.mapa import Mapa
from core.visor import Visor


def test_el_visor_dibuja_la_ruta_y_la_veta():
    v = Visor(Mapa("t"))
    v.pos = (100, 800)
    base = v.render().copy()
    v.ruta_desde, v.trazado, v.veta, v.ruta_texto = (100, 800), [(130, 798), (180, 780)], (180, 780), "Ruta lista"
    v.encuadrar()
    con = v.render()
    magenta = (con[..., 0] == 255) & (con[..., 1] == 0) & (con[..., 2] == 255)
    assert magenta.sum() > 30                                  # la línea
    assert ((con[..., 1] == 255) & (con[..., 2] == 255) & (con[..., 0] == 0)).sum() > 5   # la cruz de la veta
    assert not np.array_equal(base, con)
