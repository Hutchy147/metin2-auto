# Paso 11 — Detector YOLO: validar y reentrenar

**Objetivo:** mejorar la detección de roca, personajes y mineral en el piso. Diseño: sección 9.

- Validá el modelo actual (`core_templates/detector/hwang.pt`, solo en esta PC) con capturas nuevas a cámara cenital:
  precisión de jugador y propio.
- Reentrená sumando la clase `roca`, autoetiquetada con el cartel «Veta de …», y después `drop`.
- El modelo y las muestras no se suben (están en `.gitignore`).

**Validación:** mostrame las métricas antes y después. **Se puede probar en el juego:** con el visor del detector.

Commit, informe y pará.
