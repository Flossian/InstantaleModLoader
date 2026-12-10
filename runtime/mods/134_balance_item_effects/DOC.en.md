# `134_balance_item_effects`: Rebuild item effects per category

What this version rebuilt is healing items.
The additional effects of weapons and armor and the effects of tools, books and materials come later (the files are split per category).

## Healing items

In the game without MODs, food and medicine behave the same way: they cost the stamina equal to the `Fatigue` (`疲労負荷`) (9 to 11 for any item) and restore HP by the `Heal` (`回復`) amount.
The stamina cap is 10 at level 1, so early on, using one item uses up the stamina (GAME.md §2.13.2).

This MOD separates how each sub-kind works, and does not charge stamina.

| Sub-kind | Effect | What the description shows |
| --- | --- | --- |
| Food (food) | Restores stamina | `スタミナ回復: N` (Stamina recovery: N) |
| Drink (drink) | Restores stamina (70% of food) | `スタミナ回復: N` |
| Medicine (medicine) | Heals by a share of max HP | `回復: N%` (Heal: N%) |
| Potion (potion) | Heals by a share of max HP (a quarter of medicine) plus removes ailments | `回復: N%` / `状態異常: 解除` (Ailments: cured) |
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

The increase or decrease from herbs and mushrooms is also decided when the item is made and written in the description.
The size is 0.5 to 1.0 times the food or medicine of the same value tier, and the probability of an increase is 70% (default), separately for HP and stamina.
A bad roll is visible, so you can decide from the description whether to sell it or eat it. Using one never takes HP below 1.

Items in old saves are rebuilt at one of these moments: the inventory screen, the description, or use.
Scrolls (scroll) and the game's bundled `薬草` (medicinal herb) (an item with no sub-kind) stay as they were.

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
| Potions remove ailments | Default on |
| Rebuild items you already hold when opened | Default on |

### When something goes wrong

- The numbers do not move when used: does a `consumed` line appear in `out\item_effects.log`? If `refused`, the game did not consume it (the item count has not gone down)
- `疲労負荷: 0` (Fatigue: 0) appears in the description: the item is from before the rebuild. Reopen the screen once
- An item whose `回復` (Heal) is still a plain number: an item rebuilt in version 2 or earlier. It works as that number (it does not become a percentage)
- Potion buffs are not implemented. They will be added once how ability scores are held at run time has been measured

<!-- ja-source: 0=da39a3ee5e 1=fb76cb7cf7 2=a4d5e0e793 3=7936fd11ec -->
