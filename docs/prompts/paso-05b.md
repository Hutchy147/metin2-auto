# Paso 5b — Dividir el templo en dos secciones: arriba y abajo

**Objetivo:** que el bot sepa siempre de qué lado del acantilado está y de qué lado está la veta, y que solo pase de uno al
otro por la escalera. Va antes del paso 6, que es el que mueve al personaje. Diseño: sección 5, «Dos secciones».

**La idea (Mateo, 12/12):** el acantilado es **una línea que no se cruza**, no una zona ancha. La única conexión es la
escalera, con pie en (162, 886) y cabeza en (162, 860): solo se pasa de una sección a la otra en la X de la escalera. Si una
veta aparece abajo, pegada al acantilado, el bot no intenta llegar desde arriba: baja por la escalera.

En este mapa la Y crece hacia abajo: arriba es Y menor, abajo es Y mayor. El punto medio (161, 849) está arriba.

## De dónde partir

`mapas/templo_hwang.json` es igual al de la etiqueta `mineria-hasta-2026-12-11`. Ya se miró; lo que importa:

| Zona | Qué es | X | Y |
|---|---|---|---|
| `acantilado_oeste` | tramo oeste | 72 a 87 | 873 a 881 |
| `marca_7` | acantilado al oeste de la escalera | 84 a 156 | 862 a 880 |
| `marca_5`, `marca_4` | barandas de la escalera | 156 a 158 y 165 a 170 | 869 a 880 |
| `marca_6` | acantilado al este de la escalera | 172 a 244 | 862 a 879 |
| `sifon_izq`, `sifon_der` | embudo hacia la cabeza de la escalera | 150 a 159 y 169 a 178 | 851 a 862 |

- **La línea no es recta.** Va por Y ≈ 864 entre X 114 y 212, y por Y ≈ 878 hacia los dos extremos. El bot viejo decidía el
  lado con Y = 872 (`escalera_cruce_y`), y en el medio eso falla: según lo
  dibujado, (130, 868) ya está abajo, y con 872 daba arriba.
- **Las `marca_*` son aproximadas:** salieron de una imagen pintada a mano. Por eso hace falta mi ok sobre la línea dibujada.
- **Hay un agujero en X 170 a 172**, entre `marca_4` y `marca_6`, por donde un camino se puede colar.
- **Los extremos no están cerrados:** no hay nada dibujado con X menor a 72 ni mayor a 244.
- **Hay celdas marcadas como pisadas encima de la línea.** Las celdas son de 4×4 y la línea mide 1 o 2 unidades: las
  celdas no sirven para saber si se puede cruzar. Además, `Mapa.en_zona_prohibida` deja pasar por las `marca_*` ya pisadas.

En el tag, mirá `pasar_escalera` de `auto_m2/automatizador.py` y el test de la zona angosta de `tests/test_camino.py`.

## Qué hacer

1. **Definir la línea** en `mapas/templo_hwang.json` como una lista de puntos de oeste a este, sacada de las zonas de arriba,
   con la escalera como único hueco. Copia del archivo en `mapas/backups/` antes de tocarlo. Si un extremo no se sabe dónde
   termina, preguntame; no lo inventes.
2. **Mostrame la línea dibujada** sobre el mapa en una imagen, con la escalera, el punto medio y las dos secciones en colores
   distintos, y **esperá mi ok** antes de seguir con lo demás.
3. **`seccion(x, y)`** → `arriba`, `abajo` o `escalera`. Según la línea, no según una Y fija.
4. **`cruza_el_acantilado(a, b)`**: si el tramo recto entre dos puntos corta la línea fuera de la escalera. Se calcula con la
   geometría de los segmentos, no con celdas ni con zonas, para que no se cuele en diagonal ni por lo ya pisado.
5. **`tramos(desde, hasta)`**: por qué puntos pasar. Misma sección: directo al destino. Distinta: pie y cabeza para subir,
   cabeza y pie para bajar, y después el destino. Si ya está sobre la escalera, derecho a la salida: volver al pie choca con
   la baranda.
6. **La búsqueda de camino respeta la línea:** A* de `core/camino.py` nunca une dos celdas si el tramo la cruza.
7. **Vetas pegadas al acantilado:** la posición sacada del minimapa erra unas unidades y puede caer del lado equivocado. Si
   está a menos de ese error de la línea, usá la coordenada exacta del cartel al pasar el mouse. Si tampoco alcanza, no
   adivines: registralo en `eventos.csv` y decime.
8. **La distancia para elegir veta** es la del camino, pasando por la escalera si hay que cruzar.
9. Sacá `escalera_cruce_y` de `Config` en `core/minero.py`: lo reemplaza la línea.

No conectes esto al movimiento todavía: es del paso 6.

## Tests

- Una veta abajo, pegada a la línea, con el personaje justo arriba: los tramos pasan por la cabeza y el pie, nunca directo.
- Lo mismo al revés, y los dos en la misma sección: directo.
- (130, 868) da `abajo`, aunque su Y sea menor a 872 (salvo que yo corrija la línea).
- Ningún tramo cruza la línea fuera de la escalera: en diagonal, por X 170 a 172, ni por celdas ya pisadas.
- Sobre la escalera, de los dos lados, sigue derecho.

**Validación:** tests en verde y la imagen con la línea aprobada por mí. **Se puede probar en el juego** sin mover al bot:
una herramienta que lea la posición en vivo y diga la sección; yo camino arriba, abajo y por la escalera, y miro que acierte.

Commit, informe y feedback en `docs/feedback/paso-05b.md` (plantilla `docs/feedback/PLANTILLA.md`, más la tabla de
`docs/feedback/README.md`), con push a la rama. Después pará.
