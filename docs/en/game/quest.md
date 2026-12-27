# 2.9 Quests

## Key points

- Quest data is stored in three places. During play the game reads `app.world.quests`; `app.save_data_dict['quests']` is what is written to the save (§2.9.1)
- Use the game's screens to generate and show quests. If you build a manager's arguments yourself and use a wrong value for `quest_type`, `KeyError` is raised
- The content of one turn during a quest is decided by `turn_resolution` in the return value of the referee (the LLM call that judges the progress of a quest, `quest_referee_with_free_action`)
- A town's facilities and residents and its first three quests are generated the first time the town is visited

## 2.9.1 Where the data is

| Stored in | Contents | Written to |
| --- | --- | --- |
| `app.world.quests` | `{id: Quest}`. Every quest of this playthrough | nowhere |
| `app.save_data_dict['quests']` | `{id: dict}`. Every quest of this playthrough | `savedata.json` |
| `app.world_dict['quests']` | `{id: dict}`. The quests at the time the world was generated | `world_data.json` |

The game does not copy values written to `app.world.quests` to the other two places.

| Purpose | Write to |
| --- | --- |
| Change it only while playing | `app.world.quests`. It is lost on a load, so write it again after every load |
| Keep it after a load | `app.world.quests` and `save_data_dict['quests']` (`ui.set_quest_value` / `ui.quest_stores`) |
| Change the difficulty | Same as above. The difficulty passed to `random_quest_generator` is reflected only in the prompt |

Do not write to `world_dict`.
It would also apply to a new protagonist started in the same world.
To detect the id of a newly added quest, check both `app.world.quests` and `save_data_dict['quests']`.

`get_quest_difficulties(area, world)` reads `app.world.quests`.
Shop stock, prices and enemy strength are decided from this function's return value, so a difficulty written to `app.world.quests` is reflected in them as well ([§2.13.1.1](shops.md#21311-the-lineups-tier-is-determined-by-the-difficulty-of-the-areas-quests)).

### Fields of a quest

| Field | Contents |
| --- | --- |
| `quest_title` / `request_summary` / `client_statement` / `area` / `events` / `enemies` / `boss` | Output of the LLM that generates the quest (return type `QuestStructure`) |
| `client_name` | The name as a string. It is not associated with an NPC that exists in the world. "Role and name", "name" and "role only" are mixed |
| `neighboring_settlement_id` | The id of the area to return to after the quest. It can differ from the area where the quest was accepted |
| `quest_area_id` | The id of the dungeon's area. One area is added per quest |
| `config.status` | `incomplete` / `completed`. The data of a completed quest is not deleted. The value after abandoning one is unconfirmed |
| `quest_type` | `normal_quest` and so on. A different set of values from the `settlement_quest` / `story_quest` passed to `QuestChoiceManager` |

When the game writes the quest in progress (`current_quest_data`) to the save, it does not write `quest_type`.
Loading a save made in the middle of a quest makes it `normal_quest`, and completing a story quest leaves its entry in `story_quests` as `incomplete` (reproduced without MODs. `152_fix_small_bugs` fixes it. VERIFICATION.md [§3.153](../../verification/3.153.md)).
After loading, `current_quest_data` is a separate object from the `Quest` in `world.quests` / `story_quests`.

Do not add fields of your own to the quest data.
Store a MOD's records in `state\`.

## The quest board

`DisplayQuestChoice` builds the choices of the board.
It shows the `incomplete` quests in `quests` of the area where the protagonist currently is (`neighboring_settlement_id` is not read).
`クエストを探す` ("look for a quest") appears only when there are fewer than two unfinished quests.

| Button | spec |
| --- | --- |
| A quest of the town | `QuestChoiceManager('settlement_quest', id)`. Looks up the id in `world.quests` |
| A story quest | `QuestChoiceManager('story_quest', id)`. Looks up the id in `story_quests`. Its ids start at 0 and overlap those of the town's quests |
| Look for a quest | `QuestSearchManager()` → `DisplayQuestChoice.generate_random_quest()` |

To open the board from a MOD, pass `DisplayQuestChoice` to `process_choice`.

### Quests made on the board, and deleting them

Use `ui.remove_quest(app, quest_id)`.
It removes the quest from five places: `world.quests`, the list in the town's `Area.quests`, `save_data_dict['quests']`, and the dungeon's area (`world.areas` and `save_data_dict['areas']`).
If the data in `save_data_dict` remains, a load restores the quest.
The ids of deleted quests and areas are not reused (VERIFICATION.md [§3.169](../../verification/3.169.md)).

## Town generation and quest difficulty

When a world is generated, a town has only its name, overview and connections.
When the protagonist moves to the town for the first time, `AreaMoveManager.method_1` generates the facilities → residents → three quests → BGM in that order, and `level_of_detail` becomes 1.

The range of quest difficulty is fixed by the town's id. It does not depend on the player's level or how far the story has progressed.

| Town id | 0 | 1 | 4 | 2 | 5 | 7 | 3 | 6 | 8 | 9 and up |
|---|---|---|---|---|---|---|---|---|---|---|
| Difficulty | 1 to 5 | 3 to 10 | 11 to 18 | 19 to 27 | 28 to 36 | 37 to 46 | 47 to 56 | 57 to 66 | 67 to 76 | 1 to 76 |

The first three quests choose their difficulty from the range with `random.sample`, and `クエストを探す` with `random.randint` (for towns with id 9 and up, the latter is unconfirmed).

## Common failures in generation

| Failure | Cause | Remedy |
| --- | --- | --- |
| A town without a required facility (inn, guild, town hall, clinic, general store). Common with Claude Haiku | The prompt says they are required, but the return type does not enforce it and the game does not validate it. The prompt instructs the model to write `facility`, a value that the return type's `type` does not have | `153_` (VERIFICATION.md [§3.155](../../verification/3.155.md)) |
| Quest generation never ends with a local LLM (quests on the board, and quests made together with a town) | The enemy array in the return type has no maximum number of items, and the model keeps outputting enemies until the context length runs out | `139_` (VERIFICATION.md [§3.81](../../verification/3.81.md)) |
| A resident written in the LLM's response does not exist in the world | The game does not add `residents` to the world data (it does add `adventurers`) | None |

## Flow of one quest

```text
QuestChoiceManager → QuestStartManager.start_quest()     app.current_quest_data = <Quest>
  → QuestPhaseManager                                    the referee decides the next processing, every turn
       ├ BattlePhaseManager → LootPhaseManager           battle and loot
       ├ QuestEventManager                               field events
       └ QuestEncounterFinalBoss                         meeting the final boss ("challenge")
  → QuestEndManager                                      "return". Completes everything up to the reward
```

- Loot (`漁る`, "rummage") is processed before the quest completes
- After completion the protagonist is placed at the entrance of the area to return to. The only choices there are moves, with no talk or carriage button. Do not judge whether the protagonist is back in town by whether those buttons exist
- When the area where the quest was accepted differs from the area to return to, the protagonist's node (`current_node`) keeps the value from before the move (VERIFICATION.md [§3.150](../../verification/3.150.md))

## The referee

### Return value

```text
game_master_statement
  narration         the narration
  move_to           the name of a location in the quest's area / None
  turn_resolution   the fields depend on the value of type
      battle / encounter_final_boss    has enemies (a list of names)
      field_event / take_a_rest / nothing_happens / call_free_action
      retire_from_the_quest / return_after_completion
party_member_statements   [{speaker, statement}]
```

If you return a copy with `turn_resolution` replaced (`model_copy(update=…)`), the game proceeds with the replaced content.

### Options available to the referee

The referee's return type is rebuilt every turn, and its options for enemies and field events are only those not yet used.
When no options are left for it, `field_event` is removed from the alternatives of the return type.
While the final boss remains, `return_after_completion` is not among the alternatives of the return type (after the boss is defeated, unconfirmed).

The remaining enemies and field events can be obtained from the argument `quest_data` (`app.current_quest_data`).

| Field | Contents |
| --- | --- |
| `remaining_miniboss_list` / `remaining_boss_list` / `remaining_event_list` | The list of names of the remaining enemies or events. A mid-boss is removed when its battle starts |
| `remaining_normal_battle_count` | The number of battles with ordinary enemies that remain |
| `boss` | `{"type": "boss", "data": {"name": …}}`. The name is `name` inside `data` |
| `area.locations` | The list of location names. The entrance (`<エリア> - 入口`, the area name plus "entrance") is not included |

### Rules that the return type does not enforce

The return type does not enforce the following rules, so the referee sometimes does not follow them.

| Rule | Actual behavior | MOD that enforces it |
| --- | --- | --- |
| Mid-bosses come before the final boss | The final boss is sometimes reached with mid-bosses remaining | `412_` |
| Proceed through the locations in order (not written in the prompt either) | Locations are sometimes skipped, and the party sometimes goes back to an earlier one | `414_` |

- If `move_to` equals the current location, no move takes place. When a move and an encounter are returned in the same response, the encounter is processed after the move
- If the referee's response contains the same final boss twice, the enemy keys become `<名前>1` and `<名前>2` (`<名前>` is the name). The enemy images are drawn after `start_battle` returns

### Choices during a quest

The string of the pressed choice is passed as it is to the referee's argument `player_action`, recorded in `quest_log`, and included in later prompts.
Five prompts make the LLM generate choices: `quest_starter`, the referee, `quest_battle_log_summarizer`, `field_event_evaluator` and `quest_referee_event_resolve`.

## Success or failure of field events

```text
QuestEventManager
  → field_event_evaluator            certain_success / certain_failure / roll_required
                                     with roll_required: credibility(1-10) and reference_attribute (one of six abilities)
  → the game converts it into a chance of success and decides with a random number
  → quest_referee_event_resolve      receives only success or failure and generates the text of the outcome
```

- The upper limit of the chance is `credibility × 10 + 20` (%). About half of the rolls use this value, and the rest are 2 to 40 lower. The condition that lowers it is unconfirmed (VERIFICATION.md [§3.17](../../verification/3.17.md))
- The prompt does not contain the ability scores, and the LLM chooses `reference_attribute` without referring to them. A high score does not raise the chance (`313_` changes this)
- At least nine tenths of inputs are judged as `roll_required`

Free input outside quests is handled by a different mechanism, and the LLM decides the chance ([§2.26](conversation.md#226-rolls-outside-quests-the-master-ais-roll_the_dice)).

<!-- ja-source: 0=da39a3ee5e 1:2.9=4e8a33a3c5 2=14badddea7 3:2.9.1=c2b297b82e 4=7509b866ba 5=88f309a79e 6=d283120366 7=297c40aadf 8=73e1665d52 9=a76520e4c3 10=7a120d1563 11=2d800fe62d 12=25134108eb 13=33590d05f8 14=53b1c9a1fd 15=1d3650f5ad -->
