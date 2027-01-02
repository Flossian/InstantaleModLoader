# 3.3.40 Items (`items`)

MODs do not hook the game's functions that generate items, or that update the description box, themselves.

| Purpose | API to use |
|---|---|
| Change newly generated items | `items.on_made` |
| Fix items already in the save before they are shown | `items.on_sight`. Items in the save may not pass through the generation functions |
| Post-processing that does not change items, changing a value only while `orig` runs, monitoring every call of `Item.__init__` | `items.on` |
| Read and write attack or buy price | `items.attr_get` / `items.attr_set`. The keys differ by the language of the world |

## Hooks on item generation and before display

```python
items.on_made(ctx, fn, owner=owner, sources=None, write=write)   # called for each item when it is generated
items.on_sight(ctx, fn, owner=owner, wheres=None, write=write)   # called for each item before it appears on screen
items.on(owner, ctx, (items.DETAIL,), before=fn, after=fn)       # called before and after the game's function (the same form as §3.3.21)
fn(call)    # call.item / call.source (on_made), call.where / call.holder (on_sight), call.entry …
items.off_made(owner) / items.off_sight(owner) / items.off(owner)
```

If `owner` is omitted, `ctx.mod_name` is used (available only inside `apply()`).
`sources` / `wheres` specify the values of `call.source` / `call.where` to be called for. `None` means all, and an undefined value raises `ValueError`.

| `call.source` | When | Item passed |
|---|---|---|
| `generated` / `generated/dict` / `generated/ready_made` | After the game's three generation functions | The items built during the function. When functions are nested, `fn` is called only once, when the outermost one ends. The value indicates the innermost function that built the item |
| `crafted` | Before a crafted item is placed | The item to place. If it also passed through a generation function, `fn` is called twice |
| `named` | After `Item.__init__` is called outside the generation functions | An item with the same name as one returned by a preceding `master_ai_item_generate` (the newest 20) |

| `call.where` | When | `call.holder` |
|---|---|---|
| `window/left` / `window/right` | Before the two-column screen ([§3.3.39](panels.md#3339-the-two-column-inventory-screen-twin_windows)) opens. All items on the left, then the right | The holder on each side |
| `window/center` | Before the inventory screen opens | The protagonist |
| `detail` | Before the description box is drawn | `None` |

In `on_made`, `call.obtainer` is the holder of the item (`None` for `crafted`), and `call.entry` is the original call (`gates.Call`).

- `generated/dict` is also used when items are rebuilt from dicts in the save format. To include only new items in a random roll, leave it out of `sources`
- You may change the attributes of an item. Do not change arguments or return values
- All items are passed to one registration before moving to the next. `on_made` goes oldest registration first, `crafted` and `on_sight` newest first
- If processing one item raises an exception, processing of the other items and registrations continues (a WARN is written with `write`)

### Kinds of `items.on`

`enter` / `leave` are also accepted ([§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)).

| Kind | Hooked function | `call.obj` | Attributes added to `call` (obtained before `orig`) |
|---|---|---|---|
| `FROM_ITEM_DATA` / `FROM_DICT` / `FROM_READY_MADE` | `InstantaleApp.generate_item_from_item_data` / `generate_item_from_dict` / `generate_item_from_ready_made_data` | app | `source`, `obtainer`. In `after`, `made` (`[(item, origin)]`. Empty for an inner call when calls are nested) |
| `BUILD` | `Item.__init__` | The item being built | `item`, `obtainer`. In `after`, `named` (`True` for an item that meets the condition of `named` in `call.source`) |
| `PLACE_CRAFTED` | `InstanTaleHUD.place_crafted_item` | The HUD | `item`, `raw_item` (the argument as passed) |
| `MASTER_ITEM` | `master_ai_item_generate` | `None` | In `after`, `name` / `item_type` (of the returned item) |
| `CENTER` | `InstantaleApp.toggle_center_inventory_window` | app | `holder` (the protagonist) |
| `DETAIL` | `ItemDetailBox.update_content` | The description box | `item`, `raw_item` (the argument as passed) |

`call.app` is the running app.
For `BUILD` and `MASTER_ITEM` it is `None`.
If the argument is a screen widget, `item` is the item held by that widget.

To skip or call again the processing that generates a single item (`generate_item_in_shopping`), or to recalculate the size of the description box widget, the MOD hooks the function itself.

The test is `test_window_c7.py`.

## Identifying items, and their images

| Name | Contents |
|---|---|
| `items.unwrap(item)` | For a screen widget (`InventoryItem`), returns the item it holds. Otherwise returns the argument unchanged |
| `items.RARITIES` | The six rarity levels, lowest first. `common` / `rare` / `magical` / `epic` / `legendary` / `mythic` (GAME.md [§2.13.2](../game/items.md#2132-item-pricing)) |
| `items.rarity_rank(value)` | The number of the rarity. `common` is 0 and `mythic` is 5. `value` is a string or something with `rarity` (an item, a widget, a dict from the save). The match is exact, and an undefined value gives 0 |
| `items.ITEM_TYPES` | The table of `item_type` → `item_sub_type` values that can be passed to `generate_item_from_item_data`. When an LLM generates items, have it choose from this table. Passing `item_detail` raises an exception (VERIFICATION.md [§3.76](../../verification/3.76.md)) |
| `items.shown_image(src)` | Returns the path of the image to show for the `image_src` of an item. Call it before drawing an item's image on a MOD's own screen. If no MOD returns a path, the argument is returned unchanged |
| `items.declare_shown_image(owner, fn)` | Called by the side that changes the shown image. `fn(src)` returns a path or `None`. One per registering MOD (`owner`); the functions are called in registration order, and each return value is passed to the next |

`image_src` is the path of the game's original image stored in the save, so the path of a redrawn image (`128_`) can be obtained only by calling `shown_image`.

Functions that read and write belongings, such as `to_dict` / `to_records` / `make_loose`, are in the same module.

## Keys of item attributes (`attr_names` / `attr_key` / `attr_get` / `attr_set` / `attr_spelling` / `attr_is`)

The game writes the keys of an item's `attributes` in the language of the world.
In an English world they are `Attack` / `Defense` / `Buy Price` / `Sell Price` / `Heal` / `Fatigue` / `Skill`, and there are no Japanese keys.
When a MOD passes the Japanese key (the source text), the functions below convert it to the spelling the item has and read or write with that spelling.
Do not access the dict directly, as in `attributes["攻撃力"]` (attack).

```python
items.attr_names("買価")                    # ("買価", "Buy Price", "buy price", "Buy price") (on an English screen)
key = items.attr_key(attributes, "買価")      # the spelling the item has. None if none
value = items.attr_get(attributes, "攻撃力", 0)
written = items.attr_set(attributes, "攻撃力", 12)   # the spelling that was written
spelling = items.attr_spelling(attributes, "回復")  # the spelling attr_set writes (does not write to the dict)
items.attr_is("Heal", "回復")                        # whether that key is a spelling of the source key
```

| Function | Return value | When it is not a dict or the key is absent |
|---|---|---|
| `items.attr_names(name)` | A tuple of spellings `(source text, the game's translation, spellings in items.ATTR_SPELLINGS…)` | `(name,)` if it is not a string |
| `items.attr_key(attributes, name)` | The spelling in the dict | `None` |
| `items.attr_get(attributes, name, default=None)` | The value | `default` |
| `items.attr_set(attributes, name, value)` | The spelling that was written | `None`, without writing, if it is not a dict. If the key is absent, it is added |
| `items.attr_spelling(attributes, name)` | The spelling `attr_set` uses. A MOD that rebuilds the order of the keys before writing uses it to obtain the spelling first | `None` if it is not a dict |
| `items.attr_is(key, name)` | `True` if `key` is a spelling of the source key `name` | `False` for an unhashable value |

- The search order is the source text, then the sequence of `attr_names`, then a match that ignores case and surrounding whitespace. Spellings written by MODs, such as `Buy price`, are also found
- `attr_set` writes the value without changing the spelling of an existing key. If the spelling were changed, other MODs and the game could no longer read the attribute
- When a key is added, it follows the language of the other keys in the dict. If that cannot be determined, the game's translation is used (`i18n.game(name)`. [§5.17](i18n.md)). The game does not read a Japanese key added to an English item
- A key whose translation is spelled the same as the source text (such as `回復` in Traditional Chinese) is not used to determine the language
- The translation is obtained in the current language at every call. `i18n.override` is not reflected
- `items.ATTR_SPELLINGS` is the table of spellings accepted besides the game's translation. It holds the English spellings, the `recovery` / `fatigue burden` of the bundled English ready-made items, and the keys `134_` writes. This table makes attributes readable when the screen and item languages differ, and also when running outside the game
- The values of `prices.BUY` / `prices.SELL` / `prices.ITEM_PRICE_KEYS` and `equipment.GAME_KEYS` are source keys. Pass them to the functions above when reading an item ([§5.9](prices.md#59-item-prices-prices), [§3.3.6](equipment.md))

The test is `test_item_attr_keys.py`.

## Handing items between characters (`hand_over`)

```python
key = items.hand_over(app, item, giver, taker, write=write)   # the key at the receiver. None if it cannot be handed over
key = items.key_in(owner, item)                               # the item's key in the inventory. None if it is not there
```

Changes the inventory dictionaries, `Item.id` and `Item.obtainer` together.
The key is carried over, and a new one is taken only when the receiver has a different item under the same key.

- It does not check for free places in the inventory. The caller decides `grid_pos`
- Unequip equipped items first with `equipment.remove` ([§3.3.6](equipment.md))
- The caller saves the game (`ui.saver`)

The test is `test_item_use.py`.

## Design reasons

| Design | Reason |
|---|---|
| The wrappers are installed outermost, after all MODs are applied | The price hook (`prices`. [§5.9](prices.md#59-item-prices-prices)) is also installed on the same functions. Whether a MOD writes its values inside or outside the price hook depends on the application order, and this keeps that relation unchanged |
| All eight functions are hooked, and only when some kind has a registration | `Item.__init__` is called once per item on a load. Generated items are detected by the hooks on both the generation functions and `Item.__init__` |
| The hook for the two-column screen is registered with `twin_windows.OPEN` under the name `<owner>:sight` | So that the same function is not hooked twice |
| `shown_image` registrations of MODs turned OFF are removed by the cleanup of `durations.forget` | |

<!-- ja-source: 0=da39a3ee5e 1:3.3.40=94970e7c2a 2=cd3ed49b92 3=16566b0437 4=1c62b91d0f 5=bd31a97fda 6=51990b6a3d 7=7d29525cd6 -->
