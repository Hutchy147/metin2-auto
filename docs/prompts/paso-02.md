# Paso 2 — Chat: clasificar solo la línea nueva

**Objetivo:** que ningún mensaje se lea por texto viejo a la vista. Diseño: sección 7.2.

**Antes de empezar, leé `docs/feedback/notas-para-paso-02.md`:** trae lo que sale de la revisión del paso 1
(clasificar por texto y no por color, la clase nueva de «No puedes recoger…» y las 105 capturas que ya hay).

- Reescribí `core/chat.py` para que detecte cuándo entra una línea nueva, recorte **solo esa línea** (la de abajo,
  también con el chat lleno, cuando la línea nueva cae en la misma fila) y la clasifique contra plantillas en:
  `puntos`, `satisfactoria`, `fallo`, `recibido`, `nada`, `finalizada`, `no_es_tuyo`, `ajena`.
- `ajena` guarda el recorte en el diario para aprenderlo después.
- Si en `vetas/chat_nuevo` no están las plantillas de «Minería finalizada» o de «Recibido Mineral de Lágrima de Cielo», pedímelas, decime exactamente
  qué captura necesitás (zona, color) y armá una herramienta chica `tools/capturar_linea_chat.py` que guarde la línea
  de abajo del chat como plantilla cuando aprieto una tecla.
- Tests con capturas sintéticas, incluido **el caso del bug**: chat lleno, un «falló» viejo a la vista y entra un
  «Recibido» nuevo → tiene que dar `recibido`, nunca `fallo`.
- Agregá `tools/ver_chat.py`: lee la pantalla en vivo y escribe en consola cada línea nueva con su clase y la hora.

**Validación:** tests en verde. **Ya se puede probar en el juego:** abrí `tools/ver_chat.py`, miná a mano y fijate
que cada mensaje salga con la clase correcta, sobre todo «Recibido» y «Minería finalizada».

Commit, informe y feedback en `docs/feedback/paso-02.md` (plantilla `docs/feedback/PLANTILLA.md`, más la tabla de
`docs/feedback/README.md`), con push a la rama. Después pará.
