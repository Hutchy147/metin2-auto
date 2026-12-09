# Pesca (modo 9) — investigación, plan y goal

## 1. Investigación (fuentes: Gameforge es-ES "Metin2 Pesca" + blogs 2011 todometin2 / metin2-tj)
**Lo seguro (Gameforge, actual):** nivel 30+; caña del Pescador 5.000 yang; cebos (goma, gusano; el pez pequeño pescado también sirve de cebo).
Flujo: equipar caña (clic der.) → clic der. sobre el cebo → ESPACIO lanza → minijuego de **15 s**: un pez pequeño dentro de un círculo, **3 toques con el mouse** = oportunidad de captura.
Botín: peces vivos (hay que "matarlos" con clic der. en el inventario: muere / se escapa / espinas / concha / cebo), tintes, espinas, conchas (perlas), basura, atún dorado (rarísimo). Caña máx. +20, sube con puntos de maestría; mejora fallida = −10 % de puntos, no baja nivel. Caña de carbono (= +20, 30 días).
**Versión vieja (2011, no verificada hoy):** sin minijuego: ESPACIO, aparece un icono sobre la cabeza, esperar 1–3 s y ESPACIO para recoger. Puede que el cliente actual tenga las dos cosas o solo el minijuego.
**Desconocido (hay que medirlo en vivo):** cómo se ve el círculo/pez, si el pez se mueve y a qué velocidad, qué texto del chat avisa éxito/fallo/sin cebo, si hay que estar mirando al agua y a qué distancia, dónde hay agua en Ciudad 1 (Mateo está ahí), cómo se ve el inventario con cebos y peces.

## 2. Plan
1. **Capturas de Mateo** (`captura` por orden.json, o video con Win+Alt+R): agua en City1, caña equipada, lanzamiento, minijuego (varios cuadros), mensajes de chat de cada resultado, inventario con peces/cebo.
2. **Lector** `core/pesca.py` puro y testeable con capturas: `estado(img)` → `sin_lanzar | minijuego | resultado`; `pez_en_circulo(img)` → (x,y) del pez por color/plantilla; textos del chat por plantilla (patrón de `core/chat.py`).
3. **Máquina de estados** (eventos → estados, como pidió Mateo): LANZAR (espacio) → MINIJUEGO (3 clics sobre el pez, con jitter humano de `auto_m2/humano.py`) → RESULTADO (leer chat) → PROCESAR (clic der. en peces nuevos, tirar basura si hay plantilla) → REPONER cebo (clic der. sobre el cebo del inventario; si no hay, frenar y avisar).
4. **Integración**: `Mode("Pesca","9",...)` con `listo=True` en `auto_m2/automatizador.py`, reutilizando `guardia.py` (foco), vigía/revivir, `diario.py` (conteo de capturas/hora). Sin movimiento: el personaje queda parado junto al agua.
5. **Seguridad**: tope de intentos fallidos seguidos, pánico con Pause, sin cebo = parar, desconexión = parar.
6. **Tests**: fixtures con capturas reales en `tests/fixtures/pesca/`; la prueba en vivo la hace Mateo con `Automatizador.bat` + tecla 9 (Claude no puede, el juego corre como admin).

## 3. Texto del /goal
(ver `docs/pesca_goal.txt`, ≤4000 caracteres)

## 4. Medido en el video del 08/12 (640x480, ventana del juego completa)
- Ventana «Pesca»: agua en x≈83–300, y≈63–240; contador `n/3` arriba a la derecha (x>235, y<90); barra de tiempo abajo (y≈220–235); la mira roja chica es el cursor del juego dentro de la ventana.
- Círculo grande: **blanco** (~450 px casi blancos S<60,V>235) o **rosado** (~20 px). Es la señal de estado; falta confirmar qué significa (¿mouse dentro/fuera? ¿pez dentro/fuera?) mirando cuadros a 10 fps.
- Pez: silueta azul oscura, contraste bajo (con V<125 y S>60 se pierde en 6 de 14 cuadros). Hace falta contraste local (gris menos desenfoque) o diferencia entre cuadros. `tools/medir_pesca.py` es el primer intento.
- Mensajes de chat vistos: «Has enganchado Gusano al anzuelo como cebo.», «Perdiste el cebo.»; en pantalla, «Miss» rojo sobre el pez al errar.

### Círculo = pez adentro (medido sobre 27 cuadros, 08/12)
Centro del círculo ≈ (192,152), radio ≈ 50–60. **Rosado** cuando el pez está dentro (distancia 5–60 al centro); **blanco** cuando está afuera (68–98). Regla para el bot: tocar al pez solo mientras el círculo está rosado y el mouse está sobre el pez; un toque fuera da «Miss». Falta medir la mira roja (el umbral R>170,G<70,B<90 solo la detectó en 2 de 27 cuadros) y qué cuenta como acierto (¿hace falta que el pez esté dentro?).

## 5. Estado del modo 9 (08/12/2026)
Hecho: `core/pesca.py` (pez, círculo, ventana, contador 0–2, barra), `core/pescador.py` (máquina de estados con E/S inyectada), `auto_m2/mouse.clic_rapido`, modo 9 armado (`Mode.pesca`, `_pesca_loop`, guardia de foco), config `pesca`, 365+ tests en verde. Velocidad: el lector tarda <1 ms por cuadro; el clic rápido ~40 ms; la puntería apunta a dónde va a estar el pez cuando cae el clic (velocidad suavizada + latencia medida de captura y clic).
Al acertar aparece «Hit» amarillo (100–137 px amarillos, 0 en el resto: `pesca.hit`) y la barra de tiempo se vacía. La máquina cuenta las subidas del «Hit»: 3 golpes = acierto aunque el «3/3» no se vea; el diario (`pesca/sesiones/`) guarda un evento por ronda y un caso con captura por cada lanzamiento sin ventana; cada parada queda en `paradas.log` vía `Bot.parar`.
**Sin resolver con el video (pedirle a Mateo):** (1) un acierto completo con el «3/3» y el mensaje de captura (el video nunca llegó al 3: hoy «acierto» = la ventana cierra con el contador ≥2); (2) cuál slot del inventario es el Gusano (se usó (620,235) por el tooltip del cuadro; confirmar); (3) los textos del chat quedaron sin plantillas porque el video está comprimido: sacar una captura PNG del chat con «Perdiste el cebo.» si se quiere detectar la pérdida de cebo.

### Qué probar en vivo (Mateo)
1. Reabrir `Automatizador.bat` (admin). Parate frente al agua con la caña equipada y el cebo en el inventario, inventario abierto y visible.
2. Apretá `9` con el juego en foco. Mirá el log (`automatizador.log`, líneas «Pesca:»).
3. Primero: ¿hace el clic derecho en el Gusano correcto? Si no, ajustá `pesca.cebo` en `config.json` ([x, y] en píxeles del juego).
4. ¿Lanza con ESPACIO y abre la ventana? ¿Toca al pez solo con el círculo rosado? Contá aciertos vs «Miss».
5. Probá quedarte sin cebo: tiene que frenar a los 3 lanzamientos sin ventana (y anotarlo en `paradas.log`). `Pause` = pánico.
6. Si falla el trackeo, mandá un video corto (Win+Alt+R) del intento y ajusto `jitter`, `entre_toques` y `adelanto`.

## 6. Qué hay hecho afuera, el evento y los baneos (investigado el 08/12/2026)
**Repos de GitHub (todos de terceros; no se copia código, solo se toman las ideas):**
- `vncsms/Metin2FishBot` (el más completo, con GUI): cliente 800x600 (el nuestro es 640x480: todo escala ×0,8). Ventana de 280x226 en (95,80); clic solo si el pez está a <74 px del centro del círculo (≈59 px en 640x480) y pasaron ≥0,3 s del clic anterior; si el pez va a ≥150 px/s predice la posición; detecta el minijuego por el ícono del reloj; **también resuelve el puzzle del evento** (tetris: `tetris.py`, `puzzle.py`). Clic con pydirectinput. Pendientes suyos: detectar cebo restante y el texto para saltear el pez.
- `DownD/MetinFishingCV`: template del borde de la ventana (umbral 0,7), imagen a la mitad de tamaño (4× más rápido), ~20 ms por cuadro, **pierde ~10 % de los clics**, captura con dxcam, usa un Arduino HID o pydirectinput porque «a veces el juego no registra el input de software».
- `bearkillerPT/metinCV` (`RodniaMT2/fishingBot`): máscara HSV del pez (H 0–179, S 0–255, **V 79–96**: muy oscuro) + dirección con las últimas 5 posiciones; apunta 25 px adelante. Su clic está comentado.
- `sptaule/m2-fish` y `muhammetsimssek/...`: solo el sistema viejo (ícono). `bynacht/m2fishbot`: solo ejecutable, sin código.
**Lo que confirma lo nuestro:** círculo + clic solo con el pez adentro + ≥0,3 s entre toques + predicción por velocidad es lo que hacen los que funcionan. **Lo que cambia:** (1) el umbral del pez se midió en un video comprimido; en vivo es más oscuro (V 79–96 según bearkiller) — el nuestro (B<150, G<110, R<90) lo cubre, pero hay que verificarlo con una captura sin comprimir; (2) hay que contar con ~10 % de clics perdidos: la máquina ya reintenta mientras el círculo siga rosado.
**Evento «Puzzle de Pesca» / «Fishing Jigsaw»** (no se pudo ver el de 2026, solo el de 2017 en el foro PT): se abre desde el botón «Evento»; los cofres «Puzzle del Pez» salen al pescar (hasta 5 a la vez; con el Libro de Pesca puede salir uno «Superior»); cada cofre da una pieza al azar y hay que **llenar el tablero con el menor número de intentos** (clic izq. abre, arrastrar la pieza al hueco, clic der. descarta). Base +30.000 EXP; cofre dorado según intentos: ≤10 = G (3 aperturas), 11–24 = M (2), ≥25 = P (1). Fechas: 22/11 20:00–23:59 CET (foro EN, noviembre); para diciembre/enero una wiki PT lista 6, 24 y 27/12 y 10/01 (**sin confirmar**: ver el calendario del juego). «Pocas horas» de duración.
→ El evento tiene **dos mitades**: pescar (lo que ya está armado) y resolver el puzzle (solver aparte, no existe todavía; hacen falta capturas del tablero y las piezas en el evento).
**Baneos (sin fuente oficial; todo es anécdota):** un hilo del foro oficial UK (2017) dice que con pesca de varias horas seguidas «te banean rápido» y que **en el evento de pesca vio muchos baneos**; también que los reportes de otros jugadores con video terminan en ban. Una reseña de Trustpilot (2025–26) cuenta un ban por «fish-botting» sin pruebas mostradas; en el foro PT (2017) hubo baneos por «detección de hacks de pesca» que se levantaron tras revisar. Los autores de bots dicen «sin inyección ni memoria, no más de unas horas». Nadie publica umbrales ni método de detección. **Conclusión honesta: hay riesgo real de ban, mayor en eventos y en sesiones largas; es decisión y riesgo de Mateo.** Lo que baja el riesgo y ya está: input humano con jitter, foco obligatorio, frena solo ante lo raro. Lo que falta si Mateo lo quiere: tope de minutos por sesión y pausas.

## 7. Intento completo hasta el 3/3 (video del 08/12 23:21, 19 s)
- Secuencia real: clic der. en el Gusano (chat «Has enganchado Gusano al anzuelo como cebo.») → ventana «Pesca» (37 cuadros a 5 fps ≈ 7 s) → tres «Hit» amarillos (cuadros 41–43, 56–57, 66–67) con el contador 0 → 1 → 2 → **al tercer Hit la ventana se cierra sola**: nunca se ve el «3/3». El pez cae en el inventario (casilla resaltada en azul) y el chat dice **«La longitud del pez capturado es de 30.68cm.»**.
- Por eso la regla de la máquina es la correcta: acierto = 3 subidas del «Hit» (o contador ≥2 con la ventana cerrada). `pesca.hit` y `pesca.pez` se validaron sobre este intento: pez detectado en 34 de 37 cuadros, círculo rosado en 15 y blanco en 22, tres golpes contados.
- Cuadros de prueba en `tests/fixtures/pesca/final_*.png`.
- Sigue sin plantillas del chat (el video está comprimido): no hacen falta para decidir acierto/fallo; solo servirían para el aviso «Perdiste el cebo.». Pendiente aparte: el pez capturado queda en el inventario sin procesar (el modo 9 todavía no lo mata/descarta).
- **Completar el minijuego no garantiza el pez** (Mateo, 08/12): puede fallar la captura. La máquina cuenta «acierto» = minijuego completo, y aparte `capturas` / `sin_pez` si se le pasa un detector (`Pescador(capturado=...)`: True si llegó el pez, False si no). Falta ese detector: hace falta (a) un PNG real del chat con «La longitud del pez capturado es de NN.NNcm.» y (b) un video/PNG de un 3/3 donde el pez NO viene, con su mensaje. Mientras tanto el diario guarda `golpes` por ronda y no se afirma cuántos peces salieron.

## 8. Primera prueba en vivo (08/12 23:25)
Mateo probó la tecla 9: **arrancó pero no puso el cebo** (el clic derecho en (620,235) no enganchó nada; el diario registró `sin_ventana` en la ronda 1). Mateo deja el cebo en el acceso rápido **F1** y lo engancha desde ahí: ahora `pesca.tecla_cebo` (por defecto `f1`) aprieta esa tecla en lugar del clic derecho; con `""` vuelve el clic derecho al inventario.
- **Hallazgo de la 2.ª corrida (23:29):** con F1 el cebo se enganchó y el minijuego abrió, pero **0 golpes**: la captura en vivo del juego es de **800×600** y todo se había medido en el video de OBS, reducido a 640×480 (la ventana, el contador, el pez). `core/pesca.py` ahora lleva cada cuadro a 640×480 antes de leer (`_norm`) y devuelve el pez en píxeles del cuadro real (×1,25). Test con el mismo cuadro agrandado a 800×600. El clic de respaldo sobre el inventario se corrigió de (620,235) a (775,294) (mismo slot en 800×600).
