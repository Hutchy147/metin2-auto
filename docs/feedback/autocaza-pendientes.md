# Autocaza: pendientes por revisar

24/12/2026. Lo que vio Mateo con la autocaza andando; todavía no se investigó en el código.

## 1. Se desconecta y no vuelve a entrar

Cuando el personaje se desconecta, el bot no se vuelve a conectar. Parece que no reconoce la pantalla en la que quedó y no entra a
los canales, cuando debería reintentar la conexión.

Para revisar: qué pantalla queda después de la desconexión (captura a 800×600), si la reconexión (`tests/test_reconexion.py`) la
reconoce y por qué no elige canal.

## 2. Área donde tiene que quedarse

Definir el área de caza donde tiene que mantenerse el personaje. Si sale de esa área, que vuelva, pero **volviendo en movimiento**: con
la autocaza puede quedarse moviéndose y no hay que esperar a que se frene para traerlo de vuelta.

Para revisar: cómo se marca el área (minimapa o coordenadas), cada cuánto se mira y cómo convive la vuelta con la autocaza del juego.
