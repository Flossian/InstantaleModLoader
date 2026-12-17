# `320_guild_adventurer_recruit`: Replenish adventurers at the guild

The game without this MOD creates 3 adventurers for a town at the land's first generation and never replenishes them.
Once they dwindle through hiring or deaths, `Talk to adventurers` (`冒険者達と話す`) at that town's guild
stays deserted from then on.

This MOD adds a `Recruit adventurers` (`冒険者を募集する`) button when the number of adventurers you can talk to in the list is at or below the set number.
Pressing it has the LLM write one new adventurer (up to 3 by setting)
and puts them in that town's guild.
The name, background, personality, manner of speech, and appearance are written on the spot,
and the strength is matched to the land's level (the higher of the adventurers present and the quest difficulty).
If the land has grown through `318_`, the adventurers who come are stronger by that much too.

| Setting | Meaning |
| --- | --- |
| Offer recruiting at or below | Default 1. The button appears only when the number of adventurers you can talk to in the list is at or below this. With 0, it does not appear until no one is left |
| Adventurers per recruit | Default 1. It waits for one LLM generation per person, so the more there are, the longer recruiting takes |

Recruiting costs no money.
While generating, the button shows the "..." waiting display (about ten-odd seconds to a minute per person, depending on the LLM's speed).

You can talk to the adventurers who come, and hire them and take them along, just like the others.
When you part ways, they go back to the list at that town's guild.
HP, skills, and the portrait are made empty and filled in by the game itself the first time you talk or fight.

## When you remove the MOD

Recruited adventurers are not written to the save or to the world's data. They are recorded in `state\modnpc\<world name>×<protagonist>.json`.
Remove the MOD and they are gone; put it back and they return.

- Those in your party are gone too, along with the items you gave them.
  Before removing the MOD, take the items back and part ways
- If you save in the middle of a conversation with one and remove the MOD, the game crashes when you continue.
  If you save with the adventurer list open and remove the MOD, the game crashes when you press a name left in the list.
  End the conversation, close the list, and save before removing the MOD
- If it crashed, put the MOD back and you can continue from where you were

They do not appear in tools that read the save (the save editor, or the carryover of `323_`).
Adventurers recruited up to version 9 remain in the save as the game's own people, and do not disappear even if you remove the MOD.

When the name the LLM answered overlapped an existing person and was renamed,
that name is recorded in `state\adventurer_recruit\<world name>x<protagonist>.json`,
and from the next recruitment it is listed in the prompt as an "unusable name".
Up to the 10 newest are recorded.

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| The button does not appear | Whether `out\adventurer_recruit.log` has an `offered` line. If not, the number in the list is above the setting, or the screen is not being recognized as the adventurer list |
| Nobody comes when I press it | The `mod_adventurer_recruit:` line in the same log. When the LLM's response could not be read, `募集をかけたが、応じる者は現れなかった。` (you put out a call, but no one answered) appears and nothing is made |
| After moving to another town, the shopkeeper has become a recruited adventurer (people recruited up to version 9) | `make_npc` before loader 1.9.0 did not advance the game's numbering registry `index['npc']`. The game assigns ids from there when generating a town, so they overlapped the recruited adventurer's id and replaced the shopkeeper's raw data (`GAME.md` §2.23). If a `make_npc: index['npc'] -> N` line appears in the same log, it is the fixed version |
| They come with a name different from the one the prompt answered | `120_` renames names that overlap an existing person before they are born. The `generate_character:` lines in `out\npc_name.log` show the names before and after and the person they overlapped. The pre-rename name is listed from then on under "unusable names" in the prompt (the `was renamed` lines in the same log) |
| It was made but does not appear in the list | The `modnpc: ... is in the world (hireable)` line in the same log. If there is none, the adventurer was not made. If there is `no adventurer roster in area`, they could not be put on the town's roster |
| A recruited adventurer is gone | Whether `out\modloader.log` shows that applying `320_guild_adventurer_recruit` failed. If you delete the record in `state\modnpc\`, they do not come back |
| I can recruit many times in the same town | By design. However, the button appears only when the list is at or below the set number, so it does not grow without limit |

<!-- ja-source: 0=da39a3ee5e 1=588ebcf568 2=d6d408e716 3=9c75f4a071 -->
