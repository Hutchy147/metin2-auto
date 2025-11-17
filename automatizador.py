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

mode3_running = False
mode3_stop = False

allow_attacks = True
sequence_lock = threading.Lock()

shutdown = False  # bandera global para apagar todo


# ============================
# SECUENCIA CTRL+G ... CTRL+G (MODO 1)
# ============================

def run_sequence(keys):
    """
    Hace Ctrl+G, luego cada tecla en la lista keys (ej: ['1'], ['2'], ['1','2']),
    y luego Ctrl+G nuevamente.
    Se usa en MODO 1.
    """
    global allow_attacks, mode1_running, mode1_stop, shutdown

    with sequence_lock:
        if shutdown or not mode1_running or mode1_stop:
            return

        allow_attacks = False

        # Soltar espacio
        keyboard.release('space')
        time.sleep(0.05)

        # --- CTRL+G inicial ---
        if shutdown or not mode1_running or mode1_stop:
            allow_attacks = True
            return
        keyboard.press('ctrl'); keyboard.press('g')
        time.sleep(0.05)
        keyboard.release('g'); keyboard.release('ctrl')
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
            keyboard.press('ctrl'); keyboard.press('g')
            time.sleep(0.05)
            keyboard.release('g'); keyboard.release('ctrl')
            time.sleep(2)

        # Volver a presionar espacio
        if not shutdown and mode1_running and not mode1_stop:
            keyboard.press('space')
            time.sleep(0.05)

        allow_attacks = True


# ============================
# TIMERS DEL MODO 1 (CTRL+G + 1/2)
# ============================

def timer_sequence(intervalo, keys):
    """
    Timer que ejecuta run_sequence(keys) cada X segundos.
    Mantiene su propio ritmo mientras MODO 1 esté activo.
    """
    global mode1_running, mode1_stop, shutdown

    start = time.time()
    next_time = start + intervalo

    while not shutdown and mode1_running and not mode1_stop:
        if time.time() >= next_time:
            if shutdown or not mode1_running or mode1_stop:
                break

            run_sequence(keys)
            next_time += intervalo

        time.sleep(0.1)


# ============================
# TIMERS SIMPLES PARA MODO 3 (SOLO 1 y 2)
# ============================

def timer_simple_key_mode3(intervalo, key):
    """
    En MODO 3, presiona la tecla `key` cada `intervalo` segundos
    (sin Ctrl+G, solo la tecla).
    """
    global mode3_running, mode3_stop, shutdown

    start = time.time()
    next_time = start + intervalo

    while not shutdown and mode3_running and not mode3_stop:
        now = time.time()
        if now >= next_time:
            if shutdown or not mode3_running or mode3_stop:
                break

            with sequence_lock:
                keyboard.press(key)
                time.sleep(0.08)
                keyboard.release(key)

            next_time += intervalo

        time.sleep(0.1)


# ============================
# TIMERS GLOBALES PARA 3 y 4 (SOLO MODO 1)
# ============================

def any_mode_active():
    # SOLO MODO 1 activa las teclas 3 y 4
    return (mode1_running and not mode1_stop)


def key_timer(key, intervalo):
    """
    Presiona la tecla `key` cada `intervalo` segundos
    siempre que MODO 1 esté activo.
    """
    global shutdown

    last_time = time.time()

    while not shutdown:
        if any_mode_active():
            now = time.time()
            if now - last_time >= intervalo:
                with sequence_lock:
                    keyboard.press(key)
                    time.sleep(0.05)
                    keyboard.release(key)
                last_time = now
        else:
            # Sin modo 1 activo, reseteamos el "cronómetro"
            last_time = time.time()

        time.sleep(0.1)


# ============================
# MODO 1 (ESPACIO + Z + CTRL+G + 1/2)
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

    # Si ya está activo → apagar
    if mode1_running:
        stop_mode1()
        return

    # Apagar otros modos si están activos
    if mode2_running:
        stop_mode2()
    if mode3_running:
        stop_mode3()

    # Activar MODO 1
    mode1_running = True
    mode1_stop = False
    allow_attacks = True

    print("[MODO 1] Activado")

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
    if mode1_running or not mode1_stop:
        print("[MODO 1] Desactivado")
    mode1_stop = True
    mode1_running = False
    allow_attacks = False
    keyboard.release('space')


# ============================
# MODO 2 (SOLO Z)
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

    # Apagar otros modos si están activos
    if mode1_running:
        stop_mode1()
    if mode3_running:
        stop_mode3()

    # Activar modo2
    mode2_running = True
    mode2_stop = False

    print("[MODO 2] Activado")

    threading.Thread(target=mode2_loop, daemon=True).start()


def stop_mode2():
    global mode2_running, mode2_stop
    if mode2_running or not mode2_stop:
        print("[MODO 2] Desactivado")
    mode2_stop = True
    mode2_running = False


# ============================
# MODO 3 (Z COMO MODO 1, + 1/2 SIN CTRL+G NI SPACE)
# ============================

def mode3_attack_loop():
    global mode3_running, mode3_stop, shutdown

    try:
        while not shutdown and mode3_running and not mode3_stop:
            # misma lógica de Z que en MODO 1 (2–4 zps con random)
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

    # Apagar otros modos si están activos
    if mode1_running:
        stop_mode1()
    if mode2_running:
        stop_mode2()

    # Activar MODO 3
    mode3_running = True
    mode3_stop = False

    print("[MODO 3] Activado")

    # Pulsar 1 y 2 al inicio con mismos tiempos entre teclas que en MODO 1
    with sequence_lock:
        if not shutdown and mode3_running and not mode3_stop:
            keyboard.press('1')
            time.sleep(0.08)
            keyboard.release('1')

            # delay entre teclas igual que en run_sequence (2 segundos)
            time.sleep(2)

        if not shutdown and mode3_running and not mode3_stop:
            keyboard.press('2')
            time.sleep(0.08)
            keyboard.release('2')

    # Loop de Z (como MODO 1 pero sin space)
    threading.Thread(target=mode3_attack_loop, daemon=True).start()

    # Timer 60s → solo tecla 1
    threading.Thread(
        target=timer_simple_key_mode3,
        args=(60, '1'),
        daemon=True
    ).start()

    # Timer 111s → solo tecla 2
    threading.Thread(
        target=timer_simple_key_mode3,
        args=(111, '2'),
        daemon=True
    ).start()


def stop_mode3():
    global mode3_running, mode3_stop
    if mode3_running or not mode3_stop:
        print("[MODO 3] Desactivado")
    mode3_stop = True
    mode3_running = False


# ============================
# STOP GLOBAL
# ============================

def stop_all():
    global shutdown
    shutdown = True
    stop_mode1()
    stop_mode2()
    stop_mode3()
    print("[GLOBAL] Todo detenido (MODO 1, 2 y 3 apagados)")
    keyboard.release('space')


# ============================
# HOTKEYS Y LOOP PRINCIPAL
# ============================

keyboard.add_hotkey('7', start_mode1)   # MODO 1
keyboard.add_hotkey('9', start_mode2)   # MODO 2
keyboard.add_hotkey('8', start_mode3)   # MODO 3
keyboard.add_hotkey('0', stop_all)      # STOP TOTAL

# Timers globales para 3 y 4 (SOLO MODO 1)
threading.Thread(target=key_timer, args=('3', 4), daemon=True).start()    # 3 cada 4s
threading.Thread(target=key_timer, args=('4', 15), daemon=True).start()   # 4 cada 15s

print("Listo.")
print("  7 → MODO 1 (space + z + Ctrl+G + 1/2)")
print("  9 → MODO 2 (solo Z)")
print("  8 → MODO 3 (Z como MODO 1, + 1 y 2 al inicio y en los mismos tiempos, sin Ctrl+G ni space)")
print("  3 → se envía cada 4 segundos SOLO en MODO 1")
print("  4 → se envía cada 15 segundos SOLO en MODO 1")
print("  0 → Stop total")

# Loop principal: mantiene vivo el programa hasta que shutdown sea True
while not shutdown:
    time.sleep(0.5)

# Limpieza opcional
keyboard.clear_all_hotkeys()
print("Programa finalizado.")