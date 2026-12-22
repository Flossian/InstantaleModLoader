# 2.13.1 Shop lineup (`ShoppingStartManagerRemake`)

## Key points

- The items a shop displays are the belongings of the facility's owner (`npcs[<id>].inventory`) themselves. There is no stock data dedicated to the shop
- The lineup is generated the first time the shop is opened and is not replaced afterwards. Only sold consumables are regenerated each time the shop is opened (§2.13.1.3)
- An item's `value` is the same value as the difficulty of a quest in the shop's area (§2.13.1.1)
- If you empty the owner's belongings and then start trading, the game regenerates the lineup through the same path as the first time

## Flow of a trade

```text
ShoppingStartManagerRemake.execute / .shopping_start_method_1
                          .set_item_from_world_data(shop_owner_instance, next_tier)
                          .generate_item_in_shopping(item_data, shop_owner_instance, item_stock_tier)
InstantaleApp.toggle_twin_inventory_window(left, right, left_label_text, situation, *args)
InstantaleApp.buy_item / sell_item / set_shop_price_for_owner / set_shop_price_for_player
InstantaleApp.normalize_shop_inventory_prices(shop_obtainer, player_obtainer)
```

- `execute` runs on a worker thread, and `toggle_twin_inventory_window`, which opens the screen, runs on the main thread. `toggle_twin_inventory_window` can run before `execute` returns
- Change the owner's belongings just before `toggle_twin_inventory_window` (on the same main thread). A change made just before `execute` returns can overlap with `normalize_shop_inventory_prices` iterating over the dictionary, and the game process crashes with `RuntimeError` (VERIFICATION.md [§3.52](../../verification/3.52.md))
- Between pressing `売買する` (Trade) and the screen opening, there can be a wait for the shopkeeper's line to be generated. When operating from a script, continue after confirming that the screen has opened, not after a fixed time
- Items the protagonist sells are added to the owner's belongings. Once the 24 cells are full, nothing more can be sold

### Settling a purchase or sale

Dropping an item shows the confirmation window in the next frame (`ConfirmationWindow`. `品名:額G` (item name:amount), and `買う` (Buy) or `売る` (Sell), and `キャンセル` (Cancel)).
The money changes when the `買う` or `売る` button is pressed.

```text
buy   InventoryItem.buy_item(instance)   → Item.buy (money and obtainer change) → change_inventory
sell  InventoryItem.sell_item(instance)  → Item.sell (money only)               → change_inventory (obtainer changes here)
```

| Function | Behavior |
| --- | --- |
| `InventoryItem.cancel_buy_item(instance)` / `cancel_trade_confirmation()` / `cancel_active_trade_confirmation()` | Cancels the confirmation |
| `InventoryItem._has_pending_trade()` / `_remove_trade_window()` / `_clear_trade_state()` | Checks and clears the pending confirmation state |
| `ConfirmationWindow(title_text, button_1_text, button_2_text)` | The trade confirmation window. If a MOD creates and adds one itself, the buttons are not laid out and it does not appear. The text of a window shown by the game can be replaced |
| `ConfirmationModalView(title_text, button_1_text, button_2_text)` | A confirmation view that a MOD can also open. The buttons are large and the background darkens |
| `InstanTaleHUD.popup_confirmation_modalview(*args)` / `toggle_confirm_window_visibility(instance, value, target_window)` | Opening and closing on the HUD side |

### Closing the window

Pressing outside the window makes `InstanTaleHUD._on_backdrop_touch(instance, touch)` call these two in order.

1. `turnoff_window_visibility(instance, the window's visibility dictionary)`. For trades it is `hud.visible_twin_inventory_data`
2. `hud.on_backdrop_callback()` (actually `app.on_close_window`). The cleanup after closing

- Without the cleanup, the window is hidden but `is_popup_window_opened` stays `True`
- The cleanup restores the choices from when the window was opened (`app.buttons_backup_for_shopping`). If you start a battle with the window open and close it later, the battle buttons are replaced by the shop's choices
- To detect the closing, wrap `InstanTaleHUD.turnoff_window_visibility`. `on_backdrop_callback` holds the function from when the HUD was created, so it may not go through a wrapper of `InstantaleApp.on_close_window`

The `spec` of the battle buttons, for rebuilding them:

| Button | spec |
| --- | --- |
| `攻撃` (Attack) | `PhaseSpec('BattlePhaseManager', ('攻撃',))` |
| `スキル・防御` (Skill / Guard) | `SkillChoicePhaseManager()` |
| `発言する` (Speak) | `UtteranceChoiceInBattleManager()` |
| `逃げる` (Escape) | `BattlePhaseManager('逃げる')` |

### Opening a trade in a facility that is not a shop

Calling `toggle_twin_inventory_window(partner, protagonist, heading, 'shop')` directly opens the trade screen in any facility.
Dragging, confirmation and payment use the game's own processing, and sold items are added to the partner's belongings.
The stolen-goods buyer of `336_` is an example implementation.

- Before opening, set prices with `normalize_shop_inventory_prices(partner, protagonist)`
- Pass a short word as the heading. If it is long, only its end is shown
- Closing does not restore the choices. Rebuild the choices of the current facility with the game's `set_buttons_to_normal`
- Even while it is open, selling an item redraws the choices. If the right panel ([§2.2](ui.md#22-choice-buttons)) was open, it is shown again in front of the window
- To reduce the choices, call `refresh_choice_buttons`. Reducing only `app.buttons` does not change the list used for drawing (`to_display_buttons`)
- The input field does not become haggling (§2.13.1.4)

## 2.13.1.1 The lineup's tier is determined by the difficulty of the area's quests

The `value` of an item in a shop is the same value as one of the quest difficulties of the shop's area.
This held for 186 of 190 items in 23 shops in real saves (VERIFICATION_LOG.md [§2.65](../../verification/2.65.md)).
The other 4 items appear to be ones the player sold.

| Difficulty of the area's quests | Facility (tier) | `value` of the items |
| --- | --- | --- |
| 27 / 30 / 31 | general_store (standard) | 5,5,27,27,30,30,31,31,31 |
| ditto | medical_facility (basic) | 27,27,27,27,27,30,30,31 |
| ditto | specialty_shop (basic) | 27,27,27,27,30,30,30,30,31 |
| 48 / 54 / 55 | specialty_shop (advanced) | 48,48,48,54,54,54,54,54,55,55 |
| 5 / 10 / 12 | general_store (basic) | 5,5,5,10,10,10,10,12 |
| 17 / 18 / 21 | medical_facility (advanced) | 17,17,17,17,18,18,21 |
| 42 / 44 / 45 | general_store (advanced) | 42,44,44,44,44,44,45,45 |

- The difficulties of completed quests are included too. This is the default of `get_quest_difficulties(area, world, include_completed=True)`
- The facility's `tier` (`basic` / `standard` / `advanced`) does not limit the value tiers of the items. Even a `basic` shop has items of the highest quest difficulty in the area. The `tier` of a facility with no owner is None
- Changing the quest difficulties is the only way to change an area's prices and lineup. Rewriting the difficulties in `app.world.quests` takes effect from the next lineup generated ([§2.9.1](quest.md#291-where-the-data-is). `318_` uses this method)

## 2.13.1.2 How the lineup is generated

These functions run when you open a shop whose owner has no belongings.

| Shop | Function that generates it |
| --- | --- |
| Shops with a lineup table (`Facility.config['goods']`) | `set_item_from_world_data`. Neither `generate_item_in_shopping` nor `generate_item_from_dict` is called (VERIFICATION.md [§3.114](../../verification/3.114.md)) |
| Other shops | `generate_item_in_shopping`. It returns None, and the generated item is added to the owner's belongings |

```text
generate_item_in_shopping(item_data, shop_owner_instance, item_stock_tier=2)
  get_area_quest_difficulty_for_tier(area, world, 2) -> 33
  get_weapon_spec(33) -> 145
  get_equipment_price(33) -> 1021
  get_item_skill_usefulness(33, 'common') -> 10
```

`next_tier` / `item_stock_tier` are integers, separate from the facility's `tier` (1 and 2 have been observed).
How this integer is decided is unconfirmed.
The 33 in the example above matched the third value of the `get_quest_difficulties` return value `[35,34,33,…]`.

## 2.13.1.3 Sold items are regenerated every time a shop is opened

A facility holds its lineup table in `Facility.config['goods']` (`stock_tier` and `stock_update_date` are in the same `config`).
When the shop is opened, the game regenerates items that are in the table but not in the owner's belongings, and adds them to the owner's belongings (VERIFICATION.md [§3.52](../../verification/3.52.md)).

| `item_type` / `item_detail` | Regenerated |
| --- | --- |
| `weapon` / `small_weapon` | No |
| `wearable` / `body_armor`, `accessory` | No |
| `healing_item` / `food`, `drink`, `potion`, `medicine` | Yes |
| `utility` / `tool` | Yes |
| `material`, `utility` / `document` | Unconfirmed |

- Buying an item does not remove its entry from the table, and `stock_update_date` does not change. The stock of consumables never runs out
- The regeneration runs inside `shopping_start_method_1`. This calls neither the item-generating functions (`generate_item_in_shopping` / `generate_item_from_*`) nor `set_item_from_world_data`, so changes by a MOD that wraps those do not apply
- The key of a regenerated item is a string with only a number, without `item_`. The number is assigned from `index['item']`, which advances with every regeneration
- `Keep sold-out goods sold out` of `312_` (on by default) removes the regenerated items from the belongings before the screen is fully built

## 2.13.1.4 Haggling directly rewrites an item's price

While the trade window is open, text entered in the input field is processed as haggling.

```text
ShoppingNegotiateManager.execute(choice_text) → shopping_negotiate_method → the LLM's shopping_negotiator
```

The price passed to the LLM is the value in `attributes` at that time (`価格` (Price) for shop items, `参考買取価格` (Reference Purchase Price) for carried items).
A value written by a MOD that changes prices is passed as it is.
`player_attempt` in the response is `bargaining` / `inspect_item` / `availability_inquiry` / null.
For `bargaining`, `trade_direction` (`player_buys` / `player_sells`), `target_item`, `decision` and `new_offer` are added.

### How the price is written

The game writes `new_offer` directly into the item's `attributes` (VERIFICATION.md [§3.121](../../verification/3.121.md)).
It writes it even for the shopkeeper's counteroffer (`decision` is `counter`).

| Item | Key written | How long the value stays |
| --- | --- | --- |
| Shop item (buying) | `買価` (Buy Price) | No limit. It stays after closing the window and after reloading the save |
| Carried item (selling) | `売価` (Sell Price) | Until the trade window is next opened (`set_shop_price_for_player` sets it again) |

- It is written inside `execute`. The functions that set prices (`set_shop_price_for_*` / `normalize_shop_inventory_prices`) are not called, and a save also runs in the same processing
- The price shown in the confirmation window and the actual change in money are both the written price
- When the item's owner changes, the price is set again inside `buy_item` / `sell_item` under the key for the new owner (`買価` or `売価`). The price-setting functions are not called here either
- Trying to sell an uninspected item first inspects it with `inspect_item` and adds it to `app.inspected_item_ids`. The price is returned in the response to the next request

### When the input field becomes haggling

Input becomes haggling when the input field's destination, `app.function_correspond_to_input` (a `PhaseSpec`), is `ShoppingNegotiateManager`.

- `売買する` replaces the destination when it opens the window, and saves the original in `app.input_backup_for_shopping`. Closing the window does not restore it; it returns to `FreeInputStart` when the next screen appears
- When you call `toggle_twin_inventory_window` directly, the destination is not replaced and the input is processed as a free action. To enable haggling, the MOD replaces the destination and restores it when the window closes
- The haggling partner is obtained from the owner of the current facility (`Facility.owner`. A string id). In a facility where a numeric id is set, `KeyError` is raised and the worker thread terminates
- `in_shopping` is not used as a condition ([§2.6](ui.md#26-timing-of-interruptions))

## 2.13.1.5 The return value of the item-generating functions is not the item itself

| Function | Return value | Where the item is added |
| --- | --- | --- |
| `generate_item_from_item_data(item_name, description, item_type, item_sub_type, value, item_appearance, rarity, obtainer)` | `(Item, key)` | The belongings of `obtainer` |
| `generate_item_from_dict(item_dict, item_id, obtainer)` | None | The belongings of `obtainer` (the key is the `item_id` you passed) |
| `generate_item_from_ready_made_data(obtainer, item_data, *args)` | Unconfirmed | Unconfirmed |

- A wrapper that treats the return value as an `Item` cannot get the item. Get it with the loader's `items.made_item(entry, result, args, kwargs)` (TECH.md [§5.7](../tech/modnpc.md))
- Items generated by `generate_item_from_item_data` have no `買価` / `売価`. The price-setting functions set the price later
- Items generated by `generate_item_from_dict` keep the price in the dictionary you passed

## A shop owner's `job`

The owner's `job` is the same string as the facility's `facility_type` (66 of 67 facilities in real saves. VERIFICATION.md [§3.172](../../verification/3.172.md)).
A MOD that makes an NPC a shop owner should also match `job` to the facility type.
The values are `inn` / `general_store` / `specialty_shop` / `blacksmith` / `medical_facility` / `administrative_office` / `underworld_office` / `guild`.

When the trade screen does not open in a shop added later, check whether the facility and its owner are registered in `world_data.json` ([§2.28](world-save.md#228-there-are-two-raw-data-dictionaries-and-some-data-added-during-play-is-stored-in-only-one-of-them)).
Fixing only `job` did not open it.

## 2.13.1.6 Item generation does not check the free cells on the shelf

The shelf is 4×6, 24 cells.
The game generates items even if their total size exceeds 24 cells (VERIFICATION.md [§3.172](../../verification/3.172.md)).

- Items are generated without a position (`grid_pos`), and are placed in free cells when the trade screen is opened
- Items that have a position are placed first. The rest follow in the order of the belongings, each in the first cell where it fits, looking from the top row and from the left within a row
- Items that do not fit stay in the belongings and do not appear on screen. They cannot be bought or sold
- Items exceed the shelf because of a first lineup with many large items, the regeneration of sold items (§2.13.1.3), and so on. When the protagonist sells an item, the game cancels the sale if the shelf is full
- `152_` searches for an arrangement of the new items just before the screen opens, and removes the items that still do not fit from the belongings (VERIFICATION.md [§3.158](../../verification/3.158.md))

<!-- ja-source: 0=da39a3ee5e 1:2.13.1=c2042fa849 2=1c0a96a3fc 3=390c1f1b3d 4=5c8306edde 5=7714adb9b7 6=343e009676 7:2.13.1.1=59e36d5caf 8:2.13.1.2=4a97e4025b 9:2.13.1.3=fc0c27eb83 10:2.13.1.4=b5b10f6546 11=4ba8094108 12=77287fc993 13:2.13.1.5=a787be2ddb 14=e9d2cd40f2 15:2.13.1.6=8e50091aa3 -->
