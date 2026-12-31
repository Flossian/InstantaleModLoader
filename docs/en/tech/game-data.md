# Characters, saves, watching for updates, and BGM

| Module | Role | Section |
|---|---|---|
| `npcs` | Gets a character's state and life record | §5.15 |
| `saves` | Reads saves and `world_data.json` on disk | §5.16 |
| `sounds` | Identifies BGM folders and files | §5.10 |
| `drift` / `title_version` | Run automatically by the loader. There is no function for MODs to call | §5.13 / §5.14 |

## 5.15 Getting character information (`instantale_modloader.npcs`)

For creating NPCs (`make_npc`), see GAME.md [§2.23](../game/npc.md#223-creating-an-npc); for reading and writing affinity (`affinity_value` / `affinity_of` / `set_affinity`), GAME.md [§2.25](../game/conversation.md#225-conversation-memory-current_log--relationship--life_log); for `clean_*`, which cleans up fields written by the LLM, [§3.2.3](shared-code.md).

```python
from instantale_modloader import npcs

npcs.is_dead(character)                     # whether the character is dead. False if it cannot be obtained
npcs.player_row(holder)                     # the relationship["player"] dict (not a copy). None if absent
npcs.hit_points(character)                  # (current HP, maximum). None if it cannot be obtained
npcs.status_names(character)                # the names of current status effects (Character.status), good ones included
npcs.relationship_marks(holder)             # the relationships with the protagonist (`同行中` and so on), for display. Duplicates are removed
npcs.life_log(app, character)               # the life record as a dict ({"460日前-416日前": text, …}). {} if it cannot be obtained
npcs.life_log_text(app, character, limit=None)   # the same record as a string for a prompt. Empty string if it cannot be obtained
npcs.LIFE_LOG_MODULE                        # the module that has the game's function that builds the record (scripts.llm.context_manager)
npcs.add_life_record(app, character, text, mark="〈労働の記録〉")   # adds one entry to the life record. True if added
```

| Function | Specification |
|---|---|
| `is_dead` | Checks both `config['is_dead']` of a game character (GAME.md [§2.22](../game/npc.md#222-an-npc-leaves-through-configis_dead)) and the attribute `is_dead` of a modnpc character ([§5.7](modnpc.md)). A dict from the save can be passed too. It also returns False when the argument is None (the character could not be obtained), so the caller decides whether that counts as dead |
| `player_row` | Either a runtime character or a dict from the save can be passed. It returns the dict itself, so changing it changes the character's data. It does not create a missing dict |
| `life_log` | Calls the game's `get_life_log_text(app, character)`. Despite the function's name, the return value is a dict (GAME.md [§2.25](../game/conversation.md#225-conversation-memory-current_log--relationship--life_log)). Exceptions are not logged |
| `life_log_text` | Converts the return value of `life_log` into a string with `str()`. Beyond `limit` characters it is truncated and "…" is added |
| `add_life_record` | Adds one entry to `character.life_log` in the same format as the game, `{"day_start", "day_end", "summarized_count": 0, "content": mark + text + newline}`. If `start` / `end` are omitted, today's date (`ui.game_day`) is used. For a character without `life_log`, a date that cannot be obtained, or an empty text, it adds nothing and returns False |

Write the `text` and `mark` of `add_life_record` in the world's language (`i18n.context().world`).
The game passes this record to the LLM without translating it.

The test of this section is `test_parts_misc.py`.

## 5.16 Saves and `world_data.json` (`instantale_modloader.saves`)

There is one `world_data.json` per world, and it is the source of `app.world_dict` at runtime (the verification records call it the "skeleton" (`骨格`)).
`saves` can be used both outside the game process (`tool.py`, `tools\`) and inside it.

```python
from instantale_modloader import saves

saves.save_path(world)          # the path of saves\<world>\savedata.json
saves.read_save(world)          # the contents of that file as a dict. None if unreadable
saves.world_data_path(world)    # the path of worlds\<world>\world_data.json (the counterpart of save_path)
saves.read_world(world)         # the contents of that file as a dict (the source of app.world_dict). None if unreadable (the counterpart of read_save)
```

| Function | Behavior |
|---|---|
| `data_dir()` | Returns the folder of the game's data (the parent of `saves\` and `worlds\`) |
| `list_worlds()` | Returns the names of the folders that have a save. Does not read the saves |
| `world_names()` | Returns `[(world name, folder name), …]` |
| `decode(raw)` | Converts the contents of an obfuscated file into a dict. Returns None if unreadable |

- `world` is a folder name, and may differ from the world name. Look up the mapping with `world_names()`
- To change the data folder, pass `base`. If omitted, `data_dir()` is used
- It reads from disk at every call. To avoid re-reading, cache the data on the caller's side
- Treat `world_data.json` as read-only. Do not rewrite it from a MOD ([§6.4](../TECH.md#64-the-games-data-and-state))

The test of this section is `test_parts_misc.py`.

## 5.10 BGM (`instantale_modloader.sounds`)

```python
from instantale_modloader import sounds

root = sounds.game_root(("Assets", "sounds", "musics", "battle"))   # the game's folder. None if absent
sounds.is_battle_track(src)     # whether the file is under `/musics/battle/`. Path separators and letter case are not distinguished
sounds.coerce_weight(value)     # converts a weight to a number of 0 or more. 0 if it cannot be converted, 100 for True
sounds.audible(sound)           # whether that Sound is playing (judged by the number of channels playing it)
sounds.EXTENSIONS / sounds.MUSIC_SUBDIR / sounds.BATTLE_DIR_MARK
```

- `game_root` checks the current directory → the executable's folder → `sys.prefix` in this order, and returns the first place that contains the folder given as the argument
- There is no function that builds a list of BGM files, because the folders to read differ per MOD
- A settings screen (`tool.py`) may be unable to import the loader, so define the list of extensions (`EXTENSIONS`) yourself there

## 5.13 Watching for game updates (`instantale_modloader.drift`)

After a game update, a MOD may stop working even though the names of its hook targets still exist.
Changes of this kind do not appear in `UNRESOLVED` of the startup registry ([§3.7](lifecycle.md#37-which-mod-hooked-where-the-registry)).
The loader watches for them from the end of `boot()`.

| What is watched | Interval | Condition for detection | Action when detected |
|---|---|---|---|
| A game update | Every `boot()` | recon has written differences from the previous version (`changes.json`. GAME.md [§1.1](../game/recon.md#11-the-recon-lists-outrecon)) | Reported for 7 days (`REPORT_DAYS`), even if no arguments changed |
| Changed arguments, missing targets | Every `boot()` | The function changes that recon wrote include a target that a MOD hooked | Reported for 7 days. MODs that hook directly are in `mods`, and MODs registered with an integration API are in `gates` ([§3.7.2](lifecycle.md#372-querying-from-inside-the-process)) |
| A lost wrapper | 5 seconds (`AUDIT_SECONDS`) | A wrapper applied in this generation is not contained in the target's current value | If detected twice in a row, it is reapplied (`patch.reapply`. Up to `HEAL_LIMIT` times per target) |
| A rewrite that does not match | 60 seconds (`FLUSH_SECONDS`) | A `llm.wrap_outgoing` rewrite matched 3 or more times in the previous version and is expected to match 5 or more times in this one, but has not matched once | Reported |

- Reports go to the `drift:` lines of `modloader.log` and to `drift` of `status.json` (`update` / `lost` / `signatures` / `rewrites`). The GUI shows them in the warning area only in debug mode
- `unload` ([§3.10](lifecycle.md#310-reverting-patches-unload)) stops the watch before removing the wrappers
- To disable the watch, set `settings/loader.json` to `{"drift_watch": false}`. To disable only the reapplying of wrappers, set it to `{"drift_heal": false}` (effective from the next injection)

| Implementation | Reason |
|---|---|
| The first time a lost wrapper is detected, it is only recorded | The game may be in the middle of replacing the function |
| The game's own wrappers are followed through `__wrapped__` and closure cells | If the MOD's wrapper remains inside, it is working |
| Wrapper records (`patch.placements()`) are keyed by target, MOD, the hook's module, and the hook's name | Reapplying does not duplicate them. Nor do they duplicate those re-wrapped by `watch_aliases` ([§5.3](llm.md#53-the-shared-llm-module-llm)) |
| Information about the game (the version key `recon.build_key`, function changes) is held by recon | `drift` is only responsible for checking it against the MODs |
| The reporting deadline `until` (`report_until`) is included in `update` and `signatures`, and the GUI drops lines past the deadline | The loader checks the deadline only at injection |
| Rewrite counts are saved in `recon_history/drift/rewrites.json` per MOD, kind of request (`manager_name` on the cloud, `*` for local), and version | The comparison needs the counts of the previous version |
| A key contained at the start of the current key as `<that key>\|` is not chosen as the previous version | When an element is added to the key, the same version looks like a different one and a mismatch is falsely reported (VERIFICATION.md [§3.175](../../verification/3.175.md)) |

The tests of this section are `test_drift.py` and `test_recon_archive.py`.
The verification record is VERIFICATION.md [§3.101](../../verification/3.101.md).

## 5.14 The version on the title screen (`instantale_modloader.title_version`)

Shows one line, `modloader vX.Y.Z`, at the top right of the title screen.
The loader changes nothing else about how the game looks, so this display shows whether the injection succeeded (README.md [§1](../README.md#1-installation)).

- It is displayed with `ui.on_title_screen` / `ui.corner_label` ([§5.1.3](ui.md#513-list-by-use)), with an `order` of 0. A MOD that shows something in the same corner specifies a larger `order` to be placed further inside (`136_`)
- When the built-in llama.cpp or an OpenAI-compatible server is in use, `LLM: <model name>` is shown below it. The model name is read once at injection with `llm.local_model_name()` ([§5.3](llm.md#53-the-shared-llm-module-llm)). The name of a cloud model is shown in the same place by `136_`
- Because it exists for checking whether the injection succeeded, there is no setting to disable it

The test of this section is `test_title_version.py`.

<!-- ja-source: 0=da39a3ee5e 1=763a2b111f 2:5.15=a3631c97a2 3:5.16=50081aaa6a 4:5.10=c0d7904208 5:5.13=d657d70a8f 6:5.14=872ed48b48 -->
