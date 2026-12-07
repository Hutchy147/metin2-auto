# Visor visual + detección de mobs para el modo 7

## Contexto
Metin2 Iberia, ventana 800×600, personaje FurryCrow. El modo 7 (minar) arma un mapa por celdas de 4×4 (`core/mapa.py`, visor `core/mapa_vista.py`) y camina con `core/camino.py` y `core/explorador.py`. Problema: se traba contra escaleras, acantilados y estructuras, y marca bloqueos falsos cuando lo frena un mob o un jugador. La posición (x, y) se lee con `core/posicion.leer_posicion` (mouse sobre la flecha del minimapa).

## Hechos verificados (no volver a averiguarlos)
- El minimapa SIEMPRE está alejado (así se ven las vetas). No se toca ni se cambia el zoom. Escala fija: 1 px = 2 unidades, centro (731,4; 69,1), ver `core/radar.py`. En ese zoom el minimapa NO muestra mobs ni jugadores: solo terreno y vetas. No intentar detectar mobs ahí.
- El minimapa sí dibuja el terreno visto desde arriba (paredes, escaleras, estanques, pasto). Prototipo en `tools/mosaico.py`: pega recortes del minimapa según la posición. Con el video `METIN2 2026-12-06 21-16-20.mp4` (C:\Users\mateo\Videos\Captures) salió sucio: quedó el texto del cartel del cursor, un ícono de ojo que está en el video y no en el juego, y la parte derecha borrosa y desalineada.
- En la vista 3D los nombres sobre la cabeza tienen colores fijos (medidos en `muestras/2026-12-06_21-43-13.png`):
  - mob: nivel «Lv NN» verde (152,255,51) + nombre rojo (235,22,9). Ej.: «Lv 54 Jefe Arahan Bestial».
  - yo: nombre lila-blanco (239,211,255) + «Lv 53 Caballeroso» celeste (0,204,255) + gremio. Siempre cerca del centro de pantalla (~(400, 255–290)).
  - otros jugadores: color todavía NO medido. No inventarlo: clasificar como «desconocido» todo texto de nombre que no sea ni rojo-mob ni mío.
- Falso positivo conocido de la máscara roja: el ícono del ítem caído en el suelo (~(140,180)). Zonas de HUD que ignorar: panel del grupo (arriba a la izquierda), ventana del objetivo (arriba al centro), minimapa, barra inferior, chat.
- Las 8 capturas `muestras/2026-12-06_21-43-*.png` cubren cámara lejos, cerca y desde arriba, con y sin mobs encima. Usarlas como fixtures (copiar 3 o 4 a `tests/fixtures/vista/`).

## Objetivo
(a) Ver el terreno en una imagen y marcar zonas prohibidas a mano sobre ella. (b) Que el bot sepa cuántos mobs hay cerca y no marque bloqueos falsos cuando lo frena un mob.

## Entregables, en este orden
1. **Mosaico limpio** (`tools/mosaico.py`).
   - Tapar o descartar todo lo que no es terreno: cartel del cursor (texto azul), personaje y conos de rumbo, puntos verdes de vetas, overlays del video.
   - Averiguar por qué salió borroso y desalineado a la derecha (posición leída con un cuadro de atraso respecto de la imagen, o error al promediar) y arreglarlo. Chequeo: dos pasadas por el mismo lugar coinciden al píxel o casi.
   - Probar con los videos de 2026-12-05 y 2026-12-06 con minimapa de `C:\Users\mateo\Videos\Captures`. Guardar `mapas/templo_hwang_terreno.png` + `.json` (origen y escala).
2. **Visor** (`core/mapa_vista.py`). Mosaico de fondo (transparencia ajustable) y encima celdas, contorno y zonas prohibidas, como hoy. Zoom y desplazamiento con rueda y arrastre.
3. **Marcar sobre la imagen.** Dibujar un polígono con el mouse y guardarlo como zona prohibida con nombre (estructura que ya usa `Mapa`). Clic derecho borra, y todo se puede deshacer. Antes de guardar, backup con `Mapa.respaldar`.
4. **Mosaico en vivo.** En el modo 7 `mapear` (`_mapeo_loop` en `auto_m2/automatizador.py`), sumar el recorte del minimapa al mosaico cada vez que se lee la posición y guardarlo cada tanto (con backup). No debe atrasar la lectura de posición.
5. **Detector de mobs en la vista 3D** (nuevo `core/vista.py`). A partir del frame completo, por máscara de color del nombre: devolver la lista de mobs (posición en pantalla, nivel leído si se puede) y la cuenta. Excluir el texto propio y el HUD. Devolver aparte los textos de nombre «desconocidos» (posibles jugadores) para poder medirlos después. Tests con las capturas: contar a mano los mobs de cada una y que el detector coincida ±1; sin el falso positivo del ítem.
6. **Uso en el bot.** En Camino/Explorador, cuando se trabe (posición que no avanza) y haya un mob a menos de ~120 px del centro de pantalla (o un texto desconocido cerca), NO marcar la celda como bloqueada: esperar unos segundos, reintentar y registrar «trabado por mob» en el log. Solo marcar bloqueo si se traba sin nadie cerca. Sin esquivar ni atacar todavía.

## No hacer
- No tocar el modo 8 (autocaza), pociones, revivir ni vigía.
- No cambiar `mapas/templo_hwang.json` sin backup previo en `mapas/backups/`. No cargar el acantilado por código: esa decisión la toma Mateo dibujándolo en el visor.
- Nada de leer memoria del juego, inyección ni ingeniería inversa de los `.ecpk`. Solo pantalla.
- No hacer commit ni push.

## Verificación
- `pytest` completo en verde (hoy 104 tests) más los nuevos: mosaico (fixture chico), guardado de zonas dibujadas, detector de mobs con las capturas, y que Camino no marque bloqueo cuando hay un mob cerca.
- Mostrar el mosaico final como imagen, donde se distingan la escalera (161,856)→(161,883), el acantilado y las paredes.
- Si algo no se puede con lo que hay (el minimapa rota con la cámara, los nombres no se leen en alguna vista, etc.), parar y avisar en vez de inventar.

## Prioridad
1, 2 y 3 primero, porque con eso Mateo ya puede ver el mapa y dibujar las zonas. Después 5 y 6.
