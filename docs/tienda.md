# La tienda

`core/tienda.py`. Carga Lágrima, Diamante, Ébano y Oro Blanco refinados (precios en `PRODUCTOS`) y después los baúles de pez. `python -m tools.tienda` es
una prueba: carga todo y frena antes del OK final. Solo publica con `--publicar` o con el botón del panel.

## Baúles del rompecabezas de pez (Mateo, 29/12)

Los tres tienen el mismo dibujo. El tipo sale del cartelito, y para aceptarlo tienen que coincidir dos cosas:

| Clave en `config.json` | Nombre | Aperturas |
|---|---|---|
| `baul_g` | Baúl de pez dorado (G) | Restante: 3 |
| `baul_m` | Baúl de pez dorado (M) | Restante: 2 |
| `baul_p` | Baúl de pez dorado (P) | Restante: 1 (se supone, no se vio) |

- Se lee al armar la lista y otra vez justo antes de arrastrarlo. Si algo no coincide, ese baúl queda afuera y el aviso final lo dice.
- Un baúl ya empezado (un (G) con Restante: 2) tampoco se vende.
- Sin precio no se carga. Un precio mal escrito («25.000.000» entre comillas, por ejemplo) frena la tienda antes de tocar el juego.
- El precio se lee del campo antes de aceptarlo. Los números 1, 2, 3, 5, 6 y 7 salen de los yang del inventario, que usan la misma letra.

## Falta

- Los precios.
- Una prueba en el juego con baúles, sin publicar. Ahí se confirma el cartelito del (P); si dice otra cosa, los (P) quedan afuera y el log muestra lo leído.
- El cartel de la tienda dice «refinados que sirven» aunque haya baúles.
