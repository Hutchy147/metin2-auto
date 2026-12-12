# Paso 4 — Picar y minar al lado de la veta, con recolección en paralelo

Fecha: 12/12/2026. Commit: `2edd6be`. Prompt: `docs/prompts/paso-04.md`, con `notas-para-paso-04.md` aplicadas.

## Resultado
El modo 7 pica la veta que está junto al personaje hasta que se agota, aprieta Z todo el tiempo que mina, avisa y se apaga.
Tests en verde y probado en el juego el 12/12 con una veta completa. Falta que Mateo lo dé por validado.

## Qué se tocó

| Archivo | Qué cambió | Por qué |
|---|---|---|
| `core/minero.py` | Opción `al_lado`: arranca en PICAR y termina al dejar la veta. Busca la roca, la confirma por el cartel, aprieta Z y lee la posición | Objetivo del paso |
| `auto_m2/automatizador.py` | Modo `"7"` («Minar») y `_mineria_loop`, con vigía y guardia como pesca | Prompt |
| `auto_m2/vigia.py` | El aviso «no sube la EXP» no corre en Minar | Avisaría siempre |
| `.gitignore` | `vetas/mineria/` | Ahí quedan los registros |
| `tests/` | `test_minero_al_lado.py` nuevo; ajustes en `test_minero.py` y `test_automatizador.py` | |

## Qué no se tocó
- Pesca, autocaza y panel: sus bucles quedan igual.
- Confirmar si está picando de verdad (paso 5), buscar y caminar (paso 6), y las dos secciones del templo (5b).
- Del esquema viejo de recoger no quedaba nada: se sacó en el paso 3. `no_es_tuyo` solo se registra.

## Cómo pica
1. Mouse a la flecha del minimapa: lee la posición.
2. Busca bultos oscuros a menos de 200 px del personaje y pone el mouse encima de cada uno.
3. **Hace clic solo si se lee «Veta de …».** Después devuelve el mouse al minimapa.
4. Espera al chat, con una Z cada 0,4 s (±30 %). Con la línea de puntos vuelve al punto 2, empezando por el mismo lugar.
5. Con «Nada para extraer» termina, avisa y apaga el modo.

## Tests
`.venv\Scripts\python.exe -m pytest -q`: **363 passed** (antes 351). Los nuevos usan un juego falso que dibuja la roca, un bulto
que no es la veta, el cartel y el chat; el Minero los mira con sus lectores de verdad. Prueban, entre otras cosas:
- un clic por intento, siempre en la roca;
- «Recibido» en medio de una minería no hace clic;
- si algo corta la minería, vuelve a picar enseguida y guarda lo que hizo antes;
- el Z corre todo el tiempo que mina;
- sin foco no toca nada.

Cambió un test del paso 3: en los 3 s previos a un corte ahora aparecen también las Z automáticas.

## Decisiones tomadas
1. **Sin cartel no hay clic.** Un mob también es un bulto oscuro, y el clic lo atacaría.
2. **Pica la veta que esté al lado, sea del tipo que sea.** La ubicó Mateo a mano; la prioridad por tipo rige al elegir (paso 6).
3. **Si le pegan, lo anota y sigue picando:** no tiene a dónde ir. Se detecta por la vida que baja (`core/ataque.py`).
4. **Después de morir no retoma:** no sabe volver a la veta.
5. **Se guardan 30 sesiones** en `vetas/mineria/`, en vez de 8.
6. **Tiempos puestos por mí, en `Config`:** Z cada 0,4 s y 0,35 s de espera del cartel.

## Choques con el diseño

| # | Diseño | Realidad | Propuesta | Estado |
|---|---|---|---|---|
| 1 | «Que le peguen» interrumpe | Al lado de la veta no hay a dónde ir | Anotarlo y seguir; interrumpir desde el paso 6 | Pendiente |
| 2 | Medir cuánto duran las vetas | Las sesiones viejas se borran (quedan 30) | Juntar las filas en un archivo fijo | Pendiente |

## Lo que necesito de Mateo
La prueba de «Cómo validarlo».

## Sin comprobar
- Los casos con gente cerca y con Lágrima: pasaron a las pruebas reales (ver abajo).
- **El arreglo de la roca bajo un árbol, en vivo:** la segunda prueba lo usó y anduvo, pero esa veta estaba al sol.
- **La búsqueda de la roca, con pocas capturas:** en las 3 viejas miradas a ojo que tienen una veta al lado, salió primera. Dos son de
  la misma veta y todas tienen la cámara desde arriba. Con otra cámara no se miró.
- Hasta el paso 5 no sabe si está picando: si el clic no arranca nada, tarda alrededor de un minuto en darse cuenta. Ahí deja
  una veta común, o vuelve a picar si es Lágrima.

## Cómo validarlo
1. Cámara desde arriba y personaje pegado a una veta, con el pico puesto y sin mobs cerca.
2. Abrir `iniciar.bat`, volver a la ventana del juego y apretar **7**. No tocar mouse ni teclado. Se frena con **0**.
3. Tiene que verse: mouse a la roca, un clic, mouse al minimapa; ningún clic más hasta la línea de puntos, tampoco con «Recibido»;
   el mineral se levanta solo; al agotarse la veta, el modo se apaga.
4. Revisar `eventos.csv` y `vetas.csv` de la sesión en `vetas/mineria/`.

## Probado por Mateo en el juego
12/12, 13:00, Veta de Amatista en CH6, en (194, 784), sin gente alrededor. Mateo a las 13:04: «va bien, extrae, levanta el mineral
cuando sale exitoso y los clics van bien dirigidos».

**Lo que dice el registro** (13:00:28 a 13:08:54, hasta agotar la veta; lo lanzó Claude Code):
- 23 intentos con 23 clics: 7 satisfactorios, 15 fallados y el último «Nada para extraer».
- 7 de 7 minerales levantados, 1,7 a 1,9 s después de cada «satisfactoria». Ningún «Recibido» disparó un clic.
- Ningún «Minería finalizada». Al agotarse, avisó y se apagó solo.
- Cada intento tardó entre 12 y 30 s.

**Dos fallas que aparecieron, arregladas en `6702306`** (364 passed):
- **Tardó 5 s en encontrar la roca al arrancar.** Estaba a la sombra de un árbol y por brillo se confundía con las hojas. Ahora
  `candidatas_roca` prueba primero por color (lo oscuro que no es verde).
- **`vetas.csv` decía que la veta duró 0 s.** Ahora cuenta hasta el último mensaje del chat.

**Segunda prueba** (12/12, 13:13:34 a 13:20:27, Veta de Ébano en CH6, en (98, 834), con los dos arreglos):
- Reconoció la veta en menos de 1 s.
- 20 intentos con 20 clics: 3 satisfactorios y 17 fallados. 3 de 3 minerales levantados. Ningún «Minería finalizada».
- `vetas.csv` registró 398 s de duración.
- **La veta desapareció entre dos intentos, sin «Nada para extraer».** En el video se ve la roca con el cartel y 2 s después ya no está.
  El bot la buscó 15 s y terminó con `sin_picar`, sin hacer clic en los mobs que había cerca. Terminó bien, pero tarde y con un
  motivo que no dice lo que pasó. Propuesta: en el paso 6, con el punto del minimapa, darla por desaparecida a los 3 s.

**Fuera de la validación de este paso, por decisión de Mateo:** los casos con otros jugadores cerca y con una Lágrima. Quedan
anotados en `docs/mineria-logica.md`, sección 10, «Pendiente para las pruebas reales».
