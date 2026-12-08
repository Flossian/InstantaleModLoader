# `405_regional_economy`: Supply and demand, markers and specialties for each town

For each town (village, town, city), it makes a regional economy profile just once, and uses its summary for shop prices and lineups.
Dungeons do not get a summary of their own.

This version is built on the version fixed by R01.
It does not directly change the game itself, the save format, ModLoader, 312 or 129.

## Regional economy profile

When you arrive at a top-level area, it asks the LLM once for the following, and saves it per world in
`state\regional_economy\<世界名>.json` (`<world name>`).

- `regional_economy_summary`
- `major_industries`
- `major_products`
- `surplus_goods`
- `shortage_goods`

A completed profile for the same world and the same area is not made again.
Even for an existing world, the saved information can be read from the current location's world name and area ID.

Whether something is a town is decided by `areas[*]["size"]` in the raw data. `village`/`town`/`city` are towns,
`dungeon` is treated as a child, and no profile is generated or saved for it.
`Area.size` at runtime cannot be read, so it is taken from `save_data_dict` / `world_data.json`.

The world structure (`World.structure`) is not used. The structure exists only in the `World` at world generation, and
is not among the 5 items of the saved `world_data` (`name` / `overview` / `structure_description` /
`story` / `days_elapsed`), so it cannot be read in a loaded world.
If the structure were made a condition, not a single profile would be made in a loaded world.

To identify the world, it uses the loader's shared module `world_key_of_dict`.
In the normal case where the world names of `world_dict` and the current `save_data_dict` match, the world file is used
as the source for the regional economy's overview and structure. If the two temporarily disagree, the world name and data on the side of the
save currently being played are adopted. This is to avoid mistakenly reading the profile of another world that has the same area ID,
and 405 rewrites neither game data.

For `major_products`, `surplus_goods` and `shortage_goods`, it requires only concrete names in Japanese.
Decorative words such as "high-grade" or "fine-quality" are prohibited, and words that put the origin in front, such as "monster's", "dragon's" or "derived from X", are also prohibited in principle.
Only when it is unavoidable for the world setting, the same connecting word is allowed up to once.

## It is not passed to the generation of town facilities and NPCs

The town's facilities and NPCs are made when the game first travels to that town
(`scripts.llm.llm_manager_world_generate:create_settlement_detail`).
The town's overview and the world's overview are already included in its material, and the profile's material is the same two,
so adding it would only add a paraphrase. Facilities unique to each town are made by the game as free facilities following the overview.

The economic summary of the "parent area" is not added either.
The world structure the game passes cannot look up the parent by its description string, and at the time of facility generation that town's profile does not exist yet.

## Batch inspection of goods

At the moment a shop scene starts (`ShoppingStartManagerRemake.execute`),
all the goods on the shop's side and the player's side are gathered into one LLM call.

It is done before calling the game's own processing.
The trade screen is pushed onto Clock inside the original processing,
and the main thread may run it before `execute` returns, so if it were placed after,
the LLM would run with the trade screen already open.
It does not output a separate JSON per item, and leaves it in the shared LLM module's audit record as one JSON that has an `items` array.
It puts the greatest weight on the name and description, and uses `item_type`, `item_detail`, rarity and the internal ID as supporting material.
Goods with the same name but different content are told apart by a content fingerprint, and it returns every item once, keeping the input order.

Only the fixed instruction is placed in the system role, and everything that changes goes in the user role.
Even when the town or shelf changes, the system stays the same
string, so the first half can be reused. Each item gets a sequential number in input order, and the internal key is not passed
(the key is 35 characters per item, and if it were passed the LLM would have to copy it and return it).
For 12 items, 4319 → 3480 characters.

The returned `matched_goods` is also used in the judgment. A classification whose matching target is empty is not adopted, and if the direction the matching target indicates
disagrees with the classification, it becomes unclassified.

Only items not yet inspected are sent to the LLM.

The cache is looked up by content.
The key is a fingerprint of name, description, type, subtype and rarity,
and it does not include the internal ID. When you buy something, the game remakes an item of the same content on the shelf, so
if the internal ID were the key, it would be sent again at every visit.

The cache is kept in `state`.
It is written into each area of the world file as `classifications`.
If it were not kept, each shop would be sent again every time the game restarts.
The regional profile is fixed for each town, so the answer for an item of the same content does not change.

Inference runs on the same worker thread on which the game itself waits for the LLM, and during that time the shared module's waiting display is shown.
The trade screen is not put on hold.
The game builds the screen after the inspection finishes,
so cleaning up the waiting display is left to the game's own rebuild.

It is not built so as to hold the trade screen and open it later. The waiting display overwrites the choices of the screen beneath,
so if the trade screen is opened with them overwritten, when you close it and return the choices remain as the waiting display.
Redrawing does not fix it, and neither does delaying the opening by one frame.

For a shop opened for the first time and for a 312 restock, there are no items yet at this point. In that case,
the remainder is inspected right after the game finishes laying out the items (while the game's own waiting display is still showing).
After that is done, the game restores the choices and opens the trade screen, so, as in the unmodded game, the screen appears after the waiting display
(generation → regional price → display passes in one go. The price is settled at the time it opens, and is not swapped afterward).
If any items still remain, they are inspected before the trade screen is drawn, and the screen is opened once that is done.

The waiting is on another thread.
If it waited on the main thread, Clock would stop and the screen would freeze together with the waiting display's
animation. The processing that opens the trade screen returns once, and is called again on the frame
after the inspection finishes. During that time the waiting display keeps moving.

Redrawing happens on the next frame, so the screen is opened on the frame after the one in which the waiting display is cleared.
If it were opened on the same frame, the redraw would be done on top of the trade screen,
and the screen beneath would remain as the waiting display.

It redraws also when you return from the trade screen.
The waiting display overwrites the choices' text with
`・・・` and draws it to the screen, so if the trade screen covers it right after it is cleared,
what remains on the screen when you come back is the `・・・`.
The closing path does not pass through `toggle_twin_inventory_window`, so it is hooked separately.

Before closing, right after, and 0.5 seconds later, `buttons` and
`to_display_buttons` all keep the correct text, and only the screen is stale, so
a redraw is enough.

If all the items are already inspected, the cache works and it opens immediately. It waits only
when an item never seen in that town appears.

On failure, timeout or an invalid response, it opens the normal screen with no price adjustment, and the classification result is not saved to state.

The returned classification is one of `surplus_good`, `shortage_good`, `major_product` or `unclassified`.
The score is 1 to 5: 1 and 2 are oversupply, 3 is at par, and 4 and 5 are shortage or excess demand.
`major_product` is only a related marker and does not move the price, and `unclassified` is treated as 3.

## Price

The product classification's score is checked against the regional profile.

| Score | State in the region | Multiplier |
| --- | --- | --- |
| 1 | Strong oversupply | 1 / Strong fluctuation |
| 2 | Weak oversupply | 1 / Weak fluctuation |
| 3 | Normal | 1.0 |
| 4 | Weak excess demand | Weak fluctuation |
| 5 | Strong excess demand | Strong fluctuation |

Items not yet inspected are not moved.
If a multiplier were applied first from a guess based on name and genre,
it would be rebuilt into a different multiplier when the inspection finishes, and the price would differ between right after the trade screen opens and a few seconds later.
The guess is used only for the mark in the description field, and not for the price.

Unclassified is 3, and does not change the price. `major_products` has no direction of demand or supply, so
only the fact that it is a specialty is shown separately, and the price is not moved.

405 does not write prices. It only places one layer on the loader's shared price hook (`instantale_modloader.prices`)
that answers "how much to multiply this item by", and what writes is the shared hook.
This layer sits on top of the formula that 129 places. It does not refer to the code, state or settings of 129 or 312.

The layer is placed as `temporary`. Just before saving, the shared hook writes the amount with this layer removed, and puts it back after saving,
so the regional multiplier is not written into the save. When you move to another area, the shared hook is made to rebuild,
so it does not carry the previous town's multiplier around. The final amount can always be rebuilt from the formula, so
405 does not record "the amount I wrote last time".

## Supply and demand marks on the inventory

The marks appear only for items already inspected.
This is the same as the condition for moving the price.
If they were shown from a guess based on name and genre, a fluctuation would be displayed while the price has not moved.

When you put the cursor on an item on the shop's side or the player's side of the trade screen, and on the player's own ordinary inventory,
it overlays at the end of the item name in the description field how many % it has moved from the original price.

You can choose the form between percentage (default) and arrows.

| Score | Percentage (with the default multipliers) | Arrows |
| --- | --- | --- |
| 5 (excess demand) | `(Price +50%)` (`（価格+50%）`) | `↑↑` |
| 4 | `(Price +20%)` (`（価格+20%）`) | `↑` |
| 3 | (shows nothing) | (shows nothing) |
| 2 | `(Price -17%)` (`（価格-17%）`) | `↓` |
| 1 (oversupply) | `(Price -33%)` (`（価格-33%）`) | `↓↓` |

The arrows also follow the direction of the price. Whether it is a gain or a loss is expressed only by color, as with the percentage,
so changing the form does not change how to read it. If the direction and the color said different things, it could be read in two ways.

The display itself says what the % is of.
If only `+20%` appeared next to an item name, it could not be told whether it is about the price or
about an ability score. The description field has no label for the price alone
(there are 3, `name_label`, `attributes_label` and `desc_label`, and the price is mixed into the `attributes` text),
so it cannot be placed next to the number.

The number is not flipped between left and right.
It is always "the direction of the price in this town", and `(Price +50%)` (`（価格+50%）`)
means a price rise on either side. If you change the multiplier setting, the display follows.
Nothing is shown for an item whose price does not move.
It is easier to read when only the items that moved catch the eye.
When the switch is turned ON, `-` is attached, and you can tell "no fluctuation" from "not yet inspected".

The arrows were dropped because up and down could be read as either "the direction of the price" or "gain or loss",
and because they were flipped on the shopkeeper's side, so the meaning differed between left and right.

Gain or loss is expressed only by color.
Green is a gain and red is a loss.
What a price rise means is opposite on the left and right: for your own item you can sell it higher, a gain, and for the shop's item
you pay more, a loss. So the color is decided by which side the item is on.
If you turn the flip switch OFF, the color expresses only the direction of the price (the same on both sides).
No color is applied to `-` (when the switch is ON) and to the specialty marker. The color can be turned OFF with a switch.

The color is produced with the markup of the game's name label. It escapes `[` in an item name so that it is not
interpreted as a tag, and when removing it, it returns to the original characters before stripping the markup
(if the order were reversed, `[color=...]` would show on the screen as it is until the game repaints).

For items derived from `major_products`, a specialty marker is added after the supply and demand display.
The specialty marker can be chosen from `（特産品）` (Specialty), `※`, `★` and `なし` (None).
It does not put a separate widget next to the item field, and temporarily concatenates it to the display text of the game's `name_label`.
So the position, font, font size and wrapping are the same as the item name. It does not change the item's own
`name` or the save data.

It is not shown on screens that are neither the player's own ordinary inventory nor a trade, such as the transfer screen of 402.
It does not change the item's own `name` and uses only a display widget, so the marks do not remain in the save.

## Specialties added to shops

When the game generates the first lineup, or when 312 empties the stock and triggers the game's own restock,
`ShoppingStartManagerRemake.generate_item_in_shopping` makes the ordinary goods.
405 hooks that same single lineup generation and, only the first time in that sequence, adds one item chosen from `major_products`.

- The number added is one per generation
- The item name is the chosen `major_products` name itself, with no decorative words added
- The item's tier (value) is the value the game passed to the same lineup
- ID, ability scores, price, image and placement in stock are not implemented separately, and are left to the game's own single-item generation path
- When the generation LLM failed or returned an invalid response, the ordinary goods are protected, and to prevent duplicates it does not retry within the same lineup

Since it does not call 312 by name, it works only "when the game actually generated items", regardless of whether 312 is present.
It does not add on an ordinary re-entry where stock already exists and the game did not generate items.

## Settings

| Item | Default | Meaning |
| --- | --- | --- |
| Area industry and economy summary characters (`エリアの産業や経済の要約文字数`) | 200 | A guide for the regional economy summary. The summary is passed to the LLM together with the area information. If you raise the character count too much, the prompt bloats |
| Area industry item count (`エリア産業の項目数`) | 2 | The count of each of main industries, specialties, surplus goods and shortage goods |
| Processing stages until an unknown output becomes a product (`未知の産出物が製品になる段階数`) | 2 | The stages of gathering and processing a fictional substance |
| Strong fluctuation (`強い変動`) | 1.5 | The multiplier for scores 1 and 5 |
| Weak fluctuation (`弱い変動`) | 1.2 | The multiplier for scores 2 and 4 |
| Show market fluctuation (`市場変動の表示`) | ON | A master switch for showing the fluctuation at the end of item names |
| Market fluctuation style (`市場変動の形`) | `割合（価格+20%）` (Percentage (price +20%)) | Choose `割合（価格+20%）` or `矢印（↑↑ ↓↓）` (Arrows). The spelling of the choice is the display example |
| Invert the color for the shop's goods (`店の品は色を逆にする`) | ON | Color expresses "gain or loss for you". When OFF, it expresses only the direction of the price |
| Show '-' when the price does not move (`変動なしに「-」を付ける`) | OFF | When ON, `-` is shown on items at their original price. It tells no fluctuation from not yet inspected |
| Color the market fluctuation markers (`市場変動マークに色を付ける`) | ON | Shows a gain in green and a loss in red |
| Local specialty marker (`特産品の表示`) | `（特産品）` (Specialty) | Attached after the score display. Choose from `（特産品）`, `※`, `★` and `なし` (None) |

The number of derived inference passes for item matching is not made a setting, and is fixed at 1 as an internal specification.

## About `herb`

`herb` exists as a product category in the game, but it was removed from 405's `sub_type` for specialty generation.
On the other hand, it has been confirmed that the game has no image prepared exclusively for `herb`.
The investigation record of this existence and the image is kept as reference material, and 405 does not specify or replace images on its own.

## Items to confirm in the real game

1. Do the score and specialty displays appear only on the left and right of the trade screen and on the ordinary inventory?
2. Does nothing appear on items whose price does not move? Does `-` appear when the switch is turned ON?
   If you change the form to arrows, does it become arrows? Is the specialty marker toggle reflected?
2b. Does the same item appear with the same number and the opposite color on the left and right? When the color is turned OFF, does only the number remain?
   Does the name stay intact even for items whose name contains `[` or `]`?
3. Does exactly one specialty get added at the first generation and at a 312 restock, and not at an ordinary re-entry?
4. Do the specialty's image, ability scores, price and placement hold through the same path as ordinary goods?
5. Is `herb` excluded from 405's specialty generation candidates?
6. After saving and after moving between areas, is the regional price not left in the save?
6b. When you arrive in a town, do `summary queued` → `summary saved` appear?
   In a dungeon, does `child area (dungeon)` appear and nothing get generated?
7. Does `+405_regional_economy` get attached to the pricing lines of `out\item_price.log`
   (it is attached only to lines where the layer took effect. Only the shared hook writes the price,
   so this one line tells).
8. Does `prices: the item ledger holds items by weak reference` appear in the same log?
   In a version where `WARN prices: Item cannot be held weakly` appears, the registry keeps holding the real object for the items
   the formula could not build a price for (the `skip` lines).

When the shop's owner could not be looked up, it outputs `WARN classification: cannot resolve the shop owner`.
That time only the items in hand can be inspected, and nothing is put on the shop's goods.

For logs, see `out\regional_economy.log` and `out\item_price.log`.
Inspection goes `classification queued` → `classification batch`.
`at the shop start` is at the moment you enter the shop, and `the trade window waits` is before opening the screen.
The latter appears only on a time when a lineup was made.
`trade window opened; choices are [...]` is the choices at the time it opened,
and `shop closed: to_display_buttons ...` is the redraw on return.
These two lines tell whether the cleanup of the waiting display is working.
`summary saved`, `regional overlay` and `specialty generated` are the main places to confirm.

<!-- ja-source: 0=da39a3ee5e 1=3673900f13 2=dfc88b09cf 3=855a025f35 4=41dd34e0ae 5=422461aee8 6=1d1f0c1934 7=18922a2bae 8=b63b51239a 9=f7cf61215d 10=eb37b7cc61 -->
