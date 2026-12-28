# Bots de referencia

Colección para **leer** cómo resuelven otros cada parte de un bot. Son submódulos: este repo guarda el enlace y el
commit exacto, no una copia del código (la mayoría no tiene licencia, así que no se puede republicar).
Para usar una idea, se escribe de nuevo acá; copiar código textual solo de los que tienen licencia, y cumpliéndola.

Revisado el 12/12/2026 leyendo el código. **No se ejecutó ninguno.** No correr sus `.exe`, `.bat` ni instaladores.

## Bajarlos

```
git fetch && git switch referencias-bots
git submodule update --init referencias/bots/Xian55__WowClassicGrindBot     # uno
git submodule update --init                                                 # todos (pesan: hay modelos e imágenes)
```

Los marcados con ⚠ traen ejecutables, DLL o drivers y no se bajan con ese comando. Conviene leerlos en GitHub.

## Por dónde empezar

1. **`Xian55__WowClassicGrindBot`** (WoW, C#, activo en 2026). El más parecido a lo que queremos: encuentra el nodo por
   color en el minimapa, camina con teclado girando, detecta trabas y recolecta. **Diferencia clave:** su rumbo se lo da
   un addon del juego; en Metin2 hay que sacarlo de otro lado (dos lecturas de posición caminando, o la flecha).
2. **`SirValecekLuis__Metin2Bot-OpenCV`** (Metin2, Python). Tiene un módulo de minería real: `modules/mining.py`.
3. **`learncodebygaming__opencv_tutorials`**, carpeta `009_bot` (Albion, Python). Recolector chico y claro, con máquina de estados.

## Por tema

Rutas relativas a `referencias/bots/<repo>/`.

### Ubicar la veta
| Repo | Dónde | Qué hace |
|---|---|---|
| Xian55__WowClassicGrindBot | `Core/Minimap/MinimapNodeFinder.cs`, `MinimapRowOperation.cs` | Filtra píxeles del minimapa por color, descarta los sueltos y promedia el grupo. Ignora el borde. Es nuestro cuadrado verde, con amarillo |
| SirValecekLuis__Metin2Bot-OpenCV | `modules/mining.py` `find_vein` | Busca la imagen de la veta en pantalla y elige la más cercana al centro |
| kecayn__Metin2-mineria | único `.py` | Plantillas de veta (amatista, fósiles, lágrima). Solo detecta: ni clic ni movimiento. 51 líneas |
| bearkillerPT__metinCV | `RodniaMT2/SimpleBot.py` | Máscara de color HSV distinta por mapa |

### Moverse con teclado
| Repo | Dónde | Qué hace |
|---|---|---|
| Xian55__WowClassicGrindBot | `Core/GoalsComponent/Navigation.cs` `AdjustHeading` | Corrige solo si el desvío pasa un mínimo; si es grande, **frena antes de girar** |
| Xian55__WowClassicGrindBot | `Core/GoalsComponent/PlayerDirection.cs` | Elige girar a izquierda o derecha por el lado corto y calcula cuánto mantener la tecla según el ángulo |
| geogio123__Racing-game-AI | `autopilot.py` `calculate_pid_steering` | Conduce con W + A/D mirando solo el minimapa, con control PID y zona muerta |
| tanjeffreyz__auto-maple | `src/routine/layout.py` `shortest_path` | Guarda los puntos por donde ya se caminó y arma el camino con esos (MapleStory, 2D) |
| jamnicki__metin2_vision_bot | `game_controller.py` `get_user_position`, `steer_*` | Lee las coordenadas del minimapa de Metin2 con OCR |

### Moverse con clics
| Repo | Dónde | Qué hace |
|---|---|---|
| learncodebygaming__opencv_tutorials | `009_bot/bot.py` `have_stopped_moving`, `click_backtrack` | Sabe que llegó comparando dos capturas; para volver, hace el clic espejado |
| Riczap__The-Gatherer | `bot_thread.py` `go_to` | Detecta minerales con YOLO y hace clic en el más cercano (Albion) |
| sarperavci__human_mouse | `human_mouse/mouse.py` | Mouse con curvas en vez de saltos |

### Minar y saber que terminó
| Repo | Dónde | Qué hace |
|---|---|---|
| SirValecekLuis__Metin2Bot-OpenCV | `modules/mining.py` `check_mining_state` | Busca tres imágenes en una zona fija: **éxito, falló, ya no hay veta**. Si falló, reintenta una vez; con tiempo máximo |
| predaalex__metin2-AI ⚠ | `farm-ore/main.py` | Lee el mensaje de éxito del chat con OCR, en varios clientes |
| Sheidaas__OpenBot ⚠ | `OpenBot/Modules/Farmbot/farmbot_module.py` `OnDigMotionCallback` | El minado dura golpes × tiempo por golpe. El dato sale de la memoria del juego: no copiable |
| learncodebygaming__opencv_tutorials | `009_bot/bot.py` `confirm_tooltip` | Confirma por el cartel que el mouse está sobre el mineral antes del clic |

### Recoger lo minado
| Repo | Dónde | Qué hace |
|---|---|---|
| SirValecekLuis__Metin2Bot-OpenCV | `game_utils.py` `gather_items` | Aprieta la tecla de recoger 2 a 4 veces al terminar |
| Xian55__WowClassicGrindBot | `Core/Goals/AutoGatherGoal.cs`, `WaitForGatheringGoal.cs` | Va al nodo y espera a que termine de juntar |

### Trabas y errores
| Repo | Dónde | Qué hace |
|---|---|---|
| Xian55__WowClassicGrindBot | `Core/GoalsComponent/StuckDetector.cs` | Escalera: saltar, empujar, girar, salir de costado, retroceder y rodear. Compara con la **menor distancia lograda**, no con la última lectura, y a los 20 s sin mejorar da el destino por inalcanzable |
| wakopik__metin2-farm-bot | `src/bot.cpp` `AntiStuckRecover` | Destrabe para Metin2 (C++, 11/2026): Esc y después **W, A, D, S, en ese orden**. Con W y S seguidas volvía al mismo punto donde estaba trabado |
| Kirazul__metin2-ai-farmer | `metin2_farm_bot.py` `handle_stuck_condition_1` y `_2` | Para piedras que no se pueden atacar: cada 5 s vuelve a mirar y, si sigue igual, prueba algo más fuerte |
| cpu100-PHANTOM__PHANTOM-Metin2-AI-Bot ⚠ | `src/phantom/app/main.py` `_anti_sucuk_hareketsiz_manevra` | Quieto: retrocede con S y sale de costado con A o D al azar, con espera mínima entre maniobras |

### Eventos y estados (muerte, canal, carga, captcha)
| Repo | Dónde | Qué hace |
|---|---|---|
| learncodebygaming__opencv_tutorials | `009_bot/bot.py` `BotState` | Máquina de estados mínima: buscar, moverse, minar, volver |
| Tigerly1__metin2bot | `metin_farm_bot/bots/ervelia/metinbot.py` | `respawn_if_dead`, `change_metin_respawn_or_channel` |
| jamnicki__metin2_vision_bot | `vision_detector.py` `is_loading`, `fill_non_clickable_wth_black` | Detecta la pantalla de carga; tapa la interfaz antes de buscar objetivos |
| Kirazul__metin2-ai-farmer | `metin2_farm_bot.py` | Varias ventanas con un solo dueño del mouse a la vez |
| cpu100-PHANTOM__PHANTOM-Metin2-AI-Bot ⚠ | `src/phantom/app/main.py` `_ensure_captcha_watcher` | Detecta el captcha e intenta resolverlo. A nosotros nos sirve solo la detección: frenar y avisar |

### Pesca
`vncsms__Metin2FishBot`, `handeveloper1__Metin2-FishBot-OpenCV-with-Python-`, `ishkabar__ogurbot-fishing`,
`mmtcoder__Metin2-FishBot` ⚠ (también tiene `CheckGameCoordinate.cs`, sobre coordenadas del juego; sin leer a fondo).

### Otros bots de Metin2 (revisados por arriba, sin leerlos a fondo)
`ethanjojo__metin2-bot` (Rust, 11/2026), `metecicek__Metin2-Farm-Bot`, `yuemkar__metin2-ultimate-bot`,
`muhammetsimssek__Metin2-AI-Vision-Bot`, `emanuelsoares97__metin2-yolo-detector`, `Mateodevv__Metin2-AI-Powered-Farmbot`,
`philipp-kurz__Metin2-Bot`, `nohachi__Mt2-Stone-Farm-Bot`, `nicoladarius__Metin2-Automatic-Farming-Bot`,
`FatihAvdan__metin2-opencv-bot`, `Tomdein__metin2-bot`, `TheRulokat__Metin2-Rulokats-Third-Hand`,
`mfcan10__NeuraBot-Metin2` ⚠, `davida209__Dabot-FarmBot` ⚠, y de Albion `a-Fig__Automated-Game-Bot`.

## Por qué los ⚠
- `Sheidaas__OpenBot`: se inyecta en el juego (DLL y un inyector `.exe`). Lo detecta el anticheat: solo leer la lógica.
- `predaalex__metin2-AI`: trae un driver con su `.exe` y una copia de OpenBot. Solo interesa `farm-ore/`.
- `davida209`, `mmtcoder`: traen el bot compilado en `.exe`.
- `cpu100-PHANTOM`, `mfcan10`: traen el driver Interception para simular teclado y mouse.

## Licencias
Con licencia en la raíz: `FatihAvdan`, `TheRulokat`, `bearkillerPT`, `emanuelsoares97`, `ethanjojo`, `geogio123`,
`learncodebygaming`, `nohachi` (GPL-3.0) y `wakopik`. Los otros 26 no tienen: solo leer, incluidos `Xian55` y `SirValecekLuis`.

## Descartados
- `Exaurportrays/Metin2-Bot-Helper-2026` y los `undetected bot for Windows 10/11` de WoW y BDO: cuentas distintas con el
  mismo texto, actualizados esta semana y casi sin código. Tiene pinta de malware (no lo comprobé). **No bajarlos.**
- `ikevin127/uBot-Rebuild`, `kaplan-025/metin2-python-hack-archive`, multihacks e inyectores: modifican el cliente.
- `metin2-bot.com`: pago, y la página no abre.
