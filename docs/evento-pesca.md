# Evento de pesca: «Rompecabezas de pez» (Fishing Jigsaw)

Investigado el 17/12/2026 con `tools/videos_youtube.py` (busca en YouTube en español, inglés, ruso y turco, baja cada video en baja
calidad, saca cuadros y subtítulos y lo borra). Índice completo y hojas de cuadros en `vetas/videos_evento/pesca/` (local, no va al repo).
Antes: `docs/pesca.md`, sección 6.

## Cómo se juega

1. Nivel 30, caña y cebo. La caña de fibra de carbono rinde unas 4 veces más; el libro de pesca ayuda.
2. Pescando salen cajas **«Rompecabezas de pez»** (Fish Puzzle Chest: una pieza chica al azar cada una) y, pocas veces, la **de lujo**
   (Deluxe: siempre la pieza grande de 2×3). Un pescador experto saca 600 a 700 piezas por hora (Cheffius).
3. El evento se abre con la **E del minimapa o Ctrl+E** → ventana «Rompecabezas de pez»: tablero a la izquierda, las dos cajas a la
   derecha (con cuántas quedan), «Ayuda» y **«Cantidad»** abajo a la derecha (los intentos usados).
4. **Tablero de 6 columnas × 4 filas.** Clic en la caja → sale una pieza; se pone en el tablero o se descarta con **clic derecho**. Las
   dos cosas suman un intento.
5. **Piezas** (no se giran):

   | Color | Forma | Casillas |
   |---|---|---|
   | naranja | 1×1 | 1 |
   | azul | barra vertical de 3 | 3 |
   | verde | └ | 3 |
   | amarillo | ┐ | 3 |
   | celeste | cuadrado 2×2 | 4 |
   | rojo | Z | 4 |
   | violeta (lujo) | 2×3 | 6 |

6. **Premio** al llenar el tablero, según los intentos: hasta 10 → cofre grande (3 aperturas); de 11 a 24 → mediano (2); 25 o más →
   chico (1). Todas las aperturas dan lo mismo; los cofres se venden por apertura (5 a 10 kk cada una, según el servidor).
7. Consejos repetidos en los videos: empezar por las esquinas, no dejar huecos con formas que no existen, guardar la de lujo para un
   hueco de 2×3 y no obsesionarse con una combinación fija.

## Cómo caen las cajas al pescar (visto el 22/12 en los dos videos de Cheffius)

Mirado cuadro por cuadro, en 1080p, con el chat legible: la pesca durante el evento en `ys9wVzHXm38` (1:55–3:10) y en
`wkre7F_EzH4` (16:10–17:35).

- **Caen al sacar el pez, de a 5.** Cuando el minijuego termina bien, el chat dice **«Recibirás: Caja rompecabezas de pez - 5»** y la
  pila de cajas del inventario sube 5. En el video del evento pasó de 40 → 45 → 55 → 60 en poco más de un minuto; una vez subió 10
  entre dos cuadros sin que se viera el mensaje.
- **No caen si se pierde el pez.** Picaron 5 peces: dos dieron cajas (Pez Loto y Lucioperca) y los otros tres terminaron en
  «Perdiste el cebo.» sin cajas (Anguila, Trucha de Río, Pez Mandarín). Una sola caja de 5 por pez sacado.
- En esos casos el chat no mostró «La longitud del pez capturado es de NN cm.» (`docs/pesca.md` §7), sino solo el «Recibirás».
  Para el bot, **ese mensaje es la señal más clara de que el pez salió** y de cuántas cajas suma.
- Ritmo: 600 a 700 cajas por hora para un experto equivale a unos 120 a 140 peces sacados por hora, uno cada 25 a 30 s, con el
  truco de cancelar la animación (`docs/pesca.md` §11).
- La **de lujo** (pieza violeta de 2×3) no apareció en los tramos mirados. Cheffius dice que sale «de a una» y poco.
- Según Cheffius, **sin el libro de pesca la probabilidad de pescar o de avanzar el evento es «prácticamente nula»**. Antes de
  correr el bot el 24/12, conviene confirmar que el libro esté activo.

**¿Cambia algo del asistente del tablero?** No. Las piezas del cartel del evento son las mismas siete de la tabla, cada caja da una al
azar y los cortes de premio (10 / 24 / 25) coinciden. Cheffius juega sin una combinación fija y suele terminar en el cofre mediano, lo
mismo que logra el asistente en las simulaciones. Lo único nuevo sirve para más adelante: si el bot lee «Recibirás: Caja
rompecabezas de pez - N», puede saber cuántas cajas hay sin abrir el inventario.

## Lo que hace el bot

- **Pescar**: el modo Pesca de siempre (59 de 59 rondas en las pruebas del 12 y 13/12). Se prende desde el celular: Eventos → Pesca.
- **Asistente del tablero** (`core/puzzle_pesca.py`, `/api/puzzle`, Eventos → Pesca → 🧩 en el celular): le decís qué pieza salió y te
  marca dónde ponerla o si conviene descartarla. Prueba cada lugar y simula partidas al azar desde ahí. En 40 partidas simuladas
  terminó en 18 intentos de promedio (82 % mediano o grande), contra 32 poniendo cada pieza en el primer lugar libre.
- **Todavía no**: abrir la ventana, ver la pieza y hacer los clics solo. Para eso hacen falta capturas propias del evento a 800×600
  (los videos son de otros servidores y otras resoluciones): la ventana, el tablero con piezas y la pieza en el mouse.

## Videos

Los mejores, por idioma de búsqueda (la lista entera está en `vetas/videos_evento/pesca/indice.md`):

- Español: [guía completa, Cheffius](https://www.youtube.com/watch?v=ys9wVzHXm38) · [guía del sistema de pesca, Cheffius](https://www.youtube.com/watch?v=wkre7F_EzH4) (la pesca en sí, ver `docs/pesca.md` §11) · [tips del rompecabezas, xLEOGAMERx](https://www.youtube.com/watch?v=M5JaZ_16qWM) · [Iberia, ApexCR](https://www.youtube.com/watch?v=GGGGYJ1sdpc)
- English: [Fishing Jigsaw guide, Chad05](https://www.youtube.com/watch?v=MBcjw4dlyI8) · [tutorial, Pigulino](https://www.youtube.com/watch?v=etvsJ8Y53p8) · [tutorial, TigerGhost](https://www.youtube.com/watch?v=P2crmU7Rp9s)
- Türkçe: [balık eventi nasıl oynanır](https://www.youtube.com/watch?v=627DC7i-WUc) · [balık yapboz oyunu](https://www.youtube.com/watch?v=oYqE5YLJQwE)
- Русский: no apareció ningún video en ruso del evento. YouTube devuelve videos de otros idiomas con el título traducido, y Metin2 no
  tiene servidor oficial ruso.

Ojo (`docs/pesca.md`): en los foros cuentan más baneos durante los eventos de pesca y en sesiones largas.
