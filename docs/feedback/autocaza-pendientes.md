# Autocaza: pendientes por revisar

24/12/2026. Lo que vio Mateo con la autocaza andando; todavía no se investigó en el código.

## 1. Se desconecta y no vuelve a entrar

Cuando el personaje se desconecta, el bot no se vuelve a conectar. Parece que no reconoce la pantalla en la que quedó y no entra a
los canales, cuando debería reintentar la conexión.

**28/12: programado, falta verlo en el juego.** Pasó a las 00:56: al reconectar salió un cartel de cuenta desconectada que el bot no
conocía. No le daba OK, el cartel tapaba los botones de atrás y tres intentos fallaron con «no llegué a Seleccionar personaje».

- Ahora reconoce cualquier cartel por su botón OK, lo cierra y vuelve a entrar: 3 veces seguidas y después con las esperas de siempre (30 s,
  1, 2, 5 y 10 min). Guarda la captura en `eventos/` (`cartel_al_entrar`, `cartel_reconexion`), porque del texto exacto no hay imagen.
- Ya adentro, la autocaza no prendió: apretó la K apenas cargó y otra vez a los 2 s, sin esperar la ventana. Ahora espera a que se abra, prende
  Atacar, aprieta Empezar y mira en los botones de la ventana que haya empezado; si no, insiste.

## 2. Área donde tiene que quedarse

Definir el área de caza donde tiene que mantenerse el personaje. Si sale de esa área, que vuelva, pero **volviendo en movimiento**: con
la autocaza puede quedarse moviéndose y no hay que esperar a que se frene para traerlo de vuelta.

**28/12: anda en el juego** (00:53 a 00:56: salió 3 veces y volvió al medio en 23, 14 y 21 s). Mateo dio las esquinas en Arañas 2: 163, 649 y 210, 697. Está en `core/area_caza.py`, lo
corre `Bot._area_loop` y se configura con `area_caza` en config.json.

- Con la autocaza andando, el mouse queda sobre la flecha del minimapa: solo así el juego muestra la posición. Si lo movés, espera a que
  lo dejes quieto 4 s.
- Mira la posición más o menos una vez por segundo. Con dos lecturas seguidas afuera, lo lleva hacia el centro (186, 673) con W o S y Q/E,
  sin detener la autocaza. Termina a 6 unidades del centro, o donde quede si ya está adentro y no logra acercarse más.
- De la visión de Minar usa el giro medido por imagen y la imagen quieta para reconocer una pared. La ruta con zonas prohibidas no: de
  Arañas 2 no hay mapa, así que va derecho y, si se traba, prueba un paso al costado.
- A más de 60 unidades del cuadrado no camina: avisa (otro mapa, o revivió en la ciudad). El bot no sabe en qué mapa está: para cazar en
  otro lado, cambiar las esquinas o poner `"activo": false`.

Para mirar en la prueba: cuánto pelea la autocaza contra la W (los números de la simulación, abajo), si W va hacia donde mira la cámara también en este mapa y si alguna pared de la cueva lo traba.

Simulación del 28/12 (800 salidas con las medidas por imagen y 800 sin ellas). «Tira» es la fuerza de la autocaza contra lo que avanza la W:

| Tira | Llega al medio | Tarda (mediana) |
|---|---|---|
| 0 a 35 % | siempre | 8 a 12 s |
| 60 % | casi siempre (399 de 400) | 18 a 19 s |
| 80 % | 1 de cada 4 | se le acaban los 40 s |

## 3. Al revivir arranca sin curarse

**28/12: anda en el juego** (10:11: revivió con 55 %, tomó 4 pociones y a los 18 s, con la vida al máximo, prendió la autocaza). Mateo: al morir revivía, arrancaba la autocaza sin curarse y lo volvían a matar. A la
madrugada murió a las 02:17, 02:20, 02:24:02 y 02:24:50, y a la cuarta frenó por el tope de 3 por hora (`revivir.max_muertes_hora`).

- Ahora, revivido, primero toma F4 hasta tener la vida al máximo (dos lecturas seguidas) y recién ahí arranca. Vale para todos los modos.
- La barra tiene dos rojos: el claro es la vida y el oscuro lo que la poción todavía no curó. El bot los sumaba: muerto leía 83 %. Para
  revivir mira solo el claro. El «Vida 85 % → poción» del registro con la autocaza andando sigue sumando los dos.
- Si lo matan mientras se cura, revive y empieza de nuevo a curarse; cuenta para el tope. Al minuto sin llegar avisa, y a los 5 min
  deja de tomar pociones y no arranca. Con el juego atrás no aprieta nada; si lo frenás o prendés un modo, no sigue.

### Cuándo para y cómo arranca (Mateo, 31/12)

A la noche murió 4 veces en una hora por arañas y quedó parada hasta la mañana. Ahora:

- La autocaza no tiene tope de muertes por hora. Para sola si la casilla de la poción roja queda vacía (8 miradas seguidas; apaga también la del
  juego) o si muere 10 veces en 10 min y la mayoría no fueron por mobs.
- Quién lo mató sale de la pantalla de la muerte (`core/enemigos.py`, `quien_mato`): otra persona al lado, por el color de su nombre y sin
  leerlo, es «persona»; si no, enemigos encima es «mob». En las 84 capturas guardadas: 52 mob, 4 persona, 28 no se sabe (casi todas fuera de Arañas 2).
- Antes de prender la autocaza, al arrancar y al revivir, `_preparar` toma la F3 y la poción del 4 si toca, y repite la 1 y la 2 hasta ver los
  dos íconos. Espera hasta 60 s; con menos de 50 % de vida arranca igual, para que se defienda.
- Morir quita las habilidades 1 y 2, pero no la poción del 4: el juego contesta «El efecto ya está activado» (10:41). Sigue contando la media hora.

Falta verlo en el juego.

### El mouse con el inventario abierto (Mateo, 31/12)

El bot lleva el mouse al minimapa para leer la posición. Con el inventario abierto lo movía mientras Mateo lo usaba, y con la ventana de
equipamiento encima del minimapa lo apoyaba sobre los objetos puestos. Ahora, con una de las dos abierta, no toca el mouse hasta que pasen 15 s
sin moverlo (`Bot.VENTANA_QUIETO`); después cierra por su cruz solo la de equipamiento, si tapa el minimapa, y deja el inventario como estaba.
Si ya estaba abierta al arrancar o al revivir, la cierra enseguida. Si en 3 clics no se cierra, avisa y no apoya el mouse encima. Falta verlo en
el juego.

## 4. F2: muñecos de nieve

**28/12: anda en el juego** (10:25, con 4 encima: se vieron 5 baúles y los juntó todos, los dos últimos con el clic). Mateo: F2 es una invocación cada media hora; hay que tirarla rodeado de enemigos, para que
salgan más muñecos, matarlos y juntar los «baúles de copos de nieve».

- Cuenta los carteles «Lv NN» con nombre en rojo cerca del personaje (`core/enemigos.py`). Espera 4 a la vez; a los 2 min acepta 3 y a los
  5 min, 2. En 100 capturas de Arañas 2, rodeado da 4 o 5.
- Confirma que se gastó por el número de la casilla. Si no bajó, prueba cada minuto. Antes F2 se apretaba en cada arranque: de 10:00 a
  10:13 el número siguió en 12.
- Después aprieta Z 6 o 7 veces por segundo durante 2 min y, siempre, le hace clic al cartel de cada baúl que ve en el piso (es una bolsa con el nombre)
  (`core/baules.py`). La Z sola dejó dos: levantaba Yang y pociones. Si un cartel queda tapado o fuera de la pantalla, no lo ve.

**31/12: programado, falta verlo en el juego.** Mateo: que identifique bien los muñecos.

- Cada muñeco lleva el cartel de la araña a la que reemplazó, así que por el nombre no se distinguen. `core/munecos.py` los busca por la forma:
  cinta rosada, galera oscura y cuerpo gris azulado. En 24 capturas marcó 58 (tres, muy tapados, sin confirmar); 1 falso en 414 sin ellos. El 31/12 a la noche se ajustó para las partes oscuras.
- Por 2 min después de invocar, si no hay baúles en el piso, le hace clic al que ve en dos miradas seguidas: cada 4 s, hasta 20 clics. Guarda una
  captura cada 10 s (`eventos/*_munecos.png`) para afinarlo. `invocacion.atacar_munecos: false` lo deja solo contando.
- Falta ver si el clic hace que los ataque sin cortar la autocaza del juego.

## 5. Correrse antes de volver a arrancar

**28/12: programado, falta verlo en el juego.** Mateo: si muere, ver dónde está parado y, si conviene, moverlo antes de prender la autocaza.
Revive en el mismo punto donde lo mataron, y 7 de las 10 muertes con posición leída fueron con Y de 680 a 697.

- Mientras caza anota cada 3 s cuántos enemigos ve y dónde; al morir, dónde murió (`core/zonas.py`, control/zonas_caza.json, 24 h).
- Ya curado, si tiene 2 o más encima, o 3 o más a la vista, camina al lugar más tranquilo entre 12 y 45 unidades, tomando F4 en el camino. Se
  cura de nuevo y recién ahí arranca. Prueba hasta 2 lugares. Solo va a donde ya estuvo: no hay mapa de las paredes.
- La autocaza después lo lleva a donde quiera: esto cambia desde dónde arranca, no dónde caza.

## 6. La poción del 4

**31/12: anda; tomó una cada 30 min desde las 08:59.** Mateo sacó la habilidad del 4 y puso una poción: una al arrancar la autocaza y otra cada 30 min.
Confirma que bajó la cantidad; si no baja en 3 intentos, avisa y prueba de nuevo a los 5 min, sin dar la media hora por empezada. La hora queda en control/pocion_larga.json (`pocion_larga` en config.json).
