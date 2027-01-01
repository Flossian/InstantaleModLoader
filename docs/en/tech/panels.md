# MOD windows

## 3.3.17 Window components (`panels`)

Draws a MOD's window with a black background, a gray-white frame, and the same font as the game's body text.
`open_window` provides the heading, the close button, the background and frame, and the opening sound, and the MOD builds only the body.
To open it from the list at the bottom left ([§3.3.15](hud.md#3315-the-list-at-the-bottom-left-hudicons)), combine it with `panels.Toggle`.

```python
from instantale_modloader import panels

def build(kit):                              # returns the body widget
    card = kit.card()
    card.add_widget(kit.head("Name", sub="caption", badge=("Friendly", (0.4, 0.8, 0.6, 1)), caption="Attitude toward the protagonist"))
    card.add_widget(kit.labeled("Heading", "contents"))
    return kit.flowing([card])

view = panels.open_window(app, "Title", build, subtitle="Current location  …", on_dismiss=fn, log_exc=ctx.log_exc)
```

`subtitle` is a string or a list of `[(text, color or None)]`, and parts without a color are in faint text.
With `subtitle_inline=True` it is shown on the same line, to the right of the heading (the default is the line below).

### Widgets of `kit`

| Function | Contents |
|---|---|
| `kit.label(text, size, color, wrap=True, use_markup=False)` | A text label. The size is `TITLE` 1.5 / `NAME` 1.25 / `BODY` 1.0 / `META` 0.85 / `TICK` 0.75 (the game's body text is 1.0) |
| `kit.line(text, size, color, halign="left", height=None, use_markup=False, fit=False)` | A single line of text. It takes the width of its parent, and text that does not fit is cut with "…" at the end. With `fit=True`, the width follows the text and nothing is cut |
| `kit.rule(color, upright=False)` | A thin separator line. With `upright=True` it is vertical |
| `kit.chip(text, width, height, color)` | A box for a field name. The text is centered on a faint background |
| `kit.text_width(text, size, use_markup=False)` / `kit.line_height(size)` | The width of the text drawn on one line / the height of one line (px) |
| `kit.card()` | A framed card. Widgets added to it are stacked vertically |
| `kit.head(name, sub=caption, badge=(text, color), caption=badge heading, wrap_sub=False)` | The top row of a card. With `wrap_sub=True`, a long `sub` wraps before the badge on the right |
| `kit.labeled(heading, contents, color)` | One line of a faint heading and its contents |
| `kit.gauge(stage names, current position, color, lit=fn)` | A gauge showing stages. Stages for which `lit(i)` returns a truthy value are filled with a darkened color |
| `kit.meter(ratio, color, left=left caption, right=right caption)` | A bar for an amount without stages (such as a deadline) |
| `kit.barred(text widget, color)` | Adds a vertical line on the left edge (quotes, lines of caution) |
| `kit.dated(date, content widget)` | A date of fixed width on the left |
| `kit.section(heading, widgets, text when empty)` | A frame with a heading. The contents scroll |
| `kit.flowing(cards)` | Fills the left column from the top and sends cards that do not fit to the right column. If they do not fit there either, only the right column scrolls |
| `kit.column()` / `kit.stack()` | Containers that stack vertically |
| `kit.scroller(contents)` / `kit.framed(widget)` | A scrolling container / adds a frame |

### Functions of `panels`

| Function | What it does |
|---|---|
| `border(widget)` | Adds only a 2px frame |
| `fill(widget, color)` | Adds only a background fill |
| `press_box(**BoxLayout arguments)` | Returns a `BoxLayout` that can be pressed. Bind `on_press` / `on_release` |
| `image(path, size, nearest=True, tint=None)` | Returns an image widget. An item image is replaced with the image to display through `items.shown_image` before it is loaded. Returns None if the image is not found. With `nearest=False`, scaling is interpolated |
| `has_image(path)` | Whether the image can be found. Looks for a file and in Kivy's search paths (`resource_add_path`) |
| `item_box(path, rarity, size, mark=None)` | A container with the item image over the rarity background (`ui.paint_rarity`). `mark` is the color of an extra frame |
| `cell_px()` | The size of one inventory cell in px. Normally 64, and 48 in a window with an aspect ratio below 1.6 (such as 4:3) |
| `cell_grid(columns, rows, cell size in px, spill_from=None)` | A container for an item grid (`RelativeLayout`). Columns from `spill_from` on are drawn with a darker frame, as columns the game's grid does not have |
| `markup([(text, color or key)], key->color)` | Returns a markup string with a color for each word |
| `hover_tip(kit, widget, function returning text)` | While the mouse cursor is over the widget, shows markup text in a small explanation window. Its width is up to 32% of the screen. It is not shown over a part hidden by scrolling, or while another window is open on top. Calling it again for the same widget replaces the text. The widget holds the function, so a closed window does not stay in memory even if the function refers to it |
| `hide_tip()` | Hides the explanation. Call it when closing or redrawing the window |
| `kinsoku(wrapping Label)` | Wraps without putting punctuation or closing brackets at the start of a line. Not for labels that use markup |
| `settle(view or rebuilt container)` | Finalizes the layout immediately, from the outside in. Only a window that creates its text widgets without `kit` calls it, after `view.open()` and after rebuilding the contents |
| `settle_soon(widget)` | Schedules a single `settle` to run before drawing. The widgets of `kit` call it. It applies only inside a MOD's window (`ModalView`) and does nothing to widgets added to the HUD |
| `measure(text widget)` | Returns the `(width, height)` the text would have when drawn, without drawing it. For a widget whose `text_size` or font size changes after the measurement |
| `draw_now(text widget)` | Draws immediately, cancels the scheduled drawing, and returns `(width, height)`. For text that does not change once the widget is fitted to the drawn size (price tags, scale labels) |
| `measure_text(text, use_markup=False, **Kivy text options)` | Returns the `(width, height)` of the text alone, without creating a widget |
| `flow_split` / `tip_pos` / `drop_choice` / `drop_cell` | Functions that only compute positions and split points. They can be tested without Kivy |
| `touch_pos(touch)` / `hit(widget, position)` | The position of a grabbed touch in the window / whether that position is on the widget |

- Import Kivy only inside functions. Put the calculations for building the contents in functions that do not depend on Kivy so that tests can cover them
- Set `use_markup=True` only on lines that color individual words. If the name of an item or a character contains `[b]` or `[s]`, it is taken as formatting and disappears from the name. To color a line that contains a name, build the string with `panels.markup`
- The gold used for emphasis is `panels.GOLD`. The colors of the grid and of the field name box are `CELL_FILL`, `CELL_LINE`, `CELL_SPILL`, and `CHIP_FILL`
- The MOD decides and passes the colors of stages. Do not add icons; distinguish by text size, color, gauge, and frame

### Dragging and dropping items (`panels.DragDrop`)

```python
mover = panels.DragDrop(kit, ghost=function_that_returns_a_picture, on_press=fn, on_drop=fn, home=("grid",), lit=color)
mover.item(item_dict, original_place, size=…, pos=…)    # a container for an item that can be pressed and dragged (FloatLayout. The MOD adds the picture to it)
mover.zone(name, widget, color=Color_of_frame, lit=color, cells=(columns, rows, px_per_cell))   # a drop zone. Pass cells only for a grid
mover.clear()                                    # call before redrawing. Register the drop zones again at every redraw
mover.close()                                    # call when closing the window
mover.moving                                     # whether a drag is in progress
```

List the names of the drop zones that accept the item in `accepts` of the item dict.
If it is empty, the item can be pressed but not dragged.
For implementation examples, see the workbench of `352_` and the forge of `351_`.

| Operation | What happens |
|---|---|
| Pressed | Calls `on_press(item, original place)`. The window may be redrawn in it |
| Moved 6upx or more | Shows the picture from `ghost(item)` at the touch position and highlights the frames of the drop zones that accept the item in `lit` (gold by default) |
| Released on a drop zone that accepts it | Calls `on_drop(item, original place, name of the drop zone)` |
| Dragged from a drop zone and released outside every drop zone | Calls `on_drop(item, original place, None)`, which means removal |
| Released on a drop zone that does not accept it, dragged from `home` and released outside the drop zones, or released without moving | Nothing is called |

If you also need the cell at the release position, pass `on_drop_at=fn` instead of `on_drop`.
It is called as `fn(item, original place, drop zone or None, cell or None)`.
The cell is `(column, row from the top)`, adjusted so that the item stays inside the drop zone.
The size of the item is `w` and `h` in the dict (1 if absent).
For drop zones not registered as a grid, the cell is None.

### Item details shown under the mouse cursor (`panels.HoverBox`)

```python
hover = panels.HoverBox(make, mover=mover, on_error=fn)   # one per window. Pass the DragDrop as mover to hide the box while dragging
hover.watch()                                    # call when opening the window
hover.add(widget, key, ...)                      # register at every redraw. When the cursor enters the widget, the box returned by make(key, ...) is shown
hover.clear()                                    # call before redrawing. Removes the box and the registrations
hover.close()                                    # call when closing the window
```

The box is shown to the right of the widget with their tops aligned, or to the left if it does not fit.
If `make` returns None, nothing is shown.
An exception in `make` is not propagated: the box is removed and `on_error(exception)` is called.
`panels.item_detail(item)` creates the same detail box as the game's inventory. It returns None if the game does not have that class.
For implementation examples, see the workbench of `352_`.

### A window that opens and closes with each press (`panels.Toggle`)

Holds a single window and closes it when pressed again while open.

```python
view = panels.Toggle(store, log_exc=lambda text: ctx.log_exc("town factions: " + text))

def opener(app, on_dismiss):
    return panels.open_window(app, "Factions and situation", build, on_dismiss=on_dismiss)

hudicons.add(ctx, ICON_KEY, view.on_press(opener), ...)   # on_press(opener) returns fn(app)
view.close()                                             # closes it if open, such as at load time
```

| Argument / method | What it does |
|---|---|
| `Toggle(store, key="view", log_exc=None)` | Holds the open window in `store[key]`. Pass the return value of `state.process_store` ([§5.4](state.md)) as `store`, so that it refers to the same window after re-injection |
| `opener(app, on_dismiss)` | A function defined by the MOD. Opens the window and returns it. Pass `on_dismiss` on to `open_window` as is |
| `toggle(app, opener)` | If open, closes it and returns None. Otherwise opens it and returns the window. It does not open if `app` is None |
| `open(app, opener)` | Closes any remaining window, then opens. None if it could not be opened |
| `close()` | Closes it. True if there was a window to close |
| `current()` | The open window. None if there is none |
| `on_press(opener)` | Returns the `fn(app)` to pass to `hudicons.add`. `fn` calls `toggle` on each press |

- Call it from the main thread
- Failing to open or close does not raise an exception; a one-line string is passed to `log_exc`. It does not include the MOD's name, so prefix it as in the example above. If None, it is recorded in the loader's log
- Even if `on_dismiss` of the previous window is called late after a reopen, the reference to the new window is not discarded

### Design reasons

| Design | Reason |
|---|---|
| The frame is drawn as a filled rectangle for each of the four sides | With Kivy's `Line`, the specified thickness and the px on screen do not match |
| The background is opaque | If it is even slightly transparent, the white text underneath can be read |
| `kit` finalizes the layout before drawing | Otherwise the text is drawn once at a provisional width (100px) and then drawn again |
| `flowing` decides the split position after the heights of all cards are known | The two columns have the same width, so the height does not depend on the column and the split position does not oscillate |
| Only one handler that controls the explanation window is bound to `Window` | On re-injection, the previous generation's handler is removed and a new one is bound |
| `DragDrop` holds a reference to the pressed item until release | Kivy holds the target of a grabbed touch as a weak reference, so after a redraw the release event would not be delivered |

The tests are `test_panels_settle.py`, `test_panels_kinsoku.py`, and `test_panels_parts.py`.

## 3.3.19 The houses and facilities window (`holdings`)

Shows the houses bought (`330_`) and the facilities invested in (`331_`) side by side in one window managed by the loader.
The two MODs pass only the contents of cards, so turning one OFF still leaves the other.
The window is opened from the `家と施設` (houses and facilities) row of the list at the bottom left ([§3.3.15](hud.md#3315-the-list-at-the-bottom-left-hudicons)). The row is shown only while a side is registered and a world is being played.

```python
holdings.provide(ctx, holdings.HOUSES, build, write=write)       # the house side. build(app) -> the dict of a side or None
holdings.provide(ctx, holdings.FACILITIES, build, write=write)   # the facility side
holdings.notify(playthrough=key)     # puts a red dot on the houses and facilities row
holdings.collect(app)                # {side: the dict of the side or None}
holdings.subtitle(model, town_name)    # returns the `[(text, color or None)]` shown in the top part
holdings.remove_all()                # called when removing the loader
```

The dict of a side has the following format.

```python
{"cards": [card], "count": number of buildings, "income": receivable sales or None, "here": [names of the protagonist's buildings in the current town]}
# a card
{"name": name, "where": place, "badge": (text, color stage), "caption": badge heading,
 "meter": {"ratio": ratio, "tone": color stage, "left": left caption, "right": right caption},
 "meter_after": number of rows placed before the bar, "rows": [(heading, contents)], "notes": [text],
 "cautions": [(text, color stage)], "frame": color stage of the frame, "title_tone": color stage of the name}
```

- The color stages are `good`, `fair`, `warn`, `bad`, and `plain`
- The MOD decides the order of the cards (houses by nearest deadline, facilities by how close sales are to the storage cap)
- Amounts may be written with `G`. They are converted with `ui.rewrite_coins` before drawing
- A side whose `build` raises an exception becomes the single line `記録を読めなかった。` (could not read the record), and a WARN is recorded in that MOD's log. The other side is still shown
- The window is view only. Sales cannot be received and rent cannot be paid from it

With both sides, houses are on the left and facilities on the right.
With only one, its cards are laid out in two columns with `kit.flowing`.
The test is `test_holdings.py`.

## 3.3.39 The two-column inventory screen (`twin_windows`)

The screen that shows two inventories side by side is used for shop trade and also by MODs for handing over items (`402_`), storage (`330_`), and the buying of stolen goods (`336_`).
`twin_windows.on` adds a MOD's processing before and after the code that opens this screen, moves an item, or closes the screen.

```python
twin_windows.on(owner, ctx, (twin_windows.OPEN,), before=fn, after=fn, write=write)
twin_windows.on(owner, ctx, (twin_windows.SHOWN,), after=fn, write=write)   # right before the opened screen is first drawn
twin_windows.on(owner, ctx, (twin_windows.MOVE,), before=fn, after=fn, write=write)
twin_windows.on(owner, ctx, (twin_windows.CLOSE, twin_windows.HIDDEN), after=fn, write=write)   # after closing (both with the button and with a press outside the screen)
twin_windows.is_open(app, popup=False)      # whether the two-column screen is visible
```

| Kind | Hooked function | `call.obj` | Attributes added to `call` (obtained before `orig`. None if they cannot be obtained) |
|---|---|---|---|
| `OPEN` | `InstantaleApp.toggle_twin_inventory_window` | app | `left` / `right` (the holders of the inventories on each side), `label_text` (the heading on the left), `situation` (a string for the purpose of the screen. A shop is `"shop"`) |
| `SHOWN` | None. The `OPEN` wrapper monitors the display and calls it | The HUD | Same as `OPEN` |
| `MOVE` | `InventoryItem.change_inventory` | The item widget | `widget` (= `call.obj`), `item` (the item), `old_inventory` / `new_inventory` (the source and destination inventories of the move) |
| `CLOSE` | `InstantaleApp.close_shopping_window_process` | app | |
| `BACKDROP` | `InstanTaleHUD.turnoff_window_visibility` | The HUD | `target` (the display-state dict of the screen to hide), `twin` (whether it is the two-column screen) |
| `HIDDEN` | None. The `BACKDROP` wrapper calls it on the next frame | The HUD | Same as `BACKDROP` |

`call.app` is the app for every kind.
For how to write `before` / `after`, see [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving). `enter` / `leave` are not accepted.

| Purpose | How |
|---|---|
| Show a MOD's screen on top of it | Open it in the `after` of `SHOWN`. In the `after` of `OPEN`, the two-column screen may not be visible yet |
| Detect that it has closed | Register with both `CLOSE` (closed with the button) and `HIDDEN` (closed by a press outside the screen). One alone does not detect every case (GAME.md [§2.13.1.3](../game/shops.md#21313-sold-items-are-regenerated-every-time-a-shop-is-opened)) |
| Synchronize records with items changing hands | Compare `call.old_inventory` and `call.new_inventory` in the `after` of `MOVE` |
| Process items one at a time before they appear on screen | `items.on_sight` ([§3.3.40](items.md)) |

- `SHOWN` does not guarantee that the items have been laid out. It is not called if the HUD cannot be obtained. A MOD that must open its screen reliably also checks `is_open`
- `HIDDEN` is also called when another screen was hidden, as long as the two-column screen is not visible. Distinguish the cases with `call.twin`. It is not called if the app cannot be obtained
- `is_open(app, popup=True)` also returns `True` while the game's flag (`app.is_popup_window_opened`) is `True`. The flag stays `True` after the screen is hidden, until the game's cleanup finishes
- An implementation that cannot be expressed as processing before and after, such as calling `orig` again later (`405_`), is hooked by the MOD itself

### Design reasons

| Design | Reason |
|---|---|
| `SHOWN` monitors changes in the display-state dict (`hud.visible_twin_inventory_data`) and is called once, right before drawing | Checking from the next frame on lets the game's screen be drawn alone first, which causes a visible flicker |
| `HIDDEN` checks the display state on the next frame | Right after hiding, the display-state dict has not been updated yet |
| The notifications of closing are not merged into one kind | When closed with the button, some MODs run their cleanup before `orig` and some after |
| The arguments of `OPEN` are obtained with `frames.arg` | The game's code that opens a shop passes them as keyword arguments (VERIFICATION.md [§3.76](../../verification/3.76.md)) |
| The wrapper is installed where the first MOD to register is applied, not outermost | Installed outermost, it would change the values the probe MODs observe |

The test is `test_window_c8.py`.

## 3.3.52 Opening a companion screen from another MOD (`companions`)

The screens for companions are split across MODs (the card menu and the status in `415_`, transferring items in `402_`).
The MOD that owns a screen registers a function that opens it, so that a button on another screen can open it.

```python
companions.provide(companions.STATUS, owner, ctx, open_fn, ready=None)   # inside apply()
open_fn(app, npc_id) -> bool         # opens the screen. True if it opened
ready(app, npc_id) -> bool           # whether it can open now. If omitted, it is treated as always able to open

companions.available(companions.STATUS, app, npc_id)    # whether it can open now. Used to decide whether to show a button
companions.show(companions.STATUS, app, npc_id)         # opens it. True if it opened
```

| Topic | Screen | Registered by | Opened by |
|---|---|---|---|
| `STATUS` | The companion's status | `415_` | `415_` |
| `TRANSFER` | Transferring items between the protagonist and the companion | `402_` | `415_` |

- Call `show` on the main thread, after closing your own screen
- If a topic has several registrations, `ready` is checked from the newest, and it stops as soon as one opens
- Passing an undefined topic raises `ValueError`, and registering something that is not a function raises `TypeError`
- If a registered function raises an exception, it is treated as not having opened
- `TRANSFER` can also be opened outside a conversation. When the transfer screen closes, the choices from before it was opened come back

The test is `test_companions_dates.py`.

<!-- ja-source: 0=da39a3ee5e 1=52dbd18a9d 2:3.3.17=eebf00a460 3=4e1d7ba3f9 4=ab709d39c1 5=6ea24a3b06 6=3ef634d3f2 7=41b5c271e6 8=e840695c03 9:3.3.19=6cfad2444e 10:3.3.39=9942ef3838 11=4d792d4ad5 12:3.3.52=84a411f5ba -->
