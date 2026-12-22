# `146_fix_save_only_entities`: Save-only entity fix

The game keeps a world's data in two files: the world data (`world_data.json`) and the progress of that playthrough (`savedata.json`).
Facilities and people added with the save editor may be only on the progress side.
Then, in the next scene, the game looks in `world_data.json`, cannot find them, and the process stops.

| Scene | What happens in the game without MODs |
| --- | --- |
| `Trade` (`売買する`) at shops, inns and blacksmiths (`340_shop_lineup`) | The trade screen does not open |
| A person you talk to for the first time, or a training hall instructor (building the person's details) | The process stops before the conversation or training. That person gets only the "details created" flag and stays with things such as the way of speaking missing |
| Colosseum `Enter Match` (`試合に出る`) then `Apply` (`申し込む`) | The match does not start |

It is OFF by default. It works only when you turn ON the setting `Look up save-only places and people on the save side` (`セーブにしか無い施設・人物をセーブ側から引かせる`).
Looking for facilities or people that are not in `world_data.json` cannot be called a clear game defect, and it does not happen in the game without MODs (only when added with the save editor).

When ON, only when the one being looked for is not in `world_data.json`, and only during that process, it makes the game look on the progress side.
The lineup and person details that are made go only into the progress side, and are not added to `world_data.json`.
Facilities and people that are in `world_data.json` are handled as the game has them (the lineup template, the person's details and the colosseum opponent are written to `world_data.json` too).

When this setting is ON, `340_shop_lineup` also shows `Trade` at inns and blacksmiths that are not in `world_data.json`. When OFF, it does not show it at inns and blacksmiths that are not in `world_data.json` (pressing it would stop the process).

| Setting | Meaning |
| --- | --- |
| Look up save-only places and people on the save side | Default OFF. If ON, it works in the three scenes above. If OFF, it does nothing |

People whose process stopped before this MOD was installed are not repaired. Many people with an empty way of speaking marked "created" were also made by the game in earlier versions, and they cannot be told apart.

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| Trading still does not open at a shop added in the editor | Is the setting ON? If `save only entities: off` appears in `out\modloader.log`, it is OFF. If ON, look for a `redirect on (shopping: …)` line in `out\save_only_entities.log`. If there is none, that shop was judged to be in `world_data.json` (the reason it stopped is different). Check what id the number in `KeyError` in `out\modloader.log` is |
| `redirect on` appears for an ordinary shop or person | It is a facility or person not in `world_data.json`. If you do not remember adding it in the editor, check that id in this file |

<!-- ja-source: 0=da39a3ee5e 1=fb8747be41 2=0238c0b9f7 -->
