# `121_ui_character_sheet`: Wider character sheet

> If `317_reputation` is installed, an epithet appears after the level line,
> with a re-roll button to its right (this only reads the file that MOD saves,
> so if you turn it OFF, nothing appears).
> It reads the saved data for the pair of the world you are playing and the protagonist, so the epithet of a previous protagonist you recreated in the same world does not appear (version 5).
> If that MOD's fame has not yet reached the epithet threshold, neither the epithet nor the button appears (version 6).

Expands the player's profile screen to the left, up and down, and adds the lawfulness, skills and traits to it.
In the profile panel without MODs, the right half is ability scores and an empty box, and the left half is only the origin and the health status,
so the lawfulness, skills and traits that the character has are shown nowhere.

For traits, it borrows an empty box the game made and never used,
and for the lawfulness and skills it adds two new ones.
The typeface, size and color of the text are copied from the neighboring health status panel,
so the look stays the same as the game's.
The border also borrows the game's own drawing.
Only the ability scores are changed from centered to left-aligned (lined up in a column, centered text looks floating,
and depending on the typeface the right end gets clipped).
The three columns of origin, lawfulness and ability scores are aligned at the top.

The lawfulness is listed per area (dungeons excluded).
Below 0 means a criminal, and the normal value is 10.
This is the first place where you can see in one list how much you are wanted in each area.

The skill and trait boxes are narrow and show only one name.
If you hover the mouse over a box, a window listing all the names and descriptions appears.
For skills, the remaining uses and the element are listed too.
When another MOD adds items to the skill box, they are listed after the skill name, and the window lists their descriptions too.
If a MOD that gives numeric effects to traits is installed, the trait effects are listed too (effects not active in the current situation are gray).
It disappears when you move the mouse off the box or close the character sheet.

For the origin and the lawfulness too, when the text does not fit in the box, hovering shows a window with the full text (version 9).
The lawfulness lists all areas, including those not listed because of the limit, and areas below 0 are shown in red.
When it fits in the box, nothing appears.

The health status panel lists the injured body parts one per line in the form `胴体: 軽傷` (`Body: Minor wound` in the English display) (version 8).
The panel holds at most two lines, so from three parts on, two or three are put on one line.
Without the MOD, it shows `body: hurt, ` in English as is, and nowhere does it show what went down.
If you hover over the panel, a window appears listing, for each body part, which ability scores are lowered and how severe the injury is.

```
Body: Minor wound
- Con 30 → 28 (×0.95)
- Max stamina ×0.97
Injury 12 (Severe wound at 30)
```

When buffs or ailments are in effect, the injuries are gathered on the first line and the names of the effects are listed on the second (version 11).
Good ones are green, bad ones are red, and those that do not fit are shown as a number, such as "+2 more".
A name too long for the box by itself ends in "…".
In the window that appears when you hover over the panel, the description and the remaining turns of each one follow the injuries.
Some ailments stay after the battle ends, and without MODs there is no place to check them outside battle.
Buffs are those added by other MODs, such as potion buffs (`134_balance_item_effects`).

Hovering over the ability score box shows where the bonuses come from (version 11).
You can tell whether the `+3` in `Str: 30(+3)` comes from equipment, traits, body augmentation or a potion buff.
If there is no bonus, nothing appears.

```
Str +3
- Might +4
- Traits -1
```

The injury severity is a number that increases through quest events, and each time it reaches 10, 30, 60 and 100 the stage becomes one step worse.

| Part | Stage 1 | Stage 2 | Stage 3 | Stage 4 |
| --- | --- | --- | --- | --- |
| Arms | Minor wound: Dex ×0.95 | Severe wound: Str ×0.95, Dex ×0.85 | Paralyzed: Str ×0.85, Dex ×0.75 | Unusable: Str ×0.75, Dex ×0.75 |
| Legs | Minor wound: Dex ×0.95 | Severe wound: Con ×0.95, Dex ×0.85 | Paralyzed: Con ×0.85, Dex ×0.75 | Unusable: Con ×0.75, Dex ×0.75 |
| Body | Minor wound: Con ×0.95 | Severe wound: Str ×0.95, Con ×0.85 | Critical: Str ×0.85, Con ×0.75 | Near death: Str ×0.75, Con ×0.75 |
| Head | Minor wound: Cha ×0.95 | Severe wound: Int ×0.95, Cha ×0.85 | Critical: Int ×0.85, Cha ×0.75 | Near death: Int ×0.75, Cha ×0.75 |
| Organs | Minor wound: Con ×0.95 | Severe wound: Con ×0.85 | Critical: Con ×0.75 | Near death: Con ×0.75 |
| Mind | Mild distress: Wis ×0.95 | Severe distress: Int ×0.95, Wis ×0.85 | Worn down: Int ×0.85, Wis ×0.75 | Deranged: Int ×0.75, Wis ×0.75 |

The maximum stamina is the same for every part, ×0.97, ×0.95, ×0.9 and ×0.85 by stage.
All the multipliers are applied by the game; this MOD only shows them.
Even at stage 4 the ability scores only go down; you neither lose the part nor die.

When an ability score row shows only a multiplier, such as `耐久 ×0.95` (`Con ×0.95`), in gray, that multiplier is not affecting the current ability score.
Right after loading a save, the game resets only the ability scores to their original values while keeping the injuries.
The next time the injury check runs in a quest event, they take effect again.
If `152_fix_small_bugs` is installed, they take effect from right after loading.

The portrait is outside the character sheet, so it does not move.
The sheet expands to the left, up and down, and the right side stops where it does not overlap the portrait.

| Setting | Meaning |
| --- | --- |
| Panel left edge / right edge | A fraction of the window width (default 0.02 / 0.645). The left edge lines up with the status panel at the bottom of the screen, and the right edge is in front of the portrait |
| Panel top edge / bottom edge | A fraction of the window height, measured from the top (default 0.03 / 0.65). The bottom edge is in front of the info panel at the bottom of the screen |
| Most areas listed under the wanted level | Default 24. Areas that do not fit in the box are not listed (the hover window shows them all) |

The game resets the dimensions every time it opens the character sheet, so this MOD reapplies them right after every opening.
The same goes when you resize the window.
If you remove the MOD in the middle of playing,
the expanded dimensions do not return for that session (they return if you restart the game).

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| The panel does not expand | The `character sheet: panel at ...` line in `out\modloader.log`. If it is not there, the character sheet was not found |
| It cuts into other panels | The same line shows the actual four edges. Lowering the panel bottom edge (`枠の下端`, default 0.65) brings it back up |
| The lawfulness stays empty | If N in `character sheet: N area(s)` is 0, no lawfulness has been given in any area yet |
| The ability scores in the health status description are gray | After reloading, the injuries are not affecting the ability scores. It is as explained above and is not a bug in the MOD. Installing `152_fix_small_bugs` makes it stop appearing |

<!-- ja-source: 0=da39a3ee5e 1=a336fea9aa 2=b7b32b3ba5 -->
