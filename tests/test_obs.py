from types import SimpleNamespace as N

from core.obs import Grabadora


class _ObsFalso:
    def __init__(self, grabando=False):
        self.dir, self.escena, self.activo, self.llamadas = "C:/otro/proyecto", "Aion", grabando, []

    def get_record_status(self):
        return N(output_active=self.activo)

    def get_record_directory(self):
        return N(record_directory=self.dir)

    def set_record_directory(self, d):
        self.dir = d

    def get_current_program_scene(self):
        return N(current_program_scene_name=self.escena)

    def set_current_program_scene(self, e):
        self.escena = e

    def start_record(self):
        self.activo = True
        self.llamadas.append("start")

    def stop_record(self):
        self.activo = False
        self.llamadas.append("stop")
        return N(output_path=self.dir + "/video.mkv")


def test_graba_en_la_carpeta_del_bot_y_al_parar_devuelve_la_de_antes(tmp_path):
    obs = _ObsFalso()
    g = Grabadora(str(tmp_path), "Metin2", avisar=lambda s: None, cliente=obs)
    assert g.empezar() and obs.activo and obs.dir == str(tmp_path) and obs.escena == "Metin2"
    assert g.parar() == str(tmp_path) + "/video.mkv"
    assert not obs.activo and obs.dir == "C:/otro/proyecto" and obs.escena == "Aion"   # OBS se usa para otros proyectos


def test_si_ya_estaba_grabando_no_la_corta_al_parar(tmp_path):
    obs = _ObsFalso(grabando=True)
    g = Grabadora(str(tmp_path), avisar=lambda s: None, cliente=obs)
    assert g.empezar() and g.parar() is None and obs.activo and obs.llamadas == []


def test_sin_obs_el_bot_sigue():
    class _Roto:
        def get_record_status(self):
            raise ConnectionRefusedError

    avisos = []
    g = Grabadora(avisar=avisos.append, cliente=_Roto())
    assert g.empezar() is False and "sin grabar" in avisos[-1] and g.parar() is None


def test_espera_que_obs_cierre_el_archivo_antes_de_devolver_la_carpeta(tmp_path):
    """OBS da error 500 si se cambia la carpeta mientras todavía cierra el video (3060, 11/12)."""
    class _Lento(_ObsFalso):
        def stop_record(self):
            self.cerrando = 3                          # sigue «activo» un par de consultas más
            return N(output_path="v.mp4")

        def get_record_status(self):
            if getattr(self, "cerrando", 0):
                self.cerrando -= 1
                return N(output_active=True)
            return N(output_active=self.activo and not hasattr(self, "cerrando"))

        def set_record_directory(self, d):
            if getattr(self, "cerrando", 0):
                raise RuntimeError("500")
            self.dir = d

    obs = _Lento()
    g = Grabadora(str(tmp_path), avisar=lambda s: None, cliente=obs)
    g.empezar()
    g.parar()
    assert obs.dir == "C:/otro/proyecto"


def test_guarda_al_lado_del_video_donde_estaba_cada_cliente(tmp_path):
    import json
    obs = _ObsFalso()
    obs.stop_record = lambda: N(output_path=str(tmp_path / "v.mp4"))
    g = Grabadora(str(tmp_path), avisar=lambda s: None, cliente=obs,
                  ventanas=lambda: [{"perfil": "a", "left": 2, "top": 31, "width": 800, "height": 600}])
    g.empezar()
    ruta = g.parar()
    datos = json.loads((tmp_path / "v.mp4.ventanas.json").read_text(encoding="utf-8"))
    assert ruta.endswith("v.mp4") and datos["clientes"][0]["left"] == 2
