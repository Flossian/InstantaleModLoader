# `129_balance_item_price`: Reprice items

The pricing of the game without MODs hardly looks at rarity.
At the same value tier, a common item and a mythic item come out at about the same amount, and the price when selling to a shop is even lower.
Examples picked from real saves:

| Item | The game without MODs |
| --- | --- |
| Mythic treasure (value tier 66) | Sell Price 102G |
| Epic magical material (value tier 4) | Sell Price 3G |
| Mythic relic (value tier 12) | Sell Price 7G |
| Magical dagger (Attack 245) | Buy Price 1,831G |

An inn's Simple Bed is 10G, and the most expensive room (Luxury Room) is 1000G.
Prices in this world are such that both are paid three months in advance,
so selling legendary loot does not even reach one Luxury Room.
There is no point in selling what you pick up, and little reason to buy what is lined up in shops.

This MOD rebuilds the price from the item itself.
It does not multiply the original amount by a factor, so rarity, which had no effect, takes effect here too.

```text
price = base amount per kind × rarity multiplier × kind multiplier × skill/upgrade × overall multiplier
```

- Items that have ability values (a weapon's attack, an armor's defense, a medicine's healing amount) use the ability value as the axis.
  Even at the same tier, a stronger item is more expensive
- Items without ability values (materials, treasures, tools, books) use the value tier as the axis
- The price when selling to a shop is 40% (default) of the price at which the shop sells

How much it comes to by default:

| Item | The game without MODs | This MOD |
| --- | --- | --- |
| Common dagger (Attack 23) | 72 | 282 |
| Common dagger (Attack 96) | 463 | 2,090 |
| Magical dagger (Attack 245) | 1,831 | 15,500 |
| Common leather armor (Defense 227) | 1,833 | 6,260 |
| Common medicinal herb (heals 8) | 14 | 52 |
| Magical medicine (heals 198) | 353 | 2,970 |
| Magical magic material (tier 24), buy | 128 | 1,210 |
| Magical magic material (tier 24), sell | 20 | 484 |
| Mythic relic (tier 12), sell | 7 | 1,910 |
| Mythic treasure (tier 66), sell | 102 | 22,400 |

No item becomes cheaper than in the game without MODs.

Equipment (weapons and armor) is more modest than materials and treasures because the default kind multipliers make it so.
It is faster to pick up equipment on the road than to buy it in shops,
and materials and treasures have no use other than selling to shops.
For the same total, putting more weight on the materials side balances better as a destination for what you pick up.
If you want to progress by buying equipment in shops, set the weapon and armor multipliers back to 1.0.

| Setting | Meaning |
| --- | --- |
| Overall multiplier | Default 1.0. Applied last to every price. Use 0.5 if it feels expensive, 2.0 if it feels cheap |
| Shop buy-back rate | Default 0.4. The price when selling to a shop is this fraction of the price at which the shop sells |
| Weapon multiplier / Wearable multiplier (armor and accessories) | Default 0.7 |
| Healing item multiplier / Consumable multiplier | Default 1.0 |
| Utility multiplier (tools and books) | Default 0.8 |
| Material multiplier (materials and treasures) | Default 1.5 |
| Rarity multiplier: rare / magical / epic / legendary / mythic | Default 1.4 / 2.0 / 3.0 / 4.5 / 7.0 (common is always 1.0) |
| Bonus per upgrade step | Default 0.3. Added for each step to equipment upgraded at the blacksmith |
| Multiplier for items with a skill | Default 1.5 |
| Price floor / ceiling | Default 5 / 9,999,999 |
| Reprice items you already hold when opened | Default ON. If OFF, only items made from now on get the new price |
| Make the money that moves match the displayed amount | Default ON. See "If the display and the settlement differ" below |

The base amounts per sub-kind (32 kinds such as dagger, gem and treasure) are not in the GUI but in
`RATES` of `runtime\mods\129_balance_item_price\balance_item_price.py`.
For adjustments such as "only gems should be more expensive", edit that.

## Items in old saves

The price is written on the item itself and kept in the save.
This MOD reprices at the moment the trade screen is opened and at the moment the description is shown,
so even in a world you are in the middle of playing, the next visit to a shop gives the new prices.
Conversely, even if you remove this MOD, the repriced prices remain
(the items the game reprices return to the original first, in order).

## If the display and the settlement differ

There is no way to check from outside whether the game settles at the displayed amount.
This MOD measures your money before and after a trade,
and if the amount that moved differs from the display, it corrects your money by that difference.
Your money never goes negative.
Runs where it corrected are recorded as `reconcile` in `out\item_price.log`,
and runs where it matched the display are recorded once as `settled`.
After a single trade one of them appears,
so the log tells you whether it was "correct" or "no trade has happened yet".

## When something goes wrong

| Symptom | What to do |
| --- | --- |
| The price does not change | Look at `out\item_price.log`. If there is only the `installed` line and no `->` line, the pricing path has not been passed through yet (open a shop, or hover the cursor over an item) |
| Too high or too low | Move the "Overall multiplier". For a particular kind, use that kind's multiplier |
| Only a particular item is off | The `[...]` in the same log is the axis of the price (`攻撃力=96` (attack=96) or `value=24`). If `skip` appears, that item's value tier and ability values could not be read (`skip` is one line per item per launch) |
| A large number of `reconcile` lines appear | The game settles at amounts different from the display, and this MOD corrects it every time. The behavior is correct, but please report it with these lines attached |
| You want the original prices back | Disable this MOD, then open a shop and wait for the lineup to be replaced (if you also use `312_shop_restock`, they return on the replacement day) |

<!-- ja-source: 0=da39a3ee5e 1=6ff7f630bc 2=57b5833ea2 3=af75d36b6c 4=eefb427596 -->
