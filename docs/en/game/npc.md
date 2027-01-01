# Creating and removing NPCs

For an NPC whose data must not remain in the save, use the loader's `modnpc` (TECH.md [§5.7](../tech/modnpc.md)).

## 2.22 An NPC leaves through `config['is_dead']`

```python
character.config = {"level_of_detail": 2, "is_player": False,
                    "is_dead": True, "difficulty_level": 4}
```

When `is_dead` is True, the NPC is no longer shown as a conversation partner or as someone to call.
The NPC stays in the facility's list of characters (`Facility.characters`), and the game's code that reads the list checks `is_dead` and excludes them.
References to the NPC are kept, so no inconsistency occurs, and setting it back to False makes them appear again.
There is no need to move them to another facility with `move_npc_to_facility`.

The game writes `True` when a character's HP reaches 0 in battle (`BattlePhaseManager.check_character_death`).
To keep an opponent alive, set it back to `False` before `BattleEndManager.execute`.
`execute` calls `save_game` inside, so setting it back later leaves a save with `True`.

- Do not use it on the owner of a facility (`Facility.owner`). The facility would have nobody to talk to
- `state` has nothing to do with death (it is always `''`)
- HP is `current_hp` / `max_hp` / `original_max_hp`. It is a separate value from `physical_integrity` ([§2.19](growth.md#219-stamina))

## 2.23 Creating an NPC

```python
from instantale_modloader import npcs

npc_id = npcs.make_npc(app, fields, area_id, facility_id,
                       config={"level_of_detail": 1}, write=write)   # None if it cannot be made
```

In `fields`, pass only the fields whose values you specify among the 33 fields below.
`make_npc` sets the id and location fields.
Do not implement the same processing in a MOD without `make_npc`.

| What `make_npc` does | Reason |
| --- | --- |
| Uses the larger of the highest existing id + 1 and `index['npc']` as the id, and advances `index['npc']` after creating | The game assigns sequential ids from `index['npc']` to the residents of a new town and overwrites an NPC that already has the same id (VERIFICATION_LOG.md [§2.77](../../verification/2.77.md)) |
| Overwrites `NEW_NPC_TEMPLATE` with `fields` | Keeps the order of the fields |
| Writes the raw data to both `save_data_dict['npcs']` and `world_dict['npcs']` (a copy is written to the latter) | They are separate dictionaries. `generate_character` reads the former |
| Creates the `Character` with `World.generate_character(id, data)` | If that fails, it calls the `Character` constructor directly, and if that fails too, it removes the data it wrote and returns None |
| Places them in the facility with `move_npc_to_facility` | Even if this fails, the NPC remains in the world |

The NPC stays in the save as ordinary game data and does not disappear when the MOD is removed.

### Constraints when creating an NPC

- **Every key is required**. The values may be empty. If any of the six keys of `ability_scores` (strength / dexterity / constitution / intelligence / wisdom / charisma) is missing, `generate_character` raises `KeyError` (VERIFICATION_LOG.md [§2.72](../../verification/2.72.md))
- Decide the name before `generate_character`. To change it later, rewrite every dictionary keyed by id (example: `120_`). If you change only `self.name` of the `Character`, the next save restores the original name
- On a load, `generate_character` regenerates the `Character` of each NPC in the town in the frames after `load_game_new` returns. Values written directly to a `Character` right after a load do not remain
- A companion (`game_variables.party`) requires raw data (the dictionary in `save_data_dict['npcs']`). If an NPC without raw data is added, its `Character` cannot be created on a load. Companions' ids are also registered in `areas/<area>/adventurer_npcs`

| Function | Note |
| --- | --- |
| `World.generate_character(id, value)` | Does not create a new NPC. It looks up raw data by id, so an id that does not exist raises `KeyError` |
| `save_area_json:generate_npc(...)` | Does not create an NPC. It returns `world_dict` |
| `scripts.characters:Character(...)` | Can be called directly. Pass `life_log` / `current_log` / `memory` / `knowledges` as lists and dictionaries. Passing None raises `TypeError` in the processing that generates the NPC's first line at the start of a conversation |

### Detail generation

The game generates and sets HP, skills and the portrait just before a conversation.
This runs only when `config['level_of_detail']` is 1.
A value of 2 is treated as already generated. The default of `make_npc` (`DEFAULT_CONFIG`) is also 2, so pass 1 when you create an NPC with these values empty.

```text
ConversationStartManager.generate_npc_detail_and_ready (another thread)
  → InstantaleApp.generate_npc_detail(character_instance)
```

- It writes the LLM's response (`speech_style` / `archetype` / `skills`) to `save_data_dict['npcs'][id]`, sets the skills (`通常攻撃` (Normal Attack) / `逃げる` (Escape)), HP and portrait, and sets `level_of_detail` to 2
- `speech_style` is generated in up to 10 characters and overwrites the value set before. For NPCs created with the loader's `modnpc`, the speech style the MOD wrote is kept (TECH.md [§5.7](../tech/modnpc.md))
- For an id with no raw data, the thread ends with `KeyError` and the screen stops in the waiting display
- **Nothing is generated before a battle**. If the enemy's turn comes with empty skills, a `Literal[]` with no options is created and raises an exception (VERIFICATION_LOG.md [§2.40](../../verification/2.40.md)), and an `image_src` of `None` raises an exception on assignment to a `StringProperty` (VERIFICATION_LOG.md [§2.42](../../verification/2.42.md))
- For an NPC that may take part in a battle, run one conversation first or set values for `skills` and `image_src`

A game NPC right after generation (`level_of_detail` of 1) has `experience_level` (51 at difficulty 48), `age` (always 20), the ids of its current location, and relationship values (affinity 0, `警戒心がある` (wary), `初対面` (Stranger)).
`speech_style` is null.

`age` stays 20 through later conversations, loads and the passing of days.
It is not passed to the prompts.
The structures returned by the requests that generate NPCs (`create_settlement_detail` / `master_ai_npc_generater`) have no age field either.
Even if `age` is added to the structure, the game does not read it and writes 20.

`age` affects strength.
`Character.set_attributes` multiplies maximum HP and attack power by the return value of `Character.check_age_status_decrease`.

| Age | up to 49 | 50 | 55 | 60 | 65 | 70 | 71 | 72 | 75 | 80 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Multiplier | 1 | 0.99 | 0.94 | 0.77 | 0.5 | 0.12 | 0.03 | -0.06 | -0.37 | -0.97 |

- The same multiplier applies to the main character and to NPCs. For the game's own NPCs, who are all 20, it is 1
- It is not applied on load. Even if the save's `original_max_hp` holds a value that was multiplied, loading brings the original value back
- A MOD that sets an NPC's `age` to 50 or more has to keep this multiplier away (`ages.py` of `132_`; VERIFICATION.md [§3.178](../../verification/3.178.md))

### What the game searches to find characters

| Processing | What it reads |
| --- | --- |
| The `会話する` (Talk) list (`DisplayTalkChoice.update_button_display`) | Compares the `.location` of everyone in `world.characters` with the current facility. Adding to `Facility.characters` does not make them appear. To show a `Character` created directly with the constructor, assign the runtime `Facility` to `.location` (`modnpc.place` does this) |
| Saving | Everyone in `world.characters`. If there is an id with no raw data, the save fails with `AttributeError`. Saving runs on another thread, so if you remove an entry from `world.characters` only during the save, the game's id lookups running at the same time raise `KeyError` |

Calling `load_game_new` directly skips the LLM initialization (`AIManager(app, config).set_ai_models()`). The send functions stay None, and `conversation_starter` raises an exception.

### The order of the fields

A save writes the fields of the dictionary to JSON in their order, and the save editor shows them from the top.
If the order changes, the display breaks even when every field is present.

| # | Field | | # | Field | | # | Field |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `name` | | 12 | `experience_point` | | 23 | `look` |
| 2 | `id` | | 13 | `original_max_hp` | | 24 | `memory` |
| 3 | `category` | | 14 | `max_hp` | | 25 | `life_log` |
| 4 | `profile` | | 15 | `current_hp` | | 26 | `current_log` |
| 5 | `personality` | | 16 | `age` | | 27 | `relationship` |
| 6 | `look_description` | | 17 | `skills` | | 28 | `initial_location` |
| 7 | `speech_style` | | 18 | `equipments` | | 29 | `config` |
| 8 | `job` | | 19 | `weakness` | | 30 | `current_area` |
| 9 | `state` | | 20 | `location` | | 31 | `current_location` |
| 10 | `ability_scores` | | 21 | `inventory` | | 32 | `knowledge` |
| 11 | `experience_level` | | 22 | `image_src` | | 33 | `display_position_in_battle` |

- Fields 30 to 33 are added after play starts. The preset `world_data` has 29 fields
- `knowledge` is a list (`[]`), not a dictionary
- To keep the order, only overwrite the values of a template that has every field. `dict.update` does not change the position of an existing key
- A field in `fields` that the template lacks is appended at the end and breaks the order. In that case `make_npc` writes a log entry

<!-- ja-source: 0=da39a3ee5e 1=4395d2b7aa 2:2.22=473531ac79 3:2.23=47b5d77c84 4=e3ba1e3bc7 5=c37de95f02 6=cfdb2dc35c 7=6d259df785 -->
