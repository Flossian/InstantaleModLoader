# 3.2.3 MODs do not import each other. They use the loader's shared modules

A MOD never imports another MOD.
The only shared code a MOD may import is the loader (`instantale_modloader.*`).
A MOD is registered under the module name `instantale_mod_<folder name>`, so code that imports it fails when the number in the folder name changes.
The MOD to import may also not be installed.

| What you want to share | What to use |
|---|---|
| Processing such as reading the game's state, saving, or calling the LLM | The loader's shared modules ("Quick reference of shared modules" below) |
| Processing for the same event, the same number, or the same screen | An integration API ("List of integration APIs" below) |
| Another MOD's saved data | Read the file. If it does not exist, do nothing. Declare that you share the name ("Declaring shared names" below) |
| Decisions specific to that MOD (what to show, how to change a prompt) | Do not share. Implement them in the MOD |

If you are about to copy the same processing into two MODs, move it to a shared module of the loader.
With copies, only one side gets fixed, and their behavior diverges.

## Where code runs, and where shared modules are placed

| Where it runs | Where it lives |
|---|---|
| Inside the game process (hooks) | `instantale_modloader.*` |
| Outside the game process (`tool.py`, the settings screen bundled with a MOD, and the GUI) | `tools\modtool.py` ([§3.12](settings.md#312-a-settings-screen-bundled-with-a-mod-tool)). Anything that depends on tkinter goes here |
| Both | `instantale_modloader.*` (for example `saves`) |

Do not import `tools\` from code that runs inside the game process.
`tools\` is not on `sys.path` at injection.

For shared modules, importing the function by name is safer than importing the module.

```python
from instantale_modloader.llm import wrap_outgoing
wrap_outgoing(ctx, rewrite, label="my mod")     # rewrite(texts, site) -> a list of the same length / None (no change)
```

If a MOD that wrote `from instantale_modloader import state` assigns `state = {…}` inside a function, `state` becomes a local variable throughout that function, and a reference before the assignment raises `UnboundLocalError`.

## List of integration APIs

The providing MOD and the using MOD pass information without referring to each other directly.
It works even if either one is not installed.

Adding processing before and after an event (the implementation is in [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)):

| Event | API | Section |
|---|---|---|
| Loading, starting a new game, building the world, returning to the title | `loads` | [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving) |
| The game's save | `saving` | [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving) |
| Days advancing | `durations.on_days` | [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving) |
| Arriving at a facility or a town | `arrivals.on` | [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving) |
| A quest ending or being abandoned | `quest_ends` | [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving) |
| Combat setup, start, each action, and end | `battles` | [§3.3.33](battle.md#3333-hooks-on-battle-events-battles) |
| Starting to trade in a shop, placing items on the shelves | `shopping` | [§3.3.34](shops.md#3334-starting-to-trade-in-a-shop-and-laying-out-goods-shopping) |
| The start, rest, and end of a stay | `stays` | [§3.3.35](shops.md#3335-the-start-rest-and-end-of-a-stay-stays) |
| Each turn of a conversation, and its end | `talks` | [§3.3.36](talk.md#3336-adding-processing-before-and-after-conversation-events-talks) |
| Redrawing the HUD, opening and closing the character panel | `hud` | [§3.3.37](hud.md#3337-processing-after-the-hud-is-repainted-hud) |
| The screen that lists inventory in two columns | `twin_windows` | [§3.3.39](panels.md#3339-the-two-column-inventory-screen-twin_windows) |
| An item being generated or shown on screen | `items` | [§3.3.40](items.md) |

Showing things on screen:

| What is shared | API | Section |
|---|---|---|
| Choice buttons | `choices` | [§3.3.14](choices.md) |
| The icon at the bottom left of the screen that opens MOD features | `hudicons` | [§3.3.15](hud.md#3315-the-list-at-the-bottom-left-hudicons) |
| The widgets that make up a MOD's window | `panels` | [§3.3.17](panels.md#3317-window-components-panels) |
| The window of houses and facilities | `holdings` | [§3.3.19](panels.md#3319-the-houses-and-facilities-window-holdings) |
| Rewriting one line of story text | `text_filters` | [§3.3.31](llm.md#3331-rewriting-one-line-of-the-story-text-text_filters) |
| The ability scores panel | `status_text` | [§3.3.38](hud.md#3338-rewriting-the-ability-score-panel-status_text) |
| Entries added to the boxes of the character panel | `sheet_text` | [§3.3.43](hud.md#3343-entries-in-the-boxes-of-the-character-panel-sheet_text) |
| The state of a shop (how the shopkeeper responds, restocking, items that cannot be sold to it) | `shop_info` | [§3.3.44](shops.md#3344-passing-shop-information-to-the-trading-screen-shop_info) |
| Opening a companion screen (status, transferring items) from another MOD | `companions` | [§3.3.52](panels.md#3352-opening-a-companion-screen-from-another-mod-companions) |

Numbers and rules:

| What is shared | API | Section |
|---|---|---|
| The length of a period / the days that advance | `durations` | [§3.3.2](durations.md#332-durations-the-game-decides-durations) / [§3.3.3](durations.md#333-passage-of-days-and-processing-before-and-after-it) |
| Turning elapsed days into a calendar date | `dates` | [§3.3.53](durations.md#3353-turning-elapsed-days-into-a-date-dates) |
| Amounts the game decides, such as the inn price / item prices | `prices` | [§3.3.4](prices.md#334-inn-prices-inn_room-of-prices) / [§5.9](prices.md#59-item-prices-prices) |
| Each character's equipment attack and defense, and enemy strength | `combat` | [§3.3.5](combat.md#335-equipment-values-and-enemy-multipliers-combat) |
| The cap up to which an item's value and the difficulty affect numbers | `value_limits` | [§3.3.26](combat.md#3326-the-cap-on-value-and-difficulty-value_limits) |
| Ability score adjustments | `abilities` | [§3.3.27](combat.md#3327-ability-score-modifiers-abilities) |
| Combat effects such as critical hits and damage reduction | `battle_effects` | [§3.3.28](combat.md#3328-battle-effects-battle_effects) |
| The cap on affinity that conversation can raise | `talk_affinity` | [§3.3.8](talk.md#338-the-cap-on-affinity-raised-by-conversation-talk_affinity) |
| The range of quest difficulty per town | `quest_bands` | [§3.3.25](quests.md#3325-difficulty-range-for-each-town-quest_bands) |
| The tendency of a shop's lineup | `shop_lineup` | [§3.3.22](shops.md#3322-the-tendency-of-a-shops-lineup-shop_lineup) |

Characters, quests, and the world:

| What is shared | API | Section |
|---|---|---|
| Putting items in and out of equipment slots | `equipment` | [§3.3.6](equipment.md) |
| The NPC who speaks to the protagonist on arrival at a facility / the first line of a conversation | `arrivals`, `approach` | [§3.3.7](arrivals.md#337-selecting-the-mod-that-starts-a-conversation-arrivalsoffer) / [§3.3.41](arrivals.md#3341-the-first-line-of-a-conversation-a-mod-starts-arrivalsopening) |
| Judgments included in the conversation summary request | `talk_summary` | [§3.3.16](talk.md#3316-adding-judgments-to-the-conversation-summary-request-talk_summary) |
| The severity of being wanted, and battles with pursuers | `wanted` | [§3.3.9](crime.md#339-wanted-weight-and-pursuers-wanted) |
| Starting the game's battle with guards | `guards` | [§3.3.10](crime.md#3310-starting-a-guard-battle-guards) |
| Ending a battle in which the protagonist fell, without a game over | `defeat` | [§3.3.11](battle.md#3311-battles-where-defeat-is-not-a-game-over-defeat) |
| Whether the protagonist is confined | `confinement` | [§3.3.13](crime.md#3313-determining-whether-the-protagonist-is-confined-confinement) |
| Rumors of deeds without proof | `rumors` | [§3.3.45](crime.md#3345-rumors-of-deeds-without-proof-rumors) |
| The record of the protagonist's crimes | `crimes` | [§3.3.47](crime.md#3347-the-record-of-the-protagonists-crimes-crimes) |
| Characters who do not appear for a set number of days | `absences` | [§3.3.48](people.md#3348-keeping-a-character-away-for-a-set-number-of-days-absences) |
| How companions feel, and the record of partings | `bonds` | [§3.3.49](people.md#3349-how-companions-feel-and-partings-bonds) |
| Showdowns with characters living in the world | `showdown` | [§3.3.50](people.md#3350-running-a-showdown-showdown) |
| Quests not shown on the board, and additional information on quests | `board` | [§3.3.12](quests.md#3312-quests-not-shown-on-the-board-and-additional-quest-information-board) |
| Quests completed by someone other than the protagonist, and urgent quests | `quest_claims` | [§3.3.18](quests.md#3318-quests-targeted-or-completed-by-someone-other-than-the-protagonist-quest_claims) |
| A quest's client | `quest_clients` | [§3.3.23](quests.md#3323-quest-clients-quest_clients) |
| Instructions and difficulty added to quest generation | `quest_generation` | [§3.3.30](quests.md#3330-adding-instructions-to-quest-generation-and-replacing-the-difficulty-quest_generation) |
| Events happening in a town | `town_events` | [§3.3.32](shops.md#3332-events-happening-in-a-town-town_events) |
| The factions of towns and their attitude toward the protagonist | `factions` | [§3.3.51](shops.md#3351-the-factions-of-towns-factions) |
| Looking up facilities and characters absent from `app.world_dict` | `save_lookup` | [§3.3.20](loads.md#3320-making-facilities-and-characters-that-exist-only-in-the-save-accessible-save_lookup) |

The LLM and images:

| What is shared | API | Section |
|---|---|---|
| Rewriting LLM requests | `llm.on_request` | [§3.3.42](llm.md#3342-rewriting-requests-llmon_request) |
| How images are generated | `imagegen` | [§3.3.24](images.md#3324-choosing-the-image-generation-method-imagegenmethods) |
| Expression variants of the conversation portrait | `expressions` | [§3.3.29](images.md#3329-expressions-of-conversation-portraits-expressions) |
| Images in an outfit that matches the situation | `outfits` | [§3.3.46](images.md#3346-outfits-per-situation-outfits) |

NPCs and facilities owned by MODs are made with `modnpc` ([§5.7](modnpc.md)) and `modfacility` ([§5.8](modfacility.md)).

## Quick reference of shared modules

Before implementing your own, check whether a function here already does it.
The arguments and return values are in the section each table points to.

Files and logs:

| What you want to do | What to use | Section |
|---|---|---|
| Read and write without corrupting the file even if the process ends during a write | `ctx.read_json` / `ctx.write_json` | [§3.11.1](files.md#3111-reading-and-writing-data) |
| A MOD's own log. With a cap, skipping a line identical to the last one, a cut-off notice | `ctx.logger(cap=, dedup=, unrepeated=, cap_notice=, span=)` | [§3.11.2](files.md#3112-logs) |
| Record or warn only once | `ctx.once` / `ctx.warner` | [§3.11.2](files.md#3112-logs) |
| JSON with one record per line, for later counting | `ctx.jsonl` | [§3.11.2](files.md#3112-logs) |
| Per-world saved data | `state.WorldStore` | [§5.4](state.md) |
| The key that identifies a world, and file names | `state.world_key` / `world_filename` | [§5.4](state.md) |
| Read settings with per-world values overriding the common ones | `state.WorldSettings` | [§5.4](state.md) |
| A dictionary stored in an attribute of `sys`, one per process | `state.process_store` | [§5.4](state.md) |
| Check whether a value can be converted to JSON, fix the order of keys, manage saved data per playthrough | `state.jsonable` / `ordered` / `SysWorldStore` | [§5.4](state.md) |
| Read the save and `world_data.json` on disk | `saves.data_dir` / `list_worlds` / `world_names` / `read_save` / `read_world` / `world_data_path` / `decode` | [§5.16](game-data.md#516-saves-and-world_datajson-instantale_modloadersaves) |

Reading and writing values:

| What you want to do | What to use | Section |
|---|---|---|
| Read or write one field, whether it is a dictionary key or an attribute | `frames.field` / `set_field` / `attr` (`MISSING` if absent) | [§5.2](frames.md) |
| Read as a string, truncate to a given length | `frames.text_of` / `short` | [§5.2](frames.md) |
| Check for and convert to numbers | `frames.is_number` / `to_number` | [§5.2](frames.md) |
| Judge whether a short fact written by the LLM only rewords a fact already saved (a sentence containing new kanji, proper nouns or numbers counts as a different fact; the LLM is not called) | `facts.restates(text, known)` / `facts.same(text, held)` | |
| Read or replace an argument that may be passed by position or by keyword | `frames.arg` / `replace_arg` | [§5.2](frames.md) |
| Whether the caller is a MOD | `frames.mod_caller` / `passes_to_orig` | [§5.2](frames.md) |
| Fill a format string (undefined names are left as they are) | `frames.safe_format`. To replace the currency wording too, `ui.fill_template` | [§5.2](frames.md) / [§5.1.3](ui.md#513-list-by-use) |
| Remove the wrappers and get the original function | `patch.unwrap(func)` → `(original function, layers removed, whether a wrapper still remains)` / `patch.original_of(func)` → the original function only | |
| Run slow processing one job at a time in the background | `jobs.Worker` | [§5.5](jobs.md#55-a-background-worker-instantale_modloaderjobs) |

The game's state (`ui`. [§5.1.3](ui.md#513-list-by-use)):

| What you want to do | What to use |
|---|---|
| Get the running `InstantaleApp` | `find_app` |
| Read and write gold, and redraw the left panel | `gold_of` / `add_gold` / `set_gold` / `money` / `refresh_status` |
| Flags that indicate a battle, a conversation, and so on is in progress | `busy_flags` / `battle_flags` / `BUSY_FLAGS` |
| Get characters and names | `character_of` / `character_name` / `player_name` |
| Where quests are stored, their status, the id in progress, ordering ids | `quest_stores` / `quest_status` / `current_quest_id` / `id_sort_key` |
| An area's size and name, the text of the world setting | `area_size` / `area_name` / `world_overview` |
| The current facility, whether this is a facility's choice screen, a facility's owner | `current_facility` / `is_facility_screen` / `facility_owner` |
| The guild of an area | `guild_of(area)` → `(facility id, facility)`. `(None, None)` if there is none |
| The in-game date | `game_day` ([§5.6](durations.md#56-the-in-game-date-uigame_day)) |
| Return companions who fled to `app.party` at the end of a battle | `put_back_party` / `return_escaped` / `player_to_front` |
| Call the game's save once (for consecutive calls, only the last one saves) | `saver` |

Screen widgets (`ui`. [§5.1.3](ui.md#513-list-by-use)):

| What you want to do | What to use |
|---|---|
| Run on the main thread in the next frame | `scheduler` |
| Make a screen with the MOD's own buttons | `Screen` (`back_button_index`, `run_phase`) |
| Redraw only the text of the choices | `paint_choices(app, texts)` |
| Add buttons and icons to the HUD | `overlay_host` / `make_icon_button` / `paint_icon` |
| A screen opened and closed with a HUD button | `panels.Toggle` ([§3.3.17](panels.md#3317-window-components-panels)) |
| Watch for changes in window size | `window_watcher` |
| Traverse the widget tree, and tell the kinds of widgets | `walk_widgets` / `children_of` / `is_label` / `is_scroller` |
| Get and compare dimensions | `rect_of` / `same_rect` / `numbers` / `close_enough` |
| The height and number of lines of laid-out text | `text_height` / `text_lines` |
| Reload an image overwritten under the same file name | `reload_image` |
| Place a widget between the left and right columns of choices | `choice_area` |
| Show and remove a character's portrait outside a conversation | `Portrait` |

The LLM ([§5.3](llm.md#53-the-shared-llm-module-llm)):

| What you want to do | What to use |
|---|---|
| Rewrite the text being sent | `llm.wrap_outgoing` |
| Send a single question to the LLM | `llm.ask` / `create_structure` / `as_dict` |
| Parse a response | `llm.parse_json` / `strip_fence` / `truthy` / `whole` |
| Hook an alias that is created later | `llm.watch_aliases` |

Characters, items, images, music, and language:

| What you want to do | What to use | Section |
|---|---|---|
| Create an NPC, register it in the area's list of adventurers (`adventurer_npcs`), change its location | `npcs.make_npc` / `enroll` / `set_location` / `save_stores` | GAME.md [§2.23](../game/npc.md#223-creating-an-npc) / [§2.32](../game/world-save.md#232-after-the-protagonist-dies-you-can-create-a-new-one-in-the-same-world) |
| Affinity | `npcs.affinity_value` / `affinity_of` / `set_affinity` | GAME.md [§2.25](../game/conversation.md#225-conversation-memory-current_log--relationship--life_log) |
| Whether a character is dead, the life record, the affinity entry | `npcs.is_dead` / `life_log` / `life_log_text` / `player_row` | [§5.15](game-data.md#515-getting-character-information-instantale_modloadernpcs) |
| HP and the names of current status effects | `npcs.hit_points` / `status_names` | [§5.15](game-data.md#515-getting-character-information-instantale_modloadernpcs) |
| Items a character has equipped | `equipment.worn` | [§3.3.6](equipment.md) |
| Equipped items to leave out of an inventory list | `equipment.worn_ids` | [§3.3.6](equipment.md) |
| Where tracks are stored, and identifying battle tracks | `sounds` | [§5.10](game-data.md#510-bgm-instantale_modloadersounds) |
| The image-generation method | `imagegen` | [§5.11](images.md#511-image-generation-imagegen) |
| Choose text by the screen's language or the world's language | `i18n` | [§5.17](i18n.md) |

`ui.language` is deprecated and will be removed in v2.0.0 ([§3.9](api-contract.md)).

Settings screens (`tools\modtool.py`. [§3.12](settings.md#312-a-settings-screen-bundled-with-a-mod-tool)):

| What you want to do | What to use |
|---|---|
| Build a screen of declared settings | `SettingsWindow` / `SettingsFooter` / `RecordsPage` |
| A per-world settings screen | `world_settings_main` ([§3.12.1](settings.md#3121-two-levels-of-settings-all-worlds-and-per-world)) |
| Ask about unsaved changes on closing | `close_window` / `confirm_unsaved` |
| Read JSON | `read_json` |

## Functions described only in this section

### Allocating ids (`ids`)

The game assigns the ids of `area` / `node` / `facility` / `npc` / `item` / `quest` sequentially from the numbering counters in `index` of the save.
It overwrites the data even if the id it assigns is already in use (GAME.md [§2.23](../game/npc.md#223-creating-an-npc)).
If a MOD decides an id with `max + 1` or the like, the game assigns the same number at the next generation and the data of that id is overwritten (VERIFICATION_LOG.md [§2.77](../../verification/2.77.md)).
Always get ids with `ids.claim`.

```python
from instantale_modloader.ids import claim
npc_id = claim(app, "npc", write=write)        # gets an unused number and advances the numbering counter
item_key = claim(app, "item", write=write)     # returned in the format "item_<n>"
```

| Function | Behavior |
|---|---|
| `claim(app, kind, used=(), write=None)` | Gets one id and advances the counter. Consecutive calls give consecutive numbers. Pass other ids to avoid in `used` |
| `next_id(app, kind, used=())` | Only returns the next id. Does not advance the counter |
| `advance(app, kind, key, write=None)` | Advances the counter to `key + 1`. Never decreases it |
| `existing(app, kind)` | The set of numbers in use |
| `audit(app, write=None)` | The list of kinds whose counter is not above the largest number in use, `[(kind, counter, largest existing), …]`. Empty means healthy |

Saves whose `facility` counter is behind the numbers in use are caused by a bug in the game (`152_` fixes it. GAME.md [§2.28](../game/world-save.md#228-there-are-two-raw-data-dictionaries-and-some-data-added-during-play-is-stored-in-only-one-of-them)).

### Normalizing NPC fields generated by the LLM (`npcs`)

| Function | Behavior |
|---|---|
| `clean_text(value, limit=400)` | Collapses consecutive whitespace into one space and truncates to `limit` characters. An empty string if the value is not a string |
| `clean_name(value, limit=NAME_MAX)` | Removes characters that cannot be used in a file name from a name. `NAME_MAX` is 24 |
| `clean_category(value, categories=LOOK_CATEGORIES)` | Converts the kind of look to one of `categories`. The first candidate if none matches |
| `clean_look(value, category, limit=7)` | Turns comma-separated English words into a list. `category` comes first |
| `area_notes(area)` | The text describing an area. An empty string if there is none |
| `exp_level(difficulty)` | The experience level that corresponds to a difficulty (1 to 100) |

`LOOK_CATEGORIES` is eight English terms such as `"young man"`.

### Finding saved data per playthrough (`state`)

| Function | Behavior |
|---|---|
| `world_key_of_dict(world_dict, fallback=None)` | Gets the world's key from `world_dict`, in a hook that has no access to `app` |
| `playthrough_files(folder, world)` | The list of file names of that world's saved data in a folder. Includes other playthroughs |
| `retired_playthroughs(state_dir, world)` | The list of folders of earlier playthroughs, set aside when a new protagonist was started |

### Functions only for the loader

Used when adding or changing an integration API.
MODs do not call them.

| Function | Behavior |
|---|---|
| `instantale_modloader.alive(ctx)` | Returns whether the `ctx` of a registration is still valid. During a re-application, it also returns `True` for the `ctx` of the previous generation ([§3.6.1](lifecycle.md#361-writing-watchers-and-threads)) |
| `instantale_modloader.window_put` / `window_entries` / `window_call` | Replacing a registration / the list of valid registrations / calling a registered function (exceptions are not propagated; the last 20 are kept in `errors`) |
| `npcs.install_trace_notice` / `player_traces` | Writes a log line if records of an earlier protagonist remain in a new protagonist's world (GAME.md [§2.32](../game/world-save.md#232-after-the-protagonist-dies-you-can-create-a-new-one-in-the-same-world)) |
| `saves.SAVE_KEY` | The obfuscation key of the save |

## Declaring shared names (`"shares"`)

If one of the following names duplicates another MOD's, no exception is raised, and one side's feature stops working.

| Name | What happens when it is duplicated |
|---|---|
| Button marks (starting with `mod_`) | The other MOD handles presses of your button |
| Attributes of widgets or `sys` (starting with `_instantale`) | Two MODs overwrite the same attribute |
| Folder names in `state\` (the `*_DIRNAME` constants) | Two MODs overwrite the same saved data |

When you use another MOD's name on purpose (such as reading its saved data), the using MOD declares in its `mod.json` that the name is not its own.

```json
"shares": ["npc_profiles"]
```

Among the MODs that use the same name, if exactly one has not declared it, that MOD is taken as the owner of the name.
With zero, or two or more, `check_mods.py` reports a problem.
It checks only string constants defined at module level.

## When changing a shared module

A shared module of the loader becomes subject to the API contract the moment a MOD starts using it ([§3.9](api-contract.md)).
In particular, changing the output of `state.world_filename()` makes every MOD unable to find its existing saved data.

| What may change | What must not change |
|---|---|
| Internal implementation, comments | The file name for the same key |
| New arguments with a default | Default behavior (including `suffix=".json"`) |

`world_filename()` returns different names for different keys (only a key whose end has the same form as the hash can collide with another key).
Only when converting the key to characters usable in a file name changes it does it append a hash computed from the key (to distinguish `"a/b"` from `"a\b"`).
The test is `test_state.py`.

<!-- ja-source: 0=da39a3ee5e 1:3.2.3=9f62521801 2=b844aa4f9d 3=b1341dcb86 4=e9e2bc63ec 5=34a76370ed 6=a17dbde2bc 7=7c462efa68 8=0c6026f1e1 9=d749025a6a 10=263215f7b0 11=022a501cd8 -->
