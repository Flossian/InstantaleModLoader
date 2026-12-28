# Shops, inns, and town events

Registrations in `shop_lineup`, `shop_info`, `town_events`, and `factions` are made inside `apply()`, one per owner (`owner`).
The `fn` of a registration whose ctx is no longer valid is not called. If `fn` raises an exception, it is treated as having returned no value (the exception is recorded in `errors`).
For the common specification of `before` / `after` of `shopping` and `stays`, see [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving).

## 3.3.34 Starting to trade in a shop and laying out goods (`shopping`)

Adds MOD code before and after the processing that runs when trading is selected, and before and after the processing that lays out goods on the shelves from templates.

```python
shopping.on(owner, ctx, (shopping.ENTER,), before=fn, after=fn, always=True, write=write)
shopping.on(owner, ctx, (shopping.LAY,), before=fn, after=fn, write=write)
```

| Kind | Hooked function | Attributes added to `call` (obtained before `orig`. None if they cannot be obtained) |
|---|---|---|
| `ENTER` | `ShoppingStartManagerRemake.execute` | `facility` (the facility the protagonist is in now. `ui.current_facility`) |
| `LAY` | `ShoppingStartManagerRemake.set_item_from_world_data` | `facility`, `owner` (the shop's owner), `tier` (the argument `next_tier`) |

`call.obj` is the manager, and `call.app` is the running app.
Each kind is a separate registration. `enter` / `leave` cannot be specified.

- Both run on a worker thread (GAME.md [§2.13.1](../game/shops.md)). To show a line on screen, schedule it to run on the main thread with `screen.schedule`
- Register processing that must finish before the trade screen opens (inspection, generating the lineup) as the `before` of `ENTER`. The screen may open before `orig` returns
- The `before` of `ENTER` may block. `orig` and the handlers of the later MODs wait meanwhile
- Do not modify the dict of the shop owner's belongings in the `after` of `ENTER`. If pricing on the main thread is iterating over the same dict, it raises `RuntimeError` (`dictionary changed size during iteration`). To modify it, use `before`, `LAY`, or `twin_windows.OPEN` ([§3.3.39](panels.md#3339-the-two-column-inventory-screen-twin_windows))
- `LAY` is called from inside the `orig` of `ENTER`, for a shop opened for the first time or after restocking. It may not be called when trading starts
- Items added in the `before` of `LAY` are visible to the `after` of every MOD (inspection and so on)
- If another save data was loaded during a wait (`state.other_save` in [§5.4](state.md)), the processing is stopped after the `before` of `ENTER`, or before or after `LAY`, and the trade screen does not open. An `after` with `always=True` is still called, with `shopping.SaveChanged` in `call.error`. In that case, do not record or display anything in `after` (1.25.0)
- A MOD that catches an exception from the `orig` of `ENTER` and changes the return value (`331_`), and MODs that stop or rerun the processing that generates a single item (`generate_item_in_shopping`), hook those functions themselves. When `331_` has caught an exception, both `call.error` and `call.result` are None

The test is `test_window_c2.py`.

## 3.3.22 The tendency of a shop's lineup (`shop_lineup`)

The game generates the lineup of every shop with the same prompt (GAME.md [§2.13.1.2](../game/shops.md#21312-how-the-lineup-is-generated)).
The MOD that decides the tendency for each type of shop (`340_`) passes one sentence describing it to the MOD that generates the lineup (`312_`).

```python
shop_lineup.provide(owner, ctx, fn, exclude=fn2)   # side that decides the tendency. fn(facility) -> one sentence of tendency / None, fn2(facility) -> item types not to stock / None
shop_lineup.add_note(owner, ctx, fn)               # side that adds a sentence. fn(facility) -> the sentence to add / None
text, by = shop_lineup.lineup_of(facility)         # side that generates items. by is the owner that decided the tendency. (None, None) if no MOD returns anything
kinds = shop_lineup.excluded_of(facility)          # item types not to stock (a tuple of lowercase item_type). Empty if none
notes = shop_lineup.notes_of(facility, lang=None)  # the added sentences joined together. An empty string if none
```

- Only one tendency is chosen. Registrations are called newest first, and the first sentence returned is used. Mixing several tendencies would make a contradictory prompt
- If there is no tendency, the generating side uses its own default sentence
- All added sentences are joined, oldest registration first. A sentence without closing punctuation gets `。` (`.` for languages other than Japanese). They are not in the return value of `lineup_of`, so the generating side appends them once after the tendency or the default sentence
- Added sentences are not used in bulk generation of a world. `fn` returns a sentence based on the settings of the loaded world, which is not the world being generated
- `lang` is the language of the request, Japanese if omitted. The adding side calls `shop_lineup.note_language()` inside `fn` and returns a sentence in that language
- Excluded kinds are removed from the vocabulary of the prompt, from the items the LLM returns, and from the re-creation from templates. The LLM sometimes returns them even when the prompt forbids them, and items left in the template are laid out again at every restock

The tests are `test_shop_lineup.py` and `test_shop_restock.py`.

## 3.3.44 Passing shop information to the trading screen (`shop_info`)

Passes information that only an individual MOD has, such as how the shopkeeper responds or the days until the next restock, to a MOD that builds a trading screen.
It only holds the list of registrations and hooks nothing.
If no consuming MOD is installed, the information is not displayed anywhere.

```python
shop_info.provide(topic, owner, ctx, fn)     # providing side
shop_info.ask(topic, app, *args)             # consuming side. Calls registrations newest first and returns the first value that is not None. None if there is none
shop_info.ask_all(topic, app, *args)         # consuming side. Calls registrations oldest first and returns a list joining all values
shop_info.withdraw(topic, owner)
```

| Kind (`topic`) | Arguments of `fn` | Return value (None if there is no information) | Providing MOD |
|---|---|---|---|
| `STANCE` | `app` | `{"tone": 1 favorable to the protagonist / 0 normal / -1 unfavorable, "label": name shown on the screen, "line": one sentence of the shopkeeper's reaction}` | `341_` |
| `RESTOCK` | `app` | Days until the next restock (0 if past due) | `312_` |
| `ACTIONS` | `app, widget` | Operations other than buying `[{"key", "label", "confirm": confirmation text, "run": function to call}, …]` | `336_` (steal) |
| `REFUSAL` | `app, item` | A sentence saying why the protagonist's item cannot be sold to this shop | `336_` (an item stolen from that shop) |

- The providing side returns text translated into the language of the screen
- `widget` is the item's widget on the trading screen (`InventoryItem`). `run()` is called on the main thread
- If `run()` returns True, the providing side closes the game's trading screen. The consuming side closes only its own screen. If both closed it, the cleanup would run twice
- If `run()` returns a string, the consuming side shows it on its own screen. The game's story text is hidden behind the trading screen
- An unknown kind raises `ValueError`, and an `fn` that is not a function raises `TypeError` (at registration)
- The breakdown of an amount is a separate API, returned by `prices.breakdown` ([§5.9](prices.md#59-item-prices-prices))

The test is `test_shop_info.py`.

## 3.3.35 The start, rest, and end of a stay (`stays`)

Adds MOD code before and after the processing of a stay.
The game's `execute` does not take the number of months or the room as arguments, so the loader records them in `__init__` and passes them as attributes of `call`.

```python
stays.on(owner, ctx, (stays.START,), before=fn, after=fn, always=True, write=write)
stays.on(owner, ctx, (stays.REST,), before=fn)
```

| Kind | Hooked function | Months and room |
|---|---|---|
| `START` | `VacationStartManager.execute` (starts the stay. The same for `まだ宿泊する` (stay longer) on a consecutive night) | Passed |
| `REST` | `VacationRestManager.execute` (rest) | Passed |
| `END` | `VacationEndManager.execute` (ends the stay) | Both None |

| Attribute | Contents (None if they cannot be obtained) |
|---|---|
| `call.obj` / `call.app` | The manager / the running app |
| `call.months` | The number of months (int). The value passed when choosing a room is always 1 (GAME.md [§2.17](../game/growth.md#217-experience-level-and-training)) |
| `call.quality` | The kind of room, a string (`'kennel'` / `'bunk'` / `'private_room'` / `'luxury_suite'` and so on) |
| `call.choice_text` | The text of the button that was pressed |

- `before` / `after` are called on a worker thread (GAME.md [§2.17](../game/growth.md#217-experience-level-and-training))
- `enter` / `leave` can also be specified
- To obtain them directly from a manager, `stays.terms_of(manager)` returns `(months, room)`. `stays.months_of(value)` converts months given as a string into an int (None for a string with a decimal)
- MODs that catch an exception of `orig` for a stay in their own building (`330_` / `331_`) hook `START` themselves, and those hooks are applied outside the `stays` wrapper

The test is `test_window_c4.py`.

## 3.3.32 Events happening in a town (`town_events`)

Mediates between the MOD that manages town events (`338_`) and MODs that affect them through actions in the town (such as the labor of `349_`).

```python
# The side that manages events (inside apply())
town_events.declare_current(owner, ctx, fn)   # fn(app, area_id) -> a dict of the event / None
town_events.on_nudge(owner, ctx, fn)          # fn(app, area_id, steps, by) -> a dict of the result / None

# The consuming side
event = town_events.current(app, area_id)     # None if no MOD returns an event
result = town_events.nudge(app, area_id, steps, by)   # None if no MOD returns a result
```

| Key of the event dict | Contents |
|---|---|
| `name` | The name (a string that can be shown on screen) |
| `kind` | The English name of the kind. Its values are internal to the MOD that manages events |
| `good` | Whether it is a good event (it has no resolution quest) |
| `stage` / `last_stage` | The current stage (from 1) and the last stage |
| `tone` | The tone of the current stage. `good` / `bad` / `calm` |
| `by` | The owner that returned the event (set by the loader) |

`nudge` requests the MOD that manages events to move the stage of the event by `steps`.
Negative values move it toward settling and positive values toward worsening. For 0 or a value that is not an integer, it returns None without calling any MOD's function.
The result is `{"name", "stage", "ended", "by"}`, and `ended` indicates whether the event has settled and ended.

- The consuming side does not branch on `kind`. Kinds of events can be added later, so decide by `good` and `tone`
- `current` returns the event with missing values filled in (`stage` is 1 or more, and `tone` is one of the three)
- The MOD that manages events decides how the stages change and shows the notice that a stage changed or the event settled. If the caller of `nudge` also showed a notice, the same notice would appear twice

The tests are `test_town_incidents.py` and `test_labor_overhaul.py`.

## 3.3.51 The factions of towns (`factions`)

Passes the information of the MOD that manages factions (`339_`) to MODs that show a list of towns, such as a map.
It only holds the list of registrations and hooks nothing.

```python
factions.provide(owner, ctx, fn)     # providing side (inside apply()). fn(app) -> a dict of the factions / None
found = factions.current(app)        # consuming side. None if no MOD returns factions
factions.withdraw(owner)
```

| Key of the dict | Contents |
|---|---|
| `factions` | A list of factions. Each is `{"id", "name", "stage", "label", "color"}` |
| `towns` | `{area id: faction id}`. Towns that belong to no faction are not included |
| `by` | The owner that returned the factions (set by the loader) |

- `stage` is the stage of the faction's attitude toward the protagonist (from -2 hostile to +2 ally, with 0 as neutral). `label` is its name in the screen language, and `color` is its color (four values from 0 to 1)
- `current` normalizes the shape of the values. An unknown `stage` or `color` becomes None, and factions without a name and towns that point to a faction not in the list are removed
- `fn` is called every time `current` is called. `fn` does not send requests to the LLM or save, and returns immediately
- If several MODs return factions, the value of the newest registration is used

The tests are `test_factions.py` and `test_town_factions.py`.

<!-- ja-source: 0=da39a3ee5e 1=e6f1bdb4d1 2:3.3.34=14078ff250 3:3.3.22=3dc1676380 4:3.3.44=54f623ae27 5:3.3.35=b212a1c3c7 6:3.3.32=646b3a760f 7:3.3.51=8c765d9409 -->
