# Recorrer los canales

12/12/2026. Pedido y reglas de Mateo: están en `docs/mineria-logica.md`, sección 6. Prendido por defecto desde el 25/12; se apaga con `"cambia_canal": false` en `mineria`.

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
- **Canal lleno** (Mateo, 12/12): al ver el aviso lo cierra, confirma que se cerró y sigue con el próximo, sin volver al mundo. Se prueba
  una vez por vuelta; en la siguiente se intenta de nuevo. Igual con un canal que falla.
  - Si se perdía el clic en el OK del aviso, el canal siguiente también parecía lleno. Ahora insiste hasta que se cierra.
  - Si mientras tanto se llenaba el canal del que salió, probaba siempre ese y terminaba. Ahora entra a cualquiera que tenga lugar.
  - Si no hay vetas y el 1 está lleno, espera en el canal donde está. Si no entra a ninguno de los seis en dos pasadas, avisa y frena.
- En los menús ya no se lee la vida: al cargar un canal leyó «4 %» y tomó tres pociones de más.
- Los golpes cortan la cuenta regresiva de «Salir»: se queda y prueba a los 20 s.
- Una veta que se descartó (no se pudo picar o llegar) no se vuelve a anotar por 20 min, para no ir y volver por ella.
- Mientras espera en el canal 1 alcanza con que aparezca cualquier veta nueva, también una que no sirve: las oleadas salen en todos los canales.

**Canal lleno, en el juego (21:07:50):** el 1 estaba lleno, lo detectó en 12 s y entró directo al 2.

## Sin comprobar en el juego
Golpes durante el cambio, la espera en el canal 1 y frenar en una Lágrima a mitad de la vuelta: solo con tests.
