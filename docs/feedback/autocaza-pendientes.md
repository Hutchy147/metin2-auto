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

## 4. F2: muñecos de nieve

**28/12: anda en el juego** (10:25, con 4 encima: se vieron 5 baúles y los juntó todos, los dos últimos con el clic). Mateo: F2 es una invocación cada media hora; hay que tirarla rodeado de enemigos, para que
salgan más muñecos, matarlos y juntar los «baúles de copos de nieve».

- Cuenta los carteles «Lv NN» con nombre en rojo cerca del personaje (`core/enemigos.py`). Espera 4 a la vez; a los 2 min acepta 3 y a los
  5 min, 2. En 100 capturas de Arañas 2, rodeado da 4 o 5.
- Confirma que se gastó por el número de la casilla. Si no bajó, prueba cada minuto. Antes F2 se apretaba en cada arranque: de 10:00 a
  10:13 el número siguió en 12.
- Después aprieta Z 6 o 7 veces por segundo durante 2 min y, siempre, le hace clic al cartel de cada baúl que ve en el piso (es una bolsa con el nombre)
  (`core/baules.py`). La Z sola dejó dos: levantaba Yang y pociones. Si un cartel queda tapado o fuera de la pantalla, no lo ve.

## 5. Correrse antes de volver a arrancar

**28/12: programado, falta verlo en el juego.** Mateo: si muere, ver dónde está parado y, si conviene, moverlo antes de prender la autocaza.
Revive en el mismo punto donde lo mataron, y 7 de las 10 muertes con posición leída fueron con Y de 680 a 697.

- Mientras caza anota cada 3 s cuántos enemigos ve y dónde; al morir, dónde murió (`core/zonas.py`, control/zonas_caza.json, 24 h).
- Ya curado, si tiene 2 o más encima, o 3 o más a la vista, camina al lugar más tranquilo entre 12 y 45 unidades, tomando F4 en el camino. Se
  cura de nuevo y recién ahí arranca. Prueba hasta 2 lugares. Solo va a donde ya estuvo: no hay mapa de las paredes.
- La autocaza después lo lleva a donde quiera: esto cambia desde dónde arranca, no dónde caza.
