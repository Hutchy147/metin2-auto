import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from auto_m2 import movil


def test_solo_atiende_la_red_de_la_casa():
    for ip in ("192.168.100.20", "10.0.0.5", "127.0.0.1", "100.101.102.103", "::ffff:192.168.1.4"):
        assert movil.permitida(ip), ip
    for ip in ("8.8.8.8", "181.44.10.2", "::ffff:8.8.8.8", "basura"):
        assert not movil.permitida(ip), ip


def test_resume_la_corrida(tmp_path):
    c = tmp_path / "20261215_012519"
    c.mkdir()
    cab = "hora,corrida,canal,id_veta,tipo_veta,estado,evento,mensaje,posicion,distancia,personajes,resultado\n"
    filas = [
        "2026-12-15 01:29:06.1,x,CH2,v1,Veta de Ébano,buscar,veta_identificada,cartel,\"162,847\",28,,\"158,875\"",
        "2026-12-15 01:29:39.0,x,CH2,v1,Veta de Ébano,ir,llegada,,\"161,878\",4,,",
        "2026-12-15 01:30:10.0,x,CH2,v1,Veta de Ébano,minar,chat,satisfactoria,\"161,878\",4,1,",
        "2026-12-15 01:30:40.0,x,CH2,v1,Veta de Ébano,minar,chat,fallo,\"161,878\",4,1,",
    ]
    (c / "eventos.csv").write_text(cab + "\n".join(filas) + "\n", encoding="utf-8")
    r = movil.resumen_mineria(str(c), ahora=time.mktime(time.strptime("2026-12-15 01:30:50", "%Y-%m-%d %H:%M:%S")))
    assert (r["exitos"], r["fallos"], r["canal"], r["estado"], r["veta"]) == (1, 1, "CH2", "minar", "Veta de Ébano")
    assert r["hace"] == 10 and r["eventos"][0]["mensaje"] == "fallo"
    assert movil.ultima_corrida(str(tmp_path)) == str(c)


def test_ordenar_sin_bot_dice_cerrado_y_no_deja_la_orden(tmp_path):
    r = movil.ordenar("estado", espera=0.4, carpeta=str(tmp_path))
    assert r["cerrado"] and not (tmp_path / "orden.json").exists()


def test_ordenar_espera_la_respuesta_del_bot(tmp_path):
    def bot():
        for _ in range(40):
            time.sleep(0.05)
            o = tmp_path / "orden.json"
            if o.exists():
                d = json.loads(o.read_text())
                o.unlink()
                (tmp_path / "respuesta.json").write_text(json.dumps({"id": d["id"], "ok": True, "detalle": "frenado"}))
                return
    threading.Thread(target=bot, daemon=True).start()
    assert movil.ordenar("apagar", espera=3, carpeta=str(tmp_path))["detalle"] == "frenado"


def test_sin_codigo_no_contesta_la_api(monkeypatch):
    monkeypatch.setattr(movil, "token", lambda: "codigo-de-prueba-123456")
    monkeypatch.setattr(movil, "estado_completo", lambda: {"bot": "ok"})
    srv, url = movil.servir(0, host="127.0.0.1")
    puerto = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{puerto}"
        try:
            urllib.request.urlopen(base + "/api/estado")
            assert False
        except urllib.error.HTTPError as e:
            assert e.code == 401
        req = urllib.request.Request(base + "/api/estado", headers={"X-Token": "codigo-de-prueba-123456"})
        assert json.load(urllib.request.urlopen(req)) == {"bot": "ok"}
        assert b"Auto M2" in urllib.request.urlopen(base + "/").read()
        try:
            urllib.request.urlopen(base + "/..%2fconfig.json")
            assert False
        except urllib.error.HTTPError as e:
            assert e.code in (401, 404)
        assert url.endswith("?t=codigo-de-prueba-123456")
    finally:
        srv.shutdown()


def test_iniciar_abre_el_bot_si_esta_cerrado_y_espera_que_conteste():
    t, vivo, lanzados = [0.0], [False], []

    def lanzar():
        lanzados.append(t[0])

    def dormir(s):
        t[0] += s
        if lanzados and t[0] - lanzados[0] >= 6:          # el bot tarda unos segundos en contestar
            vivo[0] = True
    r = movil.arrancar_bot(lanzar=lanzar, vivo=lambda: vivo[0], dormir=dormir, reloj=lambda: t[0])
    assert r["ok"] and len(lanzados) == 1 and "Prender" in r["detalle"]


def test_iniciar_no_abre_otro_si_ya_estaba_abierto():
    lanzados = []
    r = movil.arrancar_bot(lanzar=lambda: lanzados.append(1), vivo=lambda: True)
    assert r["ok"] and not lanzados and "ya estaba" in r["detalle"]


def test_iniciar_avisa_si_el_bot_no_contesta():
    t = [0.0]
    r = movil.arrancar_bot(lanzar=lambda: None, vivo=lambda: False, dormir=lambda s: t.__setitem__(0, t[0] + s),
                           reloj=lambda: t[0], espera=10)
    assert not r["ok"] and "no contesta" in r["detalle"]


def test_vuelve_al_ultimo_canal_de_la_mineria(tmp_path, monkeypatch):
    from auto_m2 import automatizador
    monkeypatch.setattr(automatizador, "BASE_DIR", str(tmp_path))
    assert automatizador._ultimo_canal() == 1
    d = tmp_path / "vetas" / "mineria" / "20261215_090435"
    d.mkdir(parents=True)
    (d / "eventos.csv").write_text("hora,canal\n1,CH3\n2,CH4\n3,\n", encoding="utf-8")
    assert automatizador._ultimo_canal() == 4


def _apagado(orden_bot):
    """Corre apagar_pc con todo de mentira; devuelve (resultado, órdenes al bot, qué se hizo)."""
    ordenes, hecho = [], []

    def orden(cmd, espera=0):
        ordenes.append(cmd)
        return orden_bot(cmd)
    r = movil.apagar_pc({"confirmar": "apagar"}, orden=orden, cerrar_juego=lambda: hecho.append("juego") or 2,
                        apagar=lambda: hecho.append("windows"))
    return r, ordenes, hecho


def test_apagar_pc_frena_el_bot_cierra_el_juego_y_apaga():
    r, ordenes, hecho = _apagado(lambda cmd: {"ok": True})
    assert r["ok"] and ordenes == ["apagar", "salir"] and hecho == ["juego", "windows"]
    assert "bot frenado" in r["detalle"] and "2 ventanas" in r["detalle"]


def test_apagar_pc_con_el_bot_cerrado_apaga_igual():
    r, ordenes, hecho = _apagado(lambda cmd: {"ok": False, "cerrado": True})
    assert r["ok"] and ordenes == ["apagar"] and hecho == ["juego", "windows"] and "ya estaba cerrado" in r["detalle"]


def test_apagar_pc_sin_confirmar_no_hace_nada():
    for cuerpo in ({}, {"confirmar": True}, {"confirmar": "si"}):
        r = movil.apagar_pc(cuerpo, orden=lambda *a, **k: pytest.fail("frenó el bot"),
                            cerrar_juego=lambda: pytest.fail("cerró el juego"), apagar=lambda: pytest.fail("apagó"))
        assert not r["ok"]


def test_apagar_pc_avisa_si_windows_no_se_apaga():
    def no(): raise OSError("acceso denegado")
    r = movil.apagar_pc({"confirmar": "apagar"}, orden=lambda *a, **k: {"ok": True}, cerrar_juego=lambda: 1, apagar=no)
    assert not r["ok"] and "no pude apagar Windows" in r["detalle"]


def test_solo_cierra_las_ventanas_del_juego():
    ventanas = [(1, "METIN2"), (2, "metin2-auto"), (3, "METIN2"), (4, "Metin2 Bot - Explorador"), (5, "metin2 ")]
    pid = {1: 100, 2: 200, 3: 300, 4: 400, 5: 100}
    assert movil.pids_del_juego("metin2", ventanas, pid.get) == [100, 300]


def test_el_panel_no_apaga_sin_confirmar(monkeypatch):
    monkeypatch.setattr(movil, "token", lambda: "codigo-de-prueba-123456")
    pedidos = []
    monkeypatch.setattr(movil, "apagar_pc", lambda cuerpo: pedidos.append(cuerpo) or {"ok": cuerpo.get("confirmar") == "apagar"})
    srv, _ = movil.servir(0, host="127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def pedir(cuerpo, clave="codigo-de-prueba-123456"):
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/apagar_pc", data=json.dumps(cuerpo).encode(),
                                     headers={"X-Token": clave, "Content-Type": "application/json"}, method="POST")
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert pedir({}) == 400 and pedir({"confirmar": "apagar"}, clave="otra") == 401
        assert pedir({"confirmar": "apagar"}) == 200 and pedidos == [{}, {"confirmar": "apagar"}]
    finally:
        srv.shutdown()


def test_el_inventario_de_la_ventana_que_se_mira(monkeypatch):
    monkeypatch.setattr(movil, "token", lambda: "codigo-de-prueba-123456")
    pedidos = []
    monkeypatch.setattr(movil, "ordenar", lambda cmd, arg=None, espera=0: pedidos.append((cmd, arg)) or {"ok": True})
    srv, _ = movil.servir(0, host="127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def pedir(cuerpo):
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/inventario", data=json.dumps(cuerpo).encode(),
                                     headers={"X-Token": "codigo-de-prueba-123456", "Content-Type": "application/json"}, method="POST")
        return urllib.request.urlopen(req).status
    try:
        assert pedir({"ventana": "4588"}) == pedir({}) == pedir({"ventana": "../x"}) == 200
        assert pedidos == [("ver_inventario", "4588"), ("ver_inventario", None), ("ver_inventario", None)]
    finally:
        srv.shutdown()


def test_abrir_cuenta_desde_el_celular(monkeypatch):
    monkeypatch.setattr(movil, "token", lambda: "codigo-de-prueba-123456")
    pedidos = []
    monkeypatch.setattr(movil, "ordenar", lambda cmd, arg=None, espera=0: pedidos.append((cmd, arg)) or {"ok": True})
    srv, _ = movil.servir(0, host="127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def pedir(cuerpo):
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/cuenta", data=json.dumps(cuerpo).encode(),
                                     headers={"X-Token": "codigo-de-prueba-123456", "Content-Type": "application/json"}, method="POST")
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert pedir({"nombre": "tienda123"}) == 200 and pedir({}) == 400 and pedir({"nombre": "a b; rm"}) == 400
        assert pedidos == [("abrir_cuenta", "tienda123")]
    finally:
        srv.shutdown()


def test_las_tarjetas_dicen_de_que_cuenta_es_cada_ventana(monkeypatch):
    from auto_m2 import clientes
    monkeypatch.setattr(clientes, "listar", lambda *a, **k: [{"id": "50", "nombre": "Ventana 1"}, {"id": "60", "nombre": "Ventana 2"}])
    vs = movil.ventanas(None, None, False, {"50": "tienda123"})
    assert [v["nombre"] for v in vs] == ["tienda123", "Ventana 2"]


def _reinicio(modo, cuerpo, cierra=True):
    ordenes, abierto = [], [True]

    def orden(cmd, espera=0):
        ordenes.append(cmd)
        if cmd == "salir":
            abierto[0] = not cierra
        return {"ok": True, "detalle": {"modo": modo}} if abierto[0] else {"ok": False, "cerrado": True}
    r = movil.reiniciar(cuerpo, orden=orden, arrancar=lambda: ordenes.append("abrir") or {"ok": True}, dormir=lambda s: None)
    return r["ok"], ordenes


def test_reiniciar_cierra_el_bot_y_lo_abre():
    ok, ordenes = _reinicio(None, {})
    assert ok and ordenes == ["estado", "salir", "estado", "abrir"]


def test_reiniciar_con_un_modo_andando_pide_confirmar():
    assert _reinicio("Minar", {}) == (False, ["estado"]) and _reinicio("Minar", {"confirmar": "si"})[0] is False
    assert _reinicio("Minar", {"confirmar": True})[0] is True


def test_reiniciar_no_abre_otro_bot_si_el_viejo_no_se_cierra():
    ok, ordenes = _reinicio(None, {}, cierra=False)
    assert not ok and "abrir" not in ordenes


def test_el_panel_sirve_sus_letras_y_nada_mas_de_esa_carpeta(monkeypatch):
    monkeypatch.setattr(movil, "token", lambda: "codigo-de-prueba-123456")
    srv, _ = movil.servir(0, host="127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        pagina = urllib.request.urlopen(base + "/").read().decode()
        import re
        letras = re.findall(r"url\((/fuentes/[^)]+)\)", pagina)
        assert len(letras) == 5 and all(urllib.request.urlopen(base + u).status == 200 for u in letras)
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + "/fuentes/OFL.txt")
    finally:
        srv.shutdown()


def test_una_orden_no_pisa_la_de_otro_programa(tmp_path):
    """31/12, 12:58: el panel pregunta el estado cada 5 s y su orden pisó dos veces la de renovar la tienda, que nunca llegó."""
    from auto_m2.control import Control
    vistas = []
    c = Control({"estado": lambda a: vistas.append("estado"), "tienda": lambda a: vistas.append(a)}, carpeta=str(tmp_path))
    (tmp_path / "orden.json").write_text(json.dumps({"id": "panel", "t": time.time(), "cmd": "estado"}), encoding="utf-8")
    salida = []
    h = threading.Thread(target=lambda: salida.append(movil.ordenar("tienda", "renovar 7", espera=5, carpeta=str(tmp_path))))
    h.start()
    time.sleep(0.3)
    assert json.loads((tmp_path / "orden.json").read_text(encoding="utf-8"))["id"] == "panel"
    fin = time.time() + 4
    while len(vistas) < 2 and time.time() < fin:
        c.revisar()
        time.sleep(0.05)
    h.join(6)
    assert vistas == ["estado", "renovar 7"] and salida[0]["ok"]
