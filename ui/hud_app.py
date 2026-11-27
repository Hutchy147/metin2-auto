import os
import sys
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, messagebox

from core.config import BASE_DIR, ITEMS_DIR, load_config, save_config, ensure_dirs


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
        self.root.title("Metin2 HUD / Configuración")
        self.root.geometry("650x450")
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

        grp_monitor = ttk.LabelFrame(f, text="Pantalla / Monitor", padding=8)
        grp_monitor.pack(fill="x", pady=6)

        self.var_monitor_index = tk.IntVar(value=int(self.config.get("monitor_index", 1)))
        ttk.Radiobutton(
            grp_monitor, text="Monitor 1", variable=self.var_monitor_index, value=1, command=self.on_change
        ).pack(side="left", padx=4)
        ttk.Radiobutton(
            grp_monitor, text="Monitor 2", variable=self.var_monitor_index, value=2, command=self.on_change
        ).pack(side="left", padx=4)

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
        self.config["monitor_index"] = int(self.var_monitor_index.get())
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
    root = tk.Tk()
    app = HUDApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
