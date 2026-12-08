# `333_equipment_slots`: Add equipment slots to the inventory

In the game without MODs, equipment is just one weapon and one piece of armor, and the inventory window has no equipment area.
Helmets, body armor, and shields compete for the single "armor" slot, and the only way to tell what you are wearing is the outline that marks equipped items.

With this MOD installed, when you open the inventory window, an equipment area appears on the left of the window.

```text
        [ Head ]
[L.Hand][ Body ][R.Hand]
[      ][      ][      ]
[ Arms ][ Legs ][ Acc. ]
[ Free ][ Free ][ Acc. ]
```

The slots are built on the same cells as the inventory. Head, Arms, Legs, Accessory, and Free are 2×2, and Left hand, Right hand, and Body are 2×4
(a weapon is at most 1×4). The grid is 6 columns × 10 rows, and cells outside the slots are not shown, so empty cells are not visible.
The whole thing is surrounded by the same white outer frame as the inventory window. A weapon 4 cells tall also fits at its original size.
If you place a 1×1 item in a 2×2 slot, it is enlarged to fill the slot (2×2) (the setting `SCALE_TO_FIT`; the default is ON).
The scale is an integer that keeps the aspect ratio (1×1 → 2×, and a 1×4 sword stays at 1×), and an enlarged item is moved to the upper left of the slot,
and returning it to the inventory restores its original size.

If `402_party_inventory_transfer` is installed, the same equipment area is also attached to the companions who travel with you (see "Companion equipment areas" below).

## Slots and the items they accept

| Slot | Items accepted (`item_detail`) |
|---|---|
| Right hand, Left hand | Weapons (any type) and shields (`shield`) |
| Head | `headgear` |
| Body | `body_armor` / `clothing` |
| Arms | `gauntlets` |
| Legs | `legwear` / `leg_armor` |
| Accessory ×2 | `accessory` (armor of an unknown type also goes here) |
| Free ×2 | Any armor other than the items that go in the hands (weapons, shields). You can wear up to a second item of the same slot, such as trousers and shoes, or a helmet and a hood. They are not counted in the ability scores (see "How the numbers are handled" below) |

## Equipping and unequipping

- **Drag**: Drop from the inventory onto a slot. You can drop it when "it fits in that slot and the type matches", and
  otherwise it returns to the inventory. Dropping onto another slot inside the equipment area follows the same rule (if it does not pass, it returns to the original slot).
  To unequip, drag it back to the inventory
- **Replace**: If you drop an item of the same type onto a slot that already holds an item, the item that was there goes to a free cell in the inventory, and the dropped item goes in.
  If the inventory has no free space, it does not replace, and the dropped item returns to the inventory
- **Right-click**: Pressing `Equip` (`装備`) on an item in the inventory puts it in a free slot (for hands and accessories, the right one, the first, comes first. If the dedicated slots are full, it goes to a Free slot).
  If they are full, it swaps with the item in the right hand (the first accessory), and the item that comes out goes to a free cell in the inventory.
  Pressing `Unequip` (`外す`) on an item in the equipment area returns it to a free cell in the inventory

Items in the equipment area do not appear in the inventory window (they are in a separate area). They also do not appear in the trade, crafting, and upgrade windows, so you never sell something while it is equipped.

## How the numbers are handled (not combined by default)

The game reads two pieces of equipment, `weapon` and `wearable`, and damage, defense, and the
Atk/Def at the top of the screen look at these two (GAME.md §2.13.3 / §2.29).
The game is given one item of each, so from inside the equipment area this MOD passes

- the weapon with the highest attack among the weapons in the hands, as `weapon`
- the armor with the highest defense among the armor in all slots except the Free slots (shields included), as `wearable`

to the game. By default they are not combined.
Items in the Free slots are only worn; they are not among the items passed to the game and are not part of any combination.
If you wear a helmet 439 and an accessory 500, Def is +500, and the helmet's part does not add.
When you take it off, it falls back to the highest value among the rest (if you take off the right-hand sword 580, it becomes the left-hand sword 480).

### Combining (`COMBINE_SLOTS`)

If you turn it ON in the settings, the highest item stays as it is, and the value obtained by compressing and adding the rest is used for combat and the Atk/Def at the top of the screen.

    Attack  = highest weapon + weapon in the other hand × attack rate (default 50%)
    Defense = highest armor + total of armor in the remaining slots × defense rate (default 10%)

- With one item, the value is the same as now. Whether combining is ON or OFF, the numbers of a protagonist with one item do not change
- An empty slot just adds 0 and is not a penalty. A protagonist who wears no helmet simply lacks the helmet's share
- Damage output goes inside a square root in the game's formula (2×√(ability × weapon)), so even with the same sword in both hands it is at most about 1.2 times.
  Defense goes into the division of `319_battle_tactics` (raw × raw ÷ (raw + defense)). If the defense equals the raw value, half gets through
- The save is not changed. The game's `equipments` still holds the single highest item, and the combination is made
  only for combat numbers and display. If you remove the MOD, it returns to the highest value only

The check against early, middle, and late game bands is in VERIFICATION.md §3.70.

## Companion equipment areas

When you open the transfer window of `402_party_inventory_transfer`, that companion's equipment area appears to the right of the companion's grid
(the same 10 slots as the protagonist's). Put a handed-over item into a slot by dragging, or by `Equip` on right-click.
Items in the equipment area are not in the companion's inventory dictionary (treated the same as the protagonist. In the save they are merged into `npcs[<id>].inventory`).
The companion's `equipments` is decided again from the equipment area and written by id (the game's Manager is fixed to the protagonist, so it is not passed through).

- An item from before the handover (the protagonist's item) does not go into the companion's equipment area. If you drop it directly, it is not equipped but is handed to the companion's inventory.
  If you drop it again, it is equipped
- An item dragged directly from the equipment area to the protagonist's grid goes to the protagonist and does not return to the companion's inventory
- Only this MOD writes the companion's `equipments`. The `Equip` / `Unequip` of 402_ comes here through the loader's integration API (`equipment.toggle`).
  During a handover drag, 402_ asks the integration API (`equipment.equipped`) and steps aside.
  If this MOD is not installed, 402_ does not show `Equip` / `Unequip` (only the handover)
- The starting equipment of 407_ goes into the companion's equipment area without opening the window, through the integration API (`equipment.equip`).
  As when opening the window, it writes the position into the record, so it does not come off even after loading. An item with no free slot stays in the inventory
- It is not shown in the shop's trade window (a different scene)
- The record is per playthrough × person (`npc:<id>`). It is inside the same `state\equipment_slots\<世界>×<主人公>.json` as the protagonist's
- A record made by an earlier version, named only by the world name (`<世界名>.json`), is moved over after telling the protagonist's part apart by name.
  The companions' part is not moved when that record has another protagonist's part, or when
  that world has a record of another protagonist's playthrough, because the owning protagonist is unknown (TECH.md §5.4)

## How it affects combat

Through the loader's integration APIs `combat` (numbers. TECH.md §3.3.5) and `equipment` (the equipment area. §3.3.6), it answers other MODs about equipment.

- **Combat numbers**: If `319_battle_tactics` is installed, the companions' weapons and armor also count in the numbers (the equipment value multiplied by a rate
  is added to the companion's strike and defense. The rate is 319_'s setting). For the protagonist, the route through which the game passes the equipment value stays as it is
- **Text for the referee**: If `401_battle_character_context` (version 8) is installed, the items that companions and the protagonist are wearing are shown to the combat referee
  slot by slot (`right_hand` / `head` / `accessory1`, and so on). What the game passes is only the protagonist's
  one weapon and one armor, and the remaining slots are invisible to the referee

The reason the official game does not let NPCs refer to weapons is "writing everyone's equipment into the referee's context breaks small models", and
it is not a reason on the numbers side. The text for the referee is kept down by 401_ with a character budget.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `SCALE_TO_FIT` | On | Draw a small item enlarged to fill the slot. If OFF, it stays at its original size |
| `COMBINE_SLOTS` | Off | Combine the items in the equipment area and apply them to combat and the Atk/Def (see "Combining" above). If OFF, only the single highest item |
| `COMBINE_ATTACK_PERCENT` | 50 | The rate (%) multiplied by the attack of the weapon in the other hand |
| `COMBINE_DEFENSE_PERCENT` | 10 | The rate (%) multiplied by the defense of slots other than the highest |

## How it works

- The equipment area is a second copy of the game's `InventoryGrid` (6 columns × 10 rows).
  The game's drag handover (`get_all_inventories` → `try_place_item` → `change_inventory`) works on it as is.
  The slots are rectangles on top of it, and `is_valid_placement` is hooked to decide whether an item can be dropped
- Items in the equipment area are removed from the inventory dictionary and held only in the equipment area's dictionary (placed in `sys`; it does not disappear even if you inject again).
  The game rearranges items from the inventory dictionary every time it opens a window, so by removing them, they do not appear in the inventory, nor in the trade,
  crafting, and upgrade windows. The widgets for the equipment area's items are created by the MOD 0.1 seconds after the window is built (`build_items`).
  For the save, just before writing, the items in the equipment area are added by `to_dict()` to the JSON (the `player_data.inventory` passed to `write_obfuscated_json_file`).
  The live inventory dictionary is not touched.
  Right after loading, the items are in the dictionary, so they are removed again before the window is built
- When you `Discard` (`捨てる`) an item in the equipment area by right-click, it is first returned to the inventory and then the game is made to discard it
  (the game removes it from the inventory dictionary, so it crashes without that). If there is no free space, it is not discarded
- Replacement is done inside the game's pre-check. Before a drop, the game checks with `is_valid_placement` whether the item can be placed, and
  if it does not pass, it returns the item without calling `try_place_item`. In that check, if "an item of the same type is in the slot",
  the item that was there is moved out to a free cell in the inventory and then the check is redone
- Which item is at which position is in the MOD's record (`state\equipment_slots\<世界>×<主人公>.json`.
  `{owner key: {item key: [x, y]}}`. The protagonist is by name and companions by `npc:<id>`. y is from the top).
  The record has the same lifetime as the save, so if you recreate the protagonist in the same world, the equipment area starts empty (TECH.md §5.4).
  Positions remaining in `<世界>.json` up to version 17 move to the protagonist who first opens the window in that world
- The dictionary that holds the actual items is one per process, so it is emptied at every load and new start (a hook on `World.__init__`).
  It is emptied even when loading the same world with the same protagonist. An item equipped after a save is not in the loaded save's inventory, and
  if it were kept, it would be picked up again from the record's position and the item would multiply
- Writes to the game are the direct write of `equipments` (the game's popup does the same), and, to update the HUD,
  `ItemEquipManager.equip_item` / `ItemUnequipManager.unequip_item`. When the game's Manager has run by a route other than the MOD
  (the game's unequip unconditionally removes the item type's slot), it is rebuilt from the equipment area on the next frame and at every move in combat
- Each time the inventory window is opened, the record is checked against the inventory.
  Items not in the inventory (sold, handed over, discarded), items whose slot and type do not match, and a second item in the same slot
  (an old record from after the slot arrangement was changed) are dropped, and
  items the game has equipped but are not in the record (a save from before the MOD was installed) are picked up into a free slot (hands start with the right hand)
- The equipment area is drawn below the game's window (inserted right after the window in the order of the `FloatLayout` children).
  The item widgets stay in the window's `FloatLayout`, so they are visible above the equipment area both while dragging and while equipped
- Cells are the same size as the inventory (the game places items in a fixed unit, so they cannot be shrunk). When it does not fit the screen height
  (such as 1920x1080), the margins are tightened and it is moved so as not to cross the top and right edges of the screen
- When the window is opened, the game's `equip_item` is passed through once even if the equipment has not changed, to update the Atk/Def display
  (the game updates only when equipment changes, so the previous value remains after trading, for example)
- Right-click `Equip` and `Unequip` hook the methods of `ItemPopupMenu`, and the MOD moves the item without going through the game's route

## Capacity

The equipment area is separate from the inventory, so what you can carry is the inventory's 24 cells plus the equipment area.
Equipped items are not in the inventory dictionary, so the game counts only the 24 inventory cells, and even if the equipment area is full,
you can pick up items until the inventory is full. Unequipping, pushing out by replacement, and discarding need free space in the inventory, and do nothing if there is none.

In the save, all items of the inventory and the equipment area are written into `inventory`. Right after loading, all are in the dictionary, but
whenever the inventory, trade, crafting, or upgrade window is built, the items in the equipment area are removed before the game arranges them, so
they never overflow into the 24 cells.

## Known quirks

- While the window is open, the choices on the right (such as `Talk` (`会話する`)) are hidden and cannot be pressed. They return when you close it
- Items in the equipment area do not appear in the upgrade (blacksmith) window. Unequip them once before upgrading
- Equipped items are not in the inventory dictionary, so they also do not appear in the belongings shown to the conversation GM
- When the inventory has no free space, an item from a refused drop cannot be returned on the spot. It is returned to the inventory the next time the window is opened

## When removing

The game's save has the same form as without the MOD (items in the equipment area merge into the inventory only at the moment of saving).
However, the `grid_pos` of an item in the equipment area is written in equipment-area coordinates (6 columns × 10 rows), so if you remove the MOD and open the game,
it may be placed overlapping other items in the inventory. If you empty the equipment area and save before removing the MOD,
they are saved at inventory positions. If you delete `state\equipment_slots\`, no record remains.
Equipped items are not in the inventory dictionary.
Empty the equipment area before removing the MOD as well (`Remove MODs` (`MOD を外す`) in the GUI, or `--unload`).
If you remove it while equipped, the equipped items vanish from the inventory at the next save after removal.
If you inject again in the same process, the remaining items are picked up again when the window is opened.

## Troubleshooting

| Symptom | Where to look |
|---|---|
| The equipment area does not appear | There is no `panel built` in `out\equipment_slots.log`. Either `WARN InventoryGrid class not found` or `panel failed` (an exception), or the inventory grid could not be found |
| The equipment area stays empty | N in `built N of M items` is smaller than M. At 0.1 seconds (`SETTLE_DELAY`) the game has not finished arranging |
| It returns to the inventory even when dropped | The `drop ... -> ` line shows the reason (`outside a region` / `wrong region` / `occupied` / `not equipment` / `not this owner's item`) |
| It does not drop into the equipment area at all (the frame does not react) | If there is neither a `drop` line nor a `try_place_item` line, the game is not treating the equipment area as a grid |
| Atk/Def did not change even though you equipped it | It is not the highest within the same slot (when combining is OFF). Items in the Free slots are not counted. The `weapon -> ` / `wearable -> ` lines are the selection at that moment |
| Nothing happens with right-click `Equip` | The `popup equip ...` line. If `ignored`, the item is not equipment or the window is closed |
| The companion's equipment area does not appear | The `npc:<id>: panel built` line. It appears only in the transfer window (402_). It is not shown in the shop window |
| Behavior is odd after reinstalling the MOD | Hooks of an old generation may remain (VERIFICATION.md §3.70). Empty the equipment area, then `python tools\injector.py --unload`, and inject again |

<!-- ja-source: 0=da39a3ee5e 1=b359d9f04a 2=d439fc4af4 3=62bcd73718 4=50d4bd18d2 5=1d7eddf0b8 6=a10ecc91b4 7=b3fd4189ae 8=e303c06f40 9=a7d3ec5cc1 10=daa0618eb0 11=2351efcce1 12=083f47f1e2 13=bda2e992d1 -->
