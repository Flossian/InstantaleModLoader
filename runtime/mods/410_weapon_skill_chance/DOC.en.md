# `410_weapon_skill_chance`: Weapons sometimes carry a skill

In the unmodded game, weapons with a skill appear only in shop lineups, about 1 in 8.
They are not attached to weapons made by crafting, weapons requested by text, or weapons obtained through events and quests.

With this MOD installed, a draw is made when a weapon is made or obtained, and a skill is attached to a weapon that wins.
The contents of the skill (attribute, effect, strength, number of uses) are made to suit the item by the skill generation that the game itself uses for shop items.
Strength is decided by the item's value and rarity, so a better weapon tends to get a stronger skill.
The chance of winning rises the higher the protagonist's INT and DEX are (the maker's skill).
INT and DEX are taken as the values with bonuses from equipment and so on added (19 if the status screen shows `INT: 16(+3)` (`知力: 16(+3)`)).

- When a weapon with a skill is equipped, you can use that skill in battle. If you have a companion equip it, the companion uses it too (see "Skills of companions' weapons" below)
- In the description field, the effect and the number of uses appear under the skill name. They also appear for skills the game attached from the start
- One LLM call is used to make the skill, so only when it wins, it takes a few seconds longer for the item to appear
- An item that missed is not redrawn. It is not attached to weapons you already had

| Setting | Meaning |
| --- | --- |
| Crafted weapons (`クラフトで作った武器`) | Default 20%. At 0 it is as in the game (not attached) |
| Weapons from free text and events (`テキスト・イベントで手に入る武器`) | Default 5%. Weapons made by asking in text, and weapons obtained through events and quests. At 0 it is as in the game (not attached) |
| Shop weapons (extra) (`店の武器（上乗せ）`) | Default 0%. A draw is made just one more time for shop weapons to which the game did not attach a skill. Weapons made by a shop owner or companion, such as weapons laid out by a MOD that swaps shop lineups (`312_shop_restock` and so on) and companions' starting equipment (`407_npc_starting_equipment`), are also drawn at this chance. Weapons that enemies appear carrying in battle are drawn at the free text and events chance |
| Use INT and DEX (`INT・DEX で確率を変える`) | Default ON. Multiplies the chance above by a rate based on the protagonist's INT and DEX (the table below). When OFF, the chance above is used as it is |
| Weapons it applies to (`倍率を掛ける武器`) | Default "Crafted and other weapons". If "Crafted only", the chance for free text and event weapons stays as above. It is not applied to shop weapons |
| Certain at or above / Zero at or below / Second tier when both reach / Third tier when the sum reaches / Second-tier rate and third-tier rate (`100% になる値・0% になる値・2段目になる値・3段目になる合計・各段の倍率`) | The numbers in the table below. Default 60 / 10 / 25 / 61 / 2x / 3x. A value of 0 for "certain at" means it is not used |
| Show the skill's effect in the item details (`説明欄にスキルの効果を出す`) | Default ON. Display only, and not left in the save |
| Companions use their weapon's skill (`仲間も武器のスキルを使う`) | Default ON. When OFF, it is as in the unmodded game (companions do not use their weapon's skill) |

The rate by INT and DEX (checked from the top, the first one that applies. It caps at 100%):

| Protagonist's INT and DEX | Chance | With the defaults, crafting 20% / free text and events 5% |
| --- | --- | --- |
| Either is 60 or more | Always attached | 100% / 100% |
| Either is 10 or less | 0 (not attached) | 0% / 0% |
| Sum is 61 or more | 3x | 60% / 15% |
| Both are 25 or more | 2x | 40% / 10% |
| Otherwise | As is | 20% / 5% |

If you change the settings, they take effect after you restart the game.

## Skills of companions' weapons

In the unmodded game, even if a companion has a weapon with a skill, they do not use that skill.
A companion's techniques are chosen from their own skill list, and the weapon's skill does not enter it.

Only during battle, this MOD adds the skills of the items a companion wears to the companion's techniques.
On the companion's turn, the AI referee chooses it the same way as other techniques.

- The number of uses stays on the weapon. A companion's remaining uses return to the maximum when they rest at an inn
- When the battle ends, it is removed from the technique list. It does not enter the companion's techniques in the save either
- If a companion already has a technique of the same name, their own technique is kept
- In the unmodded game you cannot have a companion equip anything. Put it into the companion's equipment slots in the transfer window of `402_party_inventory_transfer`
- It is `137_fix_npc_skill_uses` that stops used-up skills from being chosen. Without it, they keep being chosen even when the uses run out

## Things to know

- Among a skill's effects, those that raise or lower ability scores (buffs and debuffs) do not affect the numbers in the unmodded game's battle.
  If `319_battle_tactics` is installed, they work as status ailments
- Even for a "single enemy" skill, the battle's judgment may hit multiple enemies.
  This is a quirk of the game's own judgment, and happens not only with this MOD's skills
- If `129_balance_item_price` is installed, the price of a weapon with a skill goes up

## Troubleshooting

| Symptom | What to do |
|---|---|
| A skill is never attached | Look at `out\weapon_skill_chance.log`. If it is `INT=… DEX=… -> low`, the ability scores are low and the chance is 0%. If it is only `missed the`, the draw was lost |
| `skill generation failed` appears | The LLM's response could not be received. The item stays without a skill. If it continues, report it with that line |
| The effect does not appear in the description field | Is the setting "Show the skill's effect in the item details" ON? It does not appear for items with no skill |
| A companion does not use the weapon's skill | Check whether a `battle: <仲間> can use '<スキル>'` (`battle: <companion> can use '<skill>'`) line appears at the start of the battle. If not, the companion has not put that weapon in their equipment slots. If it does, the referee is just choosing other techniques |
| Nothing appears in the log | Check whether `out\modloader.log` has a `weapon skill chance: installed` line, that is, whether the MOD is loaded |

<!-- ja-source: 0=da39a3ee5e 1=8f0dc18c7e 2=7ea50b1d2b 3=bd932f2e92 4=6d505080b2 -->
