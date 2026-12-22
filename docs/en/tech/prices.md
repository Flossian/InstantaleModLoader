# Prices

Only the loader writes prices to the game, and MODs register functions that return amounts.
Registrations can be removed with `durations.forget(owner)`. The loader removes the registrations of disabled MODs.

## 3.3.4 Inn prices (`INN_ROOM` of `prices`)

```python
from instantale_modloader import prices

# A MOD that decides the amount and the name of a room. Call these inside apply(), and also install the common hook
prices.declare(prices.INN_ROOM, room_price_for, owner=owner, write=write)
prices.install_inn(ctx, write)

# A MOD that applies an adjustment such as a multiplier to the amount. Several MODs can register, and adjustments are applied in order of registration
prices.adjust_inn(owner, fn, write=write)            # fn(app, quality, price) -> new amount | None
prices.install_inn(ctx, write)

# A MOD that refers to the amount and the name
price = prices.inn_room(app, quality, write=write)   # the amount after all adjustments. The amount the game actually deducts from the money
name = prices.inn_room_name(app, quality, lang="en") # the name of the room
```

The function registered for `INN_ROOM` has the form `fn(app, quality=…)` and returns `{"price": int}`.
`"name"` (the name of the room) and `"label"` (the format of the button text, default `{name}({price}G)`) may be added.

| `quality` | Room name | Amount without MODs (`GAME_ROOM_PRICES`) |
|---|---|---|
| `kennel` | Doghouse | 0 |
| `bunk` | Simple bed | 10 |
| `private_room` | Private room | 100 |
| `luxury_suite` | Luxury room | 1000 |

| Function | Behavior |
|---|---|
| `inn_room(app, quality)` | Returns the amount after adjustments |
| `inn_room_base(app, quality)` | Returns the amount before adjustments |
| `inn_room_name(app, quality, lang=None)` | Returns the name given by a MOD, otherwise the game's name. The game's name is the Japanese source text if `lang` is omitted, and the translation in that language if it is given (English if it is not in the table. [§5.17](i18n.md)). When writing it into a prompt, pass the prompt's language |
| `inn_price_sources()` | Returns `(the MOD deciding the amount, [MODs that registered adjustments])` |
| `forget_inn_prices(owner)` | Removes only the registration of inn price adjustments |

`inn_room` and `inn_room_base` return None, not 0, for an unknown `quality`.
This is so that a prepayment adjustment is not made with an estimated amount when the values of `quality` change with a game update.

### The common hook for inn prices (`install_inn`)

Only one common hook is installed, no matter how many MODs call this.

| Processing | Contents |
|---|---|
| Room buttons | Rewrites `text` with the decided name and amount. If both are the same as the values without MODs, the game's wording is used. `args` is not changed |
| Not enough money | If the amount differs from the value without MODs and the money is not enough, it refuses at the moment the button is pressed. The room choices remain |
| Payment | Before the game deducts from the money, adds "the amount without MODs minus the decided amount" to the money (prepayment adjustment). If the game did not deduct, the money is restored |
| Identifying the room | Identified by `quality`. If the value is unknown, identified by the amount read from the button text. If neither identifies it, both the display and the amount are left as the game's |

It is adjusted by prepayment because the game rewrites `player.gold` directly and no function lets you hook the moment of payment.
If the difference were returned after the payment, money that other MODs added or removed in the meantime would also be included in the difference.

## 5.9 Item prices (`prices`)

```python
from instantale_modloader import prices

def apply(ctx):
    prices.install(ctx, write)                   # the common hook. Only one is installed, no matter how many MODs call this

    # A MOD that registers a price formula. Only one formula is active, and a later registration takes precedence
    prices.declare_base(owner, base_for, on_sight=True, write=note)
    #   base_for(item) -> {prices.BUY: amount, prices.SELL: amount, "axis": name shown in the log} or None

    # A MOD that registers an adjustment. All are applied, in order of registration
    prices.adjust(owner, regional_for, temporary=True, write=write, note=note_for)
    #   regional_for(item, key, price) -> new amount or None (no change)
    #   note_for(item, key) -> (heading, reason). Shown in the breakdown of the amount. If omitted, the name of the `owner`
```

| Function or argument | Behavior |
|---|---|
| `on_sight` | If True (default), the prices of items already in the save are also recalculated when they are displayed on screen |
| `temporary` | If True, the amount without that adjustment is written just before saving and restored after saving. Use it for an adjustment that must not remain in the save, such as a multiplier only for a specific area |
| `refresh()` | Recalculates prices. A MOD calls it when the return value of its adjustment function has changed, for example when the town has changed |
| `breakdown(item, key)` | Returns the breakdown of the amount `{"base", "steps", "price", "haggled"}`. `steps` is `[{"owner", "label", "detail", "before", "after"}]` with only the adjustments that changed the amount. It does not rewrite the item's amount |
| `haggled(item)` | Returns the amount decided by haggling as `{key: amount}`. An empty dict if there is none |
| `item_gate()` | Returns the state of the common hook. `["targets"]` is the hooked targets |

### Constraints

- Do not hook price functions from a MOD. Some functions write the price before `orig` and others after it, so a value written by a MOD that hooks separately is overwritten ([§3.3.1](load-order.md#331-when-two-mods-write-the-same-value), VERIFICATION.md [§3.19](../../verification/3.19.md))
- Compare keys with `prices.BUY` / `prices.SELL`. In an English world an item's keys are `Buy Price` / `Sell Price`, but the loader converts them (`items.attr_key`. [§3.3.40](items.md))
- An adjustment function calculates the new amount only from the amount passed as an argument. The loader recalculates from the formula every time, so do not keep a multiplier applied before

### How a price is calculated

1. The return value of the formula is the base amount. When no formula is registered, and for items for which the formula returned None, the amount the game assigned is the base
2. Adjustments are applied in order of registration. A formula or adjustment that raises an exception is logged and ignored
3. Only keys the item already has are written, and only when the amount changed

An amount haggled in a shop is pinned, and neither the formula nor adjustments are applied (VERIFICATION.md [§3.121](../../verification/3.121.md)).
The loader manages pinned amounts, so no processing is needed in the MOD.

| Implementation | Reason |
|---|---|
| No new keys are added | Items that are not shop goods would get a sell price, and the save's format would change |
| An item whose holder changed through trading is recalculated on the spot | The game assigns an amount inside `buy_item` / `sell_item` and does not go through the other functions that write prices. Without recalculation, an item you sold could be bought back at the game's amount |
| The amount the game wrote inside `ShoppingNegotiateManager.execute` is pinned before the save | The game writes the haggled amount directly into the item and saves in the same processing. Recalculating before pinning would lose the haggled amount |
| A pin is effective only while the item's amount is the same as the pinned amount | As in the game without MODs, it stays effective until the holder changes |
| Pinned amounts are saved in `haggled` of `state\prices\<world×protagonist>.json`, and read in the `before` of `loads.WORLD` | So that they also apply to items created by a load |
| Pins for items their holder no longer has are discarded when the trading screen is opened (up to 200 entries) | So that entries for items lost when a shop's goods are replaced do not pile up |

The test of this section is `test_prices.py`.

<!-- ja-source: 0=da39a3ee5e 1=33177282c8 2:3.3.4=f77e2e09ee 3=0070be716f 4:5.9=92fda64809 5=7d9c528fab 6=8a784de6c4 -->
