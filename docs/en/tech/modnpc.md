# 5.7 NPCs owned by a MOD (`modnpc`)

Creates NPCs that exist only through a MOD, and adds prompt text and hooks to regular NPCs.
A MOD's NPC is not written to `npcs` in the save, and no longer exists in the world once the MOD is removed.
An NPC that should remain after that is created as a regular one with `npcs.make_npc` ([§3.2.3](shared-code.md), GAME.md [§2.23](../game/npc.md#223-creating-an-npc)), and the MOD must do the cleanup.

## Usage

```python
from instantale_modloader import modnpc

def apply(ctx):
    modnpc.install(ctx, write=write)          # The common hook. Installed once, no matter how many MODs call it

    modnpc.register("900_my_mod", key="innkeeper",            # the id is mod:900_my_mod:innkeeper
                    fields={"name": "The innkeeper", "profile": "..."}, on={"world": on_world})
    modnpc.register("900_my_mod", npc_id="42", notes=lambda info: "…")   # Add to a regular NPC's prompt

def on_world(info):                           # Right after a save is loaded
    app, npc_id, world = info["app"], info["npc_id"], info["world"]
    modnpc.spawn(app, npc_id, world=world)    # Build the instance and register it in world.characters
    modnpc.place(app, npc_id, area_id, facility_id, owner=True, world=world)
```

| Purpose | Functions |
|---|---|
| Add an NPC defined in the MOD's code, such as a shop owner | `register` → `spawn` → `place` |
| Add NPCs decided during play, such as recruited adventurers | `adopt` and `create` |
| Add text to the conversation prompts | `register(..., notes=…)`. A MOD that uses only this must also call `install` first |

### `modnpc.register(owner, npc_id=None, …)`

Adds one layer and returns the id.
A registration with the same `(owner, npc_id)` replaces the previous one, so it may be called at every injection ([§3.5](lifecycle.md#35-wrappers-are-not-duplicated-on-re-injection-generation-management)).

| Argument | Contents |
|---|---|
| `owner` | The folder name of the registering MOD |
| `npc_id` | A regular NPC's id. With `modnpc.ANY` (`"*"`) it applies to every conversation partner |
| `key` | The key that identifies the MOD's NPC. Passed instead of `npc_id`. The id is the string `mod:<owner>:<key>` |
| `fields` | Initial values of the MOD's NPC, by the save's field names (the 33 fields of `npcs.NEW_NPC_TEMPLATE`). If the record has a snapshot, its values take precedence |
| `place` | `(area id, facility id)`. `spawn` places the NPC in this facility after building the instance |
| `notes` | A function `fn(info) -> str / None` returning text to append to the conversation partner's background (`profile`). It is appended to a copy of the `Character`, not written to the original `profile` |
| `sites` | The set of prompts to which `notes` are added. `NOTES_SITES` if omitted (the five conversation functions; summary and hiring are not included) |
| `priority` | The order in which `notes` are joined. Smaller goes first; for ties, id-specified → `ANY` → registration order. The bundled MODs use −6 to −1 ([§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)) |
| `prompt` | A function `fn(info)` that rewrites the arguments `info["args"]` of the conversation functions (`llm_manager:conversation_*`) directly (GAME.md [§2.24](../game/conversation.md#224-giving-an-npc-in-a-conversation-knowledge)) |
| `on` | Hooks per event, `{event name: fn(info)}` |
| `hireable` | Whether the NPC can become a companion. `False` by default |

The `info` passed to `prompt` and `notes` has `site` / `app` / `npc_id` / `character` / `args` / `owner` / `lang`.
Choose the language of the added text by `info["lang"]` (the prompt language, decided by the same rule as `llm.Request.lang`) ([§5.3](llm.md#53-the-shared-llm-module-llm)).
If several MODs return the same text, it is added only once.

### Event hooks (`on`)

`info` has `site` / `app` / `npc_id` / `character` / `args` / `world` / `owner`.
The loader catches exceptions in hooks and logs them, and the hooks of other MODs still run.

| Event | When it is called |
|---|---|
| `world` | Right after a save is loaded. `info["world"]` is the new world |
| `conversation_start` / `conversation_end` | Just before a conversation starts / after the summary is generated |
| `detail` | Before detail generation. For a MOD's NPC, returning `False` skips it |
| `detail_done` | After detail generation |
| `image` | Before the portrait is regenerated. Returning `False` skips it |
| `save` | Just before and just after a save. `args["phase"]` is `hide` / `restore` |
| `party_refused` | After the loader refused to add the NPC to the party |

### Adding to and removing from the world

| Function | Behavior |
|---|---|
| `spawn(app, npc_id, *, world=None)` | Builds a `Character` instance, registers it in `world.characters`, and returns it. Does not rebuild one that is already registered |
| `place(app, npc_id, area_id, facility_id, *, owner=False, listed=True, world=None)` | Places the NPC in a facility. `owner=True` makes the NPC the facility's owner (`Facility.owner`). With `listed=False` the NPC does not appear in the `会話する` (Talk) list |
| `unplace(app, npc_id)` | Undoes the placement in the facility. The facility's owner and the NPC's location return to their original values |
| `despawn(app, npc_id)` | Removes the NPC from the world. A regular NPC is not deleted; only the changes made by `place` are undone |
| `unregister(owner, npc_id=None, app=None)` | Removes a layer. A MOD's NPC is also deleted from the world and the record. Without `npc_id`, removes all layers, `ANY` included |
| `snapshot_all(app)` | Saves snapshots of all MOD NPCs into the record. The loader also calls it at every save |
| `names_in_use(app, skip=(), world=None, save_data_dict=None)` | Returns the list of character names in use in the world |
| `is_hidden(app)` | Whether MOD NPCs are currently taken out of the world for a save. Do not call `place` / `unplace` while it is `True` |
| `is_mod_npc(npc_id)` | Whether it is the id of a MOD's NPC |
| `is_hireable(npc_id)` / `is_unhireable(npc_id)` | Whether it is a MOD NPC that can become a companion / a MOD NPC that cannot |

To start a conversation with an NPC that has not been placed with `place`, the MOD calls `process_choice(ConversationStartManager(app, id), name)`.

### Handle (`Npc`)

`get` returns a handle of the same type for a MOD's NPC and a regular NPC.
Reading or writing an attribute acts directly on the `Character` instance.

```python
npc = modnpc.get(app, "mod:900_my_mod:innkeeper")   # None if it does not exist
npc.is_dead                                         # config['is_dead'] (read and write)
npc.profile / npc.skills / npc.image_src            # The save's 33 fields are properties of the same name
npc.physical_integrity                              # Attributes the loader does not define are also read and written as attributes of the Character
npc.character / npc.config / npc.data / npc.snapshot()   # The Character / its config / the MOD NPC's raw data / the current snapshot
npc.in_world / npc.exists / npc.is_mod
npc.place(area, facility) / npc.despawn() / npc.unregister(owner)
```

- A value written to a regular NPC changes the game's data, and the game writes it to the save. The MOD that wrote it must implement restoring it
- `data` is `None` for a regular NPC. To read or write the raw data, use `save_data_dict['npcs']` directly
- When changing HP, keep the three values `current_hp` / `max_hp` / `original_max_hp` consistent (GAME.md [§2.22](../game/npc.md#222-an-npc-leaves-through-configis_dead))

## Constraints

### Make a name unique within the world

Check `names_in_use(app)` before creating an NPC.
Its return value collects the names in `world.characters`, the raw data of the save, NPCs that other MODs have added to the current world, and the player's name.
If names collide, the portrait folder (GAME.md [§2.31](../game/images.md#231-where-images-and-saves-are-stored)) is shared, and the NPC created later uses the portrait of the existing character (VERIFICATION.md [§3.68](../../verification/3.68.md)).

- When rebuilding, pass your own id to `skip`
- Inside `World.__init__`, call `names_in_use(app, world=self, save_data_dict=save_data_dict)`

### Pass `world` to `place`

While a hook on `World.__init__` is running, `app.world` still points at the previous world.
Without `world`, the NPC is placed in a facility of the previous world. No error occurs, and the NPC does not appear in the `会話する` (Talk) list (GAME.md [§2.23](../game/npc.md#223-creating-an-npc)).
Each time a world is loaded, check whether an NPC is placed by the state of the instance, not by the record.

### Run detail generation before a battle

HP, skills and the portrait are set by the detail generation just before a conversation (`generate_npc_detail`).
Putting an NPC into battle before that raises an exception because of the empty skills or an `image_src` of `None`. Do not put an NPC whose detail generation was skipped by `on["detail"]` into battle either.

### When scanning `world.characters`

- `world.characters` also contains MOD NPCs. Exclude those that cannot be treated like the game's NPCs with `is_unhireable(id)`. `is_mod_npc` would also exclude the hireable ones
- Saving runs on another thread, and during that time iterating over `app.party` does not yield hireable NPCs. Use `ui.party_member_ids` to count members, and `ui.whole_store(app.party)` to read the whole dict

## NPCs created during play (`adopt` / `create`)

```python
OWNER = "900_my_mod"                            # saved in the record, so do not change it

def apply(ctx):
    modnpc.install(ctx, write=write)
    modnpc.adopt(OWNER, ctx, write=write)       # restore the NPCs in the record without calling register for each

npc_id = modnpc.create(app, OWNER, fields, area_id, facility_id,    # create and place. This function assigns the id
                       config={"level_of_detail": 1, "difficulty_level": 12}, write=write)
```

| Function | Behavior |
|---|---|
| `adopt(owner, ctx, *, hireable=True, on=None)` | Restores the NPCs of `owner` in the record on load and on re-injection. `on` also applies to NPCs made with `create` |
| `create(app, owner, fields, area_id, facility_id, *, config=None, enrolled=True, hireable=True)` | Creates one NPC, places it in a facility, and returns the id. Same arguments as `npcs.make_npc`. If `enrolled` is `True`, also registers it in the area's list of adventurers (`Area.adventurer_npcs`). Returns `None` if it could not be created |
| `settle(app, npc_id, area_id, facility_id)` | Moves a hireable NPC to a facility (calls the game's `move_npc_to_facility`) |
| `enroll(app, npc_id, area_id)` | Registers a hireable NPC in the area's list of adventurers |

If you change an NPC's data after creating it (detail generation, adjusting strength), update the snapshot with `snapshot_all`.
Implementation examples are `320_` (hireable) and `339_` (not hireable).

### Hireable NPCs (`hireable=True`)

Hiring, accompanying and leaving use the game's own processing.
Whether an NPC can be hired is decided only by `hireable` in the layer of the registering MOD (`owner`) contained in the id.
If an NPC with the default (`False`) is about to join the party, the loader blocks the call to `add_party_member`.

| Item | Behavior |
|---|---|
| Building | Built with `World.generate_character`. Other MODs' hooks (renaming and so on) also apply |
| Location | The game and other MODs move these NPCs, so `place` is not used. Read from the instance at every save |
| Saving | Also removed from the party, the lists of members who left a battle and enemies who surrendered, and the lists of adventurers |
| Record | Location, the position in the party and its size, the lists of adventurers containing the NPC, the equipped items, whether the NPC left a battle |
| Loading | The id is put back into the party before the game builds the companions. If the party was filled while the MOD was removed, the id is not put back, and the NPC stays in the last town it was in |
| `unload` | Also removes them from the party and the lists of adventurers. The record remains, so re-injecting returns them to the party |

### Non-hireable NPCs (`hireable=False`)

Pass `hireable=False` to both `adopt` and `create`.

- An NPC is not built from a record without a snapshot (the game ended while the NPC was being created). Re-injecting does not rebuild; the existing instance keeps being used
- Use `place` to move the NPC. For an NPC made with `create`, the location in its raw data (`current_location` / `initial_location`) is also changed to the new facility. After `unplace`, the NPC is in no facility, and stays that way after a load
- When an NPC is no longer needed, delete it with `unregister(owner, npc_id, app=app)`
- They can be an enemy in a battle (`BattleStartManager(app, 'specific', [id])`). After loading a save made mid-battle, the enemy is a separate instance from the NPC in `world.characters`, and its `id` is `None` (VERIFICATION.md [§3.98](../../verification/3.98.md))

## Belongings (`items`)

Belongings are `ItemContainer` and `Item` objects, which cannot be converted to JSON as they are.
`modnpc.items_of(character)` converts them into dicts with the same 12 fields as the save, and `modnpc.set_items(app, character, records)` recreates the items from those dicts with the game's functions and puts them back into the belongings.

When you hook a game function that creates an item, do not treat the return value as an item (GAME.md [§2.13.1.5](../game/shops.md#21315-the-return-value-of-the-item-generating-functions-is-not-the-item-itself), VERIFICATION.md [§3.121](../../verification/3.121.md)).
`generate_item_from_item_data` returns `(Item, key)` and `generate_item_from_dict` returns `None`.
Get the item with `items.made_item(function name, return value, args, kwargs)` (`args` are the positional arguments without `self`).

## Data that remains in the save

References that are looked up by id at load time, and raise an exception when the target is missing, are not left in the save.
These are `npcs`, the party, button arguments, enemy dicts and the rest of a conversation.

### Remaining traces

Residents' memories (`current_log` / `life_log`) and the player's memories keep the names of MOD NPCs.
They are text the game wrote, not ids, so removing the MOD causes no exception.
Removing a name would break the sentence or delete regular memories, so they are left as they are.

### The rest of a conversation is not written to the save

If it were written, reading the save with the whole loader removed would crash the game with a `KeyError`, because the conversation partner's id is not in `world.characters` (VERIFICATION.md [§3.162](../../verification/3.162.md)).
So just before the file is written (`scripts.save_codec:write_obfuscated_json_file`), it is removed from a copy of the dict to be written.
The values in the running `app` are not changed.

| Item of `game_variables` | Value written |
|---|---|
| `in_conversation` is a MOD's NPC | `False`. `in_action_in_conversation` is also `False`, and `current_conversation_history` is empty |
| `buttons` / `function_dict_correspond_to_input` in that case | The values from before the conversation (`buttons_backup` / `input_backup`) |
| `buttons` / `buttons_backup` / `buttons_backup_for_shopping` | Buttons that refer to a MOD's NPC are removed. If no button is left in `buttons`, `やめる` (Cancel, `JustSetButtonToNormalPhase`) is put there |
| Any of the three free-input items (`function_dict_correspond_to_input` / `input_backup` / `input_backup_for_shopping`) refers to a MOD's NPC | `FreeInputStart` |
| `pending_employment` refers to a MOD's NPC | `None` |

The removed values are saved in `state\modnpc\<playthrough key>.talk`, and on load they are put back into the save dict after the NPCs are restored.
With the MOD still installed, play resumes on the same screen as before the save.

- They are not put back into a save that was played and saved again without the MOD. This is decided by whether a hash computed from the written items and the elapsed days (`talk_stamp`) matches
- An item whose conversation partner does not exist in the world is not put back. For a list of buttons, only those whose NPC exists are put back
- Loaded without the MOD, play starts from the screen before the conversation. Saves made in the middle of a quest or a battle also load without an exception

## Design reasons

Read this when you change this part of the loader.

```text
Save    snapshot_all → hide → (the game writes; strip_talk_from just before, keep_talk just after) → restore
Load    forget → World.__init__ → on["world"] → restore_world → put_talk_back
```

The record is `state\modnpc\<world×protagonist>.json`, holding `{id: {snapshot, spawned, place}}` per registering MOD (`owner`).
`restore_world` rebuilds and places only the NPCs whose registering MOD has registered a layer.
`forget` (dropping the instances and the copied records of the previous world) runs before `World.__init__`.
A MOD's post-load handler (`after` of `loads.WORLD`) can run inside the hook on `World.__init__`; if the drop came later, `spawn` in that handler would use an instance or an old record of the previous world (VERIFICATION.md [§3.177](../../verification/3.177.md)).
If `World.__init__` raises, the dropped records are put back.
A MOD's own continuing data (a ledger and so on) goes in `state.WorldStore` ([§5.4](state.md)).

| Design | Reason |
|---|---|
| The id is a string starting with `mod:` | The game assigns serial integers as ids, so they never collide |
| The single source of truth is the instance in `world.characters`. There is no feature that changes only what is displayed for regular NPCs | If values were swapped and restored just before a save, values the game wrote in between would be lost. The swapped values could also remain in another world, or be written to the save depending on its timing |
| During a save, `world.characters` and `npcs` in the raw data are swapped for `_RosterView` (a dict that omits the entries in iteration but returns them by id) | If the entries were removed from the dict, the game itself would get a `KeyError` when looking the id up while the save runs on another thread. `"modnpc_lift_roster": false` in `settings/loader.json` disables it (for measurement) |
| `scrub_saved_refs` also removes ids from free input, the party and the enemies | Attributes other than `world.characters` also contain ids. When you find another attribute that contains ids, add it to `SAVED_SPEC_ATTRS` / `SAVED_PARTY_ATTRS` / `SAVED_ENEMY_ATTRS` |
| The current conversation partner (`talking_with`) and the live choices are not removed from `app` | If they were, a save made mid-conversation or with a list open could not be resumed |
| Only the ids that were removed are put back after a save | `world.characters` and the party are updated during a save too. When saves overlap, the last one to finish puts the ids back |
| An NPC is rebuilt only when it has `hireable=False`, its registering MOD registers it again, and the instance is from a previous generation | If a registration by any other MOD discarded the instance, a facility owner would vanish from the list whenever another MOD adds a layer. Because the decision is based on the generation, calling `register` on every redraw does not rebuild |
| Do not implement "register only when there is no layer" | The registry persists across re-injection, so the previous version's `notes` and `fields` would stay in effect. To reduce logging, register only once by using a set that is initialized empty on every `apply()` |
| `replace_if_stale` places the NPC again after detail generation | The game recreates the `Character` after detail generation and replaces `world.characters[id]` |
| `spawn` registers the `plain_data` dict in `save_data_dict['npcs']` and `world_dict['npcs']` | Detail generation writes the LLM's response into this dict. Without it, a `KeyError` stops the conversation thread |
| Replace `speech_style` in the detail-generation response with the one the MOD wrote (`first` of `llm.on_request`) | The game also generates a speech style of up to 10 characters and overwrites the existing one. Restoring it after the write would lose what MODs append to the response (`132_`). NPCs without a speech style keep the game's |
| Built with `level_of_detail` at 1 | At 2, the game judges detail generation to be done |
| The initial relationship is `default_relationship()` | A copy of `DEFAULT_RELATIONSHIP` (its values are the Japanese originals) with the words converted into the game's language by `i18n.game`. In an English world they are `Wary` / `Stranger` |
| Right after `generate_character`, non-hireable NPCs are placed again at the location in the record | The game keeps rebuilding NPCs one at a time in frames after the load. The raw data has no location, so without this they would be placed at the entrance of the first town |
| `names_in_use` does not count NPCs of which only a layer remains | The registry persists when the world changes, so a current NPC would be renamed for having the same name as an NPC from a playthrough loaded earlier |
| `unload` removes the MOD's NPCs from the world before removing the hooks ([§3.10](lifecycle.md#310-reverting-patches-unload)) | If only the common hook were removed, the next save would write them. Re-injecting restores them from the record (`spawn` / `rejoin`) |
| The rest of a conversation and the standing position inside a building ([§5.8](modfacility.md)) are removed in the order of `_savecopy.stage` | Both rewrite the same items of `game_variables`. Writing processes conversation → standing position, and loading the reverse |
| In the rest of a conversation, only registered ids and arguments of a `Conversation…` `PhaseSpec` count as NPC ids | The arguments of `MovePhaseManager` and others hold ids of MOD facilities |
| The common hook copies and swaps the `Character` for `notes` only once | If each MOD implemented it, copies of copies would be made, and the joining order would depend only on the order in which MODs are applied (VERIFICATION.md [§3.113](../../verification/3.113.md)) |

The test is `test_modnpc.py`, and what has been confirmed in the real game is in VERIFICATION.md [§3.59](../../verification/3.59.md).

<!-- ja-source: 0=da39a3ee5e 1:5.7=d8feafe88d 2=a75d0f4183 3=ab70d8fe68 4=e5907446b3 5=0db0beb4bf 6=2836ff6ef6 7=bf33e3c6aa 8=a207eab6f2 9=58ad03819d 10=75dfcd97c4 11=4ea72791b2 12=4d0775f516 13=eccdddc38e 14=1f271013d9 15=8df7dfa08c 16=26b9cafe9a 17=89ada958bb 18=b7543c8d39 19=1baf5bd4a0 -->
