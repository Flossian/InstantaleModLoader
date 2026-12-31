# Conversation and memory

## 2.5 Conversation

A conversation is not a kind of screen but a state of `app` (`app.in_conversation`), and it does not end unless its end processing runs.

### Choices on the conversation screen

- `会話を終了する` (End conversation) is always shown. Its spec is `ConversationEndManager(app, in_conversation_id, finisher, end_text)`, and `args[0]` is the id of the partner
- During a conversation, `app.buttons` normally holds only that one button. Insert a MOD's choices before it (TECH.md [§3.3.14](../tech/choices.md))
- When the player talks to a facility's owner, a button that opens the facility's function is added at the top. The facility types it applies to are hard-coded in `conversation_start_method_3`, and the facility's `choices` is not read (VERIFICATION.md [§3.105](../../verification/3.105.md) / VERIFICATION.md [§3.114](../../verification/3.114.md))

| Facility type | Spec of the added button |
| --- | --- |
| `general_store` / `specialty_shop` / `medical_facility` | `ShoppingStartManagerRemake` (`売買する`, Trade) |
| `blacksmith` | `EquipmentReinforcementStart` |

### Telling screens apart

Use the spec class names of the buttons shown, not their strings.

| Class to check | Meaning |
| --- | --- |
| `ConversationEndManager` is present | Conversation screen |
| `DisplayTalkChoice` is present | The player can choose whom to talk to. The root menu of a facility |
| Neither | Anything else, such as the quest list (`QuestChoiceManager`) or a freely generated facility ([§2.21](facility.md)) |

Do not process a screen that has neither class of button as a known screen.

The `行動` (Action) menu is displayed by a mechanism separate from `app.buttons` (`toggle_to_action_in_conversation` / `toggle_from_action_in_conversation` / `start_battle_with_in_conversation` / `show_npc_item_window`).

### Starting a conversation

```python
app.process_choice(ConversationStartManager(app, npc_id), npc_name)
```

This follows the same path as when the player chooses an NPC, so the portrait, history, relationship values and end processing are all handled by the game's own implementation.
There is no need to go through the NPC list (`DisplayTalkChoice`).
The input string that represents the start of a conversation is `<行動: 話しかける>` (action: talk to).

### Closing a conversation

1. Take the `args` of the `会話を終了する` button, replace only `end_text`, create a `ConversationEndManager` with them, and pass it to `process_choice`.
   `end_text` is free text, and what you write remains in the conversation summary and the life log
2. Wait with the `Clock` until `app.in_conversation` becomes `False`.
   Generating the summary calls the LLM, so this can take up to about 120 seconds

- If you only replace the buttons with those of another screen, `app.in_conversation` is not cleared and the portrait stays on screen
- Closing restores the choices saved at the start (`app.buttons_backup`) as they were. They are not rebuilt
- Hiring is completed inside the conversation (`ConversationPhaseManager.resolve_employment`), and the conversation continues afterward. If the player hires at a guild and closes the conversation, the restored list still includes the hired NPC. When the list is opened again, that NPC is no longer shown

### Making several people speak

Replace the return value of the conversation LLM calls (`conversation_facilitator` / `_after_retrieval`).
`404_` is an example implementation.

- The game reads only `content_violation` and `action.type` / `action.statement` / `action.call_free_action` of the return value. If you create a type with the same fields with `llm.create_structure` and return an instance of it, the display, history and end processing work unchanged
- If you return `call_free_action=False`, the free-action processing (`master_ai_facilitator_from_conversation`) is not called

### Portraits during a conversation

| Widget | What it shows |
| --- | --- |
| `hud.character_image` | The partner. Only one (`center_x` 0.5 / `center_y` 0.43, `size_hint=(1, None)`). The image is `image_src["fullbody"]` |
| `hud.character_image_right` | The protagonist's portrait when the character sheet is open |
| Inside the party panel slots | The face image (`image_src["face"]`). Shown in town, on quests and in battle alike |

- After the conversation closes, the first two widgets remain at opacity 0, still holding the last image shown (VERIFICATION.md [§3.167](../../verification/3.167.md))
- On a quest too, pressing a party panel slot starts a conversation with that companion. It does not start during battle

## 2.24 Giving an NPC in a conversation knowledge

```python
llm_manager:conversation_starter(messages, ...)          # the NPC's first line at the start of a conversation
llm_manager:conversation_facilitator(..., retrieved_knowledge, job_knowledge='')
llm_manager:conversation_facilitator_after_retrieval(..., retrieved_knowledge)
```

| Purpose | What to rewrite |
| --- | --- |
| Change only the NPC's first line | A copy of the messages passed to `conversation_starter` (example: `300_`) |
| Reflect it in replies to free input too | Add to `retrieved_knowledge` |
| Increase the requests the partner accepts | Both `response_list` and `response_prompt_instruction` (example: `340_`) |

- Decide whether to insert the knowledge by the conversation partner. Compare the id of `character_instance` (the 4th argument). If you decide by whether the conversation began from the MOD's button, nothing is inserted when the player talks to them in the normal way
- Only the first four arguments are in the same order across the five conversation functions. Look for a keyword argument first, and take the positional argument if there is none
- Inserted knowledge remains in memory as part of the conversation summary and is included in the prompts of later conversations. To use it only once, narrow the condition for inserting it

### Requests the partner accepts

They are decided by the list of reply kinds `response_list` and the explanation `response_prompt_instruction`, which appears under `【返答の要素】` (elements of the reply) in the prompt.
Their positions are 8th and 10th in `conversation_facilitator`, and 8th and 9th in `_after_retrieval`.
The contents are hard-coded per facility type, and a request that is not in `response_list` is handled as `casual_response` (an innkeeper asked to trade refuses).

| Partner | Kinds |
| --- | --- |
| Shop owner | `casual_response` / `selling_response` |
| Blacksmith | `upgrade_response` (equipment upgrade) |
| Innkeeper | Only `casual_response`. The explanation includes the price of a stay |
| Clinic owner | Trade and `treat_response` |

### Achievements in the area are already included in the prompt

`conversation_starter` / `conversation_facilitator` / `_after_retrieval` receive `area_residency` and `area_achievements` ([§2.20](crime.md)) of the area where the protagonist currently is, as arguments.
The two functions used for conversations on quests (`*_in_quest`) do not.

- The original text of the achievements is included every time in the system message, as `この土地での活躍: [...]` (achievements in this land) under `【プレイヤーキャラの情報】` (player character information). Adding a paraphrase of the same content duplicates it
- Even though they are in the prompt, an NPC almost never mentions them spontaneously (0 of 775. VERIFICATION.md [§3.170](../../verification/3.170.md))

## 2.25 Conversation memory (`current_log` / `relationship` / `life_log`)

### Key points

- When a conversation ends, a summary is added to `current_log`, and it moves to `life_log` when the day changes. Both are included in the prompt in full every time
- The summary is short regardless of the length of the conversation. The longer the conversation, the larger the share of information that is lost
- No summary is made unless the end processing of `会話を終了する` runs

### Data that is written

At the end of a conversation, `conversation_resolver` is called and two fields of the NPC are written.
The summary is also added to the player character's `current_log`, as an entry beginning with `<会話: プレイヤーと(name)>`.
For a conversation during a quest, the summary goes into neither `current_log`; it is added to `app.quest_log` as `["<会話: プレイヤーと(name)>(summary)"]` (VERIFICATION.md [§3.189](../../verification/3.189.md)).

| Field | Contents |
| --- | --- |
| `current_log` (list) | A summary per conversation. The second one sometimes contains the first in full |
| `relationship` (dict) | `{"player": {affinity, affinity_text, relationship[], conversation_count}}`. Read and write affinity with `npcs.affinity_value` / `affinity_of` / `set_affinity` |

There is only one path that calls `conversation_resolver`.

```text
ConversationEndManager.execute → finish_conversation
  → resolve_conversation → llm_manager:conversation_resolver   (another thread)
```

No summary remains if the game is closed after the conversation has moved on to action processing, or if the player goes to the title or another save without closing the conversation.
Process information that must not be lost at every turn, as `311_` does.

### What the summary contains

- The return type is just `{"summary": str}`. No length is specified, and even a long conversation becomes about 120 to 190 characters (VERIFICATION.md [§3.170](../../verification/3.170.md))
- The prompt contains two incompatible instructions side by side, "no loss of information" and "concise", and the model outputs a short summary
- The prompt asks who talked with whom, where, and about what, so numbers and conditions settled in the conversation tend to be lost from the summary
- A replacement rule of `111_` can change the instruction. Any added length is included in every later prompt

### After it moves to `life_log`

One entry of `life_log` is `{day_start, day_end, summarized_count, content}`, and `content` is the `current_log` list turned into a string with `str()`.

`life_log` does not grow without limit.
`life_log_summarizer` condenses an old range into one entry of about 200 characters and raises `summarized_count` by one.
Short entries (such as `〈生活の記憶〉`, memories of daily life) often are not condensed and remain.
Even in a world played for three and a half months, the maximum was about 9,500 characters, for the protagonist (VERIFICATION.md [§3.170](../../verification/3.170.md)).
The condition under which `life_log_summarizer` is called is not confirmed.

### What is included in the prompt

- `profile` / `personality` / `current_log` / the feelings sentences in `relationship` are included in full every time, from the NPC's first line on
- `master_ai_facilitator_from_conversation` does not go through the five conversation functions. Hooks on only those functions do not apply to this path, and its prompt contains the same NPC's profile line several times
- With `311_`, the same fact is included in different words in three places: the summary, the character profile and `about_player`
- `memory` (`life_log` / `memory_archive` / `session_log` / `prior_area_summary` / `brief_summary`) and `knowledge` did not change through conversation. The condition under which they are written is not confirmed

### 2.25.1 Feelings toward the player (`affinity_text`) and affinity

`relationship["player"]["affinity_text"]` is either a string or a list of strings.
In a list, the first is the affinity sentence and the next is the sentence for the attractiveness of the player's appearance.
Both are generated by `scripts.functions:document_emotion_scores_new(affinity, player_charisma)`.

| Affinity | Sentence | | Player's Charisma | Sentence |
| --- | --- | --- | --- | --- |
| up to -41 | deeply loathes you | | up to 7 | finds you extremely ugly |
| -40 and up | loathes you | | 8 to 10 | not really their type |
| -30 and up | feels strong disgust | | 11 to 13 | no sentence (`None`) |
| -20 and up | feels disgust | | 14 to 16 | feels attracted |
| -10 and up | feels some disgust | | 17 to 19 | feels a strong attraction |
| 0 and up (first meeting) | wary (`警戒心がある`) | | 20 and up | looks unbearably attractive |
| 10 and up | neither likes nor dislikes | | | |
| 20 and up | doesn't dislike | | | |
| 30 and up | interested | | | |
| 40 and up | feels some affection | | | |
| 60 and up | feels you are a companion | | | |
| 100 and up | sees you as an ally | | | |
| 150 and up | feels like family | | | |

The attraction sentence depends only on the player's ability score ([§2.17](growth.md#217-experience-level-and-training)).
For the same protagonist, every NPC in the world has the same sentence, and it does not change however many conversations are held.
The sentence is saved and included in the conversation prompt every time, so every NPC responds in a friendly way to a protagonist with high Charisma (`125_` fixes this).

The sentences are generated twice per conversation, and the value from the end of the conversation is what remains in the save.
A MOD that changes them applies the change at both points.

```text
conversation start ConversationStartManager.execute -> ..._method_0 -> _1
conversation end   ConversationEndManager.execute -> finish_conversation
           -> resolve_conversation(self, character_id)
```

- The sentence at the end is generated after the summary (`conversation_resolver`) returns. If you write the affinity right after `conversation_resolver` returns, the sentence corresponds to the new value
- Take the partner's id from the argument of `resolve_conversation`. It cannot be obtained from the callers' frames (TECH.md [§6.3](../TECH.md#63-measuring-and-observing))
- If you replace the return type of the summary, the added fields are included in both the schema text and the grammar (example: `337_`. VERIFICATION.md [§3.89](../../verification/3.89.md))

Processing that changes the affinity value (VERIFICATION.md [§3.170](../../verification/3.170.md)):

| Processing | Change |
| --- | --- |
| Quest clear (`QuestEndManager.method_1`) | A uniform +20 for every companion. The feelings sentence is regenerated in the same processing |
| End processing of socializing at an inn | By the `emotion_changes` that the LLM returns (-10 to 10) |
| Training at a facility (`TrainingPhaseManager.method`) | The affinity of the NPC who teaches goes up |
| Conversation | Almost no change. Neither the return type of the reply nor that of the summary has an affinity field |
| Passage of days (`elapse_days`) | No change |

### 2.25.2 Relationship labels (`relationship["player"]["relationship"]`)

A list of strings (labels) that represent the relationship, with four values: `初対面` (Stranger) / `同行中` (traveling together) / `仲間` (Companion) / `家族` (Family).
Hiring gives `['同行中']`, leaving the party gives `[]`, and a companion to whom `仲間` has been added has `['同行中', '仲間']`.

`仲間` is added when affinity rises **across** 50 inside the end processing of `他者と交流` (Socialize) at an inn (`VacationSocializeResolveManager.method`).
The screen shows `〈名前〉はいまや仲間と呼べる。` (<name> can now be called a companion).
An NPC whose affinity passed 50 earlier through quest clears does not meet this condition when socializing later, so `仲間` is not added.
`150_` adds `仲間` after socializing to companions whose affinity is 50 or more (VERIFICATION.md [§3.146](../../verification/3.146.md)).

| Path by which affinity changes | Check that adds `仲間` |
| --- | --- |
| End processing of socializing at an inn | Present. Rising across 100 shows a line about the closest relationship, but no label is added |
| Closing a conversation | The exe's constants contain `仲間` and the displayed line. Affinity normally does not change there, and no case of `仲間` being added is confirmed |
| Quest clear, `npcs.set_affinity` | None |
| Training at a facility | Not confirmed |

- The displayed line is in the translation table (`scripts.languages:pattern_dict`) and is translated by `tr` ([§2.29](language.md))
- The prompt for socializing at an inn includes the labels as the relationship with the player
- The check for refusing an area move reads `家族` (VERIFICATION.md [§3.56](../../verification/3.56.md)). Whether other processing reads `仲間` is not confirmed

## 2.26 Rolls outside quests (the master AI's `roll_the_dice`)

Free input in town, in facilities and during conversation is handled by `master_ai_facilitator` and `master_ai_facilitator_from_conversation`.
The LLM decides the chance of success.
Free input and field events during a quest use a different mechanism ([§2.9](quest.md)).

```text
the player's input
  → master_ai_facilitator          think / narration / process[] / finished
       one of process is roll_the_dice: {"type": "roll_the_dice", "chance_percent": 70}
  → the game decides the result with a random number and inserts <結果:成功> (result: success) into the next turn's prompt
  → master_ai_facilitator handles the rest (repeats until finished=true)
```

- Only `<結果:成功>` (success) / `<結果:失敗>` (failure) is inserted into the next prompt. The format differs from the `<確率N%: 成功>` (chance N%: success) of field events, so code that searches for the string of a roll result must support both
- The prompt contains no ability scores, and there is no field that specifies an ability score to refer to. `313_` makes ability scores affect the roll
- The chances that the LLM specifies cluster at 50 / 60 / 70, and the actual success rate roughly matches the specified chance (VERIFICATION.md [§3.170](../../verification/3.170.md))
- A response that contains `roll_the_dice` always has `finished=false`. The prompt instructs the LLM to advance anything that takes place over time one step at a time
- `master_ai_facilitator_in_quest` and `master_ai_faciltiator_from_conversation_in_quest` (the game's own spelling) return the same form. The condition under which they are called is not confirmed. A MOD that changes this path covers all four functions

There are 14 kinds of operation that can be written in `process`.

`roll_the_dice` / `join_to_player_party` / `move_gold` / `get_gold` / `elapse_days` / `generate_item` / `move_item` / `deal_damage` / `add_status_effect` / `npc_say` / `start_battle` / `arrest_player` / `generate_npc` and others

`start_battle` has the form `{"type": "start_battle", "player_opponents": [<NPC名>], "player_allies": [<NPC名>]}` (each `<NPC名>` is an NPC name), with up to 3 opponents and up to 2 allies.
The candidate names are generated from the argument `npc_list` and include companions traveling with the player.
The LLM sometimes writes a companion's name in `player_opponents`.

A battle started from free input during a conversation (`start_battle` of `master_ai_facilitator_from_conversation`) begins without closing the conversation.

- Even when the player attacks the conversation partner, the LLM may generate another character with `generate_npc` and make that character the enemy
- `app.in_conversation` remains, so loading a save made during the battle shows the conversation portrait on top of the enemy image
- After the battle, companions are restored from `original_party`. Companions removed from the party during the battle also return
- After the battle, the same judgment request is sent as a continuation. If no answer is obtained, because of a refusal for example, the choices stay empty

If `start_battle` is removed from the answer and `finished` is set to true, no battle starts, and `FreeInputStart` runs `ConversationEndManager` and closes the conversation.

<!-- ja-source: 0=da39a3ee5e 1=c6ca90c181 2:2.5=49c26a4527 3=cbadcbd340 4=459ec7d214 5=930f8606a5 6=8b384e1326 7=5e8a6484d7 8=c807a9c987 9:2.24=f3ee13db24 10=1f589d7ca7 11=ea7b43caac 12:2.25=fd59ca4de6 13=39003a4a9a 14=fe1c91cb7d 15=e2267664e5 16=63dc378ee2 17=5484965da8 18:2.25.1=a4294a30df 19:2.25.2=598dd77705 20:2.26=f16f5ad9ef -->
