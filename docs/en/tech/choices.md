# 3.3.14 Choice buttons (`choices`)

A MOD that adds or replaces choice buttons, or shows a dedicated screen, registers with this API.
Do not hook the functions for rebuilding the choices (`refresh_choice_buttons`) or handling a press (`on_button_press`) directly from a MOD (`check_mods.py` reports it as an error).

Buttons are recreated from the MOD's state every time the choices are rebuilt and are not written to the save.
The loader takes care of rebuilding after a load and of saving after a press.

## Usage

```python
from instantale_modloader import choices, ui

screen = ui.Screen(ctx, write, tag="…", mark=MARK)      # MARK is a name unique to the MOD. Start it with `mod_`

def offer(app, view):                                    # buttons to add to the current screen. None if there are none
    if view.partner is None:
        return None
    return [choices.Choice("頼みごとをする", on_press=ask, place=choices.before("ConversationEndManager"))]

def ask(app):
    ...
    return True                                          # if True, the loader calls the game's save

key = choices.provide(ctx, screen, offer=offer)
```

### `choices.provide(ctx, screen, …)`

| Argument | Type | What it does |
|---|---|---|
| `offer` | `fn(app, view) -> [Choice] / None` | Adds buttons to the current screen |
| `claim` | `fn(app, view) -> [Choice] / None` | Makes the choices of the screen only the returned buttons. Buttons of the game and other MODs do not appear |
| `priority` | number | When the `claim` of several MODs returns buttons, the MOD with the larger value is used. If equal, the MOD registered first |
| `screens` | `{名前: fn(app, view, data)}` (`名前` is the name) | MOD-only screens, opened with `open_screen`. Returning None closes the screen |
| `intercept` | `fn(app, entry, button_index)` | Called before any other processing for a press on any button. Returning True does not pass the press to the game and calls the game's save. Use it to refuse a press on a button of the game |
| `refresh` | `fn(app, buttons)` | Only for changing the game's list of choices (`app.buttons`) itself. Do not use it to add a MOD's buttons |
| `after` | `fn(app)` | Called after a rebuild |
| `labels` | list of labels / `fn(app)` | Labels of buttons that an earlier version of the MOD left in the save (buttons matching by prefix are removed) |

If `owner` is omitted, the MOD that calls `provide` becomes the registrant.
The return value is the key of the registration, which you pass to the functions that open a screen.

The old-format `presses` (`{マークの先頭: fn(app, action)}`, where the key is the start of the mark; handles presses of marked buttons) and `trim` (`fn(app, buttons)`; removes buttons, including those of other MODs) log a WARN when used.
They will be removed in v2.0.0 ([§3.9](api-contract.md)).

### `choices.Choice(text, on_press=None, …)`

| Argument | What it does |
|---|---|
| `on_press(app)` | The function called on a press. If None, the press is not passed to the game and nothing happens (with `base`, the press is passed to the game) |
| `place` | `FIRST` / `LAST` (default) / `before(spec のクラス名)` / `after(…)` / `at(n)` (the argument of the first two functions is the class name of a spec) |
| `base` | A button of the game. Its behavior is unchanged and only the label becomes `text` |
| `replace` | If `True`, appears at the position of `base` and the original is not shown. The original stays in the save |
| `marks` | Marks that let other MODs identify the button (`{"mod_…": 値}`, a key and its value) |

### Screens and lists

| Function | What it does |
|---|---|
| `open_screen(app, key, 名前, data)` | Opens a MOD-only screen by its name. `data` is a value that can be converted to JSON. The screen and `data` are kept across saving and loading |
| `close_screen(app, key)` | Closes the screen and goes back to the game's list of choices |
| `opened(app)` | Returns the open MOD-only screen as `{"owner", "name", "data"}` |
| `repaint(app)` | Rebuilds and draws the choices on the next frame. Call it after changing the MOD's state |
| `game_buttons(app)` | The game's list of choices without MOD buttons |
| `ready(app)` | Whether the characters have finished loading. `False` during a load |
| `from_save()` / `refreshing()` / `pressed()` | Information about the call being processed: whether the choices were restored by a load, the `(args, kwargs)` of the rebuild function, and the pressed button. Call them inside a registered function |
| `withdraw(key)` | Removes the registration |

Attributes and methods of `view`: `buttons` / `partner` (the other party of the conversation) / `end_entry` (the button that ends the conversation) / `find(spec のクラス名)` (by spec class name) / `from_save` (whether it is right after a load) / `refreshing` / `listing`.

`view.listing` (`choices.listing()` outside a registered function) is a value for distinguishing two lists whose buttons have the same structure.
It is `"talk"` for the list of people to talk to, `"adventurer"` for the guild's list of adventurers, and None otherwise.
The constants `choices.LISTING_TALK` / `choices.LISTING_ADVENTURER` can be used instead of the strings.

## Constraints

- Do not keep the values that decide whether a button appears only in memory. They are lost on a load, so save them in the data saved per world and protagonist ([§3.11](files.md))
- A button that depends on the conversation partner or party members does not appear during a load. The loader rebuilds after loading has finished, so do not implement waiting in the MOD
- Do not add a MOD's buttons by rewriting the game's list of choices. The label would stay in the save. Use `base` or `replace`
- When the preconditions of a screen are no longer met (the conversation partner is gone, for example), have the `screens` function return None

## Order of calls

1. Remove the MOD buttons added in the previous rebuild and go back to the game's list of choices
2. `refresh` (the MOD registered last goes first)
3. A MOD-only screen → `claim` → `offer`
4. `after` (the MOD registered first goes first)

A press goes `intercept` (the MOD registered last goes first) → `on_press`.

## Design reasons

Refer to this when changing `choices` in the loader.

| Design | Reason |
|---|---|
| Buttons are not saved but recreated at every rebuild | Recording marks and attaching them again after a load failed if a single label on the screen differed. Even when loaded without MODs, buttons left in the save caused a conversation to end partway (VERIFICATION.md [§3.109](../../verification/3.109.md)) |
| MOD buttons are removed from the game's three lists only while saving | Otherwise they are written to the save. Rebuilds are also called from another thread, so it waits up to 2 seconds to acquire the same lock |
| A hook on `load_game_new` is not used to detect a load | It cannot detect a load that began before the wrapper was installed. A load is detected by a rebuild being called before the characters have finished loading |
| After a load, it also waits for the party list to load and rebuilds once (up to 60 seconds) | The party list can be empty for a while after the characters have finished loading, and buttons that depend on party members would not appear |
| A MOD-only screen closes when the game changes the structure of the list of choices | Moving on, for example to the screen for accepting a quest, means the preconditions of the screen are no longer met. The structure is compared only by the sequence of spec class names |
| One rebuild at the end of a reapplication | A rebuild during the reapplication uses the previous generation's registrations |
| A right panel left open is closed after a rebuild | The game does not close the previous screen's right panel when a battle starts (GAME.md [§2.2](../game/ui.md#22-choice-buttons)). This happens whichever MOD started the battle, so the loader closes it in one place |
| Presses of buttons whose registrant is no longer enabled are not passed to the game | Passing a press on the button of a disabled MOD to the game goes back to the original screen |

Tests: `test_choices.py` and `test_check_choice_ways.py`.

<!-- ja-source: 0=da39a3ee5e 1:3.3.14=fa3a4e83aa 2=fb59ac6cb3 3=94f2cb7c1a 4=452aabdd43 5=0adfc2d487 6=f48e79603e 7=673e3a2460 8=5b5052d3ba -->
