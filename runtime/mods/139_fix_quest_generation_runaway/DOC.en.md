# `139_fix_quest_generation_runaway`: Quest generation runaway fix

When quests are made, for example with `Find quests` (`クエストを探す`) on the board, the local LLM can keep appending to the list of enemies and not stop.
When the context length is used up, the JSON is cut off partway, and the game throws it away and resends the same prompt.
Each time you wait about 2 minutes, and if it happens repeatedly it took 4 minutes, and at worst 25 minutes.
The same thing happened with the first quests made together with a town (3 per town), and when it happened 3 times in a row, generating that town failed.
This MOD puts an upper bound on the number of items in the arrays of the schema passed to the LLM, so that generation finishes writing.

It works with the game's built-in local LLM (llama.cpp), with "any OpenAI-compatible server" (such as LM Studio), and with OpenAI.
It does nothing with Claude and Gemini.

## What was happening

The enemy list of the quest schema (`QuestStructure`) has no rule for the number of items.
The game's prompt says "2 to 3 normal, 1 miniboss", but when the model ignores that and starts appending, there is no mechanism to stop it.
In the failed runs, after writing the miniboss it kept adding normal enemies and used up the context length (16,384 tokens) at the 48th to 54th enemy.
It was not repetition of the same sentence; each time it kept adding a different enemy, even writing in its skills and drops.

Results of sending the same prompt to the same model with the same settings outside the game (`tools\quest_gen_probe.py`):

| Condition | Runs | Finished writing as the schema requires | Time |
|---|---|---|---|
| No limit (the game without MODs) | 12 | 4 (8 used up the context length) | about 26 seconds for success, 115 to 127 seconds for failure |
| Enemy limit 5 | 12 | 12 | 22 to 27 seconds |
| Enemy limit 6 | 20 | 20 | 22 to 28 seconds |
| Enemy limit 3 (it always writes 4 to 5, so a cutoff happens every time) | 8 | 8 | about 19 seconds |

"As the schema requires" means that besides being readable as JSON, there is no mismatch against the schema (required fields, selectable values, types) even inside the nesting.

## How it is fixed

It puts an upper bound on the number of items in the arrays of the copy of the schema passed to the LLM.
The llama.cpp grammar forbids, token by token, starting to write an element beyond the limit.
So the last element is finished before the array closes, and the fields that follow (boss, setting, events) are written normally.
Even the runs cut off at the limit had the boss's skills and drops, the setting's description and the events all in place (the 8 runs at limit 3 in the table above).
The game's receiving side (pydantic types) has no limit, so it can read the result as is.

| Array | Limit | Basis |
|---|---|---|
| Enemies (`enemies`) | 5 (changeable in the settings) | The maximum in the game's records of success (1 miniboss + 4 normal) |
| Events (`events`) | 4 | The prompt's instruction is 1 to 3 |
| Locations (`area.locations`) | 15 | The maximum in the records of success is 14 |
| Skills (`skills`) | 3 | The prompt's instruction is 0 to 2 |
| Drops (`drops`) | 4 | The prompt's instruction is 0 to 3 |
| Words for image generation (`image_generation_prompt`) | 6 | Records of success are mostly 3, at most 4 |
| Skill effects (`effects` / `effects_per_turn`) | 3 / 3 | Records of success are mostly 1, at most 3 |

No run kept writing in an array other than enemies has been observed. They are the same kind of defect, so limits are put on them together.

The limit is applied only to replies whose schema contains the quest schema (`QuestStructure`).
For quests on the board the schema itself is `QuestStructure`; for the quests made together with a town, `QuestStructure` sits inside a schema that bundles the 3 quests (`Structure`).
Each of the town's 3 quests gets the same limits.
It does not rewrite the schema dict the game holds, and passes a copy.
A line appears in `out\quest_generation_runaway.log` each time a limit is applied.
The parentheses in the line show the path: `llama.cpp` for the built-in llama.cpp, and `openai` for OpenAI-compatible servers and OpenAI.
Lines for quests made together with a town have `in Structure` after the parentheses.

| Setting | Default | Meaning |
|---|---|---|
| Enemy types per quest | 5 | The upper bound on the number of kinds of enemies in one quest (normal and miniboss; the boss is separate) |

## When something goes wrong

| Symptom | What to do |
|---|---|
| Some quest or town generations still take 2 minutes | Does a `limited QuestStructure` line appear in `out\quest_generation_runaway.log`? If not, this MOD is not working (you are playing with Claude or Gemini, or the schema's name has changed. Look for a `WARN a quest-like schema` line). If it appears and it is still slow, it is continuing to write in a field other than enemies. Please report with the `SLOW` line of `216_probe_llm_overlap` for the built-in llama.cpp, or with `finish_reason` and `completion_tokens` from the server's log for an OpenAI-compatible server |
| It feels like there are fewer kinds of enemies in quests | It is being cut off at the limit. Raise the limit in the settings |

<!-- ja-source: 0=da39a3ee5e 1=3b361aa381 2=5a64c2a139 3=35f579435b 4=3e34001bed -->
