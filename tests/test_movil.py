import json
import threading
import time
import urllib.request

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
