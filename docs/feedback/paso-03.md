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
3. **Una común se descarta tras 3 veces seguidas de 60 s sin resultado.** El diseño solo pedía la foto. La Lágrima sigue.
4. **«Nada para extraer» descarta la común 2 min.** Si no, volvería a elegir la misma. La Lágrima se vuelve a elegir mientras siga el punto.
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
| 2 | `eventos.csv` lleva el canal | No se rescató el lector de canal | `DiarioMineria.canal`, puesto a mano en la configuración | Pendiente de Mateo |
| 3 | Medir cuánto duran las vetas | `nueva_sesion` borra las sesiones viejas y deja 8 | Juntar las filas en un archivo fijo al conectarlo en el paso 4 | Pendiente |
| 4 | Avisos por Telegram | Sin decidir | Salen como evento `aviso`, con un TODO | Pendiente de Mateo |

## Lo que necesito de Mateo
Nada para validar este paso. Para el 4: si el canal se puede escribir a mano en la configuración.

## Sin comprobar
Nada se probó contra el juego. Los tiempos son los del diseño; 90 unidades, 3 s de ausencia, 3 s sin roca y 3 veces sin resultado
los puse yo y hay que ajustarlos con los logs.

## Cómo validarlo
El comando de los tests. En el juego no hay nada para probar hasta el paso 4.

## Probado por Mateo en el juego
_(No corresponde en este paso.)_
