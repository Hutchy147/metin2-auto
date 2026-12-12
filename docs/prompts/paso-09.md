# Paso 9 — Mapa transitable que aprende

**Objetivo:** que el mapa se llene solo caminando. Diseño: sección 5.

- Cada posición leída marca su celda como pisable; una traba sin gente cerca marca bloqueada (ya lo hace `camino`;
  revisá que siga así).
- Guardar por mapa y recargar al iniciar.
- Una herramienta para ver el mapa aprendido como imagen.

**Validación:** tests en verde. **Se puede probar en el juego:** después de un rato minando, abrí la imagen del mapa
y fijate que las zonas pisadas y bloqueadas tengan sentido.

Commit, informe y feedback en `docs/feedback/paso-09.md` (plantilla `docs/feedback/PLANTILLA.md`, más la tabla de
`docs/feedback/README.md`), con push a la rama. Después pará.
