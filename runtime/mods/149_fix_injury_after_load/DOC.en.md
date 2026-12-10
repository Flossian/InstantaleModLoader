# `149_fix_injury_after_load`: Injuries keep lowering ability scores after loading a save

> Disabled because `152_fix_small_bugs` has merged it.
> It is loaded only in debug mode (see "Debug mode" in `README.md`).
> 152 makes the same fix (see the DOC.md of 152).

When you are injured in a quest event, the ability scores go down according to the body part and the severity of the injury (a minor wound to the body gives Con ×0.95).
In the game without MODs, when you load a save, the injury stays but only the ability scores return to their original values.
Until the injury check next runs in a quest event, the ability scores are not lowered even though you are injured.

With this MOD installed, right after loading it rebuilds the ability scores with the injuries applied.

| | Without the MOD | This MOD |
| --- | --- | --- |
| Str / Dex / Con after loading with a minor wound to the body and a severe wound to the arm (originally 30 / 30 / 30) | 30 / 30 / 30 | 28 / 26 / 28 |

- If there is no injury, it does nothing
- Only the protagonist has injuries, so it does not concern party members
- Max stamina is loaded still lowered even without the MOD, so it is not touched
- There are no settings

Which body part lowers which ability score can be seen in the health status panel of the character sheet if `121_ui_character_sheet` is installed.

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| The ability scores are not lowered even after loading | Is there a `倍率を掛け直した` (multipliers were applied again) line in `out\injury_after_load.log`? If not, the protagonist has no injury |
| A `WARN` line appears | The game's function that rebuilds the ability scores has changed with an update |

<!-- ja-source: 0=da39a3ee5e 1=9e24671019 2=50ec5ffb29 -->
