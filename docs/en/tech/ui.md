# Shared module for screens and conversations

If you only want to add a button to the choices, use `choices` in [§3.3.14](choices.md) instead.

## 5.1 Shared module for screens and conversations (`ui`)

Functions that change the screen are methods of `Screen`, and the others are called directly from `ui.`.

| Purpose | Heading (§5.1.3) |
|---|---|
| Buttons, phases, the waiting display, ending a conversation | "Changing the screen" |
| The current choices, the conversation partner, the kind of the current screen | "Reading choices and the screen" |
| Running on the next frame | "Running on the main thread" |
| Areas, facilities, quests, the world overview | "Areas and facilities", "Quests and the world" |
| Money, saving, currency notation | "Money and saving", "Currency notation" |
| Whether a battle or a conversation is in progress | "Whether the game is busy" |
| Lawfulness, ability scores, names, the party | "Characters", "The party" |
| Widgets added by a MOD, the size of text | "Buttons added to the HUD", "Finding widgets" and others |

### 5.1.1 Creating a `Screen`

Create one `Screen` inside `apply()` and hold it in a closure.

```python
from instantale_modloader import ui

MARK = "mod_my_action"        # define it at module level (a different string from other MODs)

def apply(ctx):
    write  = ctx.logger("my_mod.log")
    screen = ui.Screen(ctx, write, tag="my mod", mark=MARK)
```

| Argument | What to pass |
|---|---|
| `ctx` | The value `apply()` received, unchanged |
| `write` | This MOD's log function (separate from `ctx.log`. [§3.11.2](files.md#3112-logs)) |
| `tag` | The name prefixed to log lines and exception records |
| `mark` | The key of the mark added to the dict of each button this MOD creates |

`Screen(mark=...)` is the key in the button dict, and `button(mark=...)` is its value.

```python
entry = screen.button("依頼を受ける", mark="offer")
# → {'text': '依頼を受ける', 'spec': PhaseSpec(...), 'mod_my_action': 'offer'}
screen.mark_of(entry)        # 'offer' (None if the button does not belong to this Screen)
```

- Start `mark` with `ui.MARK_PREFIX` (`mod_`). `prune_stale`, which removes leftover buttons that have lost their mark, identifies other MODs' buttons by this prefix and excludes them from removal
- Use a different `mark` for each MOD. If two MODs use the same string, the other MOD handles presses of this MOD's buttons first. `tools/check_mods.py` reports duplicates as an error. To share one on purpose, write it in `"shares"` of `mod.json` ([§3.2.3](shared-code.md))

### 5.1.2 Showing a button and handling the press

`app` does not exist yet at the time of `apply()`.
Use the hook's `self`, or get it with `ui.find_app()`.

```python
    # 1. Create a button. If cls_name is omitted, JustSetButtonToNormalPhase, which does nothing when pressed, is attached
    entry = screen.button("依頼を受ける", mark="offer")

    # 2. Replace the choices and draw them. It goes through Clock, so it runs on the main thread on the next frame
    screen.apply_buttons(app, [entry, cancel], "confirm")

    # 3. Identify the pressed button by its mark, not by its string
    @ctx.wrap("__main__:InstantaleApp.on_button_press", safe=True)
    def on_button_press(orig, self, *args, **kwargs):
        index  = args[0] if args else None
        action = screen.mark_of(ui.pressed_entry(self, index))
        if action is None:
            return orig(self, *args, **kwargs)   # not a button of this MOD: call the original function
        # 4. To start a phase defined by the MOD, use start_phase (do not put it in the PhaseSpec)
        screen.start_phase(self, MyPhase(self), "依頼を受ける")
        return None
```

- Do not identify the pressed button by its string. The game's buttons with the same text would also match
- Run code that operates on the screen through `screen.schedule` or `apply_buttons`
- If an exception is raised out of a callback that Clock calls, the game process terminates. In a callback registered directly with Clock, call the processing with `screen.guarded(fn)` (it logs the exception and returns None)

### 5.1.3 List by use

Except for the methods of `Screen`, call the functions in the tables with `ui.` in front.

#### Changing the screen

Call the methods of `Screen` from the game's main thread.
From a background thread ([§5.5](jobs.md#55-a-background-worker-instantale_modloaderjobs)), go through `screen.schedule(fn)`.
Only `apply_buttons` and `busy_on` / `busy_off` can be called directly from any thread.

```python
entry = screen.button("依頼を受ける", mark="offer")    # give it an existing spec that does nothing when pressed
screen.apply_buttons(app, [entry, cancel], "confirm")   # replace and draw on the next frame
screen.start_phase(app, MyPhase(app), "依頼を受ける")   # start it through process_choice
screen.run_phase(app, "依頼を受ける", accept, quest_id, acting=(state, "busy"))   # pass only the processing function
screen.end_conversation(app, end_entry, follow_up, end_text="<行動: …>")
screen.when_idle(app, then, cancel_if=..., proceed_on_timeout=True)
screen.busy_on(app) / screen.busy_off(app, restore=False)   # the "…" waiting display
```

| Function | What it does |
|---|---|
| `apply_buttons(app, entries, tag)` | Replaces the choices and draws them. If `entries` is None, repaints the current choices |
| `start_phase(app, phase, choice_text)` | Starts a phase defined by the MOD that has `execute(choice_text)` |
| `run_phase(app, choice_text, fn, …)` | Runs a function by the same route without defining a phase class (table below) |
| `end_conversation(app, end_entry, follow_up, end_text=…, on_abort=…)` | Ends the conversation with the arguments of the on-screen `会話を終了する` (end conversation) button, and calls `follow_up` after it has ended. If it could not be ended, calls `on_abort(理由)` with the reason. If the MOD has set its own running flag to `True`, set it back to `False` in `on_abort` |
| `when_idle(app, then, …)` | Waits until the story text output has finished, the choices are enabled and no window is shown, then calls `then`. Cancels if `cancel_if` returns a reason |
| `busy_on(app)` / `busy_off(app, restore=True)` | Shows / clears the "…" while waiting for the LLM's response. If another screen follows right away, use `restore=False` |
| `busy_leave(app)` | Clears it when another save data was loaded while waiting (`state.other_save`). Redraws the choices of the loaded save data, and keeps the send button disabled if free input is disabled there |
| `say(app, text)` | Adds one line to the story text |
| `refresh(app)` / `paint(app, texts)` | Rebuilds the choices / paints them on the HUD. Normally `apply_buttons` calls both |
| `paint_party(app)` | Repaints the companion panel. Call it last after adding or removing party members |

- Do not call `busy_on` inside the game's own `execute` after the game has shown the dots. The choices would stay disabled even after `busy_off`. Do call it in a hook that waits before the game shows the dots (VERIFICATION.md [§3.114](../../verification/3.114.md))
- If you start the next phase with `process_choice` right after a phase ends, the previous phase's choices are drawn late (GAME.md [§2.2](../game/ui.md#22-choice-buttons)). Check every frame and wait until `ui.choices_painted(app)` returns `True`
- `hud not found` in the log means the HUD could not be found and the choices were not drawn. The HUD's structure may have changed

`run_phase(app, choice_text, fn, *args, label=None, acting=None, busy_off_on_error=False, on_error=None)`:

| Argument / return value | Contents |
|---|---|
| `fn(app, *args)` | Called on another thread of the game. If you need `choice_text`, put it in `args` |
| `label` | The name shown in the log. The name of `fn` if omitted |
| `acting=(dict, key)` | Sets `dict[key] = True` only during `fn`. Write the check that ignores repeated presses in the press handler |
| `busy_off_on_error` | If `True`, clears the waiting display when an exception is raised |
| `on_error(app)` | Called when an exception is raised |
| Return value | `True` if it could be passed to `process_choice` |

Exceptions in `fn` are not propagated to the game and are logged.
When `process_choice` raises an exception, `fn` is called immediately, and `acting`, `busy_off_on_error` and `on_error` do not apply.

#### Reading choices and the screen

| Function / constant | Return value |
|---|---|
| `find_app()` / `find_hud(app)` | The running app / the HUD |
| `cls_of(name)` | A class of the game itself (`__main__`) |
| `pressed_entry(app, index)` | The pressed button. None for page turning |
| `spec_cls_name(entry)` / `spec_args(entry)` | The class name / arguments of the button's spec |
| `find_spec_button(buttons, class name)` | The button whose spec has that class name |
| `area_move_options(buttons)` | Pairs of a button and its arguments on the area-move confirmation screen, `[(entry, [target_area_id, mode]), ...]`. `[]` if there are none |
| `conversation_partner(buttons)` | A pair of the conversation partner's id and the `会話を終了する` (end conversation) button. `(None, None)` if it is not a conversation screen |
| `guard_encounter(buttons)` | The `抵抗する！` (resist) button on the screen where guards have found you. None on any other screen |
| `screen.back_button_index(buttons)` | The index of the game's `やめる` (cancel). MOD buttons are excluded |
| `is_facility_screen(buttons)` | Whether it is a facility's choice screen (whether it contains `MOVE_PHASE_CLS`, a button that leaves the facility) |
| `battle_on_screen(app)` | Whether the buttons shown are battle ones. Used to determine whether a battle resumed right after a load |
| `in_battle(app)` | Whether a battle is going on. Besides `battle_on_screen`, it is true when a battle flag is set and there is an enemy. A flag left over without an enemy does not count |
| `choice_key(choices, "売買する")` | The key in a facility's `choices` that matches the source text or the game's translation (such as `Trade` in an English world). None if there is none |
| `choices_painted(app)` | Whether the HUD has finished drawing the current choices. `True` if this cannot be determined |
| `painted_texts(texts)` | A list of the choice texts converted to the strings the game paints on the HUD (with the game's translation applied) |
| `screen_name(app=None)` | The name of the current screen. None if unreadable |
| `on_character_create(app=None)` | Whether it is the character creation screen (`CHARACTER_CREATE_SCREEN`) |
| `right_panel_left_open(app)` / `fold_right_panel(app)` | Whether the right panel is still shown after it is no longer needed / closes the right panel. Called by `choices` ([§3.3.14](choices.md)) |
| `SAFE_CLS` | The class name of a spec that does nothing when pressed |

- In an English world, the keys of a facility's `choices` are also the game's translation. To identify a facility by its choices, use `choice_key` instead of searching for the source-text key directly (the search order is in [§5.17](i18n.md))
- To determine whether it is the character creation screen, call `on_character_create` when you need the result instead of keeping a flag. The back button of this screen does not go through the code that returns to the title (GAME.md [§2.35](../game/world-generation.md#235-character-creation-and-the-image-prompt-prefix)), and the flag is also lost when MODs are re-applied

#### Running on the main thread

A MOD that shows no buttons uses `ui.scheduler`.

```python
schedule = ui.scheduler(ctx, "text expand")
schedule(fn) / schedule(fn, delay=0.5)
```

- Exceptions in `fn` are recorded in the loader's log. The same applies to callbacks of `ui.window_watcher` (which monitors changes in the window size)
- In an environment without Kivy (tests), `fn` runs immediately

#### Areas and facilities

| Function / constant | Return value |
|---|---|
| `current_area(app)` / `world_areas(app)` | The area the protagonist is in / the runtime dict of areas (id → `Area`) |
| `nodes_of(area)` / `facilities_of(node)` | A list of the nodes of an area / a dict of the facilities of a node (id → facility) |
| `area_name(app, area, fallback="", limit=40)` | The area's name. `fallback` if unreadable. Not truncated with `limit=None` |
| `area_size(app, area)` | The scale (such as `village` / `town` / `city`) in lowercase. None if unreadable. The runtime `Area.size` cannot be read (GAME.md [§2.7](../game/world-save.md#27-data-structure-of-the-world)), so use this |
| `current_facility(app)` | The facility the protagonist is in. None if none |
| `find_facility(area, id)` / `find_guild(area)` | A pair of a facility and its node / a pair of the guild and its node. `(None, None)` if there is none |
| `facility_name(app, facility)` / `facility_type_of(facility)` | The name / the type (a guild is `GUILD_FACILITY_TYPE`) |
| `facility_owner(app, facility=None)` | The facility's owner `(id, character)`. `(id, None)` if the character cannot be obtained, `(None, None)` if there is no owner |

- The area for `area_name` / `area_size` can be an object, a dict from the save, or an id
- The facility for `facility_owner` can also be an object, a dict, or an id. If omitted, the facility the protagonist is in

#### Quests and the world

| Function / constant | What it does |
|---|---|
| `quest_ids(app)` / `quest_of(app, id)` | A list of quest ids / a quest |
| `story_quest_of(app, id)` | A story quest. Story quests are in a separate dict and their ids overlap with those of town quests |
| `current_quest_id(app)` | The id of the quest in progress. None if not on a quest |
| `quest_value(quest, name, default)` | Gets one item of a quest |
| `quest_status(quest)` | `config['status']`. None if unreadable. The values are `QUEST_COMPLETED` / `QUEST_INCOMPLETE` |
| `quest_stores(app)` | The two stores that hold quests (`app.world.quests` and the save) |
| `set_quest_value(app, id, name, value, on_error=…)` | Writes to both stores. Returns the number of stores written to |
| `remove_quest(app, id, with_area=True)` | Removes a quest from the world. Returns a list of the names of the stores it was removed from |
| `id_sort_key` | A key for `sorted` that orders ids as numbers. As strings, `"10" < "9"` |
| `world_overview(app, limit=None)` | The text of the world overview. An empty string if absent |

- Write values that must survive a reload with `set_quest_value`. Write values only for the current play to `app.world.quests` alone. Do not write to `world_dict` (GAME.md [§2.9.1](../game/quest.md#291-where-the-data-is))
- `remove_quest` does not remove the quest in progress. It also removes the dungeon's area, but keeps an area that another quest refers to. It does not save, so the change is written at the caller's next save
- `world_overview` does not truncate unless `limit` is passed. The game's prompts also include the full text

#### Money and saving

| Function | What it does |
|---|---|
| `gold_of(app)` / `money(value)` | The money held / a string with thousands separators |
| `set_gold(app, value, on_error=…, refresh=False)` | Writes the money held. Returns the new amount, or None if it could not be written |
| `add_gold(app, change, on_error=…, refresh=False)` | Adds to the money held. The return value is the same as for `set_gold` |
| `refresh_status(app, later=False)` | Repaints the money, age and date on the left of the screen. With `later=True` it always paints on the next frame |
| `saver(ctx, write, tag)` | Returns a function that calls the game's `save_game` once after a short delay |

- Pass `refresh=True` for payments and receipts. Without it, the money on screen keeps showing the old amount
- Do not pass it for an adjustment made before the game itself deducts the charge (a difference in a fare or inn charge). The intermediate amount would be shown briefly

If you change the money held and also update a record in `state/`, do it in the order deduct, record, save.

```python
save_soon = ui.saver(ctx, write, "real estate")   # create one inside apply()
if ui.add_gold(app, -price, on_error=...) is None:
    return False                                  # if the money held could not be written, do not write to the saved data either
bucket["contracts"].append(record); worlds.save(key)
save_soon(app, "sign")                            # calls the game's own save_game once after a short delay
```

- The record is written to a file immediately, but the money is written to the save only at the next save (GAME.md [§2.16](../game/world-save.md#216-saves)). If the game crashes before a save, the record of the purchase remains while the money has not been deducted
- If you changed the money held in code that advances days, wait for that code to finish with `Screen.when_idle` and then call `save_soon`. This avoids saving the state partway through a move or a stay

#### Currency notation

Only `130_` decides the notation, and other MODs refer to the decided notation (GAME.md [§2.29](../game/language.md)).

| Function / constant | What it does |
|---|---|
| `rewrite_coins(text)` | Replaces the original notation in a text with the current one. Convert text generated by the MOD with this function right before showing it |
| `fill_template(template, **values)` | Fills a format string from the settings with values and applies `rewrite_coins`. Names not in `values` are left as they are. For a format without currency, use `frames.safe_format` ([§5.2](frames.md)) |
| `parse_coin(text)` | Gets an amount from a label. Supports both the original `G` and the current notation |
| `currency_names()` | The current `(long form, short form)` |
| `set_currency(long form, short form)` | Sets the notation and returns the resulting pair. A notation that contains the original one (`金ゴールド`) is not adopted, because the string would grow on every conversion |
| `COIN_LONG` / `COIN_SHORT` | The original notation (`ゴールド` (gold) / `G`) |

#### Whether the game is busy

| Function / constant | Return value |
|---|---|
| `busy_flags(app, flags=None, on_quest=False)` | A list of the names of the flags that are `True` among those that indicate processing in progress (`BUSY_FLAGS`: in battle, in conversation and so on). Empty if none is in progress. With `on_quest=True`, adds `ON_QUEST` during a quest |
| `battle_flags(app)` | A list of the names of the battle flags (`BATTLE_FLAGS`) that are `True` |
| `busy_signals(app)` | A list of the reasons the screen does not accept input (`IDLE_SIGNALS`: story text output, disabled choices, a window shown) |
| `shown_windows(app)` | A list of the names of the windows visible on the screen (the game's windows, and the `ModalView` of MODs and confirmation screens). `is_popup_window_opened` does not become `True` for MOD screens and can stay `True` after a window disappears, so use this to determine whether a window is visible |

- `in_shopping` is not in `BUSY_FLAGS`. It does not return to `False` on leaving a shop and also stays in the save (GAME.md [§2.6](../game/ui.md#26-timing-of-interruptions)). Use `busy_signals` to determine whether the trade window is open
- A battle flag can stay `True` after the battle has ended. To determine reliably whether a battle is in progress, also check `app.current_enemy_dict`

#### Characters

| Function / constant | Return value |
|---|---|
| `character_of(app, id)` | The character |
| `character_name(app, id, fallback=…)` | The name. `fallback` if it cannot be obtained. If omitted, returns the id as is (for logs) |
| `player_name(app, fallback="", limit=None)` | The protagonist's name. `fallback` if unreadable |
| `ability_score(character, "dexterity")` | The ability score without modifiers. None if unreadable. The names are in `ABILITY_KEYS`. For a value used in a check, get it with `abilities.score` ([§3.3.27](combat.md#3327-ability-score-modifiers-abilities)), which adds the modifiers |
| `area_history_of(character)` / `area_record(character, area_id)` | A dict of the records per area / the record of that area |
| `visited_area_ids(app)` | A set of the ids (strings) of the areas the protagonist has visited. None if the stay records cannot be read. The presence of a record or of facilities does not tell you (areas never visited have records too, and in a new world the facilities of every town are made at the start) |
| `lawfulness_of(record)` / `lawfulness_by_area(character)` | The lawfulness / `{area id: lawfulness}`. Areas that cannot be read are left out |
| `set_lawfulness(record, value)` | Writes the lawfulness. Use it only on a record whose lawfulness could be read. The item name is `LAWFULNESS_KEY` |

Each MOD decides the lawfulness value at which a character is treated as wanted.
The standard shared between MODs is in the integration API `wanted` ([§3.3.9](crime.md#339-wanted-weight-and-pursuers-wanted)) (lawfulness is in GAME.md [§2.20](../game/crime.md)).

`Portrait` shows a character's portrait outside a conversation, in the same place as the game's conversations.

```python
portrait = ui.Portrait(store, later)     # store: a dict kept in sys. later: a function that runs its argument on the main thread
portrait.show(app, character_id)         # True if shown. False if the game has no function to show it
portrait.shown                           # the id being shown, or None
portrait.hide(app)                       # removes only a portrait shown by show. Does nothing to the screen during a conversation
```

The caller checks whether the image exists and whether a conversation is in progress.

#### The party

| Function | What it does |
|---|---|
| `party_ids(app)` / `party_member_ids(app)` | A list of ids including the protagonist / a list of the companions' ids only |
| `pick_store(app)` | `(name of the source, list of ids)`. Of the candidates for the party list, the one that contains the protagonist is adopted |
| `party_stores(app)` / `store_ids(store)` | All candidates for the party list / the ids in a candidate |
| `drop_from_store(store, id)` | Removes that id from a candidate for the party list |
| `element_id(value)` / `describe_stores(app)` | The id of an element / a string describing the contents of each candidate (for logs) |
| `put_back_party(app, [(id, character)])` | Puts back characters that are not in `app.party`. Returns `(ids put back, ids that could not be obtained)`. The protagonist goes to the front |
| `return_escaped(app)` | Puts back every character who fled a battle and remains in `app.escaped_member_in_battle`. The return value is the same as for `put_back_party` |
| `player_to_front(app)` | Moves the protagonist to the front of `app.party`. `True` if moved |

How the party list works is in GAME.md [§2.8](../game/party.md).

#### Buttons added to the HUD

| Function / constant | What it does |
|---|---|
| `overlay_host(hud)` | Returns the parent widget to which a MOD adds its widgets |
| `make_icon_button(text=, size=, square=, font_name=, pos_hint=)` | Makes one button |
| `popup_button(text, template=None)` | Creates a button with the same appearance as an item's right-click menu |
| `icon_strokes(icon, flipped)` | The line data of a shared icon (`二重山形` double chevron / `山形` chevron / `矢印` arrow / `枠` frame / `さいころ` dice). Empty for an undefined name |
| `paint_icon(button, strokes, attr=, key=, width=, alpha=, log_exc=)` | Draws an icon. Redraws only when its content, position or size has changed |
| `show_widget(widget, visible)` | Shows or hides the widget. While hidden it does not receive touches and passes them to the widgets below. With `block_touch=True`, they are not passed to the widgets below either |
| `clamp_into_window(widget)` | Moves the widget to a position inside the window. Always call it after placing the widget |
| `upx(value)` / `window_size()` | A length multiplied by the game's display scale / the window size |
| `CORNERS` / `AS_TEXT` | The mapping from corner names to `pos_hint` / the setting value for showing a button as text |

```python
host = ui.overlay_host(hud)     # the parent widget to add to. Not the HUD itself
host.add_widget(widget)         # inserted at the front by default, so it is drawn on top
setattr(widget, "_instantale_<mod>_<purpose>", ...)   # use ui.MOD_WIDGET_PREFIX as the prefix
```

- Do not add directly under the HUD. Game code that takes "the first child of the screen" would get a different widget, and moving and equipping items would stop working (GAME.md [§2.3](../game/ui.md#23-steps-for-changing-choices))
- Start the names of attributes you add to widgets with `MOD_WIDGET_PREFIX` (`_instantale_`). `added_by_a_mod(widget)` uses this prefix to identify them. It is a different prefix from `mod_` in the button dict
- Keep an icon used by only one MOD in that MOD's folder, and use `icon_strokes` for the rest

#### One line in a corner of the title screen

```python
ui.on_title_screen(ctx, decorate, key="<MOD folder name>")   # calls decorate(screen) for both the screen shown now and screens built later
ui.corner_label(screen, attr, text, corner="右上", order=0, font_size=14, alpha=0.55)
ui.remove_corner_label(screen, attr)   # removes the line already added when the setting changes to hide it
```

- Use `on_title_screen`. The title screen is already built at injection ([§1.4](architecture.md#14-injection-timing)), so a hook on `__init__` alone does not affect the screen being shown
- `corner_label` stacks the lines of the same corner. The smaller the `order`, the closer to the screen edge (the loader's version display is 0). A line with the same `attr` is replaced
- `title_screens()` returns a list of the title screens now shown, and `font_from(screen)` returns that screen's Japanese font. Kivy's default font has no Japanese glyphs

#### Finding widgets

| Function / constant | What it does |
|---|---|
| `children_of(widget)` | A copy of the list of children, most recently added first |
| `choice_area(app)` | Where to add a widget between the left and right columns of choices, `(parent, left, right, top)`. None if it cannot be obtained |
| `walk_widgets(root, max_depth=None, seen=None, oldest_first=False)` | Traverses depth-first. With `oldest_first=True`, starts from the oldest child. Passing the same `seen` avoids yielding the overlap of two trees twice |
| `is_label(widget, needs=LABEL_ATTRS)` / `is_scroller(widget)` | Whether it is a label / a scrolling panel. They cannot be identified by type (GAME.md [§1.3](../game/recon.md#13-what-the-lists-do-not-show)) |
| `rect_of(widget)` / `same_rect(rect, target, slack, ratio)` | The rectangle / whether two rectangles match within the tolerance |
| `numbers(value, count)` / `close_enough(value, wanted)` | Converts to a tuple of numbers / whether they are nearly equal |
| `reload_image(widget)` | Reloads an image overwritten under the same file name. Without it, Kivy keeps showing the old image |

#### Measuring the size of text

| Function / constant | Return value |
|---|---|
| `text_height(label, text, width=None, *, font_size=None, line_height=None)` | The height of the laid-out text (px) |
| `text_lines(label, text, width=None, *, font_size=None, line_height=None)` | `(number of lines, height of one line)` |
| `LABEL_STYLE_KEYS` | The names of the style attributes copied from the label |

- They measure without modifying a label on screen. None if the text cannot be measured
- The first argument is a label, or a dict with `LABEL_STYLE_KEYS` and `text_size` as keys
- `width` is the wrap width. If omitted, it is the width of the label's `text_size`, and without that there is no wrapping
- The number of lines cannot be read from a label on screen. The label discards lines that do not fit in its box (GAME.md [§2.29](../game/language.md))

#### Design reasons

| Design | Reason |
|---|---|
| `paint` assigns the text to the HUD's `button_texts` and lets the HUD paint it | Painting directly leaves the old value in `button_texts`, and the previous text returns when a screen such as the inventory is closed (VERIFICATION.md [§3.134](../../verification/3.134.md)) |
| The game's translation is applied to the text to paint (`painted_texts`) | Otherwise `次` (next) / `戻る` (back) stay in Japanese under English display (VERIFICATION.md [§3.152](../../verification/3.152.md)) |
| `start_phase` stops the running animation of the waiting dots before starting the phase | `process_choice` also starts the animation, so two would run in parallel and the dots would change faster (GAME.md [§2.4](../game/ui.md#24-the-waiting-display-the--animation)) |
| `when_idle` checks the state once more right before calling `then` | The player can press buttons during the wait. A conversation that starts while the trade window is open could not be closed |
| Booleans are not treated as money or lawfulness | In Python, `True` is treated as the integer 1 |

<!-- ja-source: 0=da39a3ee5e 1=834dab5d75 2:5.1=d6dd8301b6 3:5.1.1=cb8591f2c5 4:5.1.2=72f3c51996 5:5.1.3=9af7579df0 6=0623b54aab 7=8271643465 8=fa6ff5b91e 9=96d3ac626e 10=698b331421 11=8d69a87102 12=8900fb82b7 13=493d5820c2 14=8c04abdf7b 15=0b5ec2768b 16=1c7a12fe7d 17=f095d6b795 18=dc130ca218 19=b8d3b273ee 20=2db7c3138c -->
