"""Panel para las dos cuentas a la vez: botones en vez de escribir comandos en la consola de auto_m2.dual.

    python -m ui.panel_dual        (o «Panel dos cuentas.bat», que lo abre como administrador)

Usa el mismo motor que auto_m2.dual: una instancia del bot por ventana (A = la de la izquierda, líder;
B = la de la derecha, seguidora), órdenes por control/<perfil>/orden.json y OBS grabando mientras minan.
"""
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from auto_m2 import dual
from core import windows
from core.config import BASE_DIR

COLORES = {"A": "#1f6feb", "B": "#a371f7", "·": "#57606a"}


class PanelDual:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Metin2 · dos cuentas")
        root.geometry("760x520")
        root.minsize(620, 360)
        self.cola: "queue.Queue[tuple[str, str]]" = queue.Queue()
        self.procesos: dict = {}
        self.job = None
        self.obs = None
        self.estado = {p.upper(): tk.StringVar(value="apagada") for p, _n in dual.INSTANCIAS}
        self.ventanas = tk.StringVar()
        self.ia = tk.StringVar(value="IA de la 3060: revisando…")
        self._armar()
        self._buscar_ventanas()
        root.protocol("WM_DELETE_WINDOW", self.cerrar)
        root.after(150, self._vaciar_cola)
        self._en_hilo(self._revisar_ia)

    def _revisar_ia(self) -> None:
        """Qué partes de la IA de la 3060 están prendidas (cada 30 s). Sin IA el bot anda igual, con lo de siempre."""
        from core import detector, juez
        while True:
            det = detector.estado()
            partes = [f"detector ✓ ({det.get('modelo')}, placa {det.get('dispositivo')})" if det else
                      "detector ✗ (abrí «Iniciar IA.bat»)",
                      f"juez ✓ ({juez.MODELO})" if juez.disponible() else f"juez ✗ (Ollama con {juez.MODELO})"]
            self.ia.set("IA de la 3060: " + " · ".join(partes))
            time.sleep(30)

    # -- interfaz -----------------------------------------------------------------------
    def _armar(self) -> None:
        arriba = ttk.Frame(self.root, padding=8)
        arriba.pack(fill="x")
        ttk.Label(arriba, textvariable=self.ventanas).pack(side="left")
        ttk.Button(arriba, text="Buscar ventanas", command=self._buscar_ventanas).pack(side="right")
        ttk.Label(self.root, textvariable=self.ia, padding=(8, 0)).pack(fill="x")

        cuentas = ttk.Frame(self.root, padding=(8, 0))
        cuentas.pack(fill="x")
        for i, (perfil, papel) in enumerate((("A", "líder · ventana izquierda"), ("B", "seguidora · ventana derecha"))):
            caja = ttk.LabelFrame(cuentas, text=f"{perfil} — {papel}", padding=6)
            caja.grid(row=0, column=i, sticky="ew", padx=4)
            cuentas.columnconfigure(i, weight=1)
            ttk.Label(caja, textvariable=self.estado[perfil], wraplength=330).pack(anchor="w")

        botones = ttk.Frame(self.root, padding=8)
        botones.pack(fill="x")
        self.b_abrir = ttk.Button(botones, text="1. Abrir el bot en las dos", command=self.abrir)
        self.b_minar = ttk.Button(botones, text="2. Minar", command=lambda: self._en_hilo(self.minar))
        self.b_apagar = ttk.Button(botones, text="Apagar (quedan abiertos)", command=lambda: self._en_hilo(self.apagar))
        self.b_estado = ttk.Button(botones, text="Estado", command=lambda: self._en_hilo(self.pedir_estado))
        self.b_cerrar = ttk.Button(botones, text="Cerrar el bot", command=lambda: self._en_hilo(self.cerrar_bot))
        for b in (self.b_abrir, self.b_minar, self.b_apagar, self.b_estado, self.b_cerrar):
            b.pack(side="left", padx=3)
        self._habilitar(False)

        self.log = tk.Text(self.root, height=18, wrap="word", state="disabled", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        for etiqueta, color in COLORES.items():
            self.log.tag_configure(etiqueta, foreground=color)

    def _habilitar(self, corriendo: bool) -> None:
        self.b_abrir.configure(state="disabled" if corriendo else "normal")
        for b in (self.b_minar, self.b_apagar, self.b_estado, self.b_cerrar):
            b.configure(state="normal" if corriendo else "disabled")

    def _decir(self, texto: str, quien: str = "·") -> None:
        self.cola.put((quien, texto))

    def _vaciar_cola(self) -> None:
        while not self.cola.empty():
            quien, texto = self.cola.get()
            self.log.configure(state="normal")
            self.log.insert("end", time.strftime("%H:%M:%S ") + texto + "\n", quien)
            self.log.see("end")
            self.log.configure(state="disabled")
            if quien in self.estado and not texto.startswith("("):
                self.estado[quien].set(texto[-160:])
        self.root.after(150, self._vaciar_cola)

    def _en_hilo(self, fn) -> None:
        threading.Thread(target=fn, daemon=True).start()

    def _buscar_ventanas(self) -> None:
        n = sum(1 for _h, t in windows.list_windows() if t.strip().lower() == "metin2")
        falta = len(dual.INSTANCIAS) - n
        self.ventanas.set(f"Ventanas METIN2: {n}" + (f" — abrí {falta} cliente(s) más" if falta > 0 else " — listas"))
        return n

    # -- acciones -----------------------------------------------------------------------
    def abrir(self) -> None:
        if self._buscar_ventanas() < len(dual.INSTANCIAS):
            self._decir("Faltan clientes abiertos: A tiene que ser la ventana de la izquierda y B la de la derecha.")
            return
        self.job = dual._job_que_mata_a_los_hijos()
        for perfil, n in dual.INSTANCIAS:
            env = dict(os.environ, M2_PERFIL=perfil, M2_VENTANA_N=str(n), M2_SIN_HUD="1", PYTHONIOENCODING="utf-8",
                       PYTHONUNBUFFERED="1")
            p = subprocess.Popen([sys.executable, "-m", "auto_m2.automatizador"], cwd=BASE_DIR, env=env,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                 encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            dual._meter(self.job, p)
            self.procesos[perfil] = p
            threading.Thread(target=self._leer, args=(perfil, p), daemon=True).start()
            self.estado[perfil.upper()].set("abierta, esperando órdenes")
        self.obs = dual._grabadora()
        self._habilitar(True)
        self._decir("Bot abierto en las dos. «Minar» arranca B (espera en «Elegir Servidor») y después A (busca la veta).")

    def _leer(self, perfil: str, proc) -> None:
        for linea in proc.stdout:
            self._decir(linea.rstrip(), perfil.upper())
        self._decir("(terminó)", perfil.upper())
        self.estado[perfil.upper()].set("cerrada")

    def minar(self) -> None:
        if self.obs and not self.obs.grabando:
            self.obs.empezar()
        for perfil in ("b", "a"):                      # B primero: se estaciona mientras A empieza a buscar
            self._decir(dual._orden(perfil, "prender", "minar"), perfil.upper())
            time.sleep(4)

    def apagar(self) -> None:
        for perfil, _n in dual.INSTANCIAS:
            self._decir(dual._orden(perfil, "apagar"), perfil.upper())
        if self.obs:
            self.obs.parar()

    def pedir_estado(self) -> None:
        for perfil, _n in dual.INSTANCIAS:
            self._decir(dual._orden(perfil, "estado"), perfil.upper())

    def cerrar_bot(self) -> None:
        for perfil, p in self.procesos.items():
            if p.poll() is None:
                dual._orden(perfil, "apagar", espera=5)
                p.terminate()
        self.procesos.clear()
        if self.obs:
            self.obs.parar()
        self._decir("Cerré las dos instancias del bot (los clientes del juego siguen abiertos).")
        self.root.after(0, lambda: self._habilitar(False))

    def cerrar(self) -> None:
        if self.procesos:
            self.cerrar_bot()
        self.root.destroy()


def main() -> None:
    if os.name == "nt" and not windows.is_elevated() and windows.relaunch_as_admin("ui.panel_dual", BASE_DIR):
        return
    root = tk.Tk()
    PanelDual(root)
    root.mainloop()


if __name__ == "__main__":
    main()
