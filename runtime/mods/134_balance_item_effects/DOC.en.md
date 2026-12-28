# `134_balance_item_effects`: Rebuild item effects per category, and use items on companions

What this version rebuilt is healing items.
The additional effects of weapons and armor and the effects of tools, books and materials come later (the files are split per category).

## Healing items

In the game without MODs, food and medicine behave the same way: they cost the stamina equal to the `Fatigue` (`疲労負荷`) (9 to 11 for any item) and restore HP by the `Heal` (`回復`) amount.
The stamina cap is 10 at level 1, so early on, using one item uses up the stamina (GAME.md §2.13.2).

This MOD separates how each sub-kind works, and does not charge stamina.
Items can also be used on companions traveling with you ("Using items on companions" below).

| Sub-kind | Effect | What the description shows |
| --- | --- | --- |
| Food (food) | Restores stamina | `スタミナ回復: N` (Stamina recovery: N) |
| Drink (drink) | Restores stamina (70% of food) | `スタミナ回復: N` |
| Medicine (medicine) | Heals by a share of max HP | `回復: N%` (Heal: N%) |
| Potion (potion) | Heals by a share of max HP (a quarter of medicine) plus removes ailments plus one buff | `回復: N%` / `状態異常: 解除` (Ailments: cured) / `怪力: 筋力 +N` (Might: Strength +N) and the like |
| Herb and mushroom (plant / mushroom) | HP and stamina go up or down | `HP増減: ±N%` (HP change: ±N%) / `スタミナ増減: ±N` (Stamina change: ±N) |

The amount is decided by the value tier (1 to 70, the same as the quest difficulty of that area) and the rarity, and a ±10% spread is drawn once when the item is made and written in the description (the same item always has the same amount).
The rarity multipliers are common 0.8 / rare 0.9 / magical 1.0 / epic 1.1 / legendary 1.25 / mythic 1.5.

Stamina (food). It restores 40 to 50% of the stamina cap for that area's level (10 at Lv 1, 26 at Lv 30, 50 at Lv 73):

| Rarity | 3 | 10 | 20 | 30 | 50 | 70 |
| --- | --- | --- | --- | --- | --- | --- |
| common | 3–4 | 5–6 | 7–9 | 10–12 | 15–18 | 20–24 |
| magical | 4 | 6–7 | 9–11 | 12–15 | 18–23 | 25–30 |
| mythic | 5–7 | 9–11 | 14–16 | 18–22 | 28–34 | 37–45 |

HP (medicine, in % of max HP). Even a cheap early medicine restores 15%:

| Rarity | 3 | 10 | 20 | 30 | 50 | 70 |
| --- | --- | --- | --- | --- | --- | --- |
| common | 15–18 | 17–20 | 19–23 | 21–26 | 25–31 | 30–36 |
| magical | 19–23 | 21–25 | 23–29 | 26–32 | 32–38 | 37–45 |
| mythic | 28–34 | 31–38 | 35–43 | 39–48 | 47–58 | 55–68 |

A potion is a quarter of this (4 to 9% for common). Its main effect is removing ailments.
Only bad effects such as poison, frostbite and lowered abilities are removed; good effects that raise an ability, heal each turn or guard stay (version 9).
The effect decides this, not the name, and anything that changes no number is removed.

### Potion buffs

Drinking a potion gives one buff (version 9).
It ends when the date changes or when another potion is drunk.
It does not run out by number of battles or turns.
One person has only one at a time, and a newly drunk one replaces it.
Drinking during battle uses that turn (the same as the game without MODs).

| Buff | Effect | common | rare | magical | epic | legendary | mythic |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Might (`怪力`) | Strength | +1 | +2 | +3 | +4 | +5 | +6 |
| Agility (`俊敏`) | Dexterity | +1 | +2 | +3 | +4 | +5 | +6 |
| Hardiness (`頑健`) | Constitution | +1 | +2 | +3 | +4 | +5 | +6 |
| Lucidity (`明晰`) | Intelligence | +1 | +2 | +3 | +4 | +5 | +6 |
| Regeneration (`再生`) | Restores this share of max HP each turn in battle | 1% | 1.5% | 2% | 2.5% | 3% | 4% |
| Resistance (`耐性`) | Chance to block an ailment (ability drops included) from an enemy's attack | 20% | 30% | 40% | 50% | 60% | 70% |
| Toughness (`硬化`) | Damage taken | -5% | -7% | -10% | -12% | -15% | -20% |

Which buff it is depends on the words in the item's name and description.
A potion that "fills you with strength" gives Might, one that "cures poison" gives Resistance, and one that "restores mana" gives Lucidity.
For a potion that only says it heals wounds, half give Regeneration and the rest give Might, Agility, Toughness or Hardiness.
It is decided when the item is made and written in the description, so you can tell before buying.

If `121_ui_character_sheet` is installed, the name of the current buff appears in the health status box of the character sheet.

### Herbs and mushrooms

The increase or decrease from herbs and mushrooms is also decided when the item is made and written in the description.
The size is 0.5 to 1.0 times the food or medicine of the same value tier, and the probability of an increase is 70% (default), separately for HP and stamina.
A bad roll is visible, so you can decide from the description whether to sell it or eat it. Using one never takes HP below 1.

Items in old saves are rebuilt at one of these moments: the inventory screen, the description, or use.
Scrolls (scroll) and the game's bundled `薬草` (medicinal herb) (an item with no sub-kind) stay as they were.

### Using items on companions

Right-clicking a healing item in your inventory shows Ally between Consume and Discard (version 10).
Pressing it lists the companions traveling with you beside it as "Use on ...".
Pick one, and one item leaves your inventory while its effect goes to that companion.

- Items that heal by percentage use the max HP of the companion they are used on. A potion's ailment cure and buff also go to that companion
- It works in battle too. Like using an item yourself, it takes your turn
- Companions who have fallen or fled the battle are not listed
- Press Ally again, or press anywhere outside, to close the list without choosing

### Settings

| Setting | Meaning |
| --- | --- |
| Food stamina floor / Stamina per value point | Default 3.0 / 0.35. Food = (floor + value tier × per-point) × rarity |
| Drink rate | Default 0.7 |
| Stamina variance | Default 0.1. A random number of ± this share. Drawn once when the item is made |
| Medicine HP floor / HP % per value point | Default 20% / 0.3%. Medicine = (floor + value tier × per-point)% × rarity |
| HP variance | Default 0.1 |
| Potion HP rate | Default 0.25. A fraction of medicine |
| Rarity multiplier (6 steps) | Default 0.8 / 0.9 / 1.0 / 1.1 / 1.25 / 1.5. For both stamina and HP |
| Chance a herb or mushroom is an "increase" / lower bound of the change | Default 0.7 / 0.5 |
| Potions cure ailments | Default on |
| Curing ailments also removes buffs | Default off. When on, everything is removed, buffs included (how it worked up to version 8) |
| Potions grant a buff | Default on. When turned off, a buff already running stops at once |
| Buff strength multiplier | Default 1.0. Applies to items made from now on |
| Rework items when they are shown | Default on |

### When something goes wrong

- The numbers do not move when used: does a `consumed` line appear in `out\item_effects.log`? If `refused`, the game did not consume it (the item count has not gone down)
- `疲労負荷: 0` (Fatigue: 0) appears in the description: the item is from before the rebuild. Reopen the screen once
- An item whose `回復` (Heal) is still a plain number: an item rebuilt in version 2 or earlier. It works as that number (it does not become a percentage)
- Drinking a potion gives no buff: check whether the description has a buff line (such as `Might: Strength +3`). If not, the setting "Potions grant a buff" is off
- Ally does not appear: check that a companion is traveling with you. It does not appear for items that stay as they were (scrolls and the bundled `薬草`)

<!-- ja-source: 0=da39a3ee5e 1=67584b0ba7 2=0314c10979 3=bcd6cf8f5b 4=a3fc468660 5=eea6353fe5 6=d384507499 7=0df4ab995e -->
