# Notas para el paso 4

**Recoger cambió (decisión de Mateo, 12/12):** es solo spam de Z constante mientras mina, y listo. Ya está en el
diseño (7.2, 7.3 y 8) y en `paso-04.md`.

- Si el paso 3 dejó en `Config`, en los estados o en los tests algo del esquema viejo (tope de 6 Z, clic directo sobre
  el mineral y 3 Z más, Z pendientes tras «satisfactoria», confirmar con «Recibido», alerta o foto por mineral no
  recogido, clase `drop`), sacalo en este paso y decilo en el feedback.
- `no_es_tuyo` queda solo como registro (`z_bloqueada_ajeno` en `eventos.csv`), sin acción ni foto.
- El clic sigue siendo solo para picar la roca.
