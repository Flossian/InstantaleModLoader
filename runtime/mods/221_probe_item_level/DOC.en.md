# `221_probe_item_level`

Records who decides the level of an item. Targets are the two functions that derive a value from an area's quest difficulty and the actual value the callers pass as `tier`, the six conversions between difficulty, price and level, the tier passed for each shop item, and crafting's `ItemCraftManager.calculate_modification`. The paths that decide the value have been checked to the end (GAME.md §2.13.1.2 / §2.14.2). What remains is collecting counts to derive the formula for `tier` and the multiplier

<!-- ja-source: 0=da39a3ee5e 1=adafa2a654 -->
