# `323_npc_carryover`: Bring NPCs from another world

NPCs from worlds you have finished playing are written out and made to appear in another world.
Their appearance, persona, and affinity are carried over so that you can talk to them as the same person when you meet again.
What `311_npc_profile_memory` and `403_npc_social_memory` remembered can be carried over too.

A carried-over NPC appears as a traveling adventurer at a guild or inn in some town
when that world is loaded.
When "<name> seems to have drifted into <place> in <land> at the end of a long journey." is shown, they have arrived.

The NPC in the original world does not disappear. It is a copy, so you can bring the same person any number of times.

## The settings screen

In the loader's settings screen, select this MOD and press `Settings…`, and this MOD's own screen opens (`TECH.md` §3.12).
You may also open it directly with `python runtime\mods\323_npc_carryover\tool.py`.

### Export

When you choose the source world, that world's NPCs are listed.
The columns are Name / Area / Facility / Job / Category / Level / Affinity,
and the face and persona of the person you select appear on the right.

One world has more than 100 NPCs, so each column has a filter
(the name by partial match, area, facility, job, category, and affinity by selection, level by lower bound).
Everyone whose checkbox at the start is checked can be exported at once.
The checkbox in the header toggles the check of everyone being displayed.

What is exported goes to `state\npc_carryover\<source world name>\<name>.zip`.
One NPC is 2 to 2.5 MB (it holds 6 to 7 portraits).
The format is the same as the save editor's NPC transplant, so a zip exported there can be read as well.

### Import

The exported NPCs are listed. When you select one, its contents appear on the right, so choose the destination world and press `Reserve Import`.

- If a person with the same name exists at the destination, it cannot be reserved. You can tell on the spot before starting the game
- What is carried over (memory / affinity and relationship / life log) can be chosen per reservation
- A reservation is fulfilled only once, at load. Loading repeatedly does not add more
- A person who had died in the original world does not appear (they are seen off, and it is shown once in the game)
- A person who was a party member in the original world is placed with "traveling with you" removed from the relationship (because they are not a party member at the destination)
- In the list of reservations, rows not yet placed have `Cancel Reservation`, and rows already placed have `Delete Record`.
  The record of an NPC who is still in the world cannot be deleted until you remove them
- To remove just one imported NPC, select their row in the reservation list and press "Remove from This World".
  They are gone the next time that world is loaded, and the game says "<name> has left this world."
  Until you load it, "Keep in This World" cancels the request.
  They are not removed while they are in your party, or during a conversation or battle (the game says so once).
  Part ways, save, and load again to remove them.
  Their affinity, memories and belongings in this world are lost, but the zip stays, so you can bring them in again
- If you start a new protagonist in that world after placing them, the reservation becomes "ended" and is not placed again (the carried-over NPC belongs to the previous protagonist only, and is not in the new protagonist's world).
  A reservation not yet placed is placed in the new protagonist's world

| Setting | Meaning |
| --- | --- |
| Carry over what they remember | Default ON. Copies the persona and the record about you from `311_`, and the social relationships from `403_`, to the new world |
| Carry over affinity | Default ON. When OFF, they start from a first meeting |
| Carry over their life log | Default ON. When OFF, they come with an empty life log |
| Announce arrivals | Default ON. Shows, in in-game text, where they appeared and the reason when they were seen off |

All of these are defaults at reservation time and can be changed per reservation.

## What is not carried over

- **Items and equipment**. Item ids are assigned per world, and
  prices are tied to that world's economy (`GAME.md` §2.13), so there is little point in moving them.
  The game without this MOD does not give NPCs equipment (all 369 NPCs in 5 real-data worlds were empty)
- **The id in the original world**. It is taken anew at the destination. The other parties in memories are also looked up again by name,
  so memories about someone who is not at the destination are removed

## When you remove the MOD

You can talk to the NPCs you brought in, and hire them and take them along, just like the other adventurers.
They are not written to `savedata.json` or `world_data.json`. They are recorded in `state\modnpc\<world name>×<protagonist>.json`.
Remove the MOD and they are gone; put it back and they return.

- Those in your party are gone too, along with the items you gave them.
  Before removing the MOD, take the items back and part ways
- If you save in the middle of a conversation with one and remove the MOD, the game crashes when you continue.
  If you save with the adventurer list open and remove the MOD, the game crashes when you press a name left in the list.
  End the conversation, close the list, and save before removing the MOD
- If it crashed, put the MOD back and you can continue from where you were

They do not appear in the save editor, or in this MOD's export list.
To keep someone even after removing the MOD, bring the exported zip in with the save editor's NPC import.

NPCs brought in up to version 8 remain in `savedata.json` and `world_data.json` as the game's own people, and do not disappear even if you remove the MOD or start a new protagonist.
"Remove from This World" does not work on them either. To remove them, delete them in the save editor.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| I reserved but they do not appear | `out\npc_carryover.log`. If `skipped`, a person with the same name exists, or they had died in the original world and were seen off (it is shown once in the game too). If there is no line, that world's name differs from the reservation's destination |
| I placed them but they were not there when I opened it next | Check that this MOD is on in the settings screen. If it is on, see `out\npc_carryover.log`. If you delete the record in `state\modnpc\`, they do not come back |
| The face or portrait does not appear | That NPC has not had images made yet (they are not generated until the first conversation). If the export screen shows `No face image`, it does not exist in the original world either |
| They appeared under a different name | `120_fix_npc_name_collision` renamed them. This happens when a similar name (a variant spelling or one with a modifier) exists at the destination. The counterpart appears in `out\npc_name.log` |
| The list of worlds is empty | The save location has not been found. The default is `%LOCALAPPDATA%\Darmabeko\Instantale\saves\`. If it is elsewhere, point to it with the environment variable `IML_INSTANTALE_DATA` |
| Memories are not carried over | Check whether "Carry over what they remember" was ON at reservation time. Even if ON, there is nothing to copy if the original world has no record (a world without `311_` / `403_` installed, for example) |

<!-- ja-source: 0=da39a3ee5e 1=0bfad942cc 2=faa50e0a32 3=28db468ff6 4=90524a56b8 5=763ca11018 6=ebae8b8121 7=f469057f98 -->
