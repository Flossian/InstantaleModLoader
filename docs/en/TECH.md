# TECH: MOD Development Reference

How this loader injects Python from outside into Instantale (Epic version / Nuitka standalone / CPython 3.10) and hooks functions of the running game, and how to implement MODs.

## 0. Related documents

| What you want to know | Document |
|---|---|
| The game's internal specifications | [GAME.md](GAME.md) |
| Installation and usage | [README.md](README.md) |
| Requesting that your MOD be bundled | [CONTRIBUTING.md](CONTRIBUTING.md) |
| What the bundled MODs do | [MODS.md](MODS.md) (one by one), [MODLIST.md](MODLIST.md) (quick list) |
| Scope and results of verification | [VERIFICATION.md](../VERIFICATION.md), [VERIFICATION_LOG.md](../VERIFICATION_LOG.md) (Japanese only) |
| Structure of the documents and writing rules | [§2.7](tech/mod-docs.md) |

### Look up by task

| What you want to do | Where to read |
|---|---|
| Write a MOD for the first time | §3.0 → [§3.1](tech/mod-basics.md) → §6 |
| Find a MOD that uses the same technique | §7 |
| Run code before or after a game function | [§3.1.4](tech/mod-basics.md#314-arguments-of-ctxpatch--ctxwrap), [§3.1.5](tech/mod-basics.md#315-the-fallback-of-safetrue), and [§3.3.1](tech/load-order.md#331-when-two-mods-write-the-same-value) when several MODs overlap |
| Hook a function in a module that is not imported yet | [§3.4](tech/lifecycle.md#34-waiting-for-targets-that-do-not-exist-yet-deferral-and-reapplication) |
| Initialize only once, or start monitoring | [§3.6](tech/lifecycle.md#36-one-time-initialization-ctxon_ready) |
| Add a choice button | [§3.3.14](tech/choices.md) |
| Work with screens, conversations, narration and the waiting indicator | [§5.1](tech/ui.md#51-shared-module-for-screens-and-conversations-ui) |
| Read values safely from arguments and frames | [§5.2](tech/frames.md) |
| Open a window | [§3.3.17](tech/panels.md#3317-window-components-panels) |
| Add to the HUD icons or the character panel | [§3.3.15](tech/hud.md#3315-the-list-at-the-bottom-left-hudicons), [§3.3.43](tech/hud.md#3343-entries-in-the-boxes-of-the-character-panel-sheet_text) |
| Call the LLM, rewrite requests | [§5.3](tech/llm.md#53-the-shared-llm-module-llm), [§3.3.42](tech/llm.md#3342-rewriting-requests-llmon_request) |
| Rewrite the game's prompts | [§5.18](tech/prompts.md) |
| Save values per world and protagonist | [§5.4](tech/state.md) |
| Change prices, durations, abilities or combat numbers | [§3.3.4](tech/prices.md#334-inn-prices-inn_room-of-prices), [§3.3.2](tech/durations.md#332-durations-the-game-decides-durations), [§3.3.27](tech/combat.md#3327-ability-score-modifiers-abilities), [§3.3.28](tech/combat.md#3328-battle-effects-battle_effects) |
| Add NPCs or facilities to the world | [§5.7](tech/modnpc.md), [§5.8](tech/modfacility.md) |
| Bring a character living in the world as an enemy | [§3.3.50](tech/people.md#3350-running-a-showdown-showdown) |
| Add or restrict quests | [§3.3.12](tech/quests.md#3312-quests-not-shown-on-the-board-and-additional-quest-information-board), [§3.3.30](tech/quests.md#3330-adding-instructions-to-quest-generation-and-replacing-the-difficulty-quest_generation) |
| Run code when items are generated, read and write item attributes, hand items between characters | [§3.3.40](tech/items.md) |
| Use or discard items, change equipment | [§3.3.54](tech/item-use.md), [§3.3.6](tech/equipment.md) |
| Run code on load, date change, save, battle and conversation events | [§3.3.21](tech/loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving), [§3.3.33](tech/battle.md#3333-hooks-on-battle-events-battles), [§3.3.36](tech/talk.md#3336-adding-processing-before-and-after-conversation-events-talks) |
| Let players change settings | [§3.8](tech/settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig), and [§3.12](tech/settings.md#312-a-settings-screen-bundled-with-a-mod-tool) if you need a screen |
| Localize displayed text | [§5.17](tech/i18n.md) |
| Generate images, change expressions or outfits | [§5.11](tech/images.md#511-image-generation-imagegen), [§3.3.29](tech/images.md#3329-expressions-of-conversation-portraits-expressions), [§3.3.46](tech/images.md#3346-outfits-per-situation-outfits) |
| Commands for checking and injecting | [§2.1](tech/workflow.md#21-steps), [§2.3](tech/workflow.md#23-the-static-check-toolscheck_modspy) |

## 3.0 Making your first MOD

### Step 1. Get the target names

Do not guess the name of the function to hook. Look it up in the lists dumped from the running game.
Start the game from `InstantaleModLoader.bat` and inject; the bundled `000_recon` writes to `out/recon/`.

| File | Contents |
|---|---|
| `targets.txt` | List in the form `module:qualname(signature)`. About 1,600 entries. This is the one you normally use |
| `game_modules.txt` | Every attribute of the game's modules. Use it in place of the source code |
| `modules.json` | Machine-readable list |
| `build.json` | Which build was dumped |

What does not appear in the list (such as nested functions), and how old dumps are kept when the game updates, is in GAME.md [§1](GAME.md#1-investigation-and-versions).

### Step 2. Copy the template

```powershell
xcopy /e /i runtime\mods\_template runtime\mods\900_my_mod
```

- Folders starting with `_` are not loaded. A copy whose name does not start with `_` is recognized as a MOD
- `900` to `999` is the range for MODs in development. They are loaded only when named in the order file and `Run` → `Debug Mode` is on in the GUI. Copy `load_order.json` to `load_order.local.json` and add the name to its `"order"` ([§2.6](tech/workflow.md#26-mods-under-development-the-900-range)). Do not edit `load_order.json`; it is the shipped configuration
- If you write on-screen text or prompts in English or another language, add `"source_lang": "en"` to `mod.json` ([§5.17](tech/i18n.md))

### Step 3. Pick a target and hook it

```powershell
findstr /i "employ_price" out\recon\targets.txt
```

Specify the part before `(` in the matching line (`module:qualname`) in `@ctx.wrap`.

```text
scripts.functions:get_npc_employ_price(npc_difficulty_level)
        ↓
@ctx.wrap("scripts.functions:get_npc_employ_price")
```

In the first version, only write logs, and confirm that the function is called when you expect and which arguments it receives.
If you do not know what to search for, look through the attributes of each module in `game_modules.txt`.

### Step 4. Check it

```powershell
python -m compileall -q runtime
python tools\check_mods.py
```

Fix every `MISMATCH`.
Wrong target names and settings are valid syntax, so `compileall` cannot find them ([§2.3](tech/workflow.md#23-the-static-check-toolscheck_modspy)).

### Step 5. Inject and confirm

```powershell
python tools\injector.py       # ゲームが起動している状態で
type out\status.json           # mods[フォルダ名] が "ok" か
type out\modloader.log         # applied / wrapped の行、失敗のトレースバック
```

After a fix, run `injector.py` again.
The game can stay open ([§2.2](tech/workflow.md#22-the-edit-loop)).

### Troubleshooting

| Symptom | Where to look |
|---|---|
| Not listed in the GUI | Does the folder name start with `_` / `.`? Is there a `mod.json`? ([§3.1.1](tech/mod-basics.md#311-folder-and-entry-point)) |
| `no-entry` | `"entry"` in `mod.json` does not match the entry file name |
| `load-error` / `apply-error` | The traceback in `modloader.log`. The other MODs are still applied |
| `UNRESOLVED` | The target name is wrong, or the game was updated. Look it up again in `targets.txt` ([§3.7](tech/lifecycle.md#37-which-mod-hooked-where-the-registry)) |
| `DEFERRED` | The target module is not imported yet. It is applied automatically after the import, so no action is needed ([§3.4](tech/lifecycle.md#34-waiting-for-targets-that-do-not-exist-yet-deferral-and-reapplication)) |
| The MOD does nothing and nothing is logged | The injection failed. Check `boot_count` in `status.json` |
| The original function is still called after hooking | The caller uses a separate reference bound by `from x import y` ([§4.1](tech/architecture.md#41-calls-that-hooks-apply-to-and-calls-they-do-not)) |
| One-time initialization does not run | The executed mark remains in the process ([§3.6](tech/lifecycle.md#36-one-time-initialization-ctxon_ready)) |

## 6. Rules

Every rule is based on a bug that actually occurred.

### 6.1 How MODs and the loader are built

| Rule | Reason |
|---|---|
| Make `apply()` idempotent (the result is the same however many times it runs) | `apply()` runs many times through reapplication ([§3.4](tech/lifecycle.md#34-waiting-for-targets-that-do-not-exist-yet-deferral-and-reapplication)) and reinjection |
| If the game already has the processing, call it instead of reimplementing it | A copy diverges from the game when the game is updated, which causes bugs. Limit replacements to parts you have measured that the game does not process |
| Do not write the same rule or finding in two places | One of them goes stale. Put code in the loader's shared modules ([§3.2.3](tech/shared-code.md)) and game facts in GAME.md |
| Declare ordering assumptions with `after` / `before` | If they are only documented, a change of order in the GUI goes undetected ([§3.2.4](tech/load-order.md#324-declaring-assumptions-about-the-order)) |
| Declare values the player changes in `"settings"` | Constants in code are invisible in the GUI and lost on update ([§3.8](tech/settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig)) |
| Pass the arguments you received to `orig` as they are | Receiving named parameters and passing them by position can raise `TypeError` (`got multiple values`). To only look at them, receive `*args, **kwargs` |
| Move `ctx` values into local variables inside `apply()` | `ctx.mod_dir` and others are `None` inside a hook ([§3.1.3](tech/mod-basics.md#313-the-ctx-api)) |
| Do not use `safe=True` to ignore exceptions | Fix the cause when `safe hook failed` appears in the log ([§3.1.5](tech/mod-basics.md#315-the-fallback-of-safetrue)) |
| In a `safe=True` hook, do not call `orig` with trial arguments | If the hook raises, the caller receives the last value `orig` returned, which would be the return value of your trial. Call the original function taken with `patch.unwrap()` instead |
| Do not specify `force=True` for `on_ready` in a distributed MOD | It runs on every reapplication ([§3.6](tech/lifecycle.md#36-one-time-initialization-ctxon_ready)) |
| Make calculations that can be verified with fixed input into tests in `tools/tests` | The result does not depend on the runtime environment, so there is no need to verify it on every injection |
| Continue with defaults when a settings or order file cannot be parsed | If it raised, one corrupted file would prevent every MOD from being applied |
| When you `return` without applying the processing, log the values used in the decision | Otherwise the reason it was not applied cannot be determined later |
| Generate random numbers with a `random.Random` instance of your own | The functions of the `random` module change the state of the generator shared with the game |
| Do not switch behavior by a monotonically increasing counter | After the limit is reached, the result of the check never changes. Use a flag set and cleared with `try` / `finally`, or apply the limit on each check |
| Cite the source (`GAME.md §…`) in code that assumes how the game behaves | Without a source, a confirmed fact cannot be distinguished from a hypothesis |
| Leave no verification history or play data in a shipped folder | Source and `DOC.md` are shipped. Do not write names of worlds or people, or personal paths. Facts go to GAME.md, records to VERIFICATION.md |

### 6.2 The game's screens and choices

| Rule | Reason |
|---|---|
| Do not specify the name of a class defined in a MOD in a `PhaseSpec` | The class name is written to the save, and without the MOD it cannot be resolved from `__main__`, which causes an error |
| For a spec you build yourself, confirm even the argument values by measurement | The game's code executes it on the press, so the MOD's `try` cannot catch its exceptions |
| Do not guess the possible values of an argument. Look for a higher-level function that can be called without them | With a higher-level function, the game determines the values |
| Close the conversation before changing the screen, and write the reason in `end_text` | Otherwise the portrait stays. `end_text` remains in the summary and the records |
| Do not start the next processing before the game's end processing completes | Check `is_adding_text` / `is_button_enabled` / `is_popup_window_opened` (GAME.md [§2.6](game/ui.md#26-timing-of-interruptions)) |
| Show the waiting indicator during long work | Otherwise the game appears to accept input (GAME.md [§2.4](game/ui.md#24-the-waiting-display-the--animation)) |
| Operate the UI and pygame through `Clock` (the main thread) | `execute` runs on another thread |
| Do not hard-code sizes and coordinates | Use the value set by the game as the minimum, and extend or move only by the shortfall |
| Do not read coordinates of a widget that was just created | Its children are not laid out yet. Compute from `pos_hint` and the parent's size |
| Do not call `texture_update()` yourself | Kivy has already scheduled one for the next frame. The texture would be generated twice, which lengthens the frame. When you need the size, use `panels.measure` or `panels.draw_now` ([tech/panels.md](tech/panels.md)) |
| Do not assume the first element of `children` | Kivy orders `children` from the most recently added. Get the widget to add to in the HUD with `ui.overlay_host` ([§5.1.3](tech/ui.md#513-list-by-use)) |
| Do not find a widget by the text it shows | It no longer matches when another MOD changes the text. If you know the attribute name, get it by attribute |
| Do not use characters outside cp932, or platform-dependent ones such as `①`, in on-screen text | They are missing or garbled. `charset_verdict()` (`test_battle_damage_display.py`) can check |
| Do not put an empty string in the options of a `"choice"`, nor a trailing space | Blank is read as "unspecified" and cannot be selected back. For "none", use a value such as `"なし"` |
| Do not remove a button only because it lacks your mark | It would also remove other MODs' buttons. Leave choices to `choices` ([§3.3.14](tech/choices.md)). To tell them apart, use `marked_by_a_mod` |
| If you identify invalid buttons left after a load by text, use text specific to your MOD | Words like `やめておく` ("never mind") are used by the game and other MODs too |

### 6.3 Measuring and observing

| Rule | Reason |
|---|---|
| Do not measure time or state around `process_choice` | It returns at once and the work goes on in another thread |
| Do not depend on `f_locals` of a running frame | It is empty for functions compiled by Nuitka. The values are available only for frames in a traceback. Hook a function that receives the value as an argument |
| Do not test `f_locals` with `isinstance(…, dict)` | From Python 3.13 on, it is a type other than `dict`. Copy it with `dict(frame.f_locals)` |
| Do not get objects from a module-level frame | Its `f_locals` are the module's globals, so you may get an unrelated object of the same type |
| Do not identify the caller by the number of frames | The number changes with the wrappers in between. Search by class with `frames.owner_of` |
| Do not use `MethodWatch` on a function you hook yourself | Setting a flag in your own wrapper costs less |
| Do not check attributes of the game's objects with `hasattr` | It runs `__getattr__` and properties, and any exception other than `AttributeError` propagates. Use `frames.attr`, which catches exceptions |
| Even in a function that takes `app`, confirm that the value passed is the app | Some call paths pass another object |
| Do not guess attribute names. Dump all of `vars()` | An attribute with a guessed name often does not exist |
| Do not track state in the MOD's variables. Read the game's current value | A MOD's variable can differ from the actual state. Sound is available from `get_num_channels()`, the screen from `hud.buttons[i].text` |
| Fix only the range confirmed by observation | Setting a flag to `False` without confirming when the game clears it causes another bug |

### 6.4 The game's data and state

| Rule | Reason |
|---|---|
| Do not treat the data structures of the save and of the runtime as the same | The character list, the current location and return values have different types at runtime (GAME.md [§2.7](game/world-save.md#27-data-structure-of-the-world)) |
| Do not infer the meaning of a flag from its name | `in_shopping` stays `True` after trading ends. `check_mods.py` reports an error for code that reads it |
| Where a name or id is used in a file path, consider characters that are not allowed | If the path contains one, the processing fails without reporting an error (GAME.md [§2.15](game/world-save.md#215-a-character-name-is-used-unchanged-in-a-file-path)) |
| Normalize a given value in the one place that receives it | If writing and deleting normalize it differently, the targets no longer match |
| Do not add your own fields to the game's data | They get saved, and may not survive a reload. Put them in `state\` ([§5.4](tech/state.md)) |
| Write saved fields in the same order as the game | A different order breaks the display of tools that edit saves. Make a template with every field first, then overwrite it (GAME.md [§2.23](game/npc.md#223-creating-an-npc)) |
| MODs do not write to `world_data.json` (`app.world_dict`) | A new protagonist's save is generated from it, so the written values would carry over. Change world values by replacing them at runtime and saving them in `state\`. For game features that read this data, use `save_lookup` ([§3.3.20](tech/loads.md#3320-making-facilities-and-characters-that-exist-only-in-the-save-accessible-save_lookup)) |
| Do not duplicate character names within a world | Portraits are saved in a folder named after the character, so characters with the same name use the same images (GAME.md [§2.31](game/images.md#231-where-images-and-saves-are-stored)). Check `modnpc.names_in_use` before deciding ([§5.7](tech/modnpc.md)) |

## Look up by section number

### 1. Structure

<!-- section-index: 1 -->
- [1.1 Why injection](tech/architecture.md#11-why-injection)
- [1.2 File layout](tech/architecture.md#12-file-layout)
- [1.3 `discover()` decides discovery and application order](tech/architecture.md#13-discover-decides-discovery-and-application-order)
- [1.4 Injection timing](tech/architecture.md#14-injection-timing)
- [1.5 Log rotation](tech/architecture.md#15-log-rotation)
<!-- section-index: end -->

### 2. Development workflow

<!-- section-index: 2 -->
- [2.1 Steps](tech/workflow.md#21-steps)
- [2.2 The edit loop](tech/workflow.md#22-the-edit-loop)
- [2.3 The static check (`tools/check_mods.py`)](tech/workflow.md#23-the-static-check-toolscheck_modspy)
- [2.4 Constraints of the environment](tech/workflow.md#24-constraints-of-the-environment)
- [2.5 CI (`.github/workflows/ci.yml`)](tech/workflow.md#25-ci-githubworkflowsciyml)
- [2.6 MODs under development (the 900 range)](tech/workflow.md#26-mods-under-development-the-900-range)
  - [2.6.1 MODs whose development has ended (`discontinued/`)](tech/workflow.md#261-mods-whose-development-has-ended-discontinued)
  - [2.6.2 MODs not planned for distribution (`local/`)](tech/workflow.md#262-mods-not-planned-for-distribution-local)
- [2.7 Documents (`DOC.md` and `docs/`)](tech/mod-docs.md)
<!-- section-index: end -->

### 3. Writing a MOD

Everything under [§3.3](tech/load-order.md#33-when-several-mods-modify-the-same-processing) is the loader's integration APIs, used when several MODs modify the same screen or value.

<!-- section-index: 3 -->
- [3.1 The minimal structure of a MOD](tech/mod-basics.md)
  - [3.1.1 Folder and entry point](tech/mod-basics.md#311-folder-and-entry-point)
  - [3.1.2 The entry file](tech/mod-basics.md#312-the-entry-file)
  - [3.1.3 The `ctx` API](tech/mod-basics.md#313-the-ctx-api)
  - [3.1.4 Arguments of `@ctx.patch` / `@ctx.wrap`](tech/mod-basics.md#314-arguments-of-ctxpatch--ctxwrap)
  - [3.1.5 The fallback of `safe=True`](tech/mod-basics.md#315-the-fallback-of-safetrue)
  - [3.1.6 Metadata (`mod.json`)](tech/mod-basics.md#316-metadata-modjson)
- [3.2 Application order](tech/load-order.md#32-application-order)
  - [3.2.1 `load_order.json`](tech/load-order.md#321-load_orderjson)
  - [3.2.2 Number ranges of the bundled MODs](tech/load-order.md#322-number-ranges-of-the-bundled-mods)
  - [3.2.3 MODs do not import each other. They use the loader's shared modules](tech/shared-code.md)
  - [3.2.4 Declaring assumptions about the order](tech/load-order.md#324-declaring-assumptions-about-the-order)
  - [3.2.5 MODs that are normally not loaded (debug mode)](tech/load-order.md#325-mods-that-are-normally-not-loaded-debug-mode)
- [3.3 When several MODs modify the same processing](tech/load-order.md#33-when-several-mods-modify-the-same-processing)
  - [3.3.1 When two MODs write the same value](tech/load-order.md#331-when-two-mods-write-the-same-value)
  - [3.3.2 Durations the game decides (`durations`)](tech/durations.md#332-durations-the-game-decides-durations)
  - [3.3.3 Passage of days, and processing before and after it](tech/durations.md#333-passage-of-days-and-processing-before-and-after-it)
  - [3.3.4 Inn prices (`INN_ROOM` of `prices`)](tech/prices.md#334-inn-prices-inn_room-of-prices)
  - [3.3.5 Equipment values and enemy multipliers (`combat`)](tech/combat.md#335-equipment-values-and-enemy-multipliers-combat)
  - [3.3.6 Equipment slots (`equipment`)](tech/equipment.md)
  - [3.3.7 Selecting the MOD that starts a conversation (`arrivals.offer`)](tech/arrivals.md#337-selecting-the-mod-that-starts-a-conversation-arrivalsoffer)
  - [3.3.8 The cap on affinity raised by conversation (`talk_affinity`)](tech/talk.md#338-the-cap-on-affinity-raised-by-conversation-talk_affinity)
  - [3.3.9 Wanted weight and pursuers (`wanted`)](tech/crime.md#339-wanted-weight-and-pursuers-wanted)
  - [3.3.10 Starting a guard battle (`guards`)](tech/crime.md#3310-starting-a-guard-battle-guards)
  - [3.3.11 Battles where defeat is not a game over (`defeat`)](tech/battle.md#3311-battles-where-defeat-is-not-a-game-over-defeat)
  - [3.3.12 Quests not shown on the board, and additional quest information (`board`)](tech/quests.md#3312-quests-not-shown-on-the-board-and-additional-quest-information-board)
  - [3.3.13 Determining whether the protagonist is confined (`confinement`)](tech/crime.md#3313-determining-whether-the-protagonist-is-confined-confinement)
  - [3.3.14 Choice buttons (`choices`)](tech/choices.md)
  - [3.3.15 The list at the bottom left (`hudicons`)](tech/hud.md#3315-the-list-at-the-bottom-left-hudicons)
  - [3.3.16 Adding judgments to the conversation summary request (`talk_summary`)](tech/talk.md#3316-adding-judgments-to-the-conversation-summary-request-talk_summary)
  - [3.3.17 Window components (`panels`)](tech/panels.md#3317-window-components-panels)
  - [3.3.18 Quests targeted or completed by someone other than the protagonist (`quest_claims`)](tech/quests.md#3318-quests-targeted-or-completed-by-someone-other-than-the-protagonist-quest_claims)
  - [3.3.19 The houses and facilities window (`holdings`)](tech/panels.md#3319-the-houses-and-facilities-window-holdings)
  - [3.3.20 Making facilities and characters that exist only in the save accessible (`save_lookup`)](tech/loads.md#3320-making-facilities-and-characters-that-exist-only-in-the-save-accessible-save_lookup)
  - [3.3.21 Adding processing before and after the game's events (`loads` / `durations.on_days` / `arrivals.on` / `quest_ends` / `saving`)](tech/loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)
  - [3.3.22 The tendency of a shop's lineup (`shop_lineup`)](tech/shops.md#3322-the-tendency-of-a-shops-lineup-shop_lineup)
  - [3.3.23 Quest clients (`quest_clients`)](tech/quests.md#3323-quest-clients-quest_clients)
  - [3.3.24 Choosing the image generation method (`imagegen.methods`)](tech/images.md#3324-choosing-the-image-generation-method-imagegenmethods)
  - [3.3.25 Difficulty range for each town (`quest_bands`)](tech/quests.md#3325-difficulty-range-for-each-town-quest_bands)
  - [3.3.26 The cap on value and difficulty (`value_limits`)](tech/combat.md#3326-the-cap-on-value-and-difficulty-value_limits)
  - [3.3.27 Ability score modifiers (`abilities`)](tech/combat.md#3327-ability-score-modifiers-abilities)
  - [3.3.28 Battle effects (`battle_effects`)](tech/combat.md#3328-battle-effects-battle_effects)
  - [3.3.29 Expressions of conversation portraits (`expressions`)](tech/images.md#3329-expressions-of-conversation-portraits-expressions)
  - [3.3.30 Adding instructions to quest generation and replacing the difficulty (`quest_generation`)](tech/quests.md#3330-adding-instructions-to-quest-generation-and-replacing-the-difficulty-quest_generation)
  - [3.3.31 Rewriting one line of the story text (`text_filters`)](tech/llm.md#3331-rewriting-one-line-of-the-story-text-text_filters)
  - [3.3.32 Events happening in a town (`town_events`)](tech/shops.md#3332-events-happening-in-a-town-town_events)
  - [3.3.33 Hooks on battle events (`battles`)](tech/battle.md#3333-hooks-on-battle-events-battles)
  - [3.3.34 Starting to trade in a shop and laying out goods (`shopping`)](tech/shops.md#3334-starting-to-trade-in-a-shop-and-laying-out-goods-shopping)
  - [3.3.35 The start, rest, and end of a stay (`stays`)](tech/shops.md#3335-the-start-rest-and-end-of-a-stay-stays)
  - [3.3.36 Adding processing before and after conversation events (`talks`)](tech/talk.md#3336-adding-processing-before-and-after-conversation-events-talks)
  - [3.3.37 Processing after the HUD is repainted (`hud`)](tech/hud.md#3337-processing-after-the-hud-is-repainted-hud)
  - [3.3.38 Rewriting the ability score panel (`status_text`)](tech/hud.md#3338-rewriting-the-ability-score-panel-status_text)
  - [3.3.39 The two-column inventory screen (`twin_windows`)](tech/panels.md#3339-the-two-column-inventory-screen-twin_windows)
  - [3.3.40 Items (`items`)](tech/items.md)
  - [3.3.41 The first line of a conversation a MOD starts (`arrivals.opening`)](tech/arrivals.md#3341-the-first-line-of-a-conversation-a-mod-starts-arrivalsopening)
  - [3.3.42 Rewriting requests (`llm.on_request`)](tech/llm.md#3342-rewriting-requests-llmon_request)
  - [3.3.43 Entries in the boxes of the character panel (`sheet_text`)](tech/hud.md#3343-entries-in-the-boxes-of-the-character-panel-sheet_text)
  - [3.3.44 Passing shop information to the trading screen (`shop_info`)](tech/shops.md#3344-passing-shop-information-to-the-trading-screen-shop_info)
  - [3.3.45 Rumors of deeds without proof (`rumors`)](tech/crime.md#3345-rumors-of-deeds-without-proof-rumors)
  - [3.3.46 Outfits per situation (`outfits`)](tech/images.md#3346-outfits-per-situation-outfits)
  - [3.3.47 The record of the protagonist's crimes (`crimes`)](tech/crime.md#3347-the-record-of-the-protagonists-crimes-crimes)
  - [3.3.48 Keeping a character away for a set number of days (`absences`)](tech/people.md#3348-keeping-a-character-away-for-a-set-number-of-days-absences)
  - [3.3.49 How companions feel, and partings (`bonds`)](tech/people.md#3349-how-companions-feel-and-partings-bonds)
  - [3.3.50 Running a showdown (`showdown`)](tech/people.md#3350-running-a-showdown-showdown)
  - [3.3.51 The factions of towns (`factions`)](tech/shops.md#3351-the-factions-of-towns-factions)
  - [3.3.52 Opening a companion screen from another MOD (`companions`)](tech/panels.md#3352-opening-a-companion-screen-from-another-mod-companions)
  - [3.3.53 Turning elapsed days into a date (`dates`)](tech/durations.md#3353-turning-elapsed-days-into-a-date-dates)
  - [3.3.54 Using and discarding items (`item_use`)](tech/item-use.md)
- [3.4 Waiting for targets that do not exist yet (deferral and reapplication)](tech/lifecycle.md#34-waiting-for-targets-that-do-not-exist-yet-deferral-and-reapplication)
- [3.5 Wrappers are not duplicated on re-injection (generation management)](tech/lifecycle.md#35-wrappers-are-not-duplicated-on-re-injection-generation-management)
- [3.6 One-time initialization (`ctx.on_ready`)](tech/lifecycle.md#36-one-time-initialization-ctxon_ready)
  - [3.6.1 Writing watchers and threads](tech/lifecycle.md#361-writing-watchers-and-threads)
- [3.7 Which MOD hooked where (the registry)](tech/lifecycle.md#37-which-mod-hooked-where-the-registry)
  - [3.7.1 The report at the end of `boot()`](tech/lifecycle.md#371-the-report-at-the-end-of-boot)
  - [3.7.2 Querying from inside the process](tech/lifecycle.md#372-querying-from-inside-the-process)
  - [3.7.3 `out/status.json`](tech/lifecycle.md#373-outstatusjson)
- [3.8 Settings that can be changed from the GUI (`ctx.config`)](tech/settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig)
  - [3.8.1 How to declare](tech/settings.md#381-how-to-declare)
  - [3.8.2 Settings that cannot be declared](tech/settings.md#382-settings-that-cannot-be-declared)
  - [3.8.3 Write the default in two places](tech/settings.md#383-write-the-default-in-two-places)
- [3.9 The loader API contract (`"api"`)](tech/api-contract.md)
- [3.10 Reverting patches (`unload`)](tech/lifecycle.md#310-reverting-patches-unload)
- [3.11 Where to write, and logs (`out/` and `state/`)](tech/files.md)
  - [3.11.1 Reading and writing data](tech/files.md#3111-reading-and-writing-data)
  - [3.11.2 Logs](tech/files.md#3112-logs)
- [3.12 A settings screen bundled with a MOD (`"tool"`)](tech/settings.md#312-a-settings-screen-bundled-with-a-mod-tool)
  - [3.12.1 Two levels of settings (all worlds and per world)](tech/settings.md#3121-two-levels-of-settings-all-worlds-and-per-world)
<!-- section-index: end -->

### 4. Nuitka constraints

<!-- section-index: 4 -->
- [4.1 Calls that hooks apply to, and calls they do not](tech/architecture.md#41-calls-that-hooks-apply-to-and-calls-they-do-not)
- [4.2 Do not use identity comparison in tests](tech/architecture.md#42-do-not-use-identity-comparison-in-tests)
- [4.3 Do not derive test classes from global names](tech/architecture.md#43-do-not-derive-test-classes-from-global-names)
<!-- section-index: end -->

### 5. Shared parts

Use these parts for code that has to follow how the game behaves, instead of writing it in each MOD.

<!-- section-index: 5 -->
- [5.1 Shared module for screens and conversations (`ui`)](tech/ui.md#51-shared-module-for-screens-and-conversations-ui)
  - [5.1.1 Creating a `Screen`](tech/ui.md#511-creating-a-screen)
  - [5.1.2 Showing a button and handling the press](tech/ui.md#512-showing-a-button-and-handling-the-press)
  - [5.1.3 List by use](tech/ui.md#513-list-by-use)
- [5.2 Getting values and arguments (`frames`)](tech/frames.md)
- [5.3 The shared LLM module (`llm`)](tech/llm.md#53-the-shared-llm-module-llm)
- [5.4 Saved data per world (`instantale_modloader.state`)](tech/state.md)
- [5.5 A background worker (`instantale_modloader.jobs`)](tech/jobs.md#55-a-background-worker-instantale_modloaderjobs)
- [5.6 The in-game date (`ui.game_day`)](tech/durations.md#56-the-in-game-date-uigame_day)
- [5.7 NPCs owned by a MOD (`modnpc`)](tech/modnpc.md)
- [5.8 Facilities added by a MOD (`modfacility`)](tech/modfacility.md)
- [5.9 Item prices (`prices`)](tech/prices.md#59-item-prices-prices)
- [5.10 BGM (`instantale_modloader.sounds`)](tech/game-data.md#510-bgm-instantale_modloadersounds)
- [5.11 Image generation (`imagegen`)](tech/images.md#511-image-generation-imagegen)
- [5.12 Waiting when a worker thread has terminated abnormally (`instantale_modloader.stalls`)](tech/jobs.md#512-waiting-when-a-worker-thread-has-terminated-abnormally-instantale_modloaderstalls)
- [5.13 Watching for game updates (`instantale_modloader.drift`)](tech/game-data.md#513-watching-for-game-updates-instantale_modloaderdrift)
- [5.14 The version on the title screen (`instantale_modloader.title_version`)](tech/game-data.md#514-the-version-on-the-title-screen-instantale_modloadertitle_version)
- [5.15 Getting character information (`instantale_modloader.npcs`)](tech/game-data.md#515-getting-character-information-instantale_modloadernpcs)
- [5.16 Saves and `world_data.json` (`instantale_modloader.saves`)](tech/game-data.md#516-saves-and-world_datajson-instantale_modloadersaves)
- [5.17 Translation of MOD text (`i18n`)](tech/i18n.md)
- [5.18 Rewriting the game's prompts (`prompts`)](tech/prompts.md)
- [5.19 Shortening the pauses caused by the full GC (`instantale_modloader.gctuning`)](tech/jobs.md#519-shortening-the-pauses-caused-by-the-full-gc-instantale_modloadergctuning)
<!-- section-index: end -->

### 7. Examples

<!-- section-index: 7 -->
- [7.1 How to fix (how to apply a patch)](tech/examples.md#71-how-to-fix-how-to-apply-a-patch)
- [7.2 Prompts and the LLM](tech/examples.md#72-prompts-and-the-llm)
- [7.3 UI, choices and conversation](tech/examples.md#73-ui-choices-and-conversation)
- [7.4 State and cleanup](tech/examples.md#74-state-and-cleanup)
- [7.5 Measurement and investigation](tech/examples.md#75-measurement-and-investigation)
<!-- section-index: end -->

### Limitations

What this loader cannot do is in [§8](tech/architecture.md#8-limitations).

<!-- ja-source: 0=da39a3ee5e 1=fc0d438829 2:0=8d9ec42051 3=976a027c6b 4:3.0=0860d6bbc0 5=99b859cafd 6=db19f51cae 7=cce5123f0f 8=d7e71dd838 9=b6c63d44d5 10=b05e68198c 11:6=9846cd78ec 12:6.1=8c031b5928 13:6.2=6ec41cca67 14:6.3=af295b3d1f 15:6.4=f8b3584d70 16=c3b973ea09 17:1=50dbe2e356 18:2=15117432d0 19:3=30eb3beedf 20:4=f04f9234b4 21:5=d5fd3ff0a9 22:7=8e2d6dd592 23=64ed0c6a01 -->
