# Console Playtime (Tiempo de consolas)

*[Read in English](README.md)*

> **Beta.** Todavía en pruebas y sin versión publicada. Puede haber errores: fíjate en la fiabilidad que acompaña a cada tiempo.

Aplicación de Windows que busca partidas guardadas de consolas clásicas en las carpetas que elijas y lista cada juego con su tiempo, veces jugado, última vez, ID, tarjeta o perfil y fiabilidad del dato. El resultado se exporta a Excel.

Está pensada para consolas cuyo tiempo de juego no se puede consultar por una API: no busca Xbox One/Series, PS4/PS5 ni Switch. **Solo lee**: no modifica ninguna partida ni se conecta a internet.

## Uso

Aún no hay descarga: [compílala](#desarrollo) o ejecútala desde el código. Añade una o varias carpetas (también arrastrándolas) y pulsa **Buscar partidas**. Al elegir un juego se ven debajo todas sus partidas. Con el botón derecho puedes abrir la carpeta, cambiar el título o excluir partidas que no sean tuyas; lo excluido no cuenta ni se exporta, y se recupera con «Mostrar excluidos». `F5` busca, `Ctrl+F` filtra y `Ctrl+E` exporta.

El tiempo de un juego es el de su partida o registro más largo; nunca se suman.

### Perfiles

El botón **Perfiles** elige de quién son las partidas que se cuentan. Se distinguen los perfiles de Xbox 360, las cuentas de PSN en PS3 y los usuarios de Wii U. Con doble clic se les cambia el nombre, y dos perfiles con el mismo nombre se tratan como la misma persona. Las demás consolas no guardan quién jugó: sus partidas van en «Sin perfil».

## Qué reconoce

| Consola | Ficheros | Qué se obtiene |
|---|---|---|
| PS1 | `.mcr .mcd .mc .gme .vmp .psv` (128 KB), registro de DuckStation | Partidas; tiempo en algunos juegos |
| PS2 | Tarjetas `.ps2`, carpetas de PCSX2, `.psu`, `.psv`, `history`, registro de PCSX2 | Arranques y última vez de cada disco; tiempo en algunos juegos |
| PS3 | Carpetas con `PARAM.SFO`, registro de RPCS3 | Tiempo, si el juego lo escribe en el texto de la partida o en un campo conocido |
| PSP | Carpetas con `PARAM.SFO`, `ppsspp.ini` | Tiempo, si el juego lo escribe |
| Xbox 360 | Paquetes de partida y perfiles (STFS), `FFFE07D1.gpd` | Última vez de los juegos del perfil; tiempo en algunos |
| GameCube | `.gci`, `.gcs`, tarjetas `.raw`/`.gcp`, registro de Dolphin | Fecha; tiempo en algunos juegos |
| Wii | `title\00010000\…`, registro de Dolphin | Fecha y tiempo del emulador |
| Wii U | Carpetas `00050000…`, `PlayStats.dat` | Con `PlayStats.dat`, tiempo y arranques de todo |
| Nintendo 3DS | Copias de JKSM/Checkpoint, Citra/Azahar, `pld.dat` | Con `pld.dat`, tiempo y arranques de todo |
| Nintendo DS | `.sav` en una carpeta `DS`/`NDS`, `.dsv` | Fecha |
| Dreamcast | VMU de 128 KB | Fecha |
| Otras | Registros `.lrtl` de RetroArch | Tiempo y última vez |

`pld.dat`, las VMU, `.gme`, `.gcs` y las tarjetas completas de GameCube se han programado según su documentación, sin probarlos con un fichero real.

### Fiabilidad

- **Confirmado**: lo escribe el juego o el emulador, o es un campo documentado.
- **Muy probable / Probable**: el contador encaja, pero no se ha comprobado dentro del juego.
- **Dudoso**: puede ser otro dato.

## Claves y títulos (opcional)

Junto al programa hay dos carpetas vacías, `keys` y `titles`. La aplicación funciona sin rellenarlas. Si tienes los ficheros, ponlos ahí **con estos nombres exactos** y reinicia la aplicación:

| Fichero | Para qué hace falta |
|---|---|
| `keys\ps3.json` | Partidas cifradas de PS3: Tomb Raider: Underworld, God of War, Resident Evil 4, Okami HD, Resident Evil Code: Veronica X, Awesomenauts, ICO y Shadow of the Colossus |
| `keys\melee.json` | Super Smash Bros. Melee (GameCube) |
| `keys\soulcalibur2.json` | Soulcalibur II (GameCube, Europa) |
| `keys\tekken.json` | Tekken 2 y Tekken 3 (PS1, Europa) |
| `titles\games.csv` | Títulos de PS1 y PS2 por ID. Es `public/games.csv` de [ps2-play-history](https://github.com/ambermemorydoll/ps2-play-history) |
| `titles\titles.json` | Títulos de las demás consolas |

**No se incluye ninguna clave, y este proyecto no puede proporcionarlas.** El formato de cada fichero está en [`keys/README.txt`](keys/README.txt) y [`titles/README.txt`](titles/README.txt). Cuando una partida necesita una clave que no tienes, sus observaciones dicen qué fichero falta. Las copias de PS3 ya descifradas se leen sin claves. Sin los ficheros de títulos, los juegos salen con el texto de la partida o su ID.

Si la ejecutas desde el código, usa las carpetas `keys` y `titles` del repositorio: git ignora todo lo que pongas en ellas, salvo su README.

## Desarrollo

Python 3.13 en Windows. `tiempo_consolas\escaner.py` busca, `formatos.py` lee cada formato, `ps3.py` trata las partidas de PS3, `complementos.py` carga las carpetas `keys` y `titles` y `juegos.py` dice dónde guarda cada juego su tiempo (ahí se añaden los nuevos).

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt pyinstaller
    .venv\Scripts\python app.py
    .venv\Scripts\python -X utf8 -m unittest discover tests
    powershell -File build.ps1

La última orden crea `dist\TiempoConsolas.exe` y `dist\TiempoConsolas.zip`, con las dos carpetas vacías y listo para compartir. Las pruebas usan datos y claves inventados: no hacen falta partidas reales ni se incluye ninguna. Los ajustes y el último resultado se guardan en `%APPDATA%\TiempoConsolas`.

## Créditos y licencia

Este proyecto se apoya en lo que otros averiguaron o documentaron. La lista completa, con enlaces y licencias, está en el [README en inglés](README.md#credits). No se incluye ningún fichero de esos proyectos.

Licencia [MIT](LICENSE). Sin relación con Sony, Microsoft, Nintendo, Sega ni ninguna editora de juegos.
