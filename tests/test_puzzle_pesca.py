from core import puzzle_pesca as P


def test_piezas_del_evento():
    tamanos = {n: len(c) for n, c in P.PIEZAS.items()}
    assert tamanos == {"naranja": 1, "azul": 3, "verde": 3, "amarillo": 3, "celeste": 4, "rojo": 4, "lujo": 6}
    assert len(P.LUGARES["naranja"]) == 24 and len(P.LUGARES["lujo"]) == 5 * 2     # 2 de ancho por 3 de alto en 6×4


def test_si_no_entra_se_descarta():
    tablero = P.LLENO & ~P.bit(0, 0)                      # queda un solo hueco
    assert P.sugerir(tablero, "celeste")["accion"] == "descartar"
    s = P.sugerir(tablero, "naranja")
    assert s == {"accion": "poner", "columna": 0, "fila": 0, "celdas": [[0, 0]], "faltan": 0.0}


def test_la_sugerencia_entra_en_el_tablero():
    tablero = P.desde_celdas([[0, 0], [1, 0], [0, 1]])
    s = P.sugerir(tablero, "rojo", partidas=10)
    assert s["accion"] == "poner"
    puesta = P.desde_celdas(s["celdas"])
    assert not puesta & tablero and all(0 <= c < P.COLUMNAS and 0 <= f < P.FILAS for c, f in s["celdas"])


def test_no_deja_un_hueco_aislado_si_puede_evitarlo():
    # Fila de abajo llena salvo dos huecos juntos: el 2×2 no entra ahí, el resto del tablero está libre.
    tablero = P.desde_celdas([[c, 3] for c in range(P.COLUMNAS) if c not in (2, 3)])
    s = P.sugerir(tablero, "naranja", partidas=20)
    puesto = P.desde_celdas(s["celdas"])
    assert P._aislados(tablero | puesto) == 0


def test_cofre_por_intentos():
    assert P.cofre(10).startswith("grande") and P.cofre(11).startswith("mediano")
    assert P.cofre(24).startswith("mediano") and P.cofre(25).startswith("chico")


def test_api_del_celular():
    from auto_m2 import movil
    r = movil.sugerir_pieza({"celdas": [[c, f] for f in range(4) for c in range(6) if (c, f) != (5, 3)], "pieza": "naranja"})
    assert r["ok"] and r["accion"] == "poner" and r["celdas"] == [[5, 3]]
    assert movil.sugerir_pieza({"celdas": [], "pieza": "violeta"})["ok"] is False
