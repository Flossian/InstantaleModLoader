# 3.9 The loader API contract (`"api"`)

In `"api"` of `mod.json`, write the loader API number that the MOD assumes.
A MOD whose number is outside the range the loader supports is excluded before its code is loaded.
This number guarantees compatibility only for the APIs whose usage is written in TECH.

## Values of `"api"` and their behavior

| Condition | Behavior |
|---|---|
| `"api"` is not written | Treated as `1` (`DEFAULT_API`) |
| Greater than the loader's `API` | Not loaded. The result is `api-too-new` |
| Less than the loader's `MIN_API` | Not loaded. The result is `api-too-old` |
| Referring to the loader's number from a MOD | `ctx.api` (when a backward-compatibility branch is needed) |

`API` is raised only for changes that break compatibility.
The distribution's version `__version__` is a separate number, and MODs do not necessarily stop working when it goes up.

| Changes that raise `API` | Changes that do not |
|---|---|
| Deleting or renaming a member of `ctx` | Adding a member to `ctx` |
| Changing the order or meaning of arguments | Adding an optional keyword argument |
| Changing a default value (such as `alias_scan` / `required`) | Changing the log format and internal refactoring |
| Changing how the key of `on_ready` is decided | Updating only `__version__` |
| Changing the arguments of `ui.Screen` | Adding functions and classes to loader modules (`ui` / `frames` / `state` and so on) |
| | Fixing incorrect behavior |
| | Adding an integration API (a new module, or a function, a kind constant, or an optional keyword argument in an existing one) |

## The range of guaranteed compatibility

External MODs may use the following four kinds.

| Range | Section |
|---|---|
| The `ctx` passed to `apply(ctx)` | [§3.1](mod-basics.md) / [§3.6](lifecycle.md#36-one-time-initialization-ctxon_ready) / [§3.8](settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig) / [§3.11](files.md) |
| The keys of `mod.json` | [§3.1](mod-basics.md) / [§3.2](load-order.md#32-application-order) / [§3.8](settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig) / §3.9 / [§3.12](settings.md#312-a-settings-screen-bundled-with-a-mod-tool) |
| Shared modules: `ui` / `frames` / `llm` / `state` / `jobs` / `modnpc` / `modfacility` / `prices` / `sounds` / `imagegen` / `npcs` / `saves` / `facts` | [§5](../TECH.md#5-shared-parts) |
| Integration APIs whose usage is written (listed below) | [§3.2.3](shared-code.md) / [§3.3](load-order.md#33-when-several-mods-modify-the-same-processing) |

The integration APIs:

- Battles, items, prices: `battles` / `battle_effects` / `combat` / `defeat` / `abilities` / `equipment` / `items` / `prices` / `value_limits`
- Conversations and characters: `talks` / `talk_affinity` / `talk_summary` / `expressions` / `npcs` / `outfits` / `absences` / `bonds` / `showdown`
- Quests: `board` / `quest_bands` / `quest_claims` / `quest_clients` / `quest_ends` / `quest_generation`
- Towns, shops, inns, crime: `arrivals` / `approach` / `town_events` / `factions` / `rumors` / `shopping` / `shop_lineup` / `shop_info` / `stays` / `holdings` / `wanted` / `guards` / `confinement` / `crimes`
- Screens: `choices` / `panels` / `hud` / `hudicons` / `sheet_text` / `status_text` / `twin_windows` / `companions`
- Events, saves, strings: `durations` / `dates` / `loads` / `saving` / `saves` / `save_lookup` / `ids` / `text_filters`
- LLM: `on_request` / `send_targets` / `edit_turn` / `extend_structure` of `llm`
- Memory: `objects` of `gctuning`

Everything else is internal and is changed without notice.
That includes names starting with `_`, and the functions of `recon.py` and `patch_registry.py` (for investigation).

## Things to be removed in the next API (v2.0.0)

An API with guaranteed compatibility is not removed right away even if the bundled MODs no longer use it.
A replacement is provided and migration is encouraged, and removals are gathered into v2.0.0, which raises `API`.
When v2.0.0 is made, the APIs in the following table are removed and `MIN_API` is raised.

| To be removed | Replacement | Behavior until removal |
|---|---|---|
| `ui.refresh_choices_after_load(ctx, write, tries, interval)` | `choices.provide` ([§3.3.14](choices.md)) | Works as before. Logs a WARN at every call. The test is `test_ui_after_load.py` |
| `choices.provide(presses=...)` (dispatches button presses by the prefix of the mark's key), and the function that carries marks over (`record_marks` / `restore_marks`) | `offer` / `screens` / `claim` and `on_press` of `choices.Choice` ([§3.3.14](choices.md)) | Works as before. Logs a WARN at every registration that passes `presses=`. `check_mods.py` reports it as a `note` ([§2.3](workflow.md#23-the-static-check-toolscheck_modspy)) |
| `choices.provide(trim=...)` (removes buttons from the list of choices after the `refresh` of all MODs) | `claim` (makes the choices on the screen only your own buttons) | Same as above |
| `ui.Screen.prune_stale(buttons, labels)` (removes your own buttons that lost their mark) | `choices.provide(labels=...)` | Works as before |
| `modfacility.maintain_buttons(app)` / `modfacility.press(app, index)` (the MOD itself builds a facility's choices and handles presses) | The integration API builds the facility's choices at every rebuild of the choices ([§5.8](modfacility.md)) | Calling them immediately rebuilds the choices or handles the press |
| `llm.text_limit(local_chars, path)` / `llm.runs_bundled_llm(path)` (truncate text only when the bundled llama.cpp is used) | Pass the text without truncating it. It fits in the context length of 16384 of the bundled llama.cpp ([§5.3](llm.md#53-the-shared-llm-module-llm)) | Works as before |
| `--worlds` of `tools\rebalance_saved_bgm.py` (specifies the `worlds` folder that contains `world_data.json`) | `--saves` (it writes to `savedata.json` of the save) | Treated as if the `saves` folder in the same parent folder were specified, and shows a WARN. The test is `test_rebalance_saved_bgm.py` |
| `ui.language()` (returns ja for every language other than en) | `i18n.locale()` for the screen language, `i18n.context().world` for the language of strings written to the save or the world's data ([§5.17](i18n.md)) | Works as before. Logs one WARN per MOD. The test is `test_i18n.py` |
| `battle_effects.language()` (returns the same value as `ui.language`) | Same as above | Same as above |

The WARNs other than that of `--worlds` go to `modloader.log`, with the name of the calling MOD and the replacement to move to.

## Things to be changed in the next API (v2.0.0)

Changing a default value or behavior also changes how MODs that have not been modified behave, so these changes are also gathered into v2.0.0.

| What changes | Now | In v2.0.0 | What to do until v2.0.0 |
|---|---|---|---|
| The default of `safe` in `ctx.wrap` | `False`. An exception raised in a hook propagates to the game | `True`. An exception raised in a hook does not propagate to the game. Specify `safe=False` for a wrapper whose exceptions should propagate | Specify `safe=True` for each wrapper ([§3.1.5](mod-basics.md#315-the-fallback-of-safetrue)) |

As the default, it makes exceptions harder to notice, so it is introduced together with a feature that shows them in the game's story text in debug mode.

## Design reasons

| Design | Reason |
|---|---|
| The range of guaranteed compatibility is defined in writing | Without it, the loader's author changes something as an internal change, and MODs that were using it stop working |
| MODs declare the loader API number but not the game's version | The game's version cannot be obtained reliably, and whether the targets a MOD depends on exist can be determined at run time (`UNRESOLVED`). The loader API number can be obtained reliably, and a change in meaning, such as a changed default, cannot be detected with `hasattr` |

<!-- ja-source: 0=da39a3ee5e 1:3.9=8f8a703c31 2=0180384986 3=19edf47fd5 4=a32908b38f 5=9cf34e8da1 6=819149d2c3 -->
