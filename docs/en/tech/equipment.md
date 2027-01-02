# 3.3.6 Equipment slots (`equipment`)

An integration API with four functions: equipping and unequipping a companion's items, getting the equipped items, changing equipment by slot and calculating the expected result, and lending a different item only for the duration of a particular battle or event.
The MOD that implements the equipment slots registers functions, and MODs that handle companion equipment call them.
Equipment attack and defense are obtained from `combat` ([§3.3.5](combat.md#335-equipment-values-and-enemy-multipliers-combat)).

## Usage

```python
from instantale_modloader import equipment

# The providing side (the MOD that implements the equipment slots)
equipment.declare(equipment.TOGGLE, npc_toggle, owner=owner, write=write)
equipment.declare(equipment.EQUIP, npc_equip, owner=owner, write=write)
equipment.declare(equipment.EQUIPPED, npc_equipped, owner=owner, write=write)
equipment.declare(equipment.GEAR, worn_of, owner=owner, write=write)

# The using side
result = equipment.equip(app, npc, item)
items = equipment.worn(app, holder)
```

The functions called by the using side return `None` when there is no equipment-slot MOD, and when the registered function raised an exception.
Without an equipment-slot MOD, only the four [operations by slot](#operations-by-slot-slots--preview--place--remove) return values for the protagonist.
`gear` also returns `None` when the return value of the registered function is malformed.

| Kind | Function called by the using side | Behavior and return value |
|---|---|---|
| `TOGGLE` | `toggle(app, npc, item)` | Switches between equipping and unequipping on the open hand-over screen. `"equipped"` / `"unequipped"` / the reason for refusal |
| `EQUIP` | `equip(app, npc, item)` | Equips the item without opening the screen. `"equipped"` / the reason for refusal |
| `EQUIPPED` | `equipped(app, npc, item)` | Returns a bool: whether the item is in the equipment slots |
| `GEAR` | `gear(app, holder)` | `[(slot, item), ...]`. Also returns a value for the protagonist |

`equipment.source_of(kind)` returns the name of the MOD that registered a function of that kind (`""` if none).
Show an equip/unequip button only when `TOGGLE` is registered.

## Getting the equipped items (`worn`)

The items are returned in the same form with or without an equipment-slot MOD.

```python
items = equipment.worn(app, holder)               # [(slot, item), ...]. [] if there is nothing
items = equipment.worn(app, holder, free=False)   # leaves out free slots (slots whose name starts with equipment.FREE_PREFIX)
bare = [item for _region, item in equipment.worn(app, holder)]    # when only the items are needed
```

- If `gear` returns a value, its slots and order (priority) are used. If it is `[]`, the result is `[]`
- If `gear` is `None`, weapon / wearable of the game's `equipments` are read. The slot is `""`. The game's two entries are kinds of equipment, not slots
- Right after a load `equipments` holds id strings, so the corresponding items are looked up in the inventory. Those that are not found are not included in the result
- The same item is returned only once, at the slot where it first appeared

To apply processing only when there is an equipment-slot MOD, use `gear` directly.

To leave equipped items out of an inventory list, use `equipment.worn_ids(holder)`.
It returns the set of `id()` of the items in the game's `equipments`.
It does not ask the equipment-slot MOD, and it includes items under keys other than weapon / wearable.

## Operations by slot (`slots` / `preview` / `place` / `remove`)

Used by MODs that show and change the equipment slots on a screen of their own, without opening the game's inventory screen.
They work with both the protagonist and companions.

| Kind | Function called by the using side | Behavior and return value |
|---|---|---|
| `SLOTS` | `slots(app, holder)` | `[(slot, display name, item / None), ...]` for every slot |
| `PREVIEW` | `preview(app, holder, item, region)` | Attack and defense after equipping. `{"attack": (now, after), "defense": (now, after)}`. `None` for a slot the item does not fit |
| `PLACE` | `place(app, holder, item, region)` | Equips the item in the given slot. `"equipped"` / the reason for refusal |
| `REMOVE` | `remove(app, holder, item, room=True)` | Returns the item to a free place in the inventory. `"unequipped"` / the reason for refusal |

- Calling `slots` takes the equipped items out of the inventory dictionary. Only the items that are not equipped remain in `items.inventory_of`
- `preview` changes nothing. `item` may also be another character's item. With `item` as `None` it returns the values after emptying the slot, and with `region` also `None` only the current values
- With `place`, the item that was in the slot moves to the slot the new item came from if it fits there (swapping hands), and otherwise returns to a free place in the inventory
- With `room` set to `False`, `remove` unequips even when the inventory has no free place. Use it when the item is handed to another character right after, and the caller decides `grid_pos`
- The reasons for refusal are in `REFUSALS` (`NO_ROOM` / `WRONG_REGION` / `NOT_HELD` / `ON_LOAN` / `NOT_READY`). Nothing is changed on a refusal
- The caller saves the game. After changing a companion's equipment, save with `ui.saver`

Without an equipment-slot MOD, the loader works with the game's two entries (`weapon` and `wearable` in `GAME_REGIONS`).

| Function | Protagonist | Companion |
|---|---|---|
| `slots` | Two slots, weapon and armor | `[]` |
| `preview` / `place` / `remove` | Values in the same form as with an equipment-slot MOD | `None` |

- Companions have no slots because the game does not save their `equipments`
- As in the game, equipped items remain in the inventory dictionary and keep their grid cells. Calling `slots` does not take them out, and `remove` needs no free place
- Before handing an equipped item to another character, call `remove`
- In this case, also save with `ui.saver` after changing the protagonist's equipment
- When there is an equipment-slot MOD but its function cannot return a value, the result stays `None`. It does not switch to the two entries

## Constraints

- A MOD that equips companions calls `equip`. The game does not save companions' `equipments` (GAME.md [§2.13.3](../game/items.md#2133-equipment-and-equipment-slots)), so what remains after a load is only the saved data of the equipment-slot MOD
- Only the equipment-slot MOD writes a companion's `equipments`. While `equipped` returns something other than `None`, other MODs neither rewrite it nor clean it up. If several MODs write to it, the same item remains on both the protagonist and the companion (VERIFICATION.md [§3.70](../../verification/3.70.md))
- The equipment-slot MOD implements `equip` with the same processing as when the screen is opened, and builds the protagonist's equipment slots first. If only the companion's slots are built, the protagonist's equipment is unequipped

## Lending items

Makes a character fight with a different item only for the duration of a particular battle or event, without changing the inventory or the equipment slots.
Only weapon / wearable of `equipments`, which the game reads, are replaced.

```python
# The lending side
equipment.install(ctx)                                   # call inside apply(). Hooks saving and loading
item = items.make_loose(app, player, item_dict, "jailbreak_weapon")   # generates an item without putting it into the inventory
equipment.lend(app, player, {"weapon": item, ...}, owner=owner)
equipment.end_loan(app, player)                          # restore the original equipment when the battle or event ends

# The reading side
equipment.loan(app, holder)      # {"weapon": item, ...} / None
equipment.lender(app, holder)    # the name of the MOD that lent / None
```

- Do not lend an item that is in the inventory. Pass an item generated with `items.make_loose`
- A load discards the loan. When a load resumes in the middle of the battle or event with the loan, the lending side calls `lend` again
- The equipment-slot MOD does not rebuild the game's `equipments` during a loan. If it did, the original equipment would come back from the next action

| Design | Reason |
|---|---|
| `equipments` is replaced, and the Atk/Def at the top of the screen are redrawn with `ItemEquipManager.equip_item` | Damage, defense, and the text passed to the referee (the LLM call that judges battles) are all based on `equipments`, so the numbers and the text agree |
| During a loan, `gear` and `combat` return the values of the lent items | So that the text passed to the referee and the combat numbers do not refer to the items in the equipment slots |
| The id of the original equipment is written to the save (a hook on `write_obfuscated_json_file`) | The lent item is not in the inventory and cannot be obtained at load. Even if the game crashes during a loan, loading restores the original equipment |
| `end_loan` restores only the kinds that still refer to the lent item. Even if items are lent repeatedly, the equipment before the first loan is restored | A change of equipment made during the loan is not undone, and no lent item remains |
| When the lending MOD is disabled, `forget` restores the original equipment | The character does not keep fighting with a disabled MOD's items |

The tests are `test_equipment.py` (registration and lending) and `test_equipment_slots.py` (the implementation in the equipment-slot MOD).

<!-- ja-source: 0=da39a3ee5e 1:3.3.6=599b7192d1 2=273d3910a8 3=5173be3e59 4=a6e7a8d2c6 5=6bbb7ff992 6=cb399f8066 -->
