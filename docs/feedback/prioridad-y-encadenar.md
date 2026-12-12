# Encadenar vetas y cambiar por prioridad

12/12/2026. Pedidos de Mateo después de los cuatro puntos.

## Resultado
Si termina una veta y hay otra conocida que sirve, va directo. Si aparece una de más prioridad, deja la actual, aunque la esté picando, y
va a la mejor; después vuelve a la que dejó, si sigue ahí. **Con tests; falta verlo en el juego.**

## Qué se tocó
- **Encadenar** ya andaba: el 12/12 a las 17:45:37 terminó una Amatista y a las 17:45:38 salió hacia un Cristal a 75 u. Ahora tiene test,
  y el descanso del ritmo empieza solo si no hay otra veta que sirva. Una vez que empezó, una común espera y una Lágrima lo corta.
- **Prioridad:** solo cambiaba por una Lágrima y caminando. `_cambiar_por_mejor` vale para todo el orden, yendo, picando o buscando lugar.
  A igual prioridad no cambia. Los `tipos_extra` van últimos, así que cualquiera de las cuatro les gana.
- **Punto ciego:** picando, el cartel de la posición tapa la franja izquierda del minimapa. Cada 10 s corre el mouse un momento y mira.

## Límite
El minimapa llega a unas 100 u. Una veta más lejos, que tampoco se vio antes, se encuentra recién volviendo al punto medio.

## Sin comprobar
Que mover el mouse al minimapa mientras pica no corte el picado en el juego. Al dejar una veta se pierde el intento en curso.

## Tests
449 passed, 1 skipped. Nuevo: `tests/test_prioridad_vetas.py` (12).

## Revivir y seguir (agregado el 12/12)
Minar ya revivía con la lógica del autocaza, pero se negaba a retomar (`Bot.reanudar`): era del paso 4, cuando no sabía caminar. Ahora
retoma, salvo con `al_lado`. Al volver mantiene F 3 s y G 2 s, que tienen tope, porque sin la cámara de arriba no reconoce la roca.

- Solo revive si el bot estaba prendido. Con el bot cerrado no hay quien lo haga.
- **Sin comprobar en el juego:** la vuelta completa después de una muerte, y si al revivir la cámara cambia.
- Si el que lo mató sigue al lado de la veta, vuelve ahí igual. Lo frena el tope de 3 muertes por hora.
