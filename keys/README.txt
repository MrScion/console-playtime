KEYS
====

This folder is empty on purpose: the app includes no keys and this project can't provide them.
It works without them; only the time of the games below will be missing. If you have the keys,
put them here with these exact names and restart the app.

ps3.json            PS3: Tomb Raider: Underworld, God of War, Resident Evil 4, Okami HD,
                    Resident Evil Code: Veronica X, Awesomenauts, ICO, Shadow of the Colossus
melee.json          GameCube: Super Smash Bros. Melee
soulcalibur2.json   GameCube: Soulcalibur II (Europe)
tekken.json         PS1: Tekken 2, Tekken 3 (Europe)


FORMAT   (hex = hexadecimal text; the values are only examples)

ps3.json
  {"system_key": "<32 hex: save manager key>",
   "filler": {"<position>": <byte>, "...": 0},
   "games": {"BLES00000": "<32 hex: secure_file_id>"}}

melee.json
  {"permutations": [[0,1,2,3,4,5,6,7], "... 7 lists"],
   "xor": [0, "... 13 numbers"]}

soulcalibur2.json
  {"key": 0}

tekken.json
  {"multiplier": 0, "increment": 0}
