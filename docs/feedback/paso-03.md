# Paso 3 — Esqueleto del Minero y logs

Fecha: 12/12/2026. Commits: `567ab4e`, `5db7230` y `d6fd8a8`. Prompt: `docs/prompts/paso-03.md`, con `notas-para-paso-03.md` aplicadas.
También la decisión de Mateo sobre los Z (`notas-para-paso-04.md`), que llegó mientras se cerraba este paso.
Mateo validó el paso 2 el 12/12.

## Resultado
`core/minero.py` tiene los 7 estados, sus transiciones, los topes, las interrupciones, la regla de veta y los logs. No mira ni
toca el juego todavía: sin los sentidos que suman los pasos 4 a 8 se queda en BUSCAR (hay un test). No está conectado al bot.

## Qué se tocó

| Archivo | Qué cambió | Por qué |
|---|---|---|
| `core/minero.py` | Nuevo: `Minero`, `Config`, `Veta` | Secciones 2, 3, 6 y 7.2 |
| `core/diario.py` | Clase nueva `DiarioMineria` (`eventos.csv`, `vetas.csv`); `nueva_sesion` acepta `clase=` | Sección 8. `Diario` queda igual |
| `tests/test_minero.py` | Nuevo, con un juego falso | |
| `docs/mineria-logica.md` | 7.2: la causa de «Minería finalizada» es el clic; el Z no la corta | Pedido por Mateo |

## Qué no se tocó
- Pesca, autocaza, panel y `auto_m2/`. Un test cuida que el diario de pesca escriba lo mismo que antes.
- Los Z, la búsqueda de la roca, caminar y el detector: son de los pasos 4 a 8.

## Cómo está armado
- Los sentidos y movimientos son métodos vacíos al final de la clase, cada uno con el paso que lo completa:
  `_leer_posicion`, `_leer_vetas`, `_contar_gente`, `_le_pegan`, `_caminar`, `_hay_lugar`, `_buscar_roca`, `_medir_inicio`,
  `_ir_a_otro_lugar`. «No sé» es `None` y no dispara nada.
- Cada paso: leer el chat → interrupciones → regla de veta → estado. El chat se lee siempre, para no perder líneas.
- Todo clic o tecla pasa por `self.clic`, `self.clic_der` o `self.tecla`, que lo anotan. De ahí sale qué hizo en los 3 s previos a un corte.

## Tests
`.venv\Scripts\python.exe -m pytest -q`: **327 passed** (antes 288); 39 nuevos. Además se rompió el código a propósito de 12 formas:
la primera vez una no la detectó ningún test (que una Lágrima quedara descartada); se agregó el test y ahora se detectan las 12.

## Decisiones tomadas
1. **Solo la línea de puntos termina un intento.** «Satisfactoria» y «falló» cuentan el resultado, pero no hacen clic.
2. **El tope de 15 s de una común corre siempre que está al lado sin picar,** no solo hasta el primer pique. Si no, podía
   quedar dando vueltas entre PICAR y REUBICAR para siempre.
3. _(Reemplazada, ver «Ajustes de Mateo».)_ **Una común se descarta tras 3 veces seguidas de 60 s sin resultado.** El diseño solo pedía la foto. La Lágrima sigue.
4. _(Reemplazada, ver «Ajustes de Mateo».)_ **«Nada para extraer» descarta la común 2 min.** Si no, volvería a elegir la misma. La Lágrima se vuelve a elegir mientras siga el punto.
5. **La veta desapareció** si faltó 3 s estando a menos de 90 unidades. Más lejos, o si el minimapa no se lee, no se sabe.
6. **Sin poder medir el inicio, pasa a MINAR a los 2 s** y decide el chat. Así el paso 4 anda antes que el 5.
7. **Mientras dura una muerte, desconexión o golpes, no toca nada:** lo resuelve la vigía. Después vuelve a BUSCAR.
8. **No se eligen las vetas sin valor** según `radar.VALORES` (decisión de Mateo del 07/12).
9. **`vetas.csv` tiene una columna `entera`:** vale `si` cuando se la vio aparecer y desaparecer. Solo esas sirven para medir cuánto dura.

10. **Recoger es solo spam de Z:** se sacó ahora lo del esquema viejo (Z pendientes, topes de Z, foto por recolección sin
    confirmar), en vez de dejarlo para el paso 4. Queda `Config.z_cada`. `no_es_tuyo` se registra como `z_bloqueada_ajeno`, sin acción.

## Choques con el diseño

| # | Diseño | Realidad | Propuesta | Estado |
|---|---|---|---|---|
| 1 | «Que le peguen» interrumpe | Ningún paso dice cómo detectarlo | Definirlo en el paso 4, al conectar la vigía | Pendiente |
| 2 | `eventos.csv` lleva el canal | No se rescató el lector de canal | Leerlo del cartel | Decidido por Mateo y aplicado |
| 3 | Medir cuánto duran las vetas | `nueva_sesion` borra las sesiones viejas y deja 8 | Juntar las filas en un archivo fijo al conectarlo en el paso 4 | Pendiente |
| 4 | Avisos por Telegram | Sin decidir | Salen como evento `aviso`, con un TODO | Pendiente de Mateo |

## Ajustes de Mateo (12/12, después de revisar el paso)
Commit: `83a1b0e`. **351 passed** (antes 327). Reemplazan las decisiones 3, 4 y 8, el choque 2 y los números que digan otra cosa más arriba.

| # | Pedido | Qué se hizo |
|---|---|---|
| 1 | Veta sin resultado: buscar la causa antes de descartar | `_por_que_no_avanza`: `quedo_lejos`, `cortada`, `nunca_empezo` o `sin_causa`. Evento `sin_resultado` más la foto `sin_resultado_<causa>`. La común se descarta solo con `sin_causa` |
| 2 | «Nada para extraer» = agotada | `Veta.agotada`, para cualquier tipo, sin espera de 2 min |
| 3 | Solo Lágrima, Ébano, Diamante, Oro Blanco, en ese orden | `prioridad()`, sobre `radar.VALORES`. Manda el tipo y después la distancia |
| 4 | Canal leído, no escrito a mano | `core/canal.py` con `leer_canal` y `aprender_canal` del tag, sin el cambiador de canales, y las 6 plantillas. El Minero lo lee cada 1 s y va en cada fila de los dos CSV |
| 5 | Punto medio | En `Config` y en BUSCAR (`_al_punto_medio`): cuándo ir, esperar y la excepción de la Lágrima. Caminar es del paso 6 (`_caminar_al_medio`), sumado a `paso-06.md` |

**Decisiones mías en estos ajustes**
- **Volver a picar no reinicia el minuto.** Si no, una veta que se corta cada 20 s nunca llegaría a revisarse.
- **Un cambio de canal se cree con dos lecturas iguales.** Deja la veta y olvida las que seguía: en otro canal son otras.
- **«Al entrar a un canal» es cuando el bot ve cambiar el número,** no cuando arranca. Al arrancar, si ve una común, va a ella.
- **Si no llega al punto medio en 20 s sin acercarse, sigue con las comunes.**
- **Una veta nueva en el lugar de una agotada se puede elegir** si la vieja dejó de verse más de 3 s.
- **`aprender_canal` no pisa un dígito si el cartel ya se lee como otro canal.**

**Límites**
- **`nunca_empezo`, y `cortada` sin aviso del chat, necesitan el paso 5** (medir si está picando). Hasta entonces esos casos dan
  `sin_causa` y la común se descarta. `quedo_lejos` necesita la posición, del paso 4.
- **Con causa conocida no hay tope de repeticiones,** como se pidió: una común que se corta siempre se sigue intentando.
- **Las 12 unidades de `quedo_lejos` no están medidas.** El bot viejo frenaba a unas 3 de la veta.
- **Nadie llama todavía a `aprender_canal`:** el bot no cambia de canal solo. No hace falta: están las 6 plantillas.

**Comprobado**
- Canal en vivo el 12/12: 115 lecturas seguidas, todas CH4. Sobre una muestra de capturas viejas leyó el canal en 380; se miraron
  60 recortes, los 10 de parecido más alto y más bajo de cada canal, y todos estaban bien.
- Se rompió `core/minero.py` de 17 formas y los tests las detectaron todas.

## Lo que necesito de Mateo
La prueba del canal, abajo.

## Sin comprobar
Salvo el canal, nada se probó contra el juego. Los tiempos son los del diseño; 90 unidades, 3 s de ausencia, 3 s sin roca y
12 unidades para «quedó lejos» los puse yo y hay que ajustarlos con los logs.

## Cómo validarlo
1. Tests: `.venv\Scripts\python.exe -m pytest -q`.
2. En el juego, solo el canal: `.venv\Scripts\python.exe -m tools.ver_chat` y cambiar de canal a mano. Tiene que salir
   `canal CHn` una vez por cambio, con el número correcto. Lo demás se prueba desde el paso 4.

## Probado por Mateo en el juego
12/12: entró a CH4, CH5 y CH6, y `ver_chat` leyó los tres bien. Con eso validó el paso.
