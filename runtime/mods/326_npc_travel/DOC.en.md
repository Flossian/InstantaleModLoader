# `326_npc_travel`: NPCs travel between towns

NPCs in the game without this MOD never move a step from the facility where they were generated.
This MOD makes the adventurers of a town's guild (the people listed in `Talk to adventurers` (`冒険者達と話す`)) set out on journeys, appear at another town's guild or inn, and come back when the time is up.

## Rules

- Adventurers with an affinity of 20 or more set out. The check is only at the moment of departure
- Each town always keeps 2 people. What is counted is the people shown in the list (alive, not in your party, not away on a journey)
- The monthly departure chance of 30% is split in two by the "share of trips inside the same town". A trip to another town is rolled in every town each time days advance (travel or lodging), and a move inside the same town is rolled in the town you arrive at (for the days since the previous roll, at most 30 days)
- Moves inside the same town happen only in the town where the player is (a 7-day move in another town ends before it arrives and is shorter than the 14 days between towns, so it would not be seen)
  - Another town: the guild or an inn of a town whose facilities have been generated (a town you have visited once). They stay 30 to 90 days. Someone who arrived at a guild is listed in that guild's `Talk to adventurers` and can be hired in that town
  - The same town: a facility other than the guild (an inn, shop, office, and so on). They stay 7 days. They do not go to passages or freely generated facilities (`free`. A scene has its own screen, so it is unclear whether you could meet them)
- Someone out in the same town can be talked to from the guild's `Talk to adventurers`, with their location added after the name ("<name> (<facility> in <land>)"). They are also listed in that facility's `Talk` (`会話する`)
- The level is added after the name in `Talk to adventurers` ("<name> Lv12". It can be turned OFF in the settings)
- Someone who went out to another town disappears from the original town's `Talk to adventurers`
- Someone who has come back does not set out on the next journey for 90 days. The same goes for someone who was hired at the destination and then disbanded
- Neither departure nor return happens while the player is in that facility (the same when the player is at the destination). It is carried out when you leave the facility
- If you hire them at the destination, the journey ends and they do not return. They enter the `Talk to adventurers` of the town where they were placed at disbandment (with the game without this MOD, the hiring place = the original town; with `348_party_departure`, the guild of the town you are in if you return from another land)
- Someone whom `348_` placed in another town's guild (the list stays as the original town's) does not set out. They count toward the number to keep
- If you talk to them at the destination, a single sentence goes into the conversation context: "<name> has traveled from <original town> and is now staying at <place>" (it is not shown on screen. It is not added in the original town)
- Up to 2 people can come to one facility on a journey
- The journey of someone removed from the world (with the save editor, for example) is forgotten at the moment it is noticed

## Overlap with other MODs

| MOD | What happens |
| --- | --- |
| `348_party_departure` | Replaces the disbandment destination and the parting destination for someone hired at the destination. 326 puts them in the list of "the town where they were actually placed" after disbandment, so the list and the reality match whichever way it runs. Someone already placed in another town does not set out |
| `320_guild_adventurer_recruit` | The decrease from journeys is visible to 320's "recruit" count. With the defaults (keep 2, recruit at 1 or fewer) they do not overlap, but if you set "Adventurers kept in each town" to 1 or less, you can recruit during a journey and that town's adventurers increase |
| `323_npc_carryover` | Brought-in people are placed at a guild or inn, and if at a guild they are in the list, so they set out like ordinary adventurers |
| `300_event_facility_arrival` | People who have come on a journey are also chosen as speakers at that facility |
| `311_` / `403_` / `404_` | The insertion into the conversation context is, in every case, added to the copy's `profile`, so they work together. The order they line up is the order of application |

| Setting | Meaning |
| --- | --- |
| Departure chance per month (%) | Default 30. Per adventurer. With 0, no one goes out |
| Share of trips inside the same town (%) | Default 50. Splits the monthly chance in two by this share. The rest goes to another town |
| Adventurers kept in each town | Default 2 |
| Affinity needed to travel | Default 20 |
| Stay in another town (min / max days) | Default 30 to 90. Drawn in days |
| Stay inside the same town (days) | Default 7 |
| Travelers per facility | Default 2. With 0, there is no limit |
| Trips inside a town only where you are | Default ON. Rolled in the town you arrive at. When OFF, it happens in other towns too (and ends unseen) |
| Show levels in the guild list | Default ON. Adds `Lv12` after the name in `Talk to adventurers` |
| Place shown next to the name | Default `({where})`. If empty, only the name. `{name}` and `{where}` can be used |
| Days at home before the next trip | Default 90. With 0, no rest |
| Return everyone on load | Default OFF. Cleanup before removing the MOD (below) |
| Line added when met in another town / elsewhere in town | The sentence pattern that goes into the conversation context. If empty, nothing is added. `{name}` `{origin}` `{where}` `{days}` can be used |

## Records

Who is where until which day is in `state\npc_travel\<world name x protagonist name>.json`. The location itself is written to the save (moved with the game's own `move_npc_to_facility`).
At load, the two are compared; if the save's date is earlier than the departure date (an old save), that journey is treated as never having happened, and if the person is not at the destination, they are placed again.
The record file changes only when the game next saves, so if you return to the original save without doing anything, the journeys are still there.
Since the record is per protagonist, if you recreate the protagonist in the same world, it starts with no one out on a journey.
A world where people travelled under an earlier version may still hold the previous protagonist's journeys. On load, only people with a remaining journey record are returned to their original town and its list. People without a record are not touched (so that anyone you placed with a save editor stays where they are).
A record made by an earlier version with only the world name (`<world name>.json`) is moved, when found, as belonging to the protagonist currently playing, and the original file is deleted.
If that world has a record of another protagonist's playthrough, it might have been that protagonist's record, so it is not moved (`TECH.md` §5.4).

## When removing the MOD

People in the middle of a journey are at their destination in the save too, so load with "Return everyone on load" ON, save, and then remove the MOD. `state\npc_travel\` may be deleted.

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| No one moves even when I arrive in a town | The `roll[local]:` lines in the same log. If the number of days subject to the roll (`over N day(s)`) is 0, no days have passed in that town since the previous roll |
| Someone who went out in the same town does not appear in the guild list | The `list: added ...` lines in the same log. If there are none, the list is not being recognized as an adventurer list (made with the same flag as `320_`) |
| No one goes on a journey | Whether `out\npc_travel.log` has `roll:` lines. If not, the list has 2 people or fewer, or there is no one with affinity of 20 or more. If `depart: player is at`, it is waiting while you are in that facility |
| They are not at the destination | The destination on the `depart:` line in the same log. If `move: facility ... not found`, that town's facilities could not be read |
| They do not come back | The `return:` lines in the same log. If `player is at`, it is waiting until you leave the facility. The deadline does not come until days advance |
| They stay gone from the original town's list | Whether there is a `closed:` or `return:` in the same log. If not, they remain in the record (`state\npc_travel\`). "Return everyone on load" brings them back |
| I hired them at the destination and disbanded, but they appear in no town's list | `hired: ... left the party; enrolled in area N` in the same log. If it is not there, it could not be read which town the facility of disbandment belongs to (`stands nowhere known`) |
| Someone with high affinity never goes out | `skip: ... stands in area` in the same log. The town of the list and the town of the body disagree (someone `348_` placed). Someone who has just returned does not go out while they are in `rest` of the record |
| A name appears under "Talk to adventurers" in a town the person is not in, or is missing from the original town's list | This happened when you recreated the protagonist in a world where people had travelled under an earlier version. Loading fixes it, and the people fixed are on the `mend:` lines in the same log. Only people with a remaining journey record are fixed. Fix the others in the save editor |
| The journey disappeared after loading | `reconcile: ... forgotten` in the same log. You loaded a save older than the departure |
| After loading, someone who should have returned is out on a journey again | `reconcile: the return of ... did not reach the save` in the same log. After sending them back, the game crashed before the next save. If the deadline has passed, they are sent back again after loading |

<!-- ja-source: 0=da39a3ee5e 1=718dff7f23 2=190f904c54 3=e7904b6d31 4=fd011b69b2 5=a0b1c0e176 6=4988c1fb00 -->
