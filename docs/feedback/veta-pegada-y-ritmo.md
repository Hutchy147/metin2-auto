# Veta pegada al personaje y ritmo de la sesión

12/12/2026. Pedidos de Mateo (puntos 3 y 4), fuera de los pasos numerados.

## Veta pegada
**Resultado:** si la flecha del minimapa tapa la veta, la encuentra mirando la pantalla. En el juego, con el minimapa tapado a propósito y
una Amatista a 6 u: la vio a los 4,1 s, hizo clic a los 11,8 s y a los 13,2 s estaba confirmado que picaba.

- `core/vetas.py`, `BultosQuietos`: mientras espera en el punto medio anota los bultos con tamaño de roca a menos de 260 px que llevan 3 s sin
  cambiar. `core/minero.py`, `_buscar_pegada`: les pasa el mouse una vez y, si el cartel dice «Veta de…», la toma con su prioridad de siempre.
- En el punto medio pidió 2 miradas en 285 s de video. Sobre pasto y árboles pide muchas más, pero ahí no espera.
- Si la roca deja de verse la da por desaparecida, también una Lágrima: el minimapa no lo puede decir mientras la flecha la tape.
- **Sin comprobar:** con un jugador o un mob encima de la roca, y en el punto medio mismo con una veta que nazca ahí.

## Ritmo
**Resultado:** `core/ritmo.py`. Lo prende el bot; `"ritmo": false` en `mineria` (`config.json`) lo apaga.

| Qué | Cuánto |
|---|---|
| Reacción al aparecer una veta | 1,2 s típico, hasta 4 |
| Entre un intento y el clic siguiente | 0,7 s típico, hasta 2,5; una de cada 20 veces, 3 a 6 |
| Clic en la roca | a menos de 6 px del punto, nunca siempre el mismo |
| Descanso | cada 90 min de trabajo de corrido (±20 %), de 5 a 12 min, en el punto medio |

- Una Lágrima corta el descanso. Nunca descansa en medio de una veta, y esperar 5 min una oleada ya cuenta como descanso.
- Cuesta cerca de 1 s por intento: un 5 % del tiempo de picado.
- **No es garantía contra un baneo:** ver la nota de `docs/pesca.md`.
- **Sin comprobar:** un descanso entero en el juego (solo con tests); no hay tope de horas por sesión.

## Tests
`.venv/Scripts/python -m pytest -q`: 437 passed, 1 skipped. Nuevos: `tests/test_veta_pegada.py` (con la roca real del 12/12) y `tests/test_ritmo.py`.

## El mineral que tapa la roca (12/12, 20:25, Lágrima en CH5)
Tras un «satisfactoria» el mineral cayó sobre la roca y su cartel tapó el de la veta: 27 s sin picar, y ese mineral no figura como recibido.
La pausa entre intentos lo empeoró, porque en ese momento no se apretaba la Z. Ahora la Z sigue también buscando la roca y buscando lugar, y
si la roca ya se confirmó y el aro sigue ahí, no hace falta volver a leer el cartel. Tests con la captura real: 452 passed, 1 skipped.
