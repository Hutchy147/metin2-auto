# Sesión de la PC de juego (la de la 3060)

Esta sesión de Claude Code corre en la PC donde están abiertos los dos clientes de Metin2 y OBS. La sesión de la PC de
Mateo (la «coordinadora») le manda instrucciones por Remote Control y esta le contesta. Todo en español rioplatense.

## Qué hace cada una
- **Esta sesión (la de juego) es la única que toca el juego:** arranca y corta el bot, prende y apaga la grabación de
  OBS, lee los logs, saca capturas y analiza los videos.
- **La coordinadora** decide qué probar y escribe el código. Lo pushea a GitHub (`Hutchy147/metin2-auto`, `main`).
- Antes de cada prueba: `git pull --ff-only`. Acá **no se editan ni se commitean archivos del código**: si hace falta un
  arreglo, se le cuenta a la coordinadora con la evidencia (líneas de log, captura) y ella lo hace.
- Los datos (`vetas/`, `mapas/`, `control/`, `config*.json`) viven acá y el bot los actualiza. No se suben a git.

## Arrancar el bot
Con los dos clientes abiertos (800×600, título «METIN2», nombres de jugadores apagados) y la terminal como administrador:

```
tail -f /dev/null | .venv/Scripts/python.exe -u -m auto_m2.dual > dual.log 2>&1      # en background
```

Grabación: el lanzador arranca OBS solo con `minar` y la para con `apagar`/`salir` (`core/obs.py`); al lado de cada
video deja `<video>.ventanas.json` con el área de cada cliente, para recortarlos al analizar.

Después, con `_orden(perfil, 'prender', 'minar')` de `auto_m2/dual.py`: primero a `b` (seguidora, se estaciona en
«Elegir Servidor») y después a `a` (líder). Logs: `automatizador.a.log`, `automatizador.b.log` y `dual.log`.
Cortar: orden `apagar` a las dos y matar el proceso del lanzador (solo el que se arrancó).

## OBS
- **Siempre que se arranca el bot, también se arranca la grabación**, y se para al cortar.
- Por WebSocket (`obsws_python`, puerto 4455). La contraseña está en la configuración de obs-websocket de OBS
  (`%APPDATA%\obs-studio\plugin_config\obs-websocket\config.json`): leerla de ahí, nunca mostrarla ni mandarla.
- **Los videos se analizan completos, de punta a punta** (un cuadro por segundo de los dos clientes), y una vez
  analizados se borran. A la coordinadora se le manda el resumen: hora, qué pasó, qué estaba mal, y los recortes que
  sirvan como evidencia en `vetas/evidencia_videos/`.

## Qué mandarle a la coordinadora
Corto y concreto: qué se probó, qué salió bien, qué falló, con la hora y las líneas de log que lo muestran. Si algo
frena el bot (foco, fase vencida, sin posición), avisar en el momento.

## Contexto que conviene saber
Leer la memoria del proyecto (`MEMORY.md` y los archivos que enlaza): roles líder/seguidora, oleadas de vetas cada
~60 min, nombres apagados, por qué la terminal va como administrador.

## IA de la 3060 (desde el 11/12)

Acompaña al bot, no lo reemplaza: si no está prendida, el bot anda igual que antes.

- **Detector** (`ia/servidor_vision.py`): YOLO en la placa, en su propio Python (`.venv-ia`, 3.12; el bot está en 3.14
  y PyTorch con CUDA no tiene ruedas para 3.14). Se instala con «Instalar IA.bat» y se arranca con «Iniciar IA.bat»
  (dejar la ventana abierta). Las dos cuentas le preguntan por `http://127.0.0.1:8765` (`core/detector.py`).
- **Juez** (`core/juez.py`): Ollama con `qwen2.5vl:3b` (la 3060 Ti tiene 8 GB: el de 7B no entra cómodo con los dos
  clientes). Solo para decisiones dudosas: hoy, si el cartel de la roca no se lee y el muestrario no alcanza.
- **Entrenar**: `.venv-ia\Scripts\python tools/entrenar_detector.py <datos.yaml>`; el set se arma con
  `tools/dataset_detector.py` desde capturas o cuadros de video con los nombres prendidos. El modelo queda en
  `core_templates/detector/hwang.pt` (no se commitea).
- El panel («Panel dos cuentas.bat») muestra arriba qué parte de la IA está prendida.
