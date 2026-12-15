# Corridas del 13 y 14/12: trabadas y bugs

Registros: `vetas/mineria/20261213_124932`, `_131724`, `_155057`, `_181415` y `20261214_004001` (unas 7 h en total). La extracción
anduvo bien: con la roca a la vista, pica, recoge y deja la veta al agotarse. Lo que falló fue quedarse quieto.

## Trabadas (más de 2 min sin progreso)
| Cuándo | Dónde | Cuánto | Qué hacía | Causa |
|---|---|---|---|---|
| 13/12 15:58 a 16:05 | CH3, Lágrima (222, 773), parado en (224, 792) | 7 min | Cada viaje se cortaba a los 0,5 s con `punto_nuevo` (1326 veces) | Apareció un punto sin nombre. Los nombres se leen en BUSCAR o al buscar una veta mejor, y yendo a una Lágrima no se busca nada mejor: el punto quedaba sin leer y cortaba todos los viajes |
| 13/12 16:13 a 18:13 | CH1 a CH6, parado en (201, 870), pegado al acantilado | 2 h | `ruta_prohibida` a cualquier destino, también después de cambiar de canal (392 veces) | Al trabarse marcó como bloqueada la celda de adelante (50, 218). Desde ahí el resto de las celdas vecinas tocan la línea del acantilado: el planificador no encontró ninguna ruta, ni al punto medio ni a las vetas |
| 13/12 18:21 a 19:35 | CH5, Ébano (158, 787), parado en (150, 795) | 74 min | PICAR y REUBICAR `sin_roca` cada 4,5 s (471 capturas) | La veta está dentro de `marca_10`, al pie de la columna blanca. La parada más cercana queda a 7 a 11 u: la roca no entra en el radio de búsqueda de la pantalla (320 px). Sin roca, REUBICAR no hace nada y vuelve a PICAR |
| 14/12 01:16 a 02:29 | CH5, Lágrima (173, 904), parado en (172, 904) | 73 min | Lo mismo: `sin_roca` (474 capturas) y el aviso cada 10 min | La Lágrima se agotó con 5 a 7 jugadores picando. El «Nada para extraer» no le llegó porque no estaba picando, y la flecha del minimapa tapa el punto: la veta seguía contando como vista |

## Otros
| Cuándo | Qué | Causa | Estado |
|---|---|---|---|
| 13/12 14:16 a 14:25 | 12 cambios de canal fallidos y Minar terminó | «No llegué a Seleccionar personaje»: el juego quedó en el menú de desconexión (lo vio la vigía a las 14:25) | Sin tocar: es el servidor o la conexión |
| 13/12 13:44 a 13:54 y 14/12 00:47 a 00:55 | 8 a 10 min en el punto medio del CH1 | Fase `esperar` del recorrido, entre oleadas | Correcto |

## Arreglos
- **Sin roca:** a la tercera vez seguida, si la veta está a más de 7 u prueba desde otro lado, y después de los cuatro lados la deja
  y no la elige por 10 min (también una Lágrima: desde ningún lado se vio la roca). Si está a 7 u o menos, se corre un paso al costado
  por si alguien la tapa; a la sexta la da por ida (~30 s). Si el minimapa la vuelve a mostrar se la elige de nuevo; la segunda vez en
  el mismo lugar, se veta 10 min.
- **Punto sin leer:** yendo a una Lágrima ya no corta el viaje.
- **Sin ruta:** olvida las celdas que bloqueó en la corrida a menos de 8 u; si tampoco hay ruta, un paso atrás y otro intento. Las
  bloqueadas del archivo del mapa no se tocan.

Tests: `tests/test_sin_roca.py`.

## 15/12 en vivo (con los arreglos)
| Cuándo | Veta | Llegó en | Intentos | Éxitos | Trabadas |
|---|---|---|---|---|---|
| 01:14 a 01:24 | Lágrima CH1 (168, 835), a 15 u | 12,6 s | 22 | 6 | 0 |
| 01:32 a 01:41 | Lágrima CH3 (100, 799), a 80 u | 21 s | 37 (con la siguiente) | 13 | 0 |
| 01:41 a 01:48 | Lágrima CH3 (123, 854), a 58 u | 15 s | | | 0 |

Todos los intentos golpearon al primer clic; ningún `sin_roca`. Entre oleadas recorre los 6 canales (~30 s cada cambio) y espera en
el CH1, como debe.

Frenadas de ese día, todas causadas desde afuera y ya evitadas:
- 01:10 y 01:29: otra ventana tomó el foco (el visor de la IA; el cartel del firewall que abrió una prueba que escuchaba en la red).
  Las pruebas de red ahora escuchan solo en 127.0.0.1.
- 01:49: el inventario pedido desde el celular en medio de un cambio de canal: ahora se rechaza («ahora no»).
- 01:51: cerrar el bot en medio de un cambio de canal dejó el juego en «Seleccionar personaje». Nueva orden `jugar` (y botón en el
  celular) que solo actúa en esa pantalla.

Nuevo ese día: cierre automático de la ventana de equipamiento (tapa el minimapa), panel del celular (`movil.bat`), vigía del chat con
OCR (avisa si hablan de bots; a las 01:16 alguien escribió «pinches bots»), íconos de aviso (`core_templates/avisos/`, para la cartita
del mensaje directo) e inventario desde el celular (cierra el equipamiento, corre el mouse y manda el panel solo).

Datos para la IA: 3 `intento_lugar` (hacen falta 30 para entrenar; sale uno o dos por veta).
