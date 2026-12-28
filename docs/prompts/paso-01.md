# Paso 1 — Rescatar detectores, mapa y navegación del tag

**Objetivo:** traer de `mineria-hasta-2026-12-11` lo que funcionaba, sin la lógica vieja de minar.

Rescatá, con sus tests y plantillas (`core_templates/`), solo lo necesario:
- `core/radar.py` (`puntos_verdes`), `core/posicion.py` (cartel x,y del minimapa con `posicion_digitos.npz`).
- `core/chat.py` tal cual (el paso 2 lo rehace).
- De `core/minado.py`, solo las funciones de detección: `buscar_veta`, `buscar_roca`, `buscar_roca_cerca`,
  `candidatas_roca`, `leer_nombre`, `confirma_nombre` y lo que usen (`vista`, etc.). Ponelas en un módulo nuevo
  `core/vetas.py`. **No** traigas la clase `Minero` vieja.
- `core/mapa.py` y `core/camino.py` (grilla pisable/bloqueada y A*): son la base del mapa transitable del diseño.
  Traé también lo mínimo que necesiten (`rumbo`, `giro`, `filtro_pos`…).

No traigas: `sondeo`, `turno`, `canal`, `juez`, `obs`, `situacion`, `verificar_zonas`, `explorador`, ni `tools/` salvo
que algo rescatado lo necesite. Si algo rescatado arrastra uno de estos, decímelo antes de traerlo.

Antes de copiar, hacé una lista: archivo, para qué sirve en el diseño nuevo, de qué depende. Mostrámela.

**Validación:** `python -m pytest -q` en verde con los tests rescatados. Todavía no hay nada para probar en el juego.

Commit, informe y feedback en `docs/feedback/paso-01.md` (plantilla `docs/feedback/PLANTILLA.md`, más la tabla de
`docs/feedback/README.md`), con push a la rama. Después pará.
