# Paso 4 — Picar y minar al lado de la veta, con recolección en paralelo

**Objetivo:** primer ciclo real. El personaje ya está parado al lado de la veta (lo ubico yo a mano). Diseño: 7.2 y 7.3.

**Antes de empezar, leé `docs/feedback/notas-para-paso-04.md`:** recoger ahora es solo spam de Z.

- PICAR: clic en la roca (con `buscar_roca`).
- MINAR: espera la línea nueva del chat. `puntos` = terminó el intento (antirrebote 5 s); `satisfactoria` o `fallo`
  dicen cómo salió; `nada` = se agotó; `finalizada` = volver a picar enseguida y loguear qué hizo el bot en los 3 s
  anteriores; `recibido` solo se cuenta en el log y **nunca** dispara otro clic; `no_es_tuyo` solo se registra
  como `z_bloqueada_ajeno`.
- Tiempo mínimo de minado: un resultado en los primeros segundos después del clic no dispara otro clic (valor en Config).
- Recolección: spam de Z constante mientras mina (intervalo en Config), como el bot de farmeo. Nada más: sin clic
  sobre el mineral, sin detectar el mineral en el piso, sin confirmar ni avisar si no se levanta.
- Cablealo como `_mineria_loop` en `auto_m2/automatizador.py`, modo `"7"`, con vigía y guardia como pesca. Arranca
  desde PICAR (sin buscar ni caminar).
- Tests con un juego falso como `tests/test_minado.py` del tag, incluidos: «Recibido» en medio de una minería no corta;
  «Minería finalizada» vuelve a picar; el Z sigue corriendo mientras mina y nunca hace clic.

**Validación:** tests en verde. **Ya se puede probar en el juego:** parate al lado de una veta, activá el modo 7 y
mirá que no corte la minería cuando sale «Recibido», que levante el mineral y que se vea en `eventos.csv`.

Commit, informe y feedback en `docs/feedback/paso-04.md` (plantilla `docs/feedback/PLANTILLA.md`, más la tabla de
`docs/feedback/README.md`), con push a la rama. Después pará.
