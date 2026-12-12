# `152_fix_small_bugs`: Fix small bugs in the game, all in one

Fixes five small bugs in the game.
None of them changes how the game plays, so there are no settings.

| What is fixed | Without the MOD | This MOD |
| --- | --- | --- |
| Items during a battle | If you open and close your items while a battle is being processed (while an enemy image is being generated, or while the choices show "…"), the game can crash | It does not crash. When you close your items, the enemy panel is shown with the latest contents |
| Injuries after loading | When you load a save, the injury stays but only the ability scores return to their original values, until the injury check next runs in a quest event | Injuries affect the ability scores from right after loading |
| The "…" while waiting | Sometimes runs at more than twice the speed | Runs at the normal speed (one frame per about 0.3 seconds). The length of the wait does not change |
| Facility numbers in quest dungeons | When a quest is created, for example by searching for quests, the numbering counter for facilities (`facility` in `index`) does not advance, so dungeons share the same facility numbers | The counter advances, and the numbers of newly created dungeons do not overlap |
| Goods that do not fit on a shop's shelf | When the game makes a shop's lineup, or adds goods after each trade, it makes goods without checking the free cells on the shelf (4×6 cells). Goods that do not fit stay in the shop without being placed on the trade screen | If a newly made item does not fit on the shelf, it is treated as never made. Goods already there stay as they are |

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

The overlapping numbers do not cause a visible problem during play (the game keeps facilities separately for each area).
This bug is the reason a save editor reports that the numbering counter has not caught up.

A counter that is already behind catches up the next time a quest dungeon is created.
Numbers that already overlap are not reassigned.

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| One of the fixes is not working | Is the name of that fix in the `small bugs: applied` line in `out\modloader.log`? If it is after `FAILED`, report it with the log entry just above |
| It still crashes when you open your items during a battle | Does the end of `crash_log.txt` show a `ZeroDivisionError` in `update_enemy_display`? Is there an `updated while folded` line in `out\enemy_panel_crash.log`? |
| The enemy panel stays old after you close your items | Is there a `redrew the enemy panel` line in `out\enemy_panel_crash.log`? It is also fixed by the game's own update after the next move |
| The ability scores are not lowered even after loading | Is there a `倍率を掛け直した` (multipliers were applied again) line in `out\injury_after_load.log`? If not, the protagonist has no injury |
| The "…" still runs fast | Is there a `stopped an extra run` line in `out\busy_dots_speed.log`? |
| The "…" stays still during a wait | Turn this MOD OFF and try the same scene. If it moves with it OFF, report with `out\busy_dots_speed.log` and `out\modloader.log` attached |
| A shop's goods overflow its shelf | Is there a `removed` line in `out\shop_shelf.log`? Shelves that overflowed before this MOD stay as they are |
| The save editor still reports it after a quest was created | Is there an `ids: index['facility'] ->` line in `out\facility_numbering.log`? |

<!-- ja-source: 0=da39a3ee5e 1=af5f62d91a 2=89f0059229 3=40a0926645 4=d8a9f4a0f8 -->
