# 3.3.54 Using and discarding items (`item_use`)

An API for using and discarding items in the protagonist's inventory without opening the game's inventory screen.
Used by MODs that show an inventory screen of their own.

## Usage

```python
from instantale_modloader import item_use

item_use.can_use(item)                        # whether the game's right-click menu has "Consume" for the item
item_use.use(app, item)                       # the protagonist uses it. True once it has started
item_use.use(app, item, member_id)            # use it on a companion (requires a GIVE registration)
item_use.effect(app, item, character)         # the expected result. None if it is unknown
item_use.discard(app, item)                   # discard it. True if it is gone from the inventory

# The providing side (the MOD that changes the effects of healing items)
item_use.declare(item_use.GIVE, give, owner=owner, write=write)            # fn(app, widget, member_id) -> True once it has started
item_use.declare(item_use.EFFECT, effect_after, owner=owner, write=write)  # fn(app, item, character) -> dict / None
```

The return value of `EFFECT` is `{"hp": (now, after, maximum), "stamina": (now, after, maximum)}`.
It contains only the entries the item changes, and when the value is already at the maximum and stays the same, the same value is given.

When no `EFFECT` is registered, `effect` returns only `hp`, calculated from the game's own processing (HP is restored by the number in `回復`; GAME.md [§2.13.2](../game/items.md#2132-item-pricing)).
It returns None for an item whose `回復` is not a number. An item rewritten by a MOD that changes the effects of healing items does not restore anything through the game's processing once that MOD is removed.

`item_use.source_of(kind)` returns the name of the MOD that registered a function of that kind (`""` if none).
Show a button for using an item on a companion only when `GIVE` is registered.

## Constraints

- Only items in the protagonist's inventory can be used. The game's processing covers only the protagonist's inventory. Hand a companion's item to the protagonist first with `items.hand_over` ([§3.3.40](items.md))
- `use` does not wait for the effect. The item leaves the inventory during the call, and the effect is applied by another thread within one or two seconds
- An item the game refused, for example because of low stamina, stays in the inventory
- Using an item in battle advances one action, the same as using it from the game's screen
- Call it from the main thread

## Design reasons

| Design | Reason |
|---|---|
| Builds a widget (`InventoryItem`) and a menu (`ItemPopupMenu`) that are not shown, and calls the game's `on_consume_item` / `on_discard_item` | Removing the item, saving, and advancing the battle are all on the menu's side. Calling `Item.consume` directly only shows the text and does not remove the item (VERIFICATION.md [§3.51](../../verification/3.51.md)) |
| Adds the widget to a parent (`FloatLayout`) | The game removes the widget of a used item from its parent. Without a parent it raises an exception |
| Passes the inventory dictionary itself to `InventoryGrid` | With a copy of the dictionary, the item is not removed from the original inventory |
| Unbinds `Window.mouse_pos` right after building | The widget starts watching the mouse when it is created. Without this, one remains each time an item is used |

The test is `test_item_use.py`.

<!-- ja-source: 0=da39a3ee5e 1:3.3.54=a4df9e443a 2=db52b7b7f3 3=ebf6279832 4=a692181649 -->
