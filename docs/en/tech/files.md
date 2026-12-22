# 3.11 Where to write, and logs (`out/` and `state/`)

A MOD may write only to `out/` and `state/` in the distribution folder.
Decide between them by what is lost when the file is deleted.

| Place | What to store | Effect of deletion | How to get the path |
|---|---|---|---|
| `out/` | Logs, output of investigations, `status.json` | No effect on the progress of the game | `ctx.out_path("road_travel.log")` |
| `state/` | Data needed to continue the play (the state of a journey in progress, the origin of quests, NPC records) | The MOD's progress is lost | `ctx.state_path("road_travel.json")` |
| `settings/` | The chosen settings. Written by the loader and the settings screens ([§3.8](settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig)) | The settings return to their defaults | |

- `out_path` and `state_path` create the parent folder and then return the path
- If a file is not in `state/` but a file with the same name exists in `out/`, `state_path` moves it to `state/`
- To only read another MOD's data, build the path with `os.path.join(ctx.state_dir, ...)`. With `state_path`, an empty folder would be created in `state/` where that MOD is OFF
- For data per world or per protagonist, use `state.WorldStore` instead of building paths ([§5.4](state.md))

Store a MOD's data in `state/` instead of adding it to the game's save as its own fields.
NPC data has a fixed order of fields and cannot be extended (GAME.md [§2.23](../game/npc.md#223-creating-an-npc)), and in other data there is no guarantee that an added field remains after a save and a load.

## Declaring the location (`"state"` and `"state_lifetime"`)

A MOD that writes to `state/` declares the location in `mod.json`.
Write paths relative to `state/`, separated by `/`.

```json
"state": ["npc_profiles", "musics/battle", "road_travel.json"],
"state_lifetime": {"npc_profiles": "save"}
```

| Key | Use |
|---|---|
| `"state"` | What "Open state/" (`state/ を開く`) in the right-click menu of the settings screen opens. Only the ones that exist are opened |
| `"state_lifetime"` | With `"save"`, that world's files keyed only by the world name (`<world>.json`) are also set aside when a new protagonist is started ([§5.4](state.md)). The default is `"world"` (per-world settings; not set aside) |

- Use `"save"` for data whose contents have the same lifetime as the save (what was recorded from conversations with that protagonist, the total number of days). The loader does not parse the contents, so the declaration tells it whether they are settings or records
- Files per protagonist (`<world>×<protagonist>`) are set aside even without a declaration
- Declare only the data your MOD owns. Do not declare another MOD's data that you only read, or the loader's data (`modfacility` / `modnpc` / `choices`)

`check_mods.py` reports these as problems: a declaration that points outside `state/`, a name that does not appear as a string in the MOD's source, a `"state_lifetime"` entry that is not in `"state"`, and a value other than `save` / `world`.

## 3.11.1 Reading and writing data

Write persistent data with `ctx.write_json()`, and read it with `ctx.read_json()`.

| Function | Return value and behavior |
|---|---|
| `ctx.write_json(path, data, indent=1)` | Returns `True` if written; otherwise logs the failure and returns `False`. Does not raise |
| `ctx.write_text(path, text)` | Same as above. For text that is not a single JSON document |
| `ctx.read_json(path, default=None)` | `default` if the file does not exist. If it exists but cannot be read, logs it and returns `default`. Also reads UTF-8 with a BOM |

`open(path, "w")` erases the contents the moment it opens.
If the game process ends during the write, the file is corrupted; if the reader treats it as empty data and the next save overwrites it, all of the data is lost.
An implementation of your own that uses `open` and returns `{}` from a broad `except` has the same problem: data that was only temporarily unreadable is overwritten with empty data.

Only the functions that write the result of a GUI operation (`config._save_settings_json` / `gui.write_order`) raise an exception on failure.
If they only returned `False`, the caller could miss the failure and the GUI would look as if it had saved.

| Implementation | Reason |
|---|---|
| Write to a temporary file in the same folder, then `flush` and `fsync`, then replace the original with `os.replace` | Without `fsync`, a power loss can leave a file that has been replaced but is empty |
| The temporary file gets a new name at every write | With a fixed name, when two writes to the same file overlap, the original could be replaced with half-written contents |
| `PermissionError` is retried a few times at short intervals | On Windows, a file cannot be replaced while a reader has it open |

## 3.11.2 Logs

Write a MOD's log to its own file, not into `modloader.log` (`ctx.log`).

```python
write = ctx.logger("quest_offer.log")                # [time] text
write = ctx.logger("bgm.log", tag="[BGMFIX]")        # [time] [BGMFIX] text
write = ctx.logger("item_detail.log", stamp=False)   # text only
```

| Function | Use | Output |
|---|---|---|
| `ctx.logger(name, …)` | Logs for people to read | `out/<name>` |
| `ctx.jsonl(name)` | Records for later counting. `record({...})` appends one JSON object per line. Values that cannot be converted to JSON are converted to strings | `out/<name>` |
| `ctx.once(write, …)` | Writes a line with the same key only once | The `write` you pass |
| `ctx.warner(tag)` | Writes a warning with the same key only once. `warn_once(key, text)` | `modloader.log` |

None of these functions raises, even when a write fails.
`logger` and `jsonl` acquire a lock internally, so they may be called from several threads.
`*.log` and `*.jsonl` in `out/` are renamed as the previous generation at every injection ([§1.5](architecture.md#15-log-rotation)).

### Arguments of `ctx.logger`

| Argument | Default | Behavior |
|---|---|---|
| `tag` | None | A string inserted between the time and the text. Include any separator in it |
| `stamp` | True | Whether to add the time |
| `label` | The MOD's folder name | The name written to `modloader.log` when a write fails |
| `cap` | None | The maximum number of lines to write. For logs from functions called every frame |
| `cap_notice` | None | A line written once in place of the first line over `cap` |
| `dedup` | False | Does not write if the text is the same as the previous one |
| `unrepeated` | False | Does not write if the text is the same as any text written before. For routine lines such as a summary of settings. There is no limit on the number of texts recorded, so do not use it where the text differs every time |
| `span` | `"apply"` | How long the line count of `cap` and the records that `dedup` / `unrepeated` compare against are kept. `"injection"` keeps them across reapplications ([§3.4](lifecycle.md#34-waiting-for-targets-that-do-not-exist-yet-deferral-and-reapplication)) until the next injection |
| `span_key` | None | With `span="injection"`, a key for counting logs of the same MOD and the same `name` separately |

The order of checks is `dedup` → `unrepeated` → `cap`.
They compare the text before the time and `tag` are added, and lines that are not written do not count toward `cap`.

```python
summary = ctx.logger("my_mod.log", span="injection", unrepeated=True)   # summary of settings. Not repeated on reapplication
note = ctx.logger("my_mod.log", cap=200, span="injection",
                  cap_notice="note: over 200 lines, so nothing more is written")
```

With `"apply"`, every reapplication resets the line count of `cap`, and the summary of settings is written again.
The records of `"injection"` are discarded by a manual re-injection.
Store data to be kept across injections in `state.process_store` ([§5.4](state.md)).

### Using `ctx.once`

```python
warn_once = ctx.once(write, prefix="WARN ")                 # write is what ctx.logger returned
warn_once(("area", area_id), "cannot place the house in {}".format(area_id))   # the key and the text are passed separately
note_once = ctx.once(write, limit=200)
note_once(line)                                             # without a text, the key itself is the text
warn_once.forget(("area", area_id))                         # after the problem is resolved, write it again if it recurs. Without arguments, applies to all keys
```

| Argument / return value | Behavior |
|---|---|
| `prefix` | A string added before the text. Include any separating space |
| `limit` | The maximum number of keys to record. When it is exceeded, all records are cleared and recording starts over. Unlimited by default |
| `store` | The `set` that stores the recorded keys. A new set by default. To keep it across injections, pass a set that the MOD stored in an attribute of `sys` |
| `fn(key, text=None)` | `True` if written, `False` if the key is already recorded or the write failed |
| `fn.forget(*keys)` / `fn.seen` | Clears the records of keys / the set of recorded keys |

Use a string or a tuple as the key.
Even if the text contains a number that changes every time, the same key is written only once.
Unlike `dedup`, when two kinds of lines are passed alternately, each is written only once.

<!-- ja-source: 0=da39a3ee5e 1:3.11=ec4646bc9f 2=35e06aed20 3:3.11.1=c346c217b9 4:3.11.2=af1392386b 5=96c7ec4fde 6=f52fc4e79b -->
