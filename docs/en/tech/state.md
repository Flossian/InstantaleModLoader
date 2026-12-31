# 5.4 Saved data per world (`instantale_modloader.state`)

For MODs that save data in `state/` separately per world or per protagonist.
The key determines the file, and `state.world_filename(key)` returns the file name.

| What is saved | Key | Lifetime |
|---|---|---|
| Per-world settings (BGM, currency unit) | `state.world_key(app)` | Stays when the protagonist is created again |
| Data with the same lifetime as the save (buildings, contracts, ledgers, reputation) | `state.playthrough_key(app)`. `<world name>×<protagonist name>` | Only while playing that protagonist |

When the protagonist dies, another one can be created in the same world (GAME.md [§2.32](../game/world-save.md#232-after-the-protagonist-dies-you-can-create-a-new-one-in-the-same-world)).
With a key of only the world name, the previous protagonist's buildings and contracts are carried over to the new one.

## `WorldStore`: reading and writing

```python
from instantale_modloader import state

worlds = state.WorldStore(ctx, "npc_profiles", order=ordered_bucket, write=write)

key, bucket = worlds.of(app)      # (key, saved data) of the current world
bucket[npc_id] = record           # the returned dict is the saved data itself, not a copy
worlds.save(key)                  # write to the file (the function of `order=` fixes the order of the items)
```

| Argument | Contents |
|---|---|
| `dirname` | The folder name under `state/`. Use a name that no other MOD uses |
| `suffix` | The extension. `".json"` by default |
| `own` | True by default. False is for read-only use of another MOD's data: no folder is created, and `save()` raises a `ValueError` |
| `normalize` | A function applied once right after the file is read. Returns `(data, whether it was changed)`; if changed, the data is written back to the file (for migrating from an old format) |
| `order` | A function applied right before writing to the file. Fixes the order of the items |
| `write` | The MOD's own log function. One line is written when the file could not be written |

| Method | Behavior |
|---|---|
| `of(app)` | Returns `(world_key, data)` of the current world |
| `playthrough(app)` | Returns the key per protagonist. Pass it to `load` / `save` |
| `load(key, fresh=False)` | Returns the data of the key. Data that has been read once is cached. With `fresh=True`, it is re-read if the file has changed |
| `save(key)` | Writes to the file. Returns whether it succeeded |
| `hold(key)` | Until the game next saves successfully, keeps what `save` would write in memory instead of writing it to the file (see the section below) |
| `forget(key=None)` | Discards the cache and anything kept by `hold`. Without `key`, this applies to every key |
| `lock` | An `RLock`. Use it to protect reading, changing, and writing under one lock |
| `rebind(ctx)` | Switches the `ctx` it uses to that of the current generation |

Do not create a new `WorldStore` instance at every `apply()`.
The lock would be a different object, and the same file could be rewritten without mutual exclusion.
Keep it in `sys` with `state.process_store`, and call `rebind` at every `apply()`.

Write the function for `order` with `state.ordered(record, keys)`.
`state.ordered` returns a new dict with the items in the order of `keys`. Items not in `keys` go to the end in their original order.

```python
RECORD_KEYS = ("name", "kind", "since", "notes")

def ordered_bucket(bucket):
    return {key: state.ordered(record, RECORD_KEYS) for key, record in bucket.items()}
```

### Another MOD's data

To only read it, create an instance with `own=False` and read with `load(key, fresh=True)`.
To add data, do not write the file directly; get the other MOD's `WorldStore` and use its methods.
The other MOD caches the data it read and overwrites the file at its next `save`, so anything written directly to the file is lost.

```python
owner = state.owner_of("npc_profiles")
if owner is not None:
    with owner.lock:
        owner.load(key)[npc_id] = record
        owner.save(key)
```

If `owner_of` returns None, the other MOD holds no data in this process, so you may write the file directly.

### Dropping records to match an earlier save (`hold`)

Players may keep a copy of the save file and put an earlier one back.
A MOD that drops the records later than the date of an earlier save calls `hold` before it `save`s the result.
If it wrote to the file right away, the dropped records would not come back even when the player returns to the original save without saving.

```python
def on_load(call):
    worlds.forget()                 # also discards what is being held

def reconcile(app):
    key = worlds.playthrough(app)
    if drop_later_records(worlds.load(key), ui.game_day(app)):
        worlds.hold(key)
        worlds.save(key)            # written to the file when the game next saves successfully
```

- The loader writes the file in its hook on `save_game`. The MOD registers nothing
- After `hold`, every `save` is kept in memory, wherever it is called from. Once the file is written, `save` goes back to its usual behavior
- Another MOD that reads with `own=False` gets the held contents, not the file
- Call `forget` at every load. Otherwise the contents with records dropped carry over to the next save that is loaded
- Once the game saves even once while on the earlier save, the records are also overwritten with those of the earlier point

## `process_store`: keeping values across re-injections

The loader and the MODs are reloaded at every injection, so keep counters and workers in a dict stored in an attribute of `sys` ([§3.5](lifecycle.md#35-wrappers-are-not-duplicated-on-re-injection-generation-management)).

```python
store = state.process_store("_instantale_my_mod", {"logged": 0, "seen": set(), "lock": threading.Lock()})
```

- If the attribute is missing or is not a dict, it is created from `defaults`. If the dict exists, only missing keys and keys whose value has a different type from `defaults` are set from `defaults`, and the other keys are kept
- A key whose default is None is set only when the key is missing. `True` in a key whose default is 0 is kept
- Even if a re-injection makes the class a different object, an instance is kept if the module name and `__qualname__` of its class are the same
- Defaults such as dict, list, and set are stored as shallow copies, so `defaults` can be a module constant without being shared. Locks and `threading.local` are stored without copying

## The key per protagonist (world × protagonist)

```python
key = worlds.playthrough(app)                   # normally
key = worlds.playthrough(app, save_data_dict)   # inside `World.__init__`
bucket = worlds.load(key)
```

Without `WorldStore`, use `state.playthrough_key(app)`, and inside `World.__init__`, `state.playthrough_key_of_dict(save_data_dict)`.
The protagonist's name is taken from `save_data_dict["player_data"]["name"]`, or else from `app.player.name`.
If it cannot be obtained from either, the key is only the world name.

- Inside `World.__init__`, the dicts of `app` and `player` may still point at the previous protagonist. Decide the key from the argument `save_data_dict`, and use that key until the reconstruction of the world ends
- Ids of buildings and hired NPCs (`<area>-<number>`) are duplicated when the protagonist changes. There is one registration table per process, so register again at every load. For a new building of `modfacility`, use `spawn(fresh=True)`
- If you keep an object that is stored in the save only in the process's memory, hook `World.__init__` and discard it even when loading the same protagonist. Otherwise, items obtained after the save are duplicated
- Creating a protagonist with the same name gives the same key. The loader sets aside the previous protagonist's data (see the section below)

### Migrating from files with only the world name

If a file with only the world name remains, `playthrough` moves it as the current protagonist's data and deletes the original (`adopt`).
Once either the file per protagonist or the file with only the world name has been found for a key, the key is not checked again in the same process.
It does not move the file in these cases.

- A file per protagonist already exists
- The protagonist's name cannot be obtained
- Data of another protagonist of that world exists anywhere in `state\` (`state.other_playthroughs`). It cannot be determined whose data the file with only the world name is, and starting from an empty state loses less than handing over another protagonist's data. One line that contains the name of the protagonist found is logged

## Setting aside data when a new protagonist is started

The game has one save per world, and starting a new protagonist rebuilds it.
So inside `start_game`, the loader moves the data of that world's previous protagonists to `state/_retired/<world>/<date and time>/<original relative path>` (`state.retire_world`).
The data is not deleted.
When an existing save is loaded (`load_game_new`), nothing is moved (VERIFICATION.md [§3.129](../../verification/3.129.md)).

| Files moved | Condition |
|---|---|
| Files per protagonist (`<world>×<protagonist>…`) | All folders, regardless of the protagonist's name |
| Files with only the world name (`<world>` plus `.json` / `.jsonl` / `.cast.json` / `.reroll.json`) | Only folders declared `"save"` in `"state_lifetime"` ([§3.11](files.md)), and the folders of the loader's data (`state.LOADER_SAVE_DIRS`) |

After moving the files, the loader discards the cache of each `WorldStore`.
The following MODs discard the data of the world `call.world` themselves, in the `before` of the integration API `loads.NEW_GAME` ([§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)).

- MODs that save data per world or per protagonist key in one file (`301_` / `307_`)
- MODs that also hold data in memory outside `WorldStore` (`122_` / `336_`)

| Function | Behavior |
|---|---|
| `state.key_in_world(key, world)` | Returns whether the key belongs to that world |
| `state.retire_entries(state_dir, world, name, payload)` | Writes the data being discarded as a file in the folder of set-aside data |

## Checking whether another save data was loaded during a wait

Processing that waits for the LLM's answer or for the screen to become idle calls `state.other_save(app)` before the wait, and calls the function it returned after the wait.
The function returns a reason string if another save data has been loaded or the same save data has been loaded again, or None if neither happened.
It detects a reload by comparing the `app.world` object, which is created anew on every load.
When it returns a reason, end the processing without recording or displaying anything.
For starting to trade ([§3.3.34](shops.md#3334-starting-to-trade-in-a-shop-and-laying-out-goods-shopping)) and generating quests ([§3.3.30](quests.md#3330-adding-instructions-to-quest-generation-and-replacing-the-difficulty-quest_generation)), the loader makes the same check and stops the game's processing.

```python
changed = state.other_save(app)
line = ask_llm()
if changed():
    return
```

## `WorldSettings`: applying per-world settings

Applies the values saved in the "Per World" (`ワールド個別設定`) tab of the settings screen ([§3.12.1](settings.md#3121-two-levels-of-settings-all-worlds-and-per-world)) in preference to the all-world settings, only while that world is being played.

```python
def apply(ctx):
    settings = state.WorldSettings(ctx, SETTINGS_DIRNAME, SETTING_NAMES, globals(), write=write)

    def enabled(app):
        settings.refresh(app, globals())   # set the current world's values to the module's constants. Returns whether they changed
        return bool(ENABLED)
```

| Argument | Contents |
|---|---|
| `dirname` | The folder name under `state\`. The same value as `modtool.state_dirname(MOD_DIR)` on the settings screen (the MOD's name without the number) |
| `names` | The names of the settings that can be changed per world |
| `base` | A dict of the all-world values. Usually `globals()`. The values are copied when the instance is created, so create it inside `apply()`, not at module top level |
| `write` | A function that writes one WARN per value when an unusable value is ignored |
| `aliases` | `{old name: new name}`. Values saved under the old name are read too |
| `check` | `check(name, value, base) -> bool`. Used instead of the default type check. If it returns a truthy value, `value` is used as it is |
| `follow_file` | With True (the default), the file is re-read at each call if it has changed. With False, it is read only when the world changes |

| Method | Return value |
|---|---|
| `values(app)` | `{name: value}` of the current world. Contains every item |
| `value(app, name, default=None)` | The value of one item. `default` for a name not in `names` |
| `overrides(app)` | A dict of only the items that differ from the all-world settings |
| `refresh(app, target=None)` | Applies the values to `target` and returns True if they changed since the last time. `target` is a dict (its `update` is called) or a function (called as `target(values)`). With None, nothing is applied and it only returns whether they changed. Always True the first time and when the world changes |
| `forget()` | None. Discards the cache, so that the next `refresh` always applies the values |
| `record(world)` / `world(app)` | A copy of that world's file contents / the key of the current world |

The default type check (`WorldSettings.accept`):

- Only a value of the same type as the all-world setting is used. A bool is not accepted as an int
- int and float are accepted in place of each other and converted to the type of the all-world setting. An int setting does not accept a non-integer float, `nan`, or `inf`
- `null` and values of a wrong type are not used, and the value of the all-world setting is used. For an item whose all-world setting is None, no value is accepted

If `app` is None, the values of the all-world settings are returned.

## Data of loader modules (`SysWorldStore`)

For modules such as `modnpc` and `modfacility` that keep data per protagonist in `sys`.

```python
_stores = state.SysWorldStore(STORE_ATTR, STATE_DIRNAME, _KEY_OVERRIDE_ATTR)
_stores.bind(ctx, write)     # `install` calls this every time. From the second time on, it switches the `ctx` of the same WorldStore to that of the current generation
_stores.store()              # the WorldStore. None if `bind` has not been called yet
_stores.bucket(app)          # (playthrough key, saved data). (None, None) if the playthrough cannot be identified
state.jsonable(value)        # whether the value may be included in the saved data (True only for values convertible to JSON)
```

When a MOD hooks `World.__init__` directly and calls `spawn` / `place` after `orig`, wrap the calls in `with modfacility.keyed(key):` and `with modnpc.keyed(key):`.
Inside them, `bucket` uses that key.
Decide the key from the argument `save_data_dict` (see `world_loaded` of `331_` for an example).

## Design rationale

| Implementation | Reason |
|---|---|
| While a new protagonist is being started, the key uses the name on the creation screen (`state.new_game_player`) | The save passed to `World.__init__` has no name yet, and `app.player` is still the previous protagonist. The name is taken from the return value of `CharacterVM.to_dict` and kept |
| The result of `other_playthroughs` also includes set-aside protagonists | Otherwise files with only the world name that remain afterwards would be moved to the new protagonist |
| `<key>.cast.json` / `<key>.reroll.json` are not treated as another protagonist's data | They are auxiliary files of the same protagonist |
| What follows the key is matched against the `suffix` values used by `WorldStore` | A protagonist's name can contain `.`, and matching only the start of the key would make `Al` take a file of `Al.Bob` as its own auxiliary file |
| `WorldSettings` does not create a folder in `state\` and cannot be obtained with `owner_of` | It is read-only |

<!-- ja-source: 0=da39a3ee5e 1:5.4=03737eb169 2=2742a9f66d 3=b40cde4675 4=62852c6104 5=0d5be378ea 6=de73756a24 7=f6c2b0bf77 8=5ad209d480 9=3774d3ac1a 10=5643f392d7 11=ac6795dcc4 12=a9d634336e -->
