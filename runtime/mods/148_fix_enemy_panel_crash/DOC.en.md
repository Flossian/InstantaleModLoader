# `148_fix_enemy_panel_crash`: The game no longer crashes when you open your items during a battle

> Disabled because `152_fix_small_bugs` has merged it.
> It is loaded only in debug mode (see "Debug mode" in `README.md`).
> 152 makes the same fix (see the DOC.md of 152).

If you open and close your items while a battle is being processed (while an enemy image is being generated, or while the choices show "…"), the game can crash.

With this MOD installed, the same operation does not crash.
When you close your items, the enemy panel is shown with the latest contents.

- There are no settings

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| It still crashes when you open your items during a battle | Does the end of `crash_log.txt` show a `ZeroDivisionError` in `update_enemy_display`? Is there an `updated while folded` line in `out\enemy_panel_crash.log`? |
| The enemy panel stays old after you close your items | Is there a `redrew the enemy panel` line in the same log? It is also fixed by the game's own update after the next move |

<!-- ja-source: 0=da39a3ee5e 1=3fbb67e6b8 2=452a455ccb -->
