# Paso 5 — Confirmar inicio

Fecha: 12/12/2026. Commit: `de95758`. Prompt: `docs/prompts/paso-05.md`. Mateo validó el paso 4 el 12/12.

## Resultado
Después de cada clic, el bot mira entre 1 y 2,5 s si el personaje está picando, caminando o parado, y decide. Reconoce bien los 43
clics de las dos pruebas del paso 4, pasados por el código desde los videos, y los 30 de dos pruebas en vivo. Validado por Mateo el 12/12.

## Qué se tocó

| Archivo | Qué cambió | Por qué |
|---|---|---|
| `core/minero.py` | `_medir_movimiento`, `_golpe`, `_medir_inicio`, `_anotar_medida` y sus umbrales en `Config` | Objetivo del paso |
| `tests/` | El juego falso ahora dibuja el golpe y el camino; 5 tests nuevos | |
| `docs/mineria-logica.md` | Pendientes de las pruebas reales | Picar con otro jugador al lado |

## Qué no se tocó
Pesca, autocaza, panel y el cableado del bot. Elegir otro lugar (REUBICAR) sigue vacío: es del paso 8.

## Cómo decide
Compara cada cuadro con el anterior en dos zonas: la caja del personaje (70×60 px) y el fondo.

| Qué ve | Decisión |
|---|---|
| Se corre el fondo o cambia la posición | Camina: espera, hasta 6 s |
| Quieto, cerca y con movimiento en la caja | Pica: MINAR |
| Quieto y sin movimiento a los 2,5 s | Un clic más; si sigue igual, REUBICAR |
| Quieto y a más de 12 unidades | REUBICAR |

Cada decisión queda en `eventos.csv` como `confirmar`, con `golpe`, `fondo_max` y `tras_clic`. «Sin golpe» guarda además una foto.

## De dónde salen los umbrales
Fracción de píxeles que cambian, medida en los videos de las dos vetas del 12/12:

| | Caja del personaje | Fondo |
|---|---|---|
| Parado | ≤ 0,015 | ≤ 0,018 |
| Picando | ≥ 0,03 | casi 0 |
| Caminando | 0,2 a 0,4 | 0,33 a 0,39 |

- Umbrales: 0,025 para el golpe y 0,06 para el fondo.
- El golpe empezó antes de 0,85 s del clic en los 43 casos.
- «Parado» se midió también en vivo, con mobs en pantalla: caja hasta 0,015 y fondo hasta 0,018.
- No se usaron los eventos `anim` de las sesiones viejas: miden con otra cuenta y no dicen si el personaje picaba.

## Tests
`.venv\Scripts\python.exe -m pytest -q`: **369 passed** (antes 364).

Además, los videos pasados por el código real, a 12 y a 6 cuadros por segundo: 43 de 43 clics dieron `golpea` (entre 1,2 y 2 s después
del clic) y 20 de 20 tramos con el personaje parado dieron `sin_golpe`. Los umbrales salieron de estos mismos videos, así que
esto no reemplaza la prueba en vivo.

## Decisiones tomadas
1. **Se mira el fondo, además de la posición.** Al caminar también cambia la caja del personaje y pasaría por golpe, y el cartel de
   la posición puede llegar tarde.
2. **Alcanza con la cantidad de movimiento; no se busca el ritmo.** El golpe se repite cada 1,9 s: buscar el ritmo pedía unos 4 s, y la
   diferencia entre picar y estar parado ya es grande.
3. **Espera 2,5 s en vez de 2 para decir «no pica».** Un clic de más corta la minería.

## Choques con el diseño

| # | Diseño | Realidad | Propuesta | Estado |
|---|---|---|---|---|
| 1 | Buscar el golpe periódico a ~12 fps | Alcanza con la cantidad de movimiento | Dejarlo así | Pendiente |

## Lo que necesito de Mateo
La prueba de abajo.

## Sin comprobar
- **Un clic que no arranca nada, en vivo:** en las pruebas arrancaron todos. Está probado con el juego falso y con los tramos parado de los videos.
- **Un mob pegado al personaje cuenta como movimiento** (visto en la prueba de Diamante). Si justo ahí el clic no arrancara, pasaría
  por golpe y se daría cuenta recién al minuto.
- **Otro jugador picando pegado al personaje:** si entra en la caja, puede parecer que pica uno. Anotado para las pruebas reales.
- **Caminar varios segundos hacia la roca:** en los videos solo hay un paso corto después del primer clic. En vivo caminó 3 unidades; más lejos está probado solo con el juego falso.
- **Solo con la cámara desde arriba.**

## Cómo validarlo
1. **Picando:** parado al lado de una veta, cámara desde arriba, modo 7. En `eventos.csv` tiene que salir `confirmar` con `golpea`
   después de cada clic, y ningún clic de más.
2. **Caminando:** igual, pero arrancando a unos pasos de la roca, con la roca a menos de 200 px del personaje. Tiene que caminar, no
   hacer otro clic en el camino y dar `golpea` al llegar.

## Probado por Mateo en el juego
12/12, CH6, sin otros jugadores. Las ubicó Mateo y las lanzó Claude Code.

| | Diamante, 13:38:54 a 13:47:57 | Cristal, 13:50:48 a 13:52:13 |
|---|---|---|
| Clics, y cuántos vio golpear | 26 de 26 | 4 de 4 |
| Satisfactorios / fallados | 7 / 18 | 1 / 2 |
| Minerales levantados | 7 | 1 |
| Clics de más, «Minería finalizada» | 0 | 0 |
| `golpe` medido (umbral 0,025) | 0,048 a 0,128 | 0,076 a 0,087 |
| Cuánto tardó en verlo | 1,1 a 1,7 s | 1,1 a 1,2 s |

- **Caminó:** en la de Diamante arrancó a unos pasos, fue de (153, 893) a (153, 896) y no hizo clics en el camino. `fondo_max` dio 0,452.
- **Las lecturas más altas (0,128 y 0,100) coinciden con un mob pegado al personaje,** visto en el video.
- **El diamante sale como «Recibido Piedra Diamante»,** no «Recibido Mineral de …». `vetas.csv` de esa corrida dice 0 recolecciones por eso.
  Arreglado en `7e821c3` (370 passed).

**Tercera prueba: Lágrima de Cielo con otro personaje picando pegado** (12/12, 14:13:39 a 14:22:59, CH6, en (121, 850), otra PC y
otro personaje, en grupo con el vecino). Lo ubicó Mateo, atrás del otro; lo lanzó Claude Code.

| | |
|---|---|
| Clics, y cuántos vio golpear | 25 de 25, sin clics de más ni «Minería finalizada» |
| Satisfactorios / fallados | 8 / 16, y el último «Nada para extraer» |
| Minerales levantados | 7; el octavo salió como «<compañero> recibe Mineral Lágrima de Cielo» |
| `golpe` medido | 0,145 a 0,211 (los más altos hasta ahora: en la caja entran los dos personajes) |
| Cuánto tardó en verlo | 1,1 a 1,4 s |

- **Reconoció la Lágrima en menos de 1 s.** Con el primer clic el personaje se corrió solo a un costado de la roca y picó a la par del otro.
- **Mineral ajeno:** 12 avisos «no es tuyo», anotados como `z_bloqueada_ajeno`. No dispararon nada.
- **Se agotó la veta:** avisó y el modo se apagó solo.

Fallas encontradas, sin arreglar:
1. **El golpe del vecino pasa por propio.** Antes de lanzar, el personaje estuvo unos 18 s parado con el otro picando pegado: la caja dio
   0,025 a 0,052 por segundo, y el umbral es 0,025. Acá no molestó porque todos los clics arrancaron. Subir el umbral no alcanza:
   picando solo se midió desde 0,048.
2. **El chat que se desvanece se cuenta dos veces.** A las 14:21:53 la línea «satisfactoria» a medio apagar se leyó como nueva (`ajena`)
   y la de abajo, «Recibido», se contó otra vez. `vetas.csv` dice 8 recolecciones y fueron 7. No cambia lo que hace el bot.
3. **«<compañero> recibe …» no se reconoce** (sale `ajena`). Salió 1,4 s después de un «satisfactoria» propio, lo mismo que tarda un
   «Recibido»: parece que en grupo el mineral puede ir al otro. Visto una sola vez.

**La misma Lágrima desde esta PC** (12/12, 14:11:22 a 14:23:01, CH6, en (120, 850)): el otro personaje, picando al lado. Lo lanzó Mateo.

| | |
|---|---|
| Intentos empezados | 32, sin «Minería finalizada» |
| Satisfactorios / fallados | 4 / 27, y el último «Nada para extraer» |
| Minerales levantados | 4 |
| `golpe` medido | 0,025 a 0,246 |
| Mineral ajeno | 8 avisos, sin efecto |

Se agotó sola y el modo se apagó. La lectura de 0,025 queda justo en el umbral: no hay margen para subirlo.
