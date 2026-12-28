# Belongings and items

Shop lineups are in [§2.13.1](shops.md).

## 2.13 Inventory grid

The inventory and the trade screen both use `scripts.hud.new_hud:InventoryGrid`.

```text
InventoryGrid   cols=4  rows=6  len(slots)=24  size=[259, 389]  spacing=[1, 1]
                situation=None (inventory) / 'shop' (trade)
item            width_slots / height_slots / size=[64,64] (1 cell) / [129,129] (2x2)
                current_slots=[17, 21, 18, 22]   ← array of the indices of the occupied cells
```

Create one with `InventoryGrid(cols, rows, item_dict, obtainer, place_item_callback=None, situation=None)`.
It is a `GridLayout` whose only children are the cells (`InventorySlot`). The item widgets (`InventoryItem`) are added to the grid's parent (the window's `FloatLayout`).

- Making an item widget a child of the grid raises `GridLayoutException`
- Passing `item_dict` alone does not place the item widgets. The HUD's `toggle_…` places them
- Item widgets have no `grid_x` / `grid_y` / `slot_size`. The position is held as the indices in `current_slots` and pixel coordinates
- A cell is 64px and the gap is 1px. An item's position is calculated with fixed values, "grid x + column × 65", and does not follow changes to the cell or grid size
- `InventoryItem.get_all_inventories()` returns every `InventoryGrid` inside the HUD's `FloatLayout`, including the ones a MOD added

### Functions that place items

| Function | Behavior |
| --- | --- |
| `is_valid_placement(grid_x, grid_y, w, h)` | Returns whether it can be placed. `grid_y` counts from the bottom |
| `find_placement_position(w, h)` | Looks for free space |
| `place_new_item(item)` | Places it in free space |
| `place_existing_item(widget)` | Places it at `widget.item_instance.grid_pos` (`[x, y from the bottom]`). It does not check whether the item can be placed there, and does not use the widget's coordinates |
| `occupy_slots` | Marks the cells as occupied. `IndexError` when the position is out of range |
| `item.clear_current_slots()` | Frees the occupied cells |

- The index into `current_slots` is `grid_y * cols + grid_x`
- A saved position may not fit, because grid dimensions differ per screen. If the item would extend outside the grid, place it with `find_placement_position` → `place_new_item`
- In the frame that creates the grid, the cell coordinates are not set yet. Place items in the next frame or later

### Order of a drop

`InventoryItem.on_touch_up` proceeds in this order.

1. Calls `is_valid_placement` on the target. If the item cannot be placed, it returns to its original position without calling `try_place_item`
2. Calls `target.try_place_item(self, pos)`
3. Calls `self.change_inventory(target)` regardless of the result of step 2. It removes the key from the source `item_dict` and adds it to the target (`KeyError` if the key is not in the source)

`ItemUnequipManager.unequip_item` and `ItemEquipManager.equip_item` are called during this processing.
After a drop refused in step 2, unneeded keys such as `healing_item` can remain in `equipments`.

### Where exceptions occur easily

- `toggle_twin_inventory_visibility` runs inside a Kivy `Clock` callback. An exception raised here crashes the game process
- The game sometimes calls `save_game` while iterating over the inventory dictionary (partway through building the loot window). Adding or removing items of the inventory dictionary inside a save hook raises `RuntimeError`

### Rarity colors

`InventoryItem.define_image_color(self, rarity)` returns the background color of the item picture, and `ItemDetailBox.define_text_color(self, rarity)` returns the name color in the detail box.
Neither uses `self`, so you can call them with `None` as `self`.
An undefined rarity raises `KeyError`.

| Rarity | Picture background | Name color |
| --- | --- | --- |
| common | (0.25, 0.25, 0.25) | (1, 1, 1, 1) |
| rare | (0.08, 0.24, 0.08) | (0.2, 0.6, 0.2, 1) |
| magical | (0.08, 0.16, 0.32) | (0.3, 0.4, 1, 1) |
| epic | (0.2, 0.08, 0.28) | (0.6, 0.3, 0.9, 1) |
| legendary | (0.32, 0.2, 0.08) | (0.8, 0.5, 0.2, 1) |
| mythic | (0.24, 0.04, 0.04) | (0.6, 0.1, 0.1, 1) |

The item panel does not fill the whole background. It draws bands of this color stacked from the bottom edge (10px × 6, more opaque toward the bottom) and a 2px frame in the same color.
Equipped items get a gold frame (0.7, 0.5, 0, opacity 0.6) on top, in `canvas.after`.
From a MOD, use the loader's functions.

| Loader function | Behavior |
| --- | --- |
| `ui.rarity_fill(rarity)` / `ui.rarity_text_color(rarity)` | Call the two functions above and return the color. If they cannot be called, return the values in the table above |
| `ui.paint_rarity(widget, rarity, mark=color)` | Draws the same bands and frame as the item panel. The band height shrinks in proportion to the widget's width. `mark` is the color of the overlaid frame |

### 2.13.2 Item pricing

- An item's strength and price are both decided by `value` (its value tier). Rarity does not affect the price
- `value` is the same value as the difficulty of the quest where the item appeared
- The price (gold) and ability values are stored in `attributes`, and the screens show the values in `attributes`

```text
scripts.items:Item.__init__(self, name, item_type, attributes, description,
                            value, size, image_src, rarity, skill, obtainer,
                            id, grid_pos=None, upgrade_level=0)
```

| Field | Value |
| --- | --- |
| `item_type` | 6 kinds: `weapon` / `wearable` / `healing_item` / `consumable` / `utility` / `material` |
| `attributes['item_detail']` | The finer class. 32 kinds, such as `small_weapon`, `body_armor` and `magical_material` |
| `rarity` | 6 levels: `common` / `rare` / `magical` / `epic` / `legendary` / `mythic` |
| `value` | The value tier. The schema passed to the LLM says "the minimum is 1 and the maximum is 70", but items above 70 are also generated |

The `sub_type` in the LLM's response and the item's `item_detail` are sometimes spelled differently (`small` of `weapon` → `small_weapon`, `herb` → `plant`).
For dictionary keys, use the `item_detail` value stored on the item.

| `item_type` | `item_detail` |
| --- | --- |
| `weapon` | `small_weapon` / `medium_weapon` / `long_weapon` / `large_weapon` / `throwable` |
| `wearable` | `shield` / `clothing` / `body_armor` / `accessory` / `legwear` / `leg_armor` / `gauntlets` / `headgear` |
| `healing_item` | `food` / `drink` / `plant` / `medicine` / `potion` |
| `consumable` | The 5 of `healing_item` and `scroll` |

#### Food, drink and medicine

Most food, drink and medicine is `healing_item`, but some items become `consumable` (shop lineups, characters' belongings and crafting can all generate them).
The LLM chooses which.

- The right-click `消費` (Consume) appears only for `healing_item`. There is no way to use a `consumable` item
- The `attributes` of a `consumable` item have no `回復` (Heal) or `疲労負荷` (Fatigue)
- `409_` changes `consumable` to `healing_item` (VERIFICATION.md [§3.104](../../verification/3.104.md))
- Use `item_detail` (`food` / `drink`) to distinguish food from medicine

#### Contents of `attributes`

The key order is `item_detail` → ability values → price.

| Kind | Ability values |
| --- | --- |
| `weapon` | `攻撃力` (Attack) |
| `wearable` | `防御力` (Defense) |
| `healing_item` | `回復` and `疲労負荷` |
| Others | None |

There is only one of the two price keys, `買価` (Buy Price) or `売価` (Sell Price).
Shop items have `買価`, and carried items shown on the trade screen have `売価`.

#### Price functions

| Function | Return value |
| --- | --- |
| `get_equipment_price(difficulty)` | The price of equipment (gold) |
| `get_heal_item_price(difficulty)` / `get_other_item_price(difficulty)` | The price of a healing item / any other item |
| `get_equipment_level_from_price` / `get_heal_item_level_from_price` / `get_other_item_level_from_price` | The value tier calculated back from a price |
| `get_item_base_price(item)` / `get_randomized_item_price(item)` | The price of one item |

- The valid difficulty range is 0 to 76. Above that, the functions return the same price as for 76 (VERIFICATION.md [§3.118](../../verification/3.118.md))
- Do not wrap `get_item_base_price` to change prices. The values passed to the inverse functions would be out of the valid range (VERIFICATION.md [§3.19](../../verification/3.19.md))

Values in real saves:

| Item | `value` | Ability value | Buy price | Sell price |
| --- | --- | --- | --- | --- |
| Dagger, common | 3 | Attack 23 | 72 | - |
| Dagger, common | 20 | Attack 96 | 463 | - |
| Dagger, magical | 48 | Attack 245 | 1,831 | - |
| Magic material, magical | 24 | - | 128 | - |
| Magic material, mythic | 24 | - | - | 19 |
| Treasure, mythic | 66 | - | - | 102 |

- For items with no ability value, the sell price is close to `value`, about one sixth of the buy price
- The buy price of equipment rises faster than its ability value. Per point of attack it is 3.1G at attack 23 and 7.5G at 245

#### A weapon's attack is determined by the difficulty (`get_weapon_spec`)

`get_weapon_spec(difficulty)` returns both a weapon's `攻撃力` and armor's `防御力`.
Medians by difficulty (VERIFICATION.md [§3.172](../../verification/3.172.md)):

| Difficulty | 4 | 7.5 | 16.5 | 27.5 | 34 | 45 | 55 | 63 | 76 | 81.5 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `攻撃力` | 26 | 38.5 | 76.5 | 117 | 151 | 203 | 237 | 271 | 327.5 | 314.5 |

- It includes a random factor, so the return value varies by about 10% even at the same difficulty (292 to 353 at difficulty 76)
- Up to 76 it increases almost linearly (about 4.3 per point of difficulty). It does not increase above 76

#### Numbers of healing items

`get_heal_spec(value)` returns the value of `回復`.

| `value` | 3 | 6 | 18 | 26 | 48 | 49 | 50 | 52 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `回復` | 9 | 13 | 59 | 115 | 204 | 211 | 237 | 237 |

`get_heal_physical_integrity_barden(value)` returns the value of `疲労負荷`.
The only return values observed for `value` 3 to 52 are 9 to 11.
The stamina cap is 10 at level 1 ([§2.19](growth.md#219-stamina)), so at a low level a single healing item leaves no stamina.

#### Processing when an item is used

The right-click `消費` calls `ItemPopupMenu.on_consume_item` → `Item.consume` → `ItemConsumeManager.consume_item(item_instance, usable)` (a separate thread) in this order.

| `usable` | Behavior |
| --- | --- |
| `True` (`physical_integrity` is at least `疲労負荷`) | Subtracts `疲労負荷` from `physical_integrity` → adds `回復` to HP → removes one item → shows `…を消費した。HPを N だけ回復した。` (consumed it; recovered N HP) |
| `False` | Only shows `駄目だ...体がもたない。` (No good... my body can't take it.). The number of items does not decrease |

- The value of `回復` is read from `attributes` at the time of use
- After the item is removed from the belongings, `save_game` runs before `consume_item` returns. Changing the character's values after `consume_item` returns leaves a save where only the item has decreased
- The item is removed about 1 second after the text appears
- Using a healing item does not call `on_use_item` / `ItemUseManager`
- The right-click menu (`ItemPopupMenu`) is a child of the HUD, not of the inventory window
- The game registers `on_global_touch` on the `on_touch_down` of `Window`. A press outside the rectangle of the menu removes the menu before the press reaches a button. When adding a button to the menu, enlarge the rectangle as well

#### Item pictures

From the key that `get_similar_embedding_id(appearance text, item_sub_type)` returns, the game builds the path `Assets/images/item_candidates_dark/<kind>/<key>.png` and stores this relative path in `image_src`.

- Only the appearance text written by the LLM (`item_appearance`) is used to choose
- The embedding model is for English, so a Japanese appearance text gets an unrelated picture
- The prompts for shops, quests and creation instruct the LLM to write the appearance text in English. The `get_item` of event judgment (`field_event_evaluator` / `quest_referee_event_resolve`) has no such instruction, and the appearance text is returned in Japanese
- Picture sizes correspond to the item's cell count. Weapons are small 32x32, medium 32x64, large 32x96 and long 32x128; `body_armor` and `shield` are 64x64; most others are 32x32
- Almost all pictures are medieval fantasy, with no guns, Japanese-style, modern or SF items. `128_` adds them (VERIFICATION.md [§3.26](../../verification/3.26.md))

### 2.13.3 Equipment and equipment slots

- The game reads only two equipment keys, `weapon` and `wearable` in `equipments`
- A companion's `equipments` is not saved
- Equipment slots per body part are added by `333_` (VERIFICATION.md [§3.70](../../verification/3.70.md))

#### Data

- The form in the save is `{"wearable": "item_2", "weapon": "item_0"}` (id strings). At runtime the values are `Item` objects
- The processing that starts from `ItemPopupMenu` writes them. `Item.equip()` does not
- A companion's `equipments` becomes `{}` in the save, whether the values are id strings or `Item` objects. The belongings (`inventory`) are saved. To keep a companion's equipment after a load, the MOD restores it from its own persistent data
- Determine the equipment type from `attributes['item_detail']` (§2.13.2). `Item` has no `sub_type` attribute

#### Equipping and unequipping

- The `ItemEquipManager` / `ItemUnequipManager` instances are created only once, at load time, and `execute` is called through the reference bound then. Even if you wrap `execute` on the class, calls from the popup do not go through the wrapper
- `execute` runs on a worker thread and closes the inventory window. `equip_item` / `unequip_item` update the HUD's Atk / Def
- Unequipping deletes `equipments[item_type]` unconditionally. Unequipping an item that is not equipped still unequips the equipment of the same type
- For companions' items and shop items, an `ItemPopupMenu` is created but is not added to a parent widget, so it does not appear on screen

#### HUD

- The choices on the right are `hud.right_buttons`, and their container is `right_button_layout`
- When the inventory opens, the game sets the size of the left `button_layout` to 0×0 and the right `right_button_layout.opacity` to 0. The right buttons are still drawn
- The ability bar at the top is the single string `InstanTaleHUD.status_texts` (`Atk:432(+500)`), with the equipment value in parentheses. Rewriting the `value` of `update_status_texts(instance, value)` changes what is shown
- `status_texts` is a Kivy property, and `update_status_texts` is called only when the string changes

#### Battle numbers

These are all module functions of `scripts.functions`, and wrapping them affects the battle calculations.

| Calculation | Function | Value passed |
| --- | --- | --- |
| The protagonist attacks | `get_base_damage_value(ability, weapon attack)` | Called only for the protagonist's actions. It is not called for companions' attacks |
| The protagonist is hit | `get_instant_damage(base score, defense)` | The armor's defense as it is |
| A companion is hit | Same as above | `get_npc_defense(that companion)`. A value calculated from the level; armor is not included |
| An enemy is hit | Same as above | The value of the preceding `get_npc_defense()` ([§2.10.2](battle.md#2102-from-vocabulary-to-numbers)) |

### 2.13.4 Equipment upgrades (the blacksmith)

Each upgrade raises `value` by 1 and recalculates the attack or defense.
The cap is 5 upgrades (VERIFICATION.md [§3.142](../../verification/3.142.md)).

| Stage | What happens |
| --- | --- |
| Entry | The facility's `装備の強化` (Equipment Upgrade) only starts a conversation with the owner. `装備の強化を` (Upgrade Gear, `EquipmentReinforcementStart`) in the conversation opens the window. One save when it opens. When the owner's response type is `upgrade_response`, the same `EquipmentReinforcementStart.execute` runs without the button being pressed |
| Window | The protagonist's belongings on the left, a 4×4 `強化` (Enhance) grid on the right, and the price button at the bottom. The widgets are `hud.reinforcement_inventory_layout` / `reinforcement_inventory` (the left grid) / `reinforcement_inventory_button`. Whether it is shown is `TorF` in `hud.visible_reinforcement_inventory_data`. `InstantaleApp.toggle_reinforcement_inventory_window` opens and closes it; if `app.is_popup_window_opened` is still True after the window has disappeared, calling it does not open the window |
| Price | Each time an item is placed in or removed from the upgrade grid, `try_place_item` calls `InstantaleApp.get_upgrade_equipment_price`. It returns None; the price is stored in `app.equipment_upgrade_price` |
| Upgrade | `InstantaleApp.reinforce_equipment` → `EquipmentReinforcementManager.execute` → `method_1` (a separate thread). It processes payment → rewriting the item → recalculating the price → save, in this order. The days do not advance |

#### Values that one upgrade changes

```text
upgrade_level  +1
value          +1 (goes past 76)
Attack / Def   get_weapon_spec(new value) × the rarity multiplier
```

| Rarity | common | rare | magical | epic | legendary | mythic |
| --- | --- | --- | --- | --- | --- | --- |
| Multiplier | 1.0 | 1.05 | 1.1 | 1.2 | 1.33 | 1.44 |

magical, epic and legendary are estimated from the sequence of constants in the exe; the others are measured.

- The value is recalculated from the new `value`, not added to the previous one. The return value of `get_weapon_spec` varies by about 10%, so an upgrade can lower the value
- Even a throwing weapon without `攻撃力` gets one
- `売価` / `買価` in `attributes` are deleted. Whether the trade screen sets them again is unconfirmed
- The name, rarity, skills and ability modifiers (such as `器用: +4`) do not change
- An item upgraded 5 times shows `これ以上の強化はできない。` (It can't be upgraded any further.), and neither the money nor the item changes

#### Price

`get_equipment_price(current value) × 0.9`.
Rarity, kind and the number of upgrades do not affect it.

- With two or more items in the upgrade grid, the price is their sum. Only the first one placed is upgraded, and if it has already been upgraded 5 times nothing happens
- A price is shown even for an item upgraded 5 times

#### What cannot be upgraded

- A healing item has a price of 0G, and pressing the button does nothing
- Companions' items and equipped items do not appear in the inventory grid
- `EquipmentReinforcementManager.calculate_modification` is not called for upgrades

## 2.14 Item detail box

The `ItemDetailBox` shown on hover (with a 2560x1387 window).

```text
ItemDetailBox      size=[333, 500]  size_hint=(None, None)      ← the size of the whole box is fixed
  name_label       height=50   text_size=[316,  50]  pos_hint={'center_x':.5,'top':0.95}
  attributes_label height=225  text_size=[316, 225]  pos_hint={'center_x':.5,'top':0.85}
  desc_label       height=150  text_size=[300, 150]  pos_hint={'center_x':.5,'top':0.40}
                   font_size=27  halign=center  valign=top  max_lines=0
```

- Text is cut off by the height of `text_size`, not by a line limit. Only 3 lines of the description (72 half-width characters) are drawn
- The box is created anew on every hover. At `update_content` the box's `pos` is set, but the child widgets have not been laid out. Calculate the margins from the `pos_hint` fractions and the box height, not from the children's coordinates

To stretch the box:

1. Set `text_size` to `(original width, None)` and call `texture_update()`. The wrapped height appears in `texture_size[1]`. Keep the game's width
2. Change the box height. The children follow through the `top` fractions of `pos_hint`, so do not recalculate coordinates
3. The box is placed with its top edge fixed. Keep the top edge and stretch downward
4. The box's position is set after `update_content`. Do any processing that keeps it on screen in the next frame

### 2.14.1 The item list for free input (`ToolListPopup`)

The list opened by the icons at the lower left of the input field (`press_item_icon` / `press_skill_icon`).
Choosing an entry makes `select_item_to_action_input(btn)` insert its string into the input field.

```text
scripts.hud.new_hud:ToolListPopup(callback, tool_text_list=[...])
    bases = [GridLayout]                     ← can have columns

cols=1  padding=[0,0,0,0]  spacing=[0,0]
size_hint=[1,1]  pos=(0,0)  size=[926.64, 78.75]   ← the same size as the parent (the input field's container)
minimum_height=1026                                 ← the height the contents need (18 rows, 173x57 each)
```

- The list is stacked upward from the input field. With many entries it extends past the top of the screen, and it does not shrink by itself
- Raising `cols` alone does not make multiple columns. Unset `rows` and make the popup as tall as its contents. If it still does not wrap, set the rows' positions from the MOD (`115_`. VERIFICATION_LOG.md [§2.28](../../verification/2.28.md))
- Right after opening, the container's rectangle can still be the old one even when the rows are laid out. Determine whether the layout is complete from the rows' positions and heights

### 2.14.2 The crafting screen (`craft_inventory_*`)

It consists of three grids (inventory, materials, output), an arrow and the `作成` (Craft) button.
The product's strength is determined by the price of the materials and the protagonist's Dex and level (VERIFICATION.md [§3.143](../../verification/3.143.md)).

| Widget or processing | Name |
| --- | --- |
| The whole window | `hud.craft_inventory_layout` |
| The `作成` button | `hud.craft_inventory_generate_button` |
| The arrow (`Label`) | `hud.craft_inventory_generate_arrow_label` |
| Open/close | `InstanTaleHUD.toggle_craft_inventory_visibility` / `InstantaleApp.toggle_craft_inventory_window` |
| Registering the button's callback | `InstanTaleHUD.set_craft_generate_button_callback(callback_function)` |
| In-progress flags | `app.is_crafting_item` / `app.item_craft_lock` |

#### Processing flow

| Stage | What happens |
| --- | --- |
| Entry | `作成` calls `craft_generate_item` → `start_item_craft('特になし')`. Enter in the input field calls `on_text_input_craft` → `start_item_craft(input text)`. The input text is passed only when crafting starts with Enter |
| Generation | `ItemCraftManager.execute` → `method_1` (a separate thread) → `llm_manager:item_craft_generator(material_list, prompt)` |
| LLM response | `product` and `byproducts` (at most 2). Each has `item_name`, `description`, `item_appearance`, `item_category` (`type` / `sub_type`), `performance` and `rarity` |
| Cleanup | `remove_craft_materials` and `place_crafted_item`. One save at the end of `execute`. The days and money do not change |

If you return an object with the same attributes in place of the return value of `item_craft_generator`, the game still generates the item.
A MOD can decide the product without calling the LLM.

#### The strength formula

```text
material total   price of the most expensive material + total price of the others × 0.25
multiplier       Dex × (level + 5) ÷ 5 × 0.9 ÷ get_weapon_spec(level of the material total)
product          value = price-to-level conversion of (material total × multiplier)
byproduct        value = price-to-level conversion of (material total × multiplier ÷ 5)
```

- A material's price is obtained by passing its `value` to a price function: `get_equipment_price` for equipment, `get_other_item_price` for the rest
- The multiplier is returned by `ItemCraftManager.calculate_modification(item_type, item_price)`. The level of the material total comes from `get_equipment_level_from_price` if the product is equipment, and `get_other_item_level_from_price` otherwise
- Example: making a weapon from a material total of 30.75 gives a multiplier of 24.375 → 749.53 → `value` 27, attack 116. A material byproduct has a multiplier of 9.5122 → 292.5 ÷ 5 = 58.5 → `value` 14

Results of this formula:

- The cheaper the material total, the larger the multiplier. For a protagonist at level 77 with Dex 30, equipment with a total of 401 gets 5.0 to 6.2x, and the multiplier reaches 1x at around 7,000 for equipment and 2,000 for the rest
- With low Dex or level, the product's price does not exceed the material total (there is a record of armor with a total of 17.75 getting 0.933x)
- Abilities other than Dex, `attack_power` / `magic_power`, and the quality in the response (`performance`) have no effect
- The multiplier varies by about 10% even with the same materials (because of the random factor in `get_weapon_spec`)
- When a product is used as a material repeatedly, the multiplier approaches 1x and `value` stops increasing
- The product's `value` can exceed 76

#### Screen

- The material grid is 4×4. The inventory grid shows only the protagonist's belongings, and equipped items can also be materials (when one is used, the game removes it from `equipments`)
- The trade and upgrade grids also remain under the same HUD with `opacity=0`. Process only the visible grids (`124_` checks by walking up the parent widgets)
- Identify the grids not by name but by whether they have methods such as `place_new_item` / `try_place_item`
- At 2560x1440 the border of the `作成` button crosses the output grid, and the arrow is hidden behind the grid (VERIFICATION.md [§3.22](../../verification/3.22.md)). Check overlaps with the rectangle of the drawn text, not the widget rectangle of the `Label`

#### Unconfirmed

- How the product's rarity is decided. It sometimes differs from both the rarity in the LLM response and the highest material rarity (a byproduct has the rarity in the response)
- Whether a Dex modifier from equipment (the value a MOD adds when the ability value is read) is included in the multiplier

<!-- ja-source: 0=da39a3ee5e 1=96ed189ed2 2:2.13=58e5f56b47 3=b2433a92b7 4=6b40aa87be 5=0887f95da6 6=dfc8890a3c 7:2.13.2=64f2980afd 8=c484a00113 9=1a8b003b22 10=5de4030e3c 11=bd322becbc 12=c434075a37 13=3a3b1b792a 14=32732d23ae 15:2.13.3=20b376d8c3 16=310e2d3fd2 17=172cceb6da 18=bf158d855d 19=db520fab38 20:2.13.4=3cf87acf4f 21=3e1400c4bb 22=a28d628124 23=09fad24098 24:2.14=61a8993863 25:2.14.1=803075dcd2 26:2.14.2=f9f15caf2f 27=593d09d7f5 28=d8717aac65 29=cd36d5a490 30=775a3d0fc7 -->
