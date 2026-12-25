# `331_facility_investment`: Build a facility in town (you fund it)

In the game without MODs, a town is fixed at the moment it is generated, and the player has no way to add anything to it.
This MOD adds one investment menu to the town office (the office choices).

```text
[Office]    Browse jobs / Issue citizenship / Build a facility (invest) / Leave
                                ↓
        Build an inn / Build an arena / Your facilities / Cancel
                                ↓
        Basic (12,000G) / Fine (21,600G) / Finest (38,400G) / Cancel
                                ↓
        One more building appears in one of the wards under the entrance, and one keeper is set up

[Entrance]  Central Residential District / Outer Slums / Leave town
[Ward]      General Store / Blacksmith / Lantern Inn ← this one / Back to the entrance
                                ↓
[Inn]       Stay for free / Collect takings (1,800G) / Leave / Talk
[Arena]     Enter Match / Spectate / Collect takings (9,000G) / Leave / Talk
```

`Talk` (`会話する`) is shown by the game itself, and its list includes the keeper.
What this MOD adds are `Stay for free` (`無料で泊まる`), `Collect takings` (`売上を受け取る`), and `Leave` (`出る`).
The order is the same as for the game's facilities: actions → `Leave` → `Talk` (the loader's `modfacility` arranges it).
`Stay for free` lets you stay in the room set in the settings (default Private Room) without paying an inn fee.
The length is the same as at the game's inns (if `315_vacation_custom` is installed, that setting; it is obtained from the loader's integration API `durations.inn_stay`).

At your own inn, the game's `Stay overnight` (`宿泊する`) is not shown.
There is no reason to pay an inn fee to stay at an inn you built yourself, so it is hidden.
`Stay for free` appears where the hidden `Stay overnight` would have been, so the order does not move.
`Stay overnight` at other people's inns is unchanged.

The building connects to one of the wards (`ward`) under the entrance. Which ward is decided per building and does not change even if it is rebuilt.
The location is different from the houses of `330_real_estate`, which are placed at the entrance (if a shop were at the entrance, you would see it the moment you arrive in town, and you would not find it by going around the wards).

## What can be built depends on the size of the town

A town has a size (village, town, or city. The game decides it when it creates the world and it does not change afterward).
The size decides the following two things.

**1. The total number of buildings that can be built in that town** (regardless of type).

| Village | Town | City |
| --- | --- | --- |
| 1 | 2 | 3 |

Only the ones built with this MOD are counted. Facilities the game placed from the start are not counted.

**2. The smallest size for each type**.

| Type | Size it can be built in | What you can do inside |
| --- | --- | --- |
| Inn | From village | `Stay for free` (the room set in the settings, no inn fee). The game's `Stay overnight` is not shown. You can talk to the keeper |
| General Store | From village | The game's trade |
| Blacksmith | From village | The game's trade |
| Specialty Shop | From village | The game's trade |
| Training Hall | From town | The game's training |
| Arena | From town | The game's matches |

Everything inside is the game's own.
The game itself produces the choices inside from the type of facility, so
all this MOD adds is `Collect takings` and the exit (VERIFICATION.md §3.63).
In a town where the slots are full, nothing is listed in the menu, but the conditions appear in the body of the menu.

```text
There is nothing that can be built in <town name> (village) right now. These are the conditions.
Up to 1 buildings in this settlement (now 1; no room left)
Training Hall: town or larger only (not in a village)
Arena: town or larger only (not in a village)
```

When something can be built, only the total line appears (`Up to 3 buildings in this settlement (now 1)`).

The reason the Training Hall and the Arena are not built in villages was decided from how real saves count them (none in 19 of the villages among 56 towns. VERIFICATION.md §3.63).

## Cost and takings

```text
Cost          = the type's base amount × grade × town size
Daily takings = the type's base takings × grade × town size
```

| | Basic | Fine | Finest |
| --- | --- | --- | --- |
| Cost multiplier | ×1.0 | ×1.8 | ×3.2 |
| Takings multiplier | ×1.0 | ×1.5 | ×2.2 |

| | Village | Town | City |
| --- | --- | --- | --- |
| Cost multiplier | ×0.6 | ×1.0 | ×1.8 |
| Takings multiplier | ×0.5 | ×1.0 | ×2.0 |

A city is expensive but profitable, and a village is cheap but earns less.
The higher the grade, the more the cost grows compared with the takings, so payback is slower.

```text
Inn, Basic, Town            Built for 20,000G, 60G a day      → pays back in about 330 days
General Store, Basic, Town  Built for 25,000G, 70G a day      → pays back in about 360 days
Training Hall, Fine, City   Built for 113,400G, 240G a day    → pays back in about 470 days
Arena, Finest, City         Built for 691,200G, 1,320G a day  → pays back in about 520 days
```

## The keeper

When you build a building, one keeper is born together with it and becomes the master of that facility.
The building's name and description and the keeper are created by the same generative AI the game uses.
A request is made only once, when you build, and it returns the building's name and description, and the keeper's name, age and gender, speech style, personality, and background, fitted to that world and that town.
The answer is recorded in the ledger, so the same person comes back after a rebuild or a load (the request is not repeated).

When the generative AI does not answer, the answer cannot be read, or it is not available in that version, the keeper is chosen from 12 prepared people and a table of building names.
The description then becomes a sentence from a table decided by type and grade.
Either way, building names do not overlap within the same world.
If you set the setting `KEEPER_SOURCE` to `table`, the keeper is chosen from the 12 people from the start (zero wait time).
Either way, no keeper with the same name appears in the same world.

Because there is a keeper, the game's own stay works at the inn (a stay pulls the facility's master from the roster, and it crashes if there is no master).
The keeper is also listed in the `Talk` list.
The keeper knows that the player is the investor.
The investor's name goes into the background (`profile`), affinity starts at `Feels some affection` (`多少の好意がある`),
and each time you talk, a sentence is added to the prompt: "the person you are talking to now is the investor who built this facility, and counts as your employer" (the `notes` of `modnpc`).

## The building's name and description

The description is also used to generate the background image, the current location shown in the narration, and the shop lineup.
The generative AI is made to write the building's appearance (indoors or outdoors, the look of the place, the main objects, the light) in the first sentence, followed by its distinguishing features.

You can change the name and description by rewriting `name` and `description` in the investment ledger (`state\facility_investment\<世界名×主人公名>.json`).
Rewrite them after closing the game.
If you rewrite them while the game is open, they may be overwritten by the ledger the game holds.
The next time you load that world, the building is built with the name and description in the ledger.
The copy in `state\modfacility` is rewritten with the building's current values at every save, so even if you rewrite that one, it reverts.

- If you make `description` empty, it becomes the sentence from the table decided by type and grade.
- For buildings built before version 49, the table sentence is written into `description` when loaded.
- The background image is placed in a folder named per name (`worlds\<世界名>\backgrounds\<施設名>`). If you change the name, the background is redrawn under the new name. To keep using the previous image, change the folder's name too.
- Changing only the description does not change a background that is already drawn. To redraw it, press the game's background regenerate button.
- The keeper's background (`profile`) holds the name from when it was built. If you change the name, rewrite the keeper's `profile` in `state\modnpc` to match.

## Shops and the Training Hall

There are three kinds of shop (General Store, Blacksmith, Specialty Shop. The game's `general_store` / `blacksmith` / `specialty_shop`).
Inside, the game's trade opens, and the game creates the goods as the keeper's belongings.
The Training Hall runs the game's training (cost, and experience, ability scores, and skills over 3 years).

Both look up the original data by facility id, so a copy is placed only while you are standing inside (the same mechanism as VERIFICATION.md §3.63).
If you press a button before the copy is ready and an error occurs, it does not stop at "…" and returns to the choices.

## Arena opponents

The opponents in matches are created by the game itself (`colosseum_enemy_generator`).
The game's prompt contains only the world setting, the area, the facility name and overview, and the strength rank, and it does not include opponents who appeared before, so
the same facility may converge on almost the same person every time (in the real game, all four matches had the same "<opponent's name>". VERIFICATION.md §3.63).
At your own arena, the names of the fighters who have already appeared are added to the end of the overview, with the instruction "make it a fighter other than these".
Arenas the game placed are not touched.

## Takings are collected by visiting

They do not come in on their own even as days pass.
When you go to the building and press "Collect takings", you receive the number of days since you last collected × the daily takings.
The keeper can hold up to the number of days in the settings (default 360 days) of takings, and this is called the storage limit for takings. Once the storage limit is reached, no more can be held until you go and collect.

In the menu's "Your facilities" (`持っている施設`), you can see the takings of all buildings at once.

## The houses and facilities list

Press the MOD button (the gear) at the lower left of the screen to open the list of MOD features, and choose "Houses & facilities" (`家と施設`) to see the facilities you funded from anywhere at once.
If `330_real_estate` is also installed, houses are shown on the left and facilities on the right.
When there are only facilities, the window's width is used as two columns, filled in order from the left column. If they do not fit, the right column scrolls.

Facility cards are sorted by how close the takings are to the storage limit.

- The top row shows the building's name, the type and town, and the grade (Basic is gray, Fine is light green, Finest is green)
- The keeper's name, and the takings held (how many days' worth)
- A gauge of how far along you are between the day you last collected and the storage limit (default 360 days)
- The daily takings and the construction cost. In the parentheses after the construction cost, the amount collected so far ("Cost 20,000G (collected 21,600G)")
- When the storage limit is reached, a red gauge and a warning line ("Takings have reached the storage limit. No more can be held until you go and collect them.")

The field at the top of the window also shows the total takings you can collect.
When the takings reach the storage limit, a red dot is attached to the upper right of the button and to the "Houses & facilities" row (it disappears when you select the row).
The window is for viewing only, and you collect takings by visiting the building as before.

The collected amount has been counted since version 45.
For a building you have collected from even once before version 45, the earlier amount was not kept, so the parentheses show "no record of the amount collected".
The next time you collect, counting starts from that amount, and it appears like "collected 3,000G or more".
A building you have never collected from shows "nothing collected yet", and the amount is correct from the start.

## Not kept in the save

Neither the buildings nor the keeper are written to the save.
The records are split into four.

| File | Contents |
| --- | --- |
| `state\facility_investment\<世界名×主人公名>.json` | The investment ledger (what was built on which land, and when you collected) |
| `state\facility_investment\<世界名×主人公名>.history.json` | The ledgers from before you went back to an earlier save (up to 8; not created if you never went back) |
| `state\modfacility\<世界名×主人公名>.json` | The buildings themselves (held by the loader) |
| `state\modnpc\<世界名×主人公名>.json` | The keeper (held by the loader) |

The ledger becomes a file immediately, but your money goes into the save only at the next save.
So when you build and when you collect takings, the game's own save runs right after the ledger is written
(if you finish without saving, you end up with a building you have not paid for, or takings that vanished while only the collection day advanced).
If the payment could not be deducted, nothing is built, and if the takings could not be handed over, the collection day does not advance.

When you go back to an earlier save, buildings built after that save's day disappear and the collection days move back too.
The ledger from before you went back is kept, so the buildings return when you go back to the later save.
Which ledger is used depends on the modification time of the save file.
A save copied in a way that changes its modification time cannot be told apart; the current ledger is used, with only what happened after the save's day removed.

If you remove the MOD, the town stays as it was. Neither the buildings, the keeper, nor the roads leading to them remain.
If you save inside a building and then remove the MOD, play resumes at the town entrance.

There is one record per world × protagonist. If the protagonist dies and you create a new protagonist in the same world,
the game resets the world and rebuilds it. The previous protagonist's buildings and keepers do not appear for the new protagonist.
They are not carried over even when you recreate one with the same name.
The previous protagonist's records are not deleted but moved to `state\_retired\`.
If you restore the previous protagonist's save from a backup, also move those records back to their original folders under `state\`, and the buildings and the keepers come back.

The settings are edited on the bundled screen (`tool.py`) opened from `Settings…` on the loader's settings screen.
It is a table with the types as rows and the construction cost, daily takings, and smallest size as columns, and the amounts for a City and Finest are shown next to it.
The five shared items are on the same screen. They apply in every world (there are no per-world settings yet).

| Setting | Meaning |
| --- | --- |
| Construction cost per type (6 items) | The default is the same as the table. The amount when building at Basic in a town, and the grade, the town size, and the multiplier below are applied on top |
| Daily takings per type (6 items) | The default is the same as the table. Likewise the amount for Basic in a town |
| Smallest size per type (6 items) | The default is the same as the table (village / town). If you lower it, an arena can be built in a village too |
| Construction cost multiplier (%) | Default 100. Multiplies the amounts above |
| Takings multiplier (%) | Default 100 |
| Takings storage limit (days) | Default 360. Until you go and collect, no more than this can be held |
| Room for "Stay for free" | Default Private Room. Choose from the same room names as the game's inns |

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| `Build a facility (invest)` is not shown at the office | It is not shown during a conversation, a battle, or shopping. If it is missing at other times, check whether `out\facility_investment.log` has an `office:` line |
| Nothing is listed in the menu | If the body says "nothing that can be built right now", it is the size or the limit on the number of buildings. If it says "not accepting investment", the size of that land could not be read (a dungeon is not a town) |
| You built it but cannot find the building | The `built:` and `modfacility: built` lines in the log. If they are missing, look for `WARN` |
| No choices appear when you enter the building | The `modfacility: where:` line in the log (read it the same way as for `330_real_estate`) |
| There is no keeper | The `modnpc:` line in the log. If `did not spawn` appears, it is a generation where the common hook of `modnpc` is not applied (`out\status.json`) |
| Takings do not increase | Days have not advanced (no travel and no stay), or the takings storage limit has been reached |
| The inn fee was deducted with `Stay for free` | The inn fee is added first and then made to be deducted. If there is no `stay: prepaid` in the log, it was not added. If `WARN stay: ... corrected` appears, the amount added and the amount the game deducted do not match (when the game did not deduct, the added amount is deducted back). When more than the prepayment was deducted, it is not refunded and only a `leaving it alone` line is left (so that amounts deducted by other MODs while the calendar advanced during the stay, like the rent of `330_`, are not swept in) |
| `Stay overnight` appears at your own inn | It should not. If it does, the log should have no `modfacility: ... hides` line, meaning the declaration to hide it is not working. `Stay overnight` at other people's inns still appears as before |
| "Houses & facilities" does not appear in the list at the lower left | It appears only while you are playing a world. If it does not, check the `hud icons:` line in `out\modloader.log` (whether the MOD button itself appears) |
| The facility column of "Houses & facilities" says "Could not read the records." | The `WARN holdings:` line in this log, and the traceback that follows `holdings: the facilities side could not be built` in `out\modloader.log` |
| The red dot did not appear even though the storage limit was reached | The `full:` line in the same log. The dot is checked when the choices are rebuilt (when the screen returns after travel or a stay) and when loading a save finishes |
| You want to redo the ledger | Delete `state\facility_investment\<世界名×主人公名>.json`. The buildings and keepers disappear when you load again (the loader's records do not go through `unregister`, so also delete the same-named files in `state\modfacility\` and `state\modnpc\`) |

<!-- ja-source: 0=da39a3ee5e 1=ddea15e52f 2=b611e621eb 3=a95c7de2cc 4=4ade7b1cfa 5=f8fd71d51d 6=77ec8bb7fe 7=4242e1f160 8=20153417dd 9=38aab6de55 10=5d6aa28838 11=e70f08964a -->
