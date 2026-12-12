# Paso 7 — Evaluar la veta al llegar

**Objetivo:** EVALUAR + vetas descartadas. Diseño: sección 6.

- Cámara cenital y alejada al llegar, con la veta al centro.
- Máscara de interfaz: tapar con negro los rectángulos fijos de la UI a 800×600 antes de detectar, y no hacer clic
  nunca dentro de ellos (función única, usada por todo el bot).
- Confirmar antes del clic: con el mouse sobre la roca, esperar el cartel «Veta de …».
- Contar personajes alrededor (detector si está, si no `cuerpos_en_pantalla`); común con 3 o más se descarta 2 min;
  Lágrima nunca.

**Validación:** tests en verde. **Se puede probar en el juego:** llegando a vetas con y sin gente, mirá en el log la
cantidad de personajes contados y la decisión.

Commit, informe y feedback en `docs/feedback/paso-07.md` (plantilla `docs/feedback/PLANTILLA.md`, más la tabla de
`docs/feedback/README.md`), con push a la rama. Después pará.
