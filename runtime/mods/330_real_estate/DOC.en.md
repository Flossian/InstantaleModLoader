# `330_real_estate`: Rent or buy a house

In the game without MODs, the only place you can settle down is an inn, and every stay costs you the inn fee and 3 months or more again.
There is also nowhere to leave your belongings, so once the 24 slots fill up you have to throw things away.

This MOD adds one entry to the town office choices for renting or buying a house.

```text
[Office]    Browse jobs / Issue citizenship / Rent or buy a house / Leave
                                ↓
        Rent (1,600G, 480 days) / Buy a house (30,000G) / Cancel
                                ↓
        One more building appears at the entrance of that town

[Entrance]  Central Residential District / Outer Slums / Rented House ← this one / Leave town
                                ↓
[House]     Stay / Open storage / Leave the house
```

The building connects to the entrance of that land.
The entrance is where you first stand when you arrive in a town, and the districts (`ward`) lie beyond it.
Your house is placed where you can enter it right after you arrive.

You get one property per land.
If you go to the office of another town, you can own one more there.

## Each building gets one caretaker (landlord)

When you sign a contract, one person who holds the keys to the building is set up and becomes the owner of the building.
Their role depends on the type of contract.

| Contract | Role | Relationship |
| --- | --- | --- |
| Rent | Landlord | The one who lets the property. You are the tenant |
| Buy a house | Caretaker | The one hired to look after the place while you are away. You are the employer |

The name, speech style, and personality are generated just once, at the moment you sign, by the same generative AI the game uses
(wait a few seconds).
After that they stay in the contract record, so it is still the same person after you load a save.

You do not talk to this person.
If another person were standing in your own house, it would look as if they lived there.
They stand there only as the owner of the building and do not appear as someone you can talk to.
The `Talk` button (`会話する`) itself is not shown inside the house (the game shows it once an owner is placed, but since no one is standing there, it is hidden).
They are not kept in the save either (the loader removes them from the roster just before saving).

If you set the setting `KEEPER_SOURCE` to `table`, the caretaker is chosen from 12 prepared people (zero wait time).
The same 12 people are used when the generative AI returns no answer, so you never end up with a house that has no caretaker.

Contracts signed before this feature was added have no caretaker. One is decided the first time you stay at that house and written into the record, so you can keep going without renting again.

When a contract is ended, expires, or the building is torn down, this person is also removed from the record.
They never existed in the world to begin with, so the number of people does not grow even if you rent again in the same town.

## What you can do inside the building

| | |
| --- | --- |
| `Stay` (`滞在する`) | The same route as an inn stay. Choose one of Rest, Training, Work, and Begging. No inn fee is charged. The calendar advances by the same amount as one inn stay. Rent is not deducted per stay (it is charged once per period; see "Rent and deadline" below) |
| `Open storage` (`保管庫をあける`) | Opens the same two-pane screen used when you hand items to a companion. You are on the left and this house's caretaker is on the right (the heading is the building's name; `Storage` when you keep one storage for the whole world). You can drag items in either direction, and they are saved the moment you move them |
| `Leave the house` (`家から出る`) | Returns to the entrance. The game does not create exits for facilities you add yourself, so this one choice is also provided by the MOD (VERIFICATION.md §3.62) |

Two of the inn activities are not offered in your own house (the inn side is unchanged).

| Activity not offered | Reason |
| --- | --- |
| Socialize | The game decides whom you meet, and that scene did not go through in your own house. The landlord is not listed among the conversation partners, so you will not meet them here either |
| Craft items | Not yet workable in your own house |

You can do one activity per stay (the same "one night = one activity" as a stay in the game without MODs).
When you finish one activity, the stay ends and you return to the building's choices.
Until it finishes, the choices show the waiting indicator (…).
If you want to spend time again, press `Stay` again (no inn fee is charged, and only the calendar advances).

> `327_inn_quality` increases the number of activities at an inn according to the room grade,
> but it does not increase them in your own house. Here the number is fixed at one regardless of grade.

The room grade for a stay is set in the settings (the default is Private Room).
It affects the description and the MODs that read the grade (other than the number of activities). The game generates the image inside the house by name (VERIFICATION.md §3.62).

## Storage can be per building or one for the whole world

The default is per building.
Items you leave at a house can be taken out and put in only at that house.

If you turn on the setting "One storage room for the whole world", the same contents open from every property.
This saves you from carrying belongings from town to town, and you can take out right there an item you left at a house in a distant land.

When you switch, the contents move as follows.

| Switch | Items already stored |
| --- | --- |
| Per building → one for the world | The next time you open the storage, the contents of each building move to the shared side (only once; `moved N item(s)` appears in the log) |
| One for the world → per building | They stay on the shared side. They are not moved because there is no way to decide which building to return them to. If you switch the setting back, the same contents are visible again |

What happens when a contract ends is also slightly different.
With per-building storage, that house's storage becomes held at the office.
With one storage for the world, nothing is taken as long as other properties remain (because the same contents can be opened from another house).
Only when you lose the last one are they moved to the office, since there is no longer a way to open them.

## Rent and deadline

One rental period is the number of days of four stays.
If one period were one stay, renting a house would be no different from staying at an inn again,
so the default is to rent four stays' worth at once.
During that time you can come back and spend time as many times as you like, and the rent is paid only once.

The length of one stay is the same as at the game's inns, and stays at your own house happen at that length.
In the game without MODs, it is a variable length that starts at 3 months and grows with age (+1 in the 30s, +2 in the 40s, +3 at 50 and over, up to 6 months).
If you have changed the stay length with `315_vacation_custom`, that takes effect.
This MOD does not decide it itself and obtains it from the loader's integration API.
If you change the setting, it takes effect immediately (you do not need to re-enter the inn).

```text
Age 31, plain game        Stay 4 months = 120 days → 1 period 480 days
Changed to 1 month by 315 Stay 30 days             → 1 period 120 days
```

The contract cycle is fixed at the length at the time you signed.
Even if you age and the stay becomes longer, the deadline of the contract you currently hold does not change.

Rent is charged when days advance (travel, stays, quests), and if several periods have passed at once, they are paid together.

When the deadline approaches, one line appears.

```text
The lease on your rented house runs out in 5 days.
```

When a day comes on which you do not have enough money, the contract ends.
The building disappears from the town, and the office holds the items that were in the storage.
You can get the held items back at any office by paying the reclaim fee (default 2,000G).

While you are in prison (serving a sentence under `336_crime_overhaul`, or in the middle of escaping from the execution ground), you cannot go to pay the rent, so the contract of the house you rent is terminated at that point.
The building and the storage are handled the same way as when the rent could not be paid.

A house bought outright (buy a house) has no rent and no deadline.

To give up a house yourself, use `End the contract` (`解約する`) inside `Rent or buy a house` (`家を借りる・買う`) at the office.
In this case too, the contents of the storage become held at the office, so it is cheaper to reclaim them first and then end the contract.

## The houses and facilities list

Press the MOD button (the gear) at the lower left of the screen to open the list of MOD features, and choose "Houses and Facilities" (`家と施設`) to see all the houses you own at once.
If `331_facility_investment` is also installed, houses are shown on the left and the facilities you funded on the right.
When there are only houses, the window's width is used as two columns, filled in order from the left column. If they do not fit, the right column scrolls.

House cards are sorted by nearest deadline, and owned houses come last.

- The top row shows the building's name, the town, and the contract (rented is orange, owned is green)
- For a rental, a gauge of the share of the current period that has passed, and the days until the next payment (or until the lease ends, if automatic payment is off). The less time remains, the more the color goes light green → orange → red
- The rent and the number of days in one period, and the number of items in the storage (if you keep one storage for the whole world, one `Storage` card is shown instead of a count per house)
- From 7 days before the contract runs out (the setting "How many days before the deadline to notify"), a red warning line saying what happens to the building if you cannot pay the rent (or when the lease ends, if automatic payment is off)
- If the office is holding items, a `Held at the office` card (`役場の預かり`) with an orange frame

When the deadline notification ("The lease on your rented house runs out in 5 days.") appears, a red dot is attached to the upper right of the button and to the "Houses and Facilities" row (it disappears when you select the row).
This list is for viewing only. It does not pay rent or end contracts.

## Buildings are not kept in the save

What this adds is only the town you are currently playing in. No facility is written into the world file or the save.
It rebuilds the buildings each time you load, and if you remove the MOD, the town returns to normal.
Neither the buildings nor the roads leading to them remain.

The records are split into four files.

| File | Contents |
| --- | --- |
| `state\real_estate\<世界名×主人公名>.json` | Contracts (until when, how much, caretaker), the storage contents, and what the office holds |
| `state\real_estate\<世界名×主人公名>.history.json` | The history of the record above, kept at every save (used when you go back to an earlier save) |
| `state\modfacility\<世界名×主人公名>.json` | The buildings themselves (name, description, and where on which land they stand) |
| `state\modnpc\<世界名×主人公名>.json` | The caretaker's actual data (conversation memory, position) |

The loader holds the buildings and the caretaker (they do not belong to this MOD alone).

The storage contents are in the same record as the contract.
The person standing on the right of the screen is the caretaker, but the stored items are not left in their hands
(when you close the screen, they are copied to the record and removed from the caretaker. If they remained in both, the items would multiply every time you opened it).
Stored items are removed from the player's belongings, so the game's own save runs at the moment you store them.
The same goes when money moves (a contract, rent, the reclaim fee): the save runs right after the record is written
(the record becomes a file immediately, but your money goes into the save only at the next save).
If the game ends before that save, the contract, the rent, or the items you moved are undone the next time you load.
If the payment could not be deducted, no contract is signed and the deadline is not extended.

When you go back to an earlier save, the contracts, the storage, and what the office holds all return to their contents at that save.
Items you moved within the same day are told apart as well.
You can also return to the later save after playing on from the earlier one.
Three cases cannot be told apart:

- A save whose contents you edited with an external tool before restoring it. It gets the contents closest to its modification time and day
- A run where you turned this MOD off, played on from an earlier save and saved, then turned it back on. Nothing was recorded while it was off, so the same item can end up both in the storage and in your inventory
- A save older than the history limit (200 entries). It gets the closest contents that remain

The history exists only from when you started playing with a version that has this feature.
If you go back to a save older than that, only the contracts and deadlines are adjusted to the day, and the storage contents are left as they are.

> If you remove the MOD, the records remain but the buildings are not built.
> Items left in the storage are in that record, so they come back if you reinstall the MOD.
> If you save inside a home and then remove the MOD, play resumes at the town entrance.

| Setting | Meaning |
| --- | --- |
| Rent | Default 1,600. One period's worth |
| Stays per rent period | Default 4. The length of one stay is the same as at the inn (without MODs it starts at 3 months and grows with age; if 315 is installed, that setting) |
| Purchase price | Default 30,000. Bought outright, with no rent or deadline afterward |
| Renew the lease automatically | Default ON. If OFF, the contract ends when the deadline comes |
| Warn this many days ahead | Default 7. 0 turns the notice off |
| Fee to reclaim seized goods | Default 2,000 |
| One storage room for the whole world | Default OFF = per building. If ON, the same contents open from every property |
| Who writes the keeper | Default `llm` = ask the generative AI just once when you sign. `table` chooses from 12 prepared people |
| Room quality of a stay | Default Private Room (`private_room`). Choose from the same grades as the game's inns (the length is the same as at the inn, so there is no setting for it) |
| Name of a rented property / Name of a purchased property | The name shown when it is listed in the town |

## Separate for each world

The contracts, the storage, and what the office holds are all separate for each world.
One record file is created per world (`state\real_estate\<世界名×主人公名>.json`).

| Item | How it is separated |
| --- | --- |
| Contract (what you rented on which land) | Per world |
| Caretaker | Per contract. It disappears together with the contract |
| Storage contents | Per world. The "one for the world" setting is also one within that world |
| Items held at the office | Per world |
| Buildings | Built only while you play that world. They disappear when you load another world |

The way worlds are told apart is the world name in the save (`world_data.name`).
So if you rewrite the world name with an external tool, the records of that world can no longer be found
(the file remains, so they come back if you restore the name).
If you create two worlds with the same name, they share the same record.

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| `Rent or buy a house` is not shown at the office | It is not shown during a conversation, a battle, or shopping. If it is missing at other times, check whether `out\real_estate.log` has an `office` line |
| You rented a house but cannot find the building | The `modfacility: built` line in the same log. If it is missing, look for `WARN sign:` or `WARN modfacility:` (`no hub facility` means that land has neither an entrance nor a plaza) |
| The building is not listed in the town list | The game does not show this facility in the list, so the MOD adds the road (the function is the same). If there is no button either, the contract on that land has ended |
| No choices appear when you enter the building | The `modfacility: where:` line in the log. If it is `inside=-`, reading your location has failed (check whether `facility=` on that line is the house's id). A building whose contract has ended is waiting to be demolished, so only the exit is shown |
| The background is still the town scenery inside the house | The first time you enter, there is a wait for generation (the game generates it by name. The loader does not touch images). If it does not appear, please report it with the value of `location_image` |
| You cannot leave the house | Same as above. The exit only triggers the game's travel, so if it does not move, a `WARN modfacility: cannot reach` line should appear |
| The inn fee was deducted for a stay | The inn fee is prepaid (`stay: prepaid` in the log). If your money does not add up, the `WARN stay:` line shows the `corrected` amount. When more than the prepayment was deducted, it is not refunded and only a `leaving it alone` line is left (so that amounts deducted by other MODs during the stay are not swept in). Rent is not deducted during a stay; it is deducted once, in a `rent:` line, after the stay ends |
| It stops when you choose socializing | If the log has `WARN background: the game's own ... raised`, an exception caused by a bug in the game was caught and processing went on (the only effect is that the image does not change). If it stops without that line, the cause is different, so please report it with that day's section of `crash_log.txt` |
| After pressing stay it stays at "…" and does not return | The `WARN stay: the game's stay failed:` line in the log. It is a record that the game's stay crashed, and shows the type of exception and the state of the building at the time. Even in this case the prepayment is balanced and control should return (if it does not, please report with that line) |
| The house has no caretaker | The `keeper:` line in the log. `using the table` is a record that the generative AI did not answer so someone from the table was used (a caretaker is in place). `WARN keeper:` is a record that none could be set up, and in this case the stay borrows an office clerk as before (`WARN stay: ... has no keeper`) |
| The caretaker is not the owner of the building | The `modnpc:` line in the same log. If `is at <土地>/<建物> as the owner` appears, they are in place. If not, look for `WARN modnpc: facility ... not found` (a record of trying to place them before the building was built; they are placed again the next time the screen is built) |
| `Talk` appears in the house | It should not (you do not talk to the landlord). If it does, the log should have no `modfacility: ... hides` line, meaning the declaration to hide it is not working. `Talk` at inns and shops still appears as before |
| The storage does not open | The `WARN storage:` line. With `cannot build the holder`, the three ways that were tried and their failures are listed (a sign that a game update changed how the holder is built). `the holder has no inventory dict` is a sign that how belongings are held has changed |
| Items you stored disappeared the next time you played | Check whether `storage sync` and `save_game complete` appear side by side in the log. The record is `contracts[].storage` in `state\real_estate\<世界名×主人公名>.json` (the root `shared` if you use the one-for-the-world setting). If you went back to an earlier save, the `history:` line shows which day's contents were restored and how the number of items changed |
| Rent is not deducted | The `rent:` line in the same log. Rent is not deducted if no days have passed (no travel and no stay). During a stay at your own house it is postponed with `rent: postponed` and deducted all at once when the stay ends |
| "Houses and Facilities" does not appear in the list at the lower left | It appears only while you are playing a world. If it does not, check the `hud icons:` line in `out\modloader.log` (whether the MOD button itself appears) |
| The house column of "Houses and Facilities" says "Could not read the records." | The `WARN holdings:` line in this log, and the traceback that follows `holdings: the houses side could not be built` in `out\modloader.log` |
| You want to redo the contract | Delete `state\real_estate\<世界名×主人公名>.json`. The buildings disappear when you load again (the storage contents disappear with it, so take them out first) |

<!-- ja-source: 0=da39a3ee5e 1=b0a610e352 2=80ef892c62 3=6c5aa0f985 4=468aab3d55 5=cef398b9c9 6=3fab9dbed2 7=abcc21de03 8=c11842f285 9=7b0dcc6943 -->
