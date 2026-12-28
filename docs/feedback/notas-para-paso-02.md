# Notas para el paso 2 (revisión del feedback de los pasos 0 y 1)

Revisión hecha sobre `paso-00.md` y `paso-01.md`. El paso 1 queda bien: rescató lo pedido, no tocó pesca, autocaza
ni el panel, y los tests dan 263 en verde. Se puede seguir con el paso 2.

## Lo que el paso 2 tiene que aplicar

1. **Clasificar por texto, no por color.** Todas las líneas del chat salen del mismo rosa, BGR (200,200,255),
   «Recibido» incluido. El filtro de color sirve para aislar el texto de la línea, pero la clase sale de comparar
   esa línea contra plantillas de texto. Ninguna clase se decide por el color.
2. **Clase nueva para «No puedes recoger este objeto ya que no lo ganaste.».** Es una recogida fallida (el objeto
   del piso no es nuestro), no una línea ajena. Sumala como clase propia, por ejemplo `no_es_tuyo`, para que el
   paso 4 pueda dejar de insistir con Z sobre ese objeto. Si Mateo decide otra cosa, se cambia.
3. **Usar las capturas que ya hay antes de pedir nuevas.** En la PC hay 105 recortes en `vetas/chat_nuevo`, entre
   ellos «Minería finalizada.» y «Recibido Mineral Lágrima de Cielo». Sacá de ahí las plantillas que faltan y
   usalos como casos de test reales además de los sintéticos. Pedile capturas a Mateo solo de lo que no esté.
   Las capturas no se suben al repo si tienen datos de la cuenta; las plantillas recortadas a la línea sí.

## Pendiente de decisión de Mateo (no aplicar todavía, no afecta al paso 2)

- **Detector:** la clase jugador da mAP50 0.019. Recomendación: reentrenarla antes del paso 7, que es el primero
  que cuenta gente.
- **Telegram:** no existe. Recomendación: sacarlo del diseño y avisar con `vigia.avisar` (log, sonido y panel) más
  la foto en el diario.
- **Teclas:** recomendación: caminar solo con W más Q/E (`solo_marcha`) y dejar A/D para el destrabe, después de que
  Mateo pruebe en el juego mantener D un segundo en campo abierto. Se resuelve en el paso 6.

## Para el paso 6 (anotado, no ahora)

- Volver a meter `SALIDA_ZONA = 4.0` en `camino` para salir del borde de una zona prohibida, y el reintento x3 de
  `calibrar`, que se perdieron sin commit.
