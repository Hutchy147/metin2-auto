# Recorrer los canales

12/12/2026. Pedido y reglas de Mateo: están en `docs/mineria-logica.md`, sección 6. Se prende con `"cambia_canal": true` en `mineria`.

## Resultado
**En el juego (20:42 a 20:46): vuelta entera a los seis canales en 3 min 20 s, sin un fallo.** No había Lágrimas; anotó un Diamante en los
canales 1, 2 y 3, y volvió al 3 a minarlo. Cada cambio tardó de 32 a 38 s; son unos 5 s menos sin volver a acomodar la cámara, que al
entrar ya queda de arriba.

## Qué se tocó
| Archivo | Qué |
|---|---|
| `core/cambio_canal.py` y plantillas de `core_templates/canal/` | El cambiador de `mineria-hasta-2026-12-11`. El paso 1 pedía no traerlo; ahora lo pidió Mateo. Solo cambia que prueba Esc 4 veces, porque antes cierra el inventario |
| `core/recorrido.py` (nuevo) | Las reglas, sin tocar el juego |
| `core/minero.py`, `auto_m2/automatizador.py` | Enganche |

## Decisiones
- Una Lágrima que termina no obliga a irse: mina lo que sirva en ese canal y después recorre.
- Un canal lleno o que falla se saltea en esa vuelta. Si no entra a ninguno, avisa y frena.
- Los golpes cortan la cuenta regresiva de «Salir»: se queda y prueba a los 20 s.
- Una veta que se descartó (no se pudo picar o llegar) no se vuelve a anotar por 20 min, para no ir y volver por ella.
- Mientras espera en el canal 1 alcanza con que aparezca cualquier veta nueva, también una que no sirve: las oleadas salen en todos los canales.

## Sin comprobar en el juego
Canal lleno, golpes durante el cambio, la espera en el canal 1 y frenar en una Lágrima a mitad de la vuelta: solo con tests.
