# Paso 0 — Lectura del diseño y choques con el código

Fecha: 12/12/2026. Sin código. Corresponde a `docs/prompts/00-general.md`, puntos 1 a 5.

## Comprobado

- **Hipótesis del chat (diseño 7.2): confirmada leyendo `_esperar_resultado` del tag.** La condición de falla era
  `chat.nuevo(fallo) or (crecio and chat.buscar(fallo))`: con un «falló» viejo a la vista, cualquier línea nueva que no
  fuera «satisfactoria» ni «nada» (que se miran antes) contaba como falla, incluido «Recibido». No se reprodujo en el juego.
- **Una parte de la hipótesis ya no valía en el tag:** un texto nuevo desconocido, sin «falló» a la vista, ya no contaba
  como resultado; se guardaba y se seguía esperando.
- **La navegación vieja llegaba bastante:** en los logs de la PC principal, 466 de 564 líneas «Resultado de caminar»
  dicen «llego» (83 %). El resto: 46 `sin_posicion`, 22 `abortado`, 16 `ruta_prohibida`, 14 `trabado`. Cada viaje puede
  estar escrito dos veces en el log, así que vale el porcentaje, no la cantidad.

## Qué hay en la PC principal que no está en el repo

- 105 capturas en `vetas/chat_nuevo/`. Ahí están las dos líneas que el diseño da por faltantes: «Minería finalizada.» y
  «Recibido Mineral Lágrima de Cielo». También aparece una que el diseño no contempla: «No puedes recoger este objeto
  ya que no lo ganaste.»
- 389 carteles, unas 30 copias viejas del mapa, los datos de entrenamiento del detector y sesiones con eventos `anim`
  (sirven para los umbrales del paso 5).
- El modelo del detector **no** está en esta PC: quedó en la 3060, renombrado a `hwang_v0_sin_mobs.pt`.

## Choques con el diseño

| # | Diseño | Realidad | Propuesta | Estado |
|---|---|---|---|---|
| 1 | Los pasos 7 y 8 usan el detector para contar gente y marcar puntos ocupados | El modelo da mAP50 1,0 en `propio`, pero 0,019 en `jugador` y 0,083 en `mob` (82 imágenes de validación) | Hacer el paso 11 antes del 8 | Pendiente |
| 2 | Avisar por Telegram (7.3 y paso 4) | El repo ya no tiene Telegram: `vigia.avisar` es log, sonido y HUD | Sacarlo del diseño | Pendiente |
| 3 | «Recibido» sale en rojo de sistema | En las capturas es del mismo rosa, BGR (200,200,255), que las demás líneas | Distinguirlo por texto, no por color | Pendiente |
| 4 | A/D mueven al personaje, Q/E giran la cámara (`c0246ff`) | `core/camino.py` gira con A/D | Caminar con W + Q/E; ver `paso-01.md` | Falta probar en el juego |

## Decidido por Mateo

- Los pasos 1 a 6 se hacen en la PC principal. Se pasa a la 3060 cuando haya que entrenar la IA.

## Trabajo perdido

Al borrar la minería se perdieron cambios sin commitear de la PC principal, que la etiqueta no tiene:
- `core/camino.py`: constante `SALIDA_ZONA = 4.0`, para poder salir de una zona prohibida cuando se está parado sobre su
  borde, con su test; y `calibrar()` girando hasta 3 veces si la segunda medición no avanzaba (esto último, nunca probado).
- Retoques del mapa del templo y de los dígitos del canal. La 3060 guardó una copia de los suyos.

El caso concreto era el rincón (210, 867), sobre el borde de `marca_6`: devolvía `ruta_prohibida`. Hay que rehacerlo en
el paso 6.
