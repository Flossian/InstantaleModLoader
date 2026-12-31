# `152_fix_small_bugs`: Small bug fixes

Fixes eleven small bugs in the game.
None of them changes how the game plays, so there are no settings.

| What is fixed | Without the MOD | This MOD |
| --- | --- | --- |
| Items during a battle | If you open and close your items while a battle is being processed (while an enemy image is being generated, or while the choices show "…"), the game can crash | It does not crash. When you close your items, the enemy panel is shown with the latest contents |
| Injuries after loading | When you load a save, the injury stays but only the ability scores return to their original values, until the injury check next runs in a quest event | Injuries affect the ability scores from right after loading |
| The "…" while waiting | Sometimes runs at more than twice the speed | Runs at the normal speed (one frame per about 0.3 seconds). The length of the wait does not change |
| Facility numbers in quest dungeons | When a quest is created, for example by searching for quests, the numbering counter for facilities (`facility` in `index`) does not advance, so dungeons share the same facility numbers | The counter advances, and the numbers of newly created dungeons do not overlap |
| Goods that do not fit on a shop's shelf | When the game makes a shop's lineup, or adds goods after each trade, it makes goods without checking the free cells on the shelf (4×6 cells). Goods that do not fit stay in the shop without being placed on the trade screen. Even when the cells add up to 24 or less, gaps left beside tall weapons can keep an item out | If some goods do not fit, it looks for an arrangement where all of them fit and places them so. If they still do not fit, it removes as few newly made goods as possible and treats them as never made. Goods already there are not removed |
| Unreadable worlds | If the data or the save of even one world cannot be read, the game crashes on "Start" on the title screen and no other world can be chosen. It happens even with the files of a world you never played | It does not crash. Unreadable worlds are left out of the list, and the files that could not be read are shown at the bottom right of the world list |
| What you do in a generated town gets into `world_data.json` | After you arrive at a town for the first time, what you do there until you reload (conversation records, relationships and so on) gets into `world_data.json` as well as `savedata.json`. A new protagonist made in the same world starts from it | It does not. `world_data.json` keeps only what the town was when it was generated |
| The screen after an epilogue | If you finish a citizenship epilogue, return to the title and start another life without closing the game, the previous protagonist's screen stays in front | The new protagonist's screen is shown |
| A person with no portrait | If the game shows a person whose portrait is not ready yet, it can crash | It does not crash. The portrait area is empty, and the portrait appears when the person is shown after it is ready |
| A story quest loaded partway | If you load a save in the middle of a story quest, the game treats it as a town quest. Even after you complete it and return, the story quest stays incomplete | It is treated as a story quest, and completing it moves the story forward |
| The Back button on list screens | On the world list and on the screens for deleting worlds, protagonists and presets, the frames and text of the list show through the Back button. On the preset deletion screen, the Back button also lacks its bottom border | They do not show through, and the bottom border is drawn. The button's position and size do not change |

The three MODs `140_fix_busy_dots_speed`, `148_fix_enemy_panel_crash` and `149_fix_injury_after_load` have been merged into this MOD.

## Injuries and ability scores

When you are injured in a quest event, the ability scores go down according to the body part and the severity of the injury.
An example of loading with a minor wound to the body and a severe wound to the arm:

| | Str | Dex | Con |
| --- | --- | --- | --- |
| With no injury | 30 | 30 | 30 |
| After loading without the MOD | 30 | 30 | 30 |
| After loading with this MOD | 28 | 26 | 28 |

Only the protagonist has injuries, so it does not concern party members.
Max stamina is loaded still lowered even without the MOD, so it is not touched.
Which body part lowers which ability score can be seen in the health status panel of the character sheet if `121_ui_character_sheet` is installed.

## Facility numbers

Overlapping numbers normally cause no visible problem (the game keeps facilities separately for each area).
The exception is loading a save in the middle of a quest in a dungeon whose numbers overlap.
Your current location can become a place in another dungeon that has the same number.
While it is wrong, the go-on choice of `414_quest_dungeon_route` does not appear either.
The location is correct again once you move to the next place in the dungeon.

This bug is the reason a save editor reports that the numbering counter has not caught up.

A counter that is already behind catches up the next time a quest dungeon is created.
Numbers that already overlap are not reassigned.
The exception above does not happen in dungeons created after you install this MOD.

## Story quests loaded partway

The fix takes effect when you load a save made in the middle of a quest with this MOD installed.
A story quest left incomplete by this bug can be accepted again from the quest board.
It starts over from the beginning.

## What you do in a generated town

A new protagonist's save is made from `world_data.json`.
For things generated during play (the people, facilities and quests of a town you visit for the first time, the skills of a person you talk to for the first time, a shop's lineup), the game keeps one and the same object in the data for `world_data.json` and in the data for the save.
Until you reload, what is written to the save also gets into `world_data.json`.

Right before each save, this MOD finds what is shared this way and replaces the `world_data.json` side with a separate copy.
Only the numbers for the next person or facility (`index`) stay shared, so that numbers do not overlap.

What is already in `world_data.json` is not changed,
because it cannot be told apart from values written on purpose with the save editor or similar tools.
To fix it, use "Fix World Data" in the save editor.

## Unreadable worlds

The lines at the bottom right of the world list are the files that could not be read.
They are shown relative to the game's data folder (`%LOCALAPPDATA%\Darmabeko\Instantale`).
This MOD does not delete, rewrite or move the files.

| File shown | How to fix it |
| --- | --- |
| `worlds\<world>\world_data.json` | Close the game and move the `worlds\<world>` folder somewhere else. If it is a world that comes with the game, the game installs it again the next time you open the list. A world you made yourself cannot be restored without a backup |
| `saves\<world>\savedata.json` | Close the game and move the `saves\<world>` folder somewhere else. The world comes back to the list as a world with no protagonist. Your progress cannot be restored without a backup |

A file ends up empty when, for example, the PC loses power in the middle of a save.

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| One of the fixes is not working | Is the name of that fix in the `small bugs: applied` line in `out\modloader.log`? If it is after `FAILED`, report it with the log entry just above |
| It still crashes when you open your items during a battle | Does the end of `crash_log.txt` show a `ZeroDivisionError` in `update_enemy_display`? Is there an `updated while folded` line in `out\enemy_panel_crash.log`? |
| The enemy panel stays old after you close your items | Is there a `redrew the enemy panel` line in `out\enemy_panel_crash.log`? It is also fixed by the game's own update after the next move |
| The ability scores are not lowered even after loading | Is there a `倍率を掛け直した` (multipliers were applied again) line in `out\injury_after_load.log`? If not, the protagonist has no injury |
| The "…" still runs fast | Is there a `stopped an extra run` line in `out\busy_dots_speed.log`? |
| The "…" stays still during a wait | Turn this MOD OFF and try the same scene. If it moves with it OFF, report with `out\busy_dots_speed.log` and `out\modloader.log` attached |
| A shop's goods overflow its shelf | Is there an `arranged` (rearranged) or `removed` line in `out\shop_shelf.log`? Shelves that overflowed before this MOD stay as they are |
| The game still crashes on "Start" | Is there a `left … out of the list` line in `out\world_list.log`? If not, report it with the end of `crash_log.txt` and `out\modloader.log` attached |
| Records of talking in a first-visit town show up for a remade protagonist | Is there a `separated` line in `out\world_alias.log`? What got in before you installed this MOD stays |
| The previous protagonist's screen is shown in the life after an epilogue | Is there a `removed … old play screen(s)` line in `out\epilogue_screen.log`? Restarting the game also fixes it, even without the MOD |
| The game still crashes when a person is shown | Does the end of `crash_log.txt` show `ValueError: None is not allowed` in `update_character_image`? Is there a line in `out\missing_portrait.log`? |
| The story does not move forward even though you completed the quest after loading | Is there a `restored its kind` line in `out\story_quest_kind.log`? |
| The list still shows through the Back button | Does it still show through after you reopen the screen? Is there a `filled 1 button(s)` line in `out\list_back_button.log`? |
| The save editor still reports it after a quest was created | Is there an `ids: index['facility'] ->` line in `out\facility_numbering.log`? |

<!-- ja-source: 0=da39a3ee5e 1=380edf14ad 2=89f0059229 3=77979eba46 4=861fc145ad 5=dcc6741e24 6=37ec124f44 7=4dd2eaf566 -->
