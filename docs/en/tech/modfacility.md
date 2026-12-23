# 5.8 Facilities added by a MOD (`modfacility`)

Adds facilities that exist only through a MOD to a town.
The loader records the facility data and rebuilds the facilities every time the world is loaded.
If the MOD is removed, neither the facility nor the movement choice leading to it remains.

A MOD declares the facility's data and the choices inside the facility.
The loader implements the exit, the movement choice from the town, and the redrawing of the screen.
The game generates the background from the facility's name, so the MOD does not draw it.

## Usage

```python
from instantale_modloader import modfacility

def apply(ctx):
    modfacility.install(ctx, write=write)       # The common hook. Installed once, no matter how many MODs call it

    fid = modfacility.register("900_my_mod", key="inn1",   # mod:900_my_mod:inn1
                               fields={"name": "Lamplight Inn", "facility_type": "inn",
                                       "tier": "basic"},
                               choices=[{"key": "stay", "label": "Stay",
                                         "on": start_stay}],
                               on={"world": on_world})
    modfacility.spawn(app, fid, area_id)        # Build it, connected to that area's entrance
```

### `modfacility.register(owner, facility_id=None, …)`

Adds one layer and returns the id (the string `mod:<owner>:<key>`).
A registration with the same `(owner, facility_id)` replaces the previous one.

| Argument | Contents |
|---|---|
| `owner` / `key` | The folder name of the registering MOD / the key that identifies the facility within that MOD |
| `fields` | Initial values of the raw data (`name` / `description` / `facility_type` / `tier` / `owner` / `config`). If a record exists, its values take precedence |
| `choices` | Choices inside the facility. `[{"key", "label", "on", "replaces"}, ...]`, or `fn(info)`, which is called each time the choices are built and returns such a list |
| `hide` | The game's choices not to show in that facility. A list of spec class names, or `fn(info)` |
| `exit_label` | The exit's wording. `出る` (Leave) if omitted. A function that takes no arguments and returns a string can also be passed, and is called each time the exit is shown. Pass wording to be translated as a function ([§5.17](i18n.md)) |
| `keep_inside` | Whether the game may be saved with the protagonist inside the facility. `True` or `fn(info) -> bool`. If omitted, the standing position is replaced with the entrance for the save |
| `hub` | What it connects to. `"entrance"` (the default) or `"ward"` (one of the wards directly connected to the entrance; which one is determined by the facility's id) |
| `plain` | If `True`, a copy of the raw data is registered in `world_dict` and `save_data_dict` only while the protagonist is inside. For kinds where the game looks up raw data by facility id, such as the arena and trading (GAME.md [§2.28](../game/world-save.md#228-there-are-two-raw-data-dictionaries-and-some-data-added-during-play-is-stored-in-only-one-of-them)) |
| `priority` | The order of the choices. Smaller goes first |
| `on` | Hooks per event. `world` (right after a save is loaded) / `save` / `enter` / `leave` / `choices` (modifies the built choices `args["choices"]`; returning a list replaces them) |

A choice's `on` is called as `fn(info)` when it is pressed.
`label` is read at every rebuild, so for wording that changes, such as the amount of sales, make `choices` a function that generates it.

### Functions

| Function | Behavior |
|---|---|
| `spawn(app, facility_id, area_id, *, world=None, fresh=False)` | Builds the facility and returns the instance. Does not rebuild one that is already in the town. `fresh=True` means new construction, which does not use an earlier record |
| `despawn(app, facility_id)` | Removes the facility from the town |
| `unregister(owner, facility_id=None, app=None)` | Removes a layer. A facility with no layers left is removed from the town and its record deleted |
| `get(app, facility_id)` | Returns a handle (`Fac`), or `None` if there is none |
| `inside(app, facility_id=None)` | Returns the id if the protagonist is inside a MOD facility, otherwise an empty string |
| `is_mod_facility(facility_id)` | Whether it is the id of a MOD facility |
| `can_add_here(app, buttons)` | Whether the facility's choices may be added to this screen |
| `maintain_buttons(app)` / `press(app, button_index)` | Run the rebuild of the choices and the handling of a press from outside. The loader calls them, so a MOD need not |

Reading or writing an attribute of the handle acts directly on the facility instance.
If the facility is not built, the layer's `fields` and the record are read.

```python
place = modfacility.get(app, fid)
place.name = "Lamplight Inn (renovated)"        # Copied into the record at the next save
place.tier                          # The 8 raw-data fields are properties of the same name
place.config_set("stock_tier", 2)   # Rewrites only one key of config
```

## Choices inside the facility

The order is the same as in the game's facilities: actions → `出る` (Leave) → `会話する` (Talk) (GAME.md [§2.2](../game/ui.md#22-choice-buttons)).
The MOD's choices and the exit are inserted before the movement and conversation buttons that the game puts at the end (`TAIL_CLASSES`).

The game also shows choices according to the facility's kind and owner.
For `inn`, `宿泊する` (the lodging choice) and `会話する` are shown; for `location`, nothing is shown.

| Purpose | How to write it |
|---|---|
| Hide a choice that does not work | `hide=["DisplayTalkChoice"]`. Specified by the spec class name, not the wording. It is not left in the save either |
| Show the MOD's choice at the position of the hidden one | In addition to `hide`, write `"replaces": "<class name>"` on the choice |

An implementation example is the inn owned by the protagonist in `331_` (it hides `宿泊する` and shows `無料で泊まる`, "Stay for free", at the same position).

### Screens where choices are not added

Only `can_add_here` decides whether choices may be added.

| When choices are not added | How it is determined |
|---|---|
| During conversation, battle or free input | `game_is_busy` (`BUSY_FLAGS`). Even during a conversation the game leaves `売買する` (Trade) and other buttons, so it cannot be determined from the displayed buttons |
| The game's lower-level screens (conversation partner list, room selection, activities) | `is_top_screen`. `in_conversation` is not `True` yet, so it cannot be determined from the flags |

- When the protagonist is left in a facility that is no longer in the town (`stranded`), the exit is shown regardless of the screen
- When no choice was added inside a facility, one line with the reason is written to the log (`nothing added inside …`). Check it when the exit does not appear

## Constraints

- Register a `keep_inside` facility before `World.__init__` (`before=` of `loads.on`). On the first load after startup, `restore_world` rebuilds only the registered ids and then puts the standing position back, so registering later makes the save start at the entrance
- `keep_inside` may be `True` only when the facility is always rebuilt on load. While its removal is planned, use a function that returns `False`
- Do not determine the screen from the MOD's in-progress flags (staying and so on). The game rebuilds the screen inside the processing that ends a phase, and no rebuild occurs after the phase ends
- To put a MOD's NPC in a facility you built, the MOD places it in `on["world"]`. The automatic re-placement of `modnpc` ([§5.7](modnpc.md)) does not guarantee that the facility has already been built
- Set `plain` only on facilities that need it
- Do not draw backgrounds or request their generation. It conflicts with the game's own drawing, and images are loaded twice or do not appear

## The node to connect to

The connection target is chosen within the node where the protagonist is (`node_here` → `hub_of(area, app)`).
One area may have two or more nodes of the same structure that are not connected to each other, and a facility built on the side where the protagonist is not has no route leading into it.

A facility on a node the protagonist cannot reach is moved to the protagonist's node at the next `spawn` (`misplaced`).
It is not moved when the protagonist's location cannot be obtained, or when the protagonist is inside that facility.

## Saving and loading

### The standing position inside a building is not written to the save

When the game loads, it assigns a string in place of a facility it could not find by id, then reads its `.name` and crashes with an `AttributeError`.
If a MOD facility's id remains in the standing position, the world cannot be loaded once the MOD or the loader is removed (VERIFICATION.md [§3.163](../../verification/3.163.md)).
So the id is not written to the save file even for a `keep_inside` facility.

Just before the file is written (`scripts.save_codec:write_obfuscated_json_file`), a copy of the dict to be written is rewritten to the state "at the entrance, with nothing in progress" (`strip_place_from`).
The values in the running `app` are not changed.

| Item of the save | Value written |
|---|---|
| `player_data["location"]` | The id of that node's entrance |
| `game_variables["buttons"]` | The movement choices of the entrance (`move_choices`; movement to MOD facilities is left out). `やめる` (Cancel) if they cannot be built |
| `function_dict_correspond_to_input` | `FreeInputStart` |
| `in_conversation` / `in_action_in_conversation` / `in_shopping` / `in_battle` / `in_colosseum_battle` / `in_boss_battle` | `False` |
| `current_conversation_history` / `current_enemy_data` | Empty |
| `location_image` | The entrance's image (if there is one) |

The original values are saved in `state\modfacility\<playthrough key>.place` (`keep_place`), and put back into the save dict after the facilities are rebuilt on load (`put_place_back`).
With the MOD still installed, play resumes on the same screen inside the facility as at the save, even in the middle of a conversation.

In these cases they are not put back, and play resumes at the entrance.

- The save was played and saved again without the MOD. This is decided by whether a hash computed from the standing position, the written items and the elapsed days (`place_stamp`) matches
- The facility is not in the town (only the MOD that registered it was removed)

### Facilities without `keep_inside`

Only during the save, the three values of the standing position, the choices and the background are replaced with the entrance's, and put back afterward (`LIFT_LOCATION`, `safe_save_location`).

### The record

At every save, the 8 raw-data fields (`FACILITY_FIELDS`) are copied to `state\modfacility\<world×protagonist>.json` (`snapshot_all`).
Values in `config` that cannot be converted to JSON are dropped, and their position and type are written to the log (`not jsonable, dropped:`).
int keys become str.
On load, `restore_world` rebuilds the facilities after `on["world"]`.

## Design reasons

Read this when you change this part of the loader.
Compared with `modnpc`, whether the game refers to runtime additions when saving and building lists is reversed.

| | `modnpc` | `modfacility` |
|---|---|---|
| What the save scans | `world.characters` and `npcs` | `save_data_dict['areas']`. It does not refer to the runtime `node.facilities` |
| What the loader does on save | Swaps `world.characters` for `_RosterView` | Does not hide the instance. Only rewrites containers that hold ids (`scrub_saved_refs`) and the standing position |
| Runtime additions | The game shows them in the conversation list | They do not appear in the movement list (GAME.md [§2.7](../game/world-save.md#27-data-structure-of-the-world)). The loader adds the movement choice |

| Design | Reason |
|---|---|
| Choices are registered with the integration API `choices` ([§3.3.14](choices.md)) with `loader:modfacility` as the registering MOD (`owner`) | Before a rebuild (`declared_refresh`) it syncs the copy and applies `hide` (`drop_hidden_choices`), and `declared_offer` returns the choices, the exit and the movement choices. `act` handles a press, and the rebuild runs once no processing is in progress (`repaint_when_idle`) |
| The positions for `replaces` and `TAIL_CLASSES` are computed at every rebuild | If positions were stored as marks, a button added earlier would stay at the back when a choice to hide appears later |
| Rebuilds once more at the end of a phase (`PHASE_END_TARGETS`) | After rebuilding inside the phase's processing, the game does not rebuild when the phase ends |
| If only battle flags remain, there are no enemies, and choices are shown, the flags are ignored (`battle_leftovers`) | The game sometimes does not set the battle flags back to `False`, and relying on them would leave no way out of the facility (VERIFICATION.md [§3.67](../../verification/3.67.md)). The values of the flags are not changed |
| `in_shopping` is not in `BUSY_FLAGS` | It stays `True` just from entering and leaving a shop, and choices would stop appearing inside a shop owned by the protagonist |
| Buttons left in the save by a previous version are identified by `our_labels` (the facility's name and wording) and removed | Buttons without a mark can be identified only by their wording |
| Just before writing, one place checks that the image matches the standing position (`keep_saved_background`) | The game does not update `location_image` on entering a MOD facility (GAME.md [§2.3](../game/ui.md#23-steps-for-changing-choices)). Nothing is changed when the image is empty, the facility at the standing position cannot be obtained, or that facility has no image yet |
| The entrance's image is found by replacing only the facility name in the path of the current image (`picture_beside`) | Images are saved in folders named after the facility. The value is emptied only when there is no other way (whether a load redraws an empty one is unconfirmed) |
| For a `keep_inside` facility, the running `location_image` is not swapped | It is the screen background itself, so the background would visibly switch at every save |
| The battle flags and the enemy data are also removed from the save | If a match is finished while at the entrance, the game cannot obtain the match's progress (`current_phase`) from the facility, and a `KeyError` stops the thread. If only the enemy data is left, it gets mixed into the next battle |
| The companions' locations (`current_location` of `npcs`) are not rewritten | On load the game places companions again in the facility where the protagonist is |
| During a save, the id of the facility the protagonist was in is kept (`saved_inside` of `hide`) | The game sometimes truncates the id it writes to the standing position to `'mod'`. The kept id is written to `.place`. `keep_saved_location` remains as a public function but is not called |
| The standing position is checked after a load (`repair_player_location`) | If the protagonist is in a facility that is not rebuilt, the protagonist is moved to the entrance |
| The record's `config` is also put back into a facility that a MOD built earlier during the load (`_bring_back_config`) | Otherwise the arena's win-loss record would be lost at the next save (VERIFICATION.md [§3.126](../../verification/3.126.md)) |
| The copy for `plain` (`sync_plain`) uses the same dict object as the instance for `config` | Whichever one the game writes to, the change is reflected in the same dict and stays in the record |
| During a save the copy is hidden with `_RosterView` (`veil_plain`) | If it were removed from the dict, the game would get a `KeyError` when referring to the facility id while the save runs on another thread |
| If a `mod:` facility remains in the dict to be written, it is removed from the copy and a `WARN` is logged | If it were written to `world_data.json`, it would also appear in the playthrough of another protagonist in the same world (GAME.md [§2.9.1](../game/quest.md#291-where-the-data-is)) |
| When `change_background_image_from_location_id` is given a MOD facility's id, the function that looks up the image by facility name is called instead (only while the protagonist is inside that facility) | The original function has a bug in the game: it reads the nonexistent `self.app` and always raises `AttributeError`. For other ids the exception is caught and processing continues (the image just does not change) |
| It is removed and put back in the order set by `_savecopy` relative to the rest of a conversation ([§5.7](modnpc.md)) | Both rewrite the same items of `game_variables` |

The test is `test_modfacility.py`, and what has been confirmed in the real game is in VERIFICATION.md [§3.62](../../verification/3.62.md) and VERIFICATION.md [§3.63](../../verification/3.63.md).

<!-- ja-source: 0=da39a3ee5e 1:5.8=4597e3bb30 2=ea9e822e5b 3=be48026e9f 4=c236c6a6fc 5=d0f261480f 6=776aa8750f 7=0a670bae8d 8=c89a283be9 9=17673d7362 10=8f95fda640 11=314b8491fa 12=e1fffcec51 13=c52e6e0493 -->
