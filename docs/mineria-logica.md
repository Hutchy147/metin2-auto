# Minería de vetas: lógica base (diseño)

Estado: **diseño, sin código.** Este documento es la base para rehacer la minería desde cero (modo 7), con la misma
arquitectura que ya funciona en pesca (`core/pescador.py`) y autocaza. Los números son valores de arranque para
ajustar con los logs, no verdades medidas.

## 1. Restricciones

- **Sin inyección.** Nada de leer memoria ni tocar paquetes: solo captura de pantalla y teclado/mouse, como una persona.
- Juego a 800×600, mapa Templo Hwang, canales CH1–6.
- La IA va solo donde hace falta (llegar a la veta y ubicarse). Nada de modelos de razonamiento lentos: la PC tiene una
  3060 Ti de 8 GB. Detector YOLOv8n (~10 ms) más reglas geométricas.
- El modelo del detector y las muestras quedan en cada PC (están en `.gitignore`); el repo es público.

## 2. Patrón de implementación

Igual que `core/pescador.py`:

- Clase pura `Minero` con E/S inyectada (`ver`, `clic`, `clic_der`, `tecla`, `dormir`, `reloj`, `evento`, `caso`, `seguir`).
- Estados como constantes, un `Config` en dataclass, topes de tiempo y contadores de fallos.
- Tests con capturas sintéticas y un "juego falso" como `tests/test_minado.py` del tag.
- Cableado en `auto_m2/automatizador.py` como `_mineria_loop`, reusando vigía (muerte, desconexión, vida, pociones),
  guardia (foco, tecla de pánico, teclas trabadas), revivir y diario.

Se rescatan del tag `mineria-hasta-2026-12-11`, sin la lógica vieja de buscar huecos:
`radar.puntos_verdes`, `posicion` (cartel x,y del minimapa), `chat` (plantillas), `minado.buscar_veta`,
`minado.buscar_roca`, `confirma_nombre` y la navegación de `camino`.

## 3. Estados

```
BUSCAR -> IR -> EVALUAR -> PICAR -> CONFIRMAR_INICIO -> MINAR
                   ^          |            |              |
                   |          v            v              v
                   +------ REUBICAR <------+        (eventos del chat, sección 7)
```

| Estado | Qué hace | Sale a |
|---|---|---|
| BUSCAR | Lee el minimapa, elige la veta (sección 4). | IR |
| IR | Camina con la navegación vieja (funcionaba) más el mapa transitable (sección 5). | EVALUAR |
| EVALUAR | Una foto del detector: roca, personajes, anillo de puntos libres (sección 6). | PICAR o REUBICAR |
| PICAR | Clic en la roca. | CONFIRMAR_INICIO |
| CONFIRMAR_INICIO | ~2 s: ¿está picando de verdad? (sección 7.1) | MINAR, PICAR o REUBICAR |
| REUBICAR | Prueba el punto libre más cercano que no se probó. | PICAR |
| MINAR | Espera el resultado leyendo solo la línea nueva del chat. Recolección en paralelo. | según el mensaje |

**Interrupciones**, revisadas antes de cada paso: muerte o desconexión (vigía), que le peguen, y que la veta siga
en el minimapa.

## 4. Ubicar la veta en el minimapa

- Puntos verdes del minimapa (`radar.puntos_verdes`: ROI (676,8,114,100), centro (731.4,69.1), 1 px = 2 unidades,
  norte arriba) y hover del mouse para leer el nombre.
- **Descartar ruido** (idea de Xian55/WowClassicGrindBot, `MinimapNodeFinder`): a cada píxel verde se le cuentan los
  vecinos verdes; los sueltos se descartan y se promedia el grupo. También se ignora el borde del minimapa.
- **Caché por posición:** id de veta = mapa + x,y. Una veta ya leída no se vuelve a pasar con el mouse mientras el
  punto siga ahí.
- El cartel de invasión que a veces aparece ya está resuelto (según Mateo); si tapa el minimapa, se espera y se relee.
- **Vetas permitidas** (25/12, Mateo: solo Lágrima; antes, desde el 22/12, Lágrima > Ébano > Diamante, en `radar.VALORES_TRES`): **solo Lágrima de Cielo**. Las demás
  (Ébano, Diamante, Oro Blanco, Cristal, comunes) no se minan, y una sin nombre leído no se elige hasta leerlo. Entre dos del mismo tipo, la más cercana por camino, no en
  línea recta.

### Punto medio (Mateo, 12/12; recuperado del bot viejo)

- `punto_base` = **(161, 849)**: desde ahí se ve todo el terreno y cualquier veta nueva.
- **Sin nada para hacer**, el bot va al punto medio y espera ahí mirando el minimapa. Si en el camino aparece una veta
  permitida, va a ella.
- **Al entrar a un canal**, primero va al punto medio, salvo que ya vea una Lágrima. Si no puede llegar, no deja de minar por eso.
- El punto medio está en la sección de arriba: si el bot está abajo, sube por la escalera (sección 5, «Dos secciones»).
- Espera con el mouse lejos del minimapa: sobre la flecha, el cartel de la posición tapa los puntos de la izquierda.
- Hasta el paso 5b no cruza el acantilado: si está abajo, se queda ahí (paso 6).

## 5. Movimiento y mapa transitable ("tipo aspiradora")

La navegación vieja llegaba bien y se destrababa de las estructuras: se reusa. Lo que se suma:

- **Grilla 0/1 por mapa** en unidades del juego (idea de OpenBot). 1 = pisado, 0 = bloqueado, sin dato = desconocido.
- **Se llena caminando** (idea de Auto-Maple): cada posición leída del minimapa marca su celda como transitable.
- **Obstáculo aprendido** (idea de FFXIVSyraxiusBot): cuando la posición no cambia pese a caminar, la celda de adelante
  se marca bloqueada para siempre.
- **Dos secciones, arriba y abajo** (Mateo, 12/12). El acantilado es **una línea que no se cruza**, no una zona ancha. La única
  conexión es la escalera: medida por Mateo (12/12), empieza en (160, 868), termina en (160, 883), barandas en X 158 y 163. Solo ahí se pasa de una sección a la otra.
  - Una veta abajo, pegada al acantilado, no se intenta desde arriba: se baja por la escalera. La distancia para elegir veta
    cuenta ese camino.
  - La línea no es recta (Y ≈ 864 en el medio, ≈ 878 en los extremos): el lado sale de la línea, no de una Y fija.
  - Para subir se pasa primero por el **pie**: yendo directo a la cabeza, el bot viejo rodeaba el acantilado y se trababa. Si ya
    está sobre la escalera, sigue derecho: volver al pie choca con la baranda.
  - Se hace en el paso 5b, antes de mover al personaje.
- **A\*** sobre la grilla para ir a la veta; si no hay camino conocido, se usa la navegación vieja y se aprende de lo que pasa.
- Se guarda en `mapas/<mapa>.npy` (o similar) y se recarga al iniciar.
- **Inalcanzable** (idea de Xian55/WowClassicGrindBot, `StuckDetector`): se compara con la **mejor distancia lograda**
  hacia el destino, no con la última lectura. Si en 20 s no mejora, el destino es inalcanzable desde ese lado. Veta
  común: se descarta. Lágrima de Cielo: se reintenta desde otro lado del anillo. Desde el 30/12, con 8 intentos y 3 min sin
  llegar se deja 10 min y se sigue: en (209,876) hay una pared que no se ve (x≈204) y el bot giraba ahí sin tope (25/12 y 30/12).
- **Teclas** (según Mateo): W/S avanzan y retroceden, **A/D mueven al personaje** y **Q/E giran la cámara**. El
  docstring de `core/camino.py` del tag dice que A/D giran: a confirmar en el juego antes de rescatar esa navegación.
- **Escalera de destrabe** (ideas de wakopik/metin2-farm-bot, MIT, y de Xian55): W, A, D, S en ese orden, porque W y
  S seguidas devuelven al personaje al mismo punto trabado. **Sin ESC:** en algunos casos abre el menú de opciones y
  deja WASD sin efecto. Cada intento de la escalera se loguea.
- **Rumbo con teclas** (ideas de Xian55 `Navigation.AdjustHeading` y geogio123/Racing-game-AI, MIT): corregir solo si
  el desvío supera un mínimo (zona muerta), frenar antes de un giro grande y dosificar el giro de forma proporcional al
  ángulo, para que no zigzaguee.
- El movimiento con teclas es torpe: con la cámara fija arriba (sección 6) se puede probar caminar con clic en el piso
  hacia el próximo punto del camino. Se mide con los logs antes de cambiarlo.

Ni OpenBot ni Syraxius sirven como código: leen memoria. Solo se toma la idea.

## 6. Ubicarse alrededor de la veta (cámara cenital)

- Al llegar, cámara de arriba y alejada, con la veta al centro. Así la geometría pantalla↔piso es casi fija.
- **Máscara de interfaz** (idea de jamnicki/metin2_vision_bot, `fill_non_clickable_wth_black`, y de
  SirValecekLuis/Metin2Bot-OpenCV, zonas prohibidas): antes de detectar se tapan con negro los rectángulos fijos de la
  interfaz a 800×600 (efectos, misiones, barra de abajo, minimapa y barra derecha, chat), y el bot nunca hace clic
  dentro de esas zonas.
- **Confirmar antes del clic** (idea del tutorial de Albion, learncodebygaming/opencv_tutorials `confirm_tooltip`,
  MIT): con el mouse sobre la roca se espera el cartel «Veta de …» (`minado.buscar_veta`) antes de hacer clic.
- **Anillo de 16 puntos** alrededor de la roca, a distancia de minado. Cada punto se marca libre u ocupado con las
  cajas del detector (clase jugador/propio).
- **Ciclo rápido** (~6 s por punto): el punto libre más cercano que no se probó → clic → 1,5 s → clic en la roca →
  4 s esperando señal. El punto que falló queda marcado un rato.
- Sin puntos libres: se relee a los 2 s.
- Sin detector: clic directo en la roca.
- Histéresis (idea de SkidBit): no se cambia de punto si el actual sigue sirviendo.

### Regla de veta

- **Lágrima de Cielo:** nunca se abandona por gente ni por tiempo (entran hasta ~8 personajes). Se deja solo si el
  punto desaparece del minimapa, sale «Nada para extraer», muere, le pegan o cambia el canal. A los 10 min sin picar avisa y sigue.
- **Cambio del 12/12, 21:12 (Mateo): no abandonar las vetas.** Ébano y Diamante siguen la misma regla que la Lágrima: se busca
  lugar hasta entrar o hasta que se agota. El tope de 15 s y el de gente, que siguen abajo, quedan solo para las de prueba (`tipos_extra`).
- **Comunes** (Ébano, Diamante): 15 s al lado sin poder picar; si no, se descarta 2 min. Con 3 o más personajes
  alrededor y ningún hueco libre, se descarta sin probar. Con un hueco se entra: el 12/12 dejó un Diamante con 4 picando y
  medio anillo vacío.
- **Aparece una de más prioridad** (Mateo, 12/12): se deja la actual, aunque la esté picando, y se va a la mejor. Vale para todo el
  orden, no solo para la Lágrima. La que se dejó no se descarta: si sigue ahí, se vuelve.
- **Encadenar** (Mateo, 12/12): al terminar una veta, si hay otra conocida que sirve, va directo, sin pasar por el punto medio.
- **Recorrer los canales** (Mateo, 12/12; `core/recorrido.py`, prendido por defecto desde el 25/12; se apaga con `"cambia_canal": false`): va de canal en canal mirando desde el punto
  medio. En el primero con una Lágrima deja de recorrer y la mina. Las otras de la lista se anotan con su canal; si en la vuelta no hubo
  Lágrima, va al canal de la mejor (a igual prioridad, la vista hace menos) y mina lo que sirva ahí. Al terminar recorre de nuevo. Si no
  hay nada que sirva en ninguno, espera en el canal 1 hasta que aparezca una veta nueva, y ahí da otra vuelta.
- **Lo matan** (Mateo, 12/12): revive «Aquí» y sigue minando, con lo mismo que el autocaza (`auto_m2/revivir.py`): hasta 3 muertes por
  hora, y no revive si lo frenaron a mano hace menos de 2 min. Al retomar busca vetas de cero.
- **Cámara:** cada vez que se prende Minar (a mano, desde el celular o al retomar) la aleja (F 3 s) y la sube (G 2 s). Las dos
  tienen tope: si ya estaba así, no cambia nada (Mateo, 24/12).
- **Agotada, cualquier tipo** (Mateo, 12/12): «Nada para extraer» sale cuando la veta se desvanece. Se marca agotada, no se
  vuelve a elegir y se sigue con la próxima, sin espera.
- **Un minuto picando sin «satisfactoria», «falló» ni puntos** (Mateo, 12/12): primero se busca la causa. Volver a picar no
  reinicia el minuto; solo lo reinicia un resultado. Va a `eventos.csv` como `sin_resultado` con la causa, y foto.

| Causa | Cómo se sabe | Qué hace |
|---|---|---|
| `quedo_lejos` | La posición está a más de 12 unidades de la veta, o todavía se mueve | Vuelve a la veta |
| `cortada` | Salió «Minería finalizada», o se lo vio picar y ya no | Vuelve a picar |
| `nunca_empezo` | No pica, y nunca se lo vio picar | Vuelve a picar |
| `sin_causa` | Ninguna de las anteriores | Común: se descarta 2 min. Lágrima: vuelve a picar |

## 7. Eventos

### 7.1 Confirmar inicio (no hay mensaje de "empezó")

En ~2 s:

- **Posición** del minimapa leída dos veces, a 0,5 s: si cambió, todavía camina; si está quieto y lejos, quedó trabado.
- **Energía de movimiento** en un recorte de ~90 px alrededor de la caja "propio", a ~12 fps: se busca el golpe periódico.

| Situación | Acción |
|---|---|
| Quieto, cerca y con golpe periódico | MINAR sin tocar nada |
| Acercándose | esperar hasta 6 s |
| Quieto sin golpe | un clic más; si sigue igual, REUBICAR |
| Quieto y lejos | REUBICAR |

El tag medía la animación (`_animacion`) pero solo la logueaba y nunca la usaba para decidir. Más adelante: un
clasificador chico que se etiqueta solo con los resultados.

### 7.2 Chat: solo decide la línea nueva

Hoy la detección es pobre. **Hipótesis (deducida leyendo `_esperar_resultado` del tag, no probada):** con el chat
lleno, una línea nueva cae en la misma fila; el código daba "falló" si el chat crecía y el texto de falla estaba a la
vista en cualquier línea vieja. Entonces un «Recibido Mineral …» nuevo se leía como falla, el bot hacía clic y cortaba
la minería. Además, si el texto de falla no estaba aprendido, cualquier texto nuevo contaba como resultado.

**Señal de fin de intento** (idea de predaalex/metin2-AI, el "Metin2-AI" de 6 clientes): la línea de que subieron
los puntos de minería sale **con éxito y con falla** (confirmado por Mateo). Es la señal de que el intento terminó, con
antirrebote de 5 s. «Satisfactoria» o el texto de falla solo dicen cómo salió. «Recibido Mineral …» nunca trae
puntos, así que no puede pasar por fin de intento.

**Tiempo mínimo de minado** (idea de SirValecekLuis/Metin2Bot-OpenCV `check_mining_state`, que ignora el éxito en los
primeros 4 s): un resultado que llega en los primeros segundos después del clic se toma como del intento anterior y no
dispara otro clic. El valor exacto sale de los logs (pique→resultado).

Regla nueva: en cada cuadro se comparan las líneas del sistema con las del cuadro anterior y se clasifican **solo las
que entraron**, contra plantillas de texto (no por color: todo el texto del sistema sale del mismo rosa). Pueden
entrar varias juntas (el resultado y la de los puntos) y el chat de otros jugadores puede quedar debajo, así que no
alcanza con mirar la línea de abajo (ajustado en el paso 2). Nada se decide por texto viejo a la vista.

| Línea nueva | Significa | Transición |
|---|---|---|
| puntos de minería aumentaron | terminó un intento (éxito o falla) | habilita el próximo clic (con antirrebote) |
| «La minería ha resultado satisfactoria.» | salió mineral | volver a picar ya (el Z ya está corriendo) |
| mensaje de falla | no salió | volver a picar |
| «Recibido Mineral …» | se levantó el mineral | contar en el log; **no toca el picado** |
| «No puedes recoger este objeto ya que no lo ganaste.» | el Z apuntó a un objeto ajeno | solo se registra (`z_bloqueada_ajeno`); el Z sigue igual |
| «Nada para extraer aquí.» | la veta se desvanece | marcarla agotada (cualquier tipo) y BUSCAR la próxima |
| «Minería finalizada» | el personaje queda en animación pero ya no mina | volver a picar enseguida y guardar qué hizo el bot en los 3 s anteriores (clics, Z) |
| cualquier otra | ajena (online, grupo, eventos) | guardar el recorte; no cambia nada |

«Minería finalizada» es el peor caso: la animación engaña. La dispara **un clic** mientras está picando (prueba de Mateo
del 12/12); el Z no la corta. Falta saber si un segundo clic sobre la misma veta la corta siempre: por eso se loguea el
contexto.

**Plantillas:** completas desde el paso 2 (`core_templates/chat/`), sacadas de `vetas/chat_nuevo`.

Respaldo opcional para líneas desconocidas: OCR (como hace jamnicki con Tesseract), solo offline o para aprender
plantillas nuevas, porque es lento.

### 7.3 Recolección en paralelo

Recoger y minar no se excluyen: puede seguir minando mientras levanta el mineral.

**Decisión de Mateo (12/12): recoger es solo spam de Z, y listo.** Mientras mina, apreta Z constante, como el bot
de farmeo (intervalo en Config). El Z no corta la minería (probado por Mateo en el paso 2).

- No hay clic sobre el mineral (un clic puede cortar la minería), ni detección del mineral en el piso, ni alerta por
  mineral no recogido: son eventos que traban un proceso que ya es lento.
- «Recibido» solo se cuenta en el log; no se espera ni se confirma nada.
- **Evento conocido, «Z bloqueada por mineral ajeno»** (contado por Mateo): con mucha gente, su mineral y el de otro
  jugador pueden caer juntos. Al apretar Z el juego puede intentar primero el ajeno, que todavía tiene el nombre del
  otro, y no levantar el nuestro; se ve como «No puedes recoger este objeto…» (`no_es_tuyo`). No se puede evitar
  (haría falta que el otro esté conectado y lo levante); se registra. Cuando el ajeno pierde el nombre, el Z lo
  levanta también y no hay problema. No se hace nada más: el spam de Z sigue igual.

## 8. Logs

**`eventos.csv`** (una fila por evento):
hora, corrida, canal, id de veta (mapa + x,y), tipo de veta, estado, evento, mensaje clasificado, posición,
distancia a la veta, personajes alrededor, resultado.

**Tiempos** que salen de esos eventos: elegir→llegar, llegar→primer pique, pique→resultado, éxito→«Recibido».

**`vetas.csv`** (ciclo de vida): cuándo aparece cada veta en el minimapa y cuándo desaparece, para medir cuánto dura.
Más un resumen por veta: piques, éxitos, fallas, recolecciones confirmadas.

Evento con nombre propio: **`z_bloqueada_ajeno`**, cuando entra `no_es_tuyo`. Solo registro, sin acción ni foto,
para saber cuánto pasa.

**Fotos** solo en casos raros, para no cargar el bot: «Minería finalizada», línea
desconocida, más de 60 s sin resultado (con la causa en el nombre).

**Canal:** se lee solo del cartel «Iberia, CHn», debajo del minimapa (`core/canal.py`). Si cambia, se cierran las vetas que se
seguían (`cambio_de_canal` en `vetas.csv`), porque en el otro canal son otras.

Objetivo: que nunca más tarde 5–10 min en llegar a una veta sin que el log diga por qué.

## 9. IA

- Detector YOLOv8n (ya existe, clases mob/jugador/propio, imgsz 800) más reglas geométricas.
- Paso 1: validar el modelo actual. Paso 2: reentrenar sumando la clase **roca**, autoetiquetada con el cartel
  «Veta de …». (La clase drop se descartó: recoger es solo Z.)
- Clonación de comportamiento con grabaciones propias: más adelante. RL descartado. Modelos de visión-lenguaje (VLM) solo
  offline o para etiquetar.

## 10. Plan incremental

1. Rescatar detectores, `camino` y tests del tag, sin la lógica vieja de huecos.
2. Esqueleto de `Minero` con topes de tiempo.
3. PICAR/MINAR empezando al lado de una veta, con el chat por línea nueva y la recolección en paralelo.
4. CONFIRMAR_INICIO.
   - Después, y antes de caminar: dividir el templo en dos secciones (`docs/prompts/paso-05b.md`).
5. IR + PICAR con abandono por tope (solo comunes).
6. EVALUAR + vetas descartadas.
7. REUBICAR con el anillo de puntos.
8. Mapa transitable.
9. Ajustar con el diario y los logs.
10. YOLO: validar y reentrenar con roca.

Cada paso se puede probar a mano antes del siguiente.

### Pendiente para las pruebas reales (Mateo, 12/12)

No frenan la validación del paso 4: la veta de la prueba no tenía gente ni era una Lágrima. Se validan cuando haya más
gente o salga una Lágrima.

- [ ] **Con otros jugadores al lado:** el clic sigue yendo a la roca aunque la tapen, y la minería no se corta.
  Visto el 12/12 con un jugador al lado: 25 de 25 clics. Falta con más gente.
- [ ] **Otro jugador picando pegado al personaje** (paso 5): no confunde el golpe del otro con el propio.
  **Falla** (12/12): parado, con el otro picando pegado, la caja da 0,025 a 0,052 y pasa por golpe. Ver `docs/feedback/paso-05.md`.
- [ ] **Clic que no arranca nada** (paso 5): lo ve a los 2,5 s y hace uno más. También con un mob pegado, que hoy pasaría por golpe.
- [ ] **Mineral ajeno:** «no es tuyo» queda como `z_bloqueada_ajeno` en `eventos.csv` y no dispara nada.
  Visto el 12/12: 12 avisos, sin efecto.
- [ ] **Lágrima de Cielo:** la reconoce por el cartel, la pica hasta agotarla y levanta el mineral.
  Visto el 12/12: agotada en 9 min, 7 de 8 minerales; el otro parece haber ido al compañero de grupo.
- [ ] **Lágrima sin resultado en un minuto:** vuelve a picar, no la deja; a los 10 min sin picar, avisa.

## 11. Referencias y licencias

| Repo | Qué se toma | Licencia |
|---|---|---|
| krrr/Auto-Maple | posición desde el minimapa, puntos pisados + A* | no se pudo leer |
| Sheidaas/OpenBot | grilla 0/1 por mapa (usa inyección: solo la idea) | no se pudo leer |
| Syraxius/FFXIVSyraxiusBot | obstáculos aprendidos al trabarse (lee memoria: solo la idea) | no visible |
| jamnicki/metin2_vision_bot | YOLOv8 a 800×600, OCR de mensajes | no visible |
| notsaki/Mt2-Stone-Farm-Bot | plantillas, muerte por botón de revivir | GPL-3.0 |
| SkidBit/Metin-2-Bot-Rubinum2-Pserver | histéresis de objetivo (lee memoria: solo la idea) | no revisada |
| predaalex/metin2-AI (`farm-ore/main.py`) | línea de puntos como fin de intento, antirrebote de 5 s | sin licencia |
| SirValecekLuis/Metin2Bot-OpenCV (`modules/mining.py`) | tiempo mínimo antes de aceptar un éxito; zonas prohibidas | sin licencia |
| Xian55/WowClassicGrindBot | radar sin píxeles sueltos, mejor distancia + 20 s, escalera de destrabe, zona muerta del rumbo | sin licencia |
| wakopik/metin2-farm-bot (`src/bot.cpp` `AntiStuckRecover`) | orden W, A, D, S y sin ESC | MIT |
| geogio123/Racing-game-AI (`autopilot.py`) | giro proporcional con zona muerta | MIT |
| learncodebygaming/opencv_tutorials (`009_bot/bot.py`) | confirmar el cartel antes del clic | MIT |

De los MIT se puede copiar código citando la licencia; de los GPL, no sin cambiar la licencia del repo; de los que no
tienen licencia, solo ideas. Los repos están como submódulos en la rama `referencias-bots`, con su índice en
`referencias/BOTS.md`.

"Metin2-AI" es predaalex/metin2-AI: 6 clientes a 800×600, el usuario ubica cada personaje en la veta a mano y el bot
solo lee el chat con OCR y hace clic en un punto fijo. No camina ni busca vetas.

## Cuánta Lágrima hay (27/12)

- El HUD y el celular muestran el total de **Mineral Lágrima de Cielo** del inventario, no cuántos piques salieron bien. `core/lagrima.py` suma
  las pilas de las cuatro páginas; lo del almacén no se ve. La refinada se cuenta aparte.
- Se cuenta al prender Minar y al agotar una veta, como mucho cada 5 min (`contar_cada`), nunca mientras pica. Queda en `control/lagrima.json`.
- Una página vale con dos lecturas iguales. Una pila cuyo número no se lee no se suma: el celular muestra «+» al lado del total.

## Desconexiones, en todos los modos (27/12)

| | Autocaza | Minar | Pesca | Cajas de pez | Tienda |
|---|---|---|---|---|---|
| Vuelve a entrar y sigue | sí | sí | sí | sí | no: frena y avisa |
| Detecta «Seleccionar personaje» | sí | sí | sí | sí | no |
| Se desconecta y el modo lo nota antes que el vigía | no aplica | sí | sí | sí | no |
| Al volver, abre el inventario | no hace falta | no hace falta | sí | sí | no |
| Revive y sigue | sí | sí | sí | sí | no |
| Poción de vida y de veneno | sí | sí | sí | sí | no |

La tienda no se retoma sola porque volvería a publicar. Tope: 5 reconexiones por hora, para todos. Los intentos: a los 5, 30, 60, 120 y
300 s, y después cada 10 min durante 2 h (`ESPERAS_RECONEXION`).

**Salir del juego** (Minar, Pesca, Cajas de pez): el guardia pone el modo en pausa (`Bot.perdio_foco`). Si volvés en menos de 5 min, avisa,
espera 5 s y lo arranca de nuevo; si no, frena. Con 0 en la cuenta se cancela.

**Autocaza trabada**: con 20 min sin subir la EXP reinicia una vez el auto caza del juego; si sigue igual, avisa. Son 20 porque la barra se
lee a saltos de 1,66 % y en 30 sesiones una autocaza sana pasó muchas veces 5 a 15 min sin subir (`destrabar_autocaza_min`, 0 lo apaga).
