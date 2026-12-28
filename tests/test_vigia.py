import numpy as np

from auto_m2 import vigia as v
from core.vitals import read_bar


def barra(llena: float, w=200, h=20):
    img = np.zeros((100, 400, 3), np.uint8)
    img[40:40 + h, 50:50 + int(w * llena)] = (20, 20, 200)  # BGR: rojo
    return img


ROI = [50 / 400, 40 / 100, 200 / 400, 20 / 100]


def test_read_bar_mide_el_llenado():
    assert abs(read_bar(barra(0.5), ROI) - 0.5) < 0.02
    assert read_bar(barra(1.0), ROI) > 0.98


def test_read_bar_sin_rojo_es_none_no_cero():
    assert read_bar(barra(0.0), ROI) is None


def test_actividad_ignora_lo_que_manda_el_bot_y_las_teclas_de_control():
    t = [100.0]
    a = v.Actividad(ignorar=("8",), clock=lambda: t[0])
    v.ULTIMO_ENVIO = 99.9
    a.tecla("z"); assert not a.activo(3)       # la mandó el bot
    t[0] = 101; a.tecla("8"); assert not a.activo(3)   # tecla de control del bot
    a.tecla("w"); assert a.activo(3)
    t[0] = 105; assert not a.activo(3)


def test_rendimiento_suma_y_cruza_nivel(tmp_path):
    r = v.Rendimiento(str(tmp_path / "r.csv"))
    r.iniciar(0, 90.0); r.muestra(10, 95.0, "A pie"); r.muestra(20, 5.0, "A pie")
    assert abs(r.ganado - 15.0) < 1e-6
    assert "A pie" in r.cerrar(3600, "A pie") and (tmp_path / "r.csv").exists()


class FakeBot:
    active = "A pie"
    def __init__(self): self.paro = False
    def stop(self): self.paro = True


def test_vigia_frena_y_avisa_si_no_sube_la_exp(monkeypatch):
    t = [0.0]
    monkeypatch.setattr("core.scale.read_exp", lambda f: (None, 40.0, []))
    vg = v.Vigia({"alerta_sin_exp_min": 5}, bot=FakeBot(), clock=lambda: t[0])
    vg.procesar(barra(1.0))
    t[0] = 301; vg.procesar(barra(1.0))
    assert "EXP" in vg.ultimo_aviso[1]


def test_vigia_lee_hp_y_la_vence(monkeypatch):
    t = [0.0]
    monkeypatch.setattr("core.scale.read_exp", lambda f: (None, 10.0, []))
    vg = v.Vigia({"hp_bar": ROI}, bot=FakeBot(), clock=lambda: t[0])
    vg.procesar(barra(0.4)); assert abs(vg.hp_actual() - 0.4) < 0.02
    t[0] = 10; assert vg.hp_actual() is None


def test_muerte_frena_el_bot(monkeypatch):
    class Det:
        def process_frame(self, frame, now, cb): cb({"id": "muerte"}, 1.0, frame)
    b = FakeBot(); vg = v.Vigia({}, bot=b, detector=Det(), clock=lambda: 0.0)
    monkeypatch.setattr(vg, "guardar_captura", lambda *a: None)
    import core.scale as sc; sc_read = sc.read_exp; sc.read_exp = lambda f: None
    try: vg.procesar(barra(1.0))
    finally: sc.read_exp = sc_read
    assert b.paro and "murió" in vg.ultimo_aviso[1]


def test_detecta_el_icono_de_veneno_solo_cuando_esta():
    import os
    import cv2
    from core.config import TEMPLATES_DIR
    tmpl = cv2.imread(os.path.join(TEMPLATES_DIR, "veneno_icono.png"))
    sano = np.zeros((600, 800, 3), np.uint8)
    enfermo = sano.copy()
    h, w = tmpl.shape[:2]
    enfermo[52:52 + h, 178:178 + w] = tmpl
    t = [100.0]
    vig = v.Vigia({"hp_bar": ROI}, clock=lambda: t[0])
    vig._ancla = True                       # la interfaz se ve
    vig._exp_t = t[0] + 999                 # sin leer EXP (cuesta ~0,5 s y acá no importa)
    vig.procesar(enfermo)
    assert vig.envenenado()
    t[0] += 1; vig.procesar(sano)
    assert not vig.envenenado()


def test_read_bar_no_se_confunde_con_la_textura_oscura_de_la_barra():
    # barra llena con franjas oscuras: antes daba ~60 %; ahora mide hasta dónde llega el rojo
    img = np.zeros((100, 400, 3), np.uint8)
    img[40:60, 50:250] = (20, 20, 200)
    img[40:60:3, 50:250] = (10, 10, 40)         # filas oscuras
    img[:, 50:250:7] = (10, 10, 40)             # y columnas sueltas oscuras
    assert read_bar(img, ROI) > 0.97
    img[40:60, 150:250] = (30, 30, 30)          # mitad vacía
    assert abs(read_bar(img, ROI) - 0.5) < 0.03


def test_vida_baja_avisa_solo_si_sigue_baja_y_no_en_un_cambio_de_canal(monkeypatch):
    # 15/12 01:57 y 02:26: «Vida baja: 2 %» en cambios de canal (la pantalla de carga leída como barra casi vacía)
    t = [0.0]
    monkeypatch.setattr("core.scale.read_exp", lambda f: (None, 10.0, []))
    monkeypatch.setattr(v, "anotar_aviso", lambda *a, **k: None)
    vg = v.Vigia({"hp_bar": ROI}, bot=FakeBot(), clock=lambda: t[0])
    vg.procesar(barra(0.05))
    t[0] = 0.5; vg.procesar(barra(1.0))            # una lectura suelta: nada
    t[0] = 1.0; vg.procesar(barra(0.05))
    assert vg.ultimo_aviso is None or "Vida" not in vg.ultimo_aviso[1]
    vg.cambiando_canal = True
    t[0] = 5.0; vg.procesar(barra(0.05))
    assert vg.ultimo_aviso is None or "Vida" not in vg.ultimo_aviso[1]
    vg.cambiando_canal = False
    t[0] = 6.0; vg.procesar(barra(0.05))
    t[0] = 8.5; vg.procesar(barra(0.05))           # baja 2,5 s seguidos: avisa
    assert "Vida baja" in vg.ultimo_aviso[1]


def test_la_desconexion_se_avisa_una_vez_con_el_bot_frenado(monkeypatch):
    class Det:
        def process_frame(self, frame, now, cb): cb({"id": "desconexion_menu"}, 1.0, frame)
    b = FakeBot(); b.active = None
    t = [0.0]
    vg = v.Vigia({}, bot=b, detector=Det(), clock=lambda: t[0])
    monkeypatch.setattr(vg, "guardar_captura", lambda *a: None)
    monkeypatch.setattr(v, "anotar_aviso", lambda *a, **k: None)
    monkeypatch.setattr("core.scale.read_exp", lambda f: None)
    avisos = []
    monkeypatch.setattr(vg, "avisar", lambda clave, texto, **k: avisos.append(texto))
    for s in (0, 60, 120):
        t[0] = s; vg.procesar(barra(1.0))
    assert len(avisos) == 1 and "desconectó" in avisos[0]


def test_autocaza_trabada_se_reinicia_una_vez_y_despues_avisa(monkeypatch):
    class Bot:
        active, active_id, pedidos, puede = "Autocaza", "exp", 0, False
        def destrabar_autocaza(self):
            self.pedidos += self.puede
            return self.puede
    t, exp, b = [0.0], [40.0], Bot()
    monkeypatch.setattr("core.scale.read_exp", lambda f: (None, exp[0], []) if exp[0] is not None else None)
    monkeypatch.setattr(v, "anotar_aviso", lambda *a, **k: None)
    vg = v.Vigia({"alerta_sin_exp_min": 0}, bot=b, clock=lambda: t[0])
    avisos = []
    monkeypatch.setattr(vg, "avisar", lambda c, texto, **k: avisos.append(texto))

    def a_los(minutos):
        t[0] = minutos * 60 + 1
        vg.procesar(barra(1.0))
    vg.procesar(barra(1.0))
    a_los(15); a_los(20)
    assert b.pedidos == 0 and not avisos                    # sin foco no se toca, y queda para la próxima lectura
    b.puede = True
    a_los(21); a_los(30)
    assert b.pedidos == 1 and "reinicio" in avisos[-1]
    a_los(42)
    assert b.pedidos == 1 and "tampoco" in avisos[-1]
    exp[0] = 41.7
    a_los(43); a_los(64)
    assert b.pedidos == 2                                   # volvió a subir: la próxima vez se reinicia de nuevo
    exp[0], b.active_id = None, "exp"
    a_los(200)
    assert b.pedidos == 2                                   # sin leer la barra no se sabe si está trabada
