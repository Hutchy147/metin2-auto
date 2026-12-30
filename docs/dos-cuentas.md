# Minar con dos cuentas a la vez

Pedido de Mateo (28/12/2026): «en cada cuenta hay que esperar que la minería termine; solo tenemos que estar atentos en cada pestaña a que el
personaje no se quede sin hacer nada».

## Cómo se usa

1. En `config.json`: `"segunda_cuenta": {"activa": true}`.
2. Las dos ventanas adentro del juego, a la vista, sin taparse y en el mismo monitor. La tienda va en el otro.
3. Se prende Minar como siempre (tecla 7 en la ventana de la que busca, el panel o el celular). El 0 frena las dos.

## Quién hace qué

- **Líder:** la ventana donde se prende Minar. Busca la Lágrima y recorre los canales como siempre. Cuando empieza a picar, anota canal y lugar.
- **Segunda:** espera en «Elegir Servidor», entra a ese canal y va a la misma veta. Cuando se agota espera un rato por si hay otra en el
  mismo canal, y si no, vuelve a salir. Es otro proceso (`auto_m2/pareja.py`), sin ventana propia; se cierra con el bot.
- **Dos Lágrimas en el mismo canal: una cuenta a cada una** (Mateo, 29/12). La líder anota la otra que ve (`otra` en `tablero.json`) y la segunda va a
  esa. Cada una anota a cuál va (`control/pareja/voy_*.json`); al elegir se prefiere la que la otra no está picando y, si queda una sola, van
  las dos. Así, cuando una veta se termina se mueve solo la que estaba ahí. Una Lágrima que aparece cuando las dos ya pican la misma no las separa
  hasta que terminen. En otro canal no la ven.

## El mouse, por turnos (`core/turno.py`)

- Hay un solo mouse. Lo tiene la que camina, hace clic o lee la posición. **Picando se suelta:** ahí solo se mira el chat.
- En 12,4 h de registros, junto a la veta se pica 260 min y se usa el mouse unos 100.
- Si la otra espera, al lado de la veta se lo cede a los 3 s; buscando o esperando, a los 0,8 s.
- Las pociones, el cambio de canal y contar la Lágrima también lo piden, solo para cada clic o tecla.
- Si pasás a otra ventana (que no sea una de las dos), las dos quedan en pausa.

## Para no tocar la tienda

La segunda se elige solo si es la única candidata: mismo monitor que la líder, adentro del juego y sin tienda publicada. Ante la duda se mina
con una sola y avisa.

## Dónde mirar

- `automatizador.segunda.log`, y los avisos que empiezan con «[2.ª cuenta]».
- `eventos.csv` (en `vetas/mineria` y `vetas/mineria_segunda`): la fila `turno` dice cuánto esperó el mouse. Si pasa 2 min al lado de la
  Lágrima sin picar, avisa.

## Primera prueba (28/12, 11:50 a 11:57)

- **Anduvo:** la segunda salió, entró al CH2, llegó a la misma Lágrima y las dos picaron a la vez hasta agotarla.
- **Bucle entre ventanas:** al agotarse la veta se pasaron el mouse más de un minuto sin hacer nada. Lo devolvían apenas lo recibían. Ahora la
  que lo recibe da al menos 3 pasos de trabajo, y la que no tiene nada que hacer no lo pide.
- **Les costaba encontrar la roca:** un árbol la tapaba, o estaba pegada al personaje. La coordenada es la de la veta, igual para las dos; lo
  que cambia es dónde está parada cada una. Ahora cada una calcula, desde su lugar y su cámara, dónde tiene que verse y pasa el mouse por ahí
  (fila `roca_prevista`). Además la segunda se para de otro costado.
- Sin resultado del chat, vuelve a hacer clic a los 45 s en vez de 60. Desde el 29/12, también a los 33 s de estar picando: de 2.473 intentos
  terminados, 12 duraron más de 30 s. Pasa en el 3 a 5 % de los intentos; por qué se pierde el mensaje no se sabe.

## Segunda prueba (28/12, 12:21 a 13:01)

- **Anduvo:** Lágrima en el CH5 a las 12:46. Las dos encontraron la roca al primer intento, cada una de su costado, y picaron unos 10 minutos.
  Al dejarla no hubo bucle: la segunda volvió a «Elegir Servidor» y la líder siguió con los canales.
- **Quedaron 4 minutos paradas:** a las dos les salió el cartel «SALE» encima del chat. Tapa el principio de las líneas: las largas se leen igual,
  «Nada para extraer aquí» no, y no supieron que la veta se había agotado. En 15 de las 65
  capturas de «sin resultado» estaba ese cartel. Ahora se cierra con su cruz apenas aparece (`core/aviso_sale.py`, fila `cartel_sale`).

## Tercera prueba (29/12, desde las 13:31)

- **El bucle que vio Mateo:** la Lágrima del CH1 se agotó sin que el chat lo dijera. Cada cuenta la buscó 6 veces por su lado, pasándose el
  mouse, y tardaron más de 2 minutos en irse. Ahora cada una anota cuántas veces no vio la roca (`control/pareja/sin_roca_*.json`): si
  ninguna la ve en 2 búsquedas cada una, la dejan (fila `sin_roca`, mensaje `las_dos`), y si una ya la dejó, a la otra le alcanza con 1. Si la otra la está
  picando, se insiste 6 veces como antes: en los registros, la roca reapareció 15 veces después de no verla hasta 4 seguidas.
- **El conteo de Lágrima fallaba siempre:** el mouse quedaba sobre la pestaña II y el cartelito «Inventario 2» tapaba el título. Tampoco se
  cerraba el inventario. Ahora corre el mouse; si igual falla, queda el motivo en el log y una captura en `control/contar_fallo.png`.
- **Anduvo:** Lágrima del CH3, de 14:24 a 14:35. Las dos picaron hasta agotarla y la dejaron con 2 s de diferencia. +194 en la líder.

- **`las_dos`, visto en el juego (CH5, 16:37):** la principal no vio la roca y se fue a la primera, porque la segunda ya la había terminado. Antes
  esperó un minuto: el «Nada para extraer» le salió solo a la segunda. Ahora, picando, también mira si la otra la terminó (`la_otra_la_termino`).

- **Con mucha gente (CH4, 20:35):** la segunda perdió cinco intentos de 33 s en el mismo lugar: tomaba por suyos los golpes de los vecinos. Desde
  otro punto respondió enseguida. Ahora, si en esa veta nunca hubo respuesta, da un paso al costado y si no busca otro lugar (`_no_es_el`);
  si no hay ninguno libre, vuelve a picar desde donde está.

- **Buscando lugar sin picar (CH1, 21:26 a 21:33):** con la roca rodeada se quedaban en `reubicar` hasta 90 s, y una vez el chat le contestó ahí: se
  creía trabada y estaba picando. Ahora una respuesta la devuelve a picar, y si en 10 s (`insistir`) no hay hueco pica desde donde está.

## Falta

- Ver en el juego que el cartel «SALE» se cierre.
- Ver en el juego una Lágrima para cada una.
- Si la segunda Lágrima aparece cuando las dos ya eligieron, nadie le lee el nombre y las dos siguen en la misma (30/12 02:26, CH1: 13 min).
  Espera la decisión de Mateo.
- Ver en el juego que la segunda no suelte en el camino una Lágrima que la líder está picando (`Tablero.la_pica`): el 30/12 03:22 la soltó a 78 u
  porque no vio el punto en el minimapa durante 3 s.

## La Lágrima de las dos

Cada cuenta cuenta la suya: la líder en `control/lagrima.json`, al empezar y al agotar una veta; la segunda en `control/lagrima_segunda.json`, justo
antes de volver a «Elegir Servidor» (tarda ~14 s con el mouse, y a esa hora la líder casi no lo usa). El panel de la PC muestra el total y
«cuentas: 711 + 389»; el celular, una fila por cuenta con la hora en que se contó y el total. Lo de «hoy» se mide entre dos conteos del mismo
día: en el primero da +0. Si falla, queda la captura en `control/contar_fallo_segunda.png`. Probado en el juego el 29/12 a las 15:30: 164 en la segunda.
