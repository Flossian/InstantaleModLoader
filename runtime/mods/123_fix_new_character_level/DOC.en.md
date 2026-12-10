# `123_fix_new_character_level`: Fix new characters starting at level 60

Fixes newly created characters starting at level 60 with 0 experience.
The cause is that the line where the game builds the player passes 60 as the level.
A few lines later it calculates the maximum stamina as if the level were 1,
so a single character is inconsistent (HP is `Con × 52` for level 60, and the maximum stamina is 10 for level 1).
For how the cause was identified, see VERIFICATION_LOG.md §2.36.

> Disabled because the game merged this in main_025.
> It is loaded only in debug mode (README, "Debug mode").
> Newly created characters now start at level 1.
> However, the game's fix does not affect existing saves.
> Only if you want to repair characters saved at level 60 because of this bug,
> turn on the setting below and load that save.

Because the level is returned to 1, HP is also recalculated for level 1 (in measurements, 4.7 to
4.9 times Con).
It takes effect only when this inconsistency is present, and does nothing automatically once the game is fixed.
The record is `out\new_character_level.log`.

Saves already stored at level 60 are not repaired by default (because the level and
HP of a character you had been playing dropping without notice would cause more trouble).
Only a warning is written to the record, so turn the setting ON if you want to repair them.

| Setting | Meaning |
|---|---|
| Also repair characters already saved at level 60 | Default OFF. If ON, a save made by this bug is returned to level 1 at the moment it is loaded |

<!-- ja-source: 0=da39a3ee5e 1=8a38917a98 -->
