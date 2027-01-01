# Evento de pesca: «Rompecabezas de pez» (Fishing Jigsaw)

Investigado el 17/12/2026 con `tools/videos_youtube.py` (busca en YouTube en español, inglés, ruso y turco, baja cada video en baja
calidad, saca cuadros y subtítulos y lo borra). Índice completo y hojas de cuadros en `vetas/videos_evento/pesca/` (local, no va al repo).
Antes: `docs/pesca.md`, sección 6.

## Próximas fechas en Iberia

Del [calendario oficial](https://board.es.metin2.gameforge.com/index.php?thread/52126-iberia-y-tigerghost-eventos-de-diciembre-y-enero/), en hora
de la PC de juego (CET menos 4): **1/1/2027, de 16:00 a 19:59**, y **10/1/2027, de 12:00 a 16:00**. Los del 23 y el 31/1 son solo de Tigerghost.

## Qué dejó el evento del 27/12

- **Pesca:** 592 tiros en 149 minutos, uno cada 15 s, casi sin perder peces. Es el cuello de botella: armar lleva 3 s por caja.
- **Cajas:** 358 abiertas con registro de ficha y 19 baúles en las dos tandas largas. Las seis fichas
  salieron parejo (50 a 69 cada una), así que la tabla exacta sirve como está.
- **Frenó con 183 cajas sin abrir (19:36):** una ficha en la mano tapó «Cantidad», el bot creyó que la ventana estaba cerrada, apretó Ctrl+E y
  la lista de eventos le tapó el cartel. Desde el 31/12 mira durante un segundo antes de darla por cerrada y, si la lista quedó encima, la cierra.
- **Última caja con la ficha en la mano (17:18 y 19:48):** corregido el mismo 27/12 a la noche, después de la última tanda. Sin ver en el juego.
- **La hora de corte es una fecha fija** (`pesca.corte_a_baules` en config.json): hay que ponerla de nuevo en cada evento.

## Cómo se juega

1. Nivel 30, caña y cebo. La caña de fibra de carbono rinde unas 4 veces más; el libro de pesca ayuda.
2. Pescando salen cajas **«Rompecabezas de pez»** (Fish Puzzle Chest: una pieza chica al azar cada una) y, pocas veces, la **de lujo**
   (Deluxe: siempre la pieza grande, acostada: 3 de ancho × 2 de alto). Un pescador experto saca 600 a 700 piezas por hora (Cheffius).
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
   | violeta (lujo) | 3 de ancho × 2 de alto (acostada) | 6 |

6. **Premio** al llenar el tablero, según los intentos: hasta 10 → cofre grande (3 aperturas); de 11 a 24 → mediano (2); 25 o más →
   chico (1). Todas las aperturas dan lo mismo; los cofres se venden por apertura (5 a 10 kk cada una, según el servidor).
7. Consejos repetidos en los videos: empezar por las esquinas, no dejar huecos con formas que no existen, guardar la de lujo para un
   hueco de 3×2 y no obsesionarse con una combinación fija.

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
- La **de lujo** (pieza violeta de 3×2) no apareció en los tramos mirados de la pesca. Cheffius dice que sale «de a una» y poco.
  En la guía (5:14) la usa para cerrar un tablero en 7 intentos y se ve acostada: columnas 3 a 5, filas 0 y 1 (revisado el 24/12).
- Según Cheffius, **sin el libro de pesca la probabilidad de pescar o de avanzar el evento es «prácticamente nula»**. Antes de
  correr el bot el 24/12, conviene confirmar que el libro esté activo.

**¿Cambia algo del asistente del tablero?** No. Las piezas del cartel del evento son las mismas siete de la tabla, cada caja da una al
azar y los cortes de premio (10 / 24 / 25) coinciden. Cheffius juega sin una combinación fija y suele terminar en el cofre mediano, lo
mismo que logra el asistente en las simulaciones. Lo único nuevo sirve para más adelante: si el bot lee «Recibirás: Caja
rompecabezas de pez - N», puede saber cuántas cajas hay sin abrir el inventario.

## Según un video de 2023 (GAHDart), sin confirmar

- **Lugar**: pescar en Ciudad 1 (mapa 1). Según el autor, afuera casi no salen peces.
- **GM**: si un GM te escribe mientras pescás, hay que contestarle o te pueden banear. El bot no contesta y el aviso de mensajes
  directos todavía no se probó, así que hay que estar mirando.
- ~~**Cajas**: según el autor, las cajas de rompecabezas no se pierden al terminar el evento. Se puede pescar todo el evento y armar el
  tablero después.~~ **Falso** (ver abajo).

## El rompecabezas solo se abre durante el evento

Comprobado por Mateo el 24/12: terminado el evento, la ventana del rompecabezas ya no se abre y las cajas que quedaron no sirven
(ese día quedaron 295 comunes). **El tablero hay que armarlo mientras dura el evento**, no después. Para el bot: pescar y abrir cajas
tienen que ir juntos (o alternarse) dentro del horario del evento.

## Lo que hace el bot

- **Pescar**: el modo Pesca de siempre (59 de 59 rondas en las pruebas del 12 y 13/12). Se prende desde el celular: Eventos → Pesca.
- **Asistente del tablero** (`core/puzzle_pesca.py`, `/api/puzzle`, Eventos → Pesca → 🧩 en el celular): le decís qué pieza salió y te
  marca dónde ponerla o si conviene descartarla. Desde el 24/12 la jugada sale de una tabla exacta: para cada uno de los 2^24 tableros
  posibles, cuántos intentos faltan jugando lo mejor posible. Se arma sola la primera vez (unos 30 s) y queda en `vetas/puzzle_pesca/`.
- **Simulador** (`core/evento_pesca.py`): imita la ventana (cajas, pieza en la mano, «Cantidad», cofre) y la juega con la misma lógica
  que va a usar el bot. `tools/simular_evento_pesca.py` corre tableros sueltos o el evento entero con N cajas.
- **Todavía no**: abrir la ventana, ver la pieza y hacer los clics solo. Para eso hacen falta capturas propias del evento a 800×600
  (los videos son de otros servidores y otras resoluciones): la ventana, el tablero con piezas y la pieza en el mouse.

## Simulaciones (24/12)

Objetivo (Mateo): llenar cada tablero con la menor cantidad de rerolls (piezas descartadas), porque el cofre depende de los intentos.

| | Rerolls por tablero | Intentos por tablero | Grande / mediano / chico |
|---|---|---|---|
| Asistente anterior (simulaciones al azar, 200 tableros) | 9,5 (mediana 8) | 18,4 (mediana 17) | 9,5 % / 70,5 % / 20 % |
| **Tabla exacta** (20.000 tableros) | **7,5** (mediana 6) | **15,6** (mediana 14) | 18,8 % / 72,5 % / 8,7 % |
| Tabla exacta si las piezas chicas salieran el doble (no visto) | 8,1 | 16,6 | 13,8 % / 75,0 % / 11,2 % |

- **Con 295 cajas comunes** (las del evento del 24/12, sin de lujo; 1.000 corridas): 18,5 tableros completos (16 a 21 en 8 de cada
  10), 38,9 aperturas de cofre (32 a 46) y 3,5 cofres grandes (1 a 6). En total 141 rerolls. Al final quedan en promedio 8 cajas
  gastadas en un tablero sin terminar.
- Apuntar directo al cofre grande, en vez de a menos intentos, da casi lo mismo: 2,104 aperturas por tablero contra 2,100.
- **Casos raros**: un tablero puede quedar esperando la única pieza que entra. Lo peor visto fue 60 rerolls seguidos en un tablero (uno
  en 20.000), casi siempre por un hueco de una casilla que solo llena la 1×1 naranja (sale 1 de cada 6). La lógica los evita cuando
  puede, pero con la suerte no hay nada que hacer.
- Se supone que las seis piezas salen igual de seguido: en los videos no se ve ningún patrón, pero no alcanza para confirmarlo. Si
  hubiera un sesgo, la tabla se puede recalcular con las probabilidades reales.
- La pieza de lujo (3×2 acostada) estaba al revés en el asistente y en el celular hasta el 24/12; se corrigió viendo la guía de
  Cheffius (5:14).

## Videos

Los mejores, por idioma de búsqueda (la lista entera está en `vetas/videos_evento/pesca/indice.md`):

- Español: [guía completa, Cheffius](https://www.youtube.com/watch?v=ys9wVzHXm38) · [guía del sistema de pesca, Cheffius](https://www.youtube.com/watch?v=wkre7F_EzH4) (la pesca en sí, ver `docs/pesca.md` §11) · [tips del rompecabezas, xLEOGAMERx](https://www.youtube.com/watch?v=M5JaZ_16qWM) · [Iberia, ApexCR](https://www.youtube.com/watch?v=GGGGYJ1sdpc)
- English: [Fishing Jigsaw guide, Chad05](https://www.youtube.com/watch?v=MBcjw4dlyI8) · [tutorial, Pigulino](https://www.youtube.com/watch?v=etvsJ8Y53p8) · [tutorial, TigerGhost](https://www.youtube.com/watch?v=P2crmU7Rp9s)
- Türkçe: [balık eventi nasıl oynanır](https://www.youtube.com/watch?v=627DC7i-WUc) · [balık yapboz oyunu](https://www.youtube.com/watch?v=oYqE5YLJQwE)
- Русский: no apareció ningún video en ruso del evento. YouTube devuelve videos de otros idiomas con el título traducido, y Metin2 no
  tiene servidor oficial ruso.

Ojo (`docs/pesca.md`): en los foros cuentan más baneos durante los eventos de pesca y en sesiones largas.
