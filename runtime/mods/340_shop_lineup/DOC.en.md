# `340_shop_lineup`: Trade at inns and blacksmiths, and give each shop type its own lineup

In the game without MODs, inns and blacksmiths have no `Trade` (`売買する`).
At an inn you can only stay or talk, and at a blacksmith you can only upgrade equipment.
Also, the game always puts one weapon and one armor into every shop's lineup, so swords and armor are lined up even at a clinic or a perfume shop.

This MOD adds the same `Trade` as a shop to inns and blacksmiths, and gives each shop type its own tendency in the goods lined up.

```text
Inn         Trade / Stay overnight (3 months) / Leave / Talk
Blacksmith  Trade / Equipment Upgrade / Leave / Talk
```

The order at the inn is as shown when `135_fix_inn_button_order` is installed. If it is not installed, it is `Trade / Leave / Stay overnight / Talk`.

As with a shop's keeper, `Trade` comes first even while you are talking to the keeper of an inn or a blacksmith.
They talk knowing that they also buy and sell (the inn sells food, drinks, liquor, and a few healing potions, and the blacksmith sells weapons and armor, and both also buy the customer's goods).

After you press it, you get the same trade screen as the game's shops.
The lineup is made by the game, and prices, the confirmation screen, and haggling work as in the game.
The first time you open it, as at a shop, you wait a little for the lineup to be generated.

## Goods lined up

When making the lineup, the instruction "always one weapon and one armor" is replaced with a tendency for each shop type.

| Shop | Goods mainly lined up |
| --- | --- |
| General store / item shop | A wide range of healing items, tools, weapons, armor, and materials |
| Blacksmith | Weapons and armor |
| Inn | Food, drinks, and liquor. A few healing potions too |
| Clinic / apothecary | Healing potions, potions, medicines, and herbs |
| Specialty shop (jeweler, perfume shop, and so on) | Goods that suit the shop's name and description. Weapons and armor only when they suit the sign |

The tendency only requests "mainly", and does not stop other goods from mixing in (healing potions may be lined up at a blacksmith).
Weapons and armor take up many cells on the shelf, so the extra goods added freely to a blacksmith opened for the first time are materials and maintenance tools, not weapons and armor.
If it bothers you that one weapon and one armor slip into an inn or a clinic, turn OFF the setting "Also line up weapons and armor that do not suit the shop type".
When it is OFF, weapons and armor are not made at inns and clinics, and are not put on the shelf even if they come back.
When weapons and armor are removed at a shop opened for the first time, 2 to 6 goods of that shop's tendency are added so the shelf does not look bare (the number added varies each time. It waits for the LLM once).
Some specialty shops have weapons or armor as their sign, so this setting does not stop them.
The specialty product of `405_regional_economy` is lined up at every shop. The item is the land's specialty as it is, and is not necessarily the shop's tendency.

The tendency is applied only when the lineup is made.
A shop that already has a lineup continues to sell from its current shelf.
If `312_shop_restock` is installed, at restocking the shelf is replaced with one that follows the tendency.

## Settings

| Setting | Meaning |
| --- | --- |
| Also line up weapons and armor that do not suit the shop type | Default ON. If OFF, weapons and armor are not made at inns and clinics (the same for the restocking of `312_shop_restock`). When removed at a shop opened for the first time, 2 to 6 goods of the tendency are added. Goods already on the shelf stay as they are until the next restock |

## Selling

The selling side is the same as the game's shops, and you can sell anything to the keeper of an inn or a blacksmith too.

## When used with other MODs

| MOD | When used with this MOD |
| --- | --- |
| `312_shop_restock` | The lineups of inns and blacksmiths are also replaced as days pass. The replacement is also made with the tendency of each shop type |
| `336_crime_overhaul` | You can steal from the shelves of inns and blacksmiths too. Stolen goods cannot be sold at that shop |
| The shopkeeper's cowering of `338_town_incidents` / `336_crime_overhaul` | Applies to the prices at inns and blacksmiths, as at shops |
| `331_facility_investment` | It does not add to your own facilities and does not give them a tendency (331 opens your own facilities) |

## When removed

`Trade` at inns and blacksmiths disappears the next time you enter again.
The goods the keeper holds, and the lineup template the game wrote into the facility, remain in the save.
Both have the same form as the game's shops, so removing them does not affect play.
From the next time a lineup is made, it returns to the game's instruction (one weapon and one armor).

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| `Trade` does not appear at an inn or a blacksmith | The `entry: copied` and `sweep:` lines in `out\shop_lineup.log`. If there is no `entry:`, there is not yet a single shop in that world (it copies from a shop, so it appears once you load a town that has a shop). Right after loading, it appears when you choose anything once |
| `Trade` does not appear at only a certain inn or blacksmith | The `withheld at` line in the same log. A facility added with the save editor is not in the world skeleton data (`world_data.json`) and the game's trade cannot open it, so it is not shown (pressing it would cause an error). If you turned ON the setting of `146_fix_save_only_entities` (default OFF), that MOD makes it openable, so it appears. It also appears if you copy the facility and keeper into `world_data.json` with the editor |
| Only goods different from the shop's tendency are lined up | The `done at` line in the same log (counts per type are listed). If `rewrites=0`, the game's instruction text has changed and the replacement is not applied. `dropped=` is the number of weapons and armor not put on the shelf because of the setting. A shop that has had a lineup before keeps its original shelf until it is remade |
| The keeper of an inn or a blacksmith answers "this is not a shop" | The `talk: added selling_response` line in the same log. If it is missing, the person you are talking to is not that facility's keeper, or the facility is not showing `Trade` |
| The trade screen does not open | The exception in `out\modloader.log`. If the keeper cannot be obtained, the game cannot start trading |

<!-- ja-source: 0=da39a3ee5e 1=4d05370ebd 2=af9f7e33a0 3=151a38c158 4=d7d9e4a6a9 5=466a847e54 6=024c67b8db 7=b77d66f9a4 -->
