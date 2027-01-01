# HUD and the character panel

## 3.3.15 The list at the bottom left (`hudicons`)

The game lines up four icons at the bottom edge of the ability score panel (GAME.md [§2.34](../game/ui.md#234-the-row-of-icons-at-the-lower-left-icon_button_layout)).
The loader adds a single button for MODs to their right, and pressing it opens a list of MOD images and names.
A MOD registers a row in this list.

### Where to place the button that opens a screen

| What it shows | Where to place it | Example |
|---|---|---|
| A screen of information that a MOD manages on its own (a situation referred to at any time) | Only a row of this list | Events in each place in `338_`, reputation in `317_` |
| A feature that shows the game's display again or enlarges it | Next to that display | The button in `113_` that widens the story text panel |
| An operation on what is currently shown | Next to that display | Regenerating the portrait in `335_` |
| A screen related to a specific facility or phase | The choices of that facility or phase ([§3.3.14](choices.md)) | The colosseum in `334_` |

### Usage

```python
hudicons.add(ctx, key, on_press, strokes=None, images=None, order=0, write=None, label=None, visible=None)
hudicons.notify(key, on=True, playthrough=None)   # set or clear the mark that shows there is an unread notification
hudicons.withdraw(key)                            # remove the registration of the row and its mark
```

| Argument of `add` | Contents |
|---|---|
| `key` | The name of the registration. Registering the same `key` replaces the earlier registration and keeps its mark |
| `on_press(app)` | The function called when the row is pressed. It is called after the list is closed and the mark is cleared. The MOD decides the sound effect after the press |
| `images` | Image paths of `(normal, on hover, when pressed)`. The first is shown at the head of the row, at the same size as the game's icons |
| `label` | The name of the row. `key` if absent |
| `order` | The order of rows. Smaller is higher; if equal, `key` order |
| `visible(app)` | The row is not shown while this returns a falsy value. It is called when the button is arranged and when the list is opened |
| `strokes` | An argument of an old format. Not shown in the row |

- Pass a translated name as a function (`label=lambda: t(TITLE)`). The function is called each time the list is opened, so the name is in the language at that time ([§5.17](i18n.md)). A string is fixed to the language at the time of `apply()`. If the function raises an exception, the last string obtained (empty if none) is shown
- `notify` may be called from a background thread. While there is a mark, a red dot appears on the button for MODs and on the row. Pressing the row clears it
- Pass `playthrough=state.playthrough_key(app)` to `notify`. The dot then appears only while that playthrough is being played. If omitted, it appears in every playthrough, so world A's notification shows up in world B
- Match images to the art style of the game's icons: 32x32 colored pixel art with muted colors and dark borders, a white border on hover, and a white silhouette when pressed. The list rows show them at 26 px on a 1280-wide screen, so draw the subject about 28 pixels across and do not rely on thin lines. Black-and-white line art does not match the style of the game's icons. The tool that generates the images is `tools\draw_hud_icons.py`

The following functions are mainly for the loader and tests.

| Function | What it does |
|---|---|
| `settle()` | Removes the registrations of generations that are no longer valid and rearranges the icons. The loader calls it at the end of injection |
| `remove_all()` | Removes all registrations, marks, buttons, and handlers, and returns the game's four icons to their places. Called when the loader is removed |
| `menu_entries(app=None)` | Returns the registrations shown in the list, in display order. Contains only registrations of a valid generation whose `visible` evaluates to true |
| `label_text(entry)` | Returns the name of the row. If `label` is a function, it is called each time |
| `positions(left, count, layout_width, icon_width)` | Returns the x ratios for equal spacing |

### Design reasons

| Design | Reason |
|---|---|
| One button regardless of the number of MODs | With one button per MOD, the button rectangles overlap at the 6th at 1280x720 |
| `settle()` is called at the end of injection | When every registered MOD is turned OFF, `add` is never called, and a button that opens nothing and four shifted icons would remain |
| The gaps between the visible parts of the images (opaque pixels bright enough to be distinguished from the dark background) are made equal, measured only on the normal images | Measuring hover images would make the arrangement change with the mouse position |
| Positions are recomputed each time the width of the icon row changes | Icon sizes are fixed in px, and positions are ratios |
| After a HUD repaint, it rearranges only when something that affects the arrangement changed | `update_button_texts` is called about every 0.3 seconds |
| Only one binding to the window and to the icon row, with those of earlier generations removed | Otherwise the earlier generation's processing keeps running after re-injection |
| The loader notifies the MOD button of the hover state | The game's HUD notifies only the game's own four icons (GAME.md [§2.34](../game/ui.md#234-the-row-of-icons-at-the-lower-left-icon_button_layout)) |
| The list is shown in a transparent `ModalView`, and ESC is handled in `on_keyboard` | Neither presses nor ESC are passed to the game's screen underneath. A `ModalView` with `auto_dismiss=False` does not handle ESC (Kivy 2.3.0) |
| The position of the dot is computed from `x + width` / `y + height` | Inside the change notification of `pos`, `right` / `top` return the values before the move (VERIFICATION.md [§3.99](../../verification/3.99.md)) |

The tests are `test_hudicons.py` and `test_town_incidents.py` (the spacing ratios).

## 3.3.37 Processing after the HUD is repainted (`hud`)

Runs a MOD's processing after the story text or choices are repainted, and after the character panel is opened or closed.
`hud` easily collides with variable names, so import it under another name.

```python
from instantale_modloader import hud as hud_window

hud_window.on(owner, ctx, (hud_window.TEXT, hud_window.BUTTONS), after=fn, write=write)   # after the story text and choices are painted
hud_window.on(owner, ctx, (hud_window.SHEET,), after=fn, write=write)                    # after the character panel is opened or closed
hud_window.settle_text(hud, write=write)     # on the next frame, has the game's own function recalculate the height of the story text
hud_window.sheet_open(hud)                   # True if the character panel is open
```

| Kind | Hooked function | `call.value` |
|---|---|---|
| `TEXT` | `InstanTaleHUD.update_display_text(self, instance, value)` | The story text |
| `BUTTONS` | `InstanTaleHUD.update_button_texts(self, instance, value)` | A list of the choice texts |
| `SHEET` | `InstanTaleHUD.toggle_character_sheet_visibility` | None |

`call.obj` is the HUD, `call.app` is the running app, and `call.instance` is the argument `instance` (None for `SHEET`).
For how to write `before` / `after`, see [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving).
`enter` / `leave` are not accepted.

- `TEXT` is called each time one character of the story text is shown. Do not register expensive processing
- Call `settle_text` after changing the line spacing, wrap width, or story text. Calling `update_label_height` directly from a MOD adds a calculation at every character, and calling `texture_update()` regenerates the label's texture at every character ([§6.2](../TECH.md#62-the-games-screens-and-choices), GAME.md [§2.3](../game/ui.md#23-steps-for-changing-choices))
- Reservations by `settle_text` for the same HUD are merged into one, whichever MOD made them. It returns `True` when reserved and `False` when merged into an existing reservation. If a reservation has not run after one second (`hud.SETTLE_STALE_SECONDS`), the next call makes a new one. In an environment without Kivy it runs immediately
- An implementation that cannot be expressed as processing before and after, such as returning without calling `orig`, is hooked by the MOD itself (the cutoff of `118_`)

The wrapper is installed when the first MOD to register is applied, not outermost.
If it were outermost, the cleanup that `118_` stops would run at every character even while the text is being cut off.

The test is `test_window_c6.py`.

## 3.3.38 Rewriting the ability score panel (`status_text`)

The ability score panel on the left of the screen is one string separated by line breaks, which the game passes to `InstanTaleHUD.update_status_texts(self, instance, value)` to paint (GAME.md [§2.29](../game/language.md)).
A MOD registers a function that takes the string and returns the rewritten string.

```python
status_text.on(owner, ctx, fn, order=0, after=None, write=write)    # inside apply()
fn(text, app) -> None    # no change (the same string is passed to the next MOD)
             -> str      # replace it with this string (this string is passed to the next MOD)
after(call)              # called after painting
status_text.repaint(app)     # repaint with the current status_texts (applies all the rewrites)
status_text.off(owner)
```

| `call` of `after` | Contents |
|---|---|
| `call.obj` / `call.app` | The HUD / the running app |
| `call.value` | The original string the game passed |
| `call.text` | The string after every `fn` has been applied |
| `call.status_label` | The label of the ability score panel. None if it cannot be obtained |
| `call.result` | The return value of `orig` |

- `fn` runs in ascending `order`. With the same `order`, the newest registration comes first. `after` runs in the reverse order
- A `value` that is not a string (such as a call before the screen is built) is also passed to `fn`. Check the type in `fn`
- The game repaints only when the string of the panel changes (GAME.md [§2.13](../game/items.md#213-inventory-grid)). When only the return value of `fn` changes, as with equipment or days, call `repaint(app)`. It returns `True` if it repainted, and does nothing if the HUD or the string cannot be obtained
- Exceptions in `fn` and `after` are logged, and processing continues as if that MOD had done nothing
- If the label still holds the original string after `orig`, the loader assigns the rewritten string to the label directly. This covers game builds that do not use `value`

The wrapper is installed at the same position as that of `hud`.
The test is `test_window_c6.py`.

## 3.3.43 Entries in the boxes of the character panel (`sheet_text`)

Adds a MOD's lines to the skill box and the health status box of the character panel.
`121_` draws the boxes, and if `121_` is not enabled the entries appear nowhere (the game without MODs has no skill box).
This API only manages the list of registrations and hooks nothing.

```python
sheet_text.on(owner, ctx, fn, section=sheet_text.SKILLS, order=0, write=write)    # inside apply()
fn(app, character) -> None             # shows nothing
                   -> an entry / [entry, …]
# entry = {"line": "格闘 ★1(21/60)",
#          "detail": {"name": "格闘の熟練 ★1", "effects": ["素手の攻撃 +33", …], "text": "the description text"}}
rows = sheet_text.entries(app, character, sheet_text.SKILLS)    # called by the drawing side. [{"owner", "line", "detail"}, …]
sheet_text.off(owner)                                           # SKILLS if section is omitted
```

| Box | What to register |
|---|---|
| `SKILLS` | Lines shown after the skill names |
| `STATUS` | Good effects currently active. Several effects are shown on one line, so `line` is only the name of the effect, and values and descriptions go in `detail` |

| Key of an entry | Contents |
|---|---|
| `line` | The one line to add to the box. If empty, the whole entry is ignored |
| `detail` | The description shown on hover, `{"name", "effects", "text"}`. May be omitted |
| `detail["effects"]` | The effect lines. A string, or a dict of `{"text", "condition", "tone", "bullet"}`. An effect without `text` is excluded |

- `character` is the character shown on the panel, not necessarily the protagonist. Return None for characters for which nothing is to be shown
- The order is ascending `order`, and with the same `order`, the oldest registration first
- Passing an undefined box, an `fn` that is not a function, or an `order` that is not a number raises an exception at registration (`ValueError` for the box, `TypeError` for the others)
- If `fn` raises an exception, processing continues as if that MOD had no entries. The WARN is logged only once per registrant (`owner`)
- Do not register ailments in `STATUS`. `121_` gets them from `Character.status`, separates good effects from bad ones with `battle_effects.boons`, and shows them

`sheet_text` also has the names and the reading of injuries used by the MODs that show a character's condition (`121_`, `415_`).

| Function | Returns |
|---|---|
| `injured_parts(character.body_parts)` | The injured parts, `[(part, stage, severity of the injury), …]` |
| `part_name(part)` / `stage_name(part, stage)` | The display name of the part / stage |
| `ability_name(ability)` / `element_name(element)` | The display name of the ability score / skill element |

- Display names are in the language of the screen. A value not in the tables is returned as passed

The tests are `test_sheet_text.py` (registration) and `test_ui_character_sheet.py` (the drawing side).

<!-- ja-source: 0=da39a3ee5e 1=cc462e4653 2:3.3.15=b28e73e0ba 3=c29e9e3fd4 4=0ea81471fa 5=86a5f6637b 6:3.3.37=1389f56bff 7:3.3.38=e16c20e28b 8:3.3.43=4a71e0f7e7 -->
