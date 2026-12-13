# Trabado contra otro jugador

12/12/2026. Mateo: «se trabó contra un personaje y se quedó corriendo sin llegar. Cuando se traba tiene que buscar lugar moviéndose muy
poco a la derecha o a la izquierda hasta encontrar hueco y llegar».

## Qué pasó (Ébano, canal 6, 21:06:17 a 21:07:30)
1. Llegó y vio tres vecinos. Su lado estaba ocupado y buscó otro.
2. El vecino de la izquierda se quedó quieto unos segundos. Los vecinos se reconocen porque se mueven: ese lugar pasó por libre.
3. El clic «en el piso» cayó sobre ese jugador. El clic siguiente en la roca lo dejó empujándolo.
4. Las piernas de correr pasaron por golpes de pico (cambio 0,197; el mínimo es menor). Estuvo 60 s en MINAR y descartó la veta.

## Cómo se distingue
Distancia en pantalla del personaje al aro de la roca, en el video de la corrida: **picando 49 a 52 px (38 intentos), trabado 74 a 75**. El límite
es 57. Está en `Minero._sin_alcance`.

## Qué hace ahora
- Trabado (quieto y la roca fuera de alcance): se sabe a 1,2 s del clic. También se mira mientras pica.
- Da un paso corto de unos 30 px al costado donde hay hueco y vuelve a hacer clic en la roca. Tres para un lado; si no entra, prueba el otro,
  hasta nueve. Después busca lugar dando la vuelta, como antes.
- Un lugar que se vio ocupado se recuerda 8 s, aunque el vecino deje de moverse.

## Comprobado
Con los dos cuadros reales y con un juego simulado con gente que no se atraviesa: entra en uno o dos pasos, unos 6 s. **Falta verlo en el juego.**
