# Paso 5 — Confirmar inicio

Fecha: 12/12/2026. Commit: `de95758`. Prompt: `docs/prompts/paso-05.md`. Mateo validó el paso 4 el 12/12.

## Resultado
Después de cada clic, el bot mira entre 1 y 2,5 s si el personaje está picando, caminando o parado, y decide. Reconoce bien los 43
clics de las dos pruebas del paso 4, pasados por el código desde los videos. **Todavía no se probó en vivo.**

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
- **En vivo, nada todavía.**
- **Otro jugador picando pegado al personaje:** si entra en la caja, puede parecer que pica uno. Anotado para las pruebas reales.
- **Caminar varios segundos hacia la roca:** en los videos solo hay un paso corto después del primer clic. Lo demás está probado con el juego falso.
- **Solo con la cámara desde arriba.**

## Cómo validarlo
1. **Picando:** parado al lado de una veta, cámara desde arriba, modo 7. En `eventos.csv` tiene que salir `confirmar` con `golpea`
   después de cada clic, y ningún clic de más.
2. **Caminando:** igual, pero arrancando a unos pasos de la roca, con la roca a menos de 200 px del personaje. Tiene que caminar, no
   hacer otro clic en el camino y dar `golpea` al llegar.

## Probado por Mateo en el juego
_(Pendiente.)_
