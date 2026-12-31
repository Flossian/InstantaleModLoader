# World data and saves

Quest data is in [§2.9.1](quest.md#291-where-the-data-is). Adding and retiring NPCs is in [§2.22](npc.md#222-an-npc-leaves-through-configis_dead) and [§2.23](npc.md#223-creating-an-npc).

| File | Variable at runtime | Contents |
| --- | --- | --- |
| `worlds\<world>\world_data.json` | `app.world_dict` | The data of the world. It provides the initial values of a new protagonist's save. The verification records call it the "skeleton" |
| `saves\<world>\savedata.json` | `app.save_data_dict` | The save data. It stores the result of play. There is one per world |

- Write changes that are limited to one playthrough only to the save data. What is written to `world_data.json` carries over to the next protagonist (§2.32)
- During play, the game refers to the objects (`app.world` / `app.player`) (§2.7)

## 2.7 Data structure of the world

```text
app.player.location      -> Facility   app, characters, choices, config, connections,
                                       description, facility_type, id, name, owner, parent_node
app.player.current_node  -> Node       facilities(dict), entrance_facility, ...
app.player.current_area  -> Area       name, descriptions, bgm, resident_npcs, size, ...
app.world.characters     -> {id: Character}    Facility.owner is this id (str)
```

The current location is an attribute of `app.player`, not of `app`.

| Item | Specification |
| --- | --- |
| Location of facilities | Nested as `areas[id].nodes[nid].facilities[fid]`. The `node` of `initial_location` can be null, so search all nodes (`ui.find_facility`) |
| Facility id | Unique only within an area. To identify a facility across the world, use the pair `area id/facility id` |
| `Facility.characters` | The same id can appear more than once (`['69', '69']`). Remove duplicates when choosing a speaker |
| `Character.id` | The value is kept when the object is copied, so it identifies a character even in code that may receive a copy. Whether it matches the key of `world.characters` for every entry is unconfirmed, so do not assume it |
| `Area.size` | Cannot be obtained from the runtime object. Use `save_data_dict["areas"][id]["size"]` (VERIFICATION_LOG.md [§2.83](../../verification/2.83.md)) |

### `facility_type`

| Kind | Values |
| --- | --- |
| Facilities with an owner | `guild` (`ui.find_guild`) / `inn` / `general_store` / `specialty_shop` / `blacksmith` / `medical_facility` / `administrative_office` / `underworld_office` / `colosseum` / `slave_market` |
| Passages with no owner | `entrance` / `exit` / `ward` / `location` |
| Others | `dungeon_location` (quest dungeons) / `training_facility` (rare) / `free` ([§2.21](facility.md)) |

### Data types right after a load

| Item | Right after a load | During play |
| --- | --- | --- |
| `player.current_area` | The area id as a string (`"7"`) | An `Area` object |
| `player.location` | The facility id as a string (`'106'`) | A `Facility` object |
| `app.world.characters` | Almost empty (VERIFICATION_LOG.md [§2.81](../../verification/2.81.md)) | `{id: Character}` |

This difference is the cause of bugs where "it works in a new world but not after loading".
Get the current location with `ui.current_area` / `ui.current_facility`.
Both resolve the value to the object even when it is an id string.

Flags such as `app.in_shopping` are stored in the save and can remain `True` without being cleared.
Determine which screen is displayed from the actual state of the screen, not from a flag.

## 2.16 Saves

- The player has no way to save at an arbitrary time. The game overwrites the save with `save_game` on every action
- `save_game` returns only after writing to the file is complete
- There is one date per world (`world.days_elapsed`; `world_data.days_elapsed` in the save). `InstantaleApp.elapse_days(days)` advances it ([§2.18](travel.md))

Both `savedata.json` and `world_data.json` are obfuscated in the same way.

```python
plaintext  = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
cipher[i]  = plaintext[i] ^ b"Instantale_Save_Key_2026"[i % 24]
```

The functions the game uses to read and write the files are in `scripts.save_codec` (`xor_with_key` / `read_obfuscated_json_file` / `write_obfuscated_json_file` / `read_json_with_obfuscation_fallback`).
A tool that rewrites saves must check, every time before writing, that decrypting and re-encrypting gives back the original data, and must not write if it does not.

The game has no way to go back to an earlier save.
A MOD's saved data and the save differ in two cases.

- The game terminated abnormally between the MOD writing a value and the next `save_game`
- The player replaced the save file with an earlier copy they had kept

Just loading a save does not call `save_game`, and `savedata.json` does not change (VERIFICATION.md [§3.188](../../verification/3.188.md)).
To keep the two consistent, write after `save_game` returns, and discard unwritten values in `World.__init__` (called on loading and on starting a new game).

## 2.28 There are two raw-data dictionaries, and some data added during play is stored in only one of them

- All data in `app.world_dict` is also in `app.save_data_dict`. No facility or NPC exists only in `app.world_dict`
- What exists only in the save data is the facilities, NPCs and dungeons added during play (VERIFICATION.md [§3.172](../../verification/3.172.md))
- The numbering counters (`index`) advance to the same values in both. There are 6 counters: `area` / `node` / `facility` / `npc` / `item` / `quest`
- On loading, the `index` in `app.save_data_dict` advances to the values in `world_data.json` before `World.__init__` runs. To get the values of the opened save itself, read `savedata.json` (confirmed in the game on 2026-12-31)

Quest dungeons being absent from `app.world_dict` is by design in the game, and you can travel there as is.
A facility or its owner NPC being absent from `app.world_dict` causes the symptom below (VERIFICATION.md [§3.106](../../verification/3.106.md)).

### Symptom: Trade raises `KeyError` in a shop added during play

```text
File "instantale.py", line 3080, in shopping_start_method_1
KeyError: '229'
  area_id = '8'   node_id = '32'   facility_id = '229'
```

The processing of `売買する` (Trade) gets the facility from `app.world_dict`.
Copying the facility and its owner NPC to `app.world_dict` makes the trade screen open in the same shop without a restart, and the copied data is also saved to `world_data.json`.

- The 3 ids above are local variables of the game's function and are not arguments of `shopping_start_method_1`. A fix should identify the target from the key of the `KeyError`
- Do not assume the key is a facility id. Numbers are assigned per kind, so the same number exists in other kinds too. In a shop whose whole node is missing, the `KeyError` is raised for the node id

### Duplicate facility ids in dungeons

| | A town's initial quests | Quests searched for during play |
| --- | --- | --- |
| Function | `save_area_json:generate_quest_area` | `World.generate_quest_area` |
| `index['area']` / `index['node']` | Advances | Advances |
| `index['facility']` | Advances | Does not advance |

`World.generate_quest_area` assigns facility ids starting from the value of `index['facility']`, but does not write the assigned count back to the counter.
The next dungeon therefore starts from the same number too (VERIFICATION.md [§3.153](../../verification/3.153.md)).
A facility id only has to be unique within an area, so no data is overwritten.
The exception is right after loading.
Loading a save made in the middle of a quest, in a dungeon whose numbers overlap, can turn the current location into the facility with the same number in another dungeon (moving to the next place corrects it).
`152_` advances the counter before and after a dungeon is generated.

### Order of fields and missing fields

The top-level keys are `areas` / `index` / `language` / `npcs` / `quests` / `story_quests` / `version` / `world_data`.
The save data also has `game_variables` and `player_data`.
`free_facility_enabled` and `free_facility_programs` exist only in worlds that use freely generated facilities.

Do not copy or compare on the assumption that all fields are present.
Even data the game itself generates has missing fields (VERIFICATION.md [§3.172](../../verification/3.172.md)).

- Facilities have 8 fields, but some lack `tier`
- NPCs have 33 fields, but NPCs generated during play lack `speech_style`. `world_data.json` also has some with 29 fields, without the last 4
- Areas have 13 fields, and the fields come in 2 orders. Some have `guard_npc` only in `world_data.json`

`world_data.json` is also rewritten at every save during play.
The function that writes it is `scripts.save_codec:write_obfuscated_json_file`. The loader's `modfacility` hooks this function and excludes facilities whose id starts with `mod:` from the write.

## 2.32 After the protagonist dies, you can create a new one in the same world

When a new protagonist is created, the game rebuilds `savedata.json` from `world_data.json`.
Level, date, quest records and NPC memories return to the values in `world_data.json`.

### Functions called at the start

| Function | When it is called |
| --- | --- |
| `InstantaleApp.load_game_new(world_name)` | Loading from the title screen (continue) |
| `scripts.hud.hud_charamake:CharacterCreateScreen.start_story(instance)` | Confirming the creation screen |
| `InstantaleApp.start_game(world_name)` | Only after the creation screen. It is not called when continuing (VERIFICATION.md [§3.129](../../verification/3.129.md)) |

Processing order inside `start_game`:

1. Calls `scripts.create_world:CharacterVM.to_dict()` of the creation screen. The return value contains the new protagonist's `name`
2. Builds the save data from `world_data.json` and calls `World.__init__`. At this point the save data does not have the protagonist's name yet (the loader supplies the name from step 1. TECH.md [§5.4](../tech/state.md))
3. Calls the protagonist's `Character.__init__`

If you create a new protagonist without closing the game, `app.player` still points at the previous protagonist when `start_game` is entered.

### Identifying a playthrough

The save data has no playthrough id.
`original_ability_scores` and `age` in `player_data` also change during play (VERIFICATION.md [§3.172](../../verification/3.172.md)).
What does not change is `name` / `category` / `look_description` / `image_src`.

If you use only the world name as the key for a MOD's saved data, the previous protagonist's buildings and contracts carry over to the new one.
Store data with the same lifespan as the save under a world × protagonist key (`state.playthrough_key`. TECH.md [§5.4](../tech/state.md)).
Creating a protagonist with the same name gives the same key, so the loader archives the old saved data when a new protagonist starts.

### Do not write to `world_data.json`

If a MOD changes the list of adventurers (`adventurer_npcs`), current location (`current_area` / `current_location`), level or affinity in `app.world_dict`, the next protagonist's world starts from those values.

- Write changes that are limited to one playthrough with the loader's `npcs.save_stores` / `npcs.set_location` / `npcs.enroll(..., skeleton=False)` (VERIFICATION.md [§3.53](../../verification/3.53.md))
- Items a MOD gave to a companion can also end up in that NPC's inventory in `world_data.json`

Even without MODs, part of the result of play remains in `world_data.json`.
The game stores data it generates during play in both `app.world_dict` and `app.save_data_dict` as the same object.
Until the next load, changes to that object are reflected in both (VERIFICATION.md [§3.161](../../verification/3.161.md)).

- The same objects are: the characters, `nodes`, `adventurer_npcs` and quests on arriving at an ungenerated town; `skills` and `image_src` of a character you talk to for the first time; a shop's `goods`; a colosseum opponent's `enemy_data`; and so on. The numbering counters in `index` stay the same object from the first save on
- What remains is the relationship strings (such as `同行中`, traveling together), conversation counts, records (`current_log` / `life_log`), and a current location that points to a quest dungeon. A companion's inventory remains only if the companion was hired after you arrived at that town and before the next load
- Conversations with residents who were already there leave nothing
- `152_` replaces the objects on the `app.world_dict` side with copies right before each save (except `index`)

The loader does not correct the values in `world_data.json`.
They cannot be distinguished from values the player wrote on purpose, for example with a save editor.
If a new protagonist's world contains records of interaction with a protagonist from the start, the loader writes one line to the log (`npcs.install_trace_notice`. TECH.md [§3.2.3](../tech/shared-code.md)).

## 2.15 A character name is used unchanged in a file path

```text
worlds/<world>/characters/<character name>/
```

If a name contains a character that cannot be used in a Windows path (`< > : " / \ | ? *`), `os.makedirs` raises `OSError`.
Names generated by the LLM can contain quotation marks.

- The exception is raised on a background thread, so the game does not terminate. The image is not generated, and the same exception is raised every time that NPC is involved
- Five functions build a path from the name (`generate_and_write_character_detail` / `generate_character_image` / `generate_character_image_from_enemy` / `generate_enemy_image_from_character` / `delete_world_character_images`). Fixing them separately makes the paths for writing and deleting inconsistent
- The name is set only in `scripts.characters:Character.__init__` (called for generation, presets, the protagonist and loading). Fixing `self.name` here makes the paths of all five functions consistent
- Windows strips trailing spaces and periods from a path without an error. Remove them before using a name in a path

Two things fix this problem.

| What fixes it | How |
| --- | --- |
| `110_` | Replaces characters in the name itself with full-width ones in `Character.__init__`. The save and the on-screen display change too |
| The game (from main_024) | `sanitize_path_name(name)` (`scripts.functions` and `save_world_json`). It replaces with the same full-width characters as `110_` |

Unconfirmed: whether the game fixes the name itself or only the path.
Also whether the same problem occurs with the world name (`worlds/<world>/`).

<!-- ja-source: 0=da39a3ee5e 1=98f5ebc2c2 2:2.7=0b13bf10e0 3=0a7acc656d 4=1ac2d369cd 5:2.16=fe5929d797 6:2.28=e850117012 7=49df8e1aef 8=d2c2b72179 9=177df0951d 10:2.32=1b9c449aba 11=f28a2ce9d2 12=845ef3825e 13=182c5e330a 14:2.15=27c23d7b9d -->
