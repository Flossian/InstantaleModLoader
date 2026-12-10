# `142_balance_quest_stamina`: Change the stamina lost on quest clears by difficulty and damage taken

As the game has it, each quest clear reduces stamina by half of the cap.
The quest's difficulty has no effect, and a quest far easier than your level costs the same amount.
You can accept a quest only when stamina is more than half the cap,
so after clearing one from full stamina, you cannot accept the next quest until you rest at an inn.

This MOD decides the amount lost by the gap between the quest's difficulty and your own level, and adds on the damage taken during the quest.
The difficulty is the same number as the "recommended Lv" shown in the destination list.

| Quest | Stamina lost (default) |
| --- | --- |
| 20 or more easier than your level | 10% of the cap |
| Fair (difficulty = level) | 33% of the cap |
| 20 or more harder than your level | 50% of the cap |
| In between | A value connecting the shares above with a straight line |
| Damage taken | +20% when the total HP lost during the quest reaches half of max HP (if less, proportional to the amount lost) |

Example: for Lv 72 with a stamina cap of 49, an easy quest costs 5, a fair one 16, and a hard one 25.
If you lose a quarter of max HP, 5 more is lost. If you lose half or more, 10 more.
With a fair quest, from full stamina you can accept two in a row if you take little damage.

Companions use the same way of deciding, based on their own level and their own damage taken.
It is as in the game that max HP also goes down when stamina goes down, and max HP is recalculated to match the changed stamina.

| Setting | Meaning |
| --- | --- |
| Stamina spent on a fair quest (% of max) | Default 33. The game's own value is 50 |
| Stamina spent on an easy quest (% of max) | Default 10. The game's own value is 50 |
| Stamina spent on a harder quest (% of max) | Default 50 |
| Level gap that reaches the easy / harder value | Default 20. With 0, every quest below your level takes the easy share and every quest above it the harder share |
| Extra stamina for damage taken (% of max) | Default 20. With 0, damage taken is ignored |
| HP lost for the full extra (% of max HP) | Default 50. When the total HP lost during the quest reaches this, the full amount applies. HP lost between heals is added too |
| Use the same rule for party members | Default ON. If OFF, companions lose half as the game has it |

If you set all three shares to 50 and damage taken to 0, it returns to the game's own behavior (the MOD does nothing).

| Symptom | What to do |
|---|---|
| Nothing changes | Look at `out\quest_stamina.log`. At each clear, one line appears with the level gap, the share, the HP lost, the amount lost and the stamina before and after. If there is no line, the end of the quest was not detected |
| Damage taken is counted low | If you reload in the middle of a quest, damage taken before the load is not counted (at the time of the clear, what is lacking from max HP is counted) |

<!-- ja-source: 0=da39a3ee5e 1=feeb18ba9e -->
