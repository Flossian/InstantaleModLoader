# `312_shop_restock`: Update shop stock as days pass

What lines up on the trade screen is exactly the goods the shop's owner holds.
The game has no mechanism to swap them out, so

- the lineup stays as it was when first opened
- the goods you sold are piled onto the owner's inventory,
  and once all 24 slots are filled you can no longer sell anything more to that shop

When a shop is opened after a set number of in-game days have passed, this MOD
swaps out the owner's inventory.
The game itself makes the goods, so prices and the tendency of the lineup are as usual.

## Stopping bought goods from being remade on the spot

The game without this MOD makes one new item to replace a sold one and puts it back on the shelf each time you open a shop.
What comes back is food, drinks, medicine, potions, and tools; weapons, armor, and accessories do not come back.
Because of this, only healing items never run out, and if you raise the healing amount with `134_balance_item_effects`, you are effectively immortal.

By default this MOD stops that.
What it stops is only this: "of the goods added during that visit, those that are in the original lineup are removed before the screen appears".
Goods that the game newly makes at each trade (weapons, armor, and the like that are not in the original lineup) line up on the shelf, so the lineup changes each time you visit.
It does not touch the facility's lineup template, and the remake on the day of a swap works as before.

| Setting | Meaning |
| --- | --- |
| Days between restocks | Default 30 (in-game days). A shop for which this many days have passed since the last swap is swapped the next time it is opened |
| Restock on the first visit | Default OFF. When OFF, a shop opened for the first time only records the date and keeps the original lineup |
| Keep sold-out goods sold out | Default ON. When OFF, it is the same as the game without this MOD (you can buy the same healing item any number of times). Even in a shop swapped to a new lineup, the consumables and tools of the original lineup mix in from the next visit |
| Generate new goods on restock | Default ON. A whole new lineup is made with the game's LLM generation. One swap calls the LLM once. When OFF, goods are remade with the same item names as the original lineup |

In a swap, a whole new lineup is made with the LLM (default ON).
Items different from before line up, including weapons and armor.
What is sent to the LLM is the names and descriptions of the shop and the land, the value of the original lineup, and the previous item names (no duplicates),
and the goods that come back are put on the shelf through the game's generation entry point (images, prices, and effects as usual).
While waiting for the LLM, the same waiting display as the game (an animation of dots) is shown, and choices and free input are blocked.
When OFF (or when the LLM returned nothing), goods are remade with the same item names as the original lineup.
When the LLM returns fewer goods than requested, only the missing number is filled with goods from the original lineup.
When the game refills a shop it emptied, it does not make equipment, so this MOD fills that part by calling the game's generation.

If `340_shop_lineup` is installed, a swap also builds the lineup by the tendency of each shop type (blacksmiths get weapons and armor, inns get dishes, drinks, alcohol, and so on).
If you have stopped weapons and armor at inns and clinics in the settings of 340, they are not made at a swap either, and they are not remade even if they were in the original lineup.
If it is not installed, weapons and armor are included, as in the game.

The goods you sold also disappear at a swap.
If you intend to sell back (buy again), buy it back before the swap day passes.

The date of the last swap goes not into the save but into `state\shop_restock\<world name x protagonist name>.json`.
If you delete it, the next visit goes back to being treated as the "first" (the lineup stays as is).
When you recreate the protagonist in the same world, the shop records also start from the beginning.
A record made by an earlier version with only the world name (`<world name>.json`) is moved, when found, as belonging to the protagonist currently playing, and the original file is deleted.
If that world has a record of another protagonist's playthrough, it might have been that protagonist's record, so it is not moved (`TECH.md` §5.4).

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| It never swaps | `out\shop_restock.log`. If `not due:`, not enough days have passed yet (`day=` is today, `last=` is the day of the last swap). If there is only `first visit:`, that shop has only recorded its reference date |
| The shop became empty | `WARN not refilled:` in the same log. This is the case where the game did not refill the empty inventory; the goods are written back on the spot, and from then on this MOD does not empty it. Open it again and the original lineup is there |
| The same item names line up even after a swap | The `mod_shop_restock:` line in `out\shop_restock.log` (the LLM's response) and `new stock:`. If `WARN new stock:`, the LLM is not returning structured output (common when a local model does not honor json_schema) |
| The lineup shrinks even after a swap | Check whether `built missing:` appears in `out\shop_restock.log`. If it does not and `kept in stock:` appears, there is no generation entry point and the original goods are put back |
| A shop I bought out stays empty | "Keep sold-out goods sold out" is working (the `kept sold out:` line). The lineup returns when the swap day comes. To get it back sooner, shorten the days or turn this setting OFF |
| Goods I bought still return to the shelf | Check whether `kept sold out:` appears in the same log. If it does not, the setting is OFF, or that shop is treated as "opened for the first time" (no record in `state\shop_restock\<world name x protagonist name>.json`) |
| A shop where I bought nothing stays empty | Up to version 4, a shop whose lineup generation failed when first opened (an LLM failure) was read as sold out, and the next time it was opened, the whole lineup the game made was removed (`kept sold out:` appeared even though nothing was bought). Fixed in version 5. A shop that became empty during version 4 gets its lineup back on the swap day |
| A shop I traded at for the first time shows only goods that were there before | Up to version 7, if the owner of a shop whose lineup had not been made yet held goods before any trade, the game's first-made lineup was read as a remake of sold-out goods and everything was removed (`kept sold out:` right after `first visit:`). It happened at a blacksmith to which `340_shop_lineup` had added trading. Fixed in version 8. A shop where that happened during version 7 gets its lineup back on the swap day |
| The image of a swapped item does not match its name | Up to version 5, the one-line appearance of an item (the clue for choosing an image) was requested in Japanese. Image matching works only on English sentences, so images that resembled none of the goods were attached. From version 6 it is requested in English. The images of goods that lined up during version 5 do not change |
| It says the owner cannot be resolved | `skip: cannot resolve the shop owner`. Nothing is done at a facility with no owner (a corridor or an entrance). If it appears at a shop, no `owner` is set for that facility |
| I want to buy back goods I sold | They disappear once the swap day passes. Lengthen the days, or buy them back right after selling |

<!-- ja-source: 0=da39a3ee5e 1=fae136a7db 2=c482db56f6 3=2d84751479 -->
