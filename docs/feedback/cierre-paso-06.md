# Cierre del paso 6 y análisis de los registros del 12/12

Mateo (12/12, 21:16): dar el paso 6 por terminado, dejar todo anotado y poner el trabajo en pausa. Se sigue con los registros de las próximas corridas.

## Las corridas del 12/12 (14:13 a 21:55)
| Veta | Intentos buenos | Fallidos | Vetas agotadas |
|---|---|---|---|
| Lágrima de Cielo | 17 | 45 | 3 |
| Ébano | 14 | 29 | 2 |
| Diamante | 13 | 28 | 2 |
| Oro Blanco | 8 | 15 | 1 |

Un intento que falla es azar del juego, no un error del bot. Amatista y Cristal (15 buenos) fueron de las pruebas.

**Salió bien:** desde las 20:42 se recogieron todos los minerales; ruta y escalera sin quedar afuera; cambio de Diamante a Ébano por prioridad; vueltas de
canales; canal 1 lleno; y el ciclo entero de esperar, ver salir vetas, recorrer y picar un Ébano (21:23 a 21:53).

## Qué falló y por qué
| Cuándo | Qué | Causa | Estado |
|---|---|---|---|
| 16:44 y 16:45, Cristal | Dejó la veta a los 15 s | Tope sin picar | Las cuatro buenas ya no tienen tope |
| 16:55, Diamante; 17:11, Ébano | Inalcanzable | Del otro lado de la escalera, que todavía no usaba; adentro del carrusel | Escalera hecha; el carrusel se ignora |
| 19:45, Diamante | La dejó por tres jugadores, con medio anillo libre | Regla de los tres | Regla quitada |
| 20:23, Lágrima | 1 mineral sin recoger y 27 s parado | El cartel del mineral tapaba el de la veta | Arreglado; después, todos recogidos |
| 20:45 | Tres pociones de más | Leyó la vida en la pantalla de carga | Arreglado |
| 21:06, Ébano | 60 s corriendo contra un jugador y la dejó | `trabado-contra-otro.md` | Arreglado; falta verlo en el juego |
| 22:01, Lágrima, canal 1 | 4 min parado al lado sin picar | Estaba adentro del carrusel del este, en (195, 825). Había una esquina libre a 10 u y la tomó por alcanzable | Arreglado: a más de 4 u hacia adentro del carrusel no se elige |

**Muertes:** ninguna con el bot minando. La de las 20 h fue con el bot cerrado y el personaje parado al lado de una Amatista.

## Últimos cambios
- **No se abandona una veta buena** (Lágrima, Ébano, Diamante, Oro Blanco) por gente, por tiempo ni por quedar trabado. Sin hueco, espera al lado y mira
  de nuevo cada 2 s. Se deja si se agota, si aparece una mejor, si lo matan o si no llega por ninguno de los cuatro lados (la Lágrima, ni así).
- **Solo esas cuatro:** `tipos_extra` queda vacío.
- **Carruseles:** la ruta intenta pasar a 15 u, sin alargarse más de un 15 %. En los viajes de hoy pasa de 7 a entre 9 y 12 u, con 0 a 9 u más de camino.
  La excepción es una veta pegada al carrusel, donde no hay otra.

**Versión final en el juego (22:09 a 22:14):** seis canales en 3 min 30 s. El Ébano del canal 1 era la mejor, pero el canal se llenó: fue a la siguiente,
un Oro Blanco en el 5, y picó al primer clic.

## Cómo lanzarlo
`iniciar.bat` (como administrador) y la tecla 7 para minar; 0 frena. Los registros se guardan solos en `vetas/mineria/<fecha_hora>/` y en
`automatizador.log`. **El video no lo graba el bot:** hay que grabarlo aparte. El cambio de canal se apaga con `"cambia_canal": false` en
`mineria`, en `config.json` (local, no está en el repo).

## Pendiente
1. Ver en el juego: los pasos al costado cuando se traba, esperar con la veta llena, frenar en una Lágrima a mitad de la vuelta, retomar tras morir.
2. Distinguir mejor jugador de lugar libre: hoy se los reconoce porque se mueven. Más adelante lo decide la IA (Mateo).
3. El golpe del vecino pegado puede pasar por propio; el límite de distancia (`alcance_px`) ayuda.
4. La posición en el minimapa tapa los puntos de la izquierda: mientras camina puede no ver una veta nueva ahí.
5. Menores: calibrando puede rozar `sifon_izq`; el chat cuenta dos veces una línea que se desvanece; `vetas.csv` dice `desaparecio` en algunas agotadas.
