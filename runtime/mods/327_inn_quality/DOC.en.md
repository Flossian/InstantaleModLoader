# `327_inn_quality`: Room class and the effects of being an inn regular

In the game without this MOD, a 10G room and a 1000G room have the same effects, so there is no reason to choose an expensive room.
Both HP and party members' recovery are fully restored in any room.
This MOD adds three meanings to the class.

## 1. A pricier room lets you do more in one stay

In the game without this MOD, one stay gives one activity (training, rest, labor, socializing, begging), and you cannot do the next activity unless you pay the room price and 3 months or more again.
With a pricier room, you can do multiple activities for the same room price and the same number of days.

| Room | Number of activities (default) |
| --- | --- |
| Doghouse | 1 |
| Simple Bed | 1 (as before) |
| Private Room | 2 |
| Luxury Room | 3 |

After you finish one activity, while some remain, the choice of activities lines up once more before `Stay longer` (`まだ宿泊する`) and the option to finish the stay.
Even if you quit the game in the middle of a stay, the rest continues the next time you play.
The wording and contents are the game's own activities, and all this MOD adds is the rearrangement.

## 2. The innkeeper remembers regulars

With each stay, the innkeeper's affinity rises by the room's class (default Doghouse 0 / Simple Bed +1 / Private Room +2 / Luxury Room +4).
The part raised by stays stops at a cumulative +20 per innkeeper.
This covers from the first-meeting `Wary` (`警戒心がある`) to `Doesn't dislike` (`嫌いではない`), and beyond that is the range you build through conversation.
The part where affinity moves through conversation is not counted toward this cap.

When you talk to the innkeeper, one line of stay history is put into the text passed to the AI.

```text
[As an inn guest] The player has stayed at the inn 5 times so far (Private Room x2, Luxury Room x3). The last stay was 12 days ago.
```

The record goes into `state\inn_regular\<world name x protagonist name>.json`, per innkeeper.
Since the record is per protagonist, if you recreate the protagonist in the same world, both the number of stays and the cap start from 0.
A record made by an earlier version with only the world name (`<world name>.json`) is moved, when found, as belonging to the protagonist currently playing, and the original file is deleted.
If that world has a record of another protagonist's playthrough, it might have been that protagonist's record, so it is not moved (`TECH.md` §5.4).
It is written when the game saves, and if the game crashes before the save, the record returns to before the stay together with the affinity.
It neither reads nor writes the record of `311_npc_profile_memory`.
If the innkeeper turns this line into dialogue, 311 remembers it on its own from the next conversation.

## 3. Choose the socializing partner from your party members

Socializing in the game without this MOD picks one facility in town and meets its owner (the innkeeper or the guild master).
Regardless of the room, this MOD decides the partner in the order party members -> a well-liked person in this area (floor 10) -> a random already-generated NPC of this area.

The meeting place is also matched to the partner.
For a party member it is the inn where you are staying, and for anyone else it is the shop or facility where that person is.
The game without this MOD picks the original partner's facility as the place.
Because of that, changing only the partner would have party members talking like customers in a shop or the guild, or the original owner cutting into the scene.

When the partner is a party member, two places in the text passed to the AI are changed.
The way of making choices is rephrased from "a concise reply of around 10 characters" to "a short line the protagonist replies with, in a tone that fits the protagonist's gender, personality, and manner of speaking so far", and one line is added saying this is a party member traveling together.
The description and the change in affinity are made by the game as before.

| Setting | Meaning |
| --- | --- |
| Activities per stay (x4) | Default 1 / 1 / 2 / 3. The game without this MOD gives 1 for every room |
| Innkeepers remember regulars | Default ON. When OFF, neither affinity nor the line in conversation moves |
| Affinity per stay (x4) | Default 0 / 1 / 2 / 4 |
| Cap on stay-derived affinity | Default 20. A cumulative amount per innkeeper |
| Line added when talking to the innkeeper | Variables you can use: `{name}` `{stays}` `{rooms}` `{ago}` |
| Socialize with companions first | Default ON. When OFF, the game chooses from the inn's roster |
| Affinity floor for a well-liked local | Default 10 |

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| The choices do not return after I finish an activity | `out\inn_quality.log`. If `stay: no elapse_days in the window`, the stay did not take place (not enough money for the room, for example). If there is no `menu:` line, the list of activities could not be copied |
| Affinity does not rise | The `regular:` lines in the same log. If `has no relationship['player']`, it is a first-meeting owner, and it rises if you stay after talking once. If `granted 20/20`, it is at the cap |
| I stayed but the record did not increase | If there is no `save: records of … written` after `regular:` in the same log, the game has not saved yet. `load: unsaved records … dropped` is when you reloaded before saving, and the affinity returned together with it |
| The history line does not appear in conversation | If there is no `prompt at` line, the conversation partner is an owner not in the record (another inn), or you have never stayed yet |
| The socializing partner does not change | The `social:` lines in `out\inn_quality.log`. `untouched (game default)` means the setting is OFF. `no candidate` means there are neither party members nor generated NPCs. `npc_list not replaced` or `argument not reached` means a game update changed the form passed to the LLM |
| The socializing place does not become the inn or the partner's facility | `social: -> 名前 (id) by 段 at 場所` (social: -> name (id) by level at place) in the same log. If `at None`, the place's name could not be looked up. When there is no `scene location 元 -> 先` (original -> destination) line, it was an occasion where the place was the same from the start |
| The socializing choices with a party member do not change | `social: scene prompt for the companion` in the same log. `WARN social: the options line of the scene prompt was not found` means a game update changed the instruction text for the choices |
| I want to redo the record | Delete `state\inn_regular\<world name x protagonist name>.json`. The affinity already raised remains in the save |

<!-- ja-source: 0=da39a3ee5e 1=bf44217cfd 2:1=9082d92773 3:2=9173f19585 4:3=0f9ffd4b94 5=10a3f99c54 -->
