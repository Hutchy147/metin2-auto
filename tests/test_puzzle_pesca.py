from core import puzzle_pesca as P


def test_piezas_del_evento():
    tamanos = {n: len(c) for n, c in P.PIEZAS.items()}
    assert tamanos == {"naranja": 1, "azul": 3, "verde": 3, "amarillo": 3, "celeste": 4, "rojo": 4, "lujo": 6}
    assert len(P.LUGARES["naranja"]) == 24 and len(P.LUGARES["lujo"]) == 4 * 3     # 3 de ancho por 2 de alto en 6×4


def test_valores_exactos():
    assert P.esperados(P.LLENO) == 0.0
    assert P.esperados(P.LLENO & ~P.bit(5, 3)) == 6.0      # un solo hueco: solo entra la 1×1, que sale 1 de cada 6
    assert 15.5 < P.esperados(0) < 15.6                    # tablero vacío, jugando bien (simulado: 15,57 en 20.000 tableros)


def test_si_no_entra_se_descarta():
    tablero = P.LLENO & ~P.bit(0, 0)                      # queda un solo hueco
    assert P.sugerir(tablero, "celeste")["accion"] == "descartar"
    s = P.sugerir(tablero, "naranja")
    assert s == {"accion": "poner", "columna": 0, "fila": 0, "celdas": [[0, 0]], "faltan": 0.0}


def test_descarta_si_ponerla_deja_huecos_sueltos():
    # Huecos: un 2×2 arriba a la izquierda más (3, 1) y (4, 2). La ┐ solo entra en el 2×2 y deja tres huecos de una casilla.
    tablero = P.LLENO & ~P.desde_celdas([[1, 0], [2, 0], [1, 1], [2, 1], [3, 1], [4, 2]])
    s = P.sugerir(tablero, "amarillo")
    assert s["accion"] == "descartar" and s["motivo"] == "conviene"
    assert P.sugerir(tablero, "celeste")["accion"] == "poner"


def test_la_sugerencia_entra_en_el_tablero():
    tablero = P.desde_celdas([[0, 0], [1, 0], [0, 1]])
    s = P.sugerir(tablero, "rojo")
    assert s["accion"] == "poner"
    puesta = P.desde_celdas(s["celdas"])
    assert not puesta & tablero and all(0 <= c < P.COLUMNAS and 0 <= f < P.FILAS for c, f in s["celdas"])


def test_no_deja_un_hueco_aislado_si_puede_evitarlo():
    # Fila de abajo llena salvo dos huecos juntos: el 2×2 no entra ahí, el resto del tablero está libre.
    tablero = P.desde_celdas([[c, 3] for c in range(P.COLUMNAS) if c not in (2, 3)])
    lleno = tablero | P.desde_celdas(P.sugerir(tablero, "naranja")["celdas"])
    for f in range(P.FILAS):
        for c in range(P.COLUMNAS):
            if lleno & P.bit(c, f):
                continue
            vecinos = [(c + dx, f + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                       if 0 <= c + dx < P.COLUMNAS and 0 <= f + dy < P.FILAS]
            assert any(not lleno & P.bit(x, y) for x, y in vecinos), (c, f)


def test_la_tabla_guardada_es_la_que_calcula_el_codigo():
    import numpy as np
    assert np.array_equal(P.calcular_valores(), P.valores())


def test_cofre_por_intentos():
    assert P.cofre(10).startswith("grande") and P.cofre(11).startswith("mediano")
    assert P.cofre(24).startswith("mediano") and P.cofre(25).startswith("chico")


def test_api_del_celular():
    from auto_m2 import movil
    r = movil.sugerir_pieza({"celdas": [[c, f] for f in range(4) for c in range(6) if (c, f) != (5, 3)], "pieza": "naranja"})
    assert r["ok"] and r["accion"] == "poner" and r["celdas"] == [[5, 3]]
    assert movil.sugerir_pieza({"celdas": [], "pieza": "violeta"})["ok"] is False
