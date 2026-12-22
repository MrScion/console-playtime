# Console Playtime

A Windows app that looks for savegames of classic consoles in the folders you choose and lists every game with its play time, times played, last played date, ID, memory card or profile, and how reliable the figure is. The result can be exported to Excel.

It is meant for consoles whose play time can't be queried through an API, so it doesn't look for Xbox One/Series, PS4/PS5 or Switch saves. It is **read-only**: it never modifies a savegame and never connects to the internet.

![Main window, with made-up data](docs/screenshot.png)

## Usage

Download `ConsolePlaytime.zip` from the [latest release](https://github.com/MrScion/console-playtime/releases/latest), extract it anywhere and open `ConsolePlaytime.exe`; there is nothing to install. The program isn't signed, so Windows may show a warning the first time.

Add one or more folders (drag and drop works) and press **Scan for saves**. Select a game to see all its saves below. Right-click to open the folder, change the title or exclude saves that aren't yours. `F5` scans, `Ctrl+F` filters and `Ctrl+E` exports.

A game's time is that of its longest save or record; times are never added up. The **Profiles** button picks whose saves count: Xbox 360 profiles, PSN accounts on PS3 and Wii U users.

## What it recognises

| Console | Files | What you get |
|---|---|---|
| PS1 | `.mcr .mcd .mc .gme .vmp .psv` (128 KB), DuckStation record | Saves; time in some games |
| PS2 | `.ps2` cards, PCSX2 folders, `.psu`, `.psv`, `history`, PCSX2 record | Launches and last played date of every disc; time in some games |
| PS3 | Folders with `PARAM.SFO`, RPCS3 record | Time, if the game writes it in the save's text or in a known field |
| PSP | Folders with `PARAM.SFO`, `ppsspp.ini` | Time, if the game writes it |
| Xbox 360 | Save packages and profiles (STFS), `FFFE07D1.gpd` | Last played date of the profile's games; time in some |
| GameCube | `.gci`, `.gcs`, `.raw`/`.gcp` cards, Dolphin record | Date; time in some games |
| Wii | `title\00010000\…`, Dolphin record | Date, and the emulator's time |
| Wii U | `00050000…` folders, `PlayStats.dat` | With `PlayStats.dat`, time and launches of everything |
| Nintendo 3DS | JKSM/Checkpoint backups, Citra/Azahar, `pld.dat` | With `pld.dat`, time and launches of every game, demo, DSiWare and DS cartridge |
| Nintendo DS | `.sav` in a `DS`/`NDS` folder, `.dsv` | Date |
| Dreamcast | 128 KB VMU images | Date |
| Others | RetroArch `.lrtl` logs | Time and last played date |

VMU images, `.gme`, `.gcs` and full GameCube cards were written from their documentation and haven't been tested with a real file.

### Nintendo 3DS activity log

`pld.dat` holds the play time of the whole console. To get it, on a 3DS with custom firmware, open [JKSM](https://github.com/J-D-K/JKSM), go to **System Titles → Activity Log → SysSave Data** and create a backup. Then add the SD card, or a copy of its whole `JKSV` folder, to the app: JKSM also writes there the names of the installed games. For games no longer installed, see `list_*.json` [below](#keys-and-titles-optional).

If the console clock was set back at some point, the affected dates are marked as unreliable and the notes say after which date the game was really played. The times don't depend on the clock. System applications are left out, except StreetPass Mii Plaza, Face Raiders and AR Games.

### Reliability

- **Confirmed**: written by the game or the emulator, or a documented field.
- **Very likely / Likely**: the counter fits, but it wasn't checked inside the game.
- **Doubtful**: it could be something else.

## Keys and titles (optional)

Next to the program there are two empty folders, `keys` and `titles`. The app works without filling them in. If you have the files, put them there **with these exact names** and restart the app:

| File | Needed for |
|---|---|
| `keys\ps3.json` | Encrypted PS3 saves: Tomb Raider: Underworld, God of War, Resident Evil 4, Okami HD, Resident Evil Code: Veronica X, Awesomenauts, ICO and Shadow of the Colossus |
| `keys\melee.json` | Super Smash Bros. Melee (GameCube) |
| `keys\soulcalibur2.json` | Soulcalibur II (GameCube, Europe) |
| `keys\tekken.json` | Tekken 2 and Tekken 3 (PS1, Europe) |
| `titles\games.csv` | PS1 and PS2 titles by ID. It is `public/games.csv` from [ps2-play-history](https://github.com/ambermemorydoll/ps2-play-history) |
| `titles\list_*.json` | Nintendo 3DS titles by ID. They are `jsons/list_GB.json`, `list_US.json`… from [3dsdb](https://github.com/hax0kartik/3dsdb) |
| `titles\titles.json` | Titles for the other consoles, or corrections |

**No keys are included, and this project can't provide them.** The format of each file is explained in [`keys/README.txt`](keys/README.txt) and [`titles/README.txt`](titles/README.txt). When a save needs a key you don't have, its notes say which file is missing. Already decrypted PS3 copies are read without keys. Without the title files, games are named with the save's own text or their ID.

When running from source, use the `keys` and `titles` folders of the repository: git ignores everything in them except their README.

## Development

Python 3.13 on Windows. In `console_playtime`, `scanner.py` searches, `formats.py` reads each format, `ps3.py` handles PS3 saves, `userfiles.py` loads the `keys` and `titles` folders and `games.py` says where each game keeps its time (new games go there).

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt pyinstaller
    .venv\Scripts\python app.py
    .venv\Scripts\python -X utf8 -m unittest discover tests
    powershell -File build.ps1

The last command creates `dist\ConsolePlaytime.exe`, and `dist\ConsolePlaytime.zip` with the two folders empty, ready to share. The tests use made-up data and keys: no real savegames are needed or included. Settings and the last result are kept in `%APPDATA%\ConsolePlaytime`.

## Credits

This project relies on what these ones found out or documented. None of their files are included here.

- [ps2-play-history](https://github.com/ambermemorydoll/ps2-play-history) (GPL-3.0): the PS2 `history` file, and the PS1/PS2 title list that can be added.
- [Apollo Save Tool](https://github.com/bucanero/apollo-ps3) and [apollo-patches](https://github.com/bucanero/apollo-patches), by bucanero (GPL-3.0): structure of PS3 saves, and time fields of Resident Evil 4, Code: Veronica X, ICO and Silent Hill.
- [game-tools-collection](https://github.com/RyudoSynbios/game-tools-collection), by RyudoSynbios (MIT): time fields of Soulcalibur II, Resident Evil 0, Sonic Adventure 2: Battle, Tekken 2 and Tekken 3.
- [OkamiHD-Reverse-Engineering](https://github.com/Shintensu/OkamiHD-Reverse-Engineering) (MIT): unit of Okami's time.
- [3DS-ActivityLog](https://github.com/HarshNarayanJha/3DS-ActivityLog) (BSD-3-Clause): `pld.dat` format.
- [JKSM](https://github.com/J-D-K/JKSM), by J-D-K (GPL-3.0): makes the `pld.dat` backup and the list of installed titles.
- [3dsdb](https://github.com/hax0kartik/3dsdb), by hax0kartik (no license stated): the 3DS title lists that can be added.
- [3dbrew](https://www.3dbrew.org/wiki/Title_list): title IDs of the games built into the 3DS.
- [LM2_SaveEditor](https://github.com/TollyH/LM2_SaveEditor): Luigi's Mansion 2 time field.
- [melee-gci-compiler](https://github.com/dansalvato/melee-gci-compiler) (MPL-2.0) and the [Melee decompilation](https://github.com/doldecomp/melee): how Super Smash Bros. Melee saves are encoded and what their counters mean.
- [OpenGOAL](https://github.com/open-goal/jak-project) (ISC): Jak and Daxter save tags.

Built with [PySide6](https://doc.qt.io/qtforpython-6/) (LGPL-3.0), [openpyxl](https://openpyxl.readthedocs.io/) (MIT) and [PyInstaller](https://pyinstaller.org/).

Not affiliated with Sony, Microsoft, Nintendo, Sega or any game publisher.

## License

[MIT](LICENSE)
