# Paso 8 — Reubicar con el anillo de puntos

**Objetivo:** ubicarse rápido cuando la veta está rodeada. Diseño: sección 6.

- Anillo de 16 puntos alrededor de la roca a distancia de minado, cada uno libre u ocupado según las cajas del detector.
- Ciclo de ~6 s por punto: el libre más cercano no probado → clic → 1,5 s → clic en la roca → 4 s esperando señal.
  Punto fallido marcado un rato. Sin libres: releer a los 2 s. Sin detector: clic directo en la roca.
- Histéresis: no cambiar de punto si el actual sirve.
- Logueá cada punto probado y el tiempo llegar→primer pique.

**Validación:** tests en verde. **Se puede probar en el juego:** en una veta con varios personajes, mirá cuánto tarda
del llegar al primer pique (el objetivo es segundos, no minutos).

Commit, informe y feedback en `docs/feedback/paso-08.md` (plantilla `docs/feedback/PLANTILLA.md`, más la tabla de
`docs/feedback/README.md`), con push a la rama. Después pará.
