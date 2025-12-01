import time
import random
import threading
import keyboard
import tkinter as tk

# ============================
# ESTADOS DE LOS MODOS
# ============================

mode1_running = False
mode1_stop = False

mode2_running = False
mode2_stop = False

mode3_running = False
mode3_stop = False

allow_attacks = True
sequence_lock = threading.Lock()

shutdown = False  # bandera global para apagar todo
root = None       # referencia a la ventana HUD


# ============================
# SECUENCIA CTRL+G ... CTRL+G (MODO 1)
# ============================

def run_sequence(keys):
    """
    Ctrl+G, luego teclas en 'keys', luego Ctrl+G.
    Usado en MODO 1.
    """
    global allow_attacks, mode1_running, mode1_stop, shutdown

    with sequence_lock:
        if shutdown or not mode1_running or mode1_stop:
            return

        allow_attacks = False

        # soltar espacio
        keyboard.release('space')
        time.sleep(0.05)

        # --- CTRL+G inicial ---
        if shutdown:
            allow_attacks = True
            return

        keyboard.press('ctrl')
        keyboard.press('g')
        time.sleep(0.05)
        keyboard.release('g')
        keyboard.release('ctrl')
        time.sleep(2)

        # --- teclas intermedias ---
        for k in keys:
            if shutdown or not mode1_running or mode1_stop:
                break
            keyboard.press(k)
            time.sleep(0.05)
            keyboard.release(k)
            time.sleep(2)

        # --- CTRL+G final ---
        if not shutdown and mode1_running and not mode1_stop:
            keyboard.press('ctrl')
            keyboard.press('g')
            time.sleep(0.05)
            keyboard.release('g')
            keyboard.release('ctrl')
            time.sleep(2)

        # restaurar space
        if not shutdown and mode1_running and not mode1_stop:
            keyboard.press('space')
            time.sleep(0.05)

        allow_attacks = True


# ============================
# TIMERS DEL MODO 1 (CTRL+G + 1/2)
# ============================

def timer_sequence(intervalo, keys):
    """
    Ejecuta run_sequence(keys) cada 'intervalo' segundos
    mientras MODO 1 esté activo.
    """
    global mode1_running, mode1_stop, shutdown

    start = time.time()
    next_time = start + intervalo

    while not shutdown and mode1_running and not mode1_stop:
        if time.time() >= next_time:
            run_sequence(keys)
            next_time += intervalo

        time.sleep(0.1)


# ============================
# TIMER MODO 3 (SOLO UNA TECLA)
# ============================

def timer_simple_key_mode3(intervalo, key):
    """
    En MODO 3, presiona la tecla `key` cada `intervalo` segundos.
    (Sin Ctrl+G, solo la tecla).
    """
    global mode3_running, mode3_stop, shutdown

    start = time.time()
    next_time = start + intervalo

    while not shutdown and mode3_running and not mode3_stop:
        if time.time() >= next_time:
            with sequence_lock:
                keyboard.press(key)
                time.sleep(0.08)
                keyboard.release(key)
            next_time += intervalo

        time.sleep(0.1)


# ============================
# TECLAS 3 Y 4 SOLO MODO 1
# ============================

def mode1_active():
    return mode1_running and not mode1_stop


def key_timer_mode1(key, intervalo):
    """
    Presiona la tecla `key` cada `intervalo` segundos
    mientras MODO 1 esté activo.
    """
    global shutdown
    last_time = time.time()

    while not shutdown:
        if mode1_active():
            now = time.time()
            if now - last_time >= intervalo:
                with sequence_lock:
                    keyboard.press(key)
                    time.sleep(0.05)
                    keyboard.release(key)
                last_time = now
        else:
            last_time = time.time()

        time.sleep(0.1)


# ============================
# ESTADO MODO 3
# ============================

def mode3_active():
    return mode3_running and not mode3_stop


# ============================
# F4 CADA Xs SOLO MODO 3
# ============================

def f4_timer_mode3(intervalo=10):
    """
    Presiona F4 cada `intervalo` segundos
    únicamente mientras MODO 3 esté activo.
    """
    global shutdown
    last_time = time.time()

    while not shutdown:
        if mode3_active():
            now = time.time()
            if now - last_time >= intervalo:
                with sequence_lock:
                    keyboard.press('f4')
                    time.sleep(0.05)
                    keyboard.release('f4')
                last_time = now
        else:
            # si se apaga el modo 3, resetea el contador
            last_time = time.time()

        time.sleep(0.1)


# ============================
# F3 CADA Xs SOLO MODO 3 (NUEVO)
# ============================

def f3_timer_mode3(intervalo=180):
    """
    Presiona F3 cada `intervalo` segundos
    únicamente mientras MODO 3 esté activo.
    (Por defecto 180s = 3 minutos)
    """
    global shutdown
    last_time = time.time()

    while not shutdown:
        if mode3_active():
            now = time.time()
            if now - last_time >= intervalo:
                with sequence_lock:
                    keyboard.press('f3')
                    time.sleep(0.05)
                    keyboard.release('f3')
                last_time = now
        else:
            # si se apaga el modo 3, resetea el contador
            last_time = time.time()

        time.sleep(0.1)


# ============================
# MODO 1
# ============================

def mode1_attack_loop():
    global mode1_running, mode1_stop, allow_attacks, shutdown
    space_down = False

    try:
        while not shutdown and mode1_running and not mode1_stop:
            if allow_attacks:
                if not space_down:
                    keyboard.press('space')
                    space_down = True

                zps = random.choice([2, 3, 4])
                intervalo = 1 / zps

                keyboard.press('z')
                time.sleep(random.uniform(0.03, 0.08))
                keyboard.release('z')

                time.sleep(intervalo * random.uniform(0.7, 1.3))
            else:
                if space_down:
                    keyboard.release('space')
                    space_down = False
                time.sleep(0.05)
    finally:
        keyboard.release('space')


def start_mode1():
    global mode1_running, mode1_stop, allow_attacks, mode2_running, mode3_running, shutdown

    if shutdown:
        return
    if mode1_running:
        stop_mode1()
        return

    # apagar otros modos
    if mode2_running:
        stop_mode2()
    if mode3_running:
        stop_mode3()

    mode1_running = True
    mode1_stop = False
    allow_attacks = True

    print("[MODO 1] Activado")

    threading.Thread(target=mode1_attack_loop, daemon=True).start()
    threading.Thread(target=timer_sequence, args=(60, ['1']), daemon=True).start()
    threading.Thread(target=timer_sequence, args=(111, ['2']), daemon=True).start()
    threading.Thread(target=run_sequence, args=(['1', '2'],), daemon=True).start()


def stop_mode1():
    global mode1_running, mode1_stop, allow_attacks
    if mode1_running:
        print("[MODO 1] Desactivado")
    mode1_running = False
    mode1_stop = True
    allow_attacks = False
    keyboard.release('space')


# ============================
# MODO 2 (solo Z)
# ============================

def mode2_loop():
    global mode2_running, mode2_stop, shutdown

    try:
        while not shutdown and mode2_running and not mode2_stop:
            zps = random.choice([3, 4, 5, 6])
            intervalo = 1 / zps

            keyboard.press('z')
            time.sleep(random.uniform(0.03, 0.08))
            keyboard.release('z')

            time.sleep(intervalo * random.uniform(0.7, 1.2))
    finally:
        pass


def start_mode2():
    global mode2_running, mode2_stop, mode1_running, mode3_running, shutdown

    if shutdown:
        return
    if mode2_running:
        stop_mode2()
        return

    if mode1_running:
        stop_mode1()
    if mode3_running:
        stop_mode3()

    mode2_running = True
    mode2_stop = False

    print("[MODO 2] Activado")
    threading.Thread(target=mode2_loop, daemon=True).start()


def stop_mode2():
    global mode2_running, mode2_stop
    if mode2_running:
        print("[MODO 2] Desactivado")
    mode2_running = False
    mode2_stop = True


# ============================
# MODO 3
# ============================

def mode3_attack_loop():
    global mode3_running, mode3_stop, shutdown
    try:
        while not shutdown and mode3_running and not mode3_stop:
            zps = random.choice([2, 3, 4])
            intervalo = 1 / zps

            keyboard.press('z')
            time.sleep(random.uniform(0.03, 0.08))
            keyboard.release('z')

            time.sleep(intervalo * random.uniform(0.7, 1.3))
    finally:
        pass


def start_mode3():
    global mode3_running, mode3_stop, mode1_running, mode2_running, shutdown

    if shutdown:
        return
    if mode3_running:
        stop_mode3()
        return

    if mode1_running:
        stop_mode1()
    if mode2_running:
        stop_mode2()

    mode3_running = True
    mode3_stop = False

    print("[MODO 3] Activado")

    # Pulsar 1 y 2 al inicio (como antes, sin Ctrl+G)
    with sequence_lock:
        keyboard.press('1')
        time.sleep(0.08)
        keyboard.release('1')
        time.sleep(2)
        keyboard.press('2')
        time.sleep(0.08)
        keyboard.release('2')

    # Z como modo 1
    threading.Thread(target=mode3_attack_loop, daemon=True).start()
    # Timers 1 y 2 (60s y 111s)
    threading.Thread(target=timer_simple_key_mode3, args=(60, '1'), daemon=True).start()
    threading.Thread(target=timer_simple_key_mode3, args=(111, '2'), daemon=True).start()


def stop_mode3():
    global mode3_running, mode3_stop
    if mode3_running:
        print("[MODO 3] Desactivado")
    mode3_running = False
    mode3_stop = True


# ============================
# STOP GLOBAL
# ============================

def stop_all():
    global shutdown, root
    shutdown = True
    stop_mode1()
    stop_mode2()
    stop_mode3()
    print("[GLOBAL] Detenido")
    keyboard.release('space')
    if root is not None:
        root.quit()


# ============================
# HUD (TKINTER)
# ============================

def on_close():
    # cerrar ventana = stop total
    stop_all()

def create_hud():
    """
    HUD pequeño, rectangular, minimalista con 4 botones:
    M (modo1), Z (modo2), A (modo3), S (stop)
    """
    global root
    root = tk.Tk()
    root.title("Auto Zizorg")
    root.attributes("-topmost", True)
    root.resizable(False, False)

    # Ventana pequeña horizontal
    root.geometry("230x50+20+20")

    # Fondo claro
    root.configure(bg="#f2f2f2")

    frame = tk.Frame(root, bg="#f2f2f2")
    frame.pack(padx=6, pady=8)

    # Estilo de botones
    btn_style = {
        "width": 3,
        "height": 1,
        "font": ("Segoe UI", 12, "bold"),
        "relief": "groove",
        "bd": 1,
        "bg": "#ffffff",
        "activebackground": "#e0e0e0",
    }

    btn_m = tk.Button(frame, text="M", command=start_mode1, **btn_style)
    btn_z = tk.Button(frame, text="Z", command=start_mode2, **btn_style)
    btn_a = tk.Button(frame, text="A", command=start_mode3, **btn_style)
    btn_s = tk.Button(frame, text="S", command=stop_all, **btn_style)

    btn_m.grid(row=0, column=0, padx=4)
    btn_z.grid(row=0, column=1, padx=4)
    btn_a.grid(row=0, column=2, padx=4)
    btn_s.grid(row=0, column=3, padx=6)

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


# ============================
# HOTKEYS Y ARRANQUE
# ============================

keyboard.add_hotkey('7', start_mode1)   # Modo 1
keyboard.add_hotkey('8', start_mode3)   # Modo 3
keyboard.add_hotkey('9', start_mode2)   # Modo 2
keyboard.add_hotkey('0', stop_all)      # Stop total

# Timers para 3 y 4 solo en modo 1
threading.Thread(target=key_timer_mode1, args=('3', 4), daemon=True).start()
threading.Thread(target=key_timer_mode1, args=('4', 15), daemon=True).start()

# Timer F4 solo modo 3 (10s)
threading.Thread(target=f4_timer_mode3, args=(10,), daemon=True).start()

# Timer F3 solo modo 3 (180s = 3 minutos)
threading.Thread(target=f3_timer_mode3, args=(180,), daemon=True).start()

print("Auto Zizorg listo.")
print("  HUD: botones M (modo1), Z (modo2), A (modo3), S (stop)")
print("  7 → MODO 1 (space+Z + Ctrl+G + 1/2 + 3/4)")
print("  9 → MODO 2 (solo Z)")
print("  8 → MODO 3 (Z + 1/2 como antes + F4 cada 10s + F3 cada 3 minutos)")
print("  0 → Stop total")

create_hud()

keyboard.clear_all_hotkeys()
