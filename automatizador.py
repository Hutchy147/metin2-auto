import time
import random
import threading
import keyboard

# ============================
# ESTADOS DE LOS MODOS
# ============================

mode1_running = False
mode1_stop = False

mode2_running = False
mode2_stop = False

allow_attacks = True
sequence_lock = threading.Lock()



# ============================
# SECUENCIA CTRL+G ... CTRL+G
# ============================

def run_sequence(keys):
    """
    Hace Ctrl+G, luego cada tecla en la lista keys (ej: ['1'], ['2'], ['1','2']),
    y luego Ctrl+G nuevamente.
    Se usa en MODO 1.
    """
    global allow_attacks, mode1_running, mode1_stop

    with sequence_lock:
        if not mode1_running or mode1_stop:
            return

        allow_attacks = False

        # Soltar espacio
        keyboard.release('space')
        time.sleep(0.05)

        # --- CTRL+G inicial ---
        keyboard.press('ctrl'); keyboard.press('g')
        time.sleep(0.05)
        keyboard.release('g'); keyboard.release('ctrl')
        time.sleep(2)

        # --- teclas intermedias ---
        for k in keys:
            if not mode1_running or mode1_stop:
                break
            keyboard.press(k)
            time.sleep(0.05)
            keyboard.release(k)
            time.sleep(2)

        # --- CTRL+G final ---
        if mode1_running and not mode1_stop:
            keyboard.press('ctrl'); keyboard.press('g')
            time.sleep(0.05)
            keyboard.release('g'); keyboard.release('ctrl')
            time.sleep(2)

        # Volver a presionar espacio
        if mode1_running and not mode1_stop:
            keyboard.press('space')
            time.sleep(0.05)

        allow_attacks = True



# ============================
# TIMERS DEL MODO 1
# ============================

def timer_sequence(intervalo, keys):
    """
    Timer que ejecuta run_sequence(keys) cada X segundos.
    Mantiene su propio ritmo.
    """
    global mode1_running, mode1_stop

    start = time.time()
    next_time = start + intervalo

    while mode1_running and not mode1_stop:
        if time.time() >= next_time:
            if not mode1_running or mode1_stop:
                break

            run_sequence(keys)
            next_time += intervalo

        time.sleep(0.1)



# ============================
# TIMERS GLOBALES PARA TECLAS 3 y 4
# ============================

def key_timer(key, intervalo):
    """
    Presiona la tecla `key` cada `intervalo` segundos
    siempre que haya algún modo activo (modo1 o modo2).
    Respeta el sequence_lock para no interferir con run_sequence.
    """
    global mode1_running, mode1_stop, mode2_running, mode2_stop

    last_time = time.time()

    while True:
        # ¿Algún modo activo?
        activo = ((mode1_running and not mode1_stop) or
                  (mode2_running and not mode2_stop))

        if activo:
            now = time.time()
            if now - last_time >= intervalo:
                with sequence_lock:
                    keyboard.press(key)
                    time.sleep(0.05)
                    keyboard.release(key)
                last_time = now
        else:
            # Sin modos activos, reseteamos el "cronómetro"
            last_time = time.time()

        time.sleep(0.1)



# ============================
# MODO 1 (ESPACIO + Z + TIMERS)
# ============================

def mode1_attack_loop():
    global mode1_running, mode1_stop, allow_attacks

    space_down = False

    try:
        while mode1_running and not mode1_stop:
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
    global mode1_running, mode1_stop, allow_attacks, mode2_running

    # Si ya está activo → apagar
    if mode1_running:
        stop_mode1()
        return

    # Apagar MODO 2 si está activo
    if mode2_running:
        stop_mode2()

    # Activar MODO 1
    mode1_running = True
    mode1_stop = False
    allow_attacks = True

    threading.Thread(target=mode1_attack_loop, daemon=True).start()

    # Timer 60s → Ctrl+G, 1, Ctrl+G
    threading.Thread(
        target=timer_sequence,
        args=(60, ['1']),
        daemon=True
    ).start()

    # Timer 111s → Ctrl+G, 2, Ctrl+G
    threading.Thread(
        target=timer_sequence,
        args=(111, ['2']),
        daemon=True
    ).start()

    # Secuencia inicial: Ctrl+G, 1, 2, Ctrl+G
    threading.Thread(
        target=run_sequence,
        args=(['1', '2'],),
        daemon=True
    ).start()



def stop_mode1():
    global mode1_running, mode1_stop, allow_attacks
    mode1_stop = True
    mode1_running = False
    allow_attacks = False
    keyboard.release('space')



# ============================
# MODO 2 (SOLO Z)
# ============================

def mode2_loop():
    global mode2_running, mode2_stop

    try:
        while mode2_running and not mode2_stop:
            zps = random.choice([3, 4, 5, 6])
            intervalo = 1 / zps

            keyboard.press('z')
            time.sleep(random.uniform(0.03, 0.08))
            keyboard.release('z')

            time.sleep(intervalo * random.uniform(0.7, 1.2))

    finally:
        pass



def start_mode2():
    global mode2_running, mode2_stop, mode1_running

    if mode2_running:
        stop_mode2()
        return

    # Si modo1 está activo → apagarlo
    if mode1_running:
        stop_mode1()

    # Activar modo2
    mode2_running = True
    mode2_stop = False

    threading.Thread(target=mode2_loop, daemon=True).start()



def stop_mode2():
    global mode2_running, mode2_stop
    mode2_stop = True
    mode2_running = False



# ============================
# STOP GLOBAL
# ============================

def stop_all():
    stop_mode1()
    stop_mode2()
    keyboard.release('space')



# ============================
# HOTKEYS
# ============================

keyboard.add_hotkey('7', start_mode1)   # MODO 1
keyboard.add_hotkey('9', start_mode2)   # MODO 2
keyboard.add_hotkey('esc', stop_all)    # STOP TOTAL

# Timers globales para 3 y 4 (activos en ambos modos)
threading.Thread(target=key_timer, args=('3', 7), daemon=True).start()
threading.Thread(target=key_timer, args=('4', 15), daemon=True).start()

print("Listo.")
print("  7 → MODO 1 (space+z + timers + secuencia)")
print("  9 → MODO 2 (solo Z)")
print(" ESC → Stop total")

keyboard.wait()
