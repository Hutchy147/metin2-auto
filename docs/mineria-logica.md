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
- **Caché por posición:** id de veta = mapa + x,y. Una veta ya leída no se vuelve a pasar con el mouse mientras el
  punto siga ahí.
- El cartel de invasión que a veces aparece ya está resuelto (según Mateo); si tapa el minimapa, se espera y se relee.
- Prioridad: Lágrima de Cielo primero; entre comunes, la más cercana por camino, no en línea recta.

## 5. Movimiento y mapa transitable ("tipo aspiradora")

La navegación vieja llegaba bien y se destrababa de las estructuras: se reusa. Lo que se suma:

- **Grilla 0/1 por mapa** en unidades del juego (idea de OpenBot). 1 = pisado, 0 = bloqueado, sin dato = desconocido.
- **Se llena caminando** (idea de Auto-Maple): cada posición leída del minimapa marca su celda como transitable.
- **Obstáculo aprendido** (idea de FFXIVSyraxiusBot): cuando la posición no cambia pese a caminar, la celda de adelante
  se marca bloqueada para siempre.
- **A\*** sobre la grilla para ir a la veta; si no hay camino conocido, se usa la navegación vieja y se aprende de lo que pasa.
- Se guarda en `mapas/<mapa>.npy` (o similar) y se recarga al iniciar.
- El movimiento con teclas es torpe: con la cámara fija arriba (sección 6) se puede probar caminar con clic en el piso
  hacia el próximo punto del camino. Se mide con los logs antes de cambiarlo.

Ni OpenBot ni Syraxius sirven como código: leen memoria. Solo se toma la idea.

## 6. Ubicarse alrededor de la veta (cámara cenital)

- Al llegar, cámara de arriba y alejada, con la veta al centro. Así la geometría pantalla↔piso es casi fija.
- **Anillo de 16 puntos** alrededor de la roca, a distancia de minado. Cada punto se marca libre u ocupado con las
  cajas del detector (clase jugador/propio).
- **Ciclo rápido** (~6 s por punto): el punto libre más cercano que no se probó → clic → 1,5 s → clic en la roca →
  4 s esperando señal. El punto que falló queda marcado un rato.
- Sin puntos libres: se relee a los 2 s.
- Sin detector: clic directo en la roca.
- Histéresis (idea de SkidBit): no se cambia de punto si el actual sigue sirviendo.

### Regla de veta

- **Lágrima de Cielo:** nunca se abandona por gente ni por tiempo (entran hasta ~8 personajes). Se deja solo si el
  punto desaparece del minimapa, sale «Nada para extraer», muere o le pegan. A los 10 min sin picar avisa y sigue.
- **Comunes:** 15 s desde que llega hasta el primer pique; si no, se descarta 2 min. Con 3 o más personajes alrededor
  se descarta de lejos.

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

Regla nueva: se detecta que entró una línea, se recorta **solo esa línea** (la de abajo) y se clasifica contra
plantillas. Nada se decide por texto viejo a la vista.

| Línea nueva | Significa | Transición |
|---|---|---|
| «La minería ha resultado satisfactoria.» | salió mineral | volver a picar ya y sumar un Z pendiente |
| mensaje de falla | no salió | volver a picar |
| «Recibido Mineral …» (rojo de sistema) | se levantó el mineral | marcar recogido; **no toca el picado** |
| «Nada para extraer aquí.» | la veta se agotó o el clic no cayó en ella | terminar Z pendientes, BUSCAR |
| «Minería finalizada» | el personaje queda en animación pero ya no mina | volver a picar enseguida y guardar qué hizo el bot en los 3 s anteriores (clics, Z) |
| cualquier otra | ajena (online, grupo, eventos) | guardar el recorte; no cambia nada |

«Minería finalizada» es el peor caso: la animación engaña. Hay que encontrar qué la dispara (sospecha: un clic o un Z
en mal momento); por eso se loguea el contexto.

**Faltan plantillas:** captura de «Minería finalizada» y de «Recibido Mineral de Lágrima de Cielo».

Respaldo opcional para líneas desconocidas: OCR (como hace jamnicki con Tesseract), solo offline o para aprender
plantillas nuevas, porque es lento.

### 7.3 Recolección en paralelo

Recoger y minar no se excluyen: puede seguir minando mientras levanta el mineral.

- Tras «satisfactoria»: un Z cada ~1,5 s (no 20 seguidos rápido) mientras espera el próximo resultado.
- Confirma solo con un «Recibido» nuevo (o, más adelante, con la clase "drop" del detector que deja de verse).
- Tope: 6 Z; después clic directo en el mineral y 3 Z más.
- Si no se confirma: aviso en el HUD y por Telegram, con foto en el diario.
- Al dejar la veta, primero se terminan los Z pendientes.
- Dato que falta: cuánto tarda el mineral en dejar de tener el nombre del jugador. Medirlo a mano.

## 8. Logs

**`eventos.csv`** (una fila por evento):
hora, corrida, canal, id de veta (mapa + x,y), tipo de veta, estado, evento, mensaje clasificado, posición,
distancia a la veta, personajes alrededor, resultado.

**Tiempos** que salen de esos eventos: elegir→llegar, llegar→primer pique, pique→resultado, éxito→«Recibido».

**`vetas.csv`** (ciclo de vida): cuándo aparece cada veta en el minimapa y cuándo desaparece, para medir cuánto dura.
Más un resumen por veta: piques, éxitos, fallas, recolecciones confirmadas.

**Fotos** solo en casos raros, para no cargar el bot: «Minería finalizada», recolección sin confirmar, línea
desconocida, más de 60 s sin resultado.

Objetivo: que nunca más tarde 5–10 min en llegar a una veta sin que el log diga por qué.

## 9. IA

- Detector YOLOv8n (ya existe, clases mob/jugador/propio, imgsz 800) más reglas geométricas.
- Paso 1: validar el modelo actual. Paso 2: reentrenar sumando la clase **roca**, autoetiquetada con el cartel
  «Veta de …». Después, la clase **drop**.
- Clonación de comportamiento con grabaciones propias: más adelante. RL descartado. Modelos de visión-lenguaje (VLM) solo
  offline o para etiquetar.

## 10. Plan incremental

1. Rescatar detectores, `camino` y tests del tag, sin la lógica vieja de huecos.
2. Esqueleto de `Minero` con topes de tiempo.
3. PICAR/MINAR empezando al lado de una veta, con el chat por línea nueva y la recolección en paralelo.
4. CONFIRMAR_INICIO.
5. IR + PICAR con abandono por tope (solo comunes).
6. EVALUAR + vetas descartadas.
7. REUBICAR con el anillo de puntos.
8. Mapa transitable.
9. Ajustar con el diario y los logs.
10. YOLO: validar y reentrenar con roca y drop.

Cada paso se puede probar a mano antes del siguiente.

## 11. Referencias y licencias

| Repo | Qué se toma | Licencia |
|---|---|---|
| krrr/Auto-Maple | posición desde el minimapa, puntos pisados + A* | no se pudo leer |
| Sheidaas/OpenBot | grilla 0/1 por mapa (usa inyección: solo la idea) | no se pudo leer |
| Syraxius/FFXIVSyraxiusBot | obstáculos aprendidos al trabarse (lee memoria: solo la idea) | no visible |
| jamnicki/metin2_vision_bot | YOLOv8 a 800×600, OCR de mensajes | no visible |
| notsaki/Mt2-Stone-Farm-Bot | plantillas, muerte por botón de revivir | GPL-3.0 |
| SkidBit/Metin-2-Bot-Rubinum2-Pserver | histéresis de objetivo (lee memoria: solo la idea) | no revisada |

De todos se toman **ideas, no código**: GPL obligaría a cambiar la licencia del repo y sin licencia no se puede copiar.

"Metin2-AI" (minar con hasta 6 clientes con clics fijos) no apareció en el tema metin2 de GitHub ni en búsquedas.
Falta el link.
