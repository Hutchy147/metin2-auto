# metin2-auto

Automatizador de teclas con **visión por computadora** para farmear en Metin2: tira
pociones según la vida, se aparta cuando usás la compu, se corta si el personaje muere
o se desconecta y mide cuánta EXP por hora gana.

Es un proyecto personal para aprender visión por computadora, hilos y Windows.

> **Uso responsable.** Automatizar inputs puede ir contra los términos de servicio de
> muchos juegos online: si lo usás, el riesgo es tuyo.

## Qué hace

**Automatizador** (`auto_m2/automatizador.py`), con HUD. Cada modo se prende y se apaga
con su tecla (con el juego en foco) o con un clic en la fila.

| Tecla | Modo |
|---|---|
| `7` | **Minar:** busca vetas en el minimapa, va, las pica hasta que se agotan y junta con Z. Arrancá arriba del acantilado. Desde el 25/12 solo mina **Lágrima de Cielo** (`core/radar.py`, `VALORES`); las reglas están en `docs/mineria-logica.md` |
| `9` | **Pesca:** tecla del cebo (F1) → ESPACIO → 3 toques al pez cuando el círculo del minijuego se pone rosado (pez adentro), en bucle. El personaje queda quieto frente al agua, con la caña equipada. Frena solo si no aparece la ventana (sin cebo o sin agua) o tras varias rondas perdidas. Config en `pesca` de `config.json`: `tecla_cebo` (por defecto `f1`: dejá el cebo en ese acceso rápido; vacía = clic der. en `cebo`, [x, y] del Gusano en el inventario, en píxeles del juego a 800x600; por defecto [775, 294]). Detalle en `docs/pesca.md` |
| `8` | **Autocaza (EXP):** enciende el auto caza (K → Atacar → Empezar), Z, habilidades 1 y 2 al arrancar, F4 según la vida (F4 cada 2 s si no se lee la barra), 3 cada 15 s, F3 cada 60 s, 1 cada 63 s, 2 cada 113 s. F2 (muñecos de nieve) cada 30 min, cuando está rodeado de enemigos; después junta los baúles con un clic (`invocacion` en config.json: `{"activo": true, "tecla": "f2", "cada_min": 30, "enemigos": 4}`) y busca los muñecos para atacarlos (`"atacar_munecos": false` lo apaga). La poción del 4: una al arrancar y otra cada 30 min (`pocion_larga`: `{"activo": true, "tecla": "4", "cada_min": 30}`) |
| `5` | **Banderolas:** va libre por el mapa de Banderola en Banderola, solo las que no tienen dueño; si no ve ninguna, camina hacia el montón de bolsitas que se vea a lo lejos. Poné la cámara desde arriba. Con `banderolas.radio` mayor que 0 en `config.json` se queda en esa zona. No pelea; si muere, revive y sigue; si se desconecta, prueba entrar durante un día (`core/recolector.py`) |
| `0` | Frena el modo activo |
| `F10` | Guarda una muestra de la pantalla del juego en `muestras/` |

Las teclas **solo se mandan mientras la ventana del juego tiene el foco**.

**Vigía** (`auto_m2/vigia.py`), un hilo que mira la pantalla del juego cada ~1,5 s:

- **Pociones por vida:** con `pocion_vida` configurada, toma la poción cuando la vida baja
  del umbral, en vez de cada X segundos. Si no puede leer la barra, vuelve al timer.
- **Corte de seguridad:** si aparece la ventana de muerte o de desconexión, frena el modo
  antes de nada, guarda una captura en `eventos/` y suena una alarma. Hay que prenderlo
  de nuevo a mano.
- **Pausa si usás la compu:** si tocás el mouse o el teclado, el bot se aparta unos segundos.
- **Avisos locales** (sonido, línea roja en el HUD y log): vida baja y EXP que no sube.
- **Rendimiento:** anota en `rendimiento.csv` la EXP ganada y el ritmo por hora.

## Configuración (`config.json`)

| Clave | Para qué |
|---|---|
| `game_window` | Parte del título de la ventana del juego (por defecto `metin2`) |
| `capture_mode` | `ventana` (sigue a la ventana) o `monitor` (`monitor_index`) |
| `hp_bar` | Rectángulo de la barra de vida; lo escribe `tools.calibrar_vida` |
| `pocion_vida` | `{"tecla": "f4", "umbral": 0.8, "espera": 1.5, "umbral_veneno": 0.9}`: poción roja solo si la vida baja del umbral; envenenado (ícono rojo arriba a la izquierda) usa `umbral_veneno` |
| `pausa_por_actividad` | Segundos de pausa tras usar mouse o teclado (0 = apagado, por defecto) |
| `area_caza` | `{"activo": true, "esquinas": [[163, 649], [210, 697]], "medio": 6, "lejos": 60}`: el rectángulo del que no tiene que salir la Autocaza (dos esquinas opuestas, en coordenadas del juego). Si sale, vuelve caminando hasta el medio (a `medio` unidades del centro) sin cortarla. Deja el mouse sobre el minimapa (ver `core/area_caza.py`) |
| `banderolas` | `{"meta": 0, "radio": 0}`: con `meta` mayor que 0, el recolector se frena al llegar a ese total en esta PC (la cuenta queda en `control/banderolas.json`). `radio`: 0 va libre por el mapa. **Una sola meta entre varias PC** (`core/cuenta_comun.py`): en la del panel del celular, `"meta_comun": 11550`; en las otras, `"panel": "<dirección de esa PC>"`, `"codigo"` (está en `control/banderolas_codigo.txt` de la del panel y solo sirve para la cuenta) y, si se quiere, `"nombre"`. Sin red cada una sigue contando y después se pone al día |
| `juntar_banderolas` | `false` para que la Autocaza no vaya a buscar las Banderolas que quedan en el piso |
| `revivir` | `{"activo": true, "max_muertes_hora": 3, "autocaza": true, "tecla_autocaza": "k", "reanudar": true}`: al morir hace clic en «Volver a Empezar Aquí», se cura con la tecla de `pocion_vida` hasta tener la vida al máximo, si está rodeado camina a un lugar más tranquilo del área (`"correrse": false` lo apaga; `core/zonas.py`) y recién ahí enciende el auto caza (K → «Empezar») y retoma el modo (ver `auto_m2/revivir.py`). La autocaza no usa `max_muertes_hora` (los demás modos sí): solo deja de seguir si no quedan pociones rojas, o si muere `"muertes_seguidas": 10` veces en `"en_minutos": 10` y la mayoría no fueron por mobs |
| `alerta_sin_exp_min` | Minutos sin subir EXP antes de avisar (0 = apagado) |
| `segundo_plano` | Experimental: teclas por mensaje a la ventana. El juego suele ignorarlas |
| `guardia` | `{"activo": true, "tecla_panico": "pause", "periodo": 0.5, "lecturas": 2, "gracia": 10}`: hilo aparte que, si el juego pierde el foco con el modo Minar andando, suelta W/A/D y frena; suelta también las teclas huérfanas. `Pause` corta todo a mano. Cada parada queda en `paradas.log` con su causa |
| `segunda_cuenta` | `{"activa": true}`: Minar usa dos cuentas a la vez. Ver [docs/dos-cuentas.md](docs/dos-cuentas.md) |
| `tienda` | `{"precios": {"baul_g": null, "baul_m": null, "baul_p": null}}`: precio de cada baúl de pez, entero y sin puntos. Sin precio, ese baúl no se carga. Ver [docs/tienda.md](docs/tienda.md) |
| `mineria` | `{"cambia_canal": true}`: recorre los canales buscando Lágrima. Cualquier campo de `Config` en `core/minero.py` se pisa acá (`"ritmo": false` apaga los descansos; `"al_lado": true` pica la veta de al lado y termina; `"muestras_roca": false` no guarda cuadros). Cada sesión deja su diario en `vetas/mineria/<fecha>/` |

**Calibrar la vida (una vez):** con el juego a la vista, F10 en el automatizador y después
`python -m tools.calibrar_vida`. Arrastrá un rectángulo sobre la parte roja de la barra.

## Estructura

```
auto_m2/    automatizador (los modos son datos en MODES) y vigía
core/       config, captura, detección por template matching, escala, lectura de barras
ui/         HUD de configuración (Tkinter)
tools/      calibrar_vida
tests/      pytest, con capturas sintéticas (no hace falta el juego)
```

## Instalación

Windows y Python 3.10 o más nuevo.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
copy config.example.json config.json
```

## Uso

```bash
python -m auto_m2.automatizador      # o Automatizador.bat
python -m ui.hud_app                 # HUD de configuración
```

> `keyboard` necesita **administrador** si el juego corre como administrador; el
> automatizador lo pide solo.

Para adaptarlo a otra resolución o servidor, reemplazá los PNG de `core_templates/` por
recortes de tu propia pantalla. Umbrales y cooldowns: `EVENTS_DEF` en `core/detection.py`.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Instalar en otra PC

1. `git clone` del repo y `python -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt`.
2. Copiar `config.example.json` a `config.json` (no va a git). Ajustar `game_window` (parte del título de la ventana del juego), `monitor_index` y `hp_bar` si la interfaz es distinta. El juego tiene que estar a **800×600**, con los nombres de la pantalla encendidos.
3. Abrir el bot **como administrador** (el juego corre elevado y si no, no recibe teclas ni clics). Apretar `7` con el personaje en el Templo Hwang.
4. Con `mineria.cambia_canal: true` (viene así en `config.example.json`) recorre los canales buscando Lágrima de Cielo. El dígito de cada canal lo aprende solo la primera vez que entra (`core_templates/canal/digito_N.png`); el repo ya trae los que se aprendieron.
5. Parada de emergencia: `Pause`. Si el juego pierde el foco el bot frena solo (`paradas.log`).
