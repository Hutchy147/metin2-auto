<p align="center"><img src="docs/banner.svg" alt="metin2-auto: monitor con visión por computadora y avisos por Telegram" width="100%"></p>

Monitor de pantalla con **visión por computadora** que avisa por **Telegram** cuando
pasa algo en el juego (el personaje murió, se desconectó, está en una pantalla de
carga), más un **automatizador de teclas** con HUD para farmear.

Fue mi primera automatización. En la versión 2 la reescribí para que funcione de
verdad: el aviso por Telegram nunca había andado bien y acá cuento por qué.

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-template%20matching-5C3EE8?logo=opencv&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-Bot%20API-26A5E4?logo=telegram&logoColor=white)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)

| HUD de configuración | Automatizador |
|---|---|
| ![HUD de configuración](docs/hud-config.png) | ![HUD del automatizador](docs/hud-automatizador.png) |

> **Uso responsable.** Es un proyecto personal para aprender visión por
> computadora, hilos e integración con APIs. Automatizar inputs puede ir contra los
> términos de servicio de muchos juegos online: si lo usás, el riesgo es tuyo.

## Qué hace

**Monitor + bot de Telegram** (`app/detector_app.py`)
- Mira **la ventana del juego** (la encuentra por el título y la sigue aunque la
  muevas a otro monitor) o, si preferís, un monitor fijo entero. En el HUD,
  «Identificar monitores» pone un número gigante en cada pantalla y «Probar
  captura» te muestra exactamente lo que está viendo.
- Cada N segundos busca recortes conocidos (*template matching*
  con `cv2.matchTemplate`): la ventana de muerte, el menú de desconexión y la
  pantalla de carga.
- Si encuentra uno, te manda un mensaje (con captura, si hace falta). Cada evento
  tiene su propio *cooldown* para que no lluevan avisos.
- Responde comandos, **solo** desde tu chat:

| Comando | Respuesta |
|---|---|
| `/estado` | Si el monitor sigue vivo, la hora de la última captura y los eventos detectados |
| `/screen` | Captura de lo que está mirando (la ventana del juego o el monitor) |
| `/exp` | La barra de experiencia y el % del nivel (lee cuánto dorado tiene cada esfera) |
| `/inventario` | Recorte de la ventana del inventario |
| `/items` | Cuántos casilleros ocupa cada ítem que marcaste en el HUD |

**Automatizador** (`auto_m2/automatizador.py`)

El HUD muestra cada modo con su tecla y qué hace. Se prende y se apaga con la
misma tecla (con el juego en foco) o haciendo clic en la fila.

| Tecla | Modo |
|---|---|
| `7` | **Montado:** Espacio + Z. Cada 60 s y 111 s se baja del caballo (Ctrl+G), usa las habilidades 1 y 2 y se vuelve a subir. También aprieta 3 cada 4 s y 4 cada 15 s |
| `9` | **Solo Z**, más rápido |
| `8` | **A pie:** Z, habilidades 1 y 2, F4 cada 10 s y F3 cada 3 min |
| `0` | Frena el modo activo |
| `F10` | Guarda una muestra (ver abajo) |

Los intervalos varían un poco al azar, y las teclas **solo se mandan mientras la
ventana del juego tiene el foco**: si cambiás de ventana, el bot espera.

## Muestras: para afinar la detección

Con el automatizador abierto, **F10** guarda la pantalla del juego en
`muestras/` (el HUD se esconde un instante para no salir en la foto) y anota en
`muestras/muestras.log` cuánto da cada recorte sobre esa imagen:

```
2026-11-27_21-14-03.png  escala 0.80  muerte 0.91 ✓ · desconexión 0.31 · carga 0.22 · inventario 0.40 · EXP 52 %
```

Si guardás una muestra justo cuando morís, ves en el momento si el aviso habría
saltado (✓). Las muestras no se suben a git. La tecla se cambia con
`sample_hotkey` en `config.json`.

## Cómo funciona

```mermaid
flowchart LR
    subgraph Monitor["hilo monitor"]
        A[mss: captura] --> B[OpenCV: matchTemplate<br/>contra core_templates/]
        B -->|score ≥ umbral<br/>y fuera de cooldown| C[evento]
    end
    subgraph Bot["hilo comandos"]
        D[getUpdates<br/>long polling] --> E{¿chat<br/>autorizado?}
        E -->|sí| F[/estado /screen /exp<br/>/inventario /items/]
        E -->|no| G[se ignora y se loguea]
    end
    C --> T[(Telegram)]
    F --> T
    T --> D
```

```
app/        detector_app.py (los dos hilos) y commands.py (un handler por comando)
core/       config, captura, detección, inventario y cliente de Telegram
auto_m2/    automatizador: los modos se definen como datos en MODES
ui/         HUD de configuración (Tkinter)
tools/      telegram_check: diagnóstico del bot
tests/      pytest, con capturas sintéticas (no hace falta el juego)
```

## Instalación

Windows y Python 3.10 o más nuevo.

```bash
git clone https://github.com/Hutchy147/metin2-auto
cd metin2-auto
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
copy config.example.json config.json
```

### Configurar Telegram

1. Creá un bot con [@BotFather](https://t.me/BotFather) (`/newbot`) y pegá el token
   en `.env` como `TELEGRAM_BOT_TOKEN`.
2. Mandale cualquier mensaje a tu bot.
3. Corré el diagnóstico. Te dice tu `TELEGRAM_CHAT_ID` para pegarlo en `.env`:
   ```bash
   python -m tools.telegram_check
   ```
4. Volvé a correrlo. Si llega «✅ Telegram configurado», está todo listo.

## Uso

```bash
python -m ui.hud_app                 # HUD: configurar y lanzar el monitor
python -m app.detector_app           # o el monitor directo, desde la consola
python -m auto_m2.automatizador      # automatizador de teclas
```

> `keyboard` necesita consola de **administrador** para mandar teclas a algunos
> clientes del juego.

Para adaptarlo a tu resolución o a tu servidor, reemplazá los PNG de
`core_templates/` por recortes de tu propia pantalla. Los umbrales y los cooldowns
están en `EVENTS_DEF` (`core/detection.py`).

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Prueban la detección (pegan el template en una captura de ruido y verifican
posición, umbral y cooldown), el conteo de ítems, el parseo de comandos, el
filtro por chat, que los secretos nunca se guarden en `config.json` y que apagar
y prender un modo rápido no deje timers viejos vivos.

## Por qué Telegram nunca anduvo (y qué cambió en la v2)

| Problema en la v1 | Arreglo |
|---|---|
| La captura se creaba en un hilo y se usaba en otro. Con `mss` 10.1 eso tira `'_thread._local' object has no attribute 'srcdc'`: el hilo del monitor moría en la primera captura y **nunca** mandaba un aviso | Una instancia de `mss` por hilo (`threading.local`) |
| El botón «Iniciar bot» corría `python app/detector_app.py`, que no encuentra el paquete `core` (`ModuleNotFoundError`) | Se lanza con `python -m app.detector_app` |
| `/exp` no se reconocía: solo se aceptaba `exp`, sin la barra | Acepta `/exp`, `exp` y `/exp@MiBot` |
| Si Telegram rechazaba el pedido (token inválido, chat equivocado), el error se perdía en silencio | Cada respuesta se revisa y el motivo queda en `eventos.log`. Además, `tools.telegram_check` lo diagnostica |
| Cualquiera que encontrara el bot podía pedirle capturas de tu pantalla | Solo responde a `TELEGRAM_CHAT_ID` |
| El token estaba en `config.json`, versionado | Los secretos van a `.env`, que no se sube |
| Un error en una captura cortaba el monitor | Se loguea y sigue. Si falla 5 veces seguidas, avisa |
| Apagar y prender un modo rápido dejaba timers duplicados (los estados eran booleanos globales) | Cada activación es una «corrida» con su propio `Event` de stop |
| Los hotkeys tocaban Tkinter desde otro hilo | La UI se actualiza solo desde su propio hilo, con `root.after` |
| La pestaña «Ítems» guardaba ítems que nadie usaba | Comando `/items`: los cuenta en el inventario |
| El monitor se elegía con «Monitor 1 / 2», pero ese número no siempre coincide con el de Windows: con el juego en la otra pantalla, el detector miraba la equivocada y nunca detectaba nada | Captura la ventana del juego, esté donde esté. Si no la encuentra, usa el monitor elegido, ahora con nombre y resolución, y con «Identificar monitores» |
| Con el escalado de Windows en 125 % o 150 %, las coordenadas venían achicadas | El proceso se declara *DPI aware* |
| El HUD mostraba botones «M / Z / A / S», pero las teclas eran 7, 9, 8 y 0 | Cada fila muestra su tecla y qué hace, y el estado dice si está esperando al juego |
| Los recortes se sacaron con el escalado de Windows en 125 %: en el juego real aparecen un 20 % más chicos y **nunca** coincidían (la barra de EXP daba 0,29 de 0,80) | Calibración automática: busca la barra de EXP, que siempre está en pantalla, en varias escalas, y ajusta todos los recortes a esa escala (0,83 con la barra, 0,66 como máximo sin ella) |
| El recorte de la barra de EXP tenía las esferas vacías: en cuanto ganabas experiencia, dejaba de coincidir | Se compara solo el marco y los aros (máscara sobre el interior de las esferas) |
| El recorte de muerte incluía el nombre de quien te mataba y el escenario de atrás (la ventana es semitransparente) | Ahora son solo los dos botones, que no cambian |
| Si otra ventana tapaba el juego, el detector analizaba esa ventana sin avisar | Detecta que está tapado: no analiza, lo muestra en el HUD y en `/estado`, y avisa por Telegram si dura más de un minuto. (El juego usa DirectX, así que no se puede capturar tapado.) |
| El HUD de configuración se llamaba «Metin2 HUD»: con el filtro `metin2`, el bot lo confundía con el juego | Las ventanas propias se llaman «Auto M2» y nunca cuentan como el juego |
