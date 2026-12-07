import numpy as np

from core.mosaico import LADO, R, Mosaico, _origen, mascara_terreno
from core.radar import CENTRO


def _mundo(u, v):
    """Terreno sintético suave y asimétrico: color en función de la coordenada del mundo."""
    r = 120 + 50 * np.sin(u / 13.0) * np.cos(v / 17.0)
    g = 110 + 45 * np.sin((u + v) / 21.0)
    b = 100 + 40 * np.cos(u / 9.0 - v / 25.0)
    return np.stack([b, g, r], -1).clip(0, 255)   # BGR


def _frame(pos):
    """Pantalla 800×600 con el minimapa mostrando `_mundo` centrado en `pos` (1 px = 2 unidades)."""
    f = np.zeros((600, 800, 3), np.uint8)
    ox, oy = _origen()
    yy, xx = np.mgrid[0:LADO, 0:LADO]
    u = pos[0] + (xx + ox + 0.5 - CENTRO[0]) * 2
    v = pos[1] + (yy + oy + 0.5 - CENTRO[1]) * 2
    f[oy:oy + LADO, ox:ox + LADO] = _mundo(u, v).astype(np.uint8)
    return f


def test_el_mosaico_reconstruye_el_terreno_en_su_lugar():
    m = Mosaico()
    posiciones = [(200, 800), (212, 800), (224, 806), (236, 812), (230, 824), (218, 830), (206, 824)]
    for p in posiciones:
        assert m.agregar(p, _frame(p))
    img = m.imagen().astype(float)
    vistos = m.cuenta > 0
    assert vistos.sum() > 5000
    jj, ii = np.nonzero(vistos)
    esperado = _mundo(m.x0 + ii + 0.5, m.y0 + jj + 0.5)
    err = np.abs(img[jj, ii] - esperado)
    assert err.mean() < 2.5, f"error medio {err.mean():.2f}"
    assert np.percentile(err, 99) < 8, "hay zonas mal alineadas"


def test_dos_pasadas_por_el_mismo_lugar_coinciden():
    a, b = Mosaico(), Mosaico()
    for p in [(200, 800), (220, 810), (240, 800)]:
        a.agregar(p, _frame(p))
    for p in [(240, 800), (222, 804), (206, 812), (200, 800)]:
        b.agregar(p, _frame(p))
    x0, y0 = max(a.x0, b.x0), max(a.y0, b.y0)
    x1 = min(a.x0 + a.cuenta.shape[1], b.x0 + b.cuenta.shape[1])
    y1 = min(a.y0 + a.cuenta.shape[0], b.y0 + b.cuenta.shape[0])
    ia, ib = a.imagen().astype(float), b.imagen().astype(float)
    sa = ia[y0 - a.y0:y1 - a.y0, x0 - a.x0:x1 - a.x0]
    sb = ib[y0 - b.y0:y1 - b.y0, x0 - b.x0:x1 - b.x0]
    ok = (a.cuenta[y0 - a.y0:y1 - a.y0, x0 - a.x0:x1 - a.x0] > 0) & (b.cuenta[y0 - b.y0:y1 - b.y0, x0 - b.x0:x1 - b.x0] > 0)
    assert ok.sum() > 3000
    assert np.abs(sa - sb)[ok].mean() < 3


def test_la_mascara_saca_lo_que_no_es_terreno():
    f = _frame((200, 800))
    ox, oy = _origen()

    def en(dx, dy):                       # px de la ventana a (dx, dy) del jugador
        return int(round(CENTRO[0] + dx)) - ox, int(round(CENTRO[1] + dy)) - oy

    f[oy + en(-20, -20)[1]:oy + en(-20, -20)[1] + 3, ox + en(-20, -20)[0]:ox + en(-20, -20)[0] + 3] = (40, 220, 40)  # veta
    m = mascara_terreno(f)
    assert m[en(-30, -30)[1], en(-30, -30)[0]]          # terreno limpio
    assert not m[en(-20, -20)[1], en(-20, -20)[0]]      # punto verde de veta
    assert not m[en(10, 10)[1], en(10, 10)[0]]          # cursor del juego
    assert not m[en(-30, 3)[1], en(-30, 3)[0]]          # cartel de posición
    assert not m[en(0, 0)[1], en(0, 0)[0]]              # el personaje
    assert not m[0, 0]                                  # fuera del círculo


def test_ignora_pantallas_que_no_son_800x600():
    assert not Mosaico().agregar((200, 800), np.zeros((300, 400, 3), np.uint8))


def test_guardar_cargar_y_respaldar(tmp_path):
    m = Mosaico()
    for p in [(200, 800), (214, 806)]:
        m.agregar(p, _frame(p))
    ruta = tmp_path / "t_terreno.png"
    m.guardar(ruta)
    assert ruta.exists() and ruta.with_suffix(".json").exists()
    n = Mosaico.cargar(ruta)
    assert (n.x0, n.y0, n.cuadros) == (m.x0, m.y0, m.cuadros)
    assert np.array_equal(n.imagen(), m.imagen())
    copia = Mosaico.respaldar(ruta, "prueba")
    assert copia and copia.exists() and copia.parent.name == "backups"
    assert Mosaico.respaldar(tmp_path / "no_existe.png") is None
    # se puede seguir sumando después de cargar
    assert n.agregar((226, 812), _frame((226, 812)))
    assert n.cuadros == m.cuadros + 1
