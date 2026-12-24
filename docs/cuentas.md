# Abrir cuentas desde el celular

Mateo pidió esto el 23/12/2026 y lo mostró en un video del launcher.

En el panel del celular, la tarjeta **🎮 Cuentas** lista todas las cuentas del launcher. Cada una tiene un botón **Abrir**. No hay botón para cerrar: «Apagar PC» cierra todo.

## Cuándo la abre

- **Con el bot quieto:** la abre enseguida.
- **Minando:** la pone en cola. Cuando el minero no ve más vetas y va a cambiar de canal (el tiempo muerto), frena Minar, abre las cuentas de la cola y vuelve a prender Minar en su ventana.
- **Con otro modo andando (Autocaza, Pesca, la tienda):** la abre cuando termine. El vigía revisa la cola cada pocos segundos.
- **Mientras abre una cuenta:** no se prende ningún modo y no se arma la tienda. Avisa «después».

## Los pasos

Todos están en `auto_m2/automatizador.py` (`_abrir_cuenta`) y `core/launcher.py`.

1. **Launcher:** si está cerrado, lo abre con `gfclient:///`. Lo trae al frente y va a Library → Metin2 → el botón chico con la
   personita y el nombre de la cuenta elegida, que abre la lista con todas. Está a la izquierda de «Settings», que no se toca.
   - El launcher es un navegador por dentro y Windows no deja leer sus botones. Por eso se lee la imagen con el OCR que trae Windows (`core/ocr.py`), sin instalar nada.
   - Al abrirse suele mostrar una publicidad encima. El bot la reconoce por su X redonda (`core_templates/launcher/cerrar_publicidad.png`),
     la cierra y sigue. Si no aparece, sigue igual; si aparece en el medio, la cierra y repite el clic. Si no se cierra, frena y avisa.
2. **La cuenta:** busca la fila por nombre exacto y pasa de página si hace falta (son 4 por página).
   - Si ya dice «Running», no hace nada.
   - Si no, aprieta el botón de jugar de esa fila: el de la izquierda, no la ruedita.
3. **La ventana:** espera la ventana METIN2 nueva y la lleva a su lugar. Así el bot sabe de qué cuenta es, y la tarjeta de la ventana muestra el nombre.
4. **Entrar al juego:** espera «Elegir Servidor».
   - **Tienda:** arma la tienda y la publica, como el botón Tienda (CH1, hutchyStore, carga y OK).
   - **Las otras cuentas:** usa lo mismo que «Volver al juego» (el último canal, «Jugar» con el personaje del primer lugar).
5. **Vuelta:** el bot vuelve a la ventana que manejaba antes. Avisa el resultado al celular.

Si algo no se ve como se espera, frena y avisa sin seguir tocando a ciegas. Por ejemplo: el launcher no carga Library, la cuenta no aparece en la lista o la ventana no aparece. Nunca escribe contraseñas.

## Configuración

Las cuentas van en `"cuentas"` de `config.json`, que no se sube al repo: el repo es público y los nombres de cuenta no tienen que
estar a la vista. En una compu nueva, después del `git pull`, hay que agregarlas a mano:

```json
"cuentas": [
  {"nombre": "<cuenta principal>", "rol": "principal", "pos": [0, 0]},
  {"nombre": "<cuenta chamana>", "rol": "chamana", "pos": [1104, 0]},
  {"nombre": "<cuenta tienda>", "rol": "tienda", "pos": [-816, 0]},
  {"nombre": "<otra cuenta>"}
]
```

- `nombre`: tal como aparece en la lista de Game account del launcher.
- `rol`: `principal`, `chamana` o `tienda` (la tienda arma y publica la tienda al entrar). Sin rol, solo entra al juego.
- `pos`: dónde va la ventana (esquina de arriba a la izquierda, en píxeles de Windows). Sin `pos`, en el medio del monitor principal.

Sin `"cuentas"`, la tarjeta del celular no muestra ninguna.

## Pendiente

- Minería con varias cuentas.
- Eventos de minería con tres cuentas.
