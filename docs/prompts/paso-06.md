# Paso 6 — Ir a la veta, inalcanzable y destrabe

**Objetivo:** BUSCAR + IR + PICAR. Diseño: secciones 4 y 5.

- BUSCAR: `puntos_verdes` descartando píxeles sueltos (contar vecinos, ignorar el borde), hover para leer el nombre,
  caché por posición, prioridad a Lágrima de Cielo.
- IR: reusá `core/camino.py` y `core/mapa.py` rescatados.
- Inalcanzable: compará con la **mejor distancia lograda**, no con la última; 20 s sin mejorar = inalcanzable. Común:
  se descarta. Lágrima: reintentar desde otro lado, sin abandonar.
- Destrabe en escalera, **sin ESC**. Ojo: en este cliente A/D **giran**, no desplazan de costado (lo dice
  `core/camino.py`). Adaptá la idea de W, A, D, S a eso (por ejemplo: S, girar ~90°, W) y proponémelo antes de fijarlo.
- Logueá cada intento de destrabe y el tiempo elegir→llegar.

**Validación:** tests en verde. **Se puede probar en el juego:** desde lejos de una veta, activá el modo 7 y mirá en
`eventos.csv` cuánto tarda en llegar y si se destraba.

Commit, informe y pará.
