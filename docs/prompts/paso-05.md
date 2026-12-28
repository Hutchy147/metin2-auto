# Paso 5 — Confirmar inicio

**Objetivo:** saber si está picando de verdad, porque no hay mensaje de inicio. Diseño: 7.1.

- En ~2 s: posición del minimapa leída dos veces a 0,5 s, y energía de movimiento en un recorte de ~90 px alrededor
  del personaje a ~12 fps buscando el golpe periódico.
- Tabla de decisiones del diseño: quieto + cerca + golpe → MINAR; acercándose → esperar hasta 6 s; quieto sin golpe →
  un clic más y después REUBICAR; quieto y lejos → REUBICAR.
- Umbrales en Config. Antes de fijarlos, si en esta PC hay sesiones viejas con eventos `anim`, usalas para proponer
  valores y mostrámelos.
- Logueá cada decisión con los valores medidos, para ajustar.

**Validación:** tests en verde. **Se puede probar en el juego:** al lado de la veta, con otro personaje en el medio o
sin él, mirá que el log diga bien si empezó o no.

Commit, informe y feedback en `docs/feedback/paso-05.md` (plantilla `docs/feedback/PLANTILLA.md`, más la tabla de
`docs/feedback/README.md`), con push a la rama. Después pará.
