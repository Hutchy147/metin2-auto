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
| `7` | **Minar → Mapeo (por ahora):** el mouse va a la flecha del minimapa, anota por dónde caminás y dibuja el mapa en una ventana abajo a la izquierda. `F6` contorno · `F7`/`F8` vértice y cierre de zona prohibida · `F9` cancela. Guarda en `mapas/<mapa>.json`. Con `"minar_modo": "radar"` en `config.json` vuelve el radar de vetas |
| `9` | **Pesca:** tecla del cebo (F1) → ESPACIO → 3 toques al pez cuando el círculo del minijuego se pone rosado (pez adentro), en bucle. El personaje queda quieto frente al agua, con la caña equipada. Frena solo si no aparece la ventana (sin cebo o sin agua) o tras varias rondas perdidas. Config en `pesca` de `config.json`: `tecla_cebo` (por defecto `f1`: dejá el cebo en ese acceso rápido; vacía = clic der. en `cebo`, [x, y] del Gusano en el inventario, en píxeles del juego a 800x600; por defecto [775, 294]). Detalle en `docs/pesca.md` |
| `8` | **Autocaza (EXP):** enciende el auto caza (K → Atacar → Empezar), Z, habilidades 1 y 2, F4 según la vida (F4 cada 2 s si no se lee la barra), 3 cada 15 s, F3 y 1 cada 60 s, 2 cada 113 s |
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
| `revivir` | `{"activo": true, "max_muertes_hora": 3, "autocaza": true, "tecla_autocaza": "k", "reanudar": true}`: al morir hace clic en «Volver a Empezar Aquí», enciende el auto caza (K → «Empezar») y retoma el modo (ver `auto_m2/revivir.py`) |
| `alerta_sin_exp_min` | Minutos sin subir EXP antes de avisar (0 = apagado) |
| `segundo_plano` | Experimental: teclas por mensaje a la ventana. El juego suele ignorarlas |
| `radar.giros_camara` | Cuántas veces (3 por defecto, 0 = nunca) gira un poco la cámara con Q/E (`teclas_giro`, `giro_camara_seg`: 0,35 s) cuando un mob parece tapar la veta, antes de esperar o de pelear |
| `radar.diario` | `true` por defecto. Cada vez que corre el modo Minar crea `vetas/sesiones/<fecha>/` con: `casos/` (un cuadro PNG y una línea en `casos.csv` por cada cosa rara: sin cartel, otra veta, mob que no se va, giro de cámara, Z sin confirmar, chat sin mensaje, veta agotada, defensa), `linea/` (un JPEG cada `linea_seg` segundos, 30 por defecto, 0 = apagada) y `resumen.csv` (una fila por veta). Solo escribe en disco. Una vez revisada la sesión, `python -m tools.limpiar_sesiones` la borra (`--listar` para ver el peso) |
| *(sin clave)* **Eventos del minero** | `core/situacion.py` separa lo que el minero VE (`leer`: cartel de veta, roca, mob o jugador cerca, mouse) de lo que DECIDE (`decidir_refresco`: seguir, posar, girar, esperar, rendirse, ausente). Cada transición queda con hora en `vetas/sesiones/<fecha>/eventos.csv` (`veta_a_la_vista`, `veta_ausente`, `roca_vista`, `mob_cerca`, `giro_camara`, `clic`, `resultado`, `agotada`): la película de lo que pasó, para leerla sin mirar el video |
| `guardia` | `{"activo": true, "tecla_panico": "pause", "periodo": 0.5, "lecturas": 2, "gracia": 10}`: hilo aparte que, si el juego pierde el foco con el modo Minar andando, suelta W/A/D y frena; suelta también las teclas huérfanas. `Pause` corta todo a mano. Cada parada queda en `paradas.log` con su causa |
| `radar.ruta_primero` / `radar.espera_ruta` / `radar.visor` | `true` / `2.5` / `true` por defecto. **Ruta primero, después el viaje:** al ir a una veta el bot traza la ruta entera (A\* esquivando las zonas prohibidas, `Camino.viajar`), la dibuja en la ventana «Mapa (modo 7)» (línea magenta del personaje a la veta, cruz amarilla en la veta), espera `espera_ruta` segundos y recién ahí camina: **solo W apretada y Q/E para girar**, sin A/D y sin recalcular en el camino. Si entra en una zona prohibida o se traba, sale, traza otra ruta desde donde quedó y vuelve a empezar (hasta 3 veces). Necesita Q/E medidos (`giro_por_imagen`); si no se pueden medir, no camina. `ruta_primero: false` vuelve al caminar anterior; `visor: false` no abre la ventana. La ventana se abre a la derecha del juego (`mapa_visor_pos` = `[x, y]` la mueve) |
| *(sin clave)* **Cómo encuentra la roca** | 1) la forma oscura y redonda (`buscar_roca`); 2) si no la ve, predice dónde debería verse por la posición del personaje, su rumbo y la posición de la veta (`esperada_en_pantalla`, ~45 px por unidad con la G sostenida) y busca un bloque oscuro cerca de ahí con varios umbrales (`buscar_roca_cerca`); 3) si tampoco, junta los bloques con tamaño de roca de toda la imagen (varios umbrales, `candidatas_roca`), del más cercano al personaje al más lejano, y pasa el mouse por cada uno hasta que el juego muestre el cartel «Veta de …»; 4) por último, anillos de mouse alrededor de lo previsto. Siempre se confirma con el cartel antes del clic |
| `caminar_humano` | `true` por defecto. Camina con la W apretada de punta a punta, apuntando a un punto adelantado de la ruta (pure pursuit), con deriva suave en el rumbo, zona muerta variable y algún respiro. `false` vuelve al caminar de siempre (giros exactos). Si el caminar suave se traba, el bot replanifica y sigue con el modo de corrección. Parámetros en `Camino`: `viento_rad` (0,45), `hesitacion` (0,05) |
| `radar.giro_por_imagen` | `true` por defecto. Mide la velocidad de giro de D y E apretándolas 0,3 y 0,6 s y mirando cuánto rota la imagen (`core/giro.py`), en vez de deducirla de dos tramos de caminata con el minimapa (±2 u de ruido: daba 23°/s y lo real son ~43°/s). `false` vuelve a la calibración por posición |
| `radar.vigilante` | `false` por defecto (en tu config está en `true`). Recorre los canales buscando lágrima de cielo (`core/vigilante.py`): lee el minimapa de cada canal ~14 s (`radar.lectura_s`), mina solo lágrima mientras busca y anota el resto; tras una vuelta sin lágrima vuelve al canal de la mejor veta anotada (ébano > diamante > oro blanco) y cosecha. Las notas vencen a los `radar.vencen_min` (15). `radar.canales` pisa la lista (1 a 6). El canal actual se lee del cartel «Iberia, CHn» (aprende cada dígito la primera vez que entra a ese canal) |
| `radar.parada` / `radar.llegada` | `3` / `3` por defecto. El bot frena a pulsos al acercarse (la lectura tarda ~1 s y a 6 u/s se pasaba de largo) y queda a ~6 u de la veta; se frena `parada` unidades ANTES de la veta (sobre la línea desde donde viene), con `llegada` de tolerancia: parado encima de la roca el clic no entra y el detector no la ve. Si el clic falla por lejos, bajá `parada`; si falla por cerca, subila |
| `defensa` | **Apagada por defecto** (`"activo": false`; el giro de cámara del radar la reemplaza). `{"activo": true, "radio": 250, "tope": 90, "calma": 3, "esperas_mob": 4, "max_defensas": 2}`: si un mob se queda sobre la veta, equipa el arma, enciende el auto caza, espera a que no quede ninguno, lo **apaga**, vuelve a equipar el pico, vuelve a la veta y reintenta. Si no puede dejar todo como estaba, frena todo. **Necesita las capturas del arma y del pico** (ver `equipo`); sin ellas queda apagada |
| `equipo` | `{"region": [x, y, w, h], "acciones": ["clic_derecho", "doble_clic"], "tecla_inventario": "i", "umbral": 0.85}`. Se arma con `python -m tools.capturar_equipo inventario`, luego `arma` (con el pico puesto) y `pico` (con el arma puesta, equipada a mano). Las capturas quedan en `core_templates/equipo/` |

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
4. Con `radar.vigilante: true` recorre los canales buscando lágrima de cielo (ver `radar.vigilante`). El dígito de cada canal lo aprende solo la primera vez que entra (`core_templates/canal/digito_N.png`); el repo ya trae los que se aprendieron.
5. `radar.zoom_revision` (cámara acercada antes de picar) está **sin probar en una corrida larga**: dejarlo en `false` si va a andar sin supervisión.
6. Parada de emergencia: `Pause`. Si el juego pierde el foco el bot frena solo (`paradas.log`).
