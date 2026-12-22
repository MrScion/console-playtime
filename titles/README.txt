TITLES
======

Optional. Without these files, games are named with the save's own text or their ID.

games.csv     PS1 and PS2. File public/games.csv from
              https://github.com/ambermemorydoll/ps2-play-history
list_*.json   Nintendo 3DS. Files jsons/list_GB.json, list_US.json, list_JP.json... from
              https://github.com/hax0kartik/3dsdb
titles.json   Other consoles, or titles you want to correct:
              {"gc": {"ID": "Title"}, "wii": {}, "wiiu": {}, "n3ds": {}, "nds": {}, "sfo": {}, "ps": {}}
              gc = GameCube, sfo = PS3 and PSP, ps = PS1 and PS2
              n3ds: 5 digits of the title ID (00307 for 0004000000030700)
              nds: 4-letter game code
