# La tienda

`core/tienda.py`. Carga Lágrima, Diamante, Ébano y Oro Blanco refinados (precios en `PRODUCTOS`) y después los baúles de pez. `python -m tools.tienda` es
una prueba: carga todo y frena antes del OK final. Solo publica con `--publicar` o con el botón del panel.

## Baúles del rompecabezas de pez (Mateo, 29/12)

Los tres tienen el mismo dibujo. El tipo sale del cartelito, y para aceptarlo tienen que coincidir dos cosas:

| Clave en `config.json` | Nombre | Aperturas |
|---|---|---|
| `baul_g` | Baúl de pez dorado (G) | Restante: 3 |
| `baul_m` | Baúl de pez dorado (M) | Restante: 2 |
| `baul_p` | Baúl de pez dorado (P) | Restante: 1 |

- El cartelito se compara letra por letra con `cartelito_g/m/p.png` y `restante_3/2/1.png`, dibujados con la letra del juego (como el nombre, más
  abajo). En 149 cartelitos del 27/12 el que era dio siempre 1,00 y el más parecido, 0,965. El lector de texto (RapidOCR) dejó afuera 14 de 27 el 30/12.
- Se lee al armar la lista y otra vez justo antes de arrastrarlo. Si algo no coincide, ese baúl queda afuera y el aviso final lo dice.
- Un baúl ya empezado (un (G) con Restante: 2) tampoco se vende.
- Sin precio no se carga. Un precio mal escrito («25.000.000» entre comillas, por ejemplo) frena la tienda antes de tocar el juego.
- El precio se lee del campo antes de aceptarlo. Los números 1, 2, 3, 5, 6 y 7 salen de los yang del inventario, que usan la misma letra.

## Renovarla y volver a cargarla cuando se vacía (Mateo, 31/12)

- **A pedido:** la orden de control `tienda` con `renovar <ventana>` cierra la publicada, arma otra solo con Lágrimas y la publica. Hecho en el juego el
  31/12 a las 13:18: 38 Lágrimas en 3 min 30 s.
- **Sola:** una captura por hora (`"tienda": {"recargar": true}` en `config.json`). Si está vacía, dos capturas más para confirmarlo y se renueva. Solo sin
  ningún modo prendido y con la PC libre; si no, avisa. Necesita la ventana de la tienda abierta: después de publicar, el bot hace clic en su cartel.
- **«Cerrar tienda» pregunta** «¿Deseas cerrar la tienda privada?». El clic en el «Sí» va a un costado de la palabra: justo encima el botón se apaga y
  no lo toma (visto cuadro por cuadro).
- **Si el arrastre no agarra el ítem:** tres intentos, sigue con los demás y lo prueba al final. Con 4 seguidos, o trabada con la tienda sin publicar, la
  descarta y empieza de cero, hasta 3 veces.
- **Después vuelve a la ventana que manejaba**, para que un modo prendido desde el celular no arranque en la tienda.
- **Mientras caza no recarga:** en esos 3 minutos y medio la cuenta que caza no toma rojas (una cada 5 o 6 s). Segundo paso, sin programar: de a un
  ítem, volviendo a la caza entre uno y otro.

## Falta

- Ver en el juego: la ventana de la tienda vacía, el clic en el cartel que la abre y la recarga por hora entera.
- Ver en el juego la carga con la lectura letra por letra. Los precios de los (M) y los (P) quedaron bien el 30/12; los (G) todavía no se cargaron.

## El nombre

«Refinados de Lágrimas de Cielo» (Mateo, 31/12). Está en `NOMBRE` y en `core_templates/tienda/nombre_tienda.png`; si el juego no toma la «á», se usa
`NOMBRE_SIN` (`nombre_tienda_sin.png`). El 31/12 la tomó. La imagen tiene solo las letras: blanco sobre negro, con 2 px de
margen. Se dibuja con la letra del juego, Tahoma de alto −10 sin suavizado (GDI): con ella, el nombre viejo salió igual píxel por píxel al del
video. La misma imagen sirve para el campo y para el cartel sobre el personaje.
