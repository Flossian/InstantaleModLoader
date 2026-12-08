# `108_fix_shop_inventory_overflow`: Fix the crash when opening the trade screen

Fixes the `IndexError` that crashes the game the moment you try to buy or sell at a shop.
When the placement of items overflows, it hands the item to the game's own "place in an empty spot" function.

> Disabled because the game merged this in main_024.
> It is loaded only in debug mode (README, "Debug mode").
> However, this crash cannot be triggered on purpose, so it has not been confirmed
> whether the game fixed it or this MOD was preventing it.
> If the game crashes on the trade screen, turn on debug mode and bring this MOD back.

## When something goes wrong

| Symptom | What to do |
|---|---|
| The game crashes when you try to buy or sell at a shop | Turn on debug mode and bring this MOD back. Instead of crashing, an overflowing item may be placed in a different slot |

<!-- ja-source: 0=da39a3ee5e 1=2898129fb3 2=a99ffa81b2 -->
