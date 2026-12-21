KEYS / CLAVES
=============

[EN] This folder is empty on purpose: the app includes no keys and can't provide them.
It works without them; only the time of the games below will be missing. If you have
the keys, put them here with these exact names and restart the app.

[ES] Esta carpeta está vacía a propósito: la app no incluye claves ni puede proporcionarlas.
Funciona sin ellas; solo faltará el tiempo de los juegos de abajo. Si tienes las claves,
ponlas aquí con estos nombres exactos y reinicia la app.

ps3.json            PS3: Tomb Raider: Underworld, God of War, Resident Evil 4, Okami HD,
                    Resident Evil Code: Veronica X, Awesomenauts, ICO, Shadow of the Colossus
melee.json          GameCube: Super Smash Bros. Melee
soulcalibur2.json   GameCube: Soulcalibur II (Europe / Europa)
tekken.json         PS1: Tekken 2, Tekken 3 (Europe / Europa)


FORMAT / FORMATO   (hex = hexadecimal text / texto hexadecimal; the values are only examples / los valores son solo ejemplos)

ps3.json
  {"sistema": "<32 hex: save manager key / clave del gestor de partidas>",
   "relleno": {"<position / posición>": <byte>, "...": 0},
   "juegos": {"BLES00000": "<32 hex: secure_file_id>"}}

melee.json
  {"permutaciones": [[0,1,2,3,4,5,6,7], "... 7 lists / 7 listas"],
   "xor": [0, "... 13 numbers / 13 números"]}

soulcalibur2.json
  {"clave": 0}

tekken.json
  {"multiplicador": 0, "suma": 0}
