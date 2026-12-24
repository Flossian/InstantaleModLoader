# Screen and choices

## 2.1 Threads

`process_choice` is called on the main thread, hands `execute` to another thread and returns at once.

- Operate on the UI and pygame from callbacks of Kivy's `Clock`. Do not operate on them directly from inside `execute`
- Calling `process_choice` from a `Clock` callback follows the same path as a real button press. A MOD does not need to create a thread
- Finish long work synchronously inside `execute`. If you hand it to yet another thread and return from `execute`, the game decides the action is over and accepts input again
- Measuring before and after `process_choice` does not cover the work itself. `process_choice` returns in 2 ms, and `execute` finishes seconds later (VERIFICATION_LOG.md [§2.50](../../verification/2.50.md))

## 2.2 Choice buttons

```python
app.buttons = [{'text': '会話する', 'spec': PhaseSpec('DisplayTalkChoice', [])},
               {'text': '<NPC名>', 'spec': PhaseSpec('ConversationStartManager', ['73'])},
               {'text': '出る',     'spec': PhaseSpec('MovePhaseManager', ['20','134','7'])}]
app.to_display_buttons    # list of strings being displayed
app.display_button_map    # display position -> index into buttons
app.choice_button_page    # current page of the page turner
app.refresh_choice_buttons(reset_page=True)
```

`PhaseSpec(cls_name, args)` is not a manager instance; it holds the class name and arguments used to create one.
When the button is pressed, the game creates an instance with `getattr(__main__, cls_name)(app, *args)` and passes it with the button's string to `app.process_choice(instance, string)`.

- The index of the pressed button is converted to an index into `app.buttons` through `display_button_map`. For a MOD, `ui.pressed_entry` does the same conversion
- One page has 8 slots. When the choices do not fit, the last slot becomes `次` (Next), and that slot of `display_button_map` holds the string `'next'` instead of an index
- `ui.pressed_entry` returns None for a slot whose value in `display_button_map` is not an integer. If a MOD reads `buttons[7]` by the unconverted index, it wrongly handles the page-turning press (VERIFICATION.md [§3.50](../../verification/3.50.md))
- `app.function_correspond_to_input` is the single `PhaseSpec` that runs if free input is sent in the current state. Despite its name, it is not a mapping table
- What the slot for going back to the previous page holds on the second and later pages is not confirmed

### A MOD's buttons

A MOD registers its buttons with the integration API `choices` (TECH.md [§3.3.14](../tech/choices.md)).
If a MOD creates a button itself, it must follow these constraints.

| Constraint | Reason |
| --- | --- |
| Do not write your own class name in a `PhaseSpec`. Use the existing class `JustSetButtonToNormalPhase`, which has no side effects | Buttons are written to the save (`PhaseSpec.to_dict()`). When the game starts without the MOD, that class cannot be obtained from `__main__` |
| Use only a `PhaseSpec` whose argument values you have confirmed by measurement | The game's code runs at the moment of the press, and the MOD's `try` / `except` cannot catch its exceptions. One wrong argument crashes the game with an exception |
| Identify your own button not by its string but by a key starting with `mod_` (a mark) added to the button dictionary (`ui.MARK_PREFIX`) | A game button with the same string is not matched by mistake |

### Only `text` and `spec` are saved

Marks added to the button dictionary are not written to the save.
A button added directly to `app.buttons` is restored by a load without its mark and remains as a dead button that does nothing when pressed.
Buttons registered with `choices` are not written to the save, so they do not have this problem.

To remove dead buttons yourself, use `ui.Screen.prune_stale(buttons, labels)`.
It removes only the buttons that meet all three conditions.

- The text starts with one of your labels
- It has no mark of any MOD (`ui.Screen.marked_by_a_mod`). Checking only for your own mark would delete buttons that other MODs are showing
- The class in `spec` is `JustSetButtonToNormalPhase`

Pass only labels that do not duplicate the string of any other MOD's or the game's buttons.

### The right panel (`hud.right_button_layout`)

When the choices do not fit in the four slots on the left, the right panel is shown.
It occupies the same rectangle as the battle info panel (`hud.top_info_layout_battle`), so if it is still shown when a battle starts, it covers the enemy's HP.

- The HUD's `update_button_texts` shows and hides it. While the HUD's `in_battle` is `True`, it does not change the right panel
- The HUD's `in_battle` is a Kivy property, separate from `app.in_battle`
- On entering battle, the HUD's `in_battle` becomes `True` before the previous screen's right panel is hidden. If there were 5 or more choices just before, the panel stays shown even in a battle started by the game
- To hide it, set the HUD's `in_battle` to `False` temporarily, call `update_button_texts(app, current choices)`, and restore the original value after the call. Setting `app.in_battle` to `False` does not hide it
- When it is hidden, only the panel's `opacity` changes (to 0). The buttons inside (`right_buttons`) stay enabled

`choices` hides it this way every time the choices are rebuilt, so a MOD does not have to handle it (VERIFICATION.md [§3.91](../../verification/3.91.md)).

### Starting the next phase right away

`refresh_choice_buttons` at the end of a phase is called from a worker thread.
The choices are drawn in a later frame.
If you call `process_choice` right after `refresh_choice_buttons`, the delayed drawing draws the previous phase's choices and the right panel stays shown.
Before starting the next phase, wait until `ui.choices_painted(app)` returns `True`.

### Callers of the choice rebuild (`refresh_choice_buttons`)

`refresh_choice_buttons` is sometimes called from inside the game function that builds the screen.
If a MOD hooks that function and rewrites the strings after `orig`, the rebuild runs before the rewrite.

| Situation | Caller | Effect |
|---|---|---|
| The screen for choosing the means of area travel | Inside `AreaMoveCofirmation.update_button_display` | Code that runs before the rebuild runs earlier than the post-processing (after `orig`) of a wrapper that rewrites the strings |
| Arriving at a facility | Inside `MovePhaseManager.move_phase` | What a `move_phase` hook decides after `orig` is not reflected in that rebuild but in the next one |
| A screen restored by a load | Only the rebuild after the load | The functions that build the screen are not called, and the strings are the ones stored in the save. If settings changed after saving, the amounts or days from before the change are shown |

Do not read the original value (such as a fare) back from a string that a MOD rewrote.
After a load, a string rewritten by a MOD is restored in a form that cannot be told from one generated by the game.
Read a value only when the string matches the game's own format (`馬車(1000G)`, Carriage (1000G)).

## 2.3 Steps for changing choices

If any of these three points is missing, the data is updated correctly but the screen does not change.
All of them are implemented in `ui.Screen.apply_buttons` / `paint` / `start_phase`, so do not reimplement them in a MOD.

1. **Call `process_choice`**.
   Rewriting `app.buttons` and calling `refresh_choice_buttons()` does not change the display.
   Make your own phase class that has only `execute(choice_text)` and pass an instance of it (do not write the class name in a `PhaseSpec`)
2. **Do not replace the choices in the same call as the button press**.
   The game draws the choices inside the press handling, so choices replaced before that revert to the old contents.
   Use `Clock.schedule_once(..., 0)` to run it in the next frame
3. **Draw with the HUD's function**.
   `refresh_choice_buttons` only builds `to_display_buttons` and `display_button_map`; `InstanTaleHUD.update_button_texts` draws.
   `app.to_display_buttons` is not observed as a Kivy property, so rewriting it does not trigger drawing.
   Find the HUD by the type `InstanTaleHUD`, not by attribute name (`ui.find_hud`)

### Loading and rebuilding the choices

- A load only restores the choices in `game_variables["buttons"]` and does not rebuild them. A screen that had no choices at the moment of saving still has none after the load, and the game cannot be operated
- A MOD that rewrites the protagonist's current location also writes that location's choices (TECH.md [§5.8](../tech/modfacility.md))
- `refresh_choice_buttons` is also called partway through a load. At that point `world.characters` has 0 people, or the conversation partner is not registered yet. The party list (`app.party`) is empty too
- The protagonist's belongings and `world.quests` have already been restored at that point
- Buttons whose condition depends on characters or companions appear in the rebuild after the load has completed. `choices` runs that rebuild (TECH.md [§3.3.14](../tech/choices.md))
- The game does not save when a MOD's button is pressed. If `on_press` of `choices` returns True, the loader calls the save

### The party panel

Rewriting `app.party` alone does not change the party panel.
`InstantaleApp.update_party_member(dt)` and `InstanTaleHUD.update_party_display(*args)` draw it.
A MOD that added or removed party members calls `ui.Screen.paint_party` last.
If a parting text is shown, call it after the text has been fully displayed.

### Where to read what is shown on screen

| Item | Reference |
| --- | --- |
| Choice text | `hud.buttons[i].text` on the left (`button_layout`) and `hud.right_buttons[i].text` on the right (`right_button_layout`). 4 slots each. Which index goes to which side is not confirmed |
| Whether free input is allowed | `hud.text_send_button.disabled` and `app.text_input_disabled`. Both are `True` on screens with choices only (serving a sentence, signing up at the arena). Starting a conversation with `process_choice` does not reset them, so a MOD that starts one from such a screen resets both first |
| Story text (scene description, LLM response) | `hud.text_display` (`kivy.uix.label.Label`) |

The story text label has `font_size=27`, `line_height=1.8` (Kivy's default is 1.0) and `text_size=[1340.8, None]` (only the width is fixed).
`hud.text_display.text` does not exactly match `hud.display_text`; one contains the start or end of the other.
Do not use an exact match when searching for the label by string.

### Displaying the story text character by character

`InstantaleApp.add_text_display(self, dt, context, index=-1)` adds one character per tick to the story text (rarely 2 to 3).

| Item | Value |
| --- | --- |
| Tick interval | `app.text_speed` seconds. A changed setting takes effect at once |
| Default for Japanese | 0.07 (`scripts.functions:get_default_text_speed_for_language`) |
| Rounding | To frame boundaries (16.7 ms steps at 60 fps). About 20 characters/s at 0.04 and 12 characters/s at 0.08 |
| Maximum | 1 character per frame, or 60 characters/s |

After changing the label's `line_height` or `text`, call `texture_update()` and then `InstanTaleHUD.update_label_height()`.
This function calculates the height of the label.

## 2.4 The waiting display (the "…" animation)

During a long process, the game shows dots in the choice slots and does not accept input.
A MOD shows the same waiting display with `ui.Screen.busy_on` / `busy_off`.

| Element | Value while waiting |
| --- | --- |
| `app.is_button_enabled` | `False` |
| `hud.buttons[i].text` | `.` → `..` → `...` in all slots (about every 0.3 seconds) |
| `hud.text_send_button.disabled` | `True` (`InstanTaleHUD.disable_text_send_button` / `enable_text_send_button`) |
| `app.text_input_disabled` | Does not change. It is not used for the waiting display |
| `app.buttons` | Does not change. Only the display is replaced |

The game's `display_button_load` advances the dot animation.

```text
process_choice(...)                 is_button_enabled = False
display_button_load(dt)  Clock      advance the dots one step, write them to to_display_buttons,
    → update_ui → hud.update_button_texts   draw, and register its next call with the Clock about 0.3 seconds later
    ... (. → .. → ... every 0.3 seconds)
finish_button_load (worker thread)  is_button_enabled = True → refresh_choice_buttons
display_button_load(dt)             is_button_enabled is True, so it draws the current list and does not register the next call (stops)
```

- Each call to `display_button_load` while waiting adds one more event to the `Clock`. They run in parallel, and the dots advance faster. `process_choice` also registers one
- The game itself also registers several `display_button_load` events in one wait through `scripts.functions.button_load`. `152_` reduces them to one (VERIFICATION.md [§3.88](../../verification/3.88.md))
- The dots are written to `to_display_buttons` and stay until the list is rebuilt. The next step is decided from the current string (a string other than dots is followed by `.`)
- To keep the waiting display after a wait ends, set `is_button_enabled` to `False` and set `to_display_buttons` to the dot strings right after the game builds the list (on the worker thread)
- `Clock` removes a one-shot event from the list of `Clock.get_events()` before calling its callback. While `display_button_load` is running, any `display_button_load` in that list is a separately registered one (Kivy 2.3.0)

`busy_on` calls `display_button_load` once, and only if it is not registered with the `Clock`.
`start_phase` unschedules the registered `display_button_load` before starting the next phase.

### Hiding the gap between screens with the waiting display

When a conversation closes, `ConversationEndManager` restores `app.buttons_backup`, so the list of conversation partners is visible for a moment until the next screen opens.
If the waiting display continues until the next screen opens, that list is not shown.

```text
press → busy_on() → close the conversation → wait for in_conversation to become False
     → busy_off(restore=False) → open the next screen
```

With `restore=False`, the original choices are not redrawn.

## 2.6 Timing of interruptions

A MOD starts its own processing only after the post-processing of a move, the end of a quest or the end of a conversation has completed.
`ui.Screen.when_idle` watches `ui.IDLE_SIGNALS` (`is_adding_text` / `is_button_enabled` / `is_popup_window_opened`) and calls the callback once the game accepts input.

- A move is complete when `MovePhaseManager.move_phase` has returned
- The scene description (`llm_manager:narrator`) is called inside `move_phase`. To add text to it, set your own flag in the `move_phase` hook before calling `orig`. If you set it after `orig` returns, it takes effect at the next move
- Use `is_popup_window_opened` to see whether the shopping window is open
- `is_popup_window_opened` does not become `True` for MOD screens and confirmation screens (`ModalView`). It stays `True` if a window disappears without the cleanup ([§2.13.1](shops.md))

### The background image (`location_image`)

`game_variables["location_image"]` holds the full path of the background currently shown.
The functions that change the background (`change_background_image_*`) write it, and `update_ui` later draws it with the HUD's `update_image_source`.

- A load shows this image as it is. A MOD that rewrites the protagonist's current location also rewrites the image path (TECH.md [§5.8](../tech/modfacility.md))
- If you rewrite it only during a save and put it back, the background visibly switches at every save
- In the game's own facilities the image matches the current location. The game does not update this value on entering a MOD's facility (an id starting with `mod:`) (VERIFICATION.md [§3.61](../../verification/3.61.md))

### Who sets and clears the flags

All of them are instance attributes of `app`, stored in `game_variables` of the save and restored by `load_game_new` on a load.
The values do not always represent the state that the names suggest, so check this table before using one in a condition (VERIFICATION_LOG.md [§2.89](../../verification/2.89.md)).

| Flag | Set by | Cleared by | Game processing that reads it as a condition |
|---|---|---|---|
| `in_shopping` | `売買する` (Trade) (`ShoppingStartManagerRemake.shopping_start_method_1`) | Nothing. Once trading has been opened, it stays True even after leaving the shop | None |
| `in_conversation` | Start of a conversation (`ConversationStartManager.conversation_start_method_1`). The value is the partner's id, not a boolean | `ConversationEndManager.finish_conversation`. When a battle starts from a conversation, the game ends the conversation after the battle. After hiring, the conversation continues | Start and end of a conversation, start of free input, closing the trade window, load, `update_ui` |
| `in_action_in_conversation` | `行動` (Action) in a conversation (`toggle_to_action_in_conversation`). This panel has size 0 and is not shown | `finish_conversation` writes False every time | None |
| `in_free_input` | `FreeInputStart.method` | `FreeInputStart.end_process` (`end_process_in_conversation` inside a conversation). It is not cleared during a battle entered from free input | None |
| `in_battle` | `BattleStartManager.start_battle`. The value is a string for the kind of battle, such as `'normal'` | `BattleEndInColosseum`, `BattleEndManager`, `BattleEndInFreeAction`. Some paths do not clear it ([§2.10](battle.md)) | Choosing the music on load, and `update_ui` |
| `in_colosseum_battle` | `ColosseumMatchStart.method` | On a win, `BattleEndInColosseum`. On a retreat it is not cleared, and `107_` clears it | `BattlePhaseManager.check_battle_end` |
| `in_boss_battle` | Not confirmed ([§2.10](battle.md)) | Not confirmed | None outside battle |

- A MOD does not read `in_shopping`. It is not in `ui.BUSY_FLAGS`, and `tools/check_mods.py` reports reading it as an error (TECH.md [§2.3](../tech/workflow.md#23-the-static-check-toolscheck_modspy)). `107_` clears the flag when it is left `True`
- A MOD that uses ids that must not be written to the save also cleans up `in_conversation` (TECH.md [§5.7](../tech/modnpc.md))
- The behavior on the paths where an arrest ends a conversation or free input is not confirmed (VERIFICATION.md [§3.86](../../verification/3.86.md))

## 2.34 The row of icons at the lower left (`icon_button_layout`)

Four of the game's icons line up at the bottom of the ability score panel.
A MOD does not add its icon to this layout directly but registers it in the loader's list (TECH.md [§3.3.15](../tech/hud.md#3315-the-list-at-the-bottom-left-hudicons)).

| No. | Image (`Assets/images/icons/interface/`) | Opens | `pos_hint` |
| --- | --- | --- | --- |
| 0 | `dark_icon_inventory.png` (bag) | Inventory | `{'x': 0.07, 'y': 0.03}` |
| 1 | `dark_icon_book.png` (book) | Settings such as returning to the title | `{'x': 0.30, 'y': 0.03}` |
| 2 | `dark_icon_scroll.png` (parchment) | Character information | `{'x': 0.53, 'y': 0.03}` |
| 3 | `dark_icon_hammer.png` (hammer) | Crafting | `{'x': 0.76, 'y': 0.03}` |

- The container is `InstanTaleHUD.icon_button_layout` (FloatLayout, `size_hint` (1, 1)). Its parent is the ability score panel
- Positions are ratios to the parent and the size is fixed at 40×40. Narrowing the window only shrinks the gaps (51 px at a width of 1980)
- The list of buttons is `icon_buttons`, and their class is `scripts.hud.new_hud:HoverableButton(normal_image, hover_image, click_image, **kwargs)`. The image sets are also in `icon_button_images`
- The press callback is registered per number with `set_icon_button_callback(icon_index, callback)`, and a press calls `InstantaleApp.on_icon_btn_press(icon_index)`
- `HoverableButton` switches to the pressed image. The hover image is switched by the HUD's `on_mouse_pos` for the game's four only, so it does not change on a button added by a MOD

A press plays a sound effect from `Assets/sounds/sounds/ui/常時/` through `app.sound_manager.play_sound_from_src(app, path)`.
Inventory plays `アイコン_鞄.wav`, character information `アイコン_キャラシート.wav` (only when opening), and crafting `アイコン_クラフト.wav`.

## 2.37 Adding and removing the play screen (`hud`)

The play screen is added to `app.root` (a ScreenManager) under the name `hud`.
A new one is created every time a new life starts or a save is loaded.

| How the game returns to the title | The old `hud` |
| --- | --- |
| Return to title in the settings (`return_to_title`), game over | Removed |
| `終わる` (End) in a citizenship epilogue | Not removed |

- When two screens have the same name, `root.current = 'hud'` shows the one added first. If you start another life after an epilogue without closing the game, the previous protagonist's screen is shown. `152_` removes the old `hud` before a start or a load
- The epilogue screen is named `epilogue_screen`. The `hud` is still there, so setting `root.current` back to `'hud'` lets the player continue from the choices before the epilogue
- The press of `終わる` is registered when the game starts, so a hook applied to the function later is not called
- The behavior without any MOD has not been checked (VERIFICATION.md [§3.92](../../verification/3.92.md))

<!-- ja-source: 0=da39a3ee5e 1=f260be6832 2:2.1=7de98c42fd 3:2.2=d811c7c6a8 4=cda3db464e 5=734844e8bc 6=46722d642f 7=5778aa71bb 8=cf47fbc4a8 9:2.3=5a4be185d6 10=f490669eab 11=a19bfb3142 12=1406621673 13=f1c6ebfa43 14:2.4=9ec9373c9f 15=ce659e6e5a 16:2.6=498929bcd7 17=31a1811b5f 18=6ab5dc51c8 19:2.34=f7a792da02 20:2.37=980ee41767 -->
