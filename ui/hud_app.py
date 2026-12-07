import base64
import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, messagebox

import cv2

from core import windows
from core.config import BASE_DIR, load_config, save_config, ensure_dirs
from core.samples import SAMPLES_DIR
from core.screen_capture import ScreenCaptureService


class HUDApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Auto M2 · Configuración")
        self.root.geometry("680x560")
        self.root.minsize(600, 400)

        ensure_dirs()
        self.config = load_config()

        self.build_ui()

    def build_ui(self):
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        main = ttk.Frame(self.root, padding=8)
        main.pack(fill="both", expand=True)

        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill="both", expand=True)

        self.tab_general = ttk.Frame(self.notebook)

        self.notebook.add(self.tab_general, text="General")

        self.build_tab_general()

        bottom = ttk.Frame(main)
        bottom.pack(fill="x", pady=(6, 0))

        self.btn_save = ttk.Button(bottom, text="Guardar configuración", command=self.save_all)
        self.btn_exit = ttk.Button(bottom, text="Salir", command=self.on_close)

        self.btn_save.pack(side="left", padx=4)
        self.btn_exit.pack(side="right", padx=4)

    def build_tab_general(self):
        f = self.tab_general

        self.build_capture_group(f)

        info = ttk.Label(
            f,
            text="Este HUD guarda la configuración en config.json. El automatizador la lee al abrirse.",
            foreground="#555555",
            wraplength=580,
            justify="left",
        )
        info.pack(fill="x", pady=10)

    def build_capture_group(self, f):
        """¿Qué mira el detector? La ventana del juego (la sigue) o un monitor fijo."""
        grp = ttk.LabelFrame(f, text="¿Qué mira el detector?", padding=8)
        grp.pack(fill="x", pady=6)
        grp.columnconfigure(1, weight=1)

        self.screen = ScreenCaptureService(self.config)
        self.var_capture_mode = tk.StringVar(value=self.config.get("capture_mode", "ventana"))
        self.var_game_window = tk.StringVar(value=self.config.get("game_window", ""))

        ttk.Radiobutton(grp, text="La ventana del juego (la sigue a cualquier monitor)",
                        variable=self.var_capture_mode, value="ventana",
                        command=self.refresh_capture_status).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(grp, text="Título contiene:").grid(row=1, column=0, sticky="w", padx=(22, 4), pady=2)
        self.cmb_window = ttk.Combobox(grp, textvariable=self.var_game_window, width=34,
                                       postcommand=self.fill_window_list)
        self.cmb_window.grid(row=1, column=1, sticky="we", pady=2)
        self.cmb_window.bind("<<ComboboxSelected>>", lambda _e: self.refresh_capture_status())
        self.cmb_window.bind("<KeyRelease>", lambda _e: self.refresh_capture_status())

        ttk.Radiobutton(grp, text="Un monitor fijo, entero",
                        variable=self.var_capture_mode, value="monitor",
                        command=self.refresh_capture_status).grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(grp, text="Monitor:").grid(row=3, column=0, sticky="w", padx=(22, 4), pady=2)
        self.monitor_labels = self.describe_monitors()
        self.var_monitor = tk.StringVar()
        self.cmb_monitor = ttk.Combobox(grp, textvariable=self.var_monitor, values=self.monitor_labels,
                                        state="readonly", width=34)
        idx = int(self.config.get("monitor_index", 1))
        self.cmb_monitor.current(min(max(idx, 1), len(self.monitor_labels)) - 1 if self.monitor_labels else 0)
        self.cmb_monitor.grid(row=3, column=1, sticky="we", pady=2)
        self.cmb_monitor.bind("<<ComboboxSelected>>", lambda _e: self.refresh_capture_status())

        buttons = ttk.Frame(grp)
        buttons.grid(row=4, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Button(buttons, text="Identificar monitores", command=self.identify_monitors).pack(side="left")
        ttk.Button(buttons, text="Probar captura", command=self.test_capture).pack(side="left", padx=6)
        ttk.Button(buttons, text="Abrir muestras", command=self.open_samples).pack(side="left")

        self.lbl_capture = ttk.Label(grp, text="", wraplength=560, justify="left")
        self.lbl_capture.grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.refresh_capture_status()

    def describe_monitors(self):
        labels = []
        for i, m in enumerate(self.screen.monitors()):
            if i == 0:
                continue
            principal = m.get("is_primary", (m["left"], m["top"]) == (0, 0))
            name = str(m.get("name", "")).split(" ")[0:3]
            labels.append(f"{i} · {m['width']}×{m['height']}" + (" · principal" if principal else "")
                          + (f" · {' '.join(name)}" if name and name[0] else ""))
        return labels

    def selected_monitor(self) -> int:
        return self.cmb_monitor.current() + 1 if self.monitor_labels else 1

    def fill_window_list(self):
        self.cmb_window["values"] = sorted({title for _, title in windows.list_windows()})

    def capture_settings(self):
        return {
            "capture_mode": self.var_capture_mode.get(),
            "game_window": self.var_game_window.get().strip(),
            "monitor_index": self.selected_monitor(),
        }

    def refresh_capture_status(self):
        cfg = self.capture_settings()
        if cfg["capture_mode"] == "monitor":
            text, color = f"Va a mirar el monitor {cfg['monitor_index']} entero.", "#555555"
        elif not cfg["game_window"]:
            text, color = "Escribí parte del título de la ventana del juego, o elegila de la lista.", "#c62828"
        else:
            hwnd = windows.find_window(cfg["game_window"])
            rect = windows.client_rect(hwnd) if hwnd else None
            if rect and windows.visible_fraction(hwnd, rect) < 0.75:
                text = (f"⚠ Encontré «{windows.window_title(hwnd)}», pero está tapada por otra ventana. "
                        "El juego usa DirectX: el detector solo ve lo que está arriba. Traelo al frente.")
                color = "#b26a00"
            elif rect:
                where = windows.monitor_of(rect, self.screen.monitors())
                text = (f"✓ Encontré «{windows.window_title(hwnd)}» ({rect['width']}×{rect['height']})"
                        + (f" en el monitor {where}." if where else "."))
                color = "#2e7d32"
            elif hwnd:
                text, color = "La ventana está minimizada: mientras tanto mira el monitor elegido abajo.", "#b26a00"
            else:
                text = (f"✗ No hay ninguna ventana abierta con «{cfg['game_window']}» en el título. "
                        "Abrí el juego, o elegí el título de la lista. Mientras, mira el monitor elegido abajo.")
                color = "#c62828"
        self.lbl_capture.configure(text=text, foreground=color)

    def open_samples(self):
        """La carpeta donde el automatizador guarda las muestras (tecla F10)."""
        os.makedirs(SAMPLES_DIR, exist_ok=True)
        os.startfile(SAMPLES_DIR)

    def identify_monitors(self):
        """Un número gigante en el centro de cada monitor, por 2,5 segundos."""
        for i, m in enumerate(self.screen.monitors()):
            if i == 0:
                continue
            w, h = 260, 220
            x, y = m["left"] + (m["width"] - w) // 2, m["top"] + (m["height"] - h) // 2
            top = tk.Toplevel(self.root)
            top.overrideredirect(True)
            top.attributes("-topmost", True)
            top.attributes("-alpha", 0.9)
            top.configure(bg="#1f4d3a")
            top.geometry(f"{w}x{h}+{x}+{y}")
            tk.Label(top, text=str(i), font=("Segoe UI", 96, "bold"), bg="#1f4d3a", fg="#ffffff").pack(expand=True)
            tk.Label(top, text=f"{m['width']}×{m['height']}", font=("Segoe UI", 11), bg="#1f4d3a",
                     fg="#cfe9dc").pack(pady=(0, 12))
            top.after(2500, top.destroy)

    def test_capture(self):
        """Muestra exactamente lo que vería el detector con esta configuración."""
        self.screen.update_config(self.capture_settings())
        try:
            frame = self.screen.capture()
        except Exception as e:
            messagebox.showerror("Captura", f"No pude capturar:\n{e}")
            return
        h, w = frame.shape[:2]
        scale = min(1.0, 720 / w, 460 / h)
        small = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA) if scale < 1 else frame
        ok, png = cv2.imencode(".png", small)
        if not ok:
            return
        win = tk.Toplevel(self.root)
        win.title("Auto M2 · Prueba de captura")
        win.attributes("-topmost", True)
        win.photo = tk.PhotoImage(data=base64.b64encode(png.tobytes()))  # que no lo junte el GC
        ttk.Label(win, text=f"Mirando: {self.screen.source}", padding=6).pack(anchor="w")
        ttk.Label(win, image=win.photo).pack(padx=6, pady=(0, 6))
        self.refresh_capture_status()

    def on_change(self):
        # por ahora no hacemos autosave, solo marcamos que algo cambió
        pass

    def save_all(self, notify=True):
        self.config.update(self.capture_settings())

        try:
            save_config(self.config)
        except OSError as e:
            messagebox.showerror("Error", f"No se pudo guardar config.json:\n{e}")
            return
        if notify:
            messagebox.showinfo("Guardado", "Configuración guardada en config.json")

    def on_close(self):
        if messagebox.askokcancel("Salir", "¿Cerrar el HUD?"):
            self.root.destroy()


def main():
    windows.enable_dpi_awareness()  # antes de crear la ventana, para coordenadas reales
    root = tk.Tk()
    HUDApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
