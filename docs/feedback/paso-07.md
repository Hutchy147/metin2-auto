# Paso 7 y 8 — Lugar libre al lado de la veta

12/12/2026. Prompts: `docs/prompts/paso-07.md` y `paso-08.md`. Mateo pidió el lugar libre para cuando ya hay otro picando, así que van juntos.

## Resultado
Al llegar mira un segundo, marca qué lugares alrededor de la roca están ocupados y, si el suyo lo está, da la vuelta y entra por un
hueco. En el juego: **4 de 4 rodeos, picando al primer clic, unos 10 s desde que empieza a mirar.**

## Qué se tocó
| Archivo | Qué cambió |
|---|---|
| `core/lugar.py` (nuevo) | Anillo de 16 puntos a 50 px de la roca; ocupado = ahí algo se mueve. Elige el libre más cercano y arma la vuelta por afuera |
| `core/minero.py` | `_hay_lugar`, `_ir_a_otro_lugar` y `_contar_gente`, que estaban vacías; regla de la gente |
| `tests/test_lugar.py` y dos tiras de cuadros reales | 8 tests |

## Cómo reconoce a los vecinos
Los nombres van apagados y no hay detector en esta PC. El que pica se mueve y el piso no: 10 cuadros en un segundo, y cuenta lo que cambió en
dos o más. En la Lágrima del 12/12 da 0 vecinos mientras estuvo solo (28 de 28 muestras) y sube hasta 5 o 6 cuando llegaron seis.

## En el juego (CH5, 19:45 a 19:49)
- Diamante con 4 picando: contó 5. Lo dejó por la regla de «3 o más», con medio anillo vacío. **Por eso cambió la regla.**
- Amatista sola: «libre», picó al primer clic.
- Rodeo, tapando a propósito su lado: 4 de 4 llegó y picó al primer clic (9,6 a 10,8 s). Con todo tapado dijo «sin lugar» y esperó.

## Choques con el diseño
| Diseño | Realidad | Estado |
|---|---|---|
| Común con 3 o más: se descarta | Con 4 picando queda medio anillo libre | Se descarta solo si no hay hueco. Para volver atrás: `_hay_hueco` en `_regla_de_veta` |
| Cajas del detector | No hay modelo en esta PC | Movimiento entre cuadros |
| Máscara de interfaz | El anillo cae siempre lejos de la interfaz | Solo se hace clic en el piso dentro de `lugar.ZONA` |

## Sin comprobar
- Entrar en un hueco **con vecinos de verdad**: los rodeos fueron con el lado tapado a propósito.
- Un vecino totalmente quieto no se ve. Si lo choca, el clic no pica y prueba otro lugar.
- Un mob pegado a la roca cuenta como vecino.
