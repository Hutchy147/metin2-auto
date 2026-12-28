# Paso 3 — Esqueleto del Minero y logs

**Objetivo:** la clase `Minero` vacía pero completa en estructura, y los logs desde el primer día. Diseño: secciones
2, 3 y 8.

**Antes de empezar, leé `docs/feedback/notas-para-paso-03.md`:** trae la revisión del paso 2 (el chat devuelve una
lista de líneas nuevas, cómo dejar «Minería finalizada» y los avisos sin Telegram).

- `core/minero.py`: clase pura como `Pescador`, con E/S inyectada (`ver`, `clic`, `clic_der`, `tecla`, `dormir`,
  `reloj`, `evento`, `caso`, `seguir`), estados como constantes (BUSCAR, IR, EVALUAR, PICAR, CONFIRMAR_INICIO,
  REUBICAR, MINAR), `Config` en dataclass con todos los tiempos del diseño, y topes. Los estados todavía no hacen nada
  real: solo transiciones y topes, con tests.
- Interrupciones revisadas antes de cada paso: muerte/desconexión (vigía), que le peguen, veta fuera del minimapa.
- Logs: `eventos.csv` y `vetas.csv` por sesión, con los campos exactos de la sección 8, usando `core/diario.py`
  (sumale lo que falte, sin romper pesca). Fotos solo en los casos raros que lista el diseño.
- Regla de veta: Lágrima de Cielo nunca se abandona por gente ni por tiempo; comunes con tope de 15 s y descarte 2 min.
  Tests de esa regla.

**Validación:** tests en verde. Nada para probar en el juego todavía.

Commit, informe y feedback en `docs/feedback/paso-03.md` (plantilla `docs/feedback/PLANTILLA.md`, más la tabla de
`docs/feedback/README.md`), con push a la rama. Después pará.
