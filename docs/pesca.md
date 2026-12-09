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
Medido pero sin usar: al acertar aparece «Hit» amarillo y la barra de tiempo se vacía (no es por pez: se reinicia).
**Sin resolver con el video (pedirle a Mateo):** (1) un acierto completo con el «3/3» y el mensaje de captura (el video nunca llegó al 3: hoy «acierto» = la ventana cierra con el contador ≥2); (2) cuál slot del inventario es el Gusano (se usó (620,235) por el tooltip del cuadro; confirmar); (3) los textos del chat quedaron sin plantillas porque el video está comprimido: sacar una captura PNG del chat con «Perdiste el cebo.» si se quiere detectar la pérdida de cebo.

### Qué probar en vivo (Mateo)
1. Reabrir `Automatizador.bat` (admin). Parate frente al agua con la caña equipada y el cebo en el inventario, inventario abierto y visible.
2. Apretá `9` con el juego en foco. Mirá el log (`automatizador.log`, líneas «Pesca:»).
3. Primero: ¿hace el clic derecho en el Gusano correcto? Si no, ajustá `pesca.cebo` en `config.json` ([x, y] en píxeles del juego).
4. ¿Lanza con ESPACIO y abre la ventana? ¿Toca al pez solo con el círculo rosado? Contá aciertos vs «Miss».
5. Probá quedarte sin cebo: tiene que frenar a los 3 lanzamientos sin ventana (y anotarlo en `paradas.log`). `Pause` = pánico.
6. Si falla el trackeo, mandá un video corto (Win+Alt+R) del intento y ajusto `jitter`, `entre_toques` y `adelanto`.
