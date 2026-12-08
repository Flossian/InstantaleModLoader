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

The adventurers made remain in the save as the game's own `npcs` entries.
They do not disappear even if you remove the MOD (this falls outside "removing the MOD restores everything completely").
HP, skills, and the portrait are made empty and filled in by the game itself the first time you talk or fight.

When the name the LLM answered overlapped an existing person and was renamed,
that name is recorded in `state\adventurer_recruit\<world name>x<protagonist>.json`,
and from the next recruitment it is listed in the prompt as an "unusable name".
Up to the 10 newest are recorded.

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| The button does not appear | Whether `out\adventurer_recruit.log` has an `offered` line. If not, the number in the list is above the setting, or the screen is not being recognized as the adventurer list |
| Nobody comes when I press it | The `mod_adventurer_recruit:` line in the same log. When the LLM's response could not be read, `募集をかけたが、応じる者は現れなかった。` (you put out a call, but no one answered) appears and nothing is made |
| After moving to another town, the shopkeeper has become a recruited adventurer | `make_npc` before loader 1.9.0 did not advance the game's numbering registry `index['npc']`. The game assigns ids from there when generating a town, so they overlapped the recruited adventurer's id and replaced the shopkeeper's raw data (`GAME.md` §2.23). If a `make_npc: index['npc'] -> N` line appears in the same log, it is the fixed version |
| They come with a name different from the one the prompt answered | `120_` renames names that overlap an existing person before they are born. The `generate_character:` lines in `out\npc_name.log` show the names before and after and the person they overlapped. The pre-rename name is listed from then on under "unusable names" in the prompt (the `was renamed` lines in the same log) |
| It was made but does not appear in the list | The `make_npc: created` and `enroll:` lines in the same log. If `enroll: ... via nothing`, it could not be written to the roster. The procedure to confirm which roster the game builds the list from is in VERIFICATION.md §3.39 |
| I can recruit many times in the same town | By design. However, the button appears only when the list is at or below the set number, so it does not grow without limit |

<!-- ja-source: 0=da39a3ee5e 1=f2201031a7 2=0029b10dd0 -->
