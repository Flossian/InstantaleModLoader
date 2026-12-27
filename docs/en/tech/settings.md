# Settings and settings screens

Declare a MOD's settings in `mod.json`; the values are saved in a file outside the MOD's folder (§3.8).
Settings that cannot be expressed in a one-line input field are edited on a screen bundled with the MOD (§3.12).
A bundled screen is also used when values should differ per world (§3.12.1).

## 3.8 Settings that can be changed from the GUI (`ctx.config`)

Constants declared in `"settings"` of `mod.json` can be changed on the loader's settings screen.
The chosen values are kept when the MOD is updated.

### 3.8.1 How to declare

Leave the constants at the top of the code as they are.
Their values become the defaults.

```text
mods/300_event/mod.json    "settings" declares what can be changed
mods/300_event/event.py    EVENT_MODE = "conversation"   <- the default. Leave it as it is
settings/mod_settings.json only the values that differ from the default
```

```json
"settings": {
  "EVENT_MODE": {"type": "choice", "values": ["conversation", "narration"],
                 "default": "conversation",
                 "label": {"ja": "イベントの出方", "en": "Event style"},
                 "note":  {"ja": "narration は情景描写に一言足すだけ", "en": "..."}},
  "COOLDOWN_VISITS": {"type": "int",   "default": 2, "min": 0, "max": 20},
  "CHANCE_OVERRIDE": {"type": "float", "default": null, "allow_null": true}
}
```

After importing a MOD and before calling `apply()`, the loader writes the chosen values into the module's global variables.
Functions inside `apply()` refer to the constants as global variables, so the new values are used without changing the code.
They are not reflected in a dict or list built from the constants at module top level, so build these inside `apply()`.

| Item of a declaration | Contents |
|---|---|
| `type` | `bool` / `int` / `float` / `str` / `choice` |
| `default` | The same value as the constant in the code (§3.8.3) |
| `values` | The choices of a `choice` |
| `min` / `max` / `allow_null` | The range of a number / whether "unspecified" (null) is allowed |
| `label` / `note` | Display name and description. `{"ja": …, "en": …}` |
| `cost` | How much more the LLM is used when the setting is on (same format as `label`). The settings screen shows it under the description in the warning color. `modtool.cost_line` adds the leading "⚠ Uses the LLM more: ", so write only when it happens, the number of requests, and a rough token count, and do not repeat it in `note` |
| `group` | An optional heading (same format as `label`). Consecutive items with the same heading become one group. In error messages, `config.full_label` shows `heading / name` |
| `value_labels` | Display names for the choices of a `choice`. `{value: display name}`. What is saved is the value, not the display name (converted in both directions with `config.choice_text` / `config.choice_value`). Names for values not among the choices are ignored, and `check_mods.py` reports them |
| `value_images` | Example images for the choices of a `choice`. `{value: image}`. An image is a path relative to the MOD's folder; use `{"ja": …, "en": …}` to separate them by language. The settings screen lines them up under the field and frames the selected value, and clicking an image opens the large one in a separate window. Write the large image (a 1120×630 PNG), and put a reduced one (312×176) in the same place as `<name>_small.png` (tkinter cannot reduce images smoothly). `check_mods.py` reports missing images |

| Situation | Behavior |
|---|---|
| Saving | Only values that differ from the default are written to `settings/mod_settings.json`. Setting a value back to the default removes the entry. Nothing is written under `mods/` |
| An empty field in the GUI | Treated as unspecified for `int` / `float`, and as an empty string for `str` |
| A value that cannot be interpreted | The default is used, and it is logged |
| The code has no constant with the declared name | The value is not written, and a WARN is logged |

Use the value of the game without MODs as the default (90 days on foot, 1000G for a carriage, and so on).
Do not use `-1` to mean "as in the game" (the GUI would not show the actual value).
Express "disabled" by holding the game's original value in the code and not changing an item whose setting equals it (`314_`).

### 3.8.2 Settings that cannot be declared

Do not declare dicts or tuples (in a one-line field, people would have to write JSON by hand).
If the setting affects the player's experience, split it into items of types that can be declared.
For example, split an occurrence rate per facility into `float` settings such as `CHANCE_INN` / `CHANCE_GUILD`, declare them, and build the dict `CHANCE_BY_TYPE` inside `apply()`.

### 3.8.3 Write the default in two places

What is used at runtime is the constant in the code, and what the GUI shows is `"default"` in `mod.json` (the GUI does not import MOD code).
`check_mods.py` reports any difference between the two.

## 3.12 A settings screen bundled with a MOD (`"tool"`)

For settings such as choosing songs from a list or reading a save to choose an NPC, the MOD provides a dedicated screen.
When `"tool"` is declared in `mod.json`, `Settings…` (`設定…`) on the settings screen opens that screen instead of the screen for the declared settings.

```json
"tool": {"entry": "tool.py",
         "label": {"ja": "戦闘BGMを選ぶ", "en": "Choose battle BGM"},
         "note":  {"ja": "…", "en": "…"}}
```

| Item | Contents |
|---|---|
| `entry` | A path relative to the MOD folder. Required (without it the whole declaration is ignored with a WARN) |
| `label` / `note` | Display name and description. If only one language is given, it is used for the other as well |
| Startup | `[sys.executable, <MOD>/tool.py]` is run as a separate process, with the MOD folder as `cwd`. `tool.py` can be an ordinary tkinter script |
| Environment variables passed | `IML_ROOT` (the distribution folder) / `IML_STATE_DIR` / `IML_GAME_DIR` (empty if unset) / `IML_MOD_SETTINGS` (the path of `mod_settings.json`) |
| Together with `"settings"` | Both may be declared. `Settings…` opens the bundled screen, so make the declared settings editable there too |

### Code to put at the top of `tool.py`

```python
MOD_DIR = os.path.dirname(os.path.abspath(__file__))
_IML_ROOT = os.environ.get("IML_ROOT") or ""
for _tools in ([os.path.join(_IML_ROOT, "tools")] if _IML_ROOT else []) + [
        os.path.normpath(os.path.join(MOD_DIR, os.pardir, os.pardir, os.pardir, "tools"))]:
    # add only the first candidate found (inserting both at the front would give the one three levels up, inserted later, priority over IML_ROOT)
    if os.path.isfile(os.path.join(_tools, "modtool.py")):
        if _tools not in sys.path:
            sys.path.insert(0, _tools)
        break

import modtool  # noqa: E402
```

Do not omit the candidate three levels up.
It is used on a direct launch without environment variables (`python runtime/mods/322_battle_bgm/tool.py`) and when there is no `tools\` under `IML_ROOT`.
If an empty `_IML_ROOT` were added as a candidate, it would become the relative path `"tools"`, and modules could be imported from the MOD's own `tools\`.

### Functions of `modtool`

Use `tools\modtool.py` for getting folder locations, reading and writing settings, saving the window position and size, and colors, and do not implement them per screen.
`modtool` holds no state, so pass `MOD_DIR` every time.

| Purpose | Function to call |
|---|---|
| Getting folder locations | `modtool.locate(MOD_DIR)` → `(root, state_dir, game_dir)`. Without environment variables, determined from the location of `MOD_DIR` and `settings/gui.json` |
| Declarations and defaults of settings | `modtool.decls(MOD_DIR)` / `defaults(MOD_DIR)` |
| Reading and writing settings | `modtool.load_settings(root, MOD_DIR)` / `save_settings(root, MOD_DIR, values)`. Does not write to a `mod_settings.json` that exists but cannot be read (so that other MODs' settings are not erased) |
| Restoring and saving the window position and size | `modtool.restore_window(root, MOD_DIR, win)` / `save_window(root, MOD_DIR, win)` |
| Writing JSON | `modtool.write_json(root, path, data)`. The file is not corrupted even if the process terminates during the write |
| Reading JSON | `modtool.read_json(path)`. A missing, broken, or non-dict file gives an empty dict |
| Checking before writing | `modtool.json_unreadable(path)`. Returns `True` if the file exists but cannot be read as a dict. Do not write if it is `True` |
| Colors and fonts | `modtool.setup_theme(win, root)` (returns the `gui` module) / `text_style(theme)` (for `tk.Text`) |
| Saves on disk | `modtool.saves_module(mod_dir=MOD_DIR)` (= `instantale_modloader.saves`. [§5.16](game-data.md#516-saves-and-world_datajson-instantale_modloadersaves)) |
| Folder name under `state\` | `modtool.state_dirname(MOD_DIR)`. The MOD's name without the number |
| Previewing a song | `modtool.preview_bar(parent, pick)`. `pick()` returns `(absolute path, name)`. Plays mp3 and wav. Put only one per window |
| A screen for the declared settings | `modtool.SettingsWindow(MOD_DIR, geometry=, minsize=, subtitle=)`. Add widgets to `win.outer`, create input fields with `win.form(parent, keys)`, and finally call `win.finish(get_values, set_values)` |
| The bottom area (reset to defaults, save, close, unsaved-changes check) | `modtool.SettingsFooter`, created by `win.finish`. Items without an input field on the screen are saved with the values in the file. Add saved data other than settings with `before_save` / `after_save` / `extra_dirty` |
| Input fields, scrolling frame | `modtool.Form(parent, decls, note_of)` / `scrollable(parent)` |
| A tab that shows records in `state\` | `modtool.RecordsPage(notebook, window, state_dir, dirname, describe)` / `state_files(state_dir, dirname)` |
| Checking for unsaved changes before closing or switching | `modtool.close_window(win, root, MOD_DIR, dirty, save)` / `confirm_unsaved(win, dirty, save, question)`. `save()` returns a truthy value if it could save |

### Checking after changing a shared module

After changing `modtool.py` or `instantale_modloader.saves`, actually open every settings screen and take screenshots.

```
python tools/check_tool_screens.py              open and take screenshots (both python and pythonw)
python tools/check_tool_screens.py --window     saving and restoring the window position and size (maximize, close, reopen)
python tools/check_tool_screens.py --only 322   only the MODs whose name contains 322
```

- The tool only judges whether the window opened, did not crash, and has the correct dimensions. Check what is displayed by viewing the screenshots under `out\tool_screens\`
- `tools\tests\` and CI cannot check the launch as a separate process and the behavior under `pythonw`. Under `pythonw`, `sys.stderr` is `None`, so writing to it raises an exception and the process ends without showing anything
- When you add a file to `tools\`, add it to the allowlist in `make_dist.bat` too. Otherwise, only in the distribution zip, pressing `Settings…` does not open a screen

### 3.12.1 Two levels of settings (all worlds and per world)

For settings that should differ per world, keep the declaration (§3.8) and add a "Per World" (`ワールド個別設定`) tab to the bundled screen.

| Level | Scope | Where it is saved |
|---|---|---|
| All-world settings (`一括設定`) | Every world | `settings\mod_settings.json` |
| Per-world settings (`ワールド個別設定`) | That world only | `state\<MOD-specific name>\<world name>.json` ([§3.11](files.md)) |
| Records kept only as long as the save (not settings) | That protagonist in that world only | `state\<MOD-specific name>\<world name×protagonist name>.json` (`state.playthrough_key`. [§5.4](state.md)) |

`tool.py` needs only the code in "Code to put at the top of `tool.py`" and a call to `modtool.world_settings_main(MOD_DIR)`.
The screen is built from `name` / `description` / `settings` of `mod.json` (see `314_area_move_custom` for an implementation example).
While the game is running, `state.WorldSettings` ([§5.4](state.md)) returns the all-world settings overridden with the current world's per-world values.

| What to add | How to implement it |
|---|---|
| A view-only tab | `build_world_settings_window(MOD_DIR, extra_tabs=function)`. `function(tabs, root_dir)` adds the tab (`128_item_image_variety`) |
| A field that edits a one-line value in a table | `build_world_settings_window(MOD_DIR, editors={setting name: function})`. The widget returned by `function(parent, StringVar)` replaces the input field (`345_date_display`) |
| A screen that lays items out in rows and columns | Implement a dedicated screen, and use `modtool` for reading and writing settings and for `Form` (`331_facility_investment`) |

- Write only the items that differ from the all-world settings into the per-world file. If everything is the same, the file is deleted. This way, when the all-world settings change later, items not set per world take the new values
- Identify the world with `state.world_key(app)`. It is neither the folder name nor the file name of the save (GAME.md [§2.7](../game/world-save.md#27-data-structure-of-the-world))
- Do not keep the all-world settings outside the module, such as in an attribute of `sys`. The module is recreated at every injection, and the declared values are written only to the global variables of the new module

The tests are `test_world_settings_tool.py` and `test_modtool.py`.

<!-- ja-source: 0=da39a3ee5e 1=4b27605af5 2:3.8=06ad8f6f39 3:3.8.1=84f1713fc2 4:3.8.2=93eaa74705 5:3.8.3=43aa9c6f66 6:3.12=3944c9d790 7=bdfae438c6 8=bf9444603c 9=674691e56b 10:3.12.1=1f797902da -->
