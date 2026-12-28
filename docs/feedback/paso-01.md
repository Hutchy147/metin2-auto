# Paso 1 — Rescatar detectores, mapa y navegación del tag

Fecha: 12/12/2026. Commit: `62560ca`. Prompt: `docs/prompts/paso-01.md`.
Mateo aprobó la lista de archivos antes de copiar.

## Qué se agregó

| Archivo | Origen en el tag | Cambios |
|---|---|---|
| `core/posicion.py`, `chat.py`, `cartel.py`, `vista.py`, `mapa.py`, `camino.py`, `filtro_pos.py`, `giro.py`, `rumbo.py` | El mismo | Ninguno |
| `core/vetas.py` | `core/minado.py` | Módulo nuevo: solo las funciones de detección, con el código igual al original |
| `core/radar.py` | El mismo | Recortado (ver abajo) |
| `core_templates/chat/` (6) y `core_templates/vetas/` (7) | Los mismos | Ninguno |
| `mapas/templo_hwang*` (4) | Los mismos | Ninguno: es la versión commiteada en el tag |

- **`core/vetas.py`:** `buscar_veta`, `buscar_roca`, `buscar_roca_cerca`, `candidatas_roca`, `leer_nombre`,
  `confirma_nombre`, más lo que usan (`EtiquetaVeta`, `_dif` y sus constantes).
- **`core/radar.py`, lo que queda:** `puntos_verdes`, `a_mundo`, `Veta`, `valor_de`, `elegir_veta`.
- **`core/radar.py`, lo que se sacó:** las clases `Radar` y `Registro` y sus constantes.

## Qué no se tocó

- Pesca, autocaza y panel: sin diferencias con `main` en `auto_m2/`, `ui/`, `core/pescador.py` ni `core/pesca.py`.
- Nada está conectado al bot: el modo 7 todavía no existe.
- No se trajo nada de lo prohibido (`sondeo`, `turno`, `canal`, `juez`, `obs`, `situacion`, `verificar_zonas`,
  `explorador`, `tools/`). Ningún archivo rescatado los necesita.

## Decisiones para revisar

1. **`cartel.py` y `vista.py`** no estaban pedidos uno por uno, pero `vetas.py` los necesita.
2. **`elegir_veta` no cumple el diseño todavía.** Puntúa valor × 150 − distancia **en línea recta**; el diseño (sección 4)
   pide la Lágrima siempre primero y, entre comunes, la más cercana **por camino**. Además, `VALORES` deja en 0 las que no
   son lágrima, ébano, diamante ni oro blanco. Corresponde al paso 6.
3. **Detección de gente por manchas** (`cuerpos_en_pantalla`, `cuerpo_pegado`): no se trajo. La pide el paso 7. Ojo:
   `camino.py` recibe por parámetro una función `cerca()` para no marcar como bloqueada una celda cuando lo frena alguien;
   en el paso 6 hay que pasarle algo.
4. **`chat.py` conserva el defecto del diseño 7.2** a propósito: lo rehace el paso 2.

## Tests

`python -m pytest -q`: **263 passed** (antes, 131).

- Enteros: posición, chat, cartel, vista, camino, filtro de posición, giro y rumbo.
- `test_vetas.py`: 9 de los 66 tests de `test_minado.py`, los de detección. Los demás prueban la clase `Minero` vieja o
  funciones que no se trajeron.
- `test_radar.py`: afuera 5 tests, de `Radar` y `Registro`.
- `test_mapa.py`: afuera 1 test, que usaba `auto_m2/mapeo.py`, ya borrado.

## Hallazgo: el rumbo se puede leer del minimapa

`core/rumbo.py` (`leer_rumbo`) saca hacia dónde mira el personaje de la flechita amarilla del minimapa. En el tag **nadie
lo usaba** fuera de su test: `camino.py` calcula el rumbo moviéndose. Si lee bien, evita la calibración.

- **Límite:** el cursor tapa la flecha mientras se lee la posición; hay que alternar las lecturas.
- **Sin comprobar:** su precisión en capturas reales. Propuesta: medirla antes de decidir en el paso 6.

## Choque con el cambio `c0246ff` (teclas)

Ese cambio del diseño entró mientras se hacía este paso. Pide confirmar en el juego qué hacen A/D **antes** de rescatar
la navegación. `core/camino.py` ya estaba copiado, pero no está conectado a nada, así que no mueve al personaje.

**El código rescatado sí gira con A/D** (líneas 155, 219, 388 y 558). También sabe girar con Q/E mientras camina con W
(`calibrar_marcha`), y con `solo_marcha` usa solo W + Q/E para caminar. El valor por defecto de `solo_marcha` es `False`.

Lo que midió el bot viejo, según los logs de la PC principal:

| Tecla | Medición | Cómo |
|---|---|---|
| W + E | Entre 80 y 98 °/s, casi siempre 90 a 97 | Por la rotación de la imagen y por la posición |
| D | Entre 19 y 62 °/s, muy dispersa | Comparando el rumbo al caminar antes y después de apretarla |

Q/E giran de forma clara y pareja. Lo de D no demuestra que gire: un personaje que se desplaza de costado también puede
cambiar el rumbo medido. No contradice lo que dice Mateo.

**Propuesta para el paso 6:** caminar solo con W + Q/E, que es también lo que pidió Mateo, y dejar A/D para el destrabe.
Antes, una prueba a mano en el juego: parado en un lugar abierto, mantener D un segundo y mirar si el personaje se corre
de lugar, gira en el sitio o las dos cosas. No se cambió nada del código.

## Cómo validarlo

`.venv\Scripts\python.exe -m pytest -q` tiene que dar 263 passed. En el juego no hay nada para probar todavía.
