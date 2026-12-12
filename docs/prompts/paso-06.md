# Paso 6 — Ir a la veta, inalcanzable y destrabe

**Objetivo:** BUSCAR + IR + PICAR. Diseño: secciones 4 y 5.

- BUSCAR: `puntos_verdes` descartando píxeles sueltos (contar vecinos, ignorar el borde), hover para leer el nombre,
  caché por posición, prioridad a Lágrima de Cielo.
- Punto medio (diseño, sección 4): completá `_caminar_al_medio` para ir a `punto_base` (161, 849). La decisión de cuándo ir ya está en `core/minero.py`. En el tag, mirá `volver_a_base` y
  `pasar_escalera` de `auto_m2/automatizador.py`.
- Dos secciones: todo camino, a la veta o al punto medio, sale de los tramos del paso 5b. El acantilado solo se cruza por la escalera.
- IR: reusá `core/camino.py` y `core/mapa.py` rescatados.
- Inalcanzable: compará con la **mejor distancia lograda**, no con la última; 20 s sin mejorar = inalcanzable. Común:
  se descarta. Lágrima: reintentar desde otro lado, sin abandonar.
- Destrabe en escalera, **sin ESC**: W, A, D, S en ese orden. Teclas según Mateo: **W/S avanzan y retroceden, A/D
  mueven al personaje y Q/E giran la cámara.** El docstring de `core/camino.py` del tag dice que A/D giran: si el
  código rescatado gira con A/D, avisame y no lo cambies sin que lo confirmemos en el juego.
- Logueá cada intento de destrabe y el tiempo elegir→llegar.

**Validación:** tests en verde. **Se puede probar en el juego:** desde lejos de una veta, activá el modo 7 y mirá en
`eventos.csv` cuánto tarda en llegar y si se destraba.

Commit, informe y feedback en `docs/feedback/paso-06.md` (plantilla `docs/feedback/PLANTILLA.md`, más la tabla de
`docs/feedback/README.md`), con push a la rama. Después pará.
