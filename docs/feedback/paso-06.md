# Paso 6 — Ir a la veta, inalcanzable y destrabe

Fecha: 12/12/2026. Commit: el de este archivo. Prompt: `docs/prompts/paso-06.md`. Mateo validó el paso 5 el 12/12.

## Resultado
El bot busca vetas en el minimapa, lee su nombre, va caminando, las pica y sigue con la próxima; sin vetas, espera en el punto medio.
**Probado solo con un templo simulado: falta la prueba en el juego.** Falta también **cruzar el acantilado**: depende del paso 5b,
que espera el ok de Mateo sobre la línea. Hasta entonces el bot se queda en la sección donde arrancó.

## Qué se tocó

| Archivo | Qué cambió | Por qué |
|---|---|---|
| `core/caminante.py` (nuevo) | Calibrar, elegir dónde pararse, distancia por la ruta, destrabe W, A, D, S, línea provisional | Objetivo del paso |
| `core/minero.py` | Lectura del minimapa y de los nombres, `_viajar`, punto medio, Lágrima desde otro lado | Objetivo del paso |
| `core/camino.py` | Cuatro arreglos y dos enganches (abajo) | Errores que aparecieron al simular |
| `auto_m2/automatizador.py` | El modo 7 arranca buscando. `mineria.al_lado: true` en `config.json` deja el modo de los pasos 4 y 5 | Cableado |
| `tests/test_minero_camina.py` (nuevo) | 26 tests con el mapa real | |

## Qué no se tocó
Pesca, autocaza, panel y `mapas/templo_hwang.json` (lo aprendido caminando queda en memoria: guardarlo es del paso 9). Contar gente y
elegir otro lugar alrededor de la roca siguen vacíos (pasos 7 y 8). Después de revivir, el modo 7 no se retoma solo.

## Cómo funciona
- **Buscar:** un punto verde que sigue ahí 0,5 s se lee pasando el mouse, una sola vez; si no se lee, prueba 3 veces y guarda una foto.
- **Mientras camina** sigue leyendo chat, minimapa e interrupciones. Frena si aparece un punto nuevo (puede ser una Lágrima), si la veta
  desaparece o si no mejora la mejor distancia en 20 s.
- **En el punto medio** espera con el mouse lejos del minimapa, porque el cartel de la posición tapa los puntos de la izquierda.
- **Lágrima inalcanzable:** reintenta desde otro lado, un cuarto de vuelta por vez. La común se descarta 2 min.

En `eventos.csv`: `veta_identificada`, `veta_sin_nombre`, `calibracion`, `camino` (cómo terminó y cuánto tardó), `llegada`
(`elegir_llegar`), `destrabe` (tecla, cuánto se movió y cuánto giró la vista) y `otra_seccion`.

## Arreglos en la caminata rescatada
1. **Desaprendía a girar.** Un giro de 140° se corta a 1,6 s, y el bot lo tomaba como que giraba más lento: terminaba dando vueltas.
2. **Daba la vuelta** si el primer punto de la ruta estaba a menos de un paso.
3. **Muy desviado, corregía andando** en un círculo de unas 15 unidades. Ahora frena y se orienta.
4. **Quedaba sin rutas** si lo empujaban adentro de una zona dibujada que ya había pisado.

Además, calibrar caminaba unas 25 unidades a ciegas y en la simulación bajó por la escalera. Ahora cada tramo es corto y se desanda con S.

## Tests
`.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider`: **397 passed** (antes 370). Ninguno quitado; los dos del cableado usan ahora `al_lado: true`.

Además, 60 viajes simulados entre celdas pisadas al azar de la sección de arriba: llegó en los 60, sin cruzar la línea, con una mediana de
18 s desde que se prende hasta que pica (máximo 32 s), con la calibración incluida. El simulador supone las teclas como las describió Mateo, sin mobs ni
demoras del cartel: el tiempo real sale de la prueba.

## Decisiones tomadas
1. **No cruza el acantilado hasta el 5b.** La línea provisional sale de `marca_7`, `marca_6` y `acantilado_oeste`. Una veta del otro
   lado queda anotada como `otra_seccion` y no se elige.
2. **Se para a 5 unidades de la veta, con 4 de tolerancia.** El clic en la roca hace el resto.
3. **La distancia se mide por la ruta,** no en línea recta: un rodeo se aleja antes de acercarse.
4. **`mineria.tipos_extra` en `config.json`:** otros tipos, solo para pruebas. Está en «cristal» en esta PC; hay que vaciarlo al terminar.

## Choques con el diseño

| # | Diseño | Realidad | Propuesta | Estado |
|---|---|---|---|---|
| 1 | El 5b va antes que el 6 | Mateo pidió el 6 para aprovechar la veta | Cruzar por la escalera cuando esté el 5b | Pendiente |
| 2 | Avisar si el código rescatado gira con A/D | Hay dos modos. El que se usa gira solo con Q/E; el otro y `liberar` giran con A/D, y acá no se usan | No tocarlos. El evento `destrabe` mide si A/D giran | Pendiente |

## Lo que necesito de Mateo
1. La prueba de abajo.
2. Para el 5b: dónde terminan los extremos del acantilado, y el ok sobre la línea dibujada.

## Sin comprobar
- Todo lo que depende del juego: tiempos reales, calibración por imagen, si el mob que se cruza lo frena, y qué hacen A, D y S.
- **Si le pegan, deja la veta 2 min y no se mueve mientras dura** (regla del paso 3). Caminando entre mobs puede frenarlo seguido. No pasó
  en ninguna de las corridas registradas.
- Arrancar pegado a una veta: la flecha tapa su punto y no la ve hasta alejarse.

## Cómo validarlo
1. Personaje **arriba del acantilado**, en un lugar despejado, a 30 unidades o más de una veta, cámara desde arriba.
2. Modo 7, sin tocar el mouse. Da unos pasos adelante y atrás (calibra), pasa el mouse por el punto verde, camina y pica.
3. En `eventos.csv`: `llegada` con `elegir_llegar`, y los `destrabe` si hubo.

## Para seguir en otra PC
- **Dónde quedó:** código y tests listos, sin probar en el juego. Lo próximo es la prueba de arriba; después, el 5b.
- **`config.json` no está en el repo.** En la otra PC hay que armarlo: `"control": {"activo": true}` para las órdenes por archivo y, solo para
  probar con Cristal, `"mineria": {"tipos_extra": "cristal"}`.
- Tampoco están en el repo los registros (`vetas/mineria/`), los videos ni el modelo del detector.
- **Con otro personaje, revisar primero que lea la posición:** el cartel lleva el nombre, y las lecturas se midieron con el de esta PC. Si en 10 s no la lee, avisa y guarda una foto `sin_posicion`.
- Comparar los umbrales del golpe (paso 5) con los primeros `confirmar`: se midieron con este personaje y su pico.

## Cambios después de la primera prueba (12/12, en la otra PC)

| Qué | Por qué |
|---|---|
| `parada` 5 → 3, `llegada` 4 → 1,5, `radio_roca` 200 → 320 | Frenaba a 8 u: la roca quedaba a unos 260 px, fuera del radio, y su cartel (y≈34) en la franja y 0 a 52 que `vista.HUD` tapa. Mateo pidió llegar bien pegado |
| `_buscar_roca` prueba primero el bulto que cae a la distancia de la veta (`px_por_unidad` = 31) | Probaba del más cercano al más lejano, y los mobs estaban antes que la roca |
| `mineria.por_escalera` (apagado por defecto): cruza el acantilado por la escalera | Mateo lo pidió para ir a un Diamante de abajo. Hasta la cabeza o el pie con la ruta de siempre, la escalera derecho, y otra ruta |

Tests: **404 passed, 1 skipped** (el de las capturas que están solo en la PC principal). Son 8 nuevos. Además, 40 viajes simulados entre
secciones con paredes en el acantilado y en las barandas: los 31 con la veta a la vista del punto medio llegaron y cruzaron solo por la
escalera; en los otros 9 la veta quedaba fuera del minimapa y esperó en el medio.

**El paso 5b sigue pendiente:** la línea es la provisional y Mateo todavía no vio el dibujo.

## Probado por Mateo en el juego
12/12, CH6, con otro personaje. Las vetas las eligió el bot; lo lanzó Claude Code. `tipos_extra: cristal` solo para esta prueba.

| Viaje | Ruta | Elegir → llegar | Frenó a | ¿Picó? |
|---|---|---|---|---|
| 1. Cristal (204, 817) | 37 u | 15,6 s | 8 u | No: `sin_roca` |
| 2. Cristal, desde el medio, con radio 320 | 70 u | 26,4 s | 8 u | No: `sin_roca`, por el cartel |
| 3. Cristal, con `parada` 4 y `llegada` 2 | 77 u | 22,3 s | 6 u | Sí |
| 4. Diamante (193, 900), abajo; Mateo lo bajó a mano | 30 u | 14,9 s | 4 u | Sí, al primer clic |
| 5. Diamante (230, 827), **subiendo la escalera solo** | 13 u + escalera + 78 u | 36,8 s | 4 u | Sí, al primer clic |

- **Calibración:** 7,2 a 7,4 s en todos.
- **Diamante de abajo:** agotado en 4 min, 3 satisfactorios y 3 minerales levantados. `vetas.csv` le pone `fin` = `desaparecio`, aunque salió «Nada para extraer».
- **La escalera, subiendo:** se trabó dos veces arriba, en (162, 867), contra un grupo de mobs, y salió las dos con el destrabe.
- **Bajar la escalera solo:** ver la segunda tanda.
- **A también gira la vista:** en los 3 destrabes que salieron con A, movió 3 a 4 u y giró 28° a 29°. La W no lo movió ninguna de las 3 veces.

Sin arreglar:
1. ~~Lee mal la posición cada tanto, un 6 leído como 8~~: arreglado en la segunda tanda.
2. Las tres fallas de la tercera prueba del paso 5.

### Segunda tanda: dos vetas más, CH5, 12/12
Pedido de Mateo: dos vetas de cualquier tipo saliendo del medio, para juntar registros. El Cristal salió encadenado, sin pasar por el medio.

| | Lágrima (92, 833) | Amatista (211, 821) | Cristal (178, 880), abajo |
|---|---|---|---|
| Distancia | 69 u | 59 u | 66 u |
| Elegir → llegar | 23,9 s | 33,9 s | 42,2 s |
| De eso, calibrar | 7,4 s | 10,6 s | no hizo falta |
| Frenó a | 4 u | 4 u | 3 u |
| Primer clic | pica | pica | pica |
| Destrabes en la ida | 0 | 0 | 0 |
| Rutas rehechas | 0 | 1 | 2 |
| Escalera | no | no | **la bajó solo** |
| Clics que pican | 29 de 29 | 27 de 27 | 13 de 13 |
| Satisfactorios / fallados | 8 / 20 | 8 / 18 | 6 / 6 |
| Minerales levantados | 10 (2 eran de otro jugador, ya liberados) | 8 | 6 |
| Fin | agotada | agotada | **la abandonó viva** (`sin_picar`) |
| Vuelta al medio | 16,9 s | siguió al Cristal | **no pudo**; lo frenó Claude Code |

El segundo Diamante de la primera tanda terminó agotado: 19 clics, 3 satisfactorios, 3 minerales, y volvió al medio en 32,9 s.

- **Carruseles:** las vetas de adentro (`marca_8`, `marca_9`) se ignoran, por decisión de Mateo: el techo las tapa. Salió un Ébano en (131, 824).
- **Arreglado, sin probar todavía en el juego** (sí con los cuadros de estas fallas):
  1. Un mob parado sobre la roca: el bulto era de los dos y salía siempre el cartel del mob. Ahora busca el aro naranja de la veta elegida
     (`vetas.aros`) y prueba alrededor.
  2. Un 6 leído como 8: estaba en (164, 886), al pie de la escalera, y leyó (184, 886) casi un segundo. Vio una veta que no existía y cortó el
     viaje. Ahora un 8 con el trazo del 6 no vale como lectura. En 9545 cuadros del video, ningún salto.
  3. Al costado de la baranda (X 165 a 169) se creía en la escalera y subía contra la pared. Ver «La escalera, con las medidas de Mateo».
- **Sin arreglar:** las tres rutas rehechas fueron por rozar `marca_8`, el carrusel del este; y calibrando se metió una vez en `sifon_izq`.
- `tipos_extra` ya se sacó de `config.json`.

### La escalera, con las medidas de Mateo (12/12)
Las dictó y las grabó con OBS; leídas del video, coinciden: arriba (160, 868), barandas en X 158 y 163, pie (160, 883). El bot iba por X 162,
casi contra una baranda.

- **Cómo cruza ahora:** se para en el medio de una punta, (160,5, 860) o (160,5, 886), gira parado hasta apuntar a la otra y recién ahí camina,
  sin la deriva de las rutas largas.
- **Si hay alguien parado:** un paso atrás y uno corto al costado con más lugar, sin pasar las barandas; a las dos veces, el otro costado.
- **Si quedó afuera de las barandas:** vuelve a la punta y entra de nuevo.
- **Otro error corregido:** si la vuelta al medio fallaba una vez, cada 30 s la daba por imposible sin intentar caminar.
- **Simulado:** 120 de 120 cruces, en los dos sentidos y con alguien parado en cuatro lugares; 31 de 40 viajes al azar, y en los otros 9 la
  veta queda fuera del minimapa y espera en el medio. **Falta probarlo en el juego.**

### Pendiente: veta pegada al personaje
La vio Mateo el 12/12 a las 18:44, CH5: un Oro Blanco a unas 6 u. El bot estaba cerrado, así que no hay registro; quedó la captura.

- **En esa captura el radar ve el punto**, en (734, 70), tocando la flecha. Pero la flecha lo tapa según el lado: pintando el punto en 60 cuadros
  reales, lo ve el 44 a 62 % de las veces hasta las 4 u, 89 % a 6 u y 97 % a 10 u.
- **Sin ver:** si el cartel se lee bien con el mouse tan cerca de la flecha, donde también sale el de la posición.
- **Propuesta:** esperando en el medio, buscar también en la pantalla. La roca ya sale entre los candidatos de `vetas.candidatas_roca`; a los bultos que
  no se mueven en 3 s se les pasa el mouse, y si sale «Veta de…» se anota como veta nueva y se elige por prioridad como cualquier otra.

### La escalera en el juego, con las medidas nuevas (12/12, 18:51, CH5)
Pedido de Mateo, sin veta: un guion usó el mismo `Caminante` del bot, desde (160, 845). Los 4 cruces llegaron al primer intento. El tiempo incluye
ir hasta la punta y acomodarse; calibrar llevó 6,8 s, aparte.

| | Tiempo total | Sobre la escalera | X | Trabas |
|---|---|---|---|---|
| 1. Bajar | 11,5 s | 2,5 s | 159 a 160 | 0 |
| 2. Subir, viniendo del este | 25,5 s | 7,1 s | 157 a 159 | 1: de frente contra la punta de la baranda oeste, en (157, 880) |
| 3. Bajar, viniendo del oeste | 22,2 s | 2,1 s | 159 a 160 | 0 |
| 4. Subir, viniendo del oeste | 22,4 s | 6,9 s | 160 a 163 | 1: mobs en el descanso de arriba, en (162, 867) |

- De las dos trabas salió con un paso atrás y uno al costado.
- Al costado abajo, la primera vez, lo frenaron los mobs del pie: 13,7 s trabado y llegó en el segundo intento.
- **Para mejorar:** subiendo arranca torcido. El cruce 2 salió de (160, 885) y a las 5 u ya estaba en X 157: el rumbo queda mal medido después de los
  pasitos con que se acomoda en la punta.
- Video: `escalera_20261212_185059.mkv`.

### Punto 1: apuntar mejor antes de subir (12/12, 19:31, CH5)
Cinco bajadas y cinco subidas seguidas, viniendo de los dos lados: **10 de 10 al primer intento y ninguna tocó las barandas** (X 159 a 163).

| | Antes | Ahora |
|---|---|---|
| Subir, viaje entero | 18 a 64 s | 15,6 a 18,7 s |
| Salidas de las barandas | 2 de 5 subidas | 0 |

Las 10 frenadas revisadas en el video fueron contra mobs o jugadores parados en el paso, y salió de todas. Las causas, tres:
1. **Los pasitos del final estropeaban el rumbo:** la posición viene en enteros y con 1 o 2 u el ángulo sale hasta 45° mal. Ahora pesan según lo que avanzó.
2. **La tasa de giro se aprendía de un paso corto** y pasaba de 50 a 30 °/s. Con la tasa medida por imagen ya no se toca.
3. **El giro por imagen daba 0° con el inventario abierto:** se enganchaba de la ventana, que no gira. Ahora lo que queda fijo no cuenta. En 5 minutos
   de video el rumbo por imagen se corrió menos de 10°, y con él se mide cada giro hecho parado.

También: en (163, 886) el 6 de la posición sale siempre con otra forma; rechazarlo dejaba al bot sin posición. Ahora se lee como 6.
