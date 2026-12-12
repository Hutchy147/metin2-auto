# Paso 2 — Chat: clasificar solo la línea nueva

Fecha: 12/12/2026. Commit: `0febbf0`. Prompt: `docs/prompts/paso-02.md`, con `notas-para-paso-02.md` aplicadas.

## Resultado
`core/chat.py` devuelve solo las líneas que entraron, con su clase por texto. Probado en el juego el 12/12; falta saber si el Z corta la minería.

## Qué se tocó

| Archivo | Qué cambió | Por qué |
|---|---|---|
| `core/chat.py` | Reescrito: `leer_lineas`, `clasificar` y la clase `LectorChat` | Sección 7.2 del diseño |
| `core_templates/chat/` | Entran `finalizada.png` y `no_es_tuyo.png`; sale `online.png` | Sacadas de `vetas/chat_nuevo`; «está online» ahora es `ajena` |
| `tools/ver_chat.py` | Nuevo | Ver en vivo cada línea nueva con hora y clase |
| `tests/test_chat.py`, `tests/fixtures/chat/lineas/` | Reescrito; 16 líneas reales recortadas, sin nombres de jugadores | Casos reales |
| `.gitignore` | `vetas/ver_chat/` | Ahí guarda `ver_chat` las ajenas |

## Qué no se tocó
- Pesca, autocaza y panel. Nada usa `core/chat.py` todavía; el modo 7 no existe.
- `tools/capturar_linea_chat.py` no se hizo: el prompt lo pedía solo si faltaban plantillas, y estaban todas.
- Se borraron de `chat.py` `buscar`, `marcar`, `nuevo`, `cambio`, `crecio` y `recorte`: no los usaba nadie y son la lógica con el defecto.

## Tests
`.venv\Scripts\python.exe -m pytest -q`: **288 passed** (antes 263). Son 26 de chat; el único que había, sobre `crecio`, se reemplazó.
- El caso del bug: chat lleno, «falló» viejo a la vista y entra «Recibido» → `recibido`.
- Resultado y puntos juntos, línea repetida, chat de otros en el medio, abrir el chat, línea que se apaga, cartel que tapa.
- Las 105 capturas reales: 63 fallo, 74 puntos, 12 nada, 10 finalizada, 8 satisfactoria, 8 recibido, 2 no_es_tuyo y 6 ajenas
  (3 textos distintos: dos «está online» y el aviso de grupo). Ese test se saltea donde no están las capturas.

## Decisiones tomadas
1. **Devuelve una lista, no una línea.** «Falló» o «satisfactoria» queda arriba y la de los puntos abajo, y aparecen juntas en la
   misma captura. Con solo la de abajo se perdería el resultado.
2. **Compara la lista de líneas con la del cuadro anterior, sin mirar la altura.** El chat de otros jugadores (otro color) puede
   quedar debajo de la línea nuestra, así que «la de abajo» no siempre es la del sistema.
3. **La igualdad es exacta.** Entre «(585/12.000)» y «(586/12.000)» cambian pocos píxeles y son dos intentos distintos.
4. **Líneas tapadas.** En 5 capturas el cartel «¡Ir!» tapa el principio del texto; se clasifican por lo que queda a la vista.
   «La minería falló.» queda tapada entera: ahí solo se ve la de los puntos.
5. **«Recibido Mineral …»** usa una sola plantilla para todos los minerales (probada con Lágrima de Cielo, Ébano y Oro Blanco).
6. **Las ajenas** van a `Diario.caso` una vez por texto, solo el renglón.

## Choques con el diseño

| # | Diseño | Realidad | Propuesta | Estado |
|---|---|---|---|---|
| 1 | «Recortar solo la línea de abajo» | Pueden entrar dos juntas y otra de otro color debajo | Lista de líneas nuevas | Aplicado; a revisar |
| 2 | «Recibido Mineral …» (rojo de sistema) | Es el mismo rosa que las demás | Corregir el texto del diseño | Pendiente |

## Dato para el paso 3: qué dispara «Minería finalizada»
En 5 de las 10 capturas con esa línea hay otra captura **un segundo antes**, con la línea que la precedió: 3 veces «Recibido Mineral …»,
1 «falló» con puntos y 1 ajena. Coincide con la hipótesis del diseño: el bot viejo tomaba cualquier texto nuevo como resultado,
hacía clic y ese clic cortaba la minería. No está probado: tampoco se descarta que la corte el Z. Se separa en el juego minando a
mano: juntar con Z mientras se mina, sin hacer clic, y ver si sale.

## Lo que necesito de Mateo
La prueba de abajo ya está hecha. Falta una: apretar Z mientras pica, sin hacer clic, anotando la hora. Si aparece el cartel «¡Ir!», conviene cerrarlo.

## Sin comprobar
- Cómo se apaga una línea en el juego: el test supone que se funde con el fondo.
- Límite conocido: si todo el chat visible son líneas idénticas y entra otra igual, no se nota. La de los puntos lleva número y lo evita.

## Cómo validarlo
1. Tests: el comando de arriba.
2. En el juego, a 800×600 y sin taparlo con la consola: `.venv\Scripts\python.exe -m tools.ver_chat`.
3. Minar a mano. Cada mensaje tiene que salir una sola vez: `fallo` o `satisfactoria` con `puntos`, `recibido` al juntar,
   `nada` al agotarse y `finalizada` si se corta.

## Probado por Mateo en el juego
12/12/2026, Templo Hwang, 800×600, minando a mano con `tools/ver_chat.py` prendido. Registro completo:

```
12:04:25 fallo, puntos
12:04:36 finalizada
12:04:43 finalizada
12:05:16 fallo, puntos
12:05:34 fallo, puntos
12:05:55 satisfactoria, puntos
12:06:16 recibido
12:06:44 fallo, puntos
```

Mateo contó lo que hizo sin horas; el visor no registra teclas ni clics. La correspondencia es deducida.

| Lo que contó Mateo | Registro | ¿Coincide? |
|---|---|---|
| Minería exitosa | 1 `satisfactoria` con `puntos` | Sí |
| Minería fallada | 4 `fallo`, cada uno con `puntos` | Sí; no dijo cuántas |
| Un clic con el que salió el cartel de que se cortaba, y un clic afuera que la cortó | 2 `finalizada`, a 7 s una de otra | Sí; no se sabe cuál es cuál |
| «Varios clics» y «2 clics arriba» | Sin otra línea | No se puede comparar: no hay horas ni se sabe si estaba picando |
| Z para juntar el mineral | 1 `recibido`, 21 s después de `satisfactoria` | Sí |
| Drop con nombre, nombre que se va, mouse por encima | Nada | Esperado: no escriben en el chat |

**Qué queda confirmado**
- El lector anda contra el juego en vivo. Resultado y puntos entraron juntos las 5 veces y no hubo `ajena`.
- **Un clic puede cortar la minería:** Mateo vio que el clic afuera la cortó, y las dos `finalizada` son de clics según su relato.

**Qué no queda confirmado**
- **Si la corta el Z.** Después de `recibido` no salió `finalizada`, pero no sabemos si en ese momento estaba picando. El
  resultado siguiente llegó 28 s después del Z, y entre resultados seguidos hubo 18 y 21 s: quizá volvió a picar después de juntar.
- Si un segundo clic sobre la misma veta la corta siempre, a veces o nunca.
- `nada`, `no_es_tuyo` y `ajena` no aparecieron en vivo; siguen probadas solo con capturas.
- Que no se haya perdido ninguna línea: no hay video para contrastar.

**Para el paso 3:** mientras se pica, no hacer clics de más. El diseño no cambia: `finalizada` vuelve a picar y guarda los 3 s
anteriores (clics y Z), y ese registro va a separar las dos causas.
