# Notas para el paso 3 (revisión del feedback del paso 2)

El paso 2 queda bien: `core/chat.py` devuelve solo las líneas que entraron, clasifica por texto, tiene la clase
`no_es_tuyo`, el caso del bug está probado y las 105 capturas reales dan la clase correcta. No tocó pesca ni autocaza.
Se puede seguir con el paso 3.

## Ya corregido en el diseño (sección 7.2)

- El lector devuelve una **lista** de líneas nuevas por cuadro, no una sola línea. Aceptado.
- «Recibido Mineral …» no es rojo: es el mismo rosa que el resto.
- Fila nueva para `no_es_tuyo` y las plantillas figuran como completas.

## Lo que el paso 3 tiene que tener en cuenta

1. **El Minero consume la lista de `LectorChat`, en orden.** Si en un cuadro entran resultado y puntos juntos, se
   procesan las dos; el orden de la lista es el de arriba hacia abajo. Tests con dos líneas en el mismo cuadro.
2. **«Minería finalizada» todavía no tiene causa probada.** En el esqueleto dejá su transición como dice la tabla
   (volver a picar y guardar el contexto de los 3 s anteriores en el diario), sin suponer qué la dispara. Mateo la
   va a probar en el juego con `tools/ver_chat.py`; lo que salga se suma al feedback del paso 2.
3. **Avisos:** Mateo todavía no decidió lo de Telegram. No lo implementes: los avisos salen por la función
   inyectada `evento` (y `caso` con foto en el diario), así sirve tanto si después se usa `vigia.avisar` como otra
   cosa. Donde el diseño dice «por Telegram», dejá un TODO que lo nombre.
4. **Capturas sin datos de los personajes:** regla nueva en `00-general.md`. Las fotos del diario quedan en
   `vetas/sesiones/` (ignorado por git) y no se suben; si armás capturas de test, tapá nombre y gremio antes del
   commit.
5. Sigue pendiente de Mateo (no aplicar): reentrenar la clase jugador del detector (antes del paso 7) y las teclas de
   marcha (paso 6).
