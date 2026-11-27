import base64
import os
import sys
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, messagebox

import cv2

from core import windows
from core.config import BASE_DIR, ITEMS_DIR, load_config, save_config, ensure_dirs
from core.samples import SAMPLES_DIR
from core.screen_capture import ScreenCaptureService


class ItemRow:
    def __init__(self, parent, item_data, on_change):
        """
        item_data: dict con keys id, name, template, tracked
        on_change: callback cuando algo cambia
        """
        self.parent = parent
        self.item_data = item_data
        self.on_change = on_change
        self.photo = None

        self.var_tracked = tk.BooleanVar(value=bool(item_data.get("tracked", True)))
        self.var_name = tk.StringVar(value=item_data.get("name", item_data.get("id", "item")))
        self.build_widgets()

    def build_widgets(self):
        frame = ttk.Frame(self.parent)
        self.frame = frame

        # icono
        icon_path = self.item_data.get("template")
        lbl_icon = ttk.Label(frame, text="[icon]")
        if icon_path:
            full_path = os.path.join(ITEMS_DIR, icon_path) if not os.path.isabs(icon_path) else icon_path
            if os.path.exists(full_path):
                try:
                    self.photo = tk.PhotoImage(file=full_path)
                    if self.photo.width() > 32 or self.photo.height() > 32:
                        factor = max(self.photo.width() // 32, self.photo.height() // 32)
                        if factor > 1:
                            self.photo = self.photo.subsample(factor, factor)
                    lbl_icon.configure(image=self.photo, text="")
                except Exception:
                    pass
        lbl_icon.grid(row=0, column=0, padx=4, pady=2)

        # checkbox de trackeo
        chk = ttk.Checkbutton(frame, variable=self.var_tracked)
        chk.grid(row=0, column=1, padx=4)

        # nombre editable
        entry = ttk.Entry(frame, textvariable=self.var_name, width=25)
        entry.grid(row=0, column=2, padx=4)

        # nombre de archivo del template
        tpl_label = ttk.Label(frame, text=self.item_data.get("template", ""), foreground="#555555")
        tpl_label.grid(row=0, column=3, padx=4, sticky="w")

        # botón eliminar
        btn_del = ttk.Button(frame, text="Eliminar", command=self.delete)
        btn_del.grid(row=0, column=4, padx=4)

        self.var_tracked.trace_add("write", lambda *args: self.on_change())
        self.var_name.trace_add("write", lambda *args: self.on_change())

    def grid(self, **kwargs):
        self.frame.grid(**kwargs)

    def get_data(self):
        d = dict(self.item_data)
        d["tracked"] = self.var_tracked.get()
        d["name"] = self.var_name.get().strip() or d.get("id", "")
        return d

    def delete(self):
        if messagebox.askyesno("Eliminar ítem", f"¿Eliminar '{self.var_name.get()}' de la lista?"):
            self.frame.destroy()
            self.item_data["__deleted__"] = True
            self.on_change()


class HUDApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Auto M2 · Configuración")
        self.root.geometry("680x560")
        self.root.minsize(600, 400)

        ensure_dirs()
        self.config = load_config()
        self.detector_process = None
        self.items_rows = []

        self.build_ui()
        self.refresh_items_list()

    def build_ui(self):
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        main = ttk.Frame(self.root, padding=8)
        main.pack(fill="both", expand=True)

        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill="both", expand=True)

        self.tab_general = ttk.Frame(self.notebook)
        self.tab_items = ttk.Frame(self.notebook)

        self.notebook.add(self.tab_general, text="General")
        self.notebook.add(self.tab_items, text="Ítems")

        self.build_tab_general()
        self.build_tab_items()

        bottom = ttk.Frame(main)
        bottom.pack(fill="x", pady=(6, 0))

        self.btn_start = ttk.Button(bottom, text="Iniciar bot", command=self.start_bot)
        self.btn_stop = ttk.Button(bottom, text="Detener bot", command=self.stop_bot, state="disabled")
        self.btn_save = ttk.Button(bottom, text="Guardar configuración", command=self.save_all)
        self.btn_exit = ttk.Button(bottom, text="Salir", command=self.on_close)

        self.btn_start.pack(side="left", padx=4)
        self.btn_stop.pack(side="left", padx=4)
        self.btn_save.pack(side="left", padx=4)
        self.btn_exit.pack(side="right", padx=4)

    def build_tab_general(self):
        f = self.tab_general

        self.build_capture_group(f)

        grp_tele = ttk.LabelFrame(f, text="Telegram", padding=8)
        grp_tele.pack(fill="x", pady=6)

        self.var_telegram_enabled = tk.BooleanVar(value=bool(self.config.get("telegram_enabled", True)))
        ttk.Checkbutton(
            grp_tele,
            text="Enviar notificaciones por Telegram",
            variable=self.var_telegram_enabled,
            command=self.on_change,
        ).pack(anchor="w")

        grp_intervals = ttk.LabelFrame(f, text="Rendimiento", padding=8)
        grp_intervals.pack(fill="x", pady=6)

        frm1 = ttk.Frame(grp_intervals)
        frm1.pack(fill="x", pady=2)
        ttk.Label(frm1, text="Intervalo de chequeo (segundos):").pack(side="left")
        self.var_check_interval = tk.DoubleVar(value=float(self.config.get("check_interval_seconds", 2)))
        ttk.Spinbox(
            frm1,
            from_=0.5,
            to=30,
            increment=0.5,
            width=6,
            textvariable=self.var_check_interval,
            command=self.on_change,
        ).pack(side="left", padx=4)

        frm2 = ttk.Frame(grp_intervals)
        frm2.pack(fill="x", pady=2)
        ttk.Label(frm2, text="Heartbeat (segundos):").pack(side="left")
        self.var_heartbeat = tk.IntVar(value=int(self.config.get("heartbeat_seconds", 60)))
        ttk.Spinbox(
            frm2,
            from_=10,
            to=600,
            increment=10,
            width=6,
            textvariable=self.var_heartbeat,
            command=self.on_change,
        ).pack(side="left", padx=4)

        token_ok = bool(self.config.get("telegram_bot_token"))
        chat_ok = bool(self.config.get("telegram_chat_id"))
        estado = "✓ token y chat configurados en .env" if token_ok and chat_ok else (
            "✗ falta " + " y ".join(n for n, ok in (("TELEGRAM_BOT_TOKEN", token_ok), ("TELEGRAM_CHAT_ID", chat_ok)) if not ok)
            + " en .env. Corré: python -m tools.telegram_check"
        )
        ttk.Label(grp_tele, text=estado, foreground="#2e7d32" if token_ok and chat_ok else "#c62828").pack(anchor="w")

        info = ttk.Label(
            f,
            text=(
                "Este HUD guarda la configuración en config.json y lanza el monitor "
                "(python -m app.detector_app). Los secretos de Telegram van en .env."
            ),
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

    def build_tab_items(self):
        f = self.tab_items

        top = ttk.Frame(f)
        top.pack(fill="x", pady=4)
        ttk.Label(top, text="Ítems a trackear en el inventario").pack(side="left")
        ttk.Button(top, text="Agregar ítem...", command=self.add_item).pack(side="right", padx=4)

        container = ttk.Frame(f)
        container.pack(fill="both", expand=True, pady=(4, 0))

        canvas = tk.Canvas(container, borderwidth=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        self.items_frame = ttk.Frame(canvas)

        self.items_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )

        canvas.create_window((0, 0), window=self.items_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.items_canvas = canvas

    def refresh_items_list(self):
        for row in getattr(self, "items_rows", []):
            row.frame.destroy()
        self.items_rows = []

        items = self.config.get("items", [])
        for idx, item in enumerate(items):
            if item.get("__deleted__"):
                continue
            row = ItemRow(self.items_frame, item, on_change=self.on_change)
            row.grid(row=idx, column=0, sticky="w", pady=2)
            self.items_rows.append(row)

    def add_item(self):
        img_path = filedialog.askopenfilename(
            title="Seleccionar sprite del ítem",
            filetypes=[
                ("Imágenes", "*.png;*.gif;*.jpg;*.jpeg;*.bmp"),
                ("Todos los archivos", "*.*"),
            ],
        )
        if not img_path:
            return

        name = simpledialog.askstring("Nombre del ítem", "Nombre para mostrar:", parent=self.root)
        if not name:
            return

        base_id = "".join(c.lower() if c.isalnum() else "_" for c in name).strip("_") or "item"

        ext = os.path.splitext(img_path)[1].lower() or ".png"
        filename = f"{base_id}{ext}"
        dest_path = os.path.join(ITEMS_DIR, filename)
        counter = 1
        while os.path.exists(dest_path):
            filename = f"{base_id}_{counter}{ext}"
            dest_path = os.path.join(ITEMS_DIR, filename)
            counter += 1

        try:
            with open(img_path, "rb") as src, open(dest_path, "wb") as dst:
                dst.write(src.read())
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo copiar la imagen:\n{e}")
            return

        item = {
            "id": base_id,
            "name": name,
            "template": filename,
            "tracked": True,
        }
        self.config.setdefault("items", []).append(item)
        self.refresh_items_list()
        self.on_change()

    def start_bot(self):
        if self.detector_process is not None and self.detector_process.poll() is None:
            messagebox.showinfo("Bot ya iniciado", "El bot ya está en ejecución.")
            return

        self.save_all(notify=False)

        try:
            # Con -m desde la raíz, para que `core` y `app` se importen bien.
            self.detector_process = subprocess.Popen([sys.executable, "-m", "app.detector_app"], cwd=BASE_DIR)
            self.btn_start.config(state="disabled")
            self.btn_stop.config(state="normal")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo iniciar el bot:\n{e}")

    def stop_bot(self):
        if self.detector_process is None or self.detector_process.poll() is not None:
            self.btn_start.config(state="normal")
            self.btn_stop.config(state="disabled")
            return

        try:
            self.detector_process.terminate()
            self.detector_process.wait(timeout=5)
        except Exception:
            self.detector_process.kill()

        self.detector_process = None
        self.btn_start.config(state="normal")
        self.btn_stop.config(state="disabled")

    def on_change(self):
        # por ahora no hacemos autosave, solo marcamos que algo cambió
        pass

    def save_all(self, notify=True):
        self.config.update(self.capture_settings())
        self.config["telegram_enabled"] = bool(self.var_telegram_enabled.get())
        self.config["check_interval_seconds"] = float(self.var_check_interval.get())
        self.config["heartbeat_seconds"] = int(self.var_heartbeat.get())

        items = []
        for row in self.items_rows:
            d = row.get_data()
            if not d.get("__deleted__"):
                items.append(d)
        self.config["items"] = items

        try:
            save_config(self.config)
        except OSError as e:
            messagebox.showerror("Error", f"No se pudo guardar config.json:\n{e}")
            return
        if notify:
            messagebox.showinfo("Guardado", "Configuración guardada en config.json")

    def on_close(self):
        if messagebox.askokcancel(
            "Salir",
            "¿Cerrar el HUD? (El bot se detendrá si está en ejecución)",
        ):
            self.stop_bot()
            self.root.destroy()


def main():
    windows.enable_dpi_awareness()  # antes de crear la ventana, para coordenadas reales
    root = tk.Tk()
    HUDApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
