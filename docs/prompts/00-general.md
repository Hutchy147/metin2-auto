# Terminal: Claude Code — carpeta metin2-auto, rama diseno/mineria-logica

Vas a rehacer la minería de vetas (modo 7) de este repo, paso a paso, siguiendo un diseño ya acordado. Primero entrá
en contexto; todavía no escribas código.

1. Corré `git fetch` y `git switch diseno/mineria-logica`. Trabajamos siempre en esta rama.
2. Leé completo `docs/mineria-logica.md`: es el diseño acordado y manda sobre cualquier idea tuya. Si algo del diseño
   choca con el código o con lo que hay en esta PC, decilo y no lo cambies por tu cuenta.
3. Leé `core/pescador.py`, su cableado `_pesca_loop` en `auto_m2/automatizador.py` y `tests/test_pescador.py`: la
   minería se arma con el mismo patrón (clase pura con E/S inyectada, estados como constantes, Config en dataclass,
   topes y tests con capturas sintéticas).
4. El código viejo de minería está en la etiqueta `mineria-hasta-2026-12-11` (`git show mineria-hasta-2026-12-11:core/minado.py`,
   `core/chat.py`, `core/radar.py`, `core/posicion.py`, `core/mapa.py`, `core/camino.py`, `tests/test_minado.py`).
   Sirve de cantera, no de base: la lógica vieja de huecos (`_entrar_al_hueco`, `_mapa_movimiento`) y la espera de
   resultado (`_esperar_resultado`) NO se rescatan.
5. Las ideas de otros bots están en la rama `referencias-bots` (`referencias/BOTS.md`). Respetá la licencia que cita el
   diseño: de los MIT se puede copiar citando; de los demás, solo la idea, escrita de nuevo.
6. Los prompts de cada paso están en `docs/prompts/paso-01.md` a `paso-11.md` (el 5b va entre el 5 y el 6). Hacé **uno por vez, en orden**.

Reglas para todos los pasos:
- Sin inyección: solo captura de pantalla y teclado/mouse. Juego a 800×600.
- No toques pesca ni autocaza salvo lo que el paso pida.
- Comentarios y docstrings en español, como el resto del repo.
- Estoy en Windows con VS Code: no uses `python -c` con varias líneas en CMD; si hace falta un script, crealo como archivo.
- Al terminar cada paso: corré `python -m pytest -q`, hacé un commit en la rama con un mensaje claro, y escribime
  **qué tocaste, qué no tocaste y cómo validarlo**. Decime explícitamente si ya se puede probar algo a mano en el juego
  y cómo. Después **pará y esperá** que yo valide antes de seguir.
- **Feedback automático:** al cerrar cada paso (y esta lectura inicial, como paso 00), escribí
  `docs/feedback/paso-NN.md` siguiendo `docs/feedback/PLANTILLA.md`, actualizá la tabla de `docs/feedback/README.md`,
  y hacé commit y **push** a la rama. Ese archivo lo revisa otro Claude sin haber estado en la conversación: tiene que
  alcanzar solo. Cuando yo te cuente qué probé en el juego, sumalo a la sección «Probado por Mateo en el juego» del
  paso que corresponda, con commit y push.
- **Capturas sin datos de mis personajes:** el repo es público. Antes de commitear cualquier captura nueva (fixtures,
  `vetas/`, ejemplos, lo que sea), tapá con blur o un recuadro opaco el nombre, el gremio y cualquier dato de mis
  personajes (nombre en la cabeza, panel de grupo, ventana de personaje, pantalla de selección, chat con mi nombre).
  Si un test necesita una parte de la imagen (por ejemplo el «Lv» y el título celeste), dejá esa parte y tapá solo el
  nombre. Los nombres de otros jugadores pueden quedar. Si no podés tapar algo sin romper un test, avisame en vez de
  subirlo.
- Si un paso necesita algo que solo yo puedo dar (capturas, el modelo del detector, una medición en el juego),
  pedímelo y no lo inventes.

Ahora: hacé los puntos 1 a 5 y respondeme en pocas líneas qué entendiste del diseño, qué hay en esta PC que no está en
el repo (modelo del detector, mapas, capturas, sesiones viejas en `vetas/`) y si algo del diseño choca con el código.
No empieces el paso 1 hasta que te lo diga.
