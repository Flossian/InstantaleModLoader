# MODS: The Bundled MODs

What each MOD fixes or adds, and how far.
For a one-line overview of each, see [MODLIST.md](MODLIST.md).
For how to use the loader and its window, see [README.md](README.md).

**This document is assembled by `tools/build_mods.py` from each MOD's `DOC.en.md`.**
Edits made here by hand are lost the next time it is generated.
Edit the `DOC.en.md` in that MOD's folder instead.
The English versions follow the Japanese `DOC.md` and are updated at each release.
The Japanese original is [MODS.md](../MODS.md).

The number at the start of a folder name shows its kind and the order it is applied in.

| Number band | Kind | Contents |
| --- | --- | --- |
| `000`-`0xx` | Recon and logging | Does not change the game. Dumps the game's structure and records crashes |
| `100`-`1xx` | Fixes | Fixes bugs and inconveniences in the game |
| `200`-`2xx` | Probes | Does not change the game. Tools for measuring causes. Run only in debug mode |
| `300`-`3xx` | Features | Adds gameplay the game did not have |
| `400`-`4xx` | Contributed | MODs received from other authors and taken in. Only this band shows where a MOD came from rather than what it does |

Contributed MODs are not only in `4xx`.
Those taken in before this band existed sit in the band for their kind
(renumbering them would lose players' `state\` data and settings, so they have not been moved).
Every section names its contributors at its start, if it has any.
The list is in [MODLIST.md, "MODs received from other authors"](MODLIST.md#mods-received-from-other-authors),
and who holds the rights is in [NOTICE](../../NOTICE).

**Contributions and proposals are kept apart.** MODs received as a whole are the "Contributed" above;
MODs of ours that took in a feature proposal (PR) from outside are in
[MODLIST.md, "MODs with accepted proposals"](MODLIST.md#mods-with-accepted-proposals).
The credit at the start of a section is worded differently for each.

"Settings" in each entry are the ones you can change from the `Settings` column of the MOD list window.
How to change them is in [README.md, "Choosing and configuring MODs"](README.md#22-choosing-and-configuring-mods).

"LLM usage" in each entry is what enabling the MOD or the setting adds.
The number of requests and tokens are rough estimates for Claude, and vary with the model and the world.

## Recon and logging (0xx)

### `000_recon`: Dump the game's internal structure

Scans the game's internal structure and writes a list of patch targets to `out\recon\`.
It does not change the game.
It is groundwork for writing MODs.

Each run overwrites the previous output.
If the game has been updated, however, the previous output is archived before it is overwritten.
The archive goes to `recon_history\<version>_<date>.zip` directly under the distribution folder (in the form `main_025_20260809.zip`).
It is material for comparing what was added and what was removed before and after an update.
An archive is made when the version changes, when the bundled llama-server, Python or Kivy changes, and when a game function has changed even though the version is the same.
Playing the same game many times does not add zips.
`archive_reason.txt` inside the zip records why it was archived and which functions changed.
One zip is kept for every version.
They cannot be regenerated, so keep `recon_history\` even when you delete `out\`.
Anything left in the former archive location `out\recon_snapshots\` is moved to `recon_history\` the next time the game starts.

| Setting | Meaning |
|---|---|
| Archive the previous dump when the game updates | Default ON |

### `001_crash_recorder`: Keep the full text of crashes

Records the traceback and frame variables of a crash in full, with nothing omitted, in `out\live_crashes.log`.
Look at this file when you report a bug.

#### Split by the time in the heading when reading

Only the `THREAD CRASH:` heading line carries a time.
Neither the traceback nor the frame variables have one.
If you filter by the time on each line as you would in other logs, every line without a time gets caught
(compared as strings, lines that start with a letter sort after `[2026-...`),
and you misread an old crash as a current one.
To count when something happened, split at the headings.

```bash
awk '/^THREAD CRASH/{h=$0} /<search string>/{print h}' out/live_crashes.log | sort -u
```

The game's own crash record (`<game dir>\crash_log.txt`) is still written as before.

#### Sending to the author's server is stopped

The game has a process that sends crash records to an external server, but it is stopped while the loader is injected.
A record made while playing with MODs contains loader and MOD frames,
so it would not be a record of what happened in the game without MODs.
One line in `out\modloader.log` records that it was stopped.

```text
[...] crash recorder: not sending the crash log to the server (1635 chars);
      mods are loaded, so it would not be a report about the plain game
```

To report a bug that happened without MODs to the author,
click `Remove MODs` (`MOD を外す`), or launch without MODs, and then reproduce it. The game's own sending then works.

---

## Fixes (1xx)

In this section, `130_currency_unit`, `136_cloud_model_override` are ours, and took in a proposal (PR) from MoririnJP. In this section, `117_message_text_integrity`, `118_batch_message_render`, `119_fix_crime_attribution` were contributed by yoshinari/tomotomo-y. Of these, `118_batch_message_render` was finished jointly with us.

### `100_fix_kivy_shutdown`: Prevent the crash on exit

Suppresses the crash when the game is closed (the most frequent case among recorded crashes)
and brings out the original exception that was hidden behind it.

### `101_fix_npc_employ_price`: Fix the crash when hiring an NPC

Prevents `KeyError: 80`, which occurs when you try to hire certain NPCs,
by routing the value through the game's own "clamp a value into a set range" function.

> Disabled because the game merged this in main_024.
> It is loaded only in debug mode (README, "Debug mode").
> The game now rounds the value itself, so this MOD is no longer needed.

### `102_fix_prompt_dedup`: Fold duplicates in the text sent to the LLM

Merges identical duplicated blocks in the text the game sends to the LLM into one, which curbs prompt bloat.
Together with `103` and `105`, it cuts about 73%.
Slow or broken responses in long play sessions improve.

> Disabled because the game merged this in main_023.
> It is loaded only in debug mode (README, "Debug mode").
> The game no longer sends the same message repeatedly, so this MOD is no longer needed.

### `103_fix_eventlog_trim`: Trim the event log sent to the LLM

Trims the in-event log section (`【今回のイベント内ログ】`) down to the most recent 3 turns, which curbs prompt bloat.

> Disabled because the game merged this in main_024.
> It is loaded only in debug mode (README, "Debug mode").
> The game now trims it itself, so this MOD is no longer needed.

### `104_balance_area_bgm`: Even out the BGM of new areas

Fixes the bias that concentrates the music of newly generated areas on a few tracks.
Tracks that were never used now come up.

| Setting | Meaning |
|---|---|
| Fill areas with no BGM | Default ON |

To fix the BGM bias in existing saves in bulk, use `tools\rebalance_saved_bgm.py` (dry-run by default; an automatic backup is made when it runs for real).

### `105_fix_schema_compact`: Compress the schema descriptions sent to the LLM

> Disabled because `127_llm_response_speed` merged it.
> It is loaded only in debug mode (README, "Debug mode").
> 127 applies the same compression only for launches that share the context length (127's DOC.md).

Replaces the schema descriptions embedded in prompts with a compact skeleton notation.
When the game sends a `json_schema` (grammar), it also embeds the same schema in the prompt body as the repr of a dict.
The grammar enforces the structure, so boilerplate such as the `title` attached to every field can be dropped.
Types and values are kept in a form close to the JSON that is output.
Numeric ranges, item counts and descriptions are kept too.

    Before: {'$defs': {'Location': {'properties': {'name': {'title': 'Name', ...
    After:  Location = {"name": string, "kind": "shop"|"inn"}
            Area = {"name": string, "locations": Location[], "atomosphere": "tense"|"normal", "note"?: string|null}
            Trait = {"name": string, "severity": integer(-10..10)}
            StartBattle = {"type": "start_battle", "enemies": ("wolf"|"bandit")[1..3]}
            Skill = {"element": string /* e.g. "fire" */, ...}

It makes the same decision as COMPACT in the external proxy (InstantaleLLMProxy), but inside the process.
In version 2 the output format moved away from the proxy's list notation, so the same schema no longer produces the same text.
Even if both run at once, whichever compresses first removes the marker (`{'$defs':` and so on), so the other does nothing.

#### Do not trim types and values (version 2)

If you remove types and null, the range the grammar allows stays the same, but for some fields the model chooses differently within that range.
When the player says "I'd like to hire you" in a conversation, there are more turns in which the other party agrees in words but the reply is not treated as a hiring reply, and `Hire (40G)` (`雇う（40G）`) does not appear.
For that reason values and types are written in JSON form.

Numeric ranges (`minimum` / `maximum`), item counts (`minItems` / `maxItems`), `description` and `example` are kept too.
The grammar constrains ranges and counts, but if the text does not show them, the model's choices may change in the same way.
`description` is where MODs add guidance (such as how `342_` chooses an effect), and with a local LLM this text is the only way the guidance arrives.

#### Do not touch short schemas (version 2)

Schemas shorter than 2,000 characters are sent as originally written.
The conversation-flow schema (650 to 1,134 characters) falls in this group, so the hiring reply is requested with the same text as when nothing is compressed.

Even with the skeleton, the hiring reply was accepted less often in scenes where the player persuades a reluctant party.
It dropped the same way when only the notation was changed without removing anything, so the cause is the difference in notation.
In scenes where the player simply says "I'd like to hire you", there is no difference.
Shrinking short schemas gains little (6% of the total reduction), and many of the requests are ones whose answers drive the game, such as conversations and summaries.
The reduction went from 73% to 62% (VERIFICATION_LOG.md §2.3).

#### Where it hooks

A single point: `LlamaCppClient.chat(model, messages, format=...)`.
It compresses messages only when `format` is a dict.
A generic specification such as `"json"` does not enforce anything per field, so removing the descriptions would remove the clues.

It does not hook `_post_with_model_loading_retry` (the point where the payload has both `prompt` and `json_schema`), which is the same position the proxy uses.
`chat` is upstream and compresses first, so no marker is left; across 2,803 requests in the real game, the payload-side hook fired 0 times (VERIFICATION_LOG.md §2.3).
Whether `chat` could be hooked is shown by `schema compact: armed on chat` in `bootstrap.log`.

#### Trade-offs

- Only the first schema found is compressed.
  There are 0 messages containing a second one in the real data
- Definitions inside `$defs` that state no type at all (such as ones with only a `title`) produce no line.
  A definition without `properties`, such as a bare Enum class, becomes one line with each selectable value, in the form `Kind = "shop"|"inn"`
- `default` is not kept.
  In the real data every such value is `None`, and the optional mark `?` with `|null` is enough
- Nothing is done when the replacement would be longer, or when the schema is shorter than 2,000 characters

#### Does not work with the cloud (API key)

It is not put on `llm.wrap_outgoing` (the provider-independent API).
Whether compression is allowed is decided by the presence of `format`, which exists only on the llama.cpp path.
With the cloud, the schema text is not embedded in the prompt, so there is nothing to compress.
Gemini adds it inside `send_request`, which is outside the boundary, and OpenAI / Claude leave it to the API side, so nothing is embedded at all (GAME.md §2.12).

#### Verification

Version 1 was verified both offline on 12,067 real requests and in the real game.
There were 0 false hits and 0 omissions, and the reduction was 72 to 73% (VERIFICATION_LOG.md §2.3).
For version 2, of 3,918 real requests, 2,160 of 2,000 characters or more were compressed, with 0 parse failures and 0 double compressions.
In 13 recorded hiring conversations, the text sent is identical to the uncompressed case.
`tools/tests/test_schema_compact.py` tests the skeleton form, idempotence, the unprocessed case and the length floor against the same samples.

### `139_fix_quest_generation_runaway`: Quest generation runaway fix

When quests are made, for example with `Find quests` (`クエストを探す`) on the board, the local LLM can keep appending to the list of enemies and not stop.
When the context length is used up, the JSON is cut off partway, and the game throws it away and resends the same prompt.
Each time you wait about 2 minutes, and if it happens repeatedly it took 4 minutes, and at worst 25 minutes.
The same thing happened with the first quests made together with a town (3 per town), and when it happened 3 times in a row, generating that town failed.
This MOD puts an upper bound on the number of items in the arrays of the schema passed to the LLM, so that generation finishes writing.

It works with the game's built-in local LLM (llama.cpp), with "any OpenAI-compatible server" (such as LM Studio), and with OpenAI.
It does nothing with Claude and Gemini.

#### What was happening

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

#### How it is fixed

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

#### When something goes wrong

| Symptom | What to do |
|---|---|
| Some quest or town generations still take 2 minutes | Does a `limited QuestStructure` line appear in `out\quest_generation_runaway.log`? If not, this MOD is not working (you are playing with Claude or Gemini, or the schema's name has changed. Look for a `WARN a quest-like schema` line). If it appears and it is still slow, it is continuing to write in a field other than enemies. Please report with the `SLOW` line of `216_probe_llm_overlap` for the built-in llama.cpp, or with `finish_reason` and `completion_tokens` from the server's log for an OpenAI-compatible server |
| It feels like there are fewer kinds of enemies in quests | It is being cut off at the limit. Raise the limit in the settings |

### `153_fix_prompt_errors`: Prompt error fixes

Many of the prompts the game sends to the LLM contradict the shape (schema) the game accepts.
They name values and fields the schema does not have, give counts and limits that do not match, or carry the same fixed sentence for every town.
An LLM that misreads them drifts to another value the schema allows.
The largest case is town generation: with some cloud LLMs, many towns come out with no inn, guild or shop.
This MOD rewrites the contradicting passages to match the schema before sending, and for town generation it checks the town that came back and asks once more for only what is missing.

It works the same way with a local LLM and with a cloud LLM.
In the English display it fixes the same errors in the English prompts in English, and checks and repairs towns in English too.
Where the English prompt has no error (the typo in the court's sentencing request, the field name for by-products of crafted items), it does nothing in the English display.
It affects what is made after this MOD is installed (towns you enter for the first time, future quests, items, conversation summaries and so on); what was already made does not change.
There are no settings.

#### What changes

| What is fixed | What changes while playing |
|---|---|
| Town generation | A newly entered town always has an inn, a guild, an administrative office, a clinic and a general store. Towns with no adventurers no longer appear. Only when something was missing, generating the town takes about 10 seconds longer for the repair |
| Outcome of an event during a quest | An outcome where nothing happens is less likely to get a substitute effect (damage or an item) in place of a value the schema does not have |
| Moving during a quest | When you try to move, you move to the destination and then the battle or event happens (the same fix as the bundled rule of `111_llm_prompt_replace`. It works without that MOD too) |
| Liquid materials | Materials from liquid creatures are classified as creature materials |
| Strength guide for quests and items | "difficulty is N/70" and "the maximum is 70" are aligned to the game's real maximum of 76. For a quest above 76 with a MOD that raises the limit, it adds that only the enemies are stronger for the excess (the game stops rewards and item prices at 76). The numbers themselves, such as enemy levels and item prices, do not change |
| Stage of town quests | Every town used to say "Early game"; it now says early, mid or late game according to the difficulty. Quests of mid and late towns are written as quests of that stage |
| Sentencing request in court | The prosecutor's line is more likely to include the content of the request (years of imprisonment and so on). In the Japanese prompt this fixes a typo |
| Enemy traits and NPC skills | Sentences asking for fields that cannot be written become instructions that match the schema |
| Guards | A guard's description includes their conduct and appearance. How to choose the body size is conveyed |
| Conversation summaries | The heading of "today's current log" no longer gets mixed into NPC records |
| Contents of free facilities | The appearance of items given at a facility is written in English, so an image that fits the item is chosen. A buy-back facility is less likely to hand out money on every choice without spending time. Fewer facilities are rebuilt over and over because of a refund after charging, and then demoted to a plain location |
| Crafted items | The quality of a crafted item (weak, normal, strong) is chosen according to the quality and combination of the materials |
| Creating and learning skills | It tells the LLM that the name, element and description you requested are used as they are, and has it make the effects and the number of uses to match. A technique that raises or lowers abilities is written as a status effect |
| Ending | How likely each outcome is, the difficulty, and the happiness of the life are chosen from the defined values |
| Conversation flow | How to write a turn treated as inappropriate input is matched to the schema. When to use the field for negotiating the hiring price is conveyed |

#### Town generation

A town is made when the world is created, when you first enter it, and in the world's bulk generation.
This MOD rewrites, in the town prompt, the rules for the kinds of places and for the required facilities so that they match the schema, and sends it.
If the town that came back lacks any of the five required facilities, or has fewer than two adventurers, it requests only the missing part once more.
An added facility is placed in the ward the LLM chose.
If the name of a place inside a ward was written instead of a ward, it is placed in the ward that holds that place.
If neither matches, it is placed where you can go directly from the town entrance.
Residents are not counted (the game does not keep the residents written at town generation in the world).

#### Log

What it did appears in `out\prompt_errors.log`.

| Line | Meaning |
|---|---|
| `fixed <request name> [what was fixed]` | The prompt was fixed and sent. One line for the first time and every 100 times, per combination of request and fixes |
| `checked: complete` | The town reply lacked nothing |
| `repaired [...]` | The missing part was requested again and added. `inn -> <ward>` means it was placed in that ward, `-> top` means where you can go directly from the entrance. `(the ward of …)` means it was placed in the ward that holds the place that was written. `inn: still missing` means it did not come back even after the repair request |
| `nothing added [...]` | The repair request was sent, but nothing that could be added came back. The town stays lacking |
| `repair failed`, `repair unreadable`, `repair could not be shaped` | The repair request failed, its reply could not be read, or the town with the additions could not be put back into the game's shape. The town stays lacking |
| `unreadable answer; not checked` | The town reply could not be read and was not checked |

The repair request remains in the game's `output_data` under the name `create_settlement_detail_repair`.

#### When something goes wrong

| Symptom | What to do |
|---|---|
| A newly entered town has no inn or guild | Look at the lines of `out\prompt_errors.log` at the time the town was made. A line that starts with `repair`, `nothing added`, or `still missing` means the repair request did not fill the gap. `WARN the structure block was not found` or `WARN no facility type` means a game update changed the shape of the prompt or the schema and this MOD cannot act |
| Added facilities line up at the town entrance | If the LLM miswrites the ward name in the repair request, the facility is placed where you can go directly from the entrance. The log shows `top (no ward …)` |
| After a game update, `fixed` lines no longer appear | The game changed the wording of its prompts. Check in the new records of `output_data` whether the error was fixed or the wording changed so that it no longer matches |

### `106_fix_battle_bgm_restore`: Fix the music not returning after battle

Fixes the battle BGM continuing to play after you enter a battle from a conversation.
It also stops tracks that are still playing on top of each other when it is injected.

| Setting | Meaning |
|---|---|
| Delay before restoring the music (sec) | Default 2.5 |

> Disabled because the game merged this in main_024.
> It is loaded only in debug mode (README, "Debug mode").
> The music now returns after a battle, so this MOD is no longer needed.

#### When something goes wrong

| Symptom | What to do |
|---|---|
| Sounds overlap, the battle BGM keeps playing after a battle, or the music does not stop even after returning to the title | Inject again. The accumulated tracks are fixed along with it. If the MOD is not installed, the only option is to restart the game |

### `107_fix_battle_flag_stuck`: Clear the "in progress" flags left after battles and trades

Sometimes the "in battle" flag is not cleared even after a battle ends, and the leftover flag affects the next scene. This MOD clears leftover flags at the end of a battle and right after a load. For a save made in the middle of a battle, it leaves the flags alone only when you return to the battle screen after the load (when you land on a location screen, it also cleans up the enemies left behind with the flag).

The most serious symptom occurs when you retreat from the colosseum. After a retreat, the "fighting in the colosseum" flag remains, and at the end of the next battle the game sees that flag and picks the colosseum cleanup. You are not standing in the colosseum, so the process stops halfway and the screen stays on the waiting display (`...`).

The game itself fixed the `in_battle` flag (the "in battle" flag) in main_024, so this MOD normally does nothing for it. The game has not fixed the colosseum flag, so this MOD clears it.

When the referee also defeats the enemies on a flee action, the game ends the match as a win rather than an escape.
Those who fled (the protagonist too) are removed from the list by the flee action and left in storage, and the win ending does not put them back, so the protagonist disappears from the screen.
At the end of a battle and right after a load, this MOD puts those left in storage back in the list.

Opening the trade screen sets the "trading" flag, and the game clears it neither when you close the screen nor when you leave the shop.
The flag is also kept in the save, so in a world where you have traded even once, it stays set forever.
The game itself does not use this flag, but a MOD that varies its choices by looking at the flag stops showing its choices forever after you have visited a shop.
This MOD clears the flag when the screen is closed and right after a load.

#### When something goes wrong

| Symptom | What to do |
| --- | --- |
| After retreating from the colosseum, the next battle does not end (stays at `...`) | Inject again. It is fixed from the next battle. For a scene that has already stopped, reload the save |
| Loading starts with the battle BGM | Inject again. It is fixed at the moment of loading |
| NPCs stopped talking to you after you fought once | Same as above (same cause) |
| You fled but it counted as a win, and the protagonist disappeared from the screen | Inject again and reload the save. The protagonist returns to the list at the moment of loading |
| After visiting a shop, another MOD's choices stopped appearing | Inject again. The flag is cleared at the moment of injection |

### `147_fix_party_flee`: Party flee

In the game without MODs, if you flee a battle with companions, only the protagonist leaves the battle.
The companions stay and keep fighting, and the protagonist's turn buttons (Attack, Skill, Guard, Speak, Escape) stay lined up on the screen.

With this MOD installed, on the move where the protagonist's `Escape` (`逃げる`) goes through, the companions leave the battle too.
The battle ends in an escape, the same as when the protagonist flees alone, and everyone returns to the original place together.
In the story text, the following line appears after the referee's text.

```text
〈仲間の名前〉も後に続いて戦いを離れた。
```

- On a move where the escape fails, nothing changes
- When the escape move also defeats all the enemies, the game ends the battle as a win. The companions return to the list in that case too
- There are no settings

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| You fled but the companions stay and fight | Is there a `the player fled; … followed` line in `out\party_flee.log`? If not, this MOD did not see the move on which the protagonist fled |
| After fleeing, the companions disappeared from the list | A `put back by hand` or `WARN` line in the same log |

### `152_fix_small_bugs`: Small bug fixes

Fixes eleven small bugs in the game.
None of them changes how the game plays, so there are no settings.

| What is fixed | Without the MOD | This MOD |
| --- | --- | --- |
| Items during a battle | If you open and close your items while a battle is being processed (while an enemy image is being generated, or while the choices show "…"), the game can crash | It does not crash. When you close your items, the enemy panel is shown with the latest contents |
| Injuries after loading | When you load a save, the injury stays but only the ability scores return to their original values, until the injury check next runs in a quest event | Injuries affect the ability scores from right after loading |
| The "…" while waiting | Sometimes runs at more than twice the speed | Runs at the normal speed (one frame per about 0.3 seconds). The length of the wait does not change |
| Facility numbers in quest dungeons | When a quest is created, for example by searching for quests, the numbering counter for facilities (`facility` in `index`) does not advance, so dungeons share the same facility numbers | The counter advances, and the numbers of newly created dungeons do not overlap |
| Goods that do not fit on a shop's shelf | When the game makes a shop's lineup, or adds goods after each trade, it makes goods without checking the free cells on the shelf (4×6 cells). Goods that do not fit stay in the shop without being placed on the trade screen. Even when the cells add up to 24 or less, gaps left beside tall weapons can keep an item out | If some goods do not fit, it looks for an arrangement where all of them fit and places them so. If they still do not fit, it removes as few newly made goods as possible and treats them as never made. Goods already there are not removed |
| Unreadable worlds | If the data or the save of even one world cannot be read, the game crashes on "Start" on the title screen and no other world can be chosen. It happens even with the files of a world you never played | It does not crash. Unreadable worlds are left out of the list, and the files that could not be read are shown at the bottom right of the world list |
| What you do in a generated town gets into `world_data.json` | After you arrive at a town for the first time, what you do there until you reload (conversation records, relationships and so on) gets into `world_data.json` as well as `savedata.json`. A new protagonist made in the same world starts from it | It does not. `world_data.json` keeps only what the town was when it was generated |
| The screen after an epilogue | If you finish a citizenship epilogue, return to the title and start another life without closing the game, the previous protagonist's screen stays in front | The new protagonist's screen is shown |
| A person with no portrait | If the game shows a person whose portrait is not ready yet, it can crash | It does not crash. The portrait area is empty, and the portrait appears when the person is shown after it is ready |
| A story quest loaded partway | If you load a save in the middle of a story quest, the game treats it as a town quest. Even after you complete it and return, the story quest stays incomplete | It is treated as a story quest, and completing it moves the story forward |
| The Back button on list screens | On the world list and on the screens for deleting worlds, protagonists and presets, the frames and text of the list show through the Back button. On the preset deletion screen, the Back button also lacks its bottom border | They do not show through, and the bottom border is drawn. The button's position and size do not change |

The three MODs `140_fix_busy_dots_speed`, `148_fix_enemy_panel_crash` and `149_fix_injury_after_load` have been merged into this MOD.

#### Injuries and ability scores

When you are injured in a quest event, the ability scores go down according to the body part and the severity of the injury.
An example of loading with a minor wound to the body and a severe wound to the arm:

| | Str | Dex | Con |
| --- | --- | --- | --- |
| With no injury | 30 | 30 | 30 |
| After loading without the MOD | 30 | 30 | 30 |
| After loading with this MOD | 28 | 26 | 28 |

Only the protagonist has injuries, so it does not concern party members.
Max stamina is loaded still lowered even without the MOD, so it is not touched.
Which body part lowers which ability score can be seen in the health status panel of the character sheet if `121_ui_character_sheet` is installed.

#### Facility numbers

Overlapping numbers normally cause no visible problem (the game keeps facilities separately for each area).
The exception is loading a save in the middle of a quest in a dungeon whose numbers overlap.
Your current location can become a place in another dungeon that has the same number.
While it is wrong, the go-on choice of `414_quest_dungeon_route` does not appear either.
The location is correct again once you move to the next place in the dungeon.

This bug is the reason a save editor reports that the numbering counter has not caught up.

A counter that is already behind catches up the next time a quest dungeon is created.
Numbers that already overlap are not reassigned.
The exception above does not happen in dungeons created after you install this MOD.

#### Story quests loaded partway

The fix takes effect when you load a save made in the middle of a quest with this MOD installed.
A story quest left incomplete by this bug can be accepted again from the quest board.
It starts over from the beginning.

#### What you do in a generated town

A new protagonist's save is made from `world_data.json`.
For things generated during play (the people, facilities and quests of a town you visit for the first time, the skills of a person you talk to for the first time, a shop's lineup), the game keeps one and the same object in the data for `world_data.json` and in the data for the save.
Until you reload, what is written to the save also gets into `world_data.json`.

Right before each save, this MOD finds what is shared this way and replaces the `world_data.json` side with a separate copy.
Only the numbers for the next person or facility (`index`) stay shared, so that numbers do not overlap.

What is already in `world_data.json` is not changed,
because it cannot be told apart from values written on purpose with the save editor or similar tools.
To fix it, use "Fix World Data" in the save editor.

#### Unreadable worlds

The lines at the bottom right of the world list are the files that could not be read.
They are shown relative to the game's data folder (`%LOCALAPPDATA%\Darmabeko\Instantale`).
This MOD does not delete, rewrite or move the files.

| File shown | How to fix it |
| --- | --- |
| `worlds\<world>\world_data.json` | Close the game and move the `worlds\<world>` folder somewhere else. If it is a world that comes with the game, the game installs it again the next time you open the list. A world you made yourself cannot be restored without a backup |
| `saves\<world>\savedata.json` | Close the game and move the `saves\<world>` folder somewhere else. The world comes back to the list as a world with no protagonist. Your progress cannot be restored without a backup |

A file ends up empty when, for example, the PC loses power in the middle of a save.

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| One of the fixes is not working | Is the name of that fix in the `small bugs: applied` line in `out\modloader.log`? If it is after `FAILED`, report it with the log entry just above |
| It still crashes when you open your items during a battle | Does the end of `crash_log.txt` show a `ZeroDivisionError` in `update_enemy_display`? Is there an `updated while folded` line in `out\enemy_panel_crash.log`? |
| The enemy panel stays old after you close your items | Is there a `redrew the enemy panel` line in `out\enemy_panel_crash.log`? It is also fixed by the game's own update after the next move |
| The ability scores are not lowered even after loading | Is there a `倍率を掛け直した` (multipliers were applied again) line in `out\injury_after_load.log`? If not, the protagonist has no injury |
| The "…" still runs fast | Is there a `stopped an extra run` line in `out\busy_dots_speed.log`? |
| The "…" stays still during a wait | Turn this MOD OFF and try the same scene. If it moves with it OFF, report with `out\busy_dots_speed.log` and `out\modloader.log` attached |
| A shop's goods overflow its shelf | Is there an `arranged` (rearranged) or `removed` line in `out\shop_shelf.log`? Shelves that overflowed before this MOD stay as they are |
| The game still crashes on "Start" | Is there a `left … out of the list` line in `out\world_list.log`? If not, report it with the end of `crash_log.txt` and `out\modloader.log` attached |
| Records of talking in a first-visit town show up for a remade protagonist | Is there a `separated` line in `out\world_alias.log`? What got in before you installed this MOD stays |
| The previous protagonist's screen is shown in the life after an epilogue | Is there a `removed … old play screen(s)` line in `out\epilogue_screen.log`? Restarting the game also fixes it, even without the MOD |
| The game still crashes when a person is shown | Does the end of `crash_log.txt` show `ValueError: None is not allowed` in `update_character_image`? Is there a line in `out\missing_portrait.log`? |
| The story does not move forward even though you completed the quest after loading | Is there a `restored its kind` line in `out\story_quest_kind.log`? |
| The list still shows through the Back button | Does it still show through after you reopen the screen? Is there a `filled 1 button(s)` line in `out\list_back_button.log`? |
| The save editor still reports it after a quest was created | Is there an `ids: index['facility'] ->` line in `out\facility_numbering.log`? |

### `148_fix_enemy_panel_crash`: Enemy panel crash fix

> Disabled because `152_fix_small_bugs` has merged it.
> It is loaded only in debug mode (see "Debug mode" in `README.md`).
> 152 makes the same fix (see the DOC.md of 152).

If you open and close your items while a battle is being processed (while an enemy image is being generated, or while the choices show "…"), the game can crash.

With this MOD installed, the same operation does not crash.
When you close your items, the enemy panel is shown with the latest contents.

- There are no settings

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| It still crashes when you open your items during a battle | Does the end of `crash_log.txt` show a `ZeroDivisionError` in `update_enemy_display`? Is there an `updated while folded` line in `out\enemy_panel_crash.log`? |
| The enemy panel stays old after you close your items | Is there a `redrew the enemy panel` line in the same log? It is also fixed by the game's own update after the next move |

### `149_fix_injury_after_load`: Injury after load fix

> Disabled because `152_fix_small_bugs` has merged it.
> It is loaded only in debug mode (see "Debug mode" in `README.md`).
> 152 makes the same fix (see the DOC.md of 152).

When you are injured in a quest event, the ability scores go down according to the body part and the severity of the injury (a minor wound to the body gives Con ×0.95).
In the game without MODs, when you load a save, the injury stays but only the ability scores return to their original values.
Until the injury check next runs in a quest event, the ability scores are not lowered even though you are injured.

With this MOD installed, right after loading it rebuilds the ability scores with the injuries applied.

| | Without the MOD | This MOD |
| --- | --- | --- |
| Str / Dex / Con after loading with a minor wound to the body and a severe wound to the arm (originally 30 / 30 / 30) | 30 / 30 / 30 | 28 / 26 / 28 |

- If there is no injury, it does nothing
- Only the protagonist has injuries, so it does not concern party members
- Max stamina is loaded still lowered even without the MOD, so it is not touched
- There are no settings

Which body part lowers which ability score can be seen in the health status panel of the character sheet if `121_ui_character_sheet` is installed.

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| The ability scores are not lowered even after loading | Is there a `倍率を掛け直した` (multipliers were applied again) line in `out\injury_after_load.log`? If not, the protagonist has no injury |
| A `WARN` line appears | The game's function that rebuilds the ability scores has changed with an update |

### `150_fix_companion_relationship`: Companion join fix

The `Companion` (`仲間`) relationship is attached in a character's relationship field only when affinity crosses 50 during `Socialize` (`他者と交流`) at an inn.
In the game without MODs, a party member who passed 50 earlier outside socializing, such as by clearing a quest, never becomes a companion no matter how many times you socialize afterward.

With this MOD installed, if the affinity of a party member you socialized with at an inn is 50 or more, they become a companion after the socializing.
The screen shows the same `〈名前〉はいまや仲間と呼べる。` (X can now be called a companion.) as the game.

| The one you socialized with at an inn | Without the MOD | This MOD |
| --- | --- | --- |
| Affinity crossed 50 during socializing | Becomes a companion | Becomes a companion (as the game has it) |
| A party member whose affinity was already 50 or more before socializing | Does not become a companion | Becomes a companion |
| Affinity below 50, or not a party member | Does not become a companion | Does not become a companion |

- Without socializing, they do not become companions. Merely passing 50 by clearing a quest does nothing
- Once attached, `Companion` is not removed even if affinity drops (the game does not remove it either)
- Socializing in the game without MODs means meeting the owner of a facility in town, so to socialize with a party member, you need the `Socialize with companions first` setting (`交流の相手を同行者から選ぶ`) of `327_inn_quality` (default ON). If there are several party members, one per socializing
- There are no settings

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| They do not become a companion even after socializing | The line for that socializing in `out\companion_relationship.log`. If it says `同行者ではない` (not a party member) or `未満` (below), the conditions are not met |
| A `WARN` line appears | The form of the socializing closing step has changed with a game update |

### `151_fix_language_gaps`: Fixes for errors and missing text in translated displays

When you play the game without MODs in English, signing up from `Enter Match` at the colosseum does not start a match.
The game calls a function that is missing from its English prompts and stops.
The closing step after a won match stops for the same reason.
Also, text that has no English row in the game's translation table, and text that is broken by hitting another row of the table, is shown in Japanese.

With this MOD installed, the two stopped scenes run through the Japanese prompts instead, and the answers come out in English.
Missing and broken translations are shown as English text.

| Scene in English | Without the MOD | This MOD |
| --- | --- | --- |
| Signing up at the colosseum | The match does not start | The match starts. The opponent's name and description are in English |
| After winning at the colosseum | Stops without the closing text | The match summary is shown in English |
| Colosseum reception, gambling screens, inn room names, record headings | Left in Japanese | English |
| A date range such as `14日前-7日前` | `14日前-7 days ago` | `From 14 to 7 days ago` |
| Lines for the hero moving, a hired companion joining, and buying an item | The first half is left in Japanese | English |
| The lodging rules given to the innkeeper when you talk to them | Left in Japanese | English |
| The page button when there are many choices | `次` | `Next` |
| The words for enemies and allies given to the judgment of an enemy's turn | Left in Japanese | English |
| The life records written when you rest at an inn and when the innkeeper lodges you | Left in Japanese | English |

- Nothing changes in Japanese
- In Traditional Chinese too, text that has no Traditional Chinese translation in the game is shown in English
- If a later version of the game has the missing functions, the game's functions are used
- For the two scenes, the Japanese prompt is sent with one added line telling the model to write in English. The wording differs from the game's English prompts
- There are no settings

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| Matches at the colosseum still do not start in English | The `created scripts.llm.english.llm_manager:colosseum_enemy_generator` line in `out\modloader.log`. If it is missing, the MOD did not apply |
| The match summary is shown in Japanese | Whether `out\language_gaps.log` has a `colosseum_battle_summarizer ran through the Japanese prompt` line for that match |

### `108_fix_shop_inventory_overflow`: Fix the crash when opening the trade screen

Fixes the `IndexError` that crashes the game the moment you try to buy or sell at a shop.
When the placement of items overflows, it hands the item to the game's own "place in an empty spot" function.

> Disabled because the game merged this in main_024.
> It is loaded only in debug mode (README, "Debug mode").
> However, this crash cannot be triggered on purpose, so it has not been confirmed
> whether the game fixed it or this MOD was preventing it.
> If the game crashes on the trade screen, turn on debug mode and bring this MOD back.

#### When something goes wrong

| Symptom | What to do |
|---|---|
| The game crashes when you try to buy or sell at a shop | Turn on debug mode and bring this MOD back. Instead of crashing, an overflowing item may be placed in a different slot |

### `109_fix_item_detail_autosize`: Fix item descriptions being cut off

Fixes the description box having a fixed size, which made long descriptions and long names unreadable.
The frame grows only when the text does not fit (items of ordinary length look the same).

| Setting | Meaning |
|---|---|
| Widest the detail box may grow (x original) | The largest multiple of the original width (default 3.0) |

#### When something goes wrong

| Symptom | What to do |
|---|---|
| An item description is cut off partway | Inject again. The frame then grows. A description too long to fit even so is capped at the height of the screen |

### `110_fix_character_name_path`: Fix NPC images not being made because of the name

When a name contained characters that cannot be used in file names, such as `"`,
portraits and other images were silently never made, with no error.
This MOD fixes that by replacing those characters in the name with full-width ones (the display looks almost the same).
It also fixes NPCs that are already in the world.
The names it rewrote are recorded in `out\character_name.log`.

> Disabled because the game merged this in main_024.
> It is loaded only in debug mode (README, "Debug mode").
> The game now fixes names itself.
> This MOD rewrites the name itself and leaves it in the save, so if you keep it installed,
> it would also change names that do not need fixing.

#### When something goes wrong

| Symptom | What to do |
|---|---|
| Only a particular NPC has no portrait or image | Inject again. If the name was the cause, it is fixed, and the image is generated the next time one is made (in a conversation or a battle) |

### `120_fix_npc_name_collision`: Fix duplicate NPC names

When the name of a generated NPC reads the same as someone already in the world,
this MOD renames the NPC by picking an unused name from the bundled roster.
Besides exact matches, names that look like the same person when read are treated as duplicates too.

| Form | Example |
| --- | --- |
| Spelling variants | `ビクトル` / `ヴィクトル` (`ヴァ` and `バ`, `ティ` and `チ`, presence of a long vowel mark, voiced marks) |
| With a modifier | `ビクトル` / `「隻眼の」ビクトル` (the one-eyed Victor) |
| Only one of given name and surname matches | `ビクトル` / `ビクトル・ローウェン` |

Smaller LLMs (the Gemma family) repeat the same words more, so the effect is larger.

The replacement name is chosen from the roster.
If a program assembled names or an LLM wrote them, they would be hit or miss as reading material,
so only the prepared names are used.
Male and female names are chosen by the save's `category` (`young man` / `teenage girl` and so on).

```text
ヴィクトル（middle-aged man）  ->  ランスロット
「隻眼の」ビクトル（old man）  ->  エドワード
ビクトル・ローウェン（young man）->  孤独なアルマン
びくとる（young woman）        ->  アドリアナ
```

An epithet is added at 10% (changeable in the settings).
Forms such as `「死神」` (the Reaper), `沈黙の` (the silent) and `死を運ぶ` (bringer of death) are put before the name.
An epithet the original name had is not carried over (because the new name belongs to a different person).

The roster is `runtime\mods\120_fix_npc_name_collision\npc.default.json` (600 names each and 300 epithets).
To replace it, copy it to `npc.json` in the same folder and edit that (it takes priority and is not lost when the MOD is updated to a new version. If you edited the default file, an update through the GUI renames it to `npc.json` and keeps it).
The format is `{"male": [...], "female": [...], "epithets": [...]}`.
Only these three keys are read,
and any other keys are ignored (a roster made with another tool can be used too).

When the game language is English, names are chosen from the English roster `npc.default.en.json` (about 300 names each and about 150 epithets).
English epithets go after the name (`Arthur the Silent`).
To replace it, copy it to `npc.en.json` in the same folder and edit that (it takes priority).
Other languages (such as Traditional Chinese) also use the English roster.

Which name is used is drawn at that moment, so if you regenerate the world the cast changes too.
Once a name has been given, however, it does not change (the rename is also written to the save,
so from then on that NPC is no longer a duplicate).
When the roster cannot be read, or when the names in the roster have all been used up,
no new name is made; it only records this and leaves the original name.

With a setting, this MOD can name every new NPC even when there is no duplicate (`Name every new NPC from the roster` (`新しい NPC の名前を必ず MOD が付ける`).
Default OFF).
Names written by the LLM are discarded and drawn from the roster, so the roster decides the tendency of names that appear in the world.
NPCs already in the world do not change even when it is ON (only newly born NPCs are affected).

When an NPC is renamed, the old name written in the descriptions and personalities of residents of the same town is changed to the new one too (version 12).
If another resident of that town has the same name, the text is left as it is, because it cannot be decided who is meant.

Residents created before you play with the world's bulk generation are also matched against the residents of the same world and fixed when they are created.

Enemies and monsters are excluded (three `ゴブリン` (goblins) in the same battle are not duplicates).
The player is not renamed either.
Renames are recorded in `out\npc_name.log`.

| Setting | Meaning |
| --- | --- |
| Name every new NPC from the roster | Default OFF (rename only on a duplicate). If ON, all names of NPCs born from now on are taken from the roster |
| Chance of adding an epithet (%) | Default 10. 0 adds none. With "Name every new NPC from the roster" ON, 10% of the world gets an epithet |
| How close counts as a duplicate | `strict` only when the readings match exactly / `normal` (default) up to a one-character difference / `loose` also catches short names and two-character differences |
| Treat voiced and unvoiced kana as the same sound | Default ON. Makes `ビクトル` and `ピクトル` duplicates. It applies only when they match exactly once the voiced marks are removed, and is not added to "How close counts as a duplicate" above |
| Also rename duplicates already in the world | Default OFF (record only). Images of existing NPCs are in a folder named after the name, so after a rename only the images made next go to the new name |

#### When something goes wrong

| Symptom | What to do |
| --- | --- |
| NPCs with similar names line up | Inject again. It takes effect from NPCs generated afterward. To fix existing duplicates too, turn "Also rename duplicates already in the world" ON |
| An NPC who should be a different person was renamed | Set "How close counts as a duplicate" to `strict`. `out\npc_name.log` records which one it collided with |
| A name that does not fit the world setting is given | Put in `npc.json` to replace the roster (above). Names already given do not change |
| You see the same name many times | Names are drawn from the roster, so a small roster repeats. Add names to `npc.json` |
| You do not like the names the LLM gives in the first place | Turn "Name every new NPC from the roster" ON. All NPCs born afterward are named from the roster |
| A duplicate is not renamed | If `no roster` appears in `out\modloader.log`, the roster cannot be read (check the format of `npc.json`). If `no free name in the roster` appears, the roster is used up |

### `123_fix_new_character_level`: New character level fix

Fixes newly created characters starting at level 60 with 0 experience.
The cause is that the line where the game builds the player passes 60 as the level.
A few lines later it calculates the maximum stamina as if the level were 1,
so a single character is inconsistent (HP is `Con × 52` for level 60, and the maximum stamina is 10 for level 1).
For how the cause was identified, see VERIFICATION_LOG.md §2.36.

> Disabled because the game merged this in main_025.
> It is loaded only in debug mode (README, "Debug mode").
> Newly created characters now start at level 1.
> However, the game's fix does not affect existing saves.
> Only if you want to repair characters saved at level 60 because of this bug,
> turn on the setting below and load that save.

Because the level is returned to 1, HP is also recalculated for level 1 (in measurements, 4.7 to
4.9 times Con).
It takes effect only when this inconsistency is present, and does nothing automatically once the game is fixed.
The record is `out\new_character_level.log`.

Saves already stored at level 60 are not repaired by default (because the level and
HP of a character you had been playing dropping without notice would cause more trouble).
Only a warning is written to the record, so turn the setting ON if you want to repair them.

| Setting | Meaning |
|---|---|
| Also repair characters already saved at level 60 | Default OFF. If ON, a save made by this bug is returned to level 1 at the moment it is loaded |

### `125_balance_charisma_impression`: First impression balance

The feelings an NPC holds toward the player are kept in two sentences: the first is affinity,
and the second is how attractive the player looks.
This second one is decided by the player's charm alone,
and neither who the other party is nor how close they have become enters into it.
As a result, a character who put points into charm
is seen from the very first meeting by everyone in the world at the top rung, `耐え難いほど魅力的に見えている` (looks irresistibly attractive).

This sentence is included in the prompt passed to the LLM at every conversation.
As a result, whoever you ask for anything, an unconditionally friendly reply comes back.
Negotiation and persuasion succeed on their own, and the difficulty drops.

The wording of each rung is the game's, and only which rung applies is decided anew from two factors.

- Each party's taste: even with the same charm, it looks different to different people.
  It is fixed per party, so the same person always sees you the same way (it does not waver from one conversation to the next).
  In scenes where the party is not determined, such as clearing a quest, training and socializing on vacation,
  the way of seeing decided earlier is kept
- How close they have become: while affinity is shallow, it does not reach the upper rungs.
  The top rung appears only for those at `多少の好意がある` (feels some affection) or higher

It does not put low-charm characters at a disadvantage.
Taste and closeness never drop a character to `ひどく醜く思っている` (finds you extremely ugly),
and it never lowers the rung of a character who is at the bottom rung without the MOD.
What it lowers because the two have not become close is only down to the rungs with no sentence attached (the band where charm is average).
Seeing you as lower than that happens only with parties whose taste does not match.
The affinity rungs themselves are not touched either.

The order and thresholds of the rungs are read from the game itself at every launch,
so it follows even when the game is updated and rungs are added or removed, and it works in languages other than Japanese.
The order it read is shown at the top of
`out\charisma_impression.log` (this is where to check whether it is working).

| Setting | Meaning |
| --- | --- |
| How far each NPC's taste can shift the rung | Default 1. With 0, everyone sees the same rung (only closeness has an effect). With 2 or more, the spread is larger |
| Affection rungs needed before charm counts in full | Default 4 (= `多少の好意がある`). The top rung also appears only after reaching this. With 0, charm counts in full from the first meeting |
| Keep the top rung ("irresistibly attractive") (`耐え難いほど魅力的に見えている`) | Default ON. Appears only for parties who have become close. If OFF, the ceiling becomes `強い魅力を感じている` (feels a strong attraction) |

| Symptom | What to do |
| --- | --- |
| Nothing changes | Look at the top of `out\charisma_impression.log`. If the order of rungs is not shown, the game's structure has changed (the reason is shown on the same line) |
| No difference between parties | If `相手が拾えない` (cannot pick up the party) appears in the same log, the party being talked to cannot be identified (only closeness is in effect). Below it, the contents of the caller at that time are copied. Please report that too (once we know where the party is, it can be picked up) |
| Everyone sees you coldly | Lower "How far each NPC's taste can shift the rung", or make "Affection rungs needed before charm counts in full" smaller |
| You want to go back to the original uniform behavior | Disable the MOD. Sentences already saved are rewritten the next time you converse with that party |

### `128_item_image_variety`: Spread item image choices across similar candidates, add pictures for weapons, armor, clothing and consumables the stock art lacks, and show stock pictures as redrawn versions

An item's image is chosen as the single picture most similar to the appearance text (one English sentence) generated with the item.
There is no randomness, so for item kinds whose appearance text is formulaic, the choice concentrates on the same image (in measurements, 35 of 52 potions had the same single image. For the figures from the investigation, see
VERIFICATION.md §3.26).

This MOD keeps the "appearance text -> image" mapping table per world in
`state\item_image\<world>.json` (version 6).

- Getting the same item again gives the same image. The same drop from the same enemy comes to selection with the same appearance text
  saved when the quest was generated, so the table returns the same image.
  When images are added or redrawn and the table's image drops out of the candidates for that appearance text, it is chosen again from the next item you obtain (version 12. The images of items you already have do not change)
- For an appearance text seen for the first time, it assigns an image not yet used
  from among similar candidates (at least a set fraction of the top 1 similarity, up to the maximum count). "A different name but the same image" disappears here
- The table is kept in a file, so it works across restarts and sessions. There is no randomness,
  and the same history and the same steps give the same images

It also bundles an extra dictionary that attaches descriptions to 305 images not in the embedded dictionary,
and adds them to the choices.
The breakdown is document 105 / creature_part 171 / mushroom 28 / accessory 1.
These 305 images are never chosen in the game without MODs.

It also adds images of weapons, armor, clothing, accessories, consumables, parts and materials that the game's own art lacks.
In the game without MODs, if you obtain a rifle you get the image of a spear or a sword, if you wear a uniform you get the image of armor, and a bandage gets one of the four medicine images.
Weapons are 1.5 times the game's weapon sizes (small 48x48, medium 48x96, large 48x144, polearm 48x192, throwing 48x48), armor and accessories are 64x64, and consumables and parts are 48x48, 1.5 times the game's materials.
The number of cells occupied is decided by the item kind, so every one is drawn in the same cells as the stock art.
For body items, I looked at the images and sorted them: items that protect the body, such as armor and bulletproof vests, go to body armor, and shirts, jackets, cloaks and robes go to clothing.
The images were made from single pictures created with an image-generation AI.

The added images are divided into 58 categories grouped by item kind and genre (guns: cyberpunk, weapons: medieval, armor: school and school uniforms, and so on). For each category you choose one of three ways of using it.

| Usage | How it is chosen |
| --- | --- |
| Do not use | Images of that category are never chosen |
| Mix with stock images | They go into the same candidates as the game's art. The variety of sword and armor images increases |
| Only when similar | Only when the image most similar to the appearance text is in that category and is clearly more similar than the game's original images, it is chosen from within that category. This prevents things such as a uniform image attached to a "linen tunic" in a dark fantasy world |

| Kind | Genre | Count | Default usage |
| --- | --- | --- | --- |
| Guns | Cyberpunk | 88 | Only when similar |
| Guns | Corporate | 122 | Only when similar |
| Guns | Fantasy | 52 | Only when similar |
| Guns | Futuristic | 48 | Only when similar |
| Guns | Modern | 52 | Only when similar |
| Guns | Muzzle-loading | 42 | Only when similar |
| Guns | Shotgun | 50 | Only when similar |
| Guns | Sniper rifle | 38 | Only when similar |
| Guns | Explosives | 36 | Only when similar |
| Weapons | Medieval | 272 | Mix |
| Weapons | Magic | 178 | Mix |
| Weapons | Magic and other genres | 72 | Only when similar |
| Weapons | SF | 300 | Only when similar |
| Weapons | Japanese-style | 105 | Only when similar |
| Weapons | Modern and SF | 39 | Only when similar |
| Weapons | Post-apocalyptic | 40 | Only when similar |
| Weapons | High fantasy | 10 | Mix |
| Weapons | Dark fantasy | 10 | Mix |
| Armor | Medieval | 290 | Mix |
| Armor | Fantasy | 150 | Mix |
| Armor | High fantasy | 146 | Mix |
| Armor | Dark fantasy | 233 | Mix |
| Armor | Magic and SF | 24 | Only when similar |
| Armor | Early modern | 237 | Mix |
| Armor | Accessories | 182 | Mix |
| Armor | School and school uniforms | 245 | Only when similar |
| Armor | Modern | 323 | Only when similar |
| Armor | Cyberpunk | 311 | Only when similar |
| Armor | SF | 193 | Only when similar |
| Armor | Steampunk | 125 | Only when similar |
| Armor | Post-apocalyptic | 145 | Only when similar |
| Armor | Western | 118 | Only when similar |
| Armor | Japanese-style | 188 | Only when similar |
| Armor | Military and ceremonial uniforms | 122 | Only when similar |
| Machine parts | SF | 172 | Only when similar |
| Machine parts | Steampunk | 75 | Only when similar |
| Machine parts | Magitech | 144 | Mix |
| Food | Rations | 113 | Only when similar |
| Food | Ingredients and travel food | 294 | Mix |
| Food | Cooked dishes | 482 | Only when similar |
| Food | Early modern | 34 | Only when similar |
| Medical supplies | Fantasy | 186 | Mix |
| Medical supplies | Modern and SF | 252 | Only when similar |
| Medical supplies | Early modern | 10 | Only when similar |
| Materials | Magic | 200 | Mix |
| Materials | Monsters | 237 | Mix |
| Materials | Modern and SF | 133 | Only when similar |
| Tools | Travel tools and curiosities | 217 | Mix |
| Tools | Genre tools | 114 | Only when similar |
| Tools | Japanese-style | 134 | Only when similar |
| Treasures | Fantasy | 185 | Mix |
| Treasures | Modern and SF | 99 | Only when similar |
| Treasures | High fantasy | 10 | Mix |
| Treasures | Dark fantasy | 10 | Mix |
| Treasures | Early modern | 10 | Only when similar |
| Documents | Modern and SF | 81 | Only when similar |
| Documents | Medieval and fantasy | 50 | Mix |
| Documents | Early modern | 10 | Only when similar |

Tested on 331 appearance texts of swords and spears, a gun image was attached in only one case: an SF greatsword with an embedded glowing core.

An image is chosen by the one-sentence English appearance text (the appearance text) that the LLM writes when it makes the item.
For items obtained through game events (picking up a keepsake, examining an altar and so on), the game does not specify in its prompt how to write the appearance text, so it comes back in Japanese and an image unrelated to the item is attached.
This MOD adds one sentence, "write the appearance text in English", to the event-judgment prompt.

The item kind (tool, medicine, material and so on) is decided by the game together with the appearance text, so a bandage may come as a tool and dynamite as a potion bottle.
When nothing in that kind's images fits, it also searches the images of other kinds of the same size (one cell) (`Search other item kinds` (`部位をまたいで探す`). Default ON).
It crosses over only when the most similar image of that kind clearly does not fit and an image of another kind clearly does.
Only the image changes; the item kind and the slot it can be equipped in do not change. Weapons and armor do not cross over (the image size differs by kind).
A copy of the image used is placed in `state\item_image_cross`.

Similarity between the appearance text and an image is compared over the whole sentence, so if the color or material is the same, things can be judged close even when the objects differ (a leather pouch for a leather belt, a longsword for a short spear).
If you turn `Ask the AI to check the kind of object` (`物の種類を AI に確かめる`) ON, the descriptions of the top 10 closest images are shown to an AI, which is asked for the images of the same kind of object as the appearance text and, among them, the single best match (default OFF).
If the closest image is that one, only images of different kinds are removed from the candidates (spreading to similar images is the same as when OFF).
If it is a different image, the single image the AI answered is attached.
Querying the AI adds one short request for each item that appears for the first time (with a cloud AI, that costs money).
When there is no image of the same kind in the top 10, the order of closeness is recomputed using only the object's name the AI wrote in the same answer (such as `散弾銃` (shotgun), without colors and decoration), and that image is attached.
For an item where words of decoration pushed the matching image out of the top ranks (a shotgun wrapped in frost and light getting a sword image, for example), this gives a matching image.
When there is no close image even by the object's name, or when the AI does not answer, the image is the same as when OFF.
Images attached before turning it ON stay as they are.

The game's original images are not matched in style with the added images.
So this MOD bundles images in which the original pictures are redrawn in the style of the added images, with the same object in the same orientation, and shows them in place of the originals (`Show stock images as redrawn versions` (`素の絵を描き直しで見せる`). Default OFF).
The redraws were also made with an image-generation AI.
Images with no redraw appear as the original.
What changes is the images shown on the inventory, equipment, trade and crafting screens, and the images of items you already have change too.
The save keeps the path of the original image, so if you turn the setting OFF or remove the MOD, the original images return.
When choosing too, redrawn images are compared by the description of the redrawn image.
Even for images whose original description pointed to a different object than the image (a pile-of-plates image described as a snake, for example), the image shown on screen is chosen to match the appearance text.

There are two settings to reduce images that do not match the appearance.

- `Max similarity gap from top1` (`候補にする類似度の差の上限`) (default 0.05). Images farther than this gap from the most similar image are not made candidates.
  To avoid getting the same image as another item, the choice is spread among the candidates, so if the range of candidates is wide, an image that clearly fits worse than the most similar one gets attached
- `Penalty for a different color or material` (`色・材質が違う絵を下げる量`) (default 0.05). When the color words (red, blue, gold and so on) or material words (iron, wood, glass, leather and so on) differ between the appearance text and the image description, that image is treated as less similar by that amount.
  This reduces cases such as an orange vial getting attached to a "pale blue vial".
  Only images whose description is known (added images, images in the extra dictionary, redrawn images) are compared, and if no image of the matching color exists, an image of a different color is also chosen.
  It works only when `Show stock images as redrawn versions` is ON (when OFF, the color of the original images is not known, so only the added images are lowered)

The images of items you already have are not changed.
It affects only what is newly generated after installing the MOD.

You change the settings on the MOD's settings screen (`Image categories and list` (`絵の分類と一覧`)).

- You decide how each category is used. The All Worlds settings work in every world, and the Per World settings override the All Worlds settings in that world only.
  For example, you can set guns to unused for all worlds and use guns only in a modern world
- If you put a genre weight (0 to 1) per world, images of categories that fit that genre are more likely to be chosen.
  For an SF world you put "SF 1, Cyberpunk 0.5", and for a Japanese-style world "Japanese-style 1".
  Medieval is for medieval items without magic, and Fantasy is for items with magic elements. For a sword-and-sorcery world add "Medieval 1, Fantasy 1", and for a dark world "Dark fantasy 1". All defaults are 0 (the selection works as before)
- On the `Genre fit` (`ジャンル内の重み`) tab you can change how well each category fits each genre (defaults are bundled; `Reset to Defaults` brings them back).
  The selection adds "the world's genre weight × the category's genre-fit weight × the similarity added at weight 1 (default 0.15)" to the image similarity
- On the `Gallery` (`画像一覧`) tab, choose a category, a source sheet (the original single picture grouped into the category; `All` can also be chosen) and a type to view those images side by side. Hovering the mouse over an image shows the one English sentence compared when choosing. `Background` switches the ground behind the images among light gray, black and the game's dark green
- Images of unused categories are no longer attached to newly obtained items. Items that already have such an image keep showing it
- Per World settings take effect from the next time an item is made, even with the game open

| Symptom | What to do |
| --- | --- |
| Nothing changes | Check whether `chose` lines appear in `out\item_image.log`. If not, the hook is not working |
| Images appear that do not match the appearance and the description | Lower `Max similarity gap from top1` (the closer to 0, the more only images close to the most similar one remain). If the color or material is different, raise `Penalty for a different color or material`. If `for '…'` in `out\item_image.log` is in Japanese, the appearance text came back in Japanese (another MOD's prompt that makes the LLM create items does not tell it to write the appearance text in English) |
| The same images still keep appearing | The stock of that item kind may be small in itself (medicine has only four). Look at the `qualified` count in the log |
| An item with an added image now has an empty image | Images removed because they were redrawn in a version update are automatically replaced with the most similar current image of the same kind when loaded, or when the item is shown on the inventory, equipment or trade screens (a `retired:` line appears in the log). Otherwise, if you remove this MOD or delete that category's folder (`images\<category>`), items with images from it end up with no image (the images are in the MOD's folder). Put it back and the images come back too |
| You do not need any of the images of a category | Set that category to "Do not use" on the settings screen. If you also want to reduce the size, you may delete `images\<category>` and `data\<category>` (the MOD still works after deleting them) |
| You want to reset the history and start over | Delete that world's `state\item_image\<world>.json`. You may also delete the file if it remains after you deleted a world |
| The game's original images are not redrawn | Turn the `Show stock images as redrawn versions` setting ON (default OFF). Images that do not change even with it ON have no redraw yet. An image shown as a redraw gets a `redraw: shown` line in `out\item_image.log` |
| An image of a different kind from the item got attached (an image of a creature material on a medicine vial, for example) | It is an image attached by `Search other item kinds`. The `chose` line in the log carries `from <kind>`. If you do not want it, turn it OFF in the settings (images already attached stay as they are) |
| The color and material match but the object is different (a pouch for a belt, for example) | Turn the `Ask the AI to check the kind of object` setting ON. Replaced images are recorded in the `kind: top1 …` line of the log, and items for which no image of the same kind existed in the `kind: no picture of the same kind` line |

#### LLM usage

- Setting "How images are picked / Ask the AI to check the kind of object": 1 request (roughly 1,000 tokens) per newly seen item

### `129_balance_item_price`: Reprice items

The pricing of the game without MODs hardly looks at rarity.
At the same value tier, a common item and a mythic item come out at about the same amount, and the price when selling to a shop is even lower.
Examples picked from real saves:

| Item | The game without MODs |
| --- | --- |
| Mythic treasure (value tier 66) | Sell Price 102G |
| Epic magical material (value tier 4) | Sell Price 3G |
| Mythic relic (value tier 12) | Sell Price 7G |
| Magical dagger (Attack 245) | Buy Price 1,831G |

An inn's Simple Bed is 10G, and the most expensive room (Luxury Room) is 1000G.
Prices in this world are such that both are paid three months in advance,
so selling legendary loot does not even reach one Luxury Room.
There is no point in selling what you pick up, and little reason to buy what is lined up in shops.

This MOD rebuilds the price from the item itself.
It does not multiply the original amount by a factor, so rarity, which had no effect, takes effect here too.

```text
price = base amount per kind × rarity multiplier × kind multiplier × skill/upgrade × overall multiplier
```

- Items that have ability values (a weapon's attack, an armor's defense, a medicine's healing amount) use the ability value as the axis.
  Even at the same tier, a stronger item is more expensive
- Items without ability values (materials, treasures, tools, books) use the value tier as the axis
- The price when selling to a shop is 40% (default) of the price at which the shop sells

How much it comes to by default:

| Item | The game without MODs | This MOD |
| --- | --- | --- |
| Common dagger (Attack 23) | 72 | 282 |
| Common dagger (Attack 96) | 463 | 2,090 |
| Magical dagger (Attack 245) | 1,831 | 15,500 |
| Common leather armor (Defense 227) | 1,833 | 6,260 |
| Common medicinal herb (heals 8) | 14 | 52 |
| Magical medicine (heals 198) | 353 | 2,970 |
| Magical magic material (tier 24), buy | 128 | 1,210 |
| Magical magic material (tier 24), sell | 20 | 484 |
| Mythic relic (tier 12), sell | 7 | 1,910 |
| Mythic treasure (tier 66), sell | 102 | 22,400 |

No item becomes cheaper than in the game without MODs.

Equipment (weapons and armor) is more modest than materials and treasures because the default kind multipliers make it so.
It is faster to pick up equipment on the road than to buy it in shops,
and materials and treasures have no use other than selling to shops.
For the same total, putting more weight on the materials side balances better as a destination for what you pick up.
If you want to progress by buying equipment in shops, set the weapon and armor multipliers back to 1.0.

| Setting | Meaning |
| --- | --- |
| Overall multiplier | Default 1.0. Applied last to every price. Use 0.5 if it feels expensive, 2.0 if it feels cheap |
| Shop buy-back rate | Default 0.4. The price when selling to a shop is this fraction of the price at which the shop sells |
| Weapon multiplier / Wearable multiplier (armor and accessories) | Default 0.7 |
| Healing item multiplier / Consumable multiplier | Default 1.0 |
| Utility multiplier | Default 0.8 |
| Material multiplier | Default 1.5 |
| Rarity multiplier: rare / magical / epic / legendary / mythic | Default 1.4 / 2.0 / 3.0 / 4.5 / 7.0 (common is always 1.0) |
| Bonus per upgrade level | Default 0.3. Added for each step to equipment upgraded at the blacksmith |
| Multiplier for items with a skill | Default 1.5 |
| Price floor / ceiling | Default 5 / 9,999,999 |
| Reprice items when they are shown | Default ON. If OFF, only items made from now on get the new price |
| Match the gold moved to the shown price | Default ON. See "If the display and the settlement differ" below |

The base amounts per sub-kind (32 kinds such as dagger, gem and treasure) are not in the GUI but in
`RATES` of `runtime\mods\129_balance_item_price\balance_item_price.py`.
For adjustments such as "only gems should be more expensive", edit that.

#### Items in old saves

The price is written on the item itself and kept in the save.
This MOD reprices at the moment the trade screen is opened and at the moment the description is shown,
so even in a world you are in the middle of playing, the next visit to a shop gives the new prices.
Conversely, even if you remove this MOD, the repriced prices remain
(the items the game reprices return to the original first, in order).

#### If the display and the settlement differ

There is no way to check from outside whether the game settles at the displayed amount.
This MOD measures your money before and after a trade,
and if the amount that moved differs from the display, it corrects your money by that difference.
Your money never goes negative.
Runs where it corrected are recorded as `reconcile` in `out\item_price.log`,
and runs where it matched the display are recorded once as `settled`.
After a single trade one of them appears,
so the log tells you whether it was "correct" or "no trade has happened yet".

#### When something goes wrong

| Symptom | What to do |
| --- | --- |
| The price does not change | Look at `out\item_price.log`. If there is only the `installed` line and no `->` line, the pricing path has not been passed through yet (open a shop, or hover the cursor over an item) |
| Too high or too low | Move the "Overall multiplier". For a particular kind, use that kind's multiplier |
| Only a particular item is off | The `[...]` in the same log is the axis of the price (`攻撃力=96` (attack=96) or `value=24`). If `skip` appears, that item's value tier and ability values could not be read (`skip` is one line per item per launch) |
| A large number of `reconcile` lines appear | The game settles at amounts different from the display, and this MOD corrects it every time. The behavior is correct, but please report it with these lines attached |
| You want the original prices back | Disable this MOD, then open a shop and wait for the lineup to be replaced (if you also use `312_shop_restock`, they return on the replacement day) |

### `134_balance_item_effects`: Rebuild item effects per category, and use items on companions

What this version rebuilt is healing items.
The additional effects of weapons and armor and the effects of tools, books and materials come later (the files are split per category).

#### Healing items

In the game without MODs, food and medicine behave the same way: they cost the stamina equal to the `Fatigue` (`疲労負荷`) (9 to 11 for any item) and restore HP by the `Heal` (`回復`) amount.
The stamina cap is 10 at level 1, so early on, using one item uses up the stamina (GAME.md §2.13.2).

This MOD separates how each sub-kind works, and does not charge stamina.
Items can also be used on companions traveling with you ("Using items on companions" below).

| Sub-kind | Effect | What the description shows |
| --- | --- | --- |
| Food (food) | Restores stamina | `スタミナ回復: N` (Stamina recovery: N) |
| Drink (drink) | Restores stamina (70% of food) | `スタミナ回復: N` |
| Medicine (medicine) | Heals by a share of max HP | `回復: N%` (Heal: N%) |
| Potion (potion) | Heals by a share of max HP (a quarter of medicine) plus removes ailments plus one buff | `回復: N%` / `状態異常: 解除` (Ailments: cured) / `怪力: 筋力 +N` (Might: Strength +N) and the like |
| Herb and mushroom (plant / mushroom) | HP and stamina go up or down | `HP増減: ±N%` (HP change: ±N%) / `スタミナ増減: ±N` (Stamina change: ±N) |

The amount is decided by the value tier (1 to 70, the same as the quest difficulty of that area) and the rarity, and a ±10% spread is drawn once when the item is made and written in the description (the same item always has the same amount).
The rarity multipliers are common 0.8 / rare 0.9 / magical 1.0 / epic 1.1 / legendary 1.25 / mythic 1.5.

Stamina (food). It restores 40 to 50% of the stamina cap for that area's level (10 at Lv 1, 26 at Lv 30, 50 at Lv 73):

| Rarity | 3 | 10 | 20 | 30 | 50 | 70 |
| --- | --- | --- | --- | --- | --- | --- |
| common | 3–4 | 5–6 | 7–9 | 10–12 | 15–18 | 20–24 |
| magical | 4 | 6–7 | 9–11 | 12–15 | 18–23 | 25–30 |
| mythic | 5–7 | 9–11 | 14–16 | 18–22 | 28–34 | 37–45 |

HP (medicine, in % of max HP). Even a cheap early medicine restores 15%:

| Rarity | 3 | 10 | 20 | 30 | 50 | 70 |
| --- | --- | --- | --- | --- | --- | --- |
| common | 15–18 | 17–20 | 19–23 | 21–26 | 25–31 | 30–36 |
| magical | 19–23 | 21–25 | 23–29 | 26–32 | 32–38 | 37–45 |
| mythic | 28–34 | 31–38 | 35–43 | 39–48 | 47–58 | 55–68 |

A potion is a quarter of this (4 to 9% for common). Its main effect is removing ailments.
Only bad effects such as poison, frostbite and lowered abilities are removed; good effects that raise an ability, heal each turn or guard stay (version 9).
The effect decides this, not the name, and anything that changes no number is removed.

##### Potion buffs

Drinking a potion gives one buff (version 9).
It ends when the date changes or when another potion is drunk.
It does not run out by number of battles or turns.
One person has only one at a time, and a newly drunk one replaces it.
Drinking during battle uses that turn (the same as the game without MODs).

| Buff | Effect | common | rare | magical | epic | legendary | mythic |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Might (`怪力`) | Strength | +1 | +2 | +3 | +4 | +5 | +6 |
| Agility (`俊敏`) | Dexterity | +1 | +2 | +3 | +4 | +5 | +6 |
| Hardiness (`頑健`) | Constitution | +1 | +2 | +3 | +4 | +5 | +6 |
| Lucidity (`明晰`) | Intelligence | +1 | +2 | +3 | +4 | +5 | +6 |
| Regeneration (`再生`) | Restores this share of max HP each turn in battle | 1% | 1.5% | 2% | 2.5% | 3% | 4% |
| Resistance (`耐性`) | Chance to block an ailment (ability drops included) from an enemy's attack | 20% | 30% | 40% | 50% | 60% | 70% |
| Toughness (`硬化`) | Damage taken | -5% | -7% | -10% | -12% | -15% | -20% |

Which buff it is depends on the words in the item's name and description.
A potion that "fills you with strength" gives Might, one that "cures poison" gives Resistance, and one that "restores mana" gives Lucidity.
For a potion that only says it heals wounds, half give Regeneration and the rest give Might, Agility, Toughness or Hardiness.
It is decided when the item is made and written in the description, so you can tell before buying.

If `121_ui_character_sheet` is installed, the name of the current buff appears in the health status box of the character sheet.

##### Herbs and mushrooms

The increase or decrease from herbs and mushrooms is also decided when the item is made and written in the description.
The size is 0.5 to 1.0 times the food or medicine of the same value tier, and the probability of an increase is 70% (default), separately for HP and stamina.
A bad roll is visible, so you can decide from the description whether to sell it or eat it. Using one never takes HP below 1.

Items in old saves are rebuilt at one of these moments: the inventory screen, the description, or use.
Scrolls (scroll) and the game's bundled `薬草` (medicinal herb) (an item with no sub-kind) stay as they were.

##### Using items on companions

Right-clicking a healing item in your inventory shows Ally between Consume and Discard (version 10).
Pressing it lists the companions traveling with you beside it as "Use on ...".
Pick one, and one item leaves your inventory while its effect goes to that companion.

- Items that heal by percentage use the max HP of the companion they are used on. A potion's ailment cure and buff also go to that companion
- It works in battle too. Like using an item yourself, it takes your turn
- Companions who have fallen or fled the battle are not listed
- Press Ally again, or press anywhere outside, to close the list without choosing

##### Settings

| Setting | Meaning |
| --- | --- |
| Food stamina floor / Stamina per value point | Default 3.0 / 0.35. Food = (floor + value tier × per-point) × rarity |
| Drink rate | Default 0.7 |
| Stamina variance | Default 0.1. A random number of ± this share. Drawn once when the item is made |
| Medicine HP floor / HP % per value point | Default 20% / 0.3%. Medicine = (floor + value tier × per-point)% × rarity |
| HP variance | Default 0.1 |
| Potion HP rate | Default 0.25. A fraction of medicine |
| Rarity multiplier (6 steps) | Default 0.8 / 0.9 / 1.0 / 1.1 / 1.25 / 1.5. For both stamina and HP |
| Chance a herb or mushroom is an "increase" / lower bound of the change | Default 0.7 / 0.5 |
| Potions cure ailments | Default on |
| Curing ailments also removes buffs | Default off. When on, everything is removed, buffs included (how it worked up to version 8) |
| Potions grant a buff | Default on. When turned off, a buff already running stops at once |
| Buff strength multiplier | Default 1.0. Applies to items made from now on |
| Rework items when they are shown | Default on |

##### When something goes wrong

- The numbers do not move when used: does a `consumed` line appear in `out\item_effects.log`? If `refused`, the game did not consume it (the item count has not gone down)
- `疲労負荷: 0` (Fatigue: 0) appears in the description: the item is from before the rebuild. Reopen the screen once
- An item whose `回復` (Heal) is still a plain number: an item rebuilt in version 2 or earlier. It works as that number (it does not become a percentage)
- Drinking a potion gives no buff: check whether the description has a buff line (such as `Might: Strength +3`). If not, the setting "Potions grant a buff" is off
- Ally does not appear: check that a companion is traveling with you. It does not appear for items that stay as they were (scrolls and the bundled `薬草`)

### `142_balance_quest_stamina`: Quest stamina balance

As the game has it, each quest clear reduces stamina by half of the cap.
The quest's difficulty has no effect, and a quest far easier than your level costs the same amount.
You can accept a quest only when stamina is more than half the cap,
so after clearing one from full stamina, you cannot accept the next quest until you rest at an inn.

This MOD decides the amount lost by the gap between the quest's difficulty and your own level, and adds on the damage taken during the quest.
The difficulty is the same number as the "recommended Lv" shown in the destination list.

| Quest | Stamina lost (default) |
| --- | --- |
| 20 or more easier than your level | 10% of the cap |
| Fair (difficulty = level) | 33% of the cap |
| 20 or more harder than your level | 50% of the cap |
| In between | A value connecting the shares above with a straight line |
| Damage taken | +20% when the total HP lost during the quest reaches half of max HP (if less, proportional to the amount lost) |

Example: for Lv 72 with a stamina cap of 49, an easy quest costs 5, a fair one 16, and a hard one 25.
If you lose a quarter of max HP, 5 more is lost. If you lose half or more, 10 more.
With a fair quest, from full stamina you can accept two in a row if you take little damage.

Companions use the same way of deciding, based on their own level and their own damage taken.
It is as in the game that max HP also goes down when stamina goes down, and max HP is recalculated to match the changed stamina.

| Setting | Meaning |
| --- | --- |
| Stamina spent on a fair quest (% of max) | Default 33. The game's own value is 50 |
| Stamina spent on an easy quest (% of max) | Default 10. The game's own value is 50 |
| Stamina spent on a harder quest (% of max) | Default 50 |
| Level gap that reaches the easy / harder value | Default 20. With 0, every quest below your level takes the easy share and every quest above it the harder share |
| Extra stamina for damage taken (% of max) | Default 20. With 0, damage taken is ignored |
| HP lost for the full extra (% of max HP) | Default 50. When the total HP lost during the quest reaches this, the full amount applies. HP lost between heals is added too |
| Use the same rule for party members | Default ON. If OFF, companions lose half as the game has it |

If you set all three shares to 50 and damage taken to 0, it returns to the game's own behavior (the MOD does nothing).

| Symptom | What to do |
|---|---|
| Nothing changes | Look at `out\quest_stamina.log`. At each clear, one line appears with the level gap, the share, the HP lost, the amount lost and the stamina before and after. If there is no line, the end of the quest was not detected |
| Damage taken is counted low | If you reload in the middle of a quest, damage taken before the load is not counted (at the time of the clear, what is lacking from max HP is counted) |

### `135_fix_inn_button_order`: Inn choice order

Only at inns does the game put `Leave` (`出る`) first (`Leave / Stay (N months) / Talk`).
At shops, dojos and the town office, the facility's own action comes first (`Trade / Leave / Talk`),
so this MOD moves the inn's `Stay` (`宿泊する`) in front of `Leave` to match other facilities.
The order is the same even with no MOD installed, so the cause is on the game's side (GAME.md §2.2).
The cause was measured with `232_probe_facility_choices`. A facility's `choices` is a dict in insertion order,
and an inn has only `Leave` in it. The game builds the buttons in that order, then adds the inn's `Stay` after them, and finally adds `Talk`.
A shop's `Trade` is in `choices` ahead of `Leave`, so it comes out first. Only at an inn is the action outside `choices`.

It only reorders `app.buttons` just before drawing, and does not change the contents of the choices.
If `Stay` is already in front of `Leave`, it does nothing.
It tells them apart not by wording but by the spec's class name (`DisplayVacationChoice` and `MovePhaseManager`).
The record is `out\inn_button_order.log` (only when it moved something; it does not write the same order twice).

At your own inn from `331_facility_investment`, the game's `Stay` is hidden and
`Stay for free` (`無料で泊まる`) is shown in its place (the loader's `modfacility`).
That moves first, so `Stay for free` also comes out first.

When `340_shop_lineup` adds `Trade` to an inn, the game builds `Trade / Leave / Stay / Talk`.
This MOD moves `Stay` in front of `Leave`, giving `Trade / Stay / Leave / Talk`.

#### When something goes wrong

| Symptom | What to do |
|---|---|
| The order does not change | Look for a `reordered:` line in `out\inn_button_order.log`. If there is none, it is a screen where the `Leave` spec is not `MovePhaseManager` (such as an order baked in right after loading). Leave once and enter again |
| The order changed at something other than an inn | Only inns should show `DisplayVacationChoice`. Check the spec of the facility that changed with `reordered:` in `out\inn_button_order.log` |

### `137_fix_npc_skill_uses`: NPC skill uses fix

Skills have a limited number of uses, and the game reduces the remainder each time one is used.
The player can no longer select a skill when its remainder reaches 0, but there is no such stop for companions and enemies.
The moves of companions and enemies are chosen by the AI referee from the skill list. The list includes skills with a negative remainder as they are, and the referee keeps choosing them.
In practice there were battles where a companion repeated a self-buff with no visible effect every turn and never attacked, and battles where a boss kept using an all-target debuff beyond its uses (the remainders had dropped to −23 and −2).
The same happens while uses remain: a companion stacked a buff every turn until it was used up, and was no help in the fight meanwhile.

With this MOD installed:

- Skills with a remainder of 0 or less are not shown to the referee. Companions and enemies fight with the normal attack or other skills once a skill is used up.
  The normal attack and skills with no limit on uses (such as fleeing) always remain
- Skills that only buff or debuff (raising your own agility, lowering an enemy's wits, and so on) are not shown to the referee for the number of turns the effect lasts after one use (the skill's duration; 3 turns if none is written).
  The character moves on to attacking without stacking, and can use it again once the effect has worn off. The count is in that character's own turns, and is recounted when the battle changes
- A companion's uses are restored to the maximum when you take a rest at an inn. They are not restored at the end of a quest or by training.
  The game does not restore a companion's uses, so this MOD does
- The player's uses are as the game has them (the game restores them somewhere between the end of a quest and a rest at an inn. Which of the two has not been measured)
- Enemies are made anew for each battle, so there is no need to restore them

A companion's skills whose remainder had gone negative in a battle before installing are not used until the next rest at an inn.

In the game without MODs, a skill's buff or debuff is only text and no numbers move.
If you install `319_battle_tactics` together, buffs and debuffs are applied as status conditions and affect the damage dealt and taken during their duration.

Skills are hidden from the referee only while the referee is being called, and the skills themselves are not deleted.
Even if a save runs in the meantime, the save contains every skill. If you remove the MOD, it goes back to the original.

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| A companion uses a skill beyond its uses | Does a `hid from the referee: spent=[…]` line appear in `out\npc_skill_uses.log`? If not, that move goes through a different referee path = report it with the log |
| A companion keeps using a buff | Do `used … (buff/debuff); resting it for N turn(s)` and `resting=[…]` on the next move appear in the same log? A skill that also has an attack effect is not hidden |
| A companion's skills are not restored after resting | Does a `rest:` line appear in the same log? It is restored with `Rest` (`休養をとる`) at an inn. It is not restored by training or socializing |

### `138_fix_character_image_refresh`: Instant portrait refresh

The game overwrites a character's images to fixed files under `characters\<name>\` (`reduced_color_image.png` for the portrait, `face_image.png` for the face, and so on).
The images on screen keep pointing at the same file, so the old image in the cache keeps showing.
When you regenerate an NPC, the game redraws the portrait, but the face in the party panel stays old until the game is reloaded.

With this MOD installed:

- When a character's image has been drawn, it reloads every on-screen image that points at that character's folder.
  This covers the portrait on the character sheet, the portrait in conversation and the face in the party panel (including the slots added by `116_ui_party_expand`)
- It reloads only the images of the character that was drawn. It does not touch other characters' images
- It does not depend on the image generation method (`sdcpp_cuda` / `sdcpp_vulkan` / `sdcpp_cpu` / `diffusers_openvino`).
  It hooks only the method selected in the game's `config.json` (the four are mutually exclusive, and the game loads only the one selected)
- Images drawn with the protagonist's regenerate button in `408_visual_changes_based_on_equipment` also pass through the same function, so they are reloaded too

It rewrites neither files nor saves. It only reloads what is shown on screen.

#### When something goes wrong

| Symptom | Where to look |
|---|---|
| The face stays old after regenerating | Does `reloaded N image(s) of <name>` appear in `out\character_image_refresh.log`? If not, that image does not point at that character's folder |

### `140_fix_busy_dots_speed`: Waiting dots speed fix

> Disabled because `152_fix_small_bugs` has merged it.
> It is loaded only in debug mode (see "Debug mode" in `README.md`).
> 152 makes the same fix (see the DOC.md of 152).

The "…" that appears in the choice frame while waiting sometimes runs at more than twice the speed.
The game starts one dot animation each time it begins a wait process, so in waits where processing continues, such as the start of a conversation or a battle, several dot animations run at once.
This MOD keeps the dot animation to one and runs it at the normal speed (one frame per about 0.3 seconds).

It stops only the extra dot animations, and the length of the wait and the contents of the choices do not change.
The record is `out\busy_dots_speed.log` (one line when an extra dot animation is stopped; up to 300 lines).

#### When something goes wrong

| Symptom | What to do |
|---|---|
| The dots still run fast | Look for a `stopped an extra run` line in `out\busy_dots_speed.log`. If there is none, the MOD is not applied (look at `modloader.log`) |
| The dots stay still during a wait | Turn this MOD OFF and try the same scene. If it moves with it OFF, report with `out\busy_dots_speed.log` and `modloader.log` attached |

### `130_currency_unit`: Change the currency name and the way money is displayed

The currency of the game without MODs is `Gold` (`ゴールド`).
It appears on screen in two forms: a long form (`1000ゴールドを支払った。`) and
a short form (`馬車(1000G)` / `簡易寝台(10G)` / `貴族権(1,000,000G)`).
This MOD replaces these two with any notation you like.
Whatever text you enter, such as yen, silver, dollars or credits, is used as it is.

The in-game LLM also speaks with the same notation.
The currency is also written in the instructions the game sends to the LLM
(hiring fees, treatment fees, inn fees and the price of citizenship).
Those pass through the same single point as the screen (`scripts.languages:tr`),
so the replaced notation reaches the LLM as it is.
NPCs state prices in that name, and your input is read as a world with that name too.

The life log, conversation memory and world setting accumulated before you changed the notation
still contain `ゴールド` (Gold).
These are corrected just before being sent (the `Rewrite what is sent to the LLM` setting (`LLM へ送る文章も直す`); default ON),
so even if you start from an old save, the currency the LLM sees is unified into one.

The wording that other bundled MODs produce changes together with it
(`309_` fines, `314_` carriage fares, `315_` inn fees).

#### The `Gold:` at the top of the screen can be changed too

The status row at the top of the screen (`Atk` `Def` `Exp` `Gold:` `Age:` ...) is not in the translation table,
so even when you play in Japanese it appears in English as `Gold:1000`.
The `Gold` here is also the currency name, so if you change the name, it changes together.
If you set it to silver, it becomes `シルバー:1000`. No setting is needed.

If you want to decide the look itself, write a format in the `Top-of-screen amount` setting:

| What you write | On screen |
| --- | --- |
| `Gold:{amount}` | Default. Matches the name, e.g. `シルバー:1000` |
| `所持金:{money}{short}` | `所持金:1,000Slv` |
| `{money} {long}` | `1,000 シルバー` |
| `${money}` | `$1,000` |

There are four variables you can use.
`{amount}` is the number exactly as the game wrote it, and `{money}` is that with a separator every three digits.
`{long}` and `{short}` are the currency notations set above.
You can also use it to keep the name as it was and change only the display.

The amounts themselves do not change, and neither prices nor your money move.
The short form in a sentence can be placed only after the number (a notation such as `$1000` can be used
only in the top-of-screen row).
The other headings at the top of the screen (`Atk` / `Def` / `Exp` / `Age` / `Sta` / `Location`) and
`所持金` (`Money`) on the character creation screen are not touched.

Whether it worked can be seen from examples of replacements appearing in `out\currency_unit.log`
(20 by default).
If both the name and the format are left at the defaults, it does nothing.

> A trace remains in the save.
> Action log lines such as `1000Gを手に入れた。` are written after the notation is replaced,
> so what accumulates after the change is kept in the new notation.
> It mixes with older lines, but nothing grows because of it, and if you remove the MOD, later lines return to the original notation
> (lines already written stay as they are).

#### There are two kinds of settings

The per-world settings incorporate a proposal by MoririnJP (PR #11).
Both are changed from the bundled screen (`tool.py`) that opens from `Settings…` (`設定…`) in the settings column.

| Kind | Scope | Location |
| --- | --- | --- |
| All Worlds settings | All worlds | `settings\mod_settings.json` (same as other MODs) |
| Per World settings | That world only | `state\currency_unit\<world name>.json` |

The per-world settings hold only the items that differ from the All Worlds settings.
If everything is the same, no file remains, and that world follows the All Worlds settings.
During play it identifies the world (`state.world_key`, the name in the save's `world_data`) and layers that world's settings on top,
and when you leave the world it returns to the All Worlds settings.
When you change the All Worlds settings, inject again. The per-world settings are reread the next time the world is seen.
They are not written to the save.

| Setting | Meaning |
|---|---|
| Long form | Default `ゴールド` (Gold). The form used in sentences |
| Short form | Default `G`. The form placed right after a number (the `G` in `馬車(1000G)`) |
| Top-of-screen amount | Default `Gold:{amount}`. The heading changes automatically to match the name. The variables you can use are `{amount}` `{money}` `{long}` `{short}` |
| Rewrite what is sent to the LLM | Default ON. Also corrects `ゴールド` left in old saves just before sending |

#### When reading from other MODs

The notation is held by the shared module (`ui.currency_names` / `ui.rewrite_coins` / `ui.parse_coin`).
The side that builds sentences writes them in the original wording (`G` / `ゴールド`) and passes them through `ui.rewrite_coins`,
and the side that reads an amount from the screen uses `ui.parse_coin`.
That alone supports both the replaced notation and differences between worlds (`314_` carriage fares and `315_` inn fees do this).
There is no need to read `state\currency_unit\` directly.

To read from outside the game (another tool), use `UNIT_LONG` / `UNIT_SHORT` in `state\currency_unit\<world name>.json`.
They are present only when they differ from the All Worlds settings. If missing, use `130_currency_unit` in `settings\mod_settings.json`, and if that is missing too, the game's default (`ゴールド` / `G`).

### `131_sharp_portrait`: Sharper generated images

The game deliberately roughens images drawn with Stable Diffusion before saving them.
A portrait drawn at 512x1024 is shrunk to 165x330, stretched back to twice that, and reduced to 16 colors. The face image is cropped from that.
An enemy is shrunk to 96 to 200 on a side, has noise added, is reduced to 64 colors and is stretched to twice the size.
A background is shrunk by half and returned to twice, has noise added and is reduced to 16 colors (for the path, see GAME.md §2.30).

Background removal makes the subject itself thin for some enemies, and even with the game's model it can be see-through before the roughening.

This MOD hooks the stage of whichever image generation method is selected (sdcpp's cuda, vulkan and cpu, and diffusers_openvino) (GAME.md §2.33).

1. It skips the downscaling and color reduction (when you turn each of portraits, enemies and backgrounds ON in the settings). The fine detail of the drawn image remains.
   For a portrait, the 512x1024 image with the background removed becomes the portrait as it is, and the face is also cropped again from it at 256x256
2. You can choose the background removal model. For enemies, combining two models makes the subject less likely to vanish or turn see-through.
   It works regardless of the roughening settings
3. It first looks for the face with YuNet (OpenCV's deep-learning face detector).
   In the game without MODs, 16% of NPCs have no face found, and a small shrunken full-body image (32x64) is used in place of the face.
   Sometimes clothing or armor is cropped as a face while the game thinks it found one.
   Among the 695 characters on hand, running YuNet first reduced the NPCs with no face found from 45 to 7, and cases of cropping clothing or armor almost disappeared.
   When YuNet misses, it leaves it to the game's detection, and if that misses too, it retries detection on a preprocessed image

It affects only images made from now on. Existing images stay rough.
Enemies reuse the image of the same name, so enemies you have already met do not change until they are redrawn.
If you press `Regenerate Image` (`画像の再生成`) on the settings screen during a battle, you can redraw the first enemy.
You can redraw a background too by pressing the same button in that place.

| Setting | Meaning |
| --- | --- |
| Keep the standing portrait sharp | Default OFF (as the game has it; close to 330x660 pixel art). If ON, the 512x1024 image becomes the portrait as it is. You cannot choose only one of downscaling and color reduction. Skipping only the color reduction of the shrunken image does not bring back the detail, and skipping only the downscaling gives 1024x2048 with 16 colors |
| Keep enemy pictures sharp | Default OFF (as the game has it). If ON, it skips the downscaling and color reduction and also removes the noise. The dark tone remains. It includes guards and NPC battle images. The size of enemies on the battle screen does not change |
| Keep the border on enemy pictures | Default OFF. It works only when "Keep enemy pictures sharp" is ON, and adds the game's white border. It makes the outline of a dark enemy easier to see against a dark background, but the line is thin and broken, and it also encloses things such as the shadow at the feet. It is decided when the image is drawn, so enemies already drawn do not change |
| Keep backgrounds sharp | Default OFF (as the game has it). If ON, it skips the downscaling and color reduction and also removes the noise. The dark tone remains |
| Background removal model | Default game (as the game has it; the general-purpose u2net). isnet-anime cuts out with the model for anime-style pictures that is in the game's folder, and is less likely to cut into the figure. Creature and machine enemies can become thin, so use the setting below for enemies |
| Combine two models for enemy background removal | Default OFF. For enemies only, it combines the results of u2net and isnet-anime and thickens the thin parts. The subject is less likely to vanish or turn see-through, but a black ground may remain inside wings and similar places |
| How much larger human enemies (arena opponents and so on) look in battle | Default 1.0 (as the game has it). Only for enemies whose race is human, it enlarges the parts of the battle screen image by this factor. The height of the feet and the left-right center do not change. The parts are square, so a standing person looks smaller because of being taller than wide. At 1.5, the figures hardly overlapped even with three side by side (the transparent margins of the parts do overlap) |
| Skip the dark tone on human enemies (arena opponents and so on) | Default OFF. Only for enemies whose race is human, it skips the dark tone the game applies to enemy images (it drops the colors to 30%, raises the contrast and darkens slightly). A human in black clothes turns gray down to the skin and looks black and white if the tone is applied. Non-human enemies keep the tone. It works regardless of the roughening settings |
| Find faces with YuNet first | Default ON. It looks for the face with YuNet before the game's detection. If OFF, only the game's detection is used. Detection runs on the image before downscaling, so it works regardless of the portrait setting |
| Retry face detection | Default ON. It runs only in cases where neither YuNet nor the game found a face |

By default only face detection takes effect, and the art style of portraits, enemies and backgrounds stays as the game has it.
The pixel-art look was made by the downscaling and color reduction, and if they are skipped, the images become smooth.
Turn ON the setting for what you want to be smooth.

The two background removal settings run on the CPU and do not use VRAM. The time per image is 0.4 to 0.8 seconds for isnet-anime and 0.5 to 1.2 seconds for the two models.
The cut-out model that was chosen in `343_stable_diffusion` has been moved to this setting. A chosen isnet-anime is carried over the first time this version starts.
After changing a setting, restart the game for it to take effect.

A face that YuNet missed and the retry picked up sometimes crops something that is not a face (hair, dark armor, shoulder boards and the like).
These are cases that were a full-body shrink in the game without MODs, so it is never worse than without the MOD.
For individual characters you are curious about, the coordinates of `箱` (box) in `out\sharp_portrait.log` tell you.

The YuNet model (`models\face_detection_yunet_2023mar.onnx`, 232KB) is bundled with this MOD.
The source is opencv_zoo (https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), and the license is MIT (`models\LICENSE.yunet.txt`, NOTICE).
Face detection uses the `cv2` / `numpy` / `PIL` that the game bundles.
If the game stops bundling them, only the face detection fix stops working, and the result is that of the game without MODs.

It does not conflict with external tools that replace portraits afterward.
Those only overwrite the portrait after the game has finished writing it, and are too late for cropping the face,
so this MOD handles the face.

#### Re-crop the faces of NPCs that already exist (from the settings screen)

The MOD itself affects only images made from now on.
To fix the faces of NPCs that already exist, select this MOD on the loader's settings screen and press `Settings…` (`設定…`).
The MOD's settings (the ten above) are also changed on that screen.

| What you can do | Details |
| --- | --- |
| Count | Counts the NPCs of all worlds on hand by whether the face is cropped, still a full-body shrink, or has no face image |
| Re-detect | For characters with no face found (default) or for everyone, it tries YuNet first, then if that misses the same detection as the game on the image without preprocessing, and if that misses too, picks it up again with preprocessing. If you choose everyone, characters whose clothing or armor had been cropped as the face are fixed too |
| Crop source | The portrait (matching how it looks now), or the original image with the background removed (only the face in high quality even if the portrait is rough) |
| Detect only | Without writing, only see on how many characters a face is visible |
| Restore | Leaves `face_image.orig.png` before writing. You can restore one at a time, or everyone who has a backup. You can view the previous and current faces side by side |

`cv2` is needed in your own Python (the game's bundle is a different Python, so it cannot be borrowed).
If it is missing, a `Install cv2` button (`cv2 を入れる`) appears on the screen. Pressing it installs with `pip install "opencv-python-headless<5"`,
and the screen reopens once installed (it uses the network. Until then, only the settings part can be used).
What it writes is only `worlds\<world>\characters\<name>\face_image.png` and its backup, and it does not touch saves.

The record goes to `out\sharp_portrait.log`, 4 to 5 lines per character (written only when an NPC is generated).

```text
縮小: 512x1024 をそのまま通す
減色: 1024x2048 を控えの 512x1024 に戻す
顔: YuNet が見つけた (146, 33, 402, 289)（箱 (226, 113, 96, 96)、確かさ 0.89）
顔: (94, 21, 259, 186) を (146, 33, 402, 289) に戻して切り直した
```

#### When something goes wrong

| Symptom | What to do |
| --- | --- |
| NPC generation does not progress | Look in `out\live_crashes.log` for a crash of `Thread-N (generate_images)`. If there is one, the shape of the return value of the downscaling stage has changed with a game update. Disable this MOD to confirm |
| The image stays pixelated | Look for a line `減色: ... を控えの 512x1024 に戻す` (color reduction: ... returned to the backup 512x1024) in `out\sharp_portrait.log`. If there is none, the path was not passed. If the line is there but the image is rough, that NPC's image already existed before |
| The portrait is 1024x2048 and 5MB | `減色: ... 控えが無いのでそのまま通す` (color reduction: no backup, so passed as is) appears. It is a case where only the color reduction came without passing through the downscaling wrapper. See whether there is a preceding `縮小:` (downscaling) line in the same thread |
| The face shifts to the upper left (165x165) | The re-crop is not working. The log has no `顔: (...) を (...) に戻して切り直した`. If `はみ出すので切り直さない` (it protrudes, so it is not re-cropped) appears, the box is outside the portrait |
| The face is a small full-body image (32x64) | A case where neither YuNet nor the game nor the retry found one. The log shows `顔: YuNet は見つけられず` (YuNet did not find one), `顔: 見つからず（4 通り試した）` (no face found, 4 ways tried) and `顔の代わりを作る回なのでゲームに任せる` (this is a case making a stand-in for the face, so it is left to the game) |
| The log has `顔: YuNet のモデルが読めない` (the YuNet model cannot be read) or `検出器が作れない` (the detector cannot be made) | YuNet cannot be used, and only the game's detection is searching. Check whether the model is in `models\`. Reinstalling the MOD fixes it |
| Armor or clothing is cropped at the face position | A false detection by the game's detection or the retry after YuNet missed. The coordinates of `箱` in the log's `顔: ゲームは見つけられず、... で拾った` (the game did not find one; picked up by ...) tell you. Narrow the position limits (`FACE_TOP` / `FACE_WIDTH`) |
| `顔: 見つからず（... こちらは見えたがゲームの関数は None ...）` (no face found: we could see it but the game's function returned None) | Our detection saw a box but the game's function refused it. The way the cascade is passed disagrees with the game's way of calling (the `顔: ゲームの呼び方` (the game's way of calling) line) |
| An enemy is see-through or the subject vanishes | Turn "Combine two models for enemy background removal" ON, and redraw with `Regenerate Image` during a battle. A `背景抜き: 2つのモデル` (background removal: two models) line appears in `out\sharp_portrait.log` |
| An arena opponent looks small | Set "How much larger human enemies (arena opponents and so on) look in battle" to about 1.5. It takes effect from the next time the enemy panel is rebuilt |
| An arena opponent looks black and white | Turn "Skip the dark tone on human enemies (arena opponents and so on)" ON, and redraw with `Regenerate Image` during a battle. A `敵: 人間の敵なので色調を当てない` (enemy: a human enemy, so no tone is applied) line appears in `out\sharp_portrait.log` |
| A black ground remains around an enemy | This happens when two models are combined. What remains is the drawn background, which is not removed so as not to cut into the subject. Redraw the enemy you are bothered by |
| `背景抜き: … が無いのでゲームの切り抜きで抜く` (background removal: no ..., so removing with the game's cut-out) or `抜けなかったので` (because it could not be removed) | The model cannot be used and that time it has gone back to the game's way of removal. Check whether the file is in `runtime\models\u2net\` in the game's folder |
| Enemy images stay rough | They may be enemies already drawn. Redraw with `Regenerate Image` during a battle. If there is no `敵: 縮小` (enemy: downscaling) line in `out\sharp_portrait.log`, nothing new has been drawn |
| Enemy images stay large, such as 2048x2048 | The log shows `敵: 2倍の絵を戻せず` (enemy: could not return the doubled picture) or `戻り値に戦闘画面の絵が無い` (the return value has no battle screen picture). The displayed size does not change, so it does not trouble play |
| The background stays rough | It may be a background that already exists. Press `Regenerate Image` in that place. If there is no `背景: 縮小` (background: downscaling) line in the log, it could not hook the stage that fits the method |
| Only the next NPC's portrait is rough | A flag remains from the previous generation. If `縮小: ... ゲームに任せる` (downscaling: ... left to the game) appears at the start of a generation rather than right after the color reduction, that is it |
| `safe hook failed on image_generation...` in `modloader.log` | Our stage broke, and that time the result is that of the game without MODs. Generation does not stop. `safe hook on image_generation...: the original raised` is a line showing that a failure on the game's side was passed through as it is, and is not a defect of this MOD |

### `132_npc_variety`: NPC variety

NPCs made by the LLM are written with no hair, eyes or skin, and the stereotype of each occupation (an innkeeper has wrinkles and a gray robe, a blacksmith is muscular with an apron, a clerk has glasses and ink stains) repeats across towns,
and the same content goes into the image prompt too, so even the portraits get the same face.
The cause is that the prompt has nothing to tell people apart.
`没個性を避けよ` (avoid being generic) (the default rule of `111_`) does not work.
Even if you add element names such as `髪色を必ず書け` (always write the hair color), the values come out the same (the innkeeper's eyes were "sharp gray" all 10 times. VERIFICATION_LOG.md §2.82).

This MOD draws values from a table for each person and passes them.

- 9 axes of looks (hair color, hair length, hairstyle, eyes, skin, build, apparent age, distinctive feature, clothing),
  6 axes of personality (talkativeness, distance from people, what they value, weakness, habit, mood tendency),
  and 9 axes of background (origin, a past incident, why they are here, a secret, family, former occupation, current worry, debts of gratitude and grudges, reputation in town)
- The order of the axes is shuffled, and 3 each are passed for personality and background (if all are passed, the opening comes to lean toward the words in the table)
- The distinctive feature (a scar across the face, an eyepatch, a tattoo, a missing arm) is given to only 25% of people. Details such as a chipped front tooth or short fingers cannot be drawn differently by the LLM or the image generation, so they are not in the table
- It is passed as sentences joined with full stops, with a note that says not to write headings or `=` (if passed in key=value form, `髪=…` (hair=...) appears in the text as it is)
- Town generation names and passes the 5 owners of the required facilities, the owners of other facilities (blacksmith, specialty shop, underworld office, free facility and so on) and 3 adventurers by number.
  For the owners of other facilities, that is 2 in a village, 3 in a town and 4 in a city (version 7).
  Any surplus is discarded.
  The "residents" the AI writes (people who are neither facility owners nor adventurers) are not named, because the game never adds them to the world (version 8)

```text
【この人物について決まっていること】
赤茶の髪を短く刈っている。鳶色の瞳。そばかすだらけ。小柄で丸い。左耳が欠けている。苔色の服。無口。金より義理。掘り出す仕事で成り立つ町の生まれ。火事で店を失った。
これらを description・personality・look_description の文章に溶かして書くこと。見出しや「=」の形は書かない。
```

The effect was measured with a local LLM (Gemma4 26B) (`tools\npc_variety_probe.py`. VERIFICATION_LOG.md §2.82, VERIFICATION.md §3.47).
The specifications appear in the text 94 to 99% of the time, the rate of mentioning hair color, eyes, skin and build rose from 18% / 3% / 3% / 9% to 97% / 96% / 96% / 97%, words of the occupation's stereotype fell from 59% to 15%, and "sharp gaze" from 17% to 3%.
In this MOD's form too, words of the occupation's stereotype are 10% and "sharp gaze" 5%, the cases where the format came out as it is are 0, and the elderly and children have the same spread as without the MOD (25 of 108 people had a distinctive feature).

#### Another side

Some characters get another side on top of their traits (version 8).
The description only hints at it, and the truth they hide is written into the personality, so it comes out in conversation and in what they do.

| Another side | Who gets it |
| --- | --- |
| Fanaticism (pushes on others what they believe without question) or danger (behavior that makes them unsafe to be around) | 60% of underworld office owners. Among other residents, 20% in total, and 20% of adventurers |
| A cold use of their position (taking all they can get, inventing crimes for people they dislike and so on) | One in four people in power and criminals (explained below) |
| Something to hide (hunted, living under a dead companion's name and so on) | One in three adventurers |
| A lie and the truth (the past they tell people is false) | 20% of those without fanaticism, danger or something to hide |
| Fighting habit | 70% of adventurers |
| Attitude to the strong | One in four of those without fanaticism, danger, something to hide or a cold use of their position (never guild heads or those with the mood of the town) |
| Mood of the town (an unspoken rule everyone in that town knows) | One kind per town. Three people have it, each taking it differently |
| Ties (a debt, a grudge, a secret love and so on) | Up to two pairs per town. Each has the other's name in their personality |
| Habit of speech | One in three characters you talk to for the first time. Added to their manner of speaking |

Characters with another side or a lie do not get traits that cancel it out, such as "too trusting" or "cannot refuse a request".
The same phrase never appears twice in one town.

#### Ways of treating people

Characters who got none of another side, a cold use of their position or an attitude to the strong get a phrase in their personality about how they treat people and their job (version 8).
Caring, indifferent, strict, cheerful, timid, greedy and others are mixed, so people in the same job differ from town to town.

| Role | Kinds | Examples |
| --- | --- | --- |
| Inn owners | 32 | Asks about every preference and writes it down, does not look up once the key and the money have changed hands |
| Shop owners | 32 | Recommends the cheaper one if it will do, is bad at selling and reveals the flaws |
| Officials | 32 | Fills in the paperwork for others, decides nothing and puts it off, has a weakness for gifts |
| Medical workers | 32 | Starts treating before any talk of price, loses interest once a wound heals |
| Guild heads | 32 | Stays up until a late adventurer returns, does not care who never comes back |
| The underworld | 32 | Takes in and feeds people who have nothing, talks about petty misdeeds as great jobs |
| Adventurers | 20 | Lets the inexperienced take the credit, works exactly as much as they are paid for |
| Everyone else | 24 | Asks first whether you are hungry, forgets you once the business is done |

In a town the role comes from the type of facility, and for characters generated one at a time from the words in their name and overview.
Owners of facilities other than the required ones, such as blacksmiths and specialty shops, draw from "Everyone else".
Characters whose name or overview already states a personality or a young age do not get one.

One in four officials and criminals get a cold use of their position instead.
This covers the head of a town's administrative office, and characters whose name or overview contains a word such as official, guard, tax collector, moneylender or bandit.
Those who get one are not given warm traits such as "loyalty over money" or "always repays a kindness" either.

Randomly created protagonists do not get another side.

If the model leaves something out, the MOD adds it after the answer arrives.

#### An untroubled past

Seven in ten characters with no other side, no lie and no cold use of their position have an untroubled past (version 8).
The owner of the underworld office, underworld characters such as bandits, and extreme villains are left out.

| | Characters with an untroubled past | Everyone else |
| --- | --- | --- |
| Dark phrases: past, worries, secrets, grudges and so on | Never drawn | Drawn |
| Gentle phrases (went on one long journey and was satisfied, cannot settle on a new dish to make, secretly practices making sweets, and so on) | Drawn | Never drawn |
| Phrases that are neither (born in this land, once a cook, and so on) | Drawn | Drawn |
| Ties to another resident | None | Possible |

About four in ten facility owners in a town and one in four adventurers have an untroubled past.
So do seven in ten randomly created protagonists.
Characters whose name or overview states an unhappy or shady past (revenge, an orphan, on the run and so on) do not get one.
In a world whose overview is dark, such as one where assassins move in the shadows, that darkness still shows in the descriptions of characters with an untroubled past.

#### Extreme characters

Now and then a character appears who anyone can see is extreme (version 8).
One in three towns has one, and never more than one.
Among characters generated one at a time elsewhere, it is 3%.

| Side | How often | Examples (64 kinds in total) |
| --- | --- | --- |
| Villains (19 kinds) | 40% | Rampager, duel maniac, crooked merchant, corrupt official, mad researcher, self-styled savior, grudge keeper |
| Eccentrics (30 kinds) | 35% | Braggart, self-proclaimed genius, miser, prisoner of superstition, gossip in chief, dedicated idler, celebrates everything |
| Good to a fault (15 kinds) | 25% | Bottomless good heart, shield of the party, incorruptible official, too honest to sell, healer of all |

Adventurers, shop owners, and the heads of administrative offices, medical facilities and guilds tend to get a kind that suits their role.
The manner of speaking is decided along with it, so they talk like that character in conversation too.
Other personality traits, another side and habits of speech are not added on top, so that they stay extreme (ties can still be added).
Only the personality and the manner of speaking change. Shop prices and the quests you can take stay the same.
The owner of an underworld office, and characters whose name or overview already states a personality or a young age, never become one.

#### Fitting the world

Once per world, the MOD gives the world overview to the AI and has it make the following two things (version 8. They are kept in `state\npc_variety` and reused from then on).

- The kinds of residents and their shares. In a world where beastfolk or clockwork dolls live, the residents of a town are assigned those kinds in that proportion
- The phrases for backgrounds and for another side. Jobs, things, places and organizations are replaced with those of the world

This takes about 19 requests in total.
The kinds of residents are asked for once before the first town is made, so generating that town takes a little longer (if there is no answer in 45 seconds, the town is made without assigning kinds).
The phrases are made one group at a time in the background, and the bundled ones are used until they are ready.
With a local LLM, other generation may have to wait while the phrases are being made.
If you rewrite the world overview, they are made again.
If the overview has a dividing line such as "everything below is a secret, do not reveal it", nothing below that line is used as material for the phrases.

There is no content restriction, so in worlds with sexual themes the phrases follow those themes.
However, residents of a kind the overview defines as adults are always written as adults, and characters in worlds with sexual themes do not get traits that make them look like children or teenagers (this cannot be changed in the settings).

#### Rewriting townspeople one by one

All the residents of a town, facility owners included, are written in a single request.
There is little room for each of them, so their profiles and personalities tend to come out stiff, as a list of the phrases they were given.
This feature hands the characters to the AI one at a time and has it rewrite the profile and personality as natural text (version 8).

| Setting | When it rewrites |
| --- | --- |
| Never | Does not rewrite |
| Bulk generation only (default) | During the world's bulk generation ("World" → "Bulk generation" on the title screen), right before the details of that character are made |
| Always | In addition to bulk generation, when you talk to that character for the first time while playing |

- Only the profile and personality are rewritten. Names and looks do not change, so portraits still match
- The other side, the truth a character hides, ties between residents and the way extreme characters talk are kept
- It adds one request to the AI per character. With a local LLM this takes about 2 seconds each. With "Always", the first conversation takes that much longer to start
- A character that could not be rewritten keeps the original text
- Characters born one at a time already get a text of their own from the start, so they are not rewritten
- Residents of towns made before this version, and characters you have already talked to, do not change
- Residents of towns made while this is set to "Never" are not rewritten even if you change the setting later

The phrases used for rewriting are kept in `state\npc_variety\<world name>.people.json`, and each character's entry is removed once it has been used.

#### Matching age to the character

The game makes every NPC it generates 20 years old.
With this MOD, the AI that writes the profile and appearance also writes the age, so a character has a fitting age from birth (version 9).

How old someone looks (mid-teens, their forties and so on) is drawn to suit their role.
Heads of guilds and administrative offices are mostly middle-aged or older, and adventurers are mostly young. A young guild head or an elderly adventurer still turns up now and then.

For characters whose age the AI did not write, and characters born before this version, the age comes from the appearance data (`young woman`, `old man` and so on).

| Appearance | Age |
| --- | --- |
| Child | 10 to 14 |
| Teenager | 15 to 19 |
| Young | 21 to 34 |
| Middle-aged | 36 to 58 |
| Old | 60 to 76 |
| Only known to be an adult | 25 to 45 |

- If the appearance text names a decade, such as "their forties", the age falls in that decade
- Characters already in the world get their age the next time you load the save. Those you have not talked to yet get it after your first conversation
- Once set, an age does not change
- Characters whose age is anything other than 20, and those whose age cannot be told from their appearance (dolls, full armor and so on), are left alone
- The age is not passed to the conversation AI, and characters do not grow older
- The game lowers maximum HP and attack power from age 50, but this MOD keeps that from applying to NPCs, so old companions do not become weak. The main character still follows the game

#### What it applies to

It applies to single generation (`master_ai_npc_generater`) and town generation (`create_settlement_detail`).
Guards and colosseum enemies are not touched even though they have the same `【生成するNPC】` (NPC to generate) form (they are told apart by the one that lacks `- 名前:` (name) and `- 概要:` (overview) and has the words `衛兵NPC` (guard NPC) and `闘技場で戦う` (fights in the colosseum)).
The recruiting of `320_` uses its own prompt, so it is out of scope.
It affects only newly born NPCs (age alone is also set for characters already in the world).

Even for single generation, if the name or the overview refers to a being that is not a person (a doll, golem, machine, monster, beast, dragon, slime, spirit, demon, ghost, skeleton, undead and so on), no seed is attached (version 2).
The seeds in the table are human hair, skin and backgrounds, so attaching them would turn a doll into a person.
The game's category has only 10 human kinds, so the portrait is also drawn in human form, and enemies that cannot be told apart from companions appear.
It is judged by words, so people such as a `人形師` (puppeteer) or a `竜騎士` (dragon knight) may get none (that character is the same as in the game without MODs).
Cases where none was attached leave `[SKIP]` in `out\npc_variety.log`.

The protagonist created randomly on the character creation screen also gets seeds from the same table (version 3).
Looks, personality and background are accompanied by a note to blend them into the backstory and the appearance text.
The apparent age, and "why they are here", "current worry" and "reputation in town" meant for people living in a place are not attached (age is decided by talent points, and the protagonist does not live in any place yet).
It is `143_fix_random_character` that passes the world setting, and this MOD only adds the seeds.
In version 3, things of the setting (creatures, terrain, weather, kinds of buildings and facilities, job titles, social ranks and systems, technology) were removed from the phrases in the bundled table.
The phrases keep only relationships between people, events and differences in rank, and what to write them with is left to the generating AI to choose from the world (`領主に一族を潰された` (the lord destroyed their family) becomes "the one who governs the land destroyed their family", and `元は写字生` (formerly a scribe) becomes "formerly a job copying records").
If you pass a phrase that contains a thing of the setting (such as `牧場で羊を追って育った` (grew up herding sheep on a ranch)) in a near-future world, even when the note stops it, once in three the sheep remain, with a reconciliation such as "a ranch that sank from sea-level rise".
The rewritten table was tried in SF, post-apocalyptic and near-future worlds, and nothing that does not exist in the world came out.
Adventurers, guilds and mercenaries are kept because they are assumed to exist in every world.
Both the protagonist and NPCs get this note: `句のうち、この世界の概要と雰囲気から自然に連想できない生き物・職業・場所・道具は、連想できるものに置き換えて書く。こじつけて残さない。置き換えられない句は使わない。句の言い回しはそのまま写さず、この世界で使われる具体的な呼び名・物・場所に直して書く` (replace any creature, occupation, place or tool in a phrase that cannot be naturally associated with this world's overview and atmosphere with one that can; do not force it to stay; do not use a phrase that cannot be replaced; do not copy the phrasing of a phrase as it is, but rewrite it into the concrete names, things and places used in this world).
Without the last sentence, even in a fantasy world `雇われの戦い手` (hired fighter) and `信仰の組織` (an organization of faith) appear in the text as they are. After it is added, they are written with that world's names, such as "a mercenary company" and "a temple's touring priest".
For the protagonist, `スキルと特質も、置き換えた後の内容に合わせる` (match the skills and traits to the content after replacement) is also added.

#### Changing the tables

The table is `runtime\mods\132_npc_variety\seeds.default.json`.
To replace it, copy it to `seeds.json` in the same folder and edit that (it takes priority and is not lost when the MOD is updated. If you edited the default file, an update through the GUI renames it to `seeds.json` and keeps it. It takes effect from the next generation).
The format is `{"look": {"axis": ["phrase", ...]}, "personality": {...}, "description": {...}}`. Axis names are free.

- `{"chance": 25, "rows": ["phrase", ...]}`: that axis is attached to only 25% of people (the bundled "distinctive feature")
- `{"rows": [...], "drops": {"phrase": ["axis name"]}}`: if that phrase is drawn, the axes after it are omitted. It can cross sections
  (the bundled table omits "hairstyle" for `髪は短く刈っている` (hair cropped short), and "family", "former occupation" and "current worry" of the background for `まだ子どもと言ってよい年頃` (an age you could still call a child))
- `{"rows": [...], "not_for": {"owner": ["phrase"]}}`: that role is not given that phrase.
  The roles are `owner` (owner of a facility) / `adventurer` / `single` (single generation) / `player` (a randomly created protagonist). `true` in place of a list of phrases leaves the whole axis off
  (the bundled table does not show children's ages for facility owners, and does not attach the age axis to single generation, because it would conflict with an overview such as "middle-aged man").
  If you have copied a table from version 2 or earlier into `seeds.json` and are editing it, it has no `player` line, so the protagonist also gets age and reputation in town
- `{"rows": [...], "weights": {"guild": {"phrase": 8}}}`: how likely each phrase is for that role. A phrase you leave out counts as 1, and 0 means it is never drawn (the bundled axis for how old someone looks).
  The roles are those of `not_for`, or a type of town facility (`inn` / `guild` / `administrative_office` / `medical_facility` / `general_store` / `underworld`). The facility type is looked up first.
  A table that has no `weights` anywhere uses those of the bundled table for axes of the same name
- `{"rows": [...], "dark": ["phrase"], "calm": ["phrase"]}`: `dark` lists the phrases in `rows` that characters with an untroubled past never draw, and `calm` the phrases only they draw (do not put these in `rows`).
  A table that has neither `dark` nor `calm` anywhere uses those of the bundled table for axes of the same name

Phrases appear in the world as they are, so make them sentences that can stand as reading material.
If you make a table to use in every world, do not write things of the setting (the way the bundled table is written). If you play only in a medieval world, writing it as `元は羊飼い` (formerly a shepherd) makes the background more concrete.
Gender is not decided at the point of drawing seeds, so do not put in words that decide gender, such as wife, husband and daughter (the bundled table uses `連れ合い` (spouse) and `遠くに嫁いだ妹` (a younger sister married far away)).
The seeds attached are recorded in `out\npc_variety.log` and can be compared with the save's look_description.

With the English display, it adds English headings and notes to the English prompt, together with seeds from the English table `seeds.default.en.json`.
To replace the English table, copy it to `seeds.en.json` in the same folder and edit that (with the English display this takes top priority. If there is no English table, the Japanese table is used).
The English table is written with the same axes and the same rules as the Japanese table, and axes whose names contain `hair` are placed next to each other.

The table for another side is `twists.default.json` (`twists.default.en.json` for English).
Copy it in the same way to `twists.json` (`twists.en.json` for English) and edit the copy.
The chances can also be changed in `rates` in this table.
The format is explained in `_note` at the top of the table.
Extreme characters are in `wild`, each with a name, a side, roles, a personality and a manner of speaking.
The ratio of the three sides and the chances are `wild_sides`, `wild_town` and `wild_single` in `rates`.
The ways of treating people are in `work`, separated by role.
Extreme characters, the ways of treating people and phrases you write yourself are not rewritten to fit the world and are used exactly as written.

#### Settings

| Setting | Meaning |
| --- | --- |
| Chance of seeding a character (%) | Default 100. Drawn per person. With 0, same as the game without MODs |
| Number of look axes | Default 9 (all). The distinctive feature is 25% on the table side |
| Number of personality axes | Default 3. 6 is all |
| Number of background seeds | Default 3. 9 is all |
| Owners of other facilities seeded per town | Default 4. Up to 2 in a village, 3 in a town and 4 in a city, never more than this number. 0 attaches none |
| Adventurers seeded per town | Default 3 (the number the game without MODs makes) |
| How many characters have another side (%) | Default 100 (the proportions in the table above). 200 doubles it, 0 turns it off |
| Chance of a way of treating people (%) | Default 100. For characters without another side and the like. 0 adds none. It works on its own even when "How many characters have another side" is 0 |
| Chance of a cold nature for officials and criminals (%) | Default 25. 0 turns it off. It works on its own even when "How many characters have another side" is 0 |
| How often extreme characters appear (%) | Default 100 (one in three towns, and 3% of characters born elsewhere). 300 triples it, 0 turns it off. It works separately from "How many characters have another side" |
| Chance of an untroubled past (%) | Default 70. For characters without another side and the like, and for randomly created protagonists. 0 makes no distinction (most backgrounds turn out dark) |
| Ties between residents per town | Default 2. At most one pair per four facility owners and adventurers. 0 makes none |
| Chance of a habit in the way they talk (%) | Default 33. 0 adds none. Characters whose first person or manner of speaking is already fixed are left alone |
| Fit the table to the world | Default ON. When OFF, no requests are made and the bundled phrases are used as they are |
| Rewrite townspeople one by one | Default "Bulk generation only". "Always" also rewrites right before your first conversation while playing. "Never" does not rewrite |
| Match age to the character | Default ON. Turning it off does not return ages already set to 20 |
| Log the seeds | Default ON. `[SEED]`, `[TWIST]`, `[TIE]` and `[TALK]` in `out\npc_variety.log` |

#### When something goes wrong

| Symptom | What to do |
| --- | --- |
| Nothing changes | Does `[SEED]` appear in `out\npc_variety.log`? If not, check in the `[TABLE]` line whether the table can be read, and in `armed on` in `modloader.log` whether the hook is applied |
| A format such as `髪=` (hair=) appears in the text as it is | Check that no `=` or heading words are in the table's phrases. It does not happen with the bundled table |
| Only old people or children come out | Lower the `weights` of the "apparent age" axis in `seeds.json` |
| A child official appears | It does not with the bundled table (`not_for`). A teenage shopkeeper does. If you do not want it for adventurers either, add that role to `not_for` |
| Too many or too few people with scars or eyepatches | Change the `chance` of "distinctive feature" (default 25) |
| A doll or monster comes out in human form | If `[SKIP]` did not appear, the name and the overview had no word for a non-person. In version 1, seeds were attached to non-human beings too |
| Officials and criminals are too cold or too kind | Change "Chance of a cold nature for officials and criminals" |
| Too many or too few characters with a dark past | Change "Chance of an untroubled past". To reduce adventurers with something to hide as well, lower "How many characters have another side" |
| Too many or too few extreme characters | Change "How often extreme characters appear". To reduce only the villains, edit `wild_sides` in `twists.en.json` |
| Too many or too few dangerous characters | Change "How many characters have another side". To change each kind, edit `rates` in `twists.en.json` |
| Phrases or kinds that do not fit the world appear | Check in the `[WORLD]` lines of `out\npc_variety.log` whether they were rewritten. To make them again, close the game and delete that world's file in `state\npc_variety` |
| Characters already in the world do not change | It only affects newly born characters. In a world whose residents are already made, only characters added from now on change |
| The profile or personality of a town resident is stiff, just a list of phrases | Set "Rewrite townspeople one by one" to "Always", or use the world's bulk generation. Rewritten characters appear as `[PERSON]` in `out\npc_variety.log` |
| Words appear in the text as they are and are hard to read | Rewrite the table's phrases into a form closer to sentences. The model uses the prompt's words as they are |

#### LLM usage

- Setting "Fit the table to the world": about 19 requests, once per world (roughly 50,000 tokens in total)
- Setting "Rewrite townspeople one by one": with "Bulk generation only" and "Always", 1 or 2 requests per resident (roughly 1,500 tokens each)

### `144_fix_hardcoded_worldview`: Hardcoded worldview removal

Many of the prompts the game sends to the generating AI start with a sentence that fixes the genre in every world, such as `あなたはダークファンタジーTRPGのゲームマスターである` (you are the game master of a dark fantasy TRPG) or `あなたはダークファンタジーRPGのキャラクター生成AIだ` (you are the character generation AI of a dark fantasy RPG).
The prompts for narration, quest progression, vacation, training and so on contain no information about the world, so the generating AI writes relying on this one sentence alone.
Images also get `medieval, dark fantasy, ... shabby` in front for people and `fantasy setting, medieval` for backgrounds, and `modern, urban` is put in the negative for backgrounds.
Even in a world with no swords or magic, the narration and images lean toward medieval dark fantasy.

This MOD removes the following.

| What it removes | Where | What it does |
| --- | --- | --- |
| The genre in the role sentence | About 30 kinds: narration, quests, NPC generation, vacation, training, backgrounds and so on | Turns `あなたは（いわゆる大人向けの無骨で無慈悲な）ダークファンタジーTRPG / RPG の〜` (you are ... a (so-called rugged, merciless, adult) dark fantasy TRPG / RPG ...) and `あなたは中世ファンタジーRPGの〜` (you are ... a medieval fantasy RPG ...) into `あなたはTRPG / RPG の〜` (you are ... a TRPG / RPG ...) |
| Prompts with no world information | About 20 of the above | Adds the name and overview of the world being played and `描写・人物・品物はこの世界に合わせる` (match descriptions, people and items to this world) |
| The tone of conversation | Conversation (the sentence the bundled rules of `111_` add) | Turns `この世界は救いのないダークファンタジーであり、優等生的・現代的な言い回しや…` (this world is a dark fantasy with no salvation, and model-student or modern phrasing ...) into `優等生的な言い回しや…` (model-student phrasing ...) |
| The reason for permission | Conversation, free action, world review | Turns `ダークファンタジーであるため、窃盗、暴力…は許可する` (because it is dark fantasy, theft, violence ... are permitted) into `ゲームであるため、` (because it is a game,). The permission itself stays |
| The adventurers in `【共通世界観】` (common world setting) | Prompts that make the world, story and towns | Removes `夢のある仕事ではない…元奴隷…` (not a job with dreams ... former slaves ...), leaving only that guilds and adventurers exist and `呼び名や描写は世界に合わせてよい。ただし施設の種類は決められた値を使う` (names and descriptions may be matched to the world; however, facility kinds use the set values). The description of areas is part of the game's mechanism, so it stays |
| The image prefix | People, backgrounds, enemies | Removes `medieval` `dark fantasy` `shabby` `fantasy setting` from the prefix and `modern` `urban` from the negative. Also removes them from the prompt's list of "[medieval, …] are added automatically" |

For prompts with no world information (generating a world with the overview left empty, narration or character creation when the world cannot be read, and so on), it does not do the genre-related rewrites (the role sentence, the conversation tone, the premise of magic, `【共通世界観】`, the "added automatically" list), and sends the game's default (dark fantasy) as it is.
This is because removing only the genre would leave a prompt in which the generating AI knows nothing about the world setting.
Conversation has no world overview, but it has the description of that place (`【土地情報】` (land information)), so it is treated as having world information and fixed.
The reason for permission and the image prefix are fixed whether or not there is a world.

Words for an image's art style, such as `watercolor`, remain.
It does not add the world to the five prompts on the character creation screen (random creation, portrait elements, skill, trait and content review) (`143_fix_random_character` passes the world being created).
The sentence in the trait prompt, `この世界の誰もが魔法、精霊、神、悪魔、自然の力を借りた大いなる術を唱えられるわけでは無し、…` (not everyone in this world can cast great arts that borrow the power of magic, spirits, gods, demons or nature, ...), becomes `誰もが戦いのための明確な力をもつとは限らない。` (not everyone has a clear power for fighting.) together with the role sentence.
`【共通世界観】` takes effect from newly made worlds and towns, and existing worlds and towns do not change.
Images change from the ones redrawn. The character folder's `prompts.json` is also fixed in the same way after drawing.

With the English display, it removes the same hardcoding in the English prompts (the role sentence such as `dark fantasy RPG`, the reason for permission, the premise of magic and the adventurer section), and writes the added world information in English too.

| Setting | Meaning |
| --- | --- |
| Remove the genre from role lines | Default ON. The sentence about the conversation tone is removed with it |
| Add the world overview where a request has none | Default ON. A longer prompt makes a local LLM a little slower. The overview is added in full |
| Give 'because this is a game' as the reason for permissions | Default ON |
| Trim the adventurer lore of the common worldview | Default ON |
| Remove hardcoded words from image prompts | Default ON |
| Log what was done | Default ON. `out\hardcoded_worldview.log` |

| Symptom | What to do |
| --- | --- |
| The narration still leans dark fantasy | Does `[TEXT] … role+world` appear in `out\hardcoded_worldview.log`? If not, that prompt's role sentence is worded differently |
| Images still get medieval | Look at `[IMAGE]` in the same log and `prompts.json` in the folder where it was drawn |
| Nothing appears | Is the hook applied in `hardcoded worldview: armed on` of `out\modloader.log`? |

#### LLM usage

- Setting "Add the world overview where a request has none": narration, quest progress and so on each send the world overview as well (roughly 1,200 tokens for a 1,000-character Japanese overview)

### `143_fix_random_character`: World-aware random characters

As the game has it, the random creation on the character creation screen does not look at the world's setting.
What reaches the generating AI is only a fixed sentence, `大人向けの無骨で無慈悲なダークファンタジーRPG` (a rugged, merciless dark fantasy RPG for adults), and the talent points,
so the prompt is the same in every world.
Even in a world with no swords or magic, a scarred mercenary who wanders battlefields tends to come out.
The following prompt that makes the English elements for the portrait does not receive the world either, so the portrait's attire is decided regardless of the world.
For talent points, the accumulated points are passed as they are, and drawn by the prompt's guidelines (30 for a decent adventurer, 150 for a legend), it lands on about the same score and age every time.

This MOD does the following two things.

**Pass the world setting**.
To the random creation prompt and the portrait element prompt, it adds the name, overview and situation of the world being made now, and the following instructions.

- Give the world's data priority over the genre in the role description at the beginning (such as dark fantasy)
- Make names, origins, occupations, attire and belongings things that could exist in that world
- Make skill names, elements and effects from that world's technology, tools and culture. Do not lean the elements toward fire, water, poison and dark
- Make traits from life, occupations and experiences in that world
- Do not use anything that contradicts the world overview (technology or magic the overview denies, creatures, tools and occupations that do not fit the world's atmosphere). What the overview does not mention may be supplemented naturally from the atmosphere of the overview (so that, in a world with a short overview that merely does not mention swords or magic, those are not avoided too)

When the world's data cannot be read (such as a world whose name differs from the folder name under `worlds\`), the world is not added.
`144_fix_hardcoded_worldview` does not remove the genre from prompts that have no world either, so random creation in that case is made with the game's default (dark fantasy) as it is.
- Choose the origin from the various statuses and occupations of the people living in that world, and do not fix it on mercenary or soldier
- Also put words that show the attire, technology level and race of that world into the portrait's English elements

**Vary how they are built**.
Each time you press the random creation button, it draws the following guidelines and adds them to the prompt.

- Talent points to use: drawn from the lower limit to the upper limit (default 10 to 150). If the accumulated points are fewer than the upper limit, up to the accumulated points
- Age: drawn from 20 to 50 years old, favoring the young (the average is about 30, and 40 or older is in the low teens of percent). By the game's rules, the younger you make a character, the more talent points are needed, so in a run that draws a young age, the talent points to use are raised to the point where that age can be reached (for age 20, roughly 132 points or more). If the accumulated points are insufficient, it redraws from an age that can be reached
- Ability scores: two of the six are made high and one the lowest

The screen is what actually counts the talent points, and the generating AI distributes according to the guideline. It does not always come out at exactly the guideline's score.

When you generate from the skill or trait slots on the creation screen (the skill and trait generation prompts), the same world, and "make skill names, elements and effects from the world's technology, tools and culture (do not lean elements toward fire, water, poison and dark)" and "make traits from life, occupations and experiences in the world", are added.

Removing `ダークファンタジーRPG` at the beginning of the prompt and `medieval` and the like in the image prefix is done by `144_fix_hardcoded_worldview`.

If `132_npc_variety` is also installed, a randomly created protagonist also gets seeds for hair, eyes, skin, build, clothing and background (this stops the same mold from continuing in the same world).

When you redraw the protagonist's portrait from the character sheet (`335_player_portrait_regenerate`), the world being played is also attached to the portrait element prompt.

With the English display, the same world, instructions and guidelines are added in English to the English prompt.

| Setting | Meaning |
| --- | --- |
| Pass the world to the dice, portrait-tag, skill and trait requests | Default on. The overview and situation are passed in full |
| Also pass the world situation | Default on. The "what is happening in the world now" from when the world was made. If OFF, only the name and the overview |
| Roll talent spending, age and abilities | Default on. If OFF, the score and age are left to the generating AI |
| Minimum talent spent by the dice | Default 10 |
| Maximum talent spent by the dice | Default 150. If fewer points are accumulated, up to that |
| Log what was done | Default on. `out\random_character.log` |

| Symptom | What to do |
| --- | --- |
| It does not fit the world | Does `[WORLD] … character` appear in `out\random_character.log` at the time you pressed the random creation button? If `[SKIP]`, the world's data cannot be read (such as a world whose name differs from the folder name under `worlds\`) |
| The score or age is off from the guideline | Compare `[BUILD]` (the guideline drawn) and `[COST]` (the remainder and age the screen counted) in the same log |
| Nothing appears | Is the hook applied in `random character: armed on` of `out\modloader.log`? |

### `145_fix_world_overview`: Keep your world overview

Fixes the overview you wrote when generating a world not becoming the world's setting as it is.

In the game without MODs, the overview you enter is passed only to the instruction text of the first request,
and what is saved is the text the LLM rewrote after reading it.
All later generation (the story, rumors, the 5 story quests, the facilities and NPCs of the 9 areas, and quests)
reads that rewrite, so the settings you wrote drop out and things you did not write get mixed in.
The quests and narration that appear while you play receive the same text, so the drift remains to the end.
For the path, see GAME.md §2.27.

This MOD returns the overview to the exact text you entered right after the first response comes back.
That is before the story is generated, so the story, the rumors and the story quests are all made from the world as you wrote it.

It returns only the one item, the overview; the geography description and the structure of the 3 layers and 9 areas
use what the LLM wrote (that part is built from the game's rule "early 3, middle 3, late 3", and
there is no substitute for the text you wrote).
If you generated with the overview left empty, it does nothing (there is nothing to return to).
It affects only worlds generated anew, and worlds already finished do not change.
It works the same way for worlds generated with the English display.

The world overview passed by `143_fix_random_character` (randomly created characters) and `144_fix_hardcoded_worldview` (adding the world overview to prompts) also becomes the text you wrote, if this MOD is installed.

The record is `out\world_overview.log`.
`world_data.json` is written out right after the replacement, so the result of reading it back and checking follows.

```
[...] overview replaced: generated 240 chars -> yours 168 chars
[...]     yours:     穏やかな海に浮かぶ小さな島々で、言葉を話す動物たちが…
[...]     generated: 霧に包まれた諸島で、人々は…
[...] OK the saved world_data['overview'] is what you wrote (168 chars)
```

The check runs only once right after generation, and not at saves during play.
For a world generated with the overview left empty, `nothing was replaced for this world` appears.

| Setting | Meaning |
|---|---|
| Keep the generated overview after your own text | Default OFF. If ON, the game's own text follows after the text you entered. Use this if you want a short overview to be fleshed out |

| Symptom | What to do |
|---|---|
| The overview is not as entered | Look at `out\world_overview.log`. If there is no `overview replaced:`, that world was generated with the overview left empty |
| `WARN the saved world_data['overview'] is not what was put in` | After the replacement, the game put in a different text. Please report with this line attached |
| Generation and quests became heavy | A long overview goes into every instruction text from then on (the game's rewrite is about 200 characters). Write a shorter overview, or reduce the load on the LLM side in other ways |
| You want to fix the overview of an existing world | This MOD works only at generation. For a finished world, edit `world_data.json` |

### `146_fix_save_only_entities`: Save-only entity fix

The game keeps a world's data in two files: the world data (`world_data.json`) and the progress of that playthrough (`savedata.json`).
Facilities and people added with the save editor may be only on the progress side.
Then, in the next scene, the game looks in `world_data.json`, cannot find them, and the process stops.

| Scene | What happens in the game without MODs |
| --- | --- |
| `Trade` (`売買する`) at shops, inns and blacksmiths (`340_shop_lineup`) | The trade screen does not open |
| A person you talk to for the first time, or a training hall instructor (building the person's details) | The process stops before the conversation or training. That person gets only the "details created" flag and stays with things such as the way of speaking missing |
| Colosseum `Enter Match` (`試合に出る`) then `Apply` (`申し込む`) | The match does not start |

It is OFF by default. It works only when you turn ON the setting `Look up save-only places and people on the save side` (`セーブにしか無い施設・人物をセーブ側から引かせる`).
Looking for facilities or people that are not in `world_data.json` cannot be called a clear game defect, and it does not happen in the game without MODs (only when added with the save editor).

When ON, only when the one being looked for is not in `world_data.json`, and only during that process, it makes the game look on the progress side.
The lineup and person details that are made go only into the progress side, and are not added to `world_data.json`.
Facilities and people that are in `world_data.json` are handled as the game has them (the lineup template, the person's details and the colosseum opponent are written to `world_data.json` too).

When this setting is ON, `340_shop_lineup` also shows `Trade` at inns and blacksmiths that are not in `world_data.json`. When OFF, it does not show it at inns and blacksmiths that are not in `world_data.json` (pressing it would stop the process).

| Setting | Meaning |
| --- | --- |
| Look up save-only places and people on the save side | Default OFF. If ON, it works in the three scenes above. If OFF, it does nothing |

People whose process stopped before this MOD was installed are not repaired. Many people with an empty way of speaking marked "created" were also made by the game in earlier versions, and they cannot be told apart.

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| Trading still does not open at a shop added in the editor | Is the setting ON? If `save only entities: off` appears in `out\modloader.log`, it is OFF. If ON, look for a `redirect on (shopping: …)` line in `out\save_only_entities.log`. If there is none, that shop was judged to be in `world_data.json` (the reason it stopped is different). Check what id the number in `KeyError` in `out\modloader.log` is |
| `redirect on` appears for an ordinary shop or person | It is a facility or person not in `world_data.json`. If you do not remember adding it in the editor, check that id in this file |

### `111_llm_prompt_replace`: Rewrite the instructions sent to the LLM with replacement rules

Rewrites the text the game sends to the LLM with replacement rules.
The bundled rules take effect as they are.
They include rules that adjust the NPCs' behavior and the summary instructions,
and rules that fix the game's typos and broken line breaks.

The difference is clear with the former (they rewrite the instructions to the LLM themselves,
so they work regardless of the model used).
The latter is insurance, and the difference is small because smarter models read broken line breaks correctly on their own.
Rules that fix the way JSON is written were also included,
but they are turned off by default (VERIFICATION_LOG.md §2.24).
The shape of the output is already guaranteed by the LLM side, so they have no point.

You can edit the rules from the settings screen.
Select this MOD in the loader's MOD list and press `Settings…` (`設定…`) to open the replacement rules screen.

| Screen | What you can do |
| --- | --- |
| Tabs | Split rules by purpose. Turning a tab OFF stops every rule in it. Add, rename, delete and reorder from the right-click menu on the tab heading (the same items are in the list's `…` menu) |
| List | One rule per row. Click the `Enabled` and `Regex` columns to toggle ON/OFF. Duplicate and move up or down from the right-click menu or the keys (Insert / Delete / Ctrl+D / Ctrl+Up/Down) |
| Selected rule | Edit the text to replace, the replacement and the memo. The probability and the regular expression are here too. A line break in a field becomes the two characters `\n` in the file |
| All | View the rules of all tabs side by side. Filter by tab name, text to replace, replacement or memo, and double-click to jump to that row |
| Replacement test | Opens when you press `▸ Replacement Test` below. It applies the current rules to the text you paste, so you can check them. The decision is the same as when the game sends (it calls the same code) |
| Settings… | The rules file location (table below) and the ON/OFF of logging |

When you save, the rules take effect from the next response (no need to restart the game).

The rules are stored in `state\llm_prompt_replace\llm_replacements.txt`.
The loader reads the first one that exists, in this order:

| Order | Location | Handling |
| --- | --- | --- |
| 1 | The file or folder written in the `Rules file location` setting | If specified, this takes top priority |
| 2 | `state\llm_prompt_replace\llm_replacements.txt` | Your own rules. Saves go here |
| 3 | `runtime\mods\111_llm_prompt_replace\llm_replacements.txt` | The old location. Read only |
| 4 | `runtime\mods\111_llm_prompt_replace\llm_replacements.default.txt` | The bundled default. Read only |

It goes in `state\` because the MOD folder is overwritten at every update.
Rules in the old location are read too, so rules written in a previous version do not stop working the moment you update
(saving from the screen moves them to `state\`. The original file is not deleted, but it is no longer read from then on).

You can also edit by hand.
Create `state\llm_prompt_replace\llm_replacements.txt` and write in it
(copying the bundled `llm_replacements.default.txt` is the quickest way).
The syntax is `text to replace=>replacement=>probability`, one rule per line.
The rules file of `InstantaleLlmProxy` has the same format,
so if you put it in the location above, or point the `Rules file location` setting at that file, it works as is
(tabs, memos and disabling edited in that management GUI are also read and written by this screen).

With the English display, the game sends English instructions, so English rules are read from a separate file.
Its name is the Japanese file's name with `.en` inserted before the extension (`llm_replacements.default.en.txt` for the bundled one, `state\llm_prompt_replace\llm_replacements.en.txt` for your own).
The order of locations is the same as in the table above. If you wrote a file in the `Rules file location` setting, the loader reads that file name with `.en` inserted (`alias.en.txt` for `alias.txt`, or `llm_replacements.en.txt` inside the folder).
Displays in other languages (such as Traditional Chinese) also read the English rules.
The settings screen edits the rules read for the current display.

It works both when the LLM runs locally (llama.cpp) and when you connect to an external service with an API key.
You can confirm it is working by `[REPLACE]` appearing in `out\prompt_bloat.log`.
For the same text, `[REPLACE]` is written only as the first line in one launch (if the log generation is rotated by an injection, it is written once more in the new log).
From the second time on, the loader counts per rule and summarizes it in a `[TALLY]` line as "total in this launch (+ since the previous `[TALLY]`)".
A `[TALLY]` appears when 50 inferences have accumulated in count-only mode, on an inference more than 10 minutes after the first count, and when injecting again or reapplying after a delay.
When the game closes, the remaining counts are written in a `[TALLY]` marked `（閉じるとき）` (on close).
The counts from a crash or a forced stop remain in `out\prompt_replace_tally.json`, and are written at the start of the next launch in a `[TALLY]` marked `前の起動（pid …）で書けずに残った` (left unwritten in the previous launch, pid ...).
`[RULES] 読込` (loaded) is not repeated if the same rules file was merely read again.

> Inject again after switching providers.
> The entry point for sending is created when a provider is selected,
> so for what follows the switch, replacement does not take effect until you inject again.

| Setting | Meaning |
| --- | --- |
| Rules file location | Empty by default (`state\llm_prompt_replace\llm_replacements.txt`). If you write an alias or a folder, it is read first and saves go there too (a relative path starts from `state\llm_prompt_replace\`) |
| Log replacements | Default ON. `[REPLACE]` / `[SKIP]` / `[TALLY]` in `out\prompt_bloat.log` |
| Log rule loading | Default ON. `[RULES]` in `out\prompt_bloat.log` (even if this setting is OFF, a rule with a malformed format is still recorded) |

### `117_message_text_integrity`: Long message blank fix

The game keeps accumulating the text that has scrolled across the screen without trimming it, until it reaches hundreds of thousands of characters.
If a display label is too long, nothing is drawn at all, and no exception is raised.
This MOD leaves the stored text as it is and narrows only the text put on screen, from the end.
Anything before that is shown abbreviated.
Whether it took effect can be seen from the
`message text integrity installed` line in `out\modloader.log`.

| Setting | Meaning |
|---|---|
| Latest characters kept visible | Default 1000. The upper limit of the latest text put on screen. With the English display it puts on twice as many characters. If you raise it too far, the text may vanish. If it vanishes, lower this first |

### `127_llm_response_speed`: Local LLM speedup

Speeds up responses when you play with a local LLM (llama.cpp).
The default settings are fine.

The game launches `llama-server` in a form where "4 slots share one KV".
In practice, though, it almost never runs in parallel (in measurements, 94% of requests are sequential).
This MOD relaunches it with a dedicated single slot.
The context length stays the same while the amount of KV allocated shrinks, and it becomes faster by that much.

How well it works depends on the model and the environment.

| Model | Plenty of VRAM | VRAM is tight |
| --- | --- | --- |
| gemma family (with SWA) | Generation +3 to 11% | Even larger (up to +40% in measurements) |
| Models without SWA | No change (and no harm) | KV shrinks, so headroom appears |

The longer the generation, and the longer a conversation goes on, the larger the gain.

It matters most in environments where VRAM is tight.
What overflows is pushed out to shared memory by Windows,
so there is no error, only an "abnormally slow" state.
If KV shrinks, it does not overflow in the first place.

It does nothing when you play with the cloud (API key).

The launch arguments llama-server accepts differ by version.
Even if the game's update replaces llama-server, only the ones that the server being launched accepts are passed.

#### Use MTP (even faster)

MTP (multi-token prediction) is a mechanism that predicts the next several words at once to speed up text generation.
With a model that can use MTP, generation becomes considerably faster.
This MOD looks at the model and decides whether it can be used, so you do not need to do anything.
You can also turn it off with the `Use MTP automatically` setting (`MTP を自動で使う`).

Models with built-in MTP (such as Qwen3.8-27B) are used as they are.
With Qwen3.8-27B, generation became about 1.7 times faster and used about 1.1GB of extra VRAM (values measured outside the game, at the same temperature as the game).

A model without built-in MTP can use it if you place an MTP .gguf that matches the model.
MTP .gguf files are distributed as files separate from the model.
With the Gemma 4 26B A4B family (Gemma 4 itself and models tuned from it), battle text generation became about 1.5 times faster (measured the same way).

To use it, just put the MTP .gguf in the `mtp` folder inside the model folder.
You do not need to change the name (whether it matches is decided from the contents of the file).

```
runtime\models\llama_cpp\<model>.gguf
runtime\models\llama_cpp\mtp\mtp-gemma-4-26B-A4B-it.gguf
```

If there is an MTP .gguf that matches the model being launched, it is used automatically, and if none matches, it is not used.
MTP .gguf files for several models can be lined up in the same `mtp` folder.
If you put an MTP .gguf directly in `llama_cpp`, it is listed in the game's model list, so put it in `mtp`.
The MTP .gguf for Gemma 4 26B A4B is in unsloth's `gemma-4-26B-A4B-it-qat-GGUF`.
It uses about 300MB of extra VRAM.
With models that have built-in MTP, the files in the `mtp` folder are not used (adding the separately distributed MTP .gguf for Qwen3.8 made it slower instead).

If it could not launch because of a shortage, remove MTP and launch again.
Whether it was used can be seen from the `MTP` line in `out\llm_speed.log`.

When MTP is used, ngram-mod is used together with it.
It is a mechanism that predicts the continuation using phrases that appeared in the prompt and in the text written so far.
Battle text generation becomes about 5% faster still than with MTP alone.
VRAM does not increase.

> It takes effect from the next time the server starts.
> The arguments of a `llama-server` that is already running cannot be changed.
> Launch the game after injecting, or reopen the LLM in the game.
> Whether it worked can be seen from `[REWRITE]` appearing in `out\llm_speed.log`.

#### When slots are shared, shrink the schema descriptions

The game also writes the description of the output shape (schema) in the text it sends to the LLM.
In a launch that shares slots (`Number of slots` is 0), when two requests run at the same time they split the context length, and it can run short.
Only then, this description is shrunk to a short notation so that it fits in the context length more easily.
With the default dedicated single slot, each request can use the whole context length, so it is sent as the game's own text without shrinking.
`105_fix_schema_compact` was merged into this MOD.

Whether it was shrunk can be seen from the `[COMPACT]` line in `out\llm_speed.log`.

#### When you want to widen the context length (for advanced users)

If the prompt exceeds the context length (default 16384 tokens, roughly 30,000 characters in Japanese), the server rejects it, and the game stays stuck with `Retry Request` (`リクエストを再実行`) shown.
Retrying only resends the same text, so it stops at the same place.
Even in the records of a world played for a long time, the prompt was at most about 60% of the context length (the game summarizes character records starting with the oldest, so they do not grow without limit).
It cannot be changed from the game's settings screen (the game removes only `--ctx-size`).

Raising `Context window per request (tokens)` (`1リクエストが使えるトークン`) widens the context length.
Even so, we recommend leaving it at the default 0.
It uses extra VRAM in proportion to the context length,
and if it runs short you get the "abnormally slow" state described above.
The amount needed changes with the structure of the model, so do not raise it by guesswork.

To raise it, run `tools\llm_ctx_probe.bat`.
If you run it with the game closed,
it tries candidates in order and gives the largest value that is safe to use on that machine.
It takes a few minutes.

| Setting | Meaning |
| --- | --- |
| Number of slots | Default 1 (the core of this MOD). There is almost no reason to change it. With 0, it returns to the shared 4 slots, the same as the game without MODs. With 2 or more, it uses extra VRAM to keep the context length, and is heavier than the default |
| Context window per request (tokens) | Default 0 (the game's value is left untouched). When raising it, use the value `llm_ctx_probe.bat` gives |
| Use MTP automatically | Default ON. Does nothing when the model has no built-in MTP and no matching MTP .gguf is in the `mtp` folder |
| MTP draft tokens per step | Default 4 (the recommendation of the source of the MTP .gguf) |
| Stack ngram-mod on MTP | Default ON. Does nothing when MTP is not used |
| Observe only | Default OFF. If ON, it only records the actual launch arguments and changes nothing |

### `136_cloud_model_override`: Override the cloud model

Play with OpenAI / Claude / Gemini models that are not in the game's list (GPT-6.3 Astra, GPT-6.1 Terra, Claude Opus 5.6, Claude Sonnet 5.6, Gemini Helium and others).
Claude Sonnet 5.5, Opus 5.5 and Fable 5.1, GPT-6.1 Sol, GPT-6 Astra and the GPT-5.6 series, and Gemini 3.5 Flash and 3.1 Pro are already in the game's list, so choose them on the game's settings screen (this MOD's list does not include them).
The game keeps letting you choose a model from its own list, and this MOD swaps the model name right before sending.
Arguments that the target model rejects are also fixed before sending.
You can also choose how prompt cache markers are placed here.
Even without a swap, it fixes several game bugs that occur with Gemini and Claude (see the "How it works" section).

#### What to choose in the game

The swap happens only within the same provider.
You cannot change an OpenAI model to Claude, or a Claude model to Gemini.
The game sends through a separate client for each provider (`openai.OpenAI` / `anthropic.Anthropic` / `google.genai.Client`), and the API keys are separate too (`GAME.md` "Only one provider is imported").
First choose the provider you want to use on the game's settings screen and enter its API key.

| Model you want | Game's settings screen | This MOD's settings |
| --- | --- | --- |
| OpenAI (GPT-6.3 Astra, GPT-6.1 Terra and others) | Provider is OpenAI, and the key is an OpenAI API key. Any model in the OpenAI list will do (`gpt-5.5` is recommended; it builds the fast path with effort `none`) | "Model actually sent" under "OpenAI API". The default is `off`, so always choose one. For a model not in the list, write its model ID in "Model not in the list" |
| Claude (Claude Opus 5.6 / Sonnet 5.6 / Fable 5.2 / Haiku 5.5 and others) | Provider is Claude, and the key is an Anthropic API key. Any model in the Claude list will do (the game's default without this MOD is `claude-sonnet-5`) | "Model actually sent" under "Claude API". The default is `off`, so always choose one |
| Gemini (Gemini Helium / Gemini 4 Carbon / Hydrogen and others) | Provider is Gemini, and the key is a Gemini API key. Any model in the Gemini list will do (anything other than Gemma is recommended) | "Model actually sent" under "Gemini API". The default is `off`, so always choose one |

If the game is set to OpenAI and you set only the Claude section, nothing happens.
This is because no Claude request is ever sent.
Leave the sections for providers you do not use at their defaults.
If that SDK is not loaded, its hook is not applied either.

#### Settings

The settings screen is divided by the headings "OpenAI API", "Claude API", "Gemini API" and "Common".

##### OpenAI API

| Setting | Default | Meaning |
| --- | --- | --- |
| Model actually sent | `off` | Choose from the list (only models that are not in the game's list). `off` means no swap |
| Model not in the list | empty | A model ID written here takes priority over the list |
| Reasoning effort | `keep` | Takes effect only when swapping. `keep` leaves the game's value as is (`none` if you chose gpt-5.5 or similar). When swapping to Astra and GPT-6.1 Sol, it is sent as `low` or higher |
| Prompt caching | Cache the shared part | As the game sends / Off. Only affects GPT-5.6 and later. See the "Prompt caching" section |

##### Claude API

| Setting | Default | Meaning |
| --- | --- | --- |
| Model actually sent | `off` | Choose from the list (only models that are not in the game's list). `off` means no swap |
| Model not in the list | empty | A model ID written here takes priority over the list |
| Reasoning effort | `low` | `output_config.effort`. Takes effect only when swapping. When swapping to a model that cannot turn thinking off (such as Opus 5.6 and Sonnet 5.6), responses are slow unless you set it to low |
| Prompt caching | 5 minutes | Caches the part that matches the previous request for that long. 1 hour / Off. See the "Prompt caching" section |

##### Gemini API

| Setting | Default | Meaning |
| --- | --- | --- |
| Model actually sent | `off` | Choose from the list (only models that are not in the game's list). `off` means no swap |
| Model not in the list | empty | A model ID written here takes priority over the list |
| Thinking level | `keep` | `thinking_level`. Takes effect only when swapping. `keep` leaves the game's value as is (if you chose Gemini 3.5 Flash or similar in the game, that means no thinking, shown on the title screen as `budget 0`). A level the target does not accept is sent as the nearest level (Gemini 4 Carbon / Hydrogen and Gemini 3.8 Flash do not accept `minimal`, so `low` is sent, and only Gemini Helium and Gemini 4 Hydrogen accept `xhigh`) |

##### Common

| Setting | Default | Meaning |
| --- | --- | --- |
| How many swaps to log | 3 | In `out\modloader.log`. For checking that the swap works. It also logs the input, cache write and cache read counts of responses the same number of times (for Claude, only when the cache is used) |
| Show the model in use on the title screen | On | Shows one line at the top right of the title screen, such as "LLM: Claude Haiku 5.5 / effort: medium", with the model actually being sent and its effort (the thinking level for Gemini). When the effort setting is `keep`, it shows the game's value moved to one the target accepts (none for OpenAI's gpt-5.5 and similar, low for Claude's Sonnet 5.5, Opus 5.5, Fable 5.1 and Fable 5, and low when swapping Gemini to Gemini 4 Carbon). For Claude models to which the game attaches no effort (such as Sonnet 5), it shows the API default as "high (default)". It is not attached for models that are sent no effort (such as Claude Haiku 4.5). It appears only when the game uses the cloud with an API key and this MOD is swapping that provider (it does not appear when the target is `off`; the model name of a local LLM is shown by the loader regardless of this setting). It is placed below the loader's version line |
| Show it without a swap too | Off | Takes effect only when the setting above is on. If the game uses OpenAI / Claude / Gemini with an API key, it shows the model chosen in the game (the model ID) and the effort the game sends in the same format, even without a swap. The effort setting takes effect only when swapping, so this shows the game's value |

The contents of the list (the screen shows names; the log and the "Model not in the list" field use model IDs):

| Provider | Name | Model ID |
| --- | --- | --- |
| OpenAI | GPT-6.3 Astra | `gpt-6.3-astra` |
| OpenAI | GPT-6.1 Terra | `gpt-6.1-terra` |
| Claude | Claude Fable 5.2 | `claude-fable-5-2` |
| Claude | Claude Opus 5.6 | `claude-opus-5-6` |
| Claude | Claude Sonnet 5.6 | `claude-sonnet-5-6` |
| Claude | Claude Haiku 5.5 | `claude-haiku-5-5` |
| Claude | Claude Opus 5 | `claude-opus-5` |
| Gemini | Gemini Helium | `gemini-helium` |
| Gemini | Gemini 4 Carbon | `gemini-4-carbon` |
| Gemini | Gemini 4 Hydrogen | `gemini-4-hydrogen` |
| Gemini | Gemini 3.8 Flash | `gemini-3.8-flash` |
| Gemini | Gemini 3.6 Flash | `gemini-3.6-flash` |
| Gemini | Gemini 3.5 Flash-Lite | `gemini-3.5-flash-lite` |

The list holds only models that are not in the game's list.
The game's list (main_026) has these Claude models: Sonnet 5.5, Opus 5.5, Fable 5.1, Fable 5, Sonnet 5, Opus 4.8, Opus 4.7, Sonnet 4.6 and Haiku 4.5. For OpenAI it has GPT-6.1 Sol, GPT-6 Sol, GPT-6 Luna, GPT-6 Astra, GPT-5.6 Sol / Terra / Luna, GPT-5.5, the GPT-5.4 series and the GPT-4.1 series. For Gemini it has Gemini 3.1 Pro Preview, Gemini 3.5 Flash, Gemini 3 Flash Preview, Gemini 3.1 Flash-Lite and Gemma 4 31B / 26B A4B.
Up to version 5, these were also in this list. When you upgrade to version 6, settings that had chosen them return to `off` (no swap), so choose that model on the game's settings screen.

OpenAI-compatible servers (any compatible server / Alibaba) also go through the `openai` SDK,
so the swap is applied only when the destination is `api.openai.com`.
Likewise for Gemini, the swap is applied only when the destination is `generativelanguage.googleapis.com`.

#### How it works

The game's cloud support has the selectable model names embedded as code constants
(the same table is in `scripts.hud.hud_option:OptionLLMScreen.get_cloud_llm_list` and
`hud_auto_configuration`).
A name that is not in the list cannot be chosen on the settings screen.

Adding to the list is not enough.
This is because `scripts.llm.request_llm_inference_openai:send_request` branches the API path by model name.

```
gpt-5 / -mini / -nano                             responses.parse, effort="minimal"
gpt-6.1-sol / gpt-6-astra                         responses.parse, effort="low"
gpt-6-sol / 6-luna / 5.6 series / 5.5 / 5.4 series / 5.2 / 5.1   responses.parse, effort="none"
otherwise                                         beta.chat.completions, max_tokens=
```

So the game is left holding a name that is in its list, and the name is swapped right before sending.
The hook goes where every request in each SDK passes last.

```
openai._base_client:SyncAPIClient.post                     OpenAI
anthropic._base_client:SyncAPIClient.post                  Claude
google.genai._api_client:BaseApiClient.request_streamed    Gemini (streaming)
google.genai._api_client:BaseApiClient.request             Gemini (non-streaming)
```

The Gemini SDK puts the model name in the URL path (`models/<model>:streamGenerateContent`), so the model name in the path is rewritten.

##### Fixing what a name change alone does not cover

The request the game builds is for "the model chosen in the game",
so arguments that the target rejects with a 400 are fixed before sending.

| Target | What is fixed |
| --- | --- |
| OpenAI (other than plain GPT-5) | `effort="minimal"` → `"none"` |
| OpenAI Astra / GPT-6.1 Sol | `effort="none"` → `"low"` (`none` is not accepted) |
| OpenAI GPT-5 and later | Remove `temperature` / `top_p` / `top_logprobs`. In chat.completions, `max_tokens` → `max_completion_tokens` |
| Claude Opus 4.7 and later / Sonnet 5 and later / Haiku 5.5 / Fable | Remove `temperature` / `top_p` / `top_k`. `thinking` `enabled` (budget_tokens) → `adaptive` |
| Claude Opus 5.6 / Sonnet 5.6 / Opus 5.5 / Fable 5 / Fable 5.1 / Fable 5.2 | In addition to the above, remove `thinking: disabled` (thinking cannot be turned off) |
| Claude Sonnet 5.5 | In addition to the "Opus 4.7 and later" row, `thinking: disabled` → `between_tools` (also a setting that turns thinking off) |
| Claude Opus 5 / Sonnet 5.5 / Haiku 5.5 | When the effort is `xhigh` / `max`, a setting that turns thinking off is not accepted, so remove `thinking: disabled` |
| Claude Opus 5.6 / Sonnet 5.6 / Opus 5.5 / Sonnet 5.5 / Fable 5.1 / Fable 5.2 | `tool_choice` `any` / `tool` → `auto` |
| Anything other than Sonnet 5.5 (when the game has Sonnet 5.5 chosen) | The `thinking: between_tools` the game sends → `disabled` (removed for models that cannot turn thinking off; Haiku 5.5 and others reject `between_tools`) |
| Claude Haiku 4.5 | Remove `output_config.effort` (not accepted) |
| Gemini 3.5 Flash-Lite / 3.8 Flash / 4 Carbon (when the game has 3.5 Flash or similar chosen) | Remove the `thinking_budget: 0` (no thinking) that the game sends, and send at the shallowest level (3.5 Flash-Lite rejects a limit of 0; it has not been confirmed whether 3.8 Flash and Carbon accept it, so it is removed). Gemini Helium, Gemini 4 Hydrogen and 3.6 Flash accept a limit of 0, so it is sent as is and they answer without thinking |
| Gemini 4 Carbon / Hydrogen / Gemini 3.8 Flash (when the game has Gemma chosen) | The `thinking_level: minimal` the game sends → `low` (`minimal` is not accepted) |
| Gemini 3.8 Flash and others (when a thinking level is specified) | A level the target does not accept goes to the nearest level (`xhigh` → `high`, for example). The limit the game sends is removed and the level is sent instead |

For a name that is not in the list (the "Model not in the list" field), the strictest side's fixes are applied.
This field is for trying new models, and that approach is less likely to cause a 400.

##### Fixing quests not being created with Claude

When you play the game without the MOD on Claude, quest generation (for example, searching for quests on the board) is refused by the API, and Retry Request (`リクエストを再実行`) stays on screen with no progress.
The quest type is too large, and Claude cannot build the grammar that constrains the output shape (`400 The compiled grammar is too large`).
This also happens with the game's default `claude-sonnet-5`.

For only a refused request, this MOD replaces part of the type (how an enemy skill's effect is chosen) with a "field that holds JSON as a string" and resends,
then restores the returned string to the original shape before handing it to the game.
It remembers the replaced type, and the next prompt of the same kind is sent already replaced.
This one fix works even when the swap target is `off`.
The log shows a line `grammar too large; sent with 1 choice(s) as string`.

##### Fixing world generation being resent over and over with Claude

When you play the game without the MOD on Claude, validation errors continue at the town stage of world generation, and a single world may be resent several to a dozen times.
This is because, in the game's types, the constraint on "only these values" fields (a section's `ward`, a place's `location` and so on) is dropped on the way out.
Claude can write another value such as `facility` for the kind of place, and the game cannot accept it.

This MOD restores that constraint before sending.
Numeric ranges (the number of turns an effect lasts is 3 to 5, for example) are dropped in the same way,
so if a returned number is outside the range, it is moved to the edge of the range before it is handed to the game.
It works even when the swap target is `off`.
The log shows lines `const->enum` and `clamped to the type's range`.

##### Reducing failures from Claude replies being cut off

With models that cannot turn thinking off (Opus 5.6, Sonnet 5.6 and others), a long reply such as town generation can be cut off midway.
The game does not resend a reply cut off at the length limit (`max_tokens`), so during world generation the whole generation fails.
Thinking, and output that is rewritten inside the API and never returned, also count toward the limit, so this happens even when the reply is shorter than the limit.

This MOD does two things.

- When sending to a model that cannot turn thinking off, it raises the limit from 16384 to 32768
- If the reply is still cut off, it sends the same request once more with a limit of 32768 (this one applies to every Claude model)

Both apply only to requests that ask for an answer in JSON form.
They work even when the swap target is `off`.
Raising the limit alone does not cost more.
When a request is sent again, the cut-off reply is also billed (the in-game cost display does not include it).
The log shows lines `max_tokens 16384->32768` and `reply cut at max_tokens`.

##### Fixing missing replies for shop stock and the epilogue with Gemini and Claude

The game without the MOD has four requests that are built and sent with only a system role.
With the cloud API on Gemini, these four get no reply and fail behind the scenes.
With Claude, the API moves the system role to a separate field, so the conversation sent (messages) becomes empty and is rejected with `400 messages: at least one message is required`.
In a shop, the stock is not created, and the trade screen stays closed.

This MOD adds one minimal user role to those four requests.
It adds one only when there is no user role at all, and it places it right after the first system role.
It does not touch the body of the system role.
GPT models can reply with only a system role, so nothing is added for them, and nothing is added for local (llama.cpp) either.
It works even when the swap target is `off`.
Since this is a bug fix that does not change how the game plays, there is no setting to turn it off.
The log shows a line `cloud model override: inserted user role for <request>`.

| Request (manager) | User body added |
| --- | --- |
| `shop_item_generator_ordinary` | `＜売買する＞` (Trade) |
| `epilogue_pre_evaluator` | `＜エピローグを評価する＞` (Evaluate the epilogue) |
| `epilogue_generator` | `＜エピローグを生成する＞` (Generate the epilogue) |
| `free_facility_summary` | `＜行動記録を要約する＞` (Summarize the action log) |

The reply to "Let's be family" (`家族になろう`) in a conversation (`conversation_become_family_response`) is sent in the game without the MOD with the last message still being the NPC's previous line (assistant).
Gemini rejects a request that ends with an NPC line with `400 Requests ending with a model turn are not supported`, and Claude also rejects it with `400 This model does not support assistant message prefill`, so the reply stops without appearing.
For the reply to "I'd like to hire you." (`雇いたい`), the button's text is attached at the end as a user message, so this MOD likewise adds one user `家族になろう` (`Let's be family.` when the display language is English) at the end.
If the last message is already a user message, it adds nothing.
This one is added not only for Gemini and Claude but also for GPT models and local (an NPC line left at the end can lead to the reply being written as a continuation of the previous line rather than a reply).
There is no setting to turn this off either.
The log shows a line `cloud model override: appended user turn for conversation_become_family_response`.

This fix was originally `406_user_role_fix` (a MOD finished jointly from a contribution by MoririnJP).
406 is disabled as merged, and is loaded only in debug mode.
Even if both run, neither adds to a request that already has a user role, so nothing is added twice.

#### Prompt caching

This mechanism caches the part that is the same as the previous prompt, so that the next prompt reads that part of the input at a lower price.
The game builds each prompt by appending the current situation at the end, so only the leading part is the same as the previous prompt.
This MOD places a marker up to where the prompt matches the previous prompt from the start.
The first time, there is nothing to compare with, so no marker is placed; the cache is written from the second time and read from the third time.

##### OpenAI API

This affects only GPT-5.6 and later (including the GPT-6 series). The default is "Cache the shared part".
GPT-5.5 and earlier have no surcharge for writes and cache automatically when the beginning is the same, so none of the choices does anything.

| Setting | Behavior |
| --- | --- |
| As the game sends | OpenAI automatically places the marker at the end of the prompt. The end changes every time, so there are no hits, and almost all of the input is paid for at 1.25x every time |
| Off | No marker is placed. There is no cache and no surcharge, and the input cost is about 20% lower than As the game sends |
| Cache the shared part | The same part is written at 1.25x and read from the next time at 0.1x (0.05x for GPT-6.3 Astra, GPT-6.1 Sol and GPT-6.1 Terra). The cache stays for 30 minutes after its last use |

##### Claude API

The game sends no cache specification to Claude, so "Off" is the same as the game without the MOD. The default is "5 minutes".
It works even when "Model actually sent" is `off`.

| Setting | Writes | Hits |
| --- | --- | --- |
| 5 minutes | 1.25x the input | 0.1x the input (0.05x for Opus 5.6 / 5.5 and Sonnet 5.6 / 5.5, 0.025x for Fable 5.1 and Fable 5.2) |
| 1 hour | 2x the input | Same as above |

##### Gemini API

There is no setting.
For Gemini Helium and Gemini 4, Google only caches the same part automatically (implicit caching) and does not accept a specification to attach markers, so this MOD does nothing.

The retention time is extended on every hit.
"1 hour" pays off only when the gaps of 5 to 60 minutes between identical prompts are more than 2 out of every 3 writes.
In normal play, the gaps between prompts are almost always under 5 minutes, so "5 minutes" is cheaper (see "Rough effect" below).

##### Rough effect

Input cost is compared with no cache set to 100.

| Setting | Input cost | How it was measured |
| --- | --- | --- |
| OpenAI "As the game sends" (GPT-6 Luna) | about 125 | 5 conversation turns in the real game. 0 hits in 19 requests |
| OpenAI "Off" | 100 | No cache and no surcharge |
| OpenAI "Cache the shared part" (GPT-6 Luna) | about 82 | 5 conversation turns in the real game. 30 requests |
| Claude "5 minutes" (Sonnet 5.5) | about 84 | 5 conversation turns in the real game. 28 requests |
| Claude "5 minutes" | about 88 | Estimated from 5,055 prompt records covering 18 days |
| Claude "1 hour" | about 95 | Same as above |

- In the real game, 5 turns show a large share of writes. The longer you play, the more reads there are and the lower the cost goes
- The estimate sorted the prompt records the game left in time order, placed markers the same way this MOD does, and counted. Within the records, the gaps until the same cache was next used were under 5 minutes 1,019 times, 5 to 60 minutes 157 times, and over 60 minutes 81 times
- For some kinds of prompt, the cache ends up never being read, and the cost is slightly higher than with no cache. Together they give the numbers above

##### When it does not work

- No marker is placed on a prompt whose shared part is shorter than each model's minimum length (1,024 tokens for OpenAI, 512 to 4,096 tokens for Claude)
- To check whether it works, look at the `usage:` lines in `out\modloader.log`. If `cache read` is above 0 from the second time on, it is hitting. If there are only writes and reads stay at 0, return to "Off"

The game's in-game cost display includes the discount for hits but does not include the surcharge for writes.

#### Troubleshooting

| Symptom | What to check |
| --- | --- |
| The model is not swapped | Whether the log has lines `cloud model override: [...]`. If not, the game's provider and the side you set in this MOD do not match (see "What to choose in the game"), or the game is running on a local LLM |
| The API says it does not know the model name | The spelling in the "Model not in the list" field. Also check whether the API key's side can use that model |
| Retry Request stays on screen with Claude and quests are not created | Whether the log has a line `grammar too large; sent with`. If `grammar still too large` appears, the grammar was still too large even after the replacement. Report it with the prompt kind (such as `random_quest_generator` in the log) |
| World generation with Claude fails with `Claude JSON generation stopped: max_tokens` | Whether the log has a line `reply cut at max_tokens again`. If it does, the second reply was cut off too. Generate again, lower the effort, or use a model that can turn thinking off, such as Haiku 5.5 |
| With Gemini and Claude, shop stock, the epilogue or the free facility summary does not come back | Whether the log has a line `inserted user role`. If not, the sending module's name contains neither `gemini` nor `claude`. Requests other than the four above are out of scope (in the game's `output_data` records, those four were the only ones without a user role; 85 kinds were checked) |
| No reply to "Let's be family", and a 400 with `Requests ending with a model turn` or `assistant message prefill` appears | Whether the log has a line `appended user turn`. If not, this MOD is disabled |
| You used `406_user_role_fix` in an earlier version | It was merged into this MOD. 406 is disabled as merged. If you had turned this MOD off and used only 406, enable this MOD |
| You had turned off the setting "Fix requests that get no reply with Gemini and Claude" in an earlier version | That setting was removed, and the fix always works. In environments where 406 had been turned off, this setting was carried over as off. The leftover value is removed when you open the loader's settings screen |
| A 400 rejects an argument | What `fixed:` in the log lists. The game may have started sending a new argument. Report it with the argument name from the error message |
| Responses are slow | Lower the effort (`none` for OpenAI, `low` for Claude, `low` or `minimal` for Gemini). Astra and GPT-6.1 Sol cannot be set to `none`, so if you need speed, choose GPT-6 Luna / GPT-6 Sol on the game's settings screen or swap to GPT-6.1 Terra. Gemini 4 Carbon / Hydrogen cannot be set to `minimal`, so if you need speed, swap to Gemini 3.6 Flash / 3.5 Flash-Lite |
| It stopped swapping after upgrading to version 6 | You had chosen a model that was removed from the list (one that entered the game's list). Choose that model on the game's settings screen. The `settings:` line in the log shows the value that can no longer be used |
| You had chosen Gemini 4 Argon, but it is now Gemini 4 Carbon | Google ended Argon on 2026-12-15, so it was removed from the list. A setting that had Argon chosen switches to Carbon, the successor Google names. To use another model, choose again under "Model actually sent" |
| With Gemini, `429 You exceeded your current quota` appears and Retry Request comes up | The Gemini API key's quota is used up. The free tier has a daily limit on requests per model (20 for Gemini 4 Hydrogen), and Gemini 4 Carbon cannot be used on the free tier. The error message appears on the `stall guard` line in the log. Wait until the next day, swap to a different model, or use a key on a paid tier |
| The in-game cost display is wrong | This is by design. The price is calculated with the unit price of the model the game chose (it is display only and does not affect actual billing) |

#### LLM usage

- Setting "OpenAI API / Reasoning effort": the higher the level, the more output tokens are spent on thinking before the answer
- Setting "Claude API / Effort": the higher the level, the more output tokens are spent on thinking before the answer
- Setting "Gemini API / Thinking level": the higher the level, the more output tokens are spent on thinking before the answer

### `112_ui_text_spacing`: Tighten text spacing that is too wide

Tightens the line spacing of LLM responses and system messages and reduces the blank lines between paragraphs.
It changes only what appears on screen, so the conversation history and the contents of saves stay as they were.

| Setting | Meaning |
| --- | --- |
| Line spacing | A multiple of the game's original value (default 0.8). `1.0` leaves it as the game has it; leave it empty to not touch the line spacing |
| Blank lines kept between paragraphs | Default 0 (no blank lines). `1` leaves it as the game has it; leave it empty to not touch the line breaks of the text |

The original line spacing value is shown in `out\text_spacing.log` (the game's value is `1.8`.
At the default 0.8x it becomes `1.44`).
If it feels too tight or too loose, adjust it within 0.7 to 0.9.

### `113_ui_text_expand`: Expand the text area with a button

One small button is added in a corner of the screen.
Pressing it expands the frame of the story text (scene descriptions and LLM responses) so you can read it all at once,
and pressing it again restores the original size.
Only the frame is expanded; the text, the conversation history and saves are not touched.
You can keep playing while it is expanded (choices work as before).
While the character sheet is open, the button is hidden and the frame goes back to its original size. Both return when you close the sheet.

| Setting | Meaning |
| --- | --- |
| Width when expanded | How many times the original frame (default 1.0 = the width is not touched). Raising it widens the frame to the right |
| Height when expanded | How many times the original frame (default 4.0 = the maximum). The bottom edge stays put and the frame grows upward, so the input box and status display do not shift. It is capped at what fits on screen (98% of the window) |
| Where to put the button | Above the frame (just above the story text frame, flush right; default) / Above the character (above the portrait and HP panel at the bottom right of the screen) / Frame top-right (inside the story text frame) / Top right / Top left / Bottom right / Bottom left. Above the frame and Frame top-right rise together with the frame as it grows |
| Button size | In px (default 32). The icon is square; with text, the width is twice this |
| Button icon | Double chevron (default) / Chevron / Arrow / Resize / Frame / Text. Drawn with white lines on no background, and the up and down directions swap when pressed |
| Icon stroke width and opacity | Default 2.0px / 0.85. Raise them when the icon blends into the background and is hard to see |
| Button text | Used only when you choose Text as the icon (before expanding: `拡張` (Expand); after expanding: `戻す` (Restore)) |
| Start expanded | Default OFF |

Whatever multiplier you set, the frame does not extend beyond the window.
The original frame size and the size it was actually expanded to are shown in `out\text_expand.log`.
If the button is hidden behind other elements and cannot be pressed, change the placement or reduce the height.

Even if you resize the window, the button position and the expansion of the frame follow
(even while expanded, it collapses once and expands again with the new size).

Together with the story text frame,
its border and background expand too (things stacked at the same place are handled together).
If only the text expands and the border stays at its original size,
look at the `frame neighbours:` line in `out\text_expand.log`
to see what is placed around the frame.

### `114_ui_input_focus`: Return focus to the input box after free input

Every time you sent free input, the focus left the input box,
and you had to click again before typing your next line.
This MOD lets you keep typing after sending.
Focus returns whether you send with Enter or press the send button.
It does not touch the contents of the input box or the way sending works.

While waiting for the LLM's response the game blocks input, so focus is not returned during that time; it returns the moment the response arrives.
It does not steal focus while another window is open or while you are typing in another input box.

| Setting | Meaning |
| --- | --- |
| Restore focus whenever it is lost | Default ON. Focus returns to the input box after sending, and also when you touch anywhere on the screen. If you turn it OFF, only the next item takes effect |
| Restore focus when the reply arrives | Default ON. Returns focus the moment the response arrives and input is unblocked |
| Delay before restoring focus (seconds) | Default 0.05. If focus drops again right after returning, raise it to 0.1 to 0.2 |

Because focus is always in the input box,
other keyboard operations become harder to trigger.
In that case, turn `Restore focus whenever it is lost` (`フォーカスが外れたら戻す`) OFF, and focus returns only after sending.
Which input box is targeted is shown in `out\input_focus.log`.

### `115_ui_item_list_fit`: Fit an overflowing item list inside the screen

The item (skill) list opened from the icon at the lower left of the input box
is stacked upward with the input box as its bottom edge.
When you carry many items, it pushes through the top of the screen, and the first few entries end up off screen where they cannot be pressed.
How many entries it takes to overflow depends on the screen resolution, so this MOD fits the list to the window height at that moment.

When the list no longer fits in one column, it wraps into 2 columns, 3 columns and so on.
It changes neither the position, the row size nor the text size, so it looks the same as before and only the height is reduced.
It does not hide a single row.

| Setting | Meaning |
| --- | --- |
| How much of the window height the list may use | Default 0.9. A smaller value wraps to the second column sooner |
| Most columns to use | Default 4. With 1, it adds no columns (that is, this MOD does nothing) |
| Force a number of columns (0 = automatic) | Default 0 = automatic from the item count and the screen height. With 2, it is always 2 columns even if it fits |

When the list fits in one column, nothing is touched.
If the item count overflows even at the maximum number of columns, a note to that effect appears in `out\item_list.log`,
so raise `Most columns to use` (`列数の上限`).
The structure of the list that was found (type, parent, row count, rectangle) is also written to the same log.

### `124_ui_craft_window_fit`: Fix overlapping frames on the crafting screen

On the crafting screen, `Inventory` (`所持品`) and `Crafting` (`クラフト`) are lined up from the left, with the grid for the result to their right,
and an arrow and the `Craft` (`作成`) button are placed between them.
The button has a border, so when its position overlaps the grid, two borders appear to cross.
The arrow is buried behind the result grid and cannot be read.
The button width and the gap in the grid are determined by the window size at that moment,
so it happens or does not happen depending on the resolution.

This MOD moves the button and the arrow only by the amount they overlap.
It does not move a single grid.
In order:

1. Slide it to the free space closest to where the game placed it (if the original position is free, nothing is done)
2. If it does not fit in that space, narrow the button down to the width of the gap
3. If it still does not fit after narrowing, move it below the grid (or above it if it does not fit)

It prefers narrowing nearby to jumping to a wide free space far away.
This is because the button and the arrow only mean something when they sit between `Crafting` and the result.
The arrow is placed after the button position is decided, avoiding the button's position too.

| Setting | Meaning |
| --- | --- |
| Gap to keep between frames (px) | Default 6. With 0, the borders touch |
| How narrow the button may be made (share of its original width) | Default 0.6. With 1.0, the width does not change and it is moved below the grid instead |
| Move the arrow as well | Default ON. If OFF, the arrow is not moved and is counted only as something for the button to avoid |

If nothing overlaps, nothing is done.
The measured rectangles and what was done are shown in `out\craft_window.log`.
The words that appear in the log are `clear` = not overlapping, `slid` = slid,
`narrowed` = narrowed and `moved` = moved above or below.

### `116_ui_party_expand`: Show the 4th and later party members

Even if you hire three companions and form a party of four, the party panel on the right of the screen shows only three.
This is because the game creates only three slots in the panel.
The fourth is not missing from the roster; conversations and battles proceed with the fourth included.

Only when a fourth member exists, one small button appears just above the party panel.
Pressing it stretches the panel upward and the missing slots appear; pressing it again returns to the original three slots.
The size of one member does not change (only the panel grows).
If you press an added slot, you enter a conversation with that companion.
While the character sheet is open, the button is hidden and the panel goes back to the original three slots. Both return when you close the sheet.

When expanded, the companions line up from the top row of the panel: first, second and so on.
Each row has the same size and spacing as the original slots, without shifting by even one dot.
The added slots get the same border as the game's.
When you hire, part ways with or swap a companion, the number and contents of the slots follow on the spot.

There is a limit on the number of rows to stretch.
You can choose whether the limit is set by head count or by a proportion of the window height.
With the proportion, enlarging the window adds rows and shrinking it removes them.

When there are more companions than the limit, `◀ ▶` appear to the left of the toggle button, and you turn pages to show the rest.
One page holds as many members as the row limit, and the whole panel (including the original three slots) is swapped.
The same companion never appears on two pages.
If the last page is not full, the band shrinks to that number of members (but not below the original three rows).
On every page, companions line up from the top row.
When expanded, the original three also move toward the top of the panel, and when collapsed they return to their original positions.
On an end page, the button for the direction you cannot go becomes faint and cannot be pressed.
Collapsing returns to the first page.

When expanded, what was originally there goes under the panel.

- The game's choice buttons are not touched.
  Instead, the newly covered area is blocked with a black plate.
  The text underneath does not show through,
  and pressing there stops at the plate (pressing the panel's slot enters a conversation as before).
  Restoring only removes the plate, so the game's state is not rewritten
- Buttons added by other MODs (by default, the toggle button of `113_ui_text_expand` appears exactly at this position)
  become invisible and unpressable only while the panel is expanded.
  They return when it is restored

| Setting | Meaning |
| --- | --- |
| How many rows to show when expanded | By member count (default) / By window height |
| Most rows to show when expanded | Used with "By member count". Default 8. If fewer rows fit on the screen, that caps it |
| How far up the panel may grow (share of the window) | Used with "By window height". Default 0.6 (the top of the band does not go above the point 60% up from the bottom of the window). It never becomes narrower than the original three rows |
| Hide buttons the panel covers | Default ON. If OFF, the hidden buttons remain pressable |
| How portraits fit the added slots | Fit in slot (default; fits within the slot keeping the aspect ratio) / Fill slot (fills the slot ignoring the aspect ratio; the original three slots fill by cropping the image, so use this to get closer to them) |
| Where to put the button | Above the panel (default, right-aligned) / Panel top-right (inside the panel) / Top right / Top left / Bottom right / Bottom left |
| Button icon | Double chevron (default) / Chevron / Arrow / Person / Frame / Text. Drawn with white lines on no background, and the up and down directions swap when pressed |
| Icon stroke width and opacity | Default 2.0px / 0.85 |
| Button size | In px (default 32) |
| Button text | Used only when you choose Text as the icon (before expanding: `仲間` (Companion); after expanding: `戻す` (Restore)) |
| Always show the button | Default OFF (not shown when there are up to three members) |
| Start expanded | Default OFF |

It does not touch the roster, saves or battles.
The added slots are made by duplicating the slots that exist now at run time.
Turning pages does not swap the contents of the slots; it swaps where the slots are placed (slots that do not fit on the current page are placed outside the window).
The game still does the drawing and decides whom you talk to when you press.
The structure of the panel that was found, and whom each duplicated slot was filled with, are shown in `out\party_expand.log`.
If the fourth slot appears but stays empty, look at the `cell fields:` line in that log
to see what is placed where in the slot.

### `121_ui_character_sheet`: Wider character sheet

> If `317_reputation` is installed, an epithet appears after the level line,
> with a re-roll button to its right (this only reads the file that MOD saves,
> so if you turn it OFF, nothing appears).
> It reads the saved data for the pair of the world you are playing and the protagonist, so the epithet of a previous protagonist you recreated in the same world does not appear (version 5).
> If that MOD's fame has not yet reached the epithet threshold, neither the epithet nor the button appears (version 6).

Expands the player's profile screen to the left, up and down, and adds the lawfulness, skills and traits to it.
In the profile panel without MODs, the right half is ability scores and an empty box, and the left half is only the origin and the health status,
so the lawfulness, skills and traits that the character has are shown nowhere.

For traits, it borrows an empty box the game made and never used,
and for the lawfulness and skills it adds two new ones.
The typeface, size and color of the text are copied from the neighboring health status panel,
so the look stays the same as the game's.
The border also borrows the game's own drawing.
Only the ability scores are changed from centered to left-aligned (lined up in a column, centered text looks floating,
and depending on the typeface the right end gets clipped).
The three columns of origin, lawfulness and ability scores are aligned at the top.

The lawfulness is listed per area (dungeons excluded).
Below 0 means a criminal, and the normal value is 10.
This is the first place where you can see in one list how much you are wanted in each area.

The skill and trait boxes are narrow and show only one name.
If you hover the mouse over a box, a window listing all the names and descriptions appears.
For skills, the remaining uses and the element are listed too.
When another MOD adds items to the skill box, they are listed after the skill name, and the window lists their descriptions too.
If a MOD that gives numeric effects to traits is installed, the trait effects are listed too (effects not active in the current situation are gray).
It disappears when you move the mouse off the box or close the character sheet.

For the origin and the lawfulness too, when the text does not fit in the box, hovering shows a window with the full text (version 9).
The lawfulness lists all areas, including those not listed because of the limit, and areas below 0 are shown in red.
When it fits in the box, nothing appears.

The health status panel lists the injured body parts one per line in the form `胴体: 軽傷` (`Body: Minor wound` in the English display) (version 8).
The panel holds at most two lines, so from three parts on, two or three are put on one line.
Without the MOD, it shows `body: hurt, ` in English as is, and nowhere does it show what went down.
If you hover over the panel, a window appears listing, for each body part, which ability scores are lowered and how severe the injury is.

```
Body: Minor wound
- Con 30 → 28 (×0.95)
- Max stamina ×0.97
Injury 12 (Severe wound at 30)
```

When buffs or ailments are in effect, the injuries are gathered on the first line and the names of the effects are listed on the second (version 11).
Good ones are green, bad ones are red, and those that do not fit are shown as a number, such as "+2 more".
A name too long for the box by itself ends in "…".
In the window that appears when you hover over the panel, the description and the remaining turns of each one follow the injuries.
Some ailments stay after the battle ends, and without MODs there is no place to check them outside battle.
Buffs are those added by other MODs, such as potion buffs (`134_balance_item_effects`).

Hovering over the ability score box shows where the bonuses come from (version 11).
You can tell whether the `+3` in `Str: 30(+3)` comes from equipment, traits, body augmentation or a potion buff.
If there is no bonus, nothing appears.

```
Str +3
- Might +4
- Traits -1
```

The injury severity is a number that increases through quest events, and each time it reaches 10, 30, 60 and 100 the stage becomes one step worse.

| Part | Stage 1 | Stage 2 | Stage 3 | Stage 4 |
| --- | --- | --- | --- | --- |
| Arms | Minor wound: Dex ×0.95 | Severe wound: Str ×0.95, Dex ×0.85 | Paralyzed: Str ×0.85, Dex ×0.75 | Unusable: Str ×0.75, Dex ×0.75 |
| Legs | Minor wound: Dex ×0.95 | Severe wound: Con ×0.95, Dex ×0.85 | Paralyzed: Con ×0.85, Dex ×0.75 | Unusable: Con ×0.75, Dex ×0.75 |
| Body | Minor wound: Con ×0.95 | Severe wound: Str ×0.95, Con ×0.85 | Critical: Str ×0.85, Con ×0.75 | Near death: Str ×0.75, Con ×0.75 |
| Head | Minor wound: Cha ×0.95 | Severe wound: Int ×0.95, Cha ×0.85 | Critical: Int ×0.85, Cha ×0.75 | Near death: Int ×0.75, Cha ×0.75 |
| Organs | Minor wound: Con ×0.95 | Severe wound: Con ×0.85 | Critical: Con ×0.75 | Near death: Con ×0.75 |
| Mind | Mild distress: Wis ×0.95 | Severe distress: Int ×0.95, Wis ×0.85 | Worn down: Int ×0.85, Wis ×0.75 | Deranged: Int ×0.75, Wis ×0.75 |

The maximum stamina is the same for every part, ×0.97, ×0.95, ×0.9 and ×0.85 by stage.
All the multipliers are applied by the game; this MOD only shows them.
Even at stage 4 the ability scores only go down; you neither lose the part nor die.

When an ability score row shows only a multiplier, such as `耐久 ×0.95` (`Con ×0.95`), in gray, that multiplier is not affecting the current ability score.
Right after loading a save, the game resets only the ability scores to their original values while keeping the injuries.
The next time the injury check runs in a quest event, they take effect again.
If `152_fix_small_bugs` is installed, they take effect from right after loading.

The portrait is outside the character sheet, so it does not move.
The sheet expands to the left, up and down, and the right side stops where it does not overlap the portrait.

| Setting | Meaning |
| --- | --- |
| Panel left edge / right edge | A fraction of the window width (default 0.02 / 0.645). The left edge lines up with the status panel at the bottom of the screen, and the right edge is in front of the portrait |
| Panel top edge / bottom edge | A fraction of the window height, measured from the top (default 0.03 / 0.65). The bottom edge is in front of the info panel at the bottom of the screen |
| Most areas listed under the wanted level | Default 24. Areas that do not fit in the box are not listed (the hover window shows them all) |

The game resets the dimensions every time it opens the character sheet, so this MOD reapplies them right after every opening.
The same goes when you resize the window.
If you remove the MOD in the middle of playing,
the expanded dimensions do not return for that session (they return if you restart the game).

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| The panel does not expand | The `character sheet: panel at ...` line in `out\modloader.log`. If it is not there, the character sheet was not found |
| It cuts into other panels | The same line shows the actual four edges. Lowering the panel bottom edge (`枠の下端`, default 0.65) brings it back up |
| The lawfulness stays empty | If N in `character sheet: N area(s)` is 0, no lawfulness has been given in any area yet |
| The ability scores in the health status description are gray | After reloading, the injuries are not affecting the ability scores. It is as explained above and is not a bug in the MOD. Installing `152_fix_small_bugs` makes it stop appearing |

### `118_batch_message_render`: Choose how text appears (gradual / all at once) and the color of read text

Lets you choose how text appears, and turns text you have finished reading gray.
It does not change the conversation history or the text in saves.

| Setting | Meaning |
| --- | --- |
| How messages appear | `click` (default) / `always` |
| What counts as older text | `seconds` (default) / `sessions` |
| Seconds to keep recent messages white | Default 10.0. When the criterion is `seconds` |
| Messages to keep white | Default 1. When the criterion is `sessions` |

`click` (default) uses the game's original character-by-character typing,
and if you click anywhere on the screen while it is typing, the rest appears at once and the typing ends.
The click is not intercepted, so you may go on and press a choice.
If short notice lines (up to 60 characters) are waiting behind it, the same single click shows them one after another and stops before a long message.
Turning the mouse wheel does not cut it short (because you are only reading back through the text).

`always` stops redrawing per character and reflects the text in the texture all at once.
After scrolling to the start of the new part, it removes the cover one line at a time down to the end.
You do not lose track of where the new text is, and the last line is never seen first.
Only when the range of the new text cannot be identified does it fall back to a short fade.

The game rebuilds the texture of the whole text label every time it adds one character,
and this rebuilding accounts for most of the typing time.
Choose `always` only if you want to cut that down.

Text you have finished reading is turned 50% gray.
There are two ways to choose where "finished reading" starts.
`seconds` is the time elapsed since it was added, and `sessions` is how many times text has been added since (one message = one session. With 1, only the latest message is white,
and with 3 the latest three stay white).
In either case the color changes only at the moment text is added, and the color does not move while you are reading.

### `122_ui_conversation_log`: Read back text that has already scrolled by

One book icon is added.
Pressing it opens a window with the text that has scrolled across the screen so far (scene descriptions, LLM responses and system messages) in chronological order,
and you can scroll up to read it again.
Pressing it again closes it.
It does not touch the game's text, conversation history or saves (it only reads and records).

The game itself keeps the text that has scrolled by nowhere,
so once the next text arrives, there is no way to check the previous one.
The conversation history is also discarded at the moment that conversation is closed.

The icon appears just to the left of `113_ui_text_expand` if it is installed,
and if not, in the same place as 113 (inside the story text frame, at the top right).
It moves together with 113's button, and its height is matched to that one.
It is hidden while the character sheet is open.

The log is kept per world in `state\conversation_log\<world name>.jsonl`.
If you start a new protagonist in the same world, the previous protagonist's log moves to `state\_retired\`, and the new protagonist starts empty.
It remains after you close the game until the next time you play, and it is not deleted when you clean up `out\`.
When you no longer need to read it back, you can delete the whole folder (nothing is left on the game's side).

| Setting | Meaning |
| --- | --- |
| Where to put the button | Left of 113 (default) / Frame top-right / Top right / Top left / Bottom right / Bottom left |
| Button icon | Book (default) / Book (closed) / List / Speech bubble / Text. Drawn with white lines on no background |
| Icon stroke width and opacity | Default 2.0px / 0.85. Raise them when the icon blends into the background and is hard to see |
| Button height | In px (default 32). When it sits next to 113 it matches that button's height, so this is not used |
| Gap from 113's button | In px (default 6) |
| How many messages to keep | Default 500. Beyond that, the oldest are deleted first |
| Show timestamps | Default ON. Each text gets a `── MM-DD hh:mm ──` heading. If OFF, texts are separated by one blank line |
| Draw a white border around the window | Default ON. Draws one white line along the edge of the window. Use it when the boundary with the background is hard to see |
| Window font size (x the narration's) | A multiple of the story text (default 1.0 = the same size as the game's text). Lower it only when you want more to be readable at once |
| Button text | Used only when you choose Text as the icon (default `記録` (Log)) |

You cannot play with the window open (until you close it, operation moves to the window).
If new text arrives while it is open, the window follows to the bottom only when you were reading at the very bottom.
A position where you are reading partway is not moved.

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| The icon does not appear | The `conversation log: keeping the last ...` line in `out\modloader.log`. If it is not there, the MOD is not installed |
| The window stays empty | The `loaded N entr(y/ies)` line in `out\conversation_log.log`. Either no text has scrolled by yet, or the world name has changed |
| The button does not come next to 113 | The `button placed by the ...` line in the same log. If it is not `beside 113`, 113's button was not found |
| Old text does not appear | The amount shown in the window has an upper limit (200,000 characters). The overflow is the older part, and it remains in `state\conversation_log\<world name>.jsonl` |

### `141_ui_free_input_echo`: Free input echo

The text you send inside a conversation, the game shows in the story text as one line, "protagonist name: text".
The text you send outside conversations (free actions, battles, explanations at a trial and so on) appears nowhere in the story text.
The GM's narration starts abruptly, so when you read back you cannot tell what you did.
This MOD adds the text you sent from the input box outside a conversation to the story text as one line, as it is.
It does not attach a name, so that it does not look like speech.

It adds only when the game accepted the send.
It does not add inside a conversation, in haggling at a shop, or for `Speak` (`発言する`) in battle (the game shows those itself, so there would be two lines).
Only in a conversation with a companion during a quest, the game does not show your own speech, so it is added in the same "protagonist name: text" form as ordinary conversations.
If `122_ui_conversation_log` is installed, the same line is kept in the read-back window.
The contents of the text sent and the way it is handed to the game do not change.

The record is `out\free_input_echo.log` (one line per send with the destination and whether it was shown; up to 300 lines).

#### When something goes wrong

| Symptom | What to do |
|---|---|
| The text you sent does not appear in the story text | Look at `out\free_input_echo.log`. `echoed` means it was shown. `send was not dispatched` means the game did not accept the send. If there is no line, the MOD is not applied (look at `modloader.log`) |
| Your speech or the text you sent appears on two lines | Tell us, with the destination name shown on that send's line in `out\free_input_echo.log` |

### `133_ui_area_difficulty`: Show the recommended level band on destinations

Adds the recommended level band of each area to the area names in the `Travel Elsewhere` (`他の土地へ行く`) list.

```text
陽光の砦            →  陽光の砦（Lv 21–30）
風鳴りの村          →  風鳴りの村（Lv 4–6）
```

The list without MODs shows only names, and the only way to learn about the next area is to go there and look at the board.
It changes only the display, does not change any numbers in play, and does not show a recommended destination.

The band is the area's quest difficulty from minimum to maximum, plus 1 (enemy level is difficulty + 1).
It reads the same quest list the game uses for shop lineups and enemy strength, so the value shown is the one after growth through `318_area_difficulty_growth`.

An unvisited town has no quests (the contents of a town are made on the first visit. GAME.md §2.9), so it is shown with an estimate mark, as `Est. 48–57`.
The difficulties of the 3 initial quests are drawn from a range decided by the town's slot (which number it is from the starting point), so that range is shown
(`SLOT_RANGES` in `runtime\mods\133_ui_area_difficulty\ui_area_difficulty.py`). After you visit, it changes to the actual value.
A town added later in the editor has no slot and is drawn from the whole range 1 to 76, so until you visit it shows `Unknown`.
For a town whose range was set in the "range per town" of `318_area_difficulty_growth`, the estimate comes from that range instead of the slot (so towns without a slot also get an estimate).

The same band is shown on the confirmation screens for traveling on foot and by carriage.
If the text contains the area's name, it is appended there, and if not, one line such as `(Sunlit Fortress recommended Lv: 21–30)` is added.

It only rewrites the button text, and the string that was pressed is returned to the original name before it is handed to the game. If you remove it, things return to the original.
It is on by default as an exception to the principle "the default is the value of the game without MODs" (the display only adds information. The same judgment as the carriage day count in `314_`).

| Setting | Meaning |
| --- | --- |
| Show the band | Default ON. If OFF, both the list and the confirmation screen stay as they were |
| Added to the difficulty to make a level | Default 1 (enemy level = difficulty + 1). With 0, the difficulty itself is shown |
| Button label | Default `{name}（適正Lv {band}）` (`{name} (Lv {band})` in the English display). `{name}` is the area name and `{band}` is the band |
| Band format | Default `{lv_min}〜{lv_max}`. `{min}` `{max}` (difficulty) and `{count}` (number of quests) can also be used |
| Band format when min equals max | Default `{lv_min}` |
| Band text when the area has no quests | Default `不明` (Unknown). If emptied, that area stays as its name |
| Estimate unvisited towns from their slot | Default ON. If OFF, unvisited towns show `Unknown` |
| Band format for estimates | Default `推定 {lv_min}〜{lv_max}` (`Est. {lv_min}–{lv_max}`) |
| Line added on the confirmation screen | Default `（{name}の適正Lv: {band}）` (`({name} recommended Lv: {band})`). Empty to not show it. `{label}` inserts the same display as the button |

#### When something goes wrong

| Symptom | Where to look |
| --- | --- |
| The band does not appear in the list | The `label:` line in `out\ui_area_difficulty.log`. If there is none, the list's buttons are not in the form `AreaMoveCofirmation` (the `no area for` / `leaving it alone` lines give the reason) |
| Everything is `Unknown` | `no band (0 quest(s))` in the same log. If `WARN get_quest_difficulties failed`, the game's function has changed. If `scanning world.quests instead`, it has fallen back to its own scan |
| The estimated band and the actual value after visiting differ | The range of the slot can change with the game version. Compare the `sample("range(lo, hi)")` line of `out\area_quest_difficulty.log` (`225_`) with `SLOT_RANGES` |
| The board's difficulty and the band do not match | The band is difficulty + 1 (the setting "Added to the difficulty to make a level"). With 0, it is the board's number itself |
| One extra line appears on the confirmation screen | When the game's text had no area name. Empty "Line added on the confirmation screen" |
| Pressing it does not go on to the travel confirmation screen | If a `choice text ... (our label, restored)` line appears, it could be restored to the original name. If not, look for an exception in `out\modloader.log` |

### `119_fix_crime_attribution`: Fix other people's crimes being attributed to the protagonist

Prevents the game from treating a crime committed by an NPC or a third party as the protagonist's crime.
The record is `out\crime_attribution_fix.log`.
It is built to prefer leaving a misjudgment in the log over mistaking a decision and erasing a real crime,
so it does nothing in scenes where it cannot be sure (so it can look as if it is not working).

It works both with a local LLM (llama.cpp) and when you connect to an external service with an API key.
The place it hooks is shared with `111_llm_prompt_replace`.
It rewrites the arrest description whether it has the wording from before or after the game's update.
When you play with the English display, it rewrites the game's English description.
In a turn where the marker for telling cases apart is not found in the LLM's reply, it does nothing and `marker_missing` is left in the log.
When it meets an arrest description whose marker does not match, it records `anchor_drift` once per sending path.

---

## Probes (2xx)

None of these change the game.
They are tools that measure causes and leave logs in `out\`.

They are not needed just to play, so they do not run by default.
Their `mod.json` says `"debug": true`,
and they appear in the list and are loaded only while debug mode (the `Run` menu) is on.
While it is off they are bundled but do nothing.

In this section, `223_probe_party_equipment` was contributed by MoririnJP.

| Folder | What it measures |
| --- | --- |
| `200_probe_bug_sites` | Measures unresolved crash sites every time, not only on failure |
| `201_probe_missing_attr` | Identifies the places that read the missing attribute of `FreeInputStart` |
| `202_probe_summarizers` | Measures the arguments of summarizers and facilitators to trace the source of the empty `Literal[]` |
| `203_probe_create_model` | Detects an empty `Literal[]` at the moment a pydantic model is created, and records it back to the caller |
| `204_probe_prompt_bloat` | Measures three prompt-bloat behaviors (EVENTLOG / DEDUP / sidecar launch), and for each local LLM request the prompt and output token counts and context length overflow. Each llama-server launch leaves one `SIDECAR launch` line, and the number of servers already alive before it (`alive_before`) shows multiple launches |
| `205_probe_player_events` | Identifies where to insert events triggered by the player's actions |
| `206_probe_quest_flow` | Identifies the path by which quests are accepted and how choice buttons are registered |
| `207_probe_battle_bgm` | Monitors the calls that play and stop BGM and the number of playing mixers (of which, the number of music tracks), to watch whether the battle BGM fix has regressed |
| `208_probe_item_detail` | Monitors the opacity going up and down on the item description box and measures why it remains after closing (dimensions are recorded only for the first few items) |
| `209_probe_free_facility` | Records the inside of the scene description engine (steps, the scope of flags, where programs come from) and measures whether MODs can use it |
| `210_probe_character_state` | Identifies the flag for an NPC's death, counts who refers to that NPC, and measures whether the NPC can be safely removed with the flag alone |
| `211_probe_text_speed` | Measures the per-character interval of the story text, `app.text_speed`, the frame rate, and the cost of rebuilding the label's texture |
| `212_probe_character_sheet` | Records the actual size and assembly of the player's character sheet and confirms where the values that can be placed on it (lawfulness, skills, traits) are |
| `213_probe_npc_memory` | Measures what the game itself remembers for each NPC (`memory`, `life_log`, `relationship`, `knowledge`), how that is put into the conversation prompt, and the amount of duplication inside the prompt (including the part injected by `311_`) |
| `214_probe_new_character` | Investigates the path by which a newly created character starts at level 60 with 0 experience. Records the values the creation screen passes, the level `Character.__init__` receives, the table in `scripts.functions`, and the caller (the game side or a MOD side) |
| `215_probe_event_roll` | Records the success judgments of mini-events during quests. Matches, one by one, the credibility the LLM returned with the referenced ability score, the probability the game wrote, the judgment result, and the ability scores, HP, stamina and injuries at that time. Also records, per caller, whether `Character.calculate_attribute` is called during the judgment process |
| `216_probe_llm_overlap` | Counts multiple sending of LLM requests inside the process (how much the queue waiting caused by `--parallel 1` of `127_` happens in real play). Local llama.cpp path only. From version 3, it also leaves the character count of the `chat` response, the reason it stopped and exceptions, one line each, and for runs over 60 seconds it also records the tail of the response (to see why quest generation takes 100 to 120 seconds, fails, and is resent by the game) |
| `217_probe_area_move` | Records the unmeasured parts of area travel: the wording during carriage travel, the number of days by carriage (the actual value against 90 on foot), the timing of collecting the carriage fare (whether money moves during the travel), and the behavior when you hold less than the fare. For verifying the premises of the fare replacement in `314_` |
| `218_probe_vacation` | Records the unmeasured parts of inn stays: the timing of collecting the inn fee (whether money moves before and after `VacationStartManager.execute`), the actual value of a room's `quality`, and how `period_months` (the number of months in `宿泊する(3ヵ月)`) is decided. Also records re-collection on consecutive stays and the path that advances the days. For verifying the premises of the fee replacement in `315_` |
| `219_probe_crash_log` | Monitors for regressions that break the game's own crash record. Previously, injection overwrote the game's `__main__.datetime`, and `make_crash_log` crashed with `AttributeError: module 'datetime' has no attribute 'now'`, so neither `crash_log.txt` nor sending ran (the cause was on our side, and it has been fixed). For each call that builds a record, it records the calling thread, the `title`, the length of the exception chain, `__main__.datetime` at that time, the caller's path, and whether a MOD is at the origin of the call (a wrapper that only calls `orig` is not counted), and also whether the later writing and sending ran. When it crashes, it also records the result of swapping `datetime` and having the original function build it again. The result of the retry is discarded and the original exception is raised again, so the game's behavior does not change |
| `220_probe_bounty_hunter` | Groundwork for writing a MOD (`316_`) that sends pursuers according to the lawfulness. Leaves, one line each, the actual arguments of the paths that start a battle, the difficulty the game's own guards receive, and the table of enemy strength (difficulty to level, ability scores and number of enemies). Also leaves in the same form the lawfulness and the waiting state at the 4 places where an encounter could occur, the signal that the screen returns to ordinary choices, and whether the two frames overlapped by the choice-drawing process (position, size, opacity) were moved |
| `221_probe_item_level` | Records who decides the level of an item. Targets are the two functions that derive a value from an area's quest difficulty and the actual value the callers pass as `tier`, the six conversions between difficulty, price and level, the tier passed for each shop item, and crafting's `ItemCraftManager.calculate_modification`. The paths that decide the value have been checked to the end (GAME.md §2.13.1.2 / §2.14.2). What remains is collecting counts to derive the formula for `tier` and the multiplier |
| `222_probe_battle_mechanics` | Records how the numbers in battle are made. Where the referee LLM's vocabulary (power, buffs, debuffs, status conditions. GAME.md §2.10.1) becomes numbers, it leaves, one line per move, `battle_action`, the damage and defense calculation of that move (with the caller) and the diff of everyone's attributes. The grid that records the attack-versus-defense curve has been completed, so it does not run by default (`GRID_REPEATS`). Groundwork for a MOD that rebuilds battles |
| `223_probe_party_equipment` | Observes the game's item popup and the entry points of `ItemEquipManager` / `ItemUnequipManager`, and measures whose `equipments` the game without MODs actually rewrites. Material for deciding whether `402_party_inventory_transfer` should keep writing NPC equipment directly |
| `224_probe_npc_carryover` | Measures from which point of loading NPCs can be put into the world. It looks at 4 points: before and after `load_game_new` / `start_game`, the first choices after loading, and injection time. It counts whether what is needed to make an NPC is in place (the world key, the `npcs` dict of the raw data, the numbering registry `index['npc']`, `generate_character`, `move_npc_to_facility`, and a guild or inn that is not a dungeon), and leaves `READY` / `NOT READY` for each point. It also records mismatches between the registry and the ids that actually exist on the same line |
| `225_probe_area_quest_difficulty` | Records who decides quest difficulty and how, when a town is visited for the first time. The actual value of `quest_difficulties` passed to `settlement_quest_generator` and its caller, the order of the path by which the town is made and `level_of_detail` before and after it, the `scripts.functions` functions called between the arrival move and `Find quests` (`クエストを探す`) (the same set of arguments only once), and `random.*`. Material for `133_ui_area_difficulty` to show a band for unvisited towns (VERIFICATION.md §3.49 #5. The result is in VERIFICATION_LOG.md §2.84) |
| `226_probe_item_consume` | Records what affects whom and by how much when a healing item is used. Targets are the item that was pressed and the actual value of `usable`, HP, stamina, cap, `status`, the item count and the text added before and after use, and the correspondence table of the pure functions that compute the healing amount. Material for `134_balance_item_effects` to decide whether to call the game's own function or write everything (the result is in GAME.md §2.13.2). The output is `out\item_consume.log` / `out\item_consume.jsonl` |
| `227_probe_shop_stock` | Records where an item you bought returns to the shop shelf. It is settled: the items on the shelf were different physical items that the game rebuilds from the template `config['goods']` every time the shop is opened (GAME.md §2.13.1.3. The countermeasure is `312_shop_restock`). It leaves the id, owner and caller of items born in the shop scene, and the change in inventory and money at each boundary of the shop path (only the diff). The birth of items outside shops is recorded only when `ITEM_SAMPLES` is set. From version 4, it also records when and where money moves on a purchase (for the purchase and theft inside the trade screen in `336_`). What it records is the caller of `buy_item` / `sell_item`, the text that appeared and disappeared on the screen after dropping an item and after a right-click while the trade screen is open (`画面 …: 出た=… 消えた=…`), the press of a newly appeared button and the money before and after (`押された: …`), and the item side and the parent of the game's popup on a right-click (`右クリック(…): popup=… 親=…`). The output is `out\shop_stock.log` / `out\shop_stock.jsonl` |
| `228_probe_area_move_reject` | Records what about a party member the area-move refusal (`area_move_rejector`) reads to decide. Only while `AreaMoveManager.execute` is running, it swaps the party member's `Character`, `relationship` and the roster for copies that record reads, and leaves them in `out\area_move_reject.log` in the order they were read (it puts them back when the run ends, and does not write to saves). Material for verifying `329_`, and settled (GAME.md §2.18 / VERIFICATION.md §3.56) |
| `229_probe_mod_npc` | Runs the loader's `modnpc` (NPCs held only by a MOD, and overlays on regular NPCs) through the real game. If you turn the `Keep a visitor present` setting (`来訪者を居させる`) ON, it builds one visitor with a string id, takes them around to the facility the player is in, and puts an overlay on the owner of the same facility (default OFF, and while OFF neither the visitor nor the overlay appears). It records, per `at` in `out\mod_npc.jsonl`, the placement into the facility, the common save hook, leaks into written saves (`leaked`), conversation, how it is put into the prompt, detail generation and portraits. What it wants to measure is that the visitor does not remain in the save and returns with its memory when reloaded. It does not touch battles and party joining (entering battle with skills and portrait empty crashes the game. VERIFICATION_LOG.md §2.40 / §2.42). The results are in VERIFICATION.md §3.59 and GAME.md §2.23 |
| `230_probe_image_generation` | Records the backend and the exit of image generation. Groundwork for moving image enhancement from DLL replacement to a loader MOD, measuring (1) whether only the selected method is imported, (2) whether there is a single exit of generation, and (3) when the checkpoint, TAESD and VAE are decided and whether they are rebuilt when the settings change. It sets flags in the upper layers (anime, photorealistic, img2img) and leaves the arguments at the lower exit. The method is not specified by name but obtained from `sys.modules` and an observer at the moment of import. The output is `out\image_generation.log` / `out\image_generation.jsonl`. The reading is settled (GAME.md §2.33, VERIFICATION_LOG.md §2.86), and the procedure on the writing side is in VERIFICATION.md §3.65 |
| `231_probe_training` | Records the calendar of training at facilities. Targets are the years offered and the price, when the price is collected, how many days advance in one year and at which step, the values passed from step to step, and the branches taken inside steps. Groundwork for putting the training calendar on the loader's `durations`. The main questions are settled (GAME.md §2.17, "Training flow"). What remains is whether the starting number of years changes with the facility or grade, and whether you can continue if you leave before graduating and come back. The output is `out\training.log` / `out\training.jsonl` |
| `232_probe_facility_choices` | Measures why `Leave` (`出る`) comes first only at inns. Each time you enter a facility, it leaves the type and order of `choices`, the order of the finished `app.buttons` and the hash setting in `out\facility_choices.log`. Settled (two launches). `choices` is a dict, and the cause was that the inn's `Stay` (`宿泊する`) is added after it from outside `choices`; the hash was unrelated (GAME.md §2.2. The fix is `135_fix_inn_button_order`) |
| `233_probe_colosseum` | Records colosseum matches. Groundwork for a MOD (`334_colosseum_custom`) that decides, by settings, the growth of opponent strength and the rewards. Treating one match as one interval, it leaves the money and date before and after, the reward text, how the opponent's rank and difficulty are passed, the facility's `config` and the path of how it ended. The rank formula is settled (`rank(n) = round(D * (9 + 4n) / 18)`. GAME.md §2.11). No randomness goes into the reward, but it is not decided by rank alone. What remains is the reward formula. The output is `out\colosseum.log` / `out\colosseum.jsonl` |
| `234_probe_busy_display` | Records the waiting display (the "…" in the choice frame). It lines up the game's standard "…" and the loader's `ui.Screen.busy_on` "…" on the same yardstick and looks for the source of the difference in appearance. Every 0.2 seconds it reads the frame's text and flags and writes only the items that changed when they changed (the first line of each injection has all items), and records drawing, rebuilding and background swaps with their callers. The dot animation is combined into one line per run. An interval shown by a MOD is matched by time against that MOD's `busy on` / `busy off` in its log. The output is `out\busy_display.log` / `out\busy_display.jsonl` |
| `235_probe_sound_effects` | Records sound effects. It hooks the exits that play sound (`SoundManager.play_sound` / `play_sound_from_src`) and, each time one plays, leaves the sound's name, whether it played inside an equipment entry point or a single battle move, and the calling MOD and the game-side caller. Used to confirm that `333_equipment_slots` was playing the equipment sound repeatedly, and settled (GAME.md §2.11, "Sound effects"). The output is `out\sound_effects.log` / `out\sound_effects.jsonl` |
| `236_probe_enemy_stats` | Records where the strength of enemies and allies comes from. This is groundwork for rebuilding `319_battle_tactics` around HP, attack, and defense. It keeps how enemy ability scores are generated (`kind: gen`), the values of everyone at the start of a battle (`kind: start`), and the judgment and raw score of each action (`kind: act`). When the setting "trial raw-score rolls" (default OFF) is ON, it calls only the game's raw-score function at the start of a battle and records the raw score against each opponent (`kind: dry`; the random state is restored before and after, and it stops if HP or a status ailment changes). Outcome: GAME.md §2.10.4. Output goes to `out\enemy_stats.log` / `out\enemy_stats.jsonl` |
| `237_probe_affinity` | Records when and by how much an NPC's affinity toward the player (`relationship.player.affinity`) changes. It compares affinity before and after a quest is cleared, a quest is abandoned, days advance, and a conversation ends (for quests and conversation ends it checks once more 15 seconds later), and keeps who changed and who was in the party (`kind: change` / `still` / `late`). It also records the arguments, return value, and callers of `document_emotion_scores_new`, which rebuilds the emotion text (`kind: emotion`). This is groundwork for deciding whether to build a MOD where affinity moves through conversation. Output goes to `out\affinity.log` / `out\affinity.jsonl` |
| `238_probe_prison` | Records the flow of arrest, trial, imprisonment, and release. It covers the routes by which the player gets caught, the values of the demanded and imposed sentences, the calendar advancing over one year of imprisonment, saving during imprisonment, and the location, party, money, items, and lawfulness before and after each stage. This is groundwork for the prison break in `336_crime_overhaul`. Output goes to `out\prison.log` / `out\prison.jsonl` |
| `239_probe_game_flags` | Records the game's seven "in the middle of ..." flags (`in_battle` / `in_boss_battle` / `in_colosseum_battle` / `in_conversation` / `in_free_input` / `in_action_in_conversation` / `in_shopping`). It covers who sets and clears each flag (the caller chain and location every time the value changes), which game functions read it (once per reader, the first time), the values after loading and before saving, and rewrites that bypass the attribute. This is groundwork for checking whether the flags are cleared as their names suggest. Output goes to `out\game_flags.log` / `out\game_flags.jsonl` |
| `240_probe_stamina` | Every time the stamina (`physical_integrity` / `max_physical_integrity`) or the fatigue flag (`exhausted`) of the protagonist or a party member changes, it records the caller chain and whether a quest or battle is in progress. Before and after a quest is taken, cleared, or abandoned, it lays out the quest difficulty and type, level, stamina, HP, per-part injuries, and the HP lost and recovered during the quest. This is groundwork for a MOD that varies the stamina lost on clearing by difficulty and hits taken. Output goes to `out\stamina.log` / `out\stamina.jsonl` |
| `241_probe_world_bulk` | During bulk world generation (main_026, World -> Bulk generation), records the number of remaining jobs per job type and the time of each job, split into time spent drawing images (GPU), CPU, and waiting (mainly the LLM). It also counts whether jobs flow one at a time and the time spent reordering and saving between jobs. When a run finishes (including an interruption), it prints a table per job type and an estimate of the time needed to run all the remaining jobs. This is groundwork for ways to speed up bulk generation. Output goes to `out\world_bulk.log` / `out\world_bulk.jsonl` |
| `242_probe_world_reads` | Records the places where the game pulled the raw world data during play (`app.world_dict`, the contents of `world_data.json`), by calling function and line, call chain, the scene and thread where it was first seen, and the count afterwards. It also counts the files read and written to disk through the encryption layer (such as `world_data.json.temp`), per name and chain. It only watches attribute reads by swapping the type of `app` for a derived class of the same name, and changes neither the dictionary nor any value. It cannot catch paths that carry the reference around without reading the attribute. This is groundwork for separating the reads that are needed (world and town generation) from the reads the save can cover (VERIFICATION.md §3.106). Output goes to `out\world_reads.log` / `out\world_reads.json` (every 30 seconds when the counts change, and when the game closes) |
| `243_probe_value_curves` | Records how the game's functions that build numbers from difficulty and item value behave above 76. Once per process after a save is loaded, it calls the original, unhooked functions for every value from 0 to 100 and keeps the curve, the point where the value last changes (`plateau_from`), and the first exception. The functions covered are reward, talent points, work reward, training experience, item price tier, weapon and healing values, NPC count, enemies per tier, skill usefulness, and clamping. Functions that draw random numbers run with a fixed seed per curve, and a curve identical to the previous run is condensed into one line (the full tables stay in `out\value_curves.curves.json`). It also records the reverse lookup from price to tier and item prices measured on a copy of the inventory (the random state is restored). During play, it keeps, with callers, the numeric functions called inside the entry point that creates items, the items that were built, and the times clamping cut a value. This is groundwork for a MOD that makes difficulty and item value above 76 also affect rewards and item strength (continues VERIFICATION.md §3.112). Output goes to `out\value_curves.log` / `out\value_curves.jsonl` |
| `244_probe_ability_reads` | Records where the game reads ability scores and when it rebuilds the values derived from them (attack, magic power, defense, max HP). It keeps the fields that changed before and after `update_ability_scores` / `update_max_hp` together with their callers, assignments to ability scores and to attack and similar values, the arguments and return of `calculate_attribute` (reduction from injury and exhaustion), and the charm passed to the impression calculation (alongside the charm adjustment added by the loader's integration API). Once per process at the start of a battle, it calls the original, unhooked raw-score calculation and `get_npc_defense` while restoring the random state, and compares the results when only attack, only `ability_scores`, or only `original_ability_scores` is changed (the changed value is restored immediately). This is groundwork for a loader integration API that adds ability-score adjustments at the place where the game reads them, and for moving `802_equipment_ability_bonus` onto it. Output goes to `out\ability_reads.log` / `out\ability_reads.jsonl` |
| `245_probe_shop_negotiation` | Records where the agreed price is written on an item and how long it stays when the player haggles on the shop trade screen. It keeps the text sent to `shopping_negotiator` and the returned `player_attempt`, plus the `買価` (Buy Price) / `売価` (Sell Price) of the shop and held items and the money that changed around `ShoppingNegotiateManager`. A haggled item is followed by id afterwards. If the price changes after the list is redrawn, the item detail is shown, a trade happens, the game is reattached, a save is made, or the screen is closed, it is written together with the MODs that currently set prices through the loader. This is groundwork for isolating the report that haggling has no effect once a price MOD is installed. Output goes to `out\shop_negotiation.log` / `out\shop_negotiation.jsonl` |
| `246_probe_charamake_traits` | Records where the character creation screen keeps traits and what the trait window is made of. It keeps the trait field of `StoryApp.character_vm` before and after a trait is created or deleted, random creation, and a preset load, the name, description, and cost text that `TraitPopup` receives together with its widget tree, the index of `TraitButton`, `TraitVM.to_dict`, and the arguments and return of `create_trait`. This is groundwork for showing the effects of `346_player_trait_effects` in the trait window on the creation screen. Output goes to `out\charamake_traits.log` |
| `247_probe_labor` | Records the flow of labor at the town office and illegal labor at the underground office. It covers where wages come from, the point at which the completion bonus is added, how quitting midway is handled, the calendar and money changes at each stage, whether the labor generation function is called, and saving during labor. Output goes to `out\labor.log` / `out\labor.jsonl` |
| `248_probe_medical` | Records what happens when treatment is received at a medical facility. It covers how many injuries are restored per body part, whether stamina, its maximum, the fatigue mark, and battle HP are restored, the calendar and money changes, the point at which the fee is decided, the sentences added to the life record, and saving during treatment. Output goes to `out\medical.log` / `out\medical.jsonl` |
| `249_probe_reinforcement` | Records what happens when equipment is reinforced at a blacksmith. It covers the growth of attack, defense, value, and rarity at each step, the step cap, what the price depends on, which item types can be reinforced, whether a party member's items can be reinforced, the return value of `calculate_modification`, and whether days advance and a save is made. Output goes to `out\reinforcement.log` / `out\reinforcement.jsonl` |
| `250_probe_craft` | Records what happens when crafting. It covers the materials and input text passed to the LLM, the whole reply (rarity, quality, type, by-products), the arguments and return value of `calculate_modification`, the conversion from price to value, the rarity and value of the crafted item and by-products, the items that disappeared, and whether days advance, money changes, and a save is made. Output goes to `out\craft.log` / `out\craft.jsonl` |
| `251_probe_language` | Records what language of text reaches MOD hooks. It covers the display language (`scripts.languages.language`, `app.language`, the world's `language`, `ui_setting.language` in config.json, and the font) at startup, when a language is chosen, when settings are saved, after a world is opened, and after returning to the title; the game's translation tables (`translate_dict` / `pattern_dict`) once after startup; the first input and output of `scripts.languages:tr`; the full text sent to the LLM and the share of Japanese characters per message (before and after other MODs rewrite it); and the wording and spec of choices after they are rebuilt. Output goes to `out\language_probe.log` / `out\language_tr.jsonl` / `out\language_prompts.jsonl` / `out\language_choices.jsonl`, plus the translation tables in `out\language_probe\` (`translate_dict.json` / `pattern_dict.json` / `other_tables.json`) and a summary of counts (`summary.json`) |

---

## Features (3xx)

In this section, `311_npc_profile_memory` was contributed by yoshinari/tomotomo-y (finished jointly with us). In this section, `314_area_move_custom`, `335_player_portrait_regenerate` are ours, and took in a proposal (PR) from MoririnJP. In this section, `322_battle_bgm` is ours, and took in a proposal (PR) from ANDO SUMMER.

### `300_event_facility_arrival`: NPCs start conversations at facilities

When you enter an inn or a shop, an NPC there may start a conversation with you.
It is a regular game conversation, so the portrait and the history are attached as usual.

| Setting | Meaning |
| --- | --- |
| Event style | A conversation starts (default) / one line is added to the scene description |
| Force one chance everywhere | If empty, the per-facility default is used. Set to `1.0` to always trigger (for checking that it works; the thinning by "Visits before the same facility may fire again" is applied first) |
| Visits before the same facility may fire again | After one trigger, how many more entries into that facility it stays quiet (default 2 = at most once in 3 visits). `0` rolls every time |
| Phrase it as the NPC approaching you | Default ON. When OFF, the first line is the same as when you start the conversation yourself |
| Ignored times before an NPC stops approaching | How many times you ended a conversation they started without saying a word (default 2). An NPC who reaches this number never speaks to you again in that world. `0` never stops them |
| Per-facility chance | Inn 0.50 / Guild 0.30 / General store 0.25 / Specialty shop 0.25 / Blacksmith 0.15 / Clinic 0.20 / Administrative office 0.25 / Underworld office 0.20. Setting `0` stops it from triggering at that type of facility |

> The chance is per entry into the facility.
> If you stop by the same inn many times, it rolls each time.
> It does not trigger on screens that are not the first screen of a facility, such as when a guard finds you on arrival.
> If you feel the same person talks to you too often, increase "Visits before the same facility may fire again".
> What is counted is visits to that facility, so stopping at another place in between does not advance the count.
> A visit is not counted when the event is called off before the NPC speaks, for example because you left the facility or opened the trade screen, so it rolls again the next time you enter.

> To silence an NPC, end the conversation with `Finish Conversation` (`会話を終了する`) without replying.
> A conversation closed by a MOD choice, such as a quest talk, counts as replied.
> By default, an NPC stops approaching you after 2 such times.
> Conversations you start yourself are unchanged; only events where the NPC starts the conversation are stopped.
> The counts are kept per world in `state/arrival_event/`, so they persist after you close the game.
> If you start a new protagonist in the same world, the previous protagonist's data moves to `state\_retired\` and the new protagonist starts from zero.
> To start over, delete that file.

> If another MOD that starts a conversation right after you arrive at a facility is installed, this MOD yields to it on the same arrival
> (the loader's integration API `arrivals`; `TECH.md` §3.3.7).
> A yielded visit is not counted in "Visits before the same facility may fire again", so it rolls again the next time you enter.
> It yields only when the style is "A conversation starts".
> The "one line is added to the scene description" style does not yield, because the line appears first together with the travel description.
> So on the same arrival, this line and a conversation started by another MOD (one where someone speaks to you as you arrive at a facility) may overlap.

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| An NPC's portrait does not disappear and follows you when you move | Talk to that NPC again and end the conversation normally with `Finish Conversation` |
| After one battle, NPCs no longer talk to you | Install `107_fix_battle_flag_stuck` and inject again |

#### LLM usage

- With the MOD enabled: 2 requests (the greeting and the summary; roughly 6,000 tokens in total) each time a character starts a conversation

### `301_quest_from_conversation`: Take quests from a conversation

If a quest posted by the person you are talking to is on this town's board, `Take a quest` (`依頼を受ける`) appears during the conversation.
If that person has no quest, it does not appear.
You can also have a quest made from what was just discussed; after it is made, `Take a quest` appears for that person.

The quest list opened from a conversation shows only that person's quests and `Cancel` (`やめる`).
The game's own `Find quests` button (`クエストを探す`) and buttons that other MODs added to the board do not appear (this is a screen for taking a quest as part of the conversation,
so starting a fresh search for local quests there would not fit).
When you open the guild's `Quest Board` (`クエスト掲示板`) normally, everything appears as before.

When you finish a quest, the conversation with the client is told about it (version 2).
Without this MOD, if you talk to the client after clearing the quest, you are told
"you haven't set out yet?"
None of the four fields passed into every conversation holds the outcome of the quest,
so on the NPC's side time has stopped at the moment the quest was requested.
Only quests that this person gave you are passed on, with the same filtering as above.
For the underground jobs and the escape from the execution ground of `336_crime_overhaul`, the office owner and the guide act as the client.
It also tells them that the reward has already been received and no procedure is needed, so if you say you have finished, they accept it as such.
Normally it does not make them bring the matter up themselves.
They merely stop saying things that contradict what happened; whether it comes up is left to the flow of the conversation.
Only the first time you talk to that client after returning from a finished quest, the client is more likely to mention the outcome.

The date does not advance during a quest, so a person you talked to before setting out treats that conversation as if it had just ended.
Only to a person you were talking to that day, at the first line, it tells them that you left for a while and came back.
It does not say what you were doing, so unrelated people never learn the contents of the quest.
This sentence disappears when you finish talking or when the date changes.

For many of the quests the game makes, the client's name is not tied to a real person.
When you finish such a quest, the residents of that town also learn of it as a rumor.
The residents speak of it not as the client but as a quest the protagonist finished in this town.
For underground jobs and the escape from the execution ground, who did it is not known, and it becomes a rumor that something like that apparently happened.
The rumor is not told to party members who are with you.

NPCs who have become party members are excluded from clients (default).
If a party member were to give you a quest, at the moment you took it that person would already be standing next to you.
Since it would look as if the client had come along to the site,
neither `Take a quest` nor `Make a quest from this talk` (`この話から依頼を作る`) is shown while they are in the party.
These two are also not shown for a person that another MOD is temporarily showing (someone that MOD has decided cannot be a client) (version 12).
Once they leave the party and you talk to them again, they appear as before.

While the protagonist is confined (a conversation inside a cell, for example), neither is shown either.
This is because taking a quest would let you out of the cell.
Whether the protagonist is confined is put by the MOD that does the confining into the loader's integration API `confinement` (`TECH.md` §3.3.13).

Which quest was given by whom is recorded in `state\quest_clients.json`, kept separately for each pair of world and protagonist (version 5).
If you recreate the protagonist in the same world, the quest origins of the previous protagonist are not carried over.
They are not carried over even when you recreate one with the same name (the previous protagonist's data moves to `state\_retired\`).
The per-world records up to version 4 are moved over as belonging to the protagonist who next plays that world.
If the world has also been played with a different protagonist, whose it is cannot be told, so it is not moved.

| Setting | Meaning |
| --- | --- |
| List only this NPC's quests | Default ON. When OFF, the list opened from a conversation shows all of the town's quests, and `Take a quest` appears even if the person has no quest |
| Offer "make a quest from this talk" | Default ON |
| Conversation turns used to generate | Default 12. The more turns, the more the flow of the talk is reflected, but generation takes longer |
| Moves the transcript is remembered | Default 3. With `0`, a quest can no longer be made once you leave the conversation |
| Party members cannot give quests | Default ON. In a conversation with a party member, neither `Take a quest` nor `Make a quest from this talk` is shown. When OFF, you can take quests from party members too |
| Use the client's remembered persona | Default ON. Adds the persona remembered by `311_npc_profile_memory` (NPC conversation memory) so that the client's way of speaking resembles that person. Nothing happens if that MOD is not installed |
| Tell the client their quest is done | Default ON. If you have cleared a quest that person gave you, the conversation is told that fact. When OFF, you are told "you haven't set out yet?" even if the quest is cleared |
| Completed quests mentioned | Default 3. Counted from the newest. Even with `0`, it is not told |
| Tell townsfolk about quests finished in their town | Default ON. Even for quests without a client, people of that town know of them as rumors. Underground jobs become rumors that hide who did them |
| Tell people you spoke to before a quest that you were away | Default ON. Told only to the person you were talking to that day. The contents of the quest are not told. When OFF, a conversation from before you set out stays as if it had just ended |
| Town rumors mentioned | Default 3. Counted from the newest, with regular quests and underground jobs counted separately. Even with `0`, it is not told |

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| `Take a quest` does not appear in a conversation | That person has no quest on this town's board. `out\quest_offer.log` shows `has no quest on the board here` after `no offer:`. You can make a quest with `Make a quest from this talk` in the conversation. To always show it, turn "List only this NPC's quests" OFF |
| `Find quests` does not appear in the list opened from a conversation | By design. It is a screen for taking quests from a conversation, so it is narrowed to the quests and `Cancel`. It appears if you open the guild's board |
| I saved during a conversation with a party member, and after loading, `Take a quest` and `Make a quest from this talk` appear for the party member | Fixed in versions 3 and 6. While loading, the characters and the roster are not complete yet, so the person cannot be recognized as a party member. From version 6, neither is shown until they are complete (`the characters are not loaded yet`), and once they are complete and the choices are rebuilt, they are shown only if the person is not a party member |
| After loading a save made during a conversation, `Make a quest from this talk` shows the name of another person I talked to before | Fixed in version 5. A conversation resumed by loading does not go through the start processing, so the partner was looked up from the record of the previous conversation. Now it is looked up from the conversation partner on screen, and during a conversation it does not fall back to the previous one |
| The client's persona does not seem to be reflected | The `inject:` line in `out\quest_offer.log` shows `persona=N chars`. If it is `0`, there is no record yet, or `311_` is not installed |
| I cleared the quest but was told "you haven't set out yet?" | Look at the `starter:` / `facilitator:` lines in `out\quest_offer.log` (whether it was the first line or a later input). If it says `no completed quest for`, that quest is not in `state\quest_clients.json`, or the quest status has not become completed yet. For a quest whose client name is not a real person, it is told to the townsfolk as a rumor, not to a client. If `+N chars into profile` appears, it was passed on, so the model is going with the older memory |
| A quest given by someone else is treated as finished too | The client's name is the same as that NPC's. This can happen because the client names of the game's built-in quests are not tied to real NPCs. Turning "Tell the client their quest is done" OFF stops it |

#### LLM usage

- Setting "Offer "make a quest from this talk"": 1 request (roughly 7,000 tokens) each time you press the button
- Setting "Tell the client their quest is done": about 100 more tokens per finished quest for every reply from that client
- Setting "Tell townsfolk about quests finished in their town": up to about 500 more tokens for every reply from the townsfolk

### `302_leave_party_in_conversation`: Part ways with party members in conversation

> Disabled because `348_party_departure` merged it.
> It is loaded only in debug mode (README, "Debug mode").
> The "Part ways in conversation" function of 348 shows the same choice (the DOC.md of 348). The value of "Send the ex-member back to where they were hired" is carried over to 348's "Leave departed companions where you can visit them".

A party member who would normally leave only through death or quest disbandment can be removed from a conversation with `Part ways here` (`ここで別れる`).
The person who left stays at the place where they were hired (the current town's guild if you crossed lands).

| Setting | Meaning |
| --- | --- |
| Send the ex-member back to where they were hired | Default ON. When OFF, it is left to the game |

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| The button to part ways does not appear | It does not appear when you have no party members. Hire an NPC first |
| Choosing `Part ways here` does not part ways | Return to a place with people (such as a town). You cannot part ways in a dungeon |
| I saved during a conversation with a party member, and after loading, `Part ways here` is missing and a quest choice appears | Fixed in version 2. At the time the game builds the choices during loading, the roster is only `['player']`, so the person is not recognized as a party member. The choices are rebuilt after the roster is restored (the loader's integration API `choices`; `TECH.md` §3.3.14). `choices: after load: refreshed` appears in `out\modloader.log`. The text of the on-screen button is updated together (`via hud.update_button_texts`) |

### `303_quest_end_party_to_guild`: Leave disbanded party members at the town's guild

> Disabled because `348_party_departure` merged it.
> It is loaded only in debug mode (README, "Debug mode").
> The "Leave departed companions where you can visit them" function of 348 does the same thing (the DOC.md of 348). The setting values and the on/off state are carried over to 348.

When a quest is cleared, the game normally sends companions back to the town where they were hired,
so this MOD changes it to leave them at the guild of the town you are in now.
You can go and see them when you want to form a party again.

| Setting | Meaning |
| --- | --- |
| Announce where they stay | Default ON |
| Also on quest retire | Default OFF |

### `304_quest_end_keep_party`: Do not disband the party when a quest is cleared

> Disabled because `348_party_departure` merged it.
> It is loaded only in debug mode (README, "Debug mode").
> The "Do not disband when a quest ends" function of 348 does the same thing (the DOC.md of 348). The setting values and the on/off state are carried over to 348.

The party is not disbanded when a quest ends.
Companions keep accompanying you (since you no longer need to hire them again,
the game balance changes deliberately).
To remove just one person, use `Part ways here` in the conversation (`302`).

| Setting | Meaning |
| --- | --- |
| Text shown when disband is blocked | Default "{name} stayed in the party and will keep traveling with you." (`{name}` becomes the companion's name) |
| Also block disband on quest retire | Default OFF |

To go back to disbanding, uncheck this MOD in the MOD list window, save, and
inject again (only `303`, "leave them at the guild of the town you are in now", remains in effect).
If you also uncheck `303`, it returns to the game's original behavior (return to the town where they were hired).

### `348_party_departure`: Party stays after quests; part ways in conversation

In the unmodded game, a companion disbands every time you clear a quest and goes back to where you hired them, and otherwise leaves the party only by dying.
This MOD changes three things about how companions leave.

| Feature | What changes |
| --- | --- |
| Keep the party after a quest | Even when you clear a quest, the companions keep traveling with you. A note that they stayed appears in place of the leaving text |
| Part ways in conversation | "Part ways here" (`ここで別れる`) appears in a conversation with a companion. After a confirmation, the conversation closes and then you part ways |
| Leave former members where you can find them | If you part ways in the land where you hired them, they stay at the place where you hired them. If you part ways in another land, they stay at the guild of the current town |

You no longer need to hire them again, so the game balance that assumed disbanding changes.
To remove just one companion, use "Part ways here" in conversation.

These used to be separate MODs (`302_leave_party_in_conversation`, `303_quest_end_party_to_guild` and `304_quest_end_keep_party`).
Their setting values and on/off states carry over to this MOD.

#### Settings

| Setting | Meaning |
| --- | --- |
| Keep the party after a quest (`依頼が終わっても解散しない`) | Default ON |
| Part ways in conversation (`会話から仲間と別れられる`) | Default ON |
| Leave former members where you can find them (`別れた仲間を会いに行ける場所に残す`) | Default ON. When OFF, they go back to where you hired them (as in the game). It applies both to parting ways in conversation and to disbanding after a quest |
| Also on quest retire (`依頼の放棄でも同じ扱いにする`) | Default OFF. When ON, the "do not disband" and "leave where you can meet them" above also apply when you abandon a quest |
| Announce where they stay after a quest (`依頼の解散で行き先を本文に出す`) | Default ON. `{name} will stay at {place}.` (`（名前）は（施設）に留まることになった。`) |
| Text shown when disband is blocked (`解散を止めたときに出す文`) | Default `{name}はパーティに残り、引き続き行動を共にすることになった。` (`{name}` stays in the party and will keep traveling with you.) (`{name}` becomes the companion's name) |

With "Keep the party after a quest" OFF and "Leave former members where you can find them" ON, they disband every time you clear a quest, and the companions stay at the guild of that town (at the place where you hired them, if it is the land where you hired them).
With both OFF, it is the same as the game (they go back to where you hired them).

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| "Part ways here" does not appear | It appears only in a conversation with a companion. It does not appear during battle or in the middle of a quest |
| Choosing "Part ways here" does not part you | Go back to a place with people (such as a town) first. You cannot part ways in a land with no facility to leave them at, such as a dungeon |
| A companion does not leave even when you clear a quest | That is the effect of "Keep the party after a quest". To let them go, turn it OFF in the settings or part ways in conversation |
| You do not know where a companion who left is | If you parted ways in another land, they are at "Talk to adventurers" (`冒険者達と話す`) in that town's guild. The record is in `out\party_leave.log` |

### `306_party_train_exp`: Party members grow from inn training too

When you spend months on training at an inn and gain experience, the party members with you gain the same amount.
After the protagonist's experience gain is shown, a line such as "... spent the same time training and gained experience." is shown,
and if a level is gained, that is shown too.
Training taught mainly at a facility is treated the same way.

| Setting | Meaning |
| --- | --- |
| Share exp from training at the inn | Default ON |
| Share exp from training at a facility | Default ON. When OFF, only inn training counts |
| Share exp from resting too | Default OFF (resting is not training) |
| Share ratio | Default 1.0 (the same points as the protagonist). `0.5` gives half |
| Announce companion level-ups | Default ON |
| Announce the exp gain as well | Default ON. One line is shown even on occasions when no level is gained (at high levels, one training session does not raise the level) |

#### Troubleshooting

| Symptom | What to do |
|---|---|
| Training gives no experience to party members | Nothing is shared unless a party member is with you (hire one first). If one is with you and nothing is shared, look at `out\party_train_exp.log`. If `shared 0 gain(s)` and `WARN` appear, the game handed out the experience by another route that time |

### `307_area_move_dungeon`: Add a third way to travel, "Take the dangerous road"

When you move to another land, `Take the dangerous road` (`危険な道を行く`) appears alongside on foot and carriage.
If you choose it, a quest set on the road connecting the two lands is created on the spot,
and the usual quest-taking screen opens.
If you complete it, you arrive at the destination; if you abandon it, you stay at the starting point (the travel itself fails).

The road's difficulty is drawn from between the origin and the destination.
Going from a safe village to a dangerous land gives something in the middle,
and going to a similar neighboring town gives an easy road.

The final area move takes 14 days (the same as a carriage).
The quest on the road does not advance days by itself.
You avoid waiting 3 months on foot and do not need the carriage's 1000G, but in exchange you have to fight on the road.

After you complete it and press `Return` (`帰還する`),
you move to the destination right after receiving the reward (you do not need to walk through the original town again).
Generating the quest on the road can take a few minutes.

You cannot go if your stamina is below one third.
"You don't have the stamina for this road right now." is shown,
and no dungeon is made (rest at an inn).

At the end of the quest description, the following line is added after the text written by the LLM.
Even if you look at a road left on the board later, you can tell it is a travel quest.

```text
Note: Clearing this quest will move you to "Golden Desert".
```

When the link to the travel is cut (you took another quest, traveled normally, chose a road again, or abandoned it),
this sentence also disappears and it goes back to being an ordinary quest.
The text written by the LLM remains.

| Setting | Meaning |
| --- | --- |
| How the road's difficulty is picked | Default "drawn from between the origin and the destination". "Match the destination" and "The higher of the two" can also be chosen |
| Difficulty offset | Default 0. Add to it to make the road heavier than a normal quest |
| Days the road takes | Default 14 (the same as a carriage). This becomes the number of days the area move takes (not a cap). The quest on the road does not advance days. With 0, no days pass |
| How the last leg is travelled | Default "On foot" (no money needed; the days are those of the setting above). With "Carriage", it costs 1000G |
| Refuse below this much stamina | Default 33 (= one third). Below this, "You don't have the stamina for this road right now." is shown and you cannot take the road. With 0, stamina is not checked |
| Note the destination in the summary | Default ON. Adds "Note: Clearing this quest will move you to ..." at the end of the quest description |
| Hide the long-journey line | Default ON. Stops "You set out on foot. It's going to be a long journey..." from appearing for the move after completing the road (normal on-foot and carriage moves are unchanged) |
| Show the road's difficulty | Default ON. Shows "Danger: 6 / Days: 14" |

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| I completed it but did not arrive at the destination | You move right after pressing `Return` and the reward appears. If you do not move, check whether `out\road_travel.log` has a `cleared:` line (if not, it was not recognized as that road's quest) |
| I reinstalled the MOD right after choosing a road | The road continues across a reinstall (the record is in `state\road_travel.json`). If you have been progressing the quest on the road, it is picked up again the next time the screen changes (`armed: the game is running quest ...`) |
| The quest of a road I stopped taking remains on the board | It is registered in the world at the time it is generated, so it remains. The destination is written in the quest description, so if you take it later, completing it moves you. However, if you leave that place (take another quest, travel normally, or choose a road again), the link to the travel is cut, the sentence in the description also disappears, and it becomes an ordinary quest |
| I restarted the game and can no longer arrive | The record of the road is kept in `state\road_travel.json`, so if you have not deleted it, you can arrive from where you left off |
| I started with a new protagonist and the road disappeared | The previous protagonist's road is not carried over. When you start a new protagonist, that world's road record moves to `state\_retired\` |
| The days advance beyond the limit | Check whether `days:` lines appear in `out\road_travel.log`. If not a single line appears, the day advance of the game you are using does not pass through `elapse_days` (`WARN arrived: elapse_days was never seen` appears). In that case, setting "How the last leg is travelled" to Carriage makes you arrive in 14 days |

#### LLM usage

- With the MOD enabled: 1 request (roughly 7,000 tokens) each time a journey quest is made

### `308_battle_damage_display`: Battle damage display

After the battle narration, the HP that actually changed in that one action is shown.
The damage you or your allies dealt to enemies and the damage enemies dealt to you or your allies are shown the same way, as numbers.

```text
Test Player swung the sword through and tore open the scout's side.
23 damage to Goblin Scout (HP 11/34)
Test Player took 8 damage (HP 52/60)
```

For increases and decreases caused by poison or status ailments (those that `319_battle_tactics` applies),
the cause of the damage is attached. Even when a number appears with no connection to the narration, you can tell why.
It hooks outside `319_battle_tactics` (version 4) and counts from the value after 319 has raised the enemy's HP at the start of the battle.
If it hooked inside, the raised amount would show up as "healing" in the first report.

```text
<name> took 29 damage from <status ailment> (HP 1498/1560)
```

It also shows when a buff or debuff (status ailment) is applied or wears off.
The parentheses after the name hold the effect, and it appears in the same form whether the referee or `319_battle_tactics` applied it.

```text
Goblin Scout gained Weakened Strength (reduces damage dealt)
Goblin Scout's Weakened Strength wore off
```

When several enemies share a name, each line uses the numbered name shown in the enemy panel (such as `Rat-Dog2`).

For the finishing blow, "defeated" is shown instead of the remaining HP.

```text
11 damage to Goblin Scout (defeated)
```

If you want a symbol at the start of each line, you can choose one in the settings (by default none is added).

```text
● 23 damage to Goblin Scout (HP 11/34)
```

Damage over time such as poison and healing are shown by the same mechanism (it measures how much HP moved,
so the reason it moved does not matter).
It changes nothing on the game's side.
It reads only HP and status ailments, and the only thing it writes is these few lines on the screen.

| Setting | Meaning |
| --- | --- |
| Prefix for each line | Default "none". Choose from `- * > ・ → ※ ● ◆ ■ ★` (the symbol and a half-width space are added at the start of each line). Platform-dependent characters are not among the candidates, so none of them garbles |
| Show damage dealt to enemies | Default ON |
| Show damage taken by you and your party | Default ON |
| Show healing too | Default ON. One line is also shown when HP increases |
| Append the remaining HP | Default ON. The ` (HP 11/34)` part |
| Show body damage as well | Default OFF. It is a number separate from HP and tends to get in the way normally |
| Show status effects gained and lost | Default ON. Shown in the form "name (effect)" |
| Hide changes smaller than this | Default 1. With 0, fractional changes below 1 are shown too (no line is shown for someone with no change) |

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| No numbers appear in battle | Look at `out\battle_damage.log`. If there is not even a `battle start:` line, the entry point of battle is different in your version of the game. If the line is there but no numbers appear, the way HP is held is different, so please report it with this log attached |
| The remaining HP shows as "11" instead of "11/34" | In your version of the game, the name of max HP is different. The damage numbers themselves are correct |
| The numbers appear before the narration | The position where they are shown does not match your version of the game. Please report it with the log attached in the same way |

### `309_office_pardon`: Pay a fine at the town office to clear your bounty

> Disabled because `336_crime_overhaul` merged it.
> It is loaded only in debug mode (README, "Debug mode").
> The "Clear bounty at the office" function of 336 shows the same choice (the DOC.md of 336). The setting values are carried over to the `PARDON_*` settings of 336.

If you are wanted in that land (lawfulness below 0),
the town office's choices include `Pay the fine and clear the bounty` (`罰金を納めて手配を解く`).
When you press it, it shows the amount and asks for confirmation, and if you pay, the lawfulness returns to the normal value (10).

```text
[Office]  Browse jobs / Issue citizenship / Pay the fine and clear the bounty (10,000G) / Leave / Talk
                                              ↓
                        Pay 10,000 Gold / Never mind
                                              ↓
                        Money -10,000 / The bounty in this land was cancelled
```

It handles only the bounty in the area you are currently in.
Bounties are attached separately to each land, so you pay for another land's bounty at that land's office.

The fine is 1000 Gold per lawfulness (default).
At lawfulness 3, it is 3,000 Gold.
If you do not have enough money, nothing happens (money and lawfulness do not change).

| Setting | Meaning |
| --- | --- |
| Fine per wanted point | Default 1000. With 0, the bounty is cleared for free |
| Wanted below this lawfulness | Default 0 (a criminal if the lawfulness is below 0). The fine is decided by the difference from this value |
| Lawfulness after paying | Default 10 (the game's normal value). Entering a value lower than the current one does not lower it. If you enter a value lower than "Wanted below this lawfulness", it is raised back to that so that the bounty is cleared |
| Mention the bounty on arrival | Default ON. One line is shown only while you are wanted |

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| The choice does not appear when I enter the office | It does not appear if you are not wanted in that land (lawfulness 0 or above). If it does not appear even though you should be wanted, look at `out\office_pardon.log`. If there is not a single `offer:` line, the way the lawfulness is held is different in your version of the game, so please report it with this log attached |
| It does not appear during a conversation | It is not shown during conversations, battles, or shopping. It appears once the conversation ends |
| I paid, but it was back to the previous state when I played next | The game was closed before it saved. The fine was undone along with it, so you lose nothing (this MOD does not write saves) |
| A bounty in another land does not disappear | By design. Bounties are per land and can be cleared only at that land's office |

### `311_npc_profile_memory`: NPCs remember the content of conversations

Every conversation turn, a background LLM updates two records.

- Persona: what kind of person the NPC is (personality, tastes, background, goals)
- Record about you: you as seen from
  that NPC (how they address you, the feelings they hold, promises made, loans and debts)

Both are included every time in the game's profile field in later conversations,
so replies take what was said before into account.
They are split in two because,
if combined into one, things like "promised" get swallowed by the persona at each summary and are the first to disappear.

It does not remember a synopsis of events (v3).
The game itself remembers the course of conversations and includes it in every later conversation with the same person (`GAME.md`
§2.25).
If this MOD retold it too, the same content would line up two or three times in the prompt.
So what it remembers is limited to
what the conversation revealed as "things that persist as part of the persona" (personality, tastes, background, relationships, promises).
It does not keep what that person said on the spot about how to report a quest, how to receive the reward, or the procedure after a quest.
If it were kept as is, the person would keep asking for the same procedure even after the quest was settled.

It notices that days have jumped (v5).
Sleeping at an inn can advance several months, but with the game as it is, the next conversation starts as if it continued from a few seconds ago.
This MOD records the in-game day of the previous conversation and attaches "how many days have passed" to the next conversation.
However, it does not become "it's been a while" every time.
It is passed together with a caveat that,
while you stay in the same land, they should have been seeing you daily
(whether you were actually away is judged from the stay history that the game itself provides).

Facts once remembered are hard to forget (v4).
The persona is rewritten at every conversation,
so left as is, details (amounts, conditions of promises, proper nouns) drop out little by little during consolidation.
So the record of discovered facts (the fourth in the table below) is fed back into the next extraction,
and if something is missing from the persona, it is made to write it back.
It is fed back only at extraction time, so the conversation itself does not get heavier.

| Setting | Meaning |
| --- | --- |
| Recent exchanges fed to the extractor | Default 8. Raising it reduces what is missed, but extraction becomes slower |
| Target extra profile length | Default 1200. A guideline for the extraction LLM to fit its summary in. It is not cut when saved or injected |
| Also record how the NPC sees you | Default ON. When OFF, only the persona remains |
| Tell the NPC how long since you last talked | Default ON. Even if days jump because of lodging and the like, they no longer speak as if continuing the immediately previous conversation. Since they are assumed to see you daily while you are in the same land, it does not become "it's been a while" every time. The number of days is conveyed in rough terms such as `Several months ago` (`数か月前`) or "more than a year ago", and they are not made to state exact days |
| Discovered facts kept per person | Default 200. The only record that grows by appending rather than rewriting. It is fed back into the next extraction so that facts that disappeared from the persona in summarization are written back (it is not included in the conversation prompt). With 0, none are kept |

What it remembers goes not into the save but into `state\npc_profiles\<world name>.json`.
The game erases NPC memory when you start a new protagonist, so this MOD's records also move to `state\_retired\` at the same time, and you start from a first meeting with the new protagonist.
If you delete this distribution folder, the memory is deleted too.
Each person is stored in the following form.

```json
{ "<NPC id>": { "name": "Name", "updated": "Update time",
                 "profile": "Persona", "about_player": "Record about you",
                 "facts": [{"at": "Time", "text": "Discovered fact"}],
                 "day": 594 } }
```

`day` is the in-game day (elapsed days of the world) of the last conversation.
"How long ago you last talked" at the next conversation is derived from it.

If `301_quest_from_conversation` (take quests from a conversation) is installed together,
it reads this record and matches the client's way of speaking to the persona.
Each works with only one of them installed.

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| It never remembers anything | `out\npc_profile.log`. If it says `send_request_with_no_structure unavailable`, you have not had a conversation yet, so the inference component is not loaded (check after one conversation) |
| What it remembers is off the mark | The `updated:` line in the same log shows how many characters it went from and to. If `extract: nothing to change` continues, the extraction LLM is answering "no new information" |
| A persona from another world appears | Worlds are told apart by name. If you change a world name with a data editing tool, it is treated as a different world. The log shows `no profiles for world ...` followed by the list of world names in `state\npc_profiles\` |
| It remembers something I have no recollection of | That person's `facts` keep when it was supposedly learned. If you delete that person's entry from `state\npc_profiles\<world name>.json`, they forget it |
| The game crashed while writing | The memory is not lost. The output is made alongside and then swapped in, so if it crashed, the content up to the previous time remains. If a file ending in `.writing` is left over, you can delete it |

#### LLM usage

- With the MOD enabled: 1 request (roughly 3,000 tokens) each time you speak in a conversation
- Setting "Recent exchanges fed to the extractor": the higher the number, the longer each extraction request
- Setting "Target extra profile length": the higher the number, the more is sent for every reply (up to roughly 1,500 tokens at 1,200)

### `312_shop_restock`: Update shop stock as days pass

What lines up on the trade screen is exactly the goods the shop's owner holds.
The game has no mechanism to swap them out, so

- the lineup stays as it was when first opened
- the goods you sold are piled onto the owner's inventory,
  and once all 24 slots are filled you can no longer sell anything more to that shop

When a shop is opened after a set number of in-game days have passed, this MOD
swaps out the owner's inventory.
The game itself makes the goods, so prices and the tendency of the lineup are as usual.

#### Stopping bought goods from being remade on the spot

The game without this MOD makes one new item to replace a sold one and puts it back on the shelf each time you open a shop.
What comes back is food, drinks, medicine, potions, and tools; weapons, armor, and accessories do not come back.
Because of this, only healing items never run out, and if you raise the healing amount with `134_balance_item_effects`, you are effectively immortal.

By default this MOD stops that.
What it stops is only this: "of the goods added during that visit, those that are in the original lineup are removed before the screen appears".
Goods that the game newly makes at each trade (weapons, armor, and the like that are not in the original lineup) line up on the shelf, so the lineup changes each time you visit.
It does not touch the facility's lineup template, and the remake on the day of a swap works as before.

| Setting | Meaning |
| --- | --- |
| Days between restocks | Default 30 (in-game days). A shop for which this many days have passed since the last swap is swapped the next time it is opened |
| Restock on the first visit | Default OFF. When OFF, a shop opened for the first time only records the date and keeps the original lineup |
| Keep sold-out goods sold out | Default ON. When OFF, it is the same as the game without this MOD (you can buy the same healing item any number of times). Even in a shop swapped to a new lineup, the consumables and tools of the original lineup mix in from the next visit |
| Generate new goods on restock | Default ON. A whole new lineup is made with the game's LLM generation. One swap calls the LLM once. When OFF, goods are remade with the same item names as the original lineup |

In a swap, a whole new lineup is made with the LLM (default ON).
Items different from before line up, including weapons and armor.
What is sent to the LLM is the names and descriptions of the shop and the land, the value of the original lineup, and the previous item names (no duplicates),
and the goods that come back are put on the shelf through the game's generation entry point (images, prices, and effects as usual).
While waiting for the LLM, the same waiting display as the game (an animation of dots) is shown, and choices and free input are blocked.
When OFF (or when the LLM returned nothing), goods are remade with the same item names as the original lineup.
When the LLM returns fewer goods than requested, only the missing number is filled with goods from the original lineup.
When the game refills a shop it emptied, it does not make equipment, so this MOD fills that part by calling the game's generation.

If `340_shop_lineup` is installed, a swap also builds the lineup by the tendency of each shop type (blacksmiths get weapons and armor, inns get dishes, drinks, alcohol, and so on).
If you have stopped weapons and armor at inns and clinics in the settings of 340, they are not made at a swap either, and they are not remade even if they were in the original lineup.
If it is not installed, weapons and armor are included, as in the game.

The goods you sold also disappear at a swap.
If you intend to sell back (buy again), buy it back before the swap day passes.

The date of the last swap goes not into the save but into `state\shop_restock\<world name x protagonist name>.json`.
If you delete it, the next visit goes back to being treated as the "first" (the lineup stays as is).
When you recreate the protagonist in the same world, the shop records also start from the beginning.
A record made by an earlier version with only the world name (`<world name>.json`) is moved, when found, as belonging to the protagonist currently playing, and the original file is deleted.
If that world has a record of another protagonist's playthrough, it might have been that protagonist's record, so it is not moved (`TECH.md` §5.4).

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| It never swaps | `out\shop_restock.log`. If `not due:`, not enough days have passed yet (`day=` is today, `last=` is the day of the last swap). If there is only `first visit:`, that shop has only recorded its reference date |
| The shop became empty | `WARN not refilled:` in the same log. This is the case where the game did not refill the empty inventory; the goods are written back on the spot, and from then on this MOD does not empty it. Open it again and the original lineup is there |
| The same item names line up even after a swap | The `mod_shop_restock:` line in `out\shop_restock.log` (the LLM's response) and `new stock:`. If `WARN new stock:`, the LLM is not returning structured output (common when a local model does not honor json_schema) |
| The lineup shrinks even after a swap | Check whether `built missing:` appears in `out\shop_restock.log`. If it does not and `kept in stock:` appears, there is no generation entry point and the original goods are put back |
| A shop I bought out stays empty | "Keep sold-out goods sold out" is working (the `kept sold out:` line). The lineup returns when the swap day comes. To get it back sooner, shorten the days or turn this setting OFF |
| Goods I bought still return to the shelf | Check whether `kept sold out:` appears in the same log. If it does not, the setting is OFF, or that shop is treated as "opened for the first time" (no record in `state\shop_restock\<world name x protagonist name>.json`) |
| A shop where I bought nothing stays empty | Up to version 4, a shop whose lineup generation failed when first opened (an LLM failure) was read as sold out, and the next time it was opened, the whole lineup the game made was removed (`kept sold out:` appeared even though nothing was bought). Fixed in version 5. A shop that became empty during version 4 gets its lineup back on the swap day |
| A shop I traded at for the first time shows only goods that were there before | Up to version 7, if the owner of a shop whose lineup had not been made yet held goods before any trade, the game's first-made lineup was read as a remake of sold-out goods and everything was removed (`kept sold out:` right after `first visit:`). It happened at a blacksmith to which `340_shop_lineup` had added trading. Fixed in version 8. A shop where that happened during version 7 gets its lineup back on the swap day |
| The image of a swapped item does not match its name | Up to version 5, the one-line appearance of an item (the clue for choosing an image) was requested in Japanese. Image matching works only on English sentences, so images that resembled none of the goods were attached. From version 6 it is requested in English. The images of goods that lined up during version 5 do not change |
| It says the owner cannot be resolved | `skip: cannot resolve the shop owner`. Nothing is done at a facility with no owner (a corridor or an entrance). If it appears at a shop, no `owner` is set for that facility |
| I want to buy back goods I sold | They disappear once the swap day passes. Lengthen the days, or buy them back right after selling |

#### LLM usage

- Setting "Restock on the first visit": 1 request (roughly 4,500 tokens) per shop opened for the first time, if new goods are made on restock
- Setting "Generate new goods on restock": 1 request (roughly 4,500 tokens) per restock

### `313_event_ability_check`: Make ability scores count in action success checks

In the mini-events that occur on the road during a quest (dodging a rockfall, spotting a trap,
climbing a cliff, and so on), whether an action you type freely succeeds
is decided only by the persuasiveness that the LLM assigns.

```text
chance = persuasiveness (1 to 10) x 10 + 20
```

The LLM also chooses "the ability score most relevant to this check" at the same time, but the game does not use it.
In 121 real data samples (8 characters), there was not a single case where a high ability score raised the chance (`GAME.md`
§2.9).
Whether you invested in agility or in strength, the same input gives the same chance.

This MOD raises or lowers the persuasiveness by the actual value of the ability score the LLM chose.

```text
chance = (persuasiveness + ability adjustment + flat bonus) x 10 + 20
```

By default it works in steps of 3 starting from 15, with a cap of +20%.

| Referenced ability score | Bonus |
| --- | --- |
| up to 15 | none |
| 16 to 18 | +4% |
| 19 to 21 | +8% |
| 22 to 24 | +12% |
| 25 to 27 | +16% |
| 28 to 30 | +20% |

A low ability score does not subtract anything.
By default it is never worse than the game without this MOD (to subtract, set the "Cap on the ability penalty (%)" to
1 or more).

The ability score referenced is the value with adjustments from equipment and temporary buffs (such as `411_equipment_bonuses`) added.
If the status screen shows `Str: 30(+4)`, the check uses 34.

The baseline is set at 15 because ability scores do not grow with level.
Following the same character's save from level 3 to level 73, the total only moved from 142 to
149 (the only growth is from training at inns),
and the values assigned at creation continue almost unchanged to the end.
If the average (around 24) were used as the baseline, "I invested in agility but the adjustment is 0" would become normal.
The cap at 28 is because the upper end of ability scores seen in real saves is around 30.

The flat bonus (default 0) is an amount added every time regardless of the ability score.
By default the success rate stays as in the game without this MOD, and only the differences in ability scores matter.
To make everything easier, set it to 10 for a uniform +10% (the 59.5% of the game without this MOD becomes roughly 70%).

> A freshly created character sees nothing happen for a while.
> With default talent points, each ability score is 9 to 16 (`GAME.md` §2.17),
> and only one or two exceed the baseline of 15.
> Until you raise them through training, no bonus appears, and that is the default state.
> To make it work right away, lower "Ability score where the bonus starts" or set the flat bonus to 10.
> Even occasions with a bonus of 0 are left in the log in the form `補正なし: dexterity=12 (基準 15 以下)` (no adjustment: dexterity=12, at or below the baseline of 15),
> so you can tell there whether it is working.

| Setting | Meaning |
| --- | --- |
| Ability score where the bonus starts | Default 15. No adjustment up to this value. Exceeding it by even 1 point gives the first step |
| Ability points per step | Default 3 |
| Bonus per step (%) | Default 4. The percentage added directly to the success rate |
| Cap on the ability bonus (%) | Default 20 (capped at ability score 28 and above). With 0, ability scores have no effect |
| Cap on the ability penalty (%) | Default 0 (even a low ability score is never worse than the game without this MOD). With 1 or more, the amount below the baseline decreases by the same step |
| Flat bonus for every roll (%) | Default 0 (stays at the level of the game without this MOD, with only ability differences mattering). With 10, a uniform +10% |
| Allow steps finer than 10% | Default ON. See "Steps finer than 10%" below |
| Which score to read | Default `raw` (the original ability score). With `condition`, it is the value reduced by injury and stamina |

#### Steps finer than 10%

The game's chance is `persuasiveness x 10 + 20`, so as long as persuasiveness is passed as an integer,
it moves only in 10% steps.
To produce a step such as 4%, a fractional persuasiveness must be passed (`5.4` gives 74%),
and this MOD does that by default.

If the build does not accept fractions, it automatically rounds to an integer and puts it in again (the step becomes
10%, but the bonus itself still works).
The fact that it rounded appears only once in `out\event_roll.log`.
If you want to run in 10% steps from the start, turn "Allow steps finer than 10%" OFF.

This fractional route has been confirmed in the real game.
The game receives `persuasiveness 5.6` / `7.6` as they are,
and the line indicating rounding has never appeared.
I have not checked whether the chance really moves in 4% steps,
so if something seems off, please turn this setting OFF.

#### It also applies to free input in towns and conversations

The game has two systems of checks.
Free input in towns, facilities, and conversations uses a different mechanism, and the chance is decided by
the LLM itself (ability scores are not in that prompt either).
This MOD adds the same bonus there too.

However, the LLM does not say "which ability score this check is for" there.
So it is inferred from the action text:

| Setting | How it works |
| --- | --- |
| `llm` (default) | The action text is passed and the LLM is asked just one question, to choose one of the six. Each check adds one short inference |
| `keywords` | Decided only by a table of phrases. No extra inference occurs, but only about half get decided (56% in 190 real samples). When it is not decided, there is no bonus |
| `off` | This route is not touched |

The question and answer of `llm` remain in `output_data\<world>\<PC>\mod_ability_for_action\`.
A timeout is provided in case no answer comes back.
If it fails, it falls back to `keywords` (stopping the response to free input would do more harm).
The same action text is not asked again.

The meaning of action input does not change.
The scoring of "how plausible the action is" is left to the LLM,
and only the character's strength is added from here.
It also does not touch the occasions where the LLM judged "certain success" or "certain failure" (8% of all inputs).

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| I can't tell whether it is working | `out\event_roll.log`. Each check outputs one line in the form `能力値補正: dexterity=26 -> +16%(能力値) +10%(底上げ) \| 説得力 5 -> 7.6 \| 確率の見込み 70% -> 96%` (ability adjustment: dexterity=26 -> +16% (ability) +10% (flat bonus) \| persuasiveness 5 -> 7.6 \| expected chance 70% -> 96%) |
| `能力値を読めなかった` (could not read the ability score) appears | That character holds ability scores in a form different from usual. Only the flat bonus is working. Please report it with this line attached |
| `説得力を書き換えられなかった` (could not rewrite the persuasiveness) appears | A game update changed the type of the return value and it no longer accepts assignment. The check proceeds as in the original game, so there is no harm |
| It is too easy | Set "Flat bonus for every roll (%)" to 0, and if it is still easy, lower "Cap on the ability bonus (%)" to 1 |
| I still fail all the time | Look at `能力値=` (ability score=) in the log above. At 15 or below, no adjustment is added (the same chance as the game without this MOD). Ability scores grow only through training at inns, so train there if you want to raise them |
| Only `補正なし` (no adjustment) appears | The character's ability scores are at or below the baseline (default 15). Right after creation, 9 to 16 is normal, so this is expected. To make it work right away, lower "Ability score where the bonus starts" |
| Actions in towns became heavy | Setting "Also apply to free actions" to `keywords` removes one inference per check. `off` returns to the original |
| It is checked with a wrong ability score | The `mod_ability_for_action:` line in `out\event_roll.log` shows the ability score the LLM chose. `keywords` is sometimes more straightforward |
| The chance still moves in 10% steps | Check whether `説得力に端数を入れられないビルド` (a build that cannot take a fractional persuasiveness) appears in the same log. If it does, the step is 10% (the bonus is working) |

#### LLM usage

- Setting "Also apply to free actions": 1 request (roughly 800 tokens) per free-text check with "llm"

### `314_area_move_custom`: Change the days, fare, and wording of area travel

Travel from land to land is fixed at `On foot (3 months)` (`徒歩(3ヵ月)`) and `Carriage (1000G)` (`馬車(1000G)`).
This MOD lets you change those days, the carriage fare, and the wording during travel from the settings.

The buttons show the actual days.
If you set walking to 14 days, the button on the confirmation screen becomes `On foot (14 days)`, and you really arrive in 14 days.
The value used for display and the value that advances the calendar are the same setting, so the display and the reality never disagree.

All defaults are the values of the game without this MOD (walking 90 days, carriage 14 days, 1000G),
so left as is, this MOD changes no behavior.
Only the items whose settings you moved from the original values take effect.
The one exception is the display of the carriage button: the game without this MOD shows the carriage's required days nowhere (while walking shows
`3 months`), so even by default it shows the days as `Carriage (1000G, 14 days)`.
The 14 added is the measured original value and is the same as the days it actually takes.

```text
[Vanilla game]        On foot (3 months)  /  Carriage (1000G)
[Default = installed] On foot (3 months)  /  Carriage (1000G, 14 days)  <- display only. Behavior is vanilla
[Walking 14 days]     On foot (14 days)   /  Carriage (1000G, 14 days)
[Everything changed]  On foot (30 days)   /  Dragon cart (500G, 7 days)  <- name, fare, and days all changed
```

If you change the name (`{name}`), it affects both the button and the wording during travel.
The wording is a template,
and you can use `{name}` (the name of the means), `{target}` (the destination), `{origin}` (the starting point), `{days}` (days), and `{price}` (fare).
If you leave it empty, the game's wording is used.

#### Currency notation (pairs with `130_`)

Templates are written in the game's own way of saying it without this MOD (`G` / `Gold`).
If `130_currency_unit` has replaced the notation, the loader's shared module (`ui.rewrite_coins`) fixes it to that notation after assembly
(`Carriage (1000G, 14 days)` -> `Carriage (1000 yen, 14 days)`).
When reading the fare from an on-screen label, the shared module (`ui.parse_coin`) also reads both notations.
This MOD holds no notation of its own and does not read the values `130_` saved.

For walking, if the days are still the original value, the button display is also the game's (the `3 months` notation remains.
Only the name is replaced).
If you change the days, it takes the form `On foot (14 days)`.
For the carriage, as above, it always appears in the form `{name} ({price}G, {days} days)`.

The fare change uses a prepaid adjustment method: before the game deducts the fare (the original 1000G),
the money is shifted by the difference.
The deduction becomes exactly the set amount in one go,
and no confusing action such as "deduct 1000 and then refund" appears on screen.
Even when your money is "at least the set fare and less than the original 1000G",
the adjustment lets you board without being rejected by the balance check.

#### Distance adjustment for far towns (pairs with `325_`)

A road opened with `325_road_opening` (Find a new road) looks to the game like a road to a neighboring town,
so however far away it is, it stays at 90 days on foot and 1000G by carriage.
This MOD makes the days and carriage fare heavier according to the opened road's "number of towns in between" (the value `325_` recorded when it was opened). The button also shows the adjusted values.

```text
[Neighboring town]                       On foot (3 months)  /  Carriage (1000G, 14 days)  <- no adjustment applies
[Road opened with 2 towns between, multiply] On foot (3 months)  /  Carriage (3000G, 30 days)  <- x(1+1.0x2)=3. Days are capped (walking 90 days, carriage 30 days)
[Same, add (7 days/500G)]                On foot (3 months)  /  Carriage (2000G, 28 days)
```

- Multiply (default): both days and carriage fare are x (1 + factor x number of towns in between)
- Add: a constant is added to the days and the carriage fare for each town in between
- off: no adjustment (as before)

Ordinary travel between neighbors has 0 towns in between, so it does not change. If `325_` is not installed, nothing happens.

A cap is applied to the days increased by the adjustment (walking 90 days, carriage 30 days; changeable in the settings).
Since travel without this MOD is a uniform 3 months, by default it does not exceed that.
The value after the cap is shown on the button (with multiply and 4 towns in between, walking is 90 rather than 450, and the carriage is 30 rather than 70). There is no cap on the fare.

#### Settings

| Setting | Meaning |
| --- | --- |
| Days on foot | Default 90 (the original value = 3 months). Not touched if left at 90 |
| Days by coach | Default 14 (the original value). If left at 14, the actual days are not touched (the button shows the days even by default) |
| Coach fare | Default 1000 (the original value). Not touched if left at 1000. With 0, it is free. You cannot board if your money is below this amount |
| Name for walking / Name for the coach | Default "On foot" and "Carriage". Goes into `{name}` in the buttons and wording |
| Walk button label / Coach button label | Default `{name} ({days} days)` / `{name} ({price}G, {days} days)`. Walking takes this form only when you change the days; the carriage always does |
| Departure and arrival lines | By default the two departure lines are templates (the content is the same text as the game without this MOD). Empty means the game's own. The carriage text has the amount embedded in the sentence by the game, so when you change the fare, the default template aligns the amount in the sentence with the actual deduction |
| Distance scaling for far towns | Default "multiply". Applies only to roads opened by `325_`. Off returns to the previous behavior |
| Multiply factor per settlement | Default 1.0 (x2 for 2 towns away, x3 for 3 towns away) |
| Days added per settlement / Fare added per settlement | Default 7 days and 500G. Used only for "add" |
| Cap on days on foot / Cap on days by coach | Default 90 days and 30 days. Caps the days increased by distance scaling here |

There are two kinds of settings.
The Per World settings incorporate a proposal by MoririnJP (PR #11).
Both are changed from the bundled screen (`tool.py`) opened with `Settings…` in the settings column.

| Kind | Scope | Location |
| --- | --- | --- |
| All Worlds | All worlds | `settings\mod_settings.json` (same as other MODs) |
| Per World | That world only | `state\area_move_custom\<world name>.json` |

Per World settings hold only the items that differ from All Worlds settings.
If everything is the same, no file remains and that world follows the All Worlds settings.
In the game, each time the confirmation screen opens, it identifies the world (`state.world_key`) and overlays that world's Per World settings,
and when you leave the world it returns to the All Worlds settings.
When you change the All Worlds settings, inject again. Per World settings are reread the next time the confirmation screen opens.
Nothing is written to the save.

It can be used together with `307_area_move_dungeon` (Take the dangerous road).
The move after completing the road borrows the walking route,
so if you shortened the walking days, that applies there too (you arrive in the smaller number of days. The direction of increase by distance scaling does not break the cap of `307_`).

#### Integration API for other MODs (version 3)

The current days and fare of town travel (the effective value per destination, with distance scaling applied to the settings)
are placed in the loader's integration API `durations` (`TECH.md` §3.3.2).
A MOD that wants to match the length of town travel reads from there. This MOD does not know who reads it.
If the settings are at their defaults, the returned values are also the original values (walking 90 days, carriage 14 days, fare 1000G),
and if you remove this MOD, the integration API returns to the original values.

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| The button display does not change | For walking, if the days stay at the original value (90), the display also stays original (by design). The carriage should show `Carriage (1000G, 14 days)` even by default, so if it does not, look for a `label:` line in `out\area_move_custom.log` |
| The days do not advance as set | The `days:` lines in the same log. If there is not a single one, the day advance of your build does not pass through `elapse_days` |
| The amount in the carriage wording is wrong | The game without this MOD says "paid 1000 gold" however you change the fare. The default template aligns the amount with the actual deduction, so if you emptied "Departure line by coach", put it back |
| The fare is deducted oddly | The `fare:` lines in the same log list the breakdown of the prepaid adjustment and the deduction. If `WARN fare:` appears, please report it with that line attached |
| I cannot board the carriage with little money | If you have less than the set fare, this is by design ("(Not enough for the carriage fare of ...G...)" is shown). If you cannot board with less than the original 1000G, your build may check the balance before the confirmation screen. Please install `217_probe_area_move` in debug mode and record it |
| An opened road gets no adjustment | Check whether there is a `hops:` line in `out\area_move_custom.log`. If not, `325_`'s record (`state\road_opening\<world name x protagonist name>.json`) has no road for that section, or the record has no `hops` (a road opened with an older version of `325_`). Also check that the distance scaling setting is not off |

### `315_vacation_custom`: Change the length of inn stays, the rooms, and the room prices

For inn stays, the length is left to the game, and the rooms are fixed at four.
The length is shown on the button as `Stay (3 months)` (`宿泊する(3ヵ月)`), but it is a variable formula that grows from
3 months with the player's age (7 months at age 49 in what I measured).
The rooms are `Doghouse (0G)` / `Simple Bed (10G)` / `Private Room (100G)` / `Luxury Room (1000G)`.
This MOD lets you change the stay length, the room names, and the room prices from the settings.

All defaults are the values of the game without this MOD (the names of the four rooms and 0/10/100/1000G.
The length is "Default" = as in the game), so left at the defaults, this MOD changes no behavior.
Only the items whose settings you moved from the defaults take effect.

The stay length is a choice:
`Default / 1 week / 2 weeks / 1 month / 2 months / 3 months / 4 months / 6 months`.
You can also choose short weekly stays that the game does not have (staying only 7 or 14 days for one room charge).
Furthermore, to match the game's own length being a variable formula by age,
an age-based addition can be applied to the chosen length (ON/OFF, default ON):

```text
Up to your 20s  as is            30s      +1 week / +1 month
40s      +2 weeks / +2 months    50s and over  +3 weeks / +3 months
The cap is 4 weeks / 6 months. The weekly addition applies when a weekly length (1 or 2 weeks) is chosen,
and the monthly addition when a monthly length (1 month or more) is chosen.
```

```text
[Vanilla game]          Stay (3 months) -> Doghouse (0G) / Simple Bed (10G) / Private Room (100G) / Luxury Room (1000G)
[1 week, 30s]           Stay (2 weeks) -> "You decided to stay for 2 weeks." It ends in 14 days
[1 month, 40s]          Stay (3 months) -> The same number of months as the game, so effectively nothing changes
[Rooms changed example] Corner of the stable (5G) / Shared room (10G) / Private Room (100G) / Royal Chamber (300G)
```

The display and the reality never disagree (the same promise as `314_area_move_custom`).
The length and price shown on the button are the set values themselves,
and the values passed to the game are the same set values (computed from the same calculation, including the age addition).
Even if you change a name, the contents of the room (how restful it is, the background of each room) stay as they were.
For weekly lengths, the game's "You decided to stay for 1 month." is also replaced with the actual length.

The room price change uses the prepaid adjustment method (the same as `314_`): before the game deducts the original room price, the money is shifted by the difference.
The deduction becomes exactly the set amount in one go.
You can stay even when your money is "at least the set room price and less than the original room price".
If you have less than the set amount, it is refused at the moment you press the button with "(Not enough for the room price of ...G ...)".

| Setting | Meaning |
| --- | --- |
| Stay length | Default "Default" = as in the game (the game without this MOD grows from 3 months by age). Weekly lengths become short stays for one room charge |
| Age-based length bonus | Default ON. Adds 30s +1, 40s +2, 50s and over +3 (weeks/months) to the chosen length. Has no meaning with "Default" |
| Room names (x4) | Default `Doghouse`, `Simple Bed`, `Private Room`, `Luxury Room` (the game's values). Goes into the button display |
| Room prices (x4) | Default 0 / 10 / 100 / 1000 (the game's values). Not touched if left at the default. With 0, it is free. You cannot stay if your money is below this amount. You can also make the free doghouse paid |
| Room button label / Stay button label | Default `{name}({price}G)` / `Stay for {length}`. Redisplayed in this form only when you changed an item |
| Stay-start line (week stays) | Default `You decided to stay for {length}.`. Empty means the game's own (the wording then stays at 1 month) |
| Match the text sent to the AI to these settings | Default ON. For weekly lengths, aligns "a stay of several months" in the description, the length, room names, and room prices spoken by the innkeeper, and the innkeeper's memory of the stay to the current settings. When OFF, only the description and the innkeeper keep stating the original length and price |

> Rooms are told apart by the game's internal room names (`kennel` / `bunk` / `private_room` /
> `luxury_suite`; values observed in the real game).
> In a build where a game update changed those names,
> they are told apart by the label's price (0/10/100/1000).
> A room that cannot be told apart either way is not touched (to avoid creating the mismatch where only the display changes and the reality does not).
> In that case `unknown room` is left in `out\vacation_custom.log`.
>
> With weekly lengths, the AI's description is aligned too.
> The game writes the number of months into the text it passes to the AI, as in "stayed several months in this area" (measured),
> so left as is, even a two-week stay would be described as "a stay of several months".
> Only during weekly stays, this MOD
> corrects that number of months to the actual length ("Match the text sent to the AI to these settings". Default ON,
> and when OFF it stays as in the game).
> It also corrects "during a vacation of several months" in the closing of the interaction.
> If you load a save made in the middle of a stay and choose an activity right away, it is corrected with the length of the current settings too.
> For monthly stays, nothing is done to the description text.
>
> The innkeeper also speaks according to the settings.
> With a 1-week setting, they say "an inn by the week", and tell you the changed room names and room prices (including amounts changed by town incidents).
> The innkeeper's memory of the stay is also kept with the actual contents, such as "1 week" or "shared room".
> Memories that already exist and conversations already held are not corrected.
> The memories are aligned only when the game's language is Japanese.

#### Integration API for other MODs (version 5)

The current stay length (the months and days decided by the settings and age) is placed in the loader's integration API
`durations` (`TECH.md` §3.3.2).
A MOD that wants to match stays at your own house to the inn (`330_real_estate`) gets it from there.
This MOD does not know who gets it. For "Default" it returns None, and
the integration API falls back to the game's formula. If you remove this MOD, the integration API's value goes away too.

The set room price is placed in the same way in the loader's price integration API `prices` (`TECH.md` §3.3.4).
MODs that make stays at your own buildings free (`330_real_estate` / `331_facility_investment`)
add the amount obtained there beforehand.
So whether you raise or lower the room price with this MOD, their free stays are never off by even 1G.

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| The button display does not change | A room whose name and price are both at the defaults keeps the original display (by design). A monthly length that becomes the same number of months as the game through the age addition also stays original (by design, because effectively nothing changes). If you changed it and it does not change, look for a `label:` line in `out\vacation_custom.log` |
| The room price is not deducted as set | The `price:` lines in the same log. If "the game did not charge" appears, your build collects the room price elsewhere (money is never off by even 1G, but the setting has no effect). Please install `218_probe_vacation` in debug mode, record it, and report with the log attached |
| I chose a weekly length but the days did not shrink | The `days:` lines in the same log. If there is not a single one and `WARN stay: ... no elapse_days call` appears, the day advance of the stay in your build does not pass through `elapse_days`. Please record with `218_probe_vacation` and report |
| The age addition has no effect | If the same log has `age: cannot read app.player.age`, it is a build where the age cannot be read (it runs without the addition). Please report it with the log attached |
| I cannot stay with little money | If you have less than the set room price, this is by design ("(Not enough for the room price of ...G ...)" is shown). If the room button itself does not appear with less than the original room price, your build may be checking the balance before the room choice. `218_probe_vacation` records the money at the time of the room choice |
| Staying on charges the room price and the days twice | By design (the game itself is built that way. `Stay longer` (`まだ宿泊する`) collects the room price and advances the days one more time. Measured in the real game) |
| The weekly length is set, but the description says "several months" | Check that "Match the text sent to the AI to these settings" is not OFF. If it is ON and still not corrected, look at the `prompt at` lines in `out\vacation_custom.log`. If `kept as is:` appears, that activity's prompt uses a phrasing not yet known (the passage appears in the log, so if you report it with that attached, it can be added) |
| The innkeeper states a length or price different from the settings | Check that "Match the text sent to the AI to these settings" is not OFF. If it is ON and still not corrected, look at the `keeper:` lines in the same log. If `WARN keeper: the inn terms did not match` appears, a game update changed the instruction text |

### `316_bounty_hunter`: Bounty hunters come when you are wanted

> Disabled because `336_crime_overhaul` merged it.
> It is loaded only in debug mode (README, "Debug mode").
> The "Bounty hunters" function of 336 sends the same hunters (the DOC.md of 336). The setting values are carried over to the `HUNTER_*` / `BOUNTY_*` settings of 336.

If you keep traveling while wanted, bounty hunters after the reward block your way.

```text
[You arrived at Sunlit Fort]
Drawn by the bounty on your head, bounty hunters blocked your way.
                ↓
Battle (3 enemies. The strength is decided by the weight of the bounty)
```

What appears is the guard battle that the game itself sends against wanted people.
What this MOD decides is only "when they come", "how strong they are", "what they are called", and the advance payment on a win,
and the battle, the loot, and the post-battle summary are as in the game. It adds nothing to the save.

#### There are two conditions to come (either one is enough)

| Condition | Default |
| --- | --- |
| Lawfulness in the land you are in | -20 or below |
| Sum of the lawfulness values of all lands | -40 or below |

Because of the sum condition, they follow you even if you flee to a land where you are not wanted.
The default thresholds come from the fact that killing one NPC moves the lawfulness by 10,
so one is not enough, and two or more make you an outlaw.
A land where you are not wanted (normal 10) does not count toward the sum.

The sum threshold is placed in the loader's integration API as the "nationwide wanted threshold" (`TECH.md` §3.3.9).
Other MODs that move the lawfulness can look at this threshold and act so as not to lift the nationwide wanted status.
When the chance is set to 0, or all the occasions for coming are turned OFF, the threshold is not placed.
The end of a hunter battle is also notified to the same integration API, with the result and the hunters' strength attached (other MODs can add something to hunter battles).

#### Strength is decided by the weight of the bounty

```text
enemy level = 21 + total wanted weight      cap 76
```

While the bounty is light, it is the same as the game's own guards (level 21, HP around 230).
Stacked up to the cap, it becomes level 76 with HP around 800.
The weight is counted by how far below 0 the lawfulness is, so a total lawfulness of -55 reaches the cap.
The number of enemies is decided by the game (3; not configurable).

#### Defeating them gives an advance payment

When you beat the hunters, you get an advance payment of "the reward of one quest at the hunters' difficulty x 30%".
The heavier the bounty, the stronger the hunters and the larger the advance.
Times you fled or lost, and the game's own guards, are not counted.

```text
You took 2,700 Gold, the advance on the bounty, from the pocket of the defeated hunter.
```

#### Timing of appearance

The hunters are decided in the middle of travel or lodging, so they actually appear once the screen has settled.
They do not interrupt during battles, conversations, free input, or in the middle of a scene made of several stages such as lodging,
and are carried over until that scene ends (hunters decided in the middle of lodging come after the lodging ends).
If they cannot appear even after the screen changes 20 times while the scene continues, that occasion is given up.

They do not come while you are serving a sentence.
Hunters that had been decided when the sentence began are called off, and no hunters are decided until you leave the cell (release or prison break).
After release, the interval between hunters (default 10 days) is counted anew before they come.

Defeating hunters does not lower your lawfulness (default).
In the game without this MOD, fighting guards lowers that land's lawfulness by 10,
so left as is, hunters would bring more hunters. The same goes when the fight ends by fleeing.

It does not overlap with the game's own guard event.
An occasion where the game sent guards is also counted as one encounter,
so hunters never come right after (can be turned OFF in the settings).
Battles during quests and colosseum matches are not guards, so they are not counted.

The days until the next hunters are counted by the amount the calendar actually advanced.
The counted days remain in `state\bounty_hunter\<world name>.json`. If you start a new protagonist in the same world, the previous protagonist's data moves to `state\_retired\` and the new protagonist starts from zero.
If other MODs (`307_` / `314_` / `315_` and so on) change the days of travel or lodging, the days after the change are used.

| Setting | Meaning |
| --- | --- |
| Wanted weight in the current land that starts the hunt | Default 20 (= lawfulness -20 or below = the equivalent of 2 NPC killings) |
| Total wanted weight across all lands that starts the hunt | Default 40 |
| Chance per opportunity (%) | Default 30. Rolled at each occasion that meets the conditions. 100 always comes (for checking that it works), 0 never comes |
| Days to wait before the next hunt | Default 10 (in-game days). With 0, it rolls every time |
| Lowest difficulty of the hunters | Default 20 (= level 21, the same as the game's own guards) |
| Difficulty added per point of wanted weight | Default 1.0 |
| Highest difficulty of the hunters | Default 75 (= level 76) |
| Come when you arrive in a land | Default ON |
| Come when you arrive at a facility | Default OFF. The roll runs each time you walk around town, so if you turn it on, lower the chance |
| Come when days pass | Default ON. After training, resting, and travel. They come even if you stay put |
| Come during a free action | Default OFF |
| What the hunters are called | Default "Bounty Hunter". In battle, serial numbers are attached (Bounty Hunter 1 / Bounty Hunter 2 ...). Empty means the game's own (Guard) |
| Killing the hunters does not make you more wanted | Default ON. When OFF, each kill makes the bounty heavier (as in the game) |
| Hunters carry a purse | Default ON |
| Purse (%) | Default 30. The ratio to the reward of one quest at the hunters' difficulty |
| Give way to the game's own guards | Default ON. When OFF, it can occur right after the game's guard event |
| The line shown when the hunters arrive | Default "Drawn by the bounty on your head, bounty hunters blocked your way." Empty means nothing is shown and the battle begins |

#### Troubleshooting

The record is `out\bounty_hunter_send.log`. One line is left each for times they came and times they did not, with the reason.

| Symptom | Where to look |
| --- | --- |
| The hunters do not come | If the conditions are met, occasions lost in the roll and occasions during cooldown are left in the record. If there is not a single line, the conditions are not met (the lawfulness can be seen per land in the character sheet of `121_ui_character_sheet`) |
| The hunters keep coming | Increase "Days to wait before the next hunt". The days are counted only by the amount the calendar moved, so they do not advance in scenes where the calendar does not move (during a quest) |
| They come even after I cleared the bounty | Another land's bounty remains in the sum. Clear it at each land's office (`309_office_pardon`), or raise the sum threshold |
| It was decided but they did not appear | `画面が20回変わっても出せなかった` (could not appear even after the screen changed 20 times) in the record. If decided while a scene continues, it is given up (it rolls again at the next opportunity) |
| The bounty got heavier after I defeated them | Check whether `手配度を戻した` (lawfulness restored) appears in the record. If `書き戻せなかった` (could not write back) appears, your build holds the lawfulness differently |
| The name stays `衛兵` (Guard) | `（N体を賞金稼ぎに改名）` (N enemies renamed to Bounty Hunter) in the record. Guards the game itself sent correctly stay `衛兵` |
| The strength does not change, the scene is rolled back, or the screens overlap | In every case a line with the reason is left in the record (`難易度 20 -> N` (difficulty 20 -> N) / `場面の最中(…) なので出さない` (not shown because a scene is in progress) / `選択肢を塗り直した` (the choices were repainted)). If a line is missing, please install `220_probe_bounty_hunter` in debug mode, record it, and report with the log attached |

### `317_reputation`: Reputation and epithets

It builds a per-land reputation from the player's deeds and passes it to the NPCs who talk with them.
People meeting you for the first time start from "I've heard about you".
When your name rises in one land, you get a local name there, and when reputations form in several lands, you come to be called by a single epithet for the whole world.

```text
[Reputation of <player name> at Sunlit Fort]
Well known as the one who drove off the bandit gang.
In this land, they call you "<local name>".
Regardless of land, you are known by the epithet "<epithet>".
This is a rumor spread in this land, and you have heard it too.
Whether you like or dislike <player name> is decided by your own personality.
```

The material is what the game itself already writes (the deeds in `area_history`, the lawfulness,
completed quests, story quests, arena record, and days stayed).
The only thing this MOD newly records is the running total of notoriety (see "Fame and notoriety" below).
At every load, move, and day advance, it checks all lands where a reputation forms, and only for lands whose material changed, it runs the LLM once each in a separate thread to compile the reputation text.
It does not wait for you to arrive in that land, so the reputation and local name of each land are ready when the save is loaded (the first time a well-played world is loaded, the LLM is called as many times as there are lands where a reputation forms).
Inside the conversation hook it only injects the already compiled string, so conversations do not slow down.
Nothing is written to the save, and the compiled text is placed in `state\reputation\`.

#### Reputation is per land, the epithet is one per world

- A reputation forms only in a land where "deeds + completed quests + fulfilled story quests + arena wins total at least 2 (default)" or where you are "wanted".
  In a land where you have done nothing, nothing is injected (the same behavior as the game without this MOD)
- What is injected is only information the NPC "knows", and likes and dislikes are not written
  (the direction of goodwill or hostility is decided by the NPC's personality. This avoids repeating the bug `125_` fixed)
- The local name is made together with the reputation once the land's fame plus notoriety reaches 300 (default). It is passed only to conversations in that land
- The epithet is given once fame plus notoriety reaches 500 (default) and reputations have formed in 2 or more lands.
  Until then, only the land's reputation is passed
- For both the local name and the epithet, the current name is passed in the prompt, so the same name continues unless there is material to overturn it
- The epithet is made from the reputation texts of the lands, and is remade only on a qualitative change (lands with a reputation increasing or decreasing, the wanted status flipping,
  or the deeds doubling)
- The epithet appears on the character sheet of `121_ui_character_sheet` (continuing the level line).
  You can redraw it with the redraw button on the right (it is remade excluding the current name)

#### Fame and notoriety

Having a name spread across lands after just clearing a few vermin-extermination quests in the starting village would be too quick.
So the local name and the epithet are given only after fame and notoriety, counted by the weight of deeds rather than their number, have been reached.

| What adds | How it is counted |
| --- | --- |
| Cleared quests | Per quest, difficulty squared / 25. 25 for a difficulty-25 quest, 100 for 50, and a starting-village quest (difficulty 1 to 5) is less than 1 each |
| Deeds without a quest | Roads opened, town incidents, and so on. Counted the same way, using the median difficulty of that land's quests |
| Fulfilled story quests | Twice the same count |
| Arena wins | 1/4 of the same count, based on the rank of the defeated opponent. The rank is capped at 70 (the arena's rank is on the same scale as quest difficulty) |
| Notoriety | The running total of how much the bounty got heavier, plus rumors of your crimes. Counted separately from fame |

- Because it is squared, stacking many light quests barely adds anything, and heavier quests count much more
- The default 500 for the epithet is reached around the middle of the main story. The default 300 for the local name corresponds to 12 quests in a mid-game town, or 2 quests in a late-game town (difficulty 60), and is not reached by quests in an early-game town
- The arena is a one-fight battle, so one win counts as 1/4 of a quest of the same rank. The opponents' rank keeps rising with each win, but anything above rank 70 (a mighty figure who leaves a name in history) is counted as 70, so the fame from one win stops at 49
- Notoriety is added by the amount each time the wanted weight (the part where the lawfulness falls below 0) increases.
  It does not decrease even if the bounty gets lighter through the statute of limitations, fines, or amnesty. If it gets heavier again, that is added again
- If you finish an underworld job of `336_crime_overhaul` with the evidence covered up, you are not wanted, but it may become a rumor. If it does, half of the lawfulness you avoided losing becomes notoriety (5 for smuggling, 15 for assassination). It also becomes material for that land's reputation, as a rumor without proof
- Fame is recounted from the game's records every time. Only notoriety leaves no history in the game, so this MOD looks at it at each check and accumulates it.
  Crimes from before installing it, and crimes during the time this MOD was OFF, are counted from the wanted weight at the time it was turned on
- The deed of a cleared quest is the same event as the quest, so it is not counted twice
- Epithets that were given before the threshold was reached (up to version 5) are not shown. When it is reached, a new one is given without inheriting the previous name

#### The Reputation screen

Opening `Reputation` (`評判`) from the list of MOD buttons at the lower left of the screen shows the following.

- Top frame: the epithet (or the conditions to get one if you have none yet), the fame + notoriety gauge, and the number of lands where a reputation forms
- The lower "Reputation by land" frame: a card per land (in descending order of fame + notoriety). The land's name and local name, fame, notoriety, lawfulness, and that land's reputation text
- To the right of the epithet and the cards of lands with a local name, a regenerate button (the same dice icon as the character sheet's redraw).
  It excludes the current name and gives a new one; when finished, the screen reopens and shows the new name. While it is being redone, the dice icon is dimmed and cannot be pressed.
  Regenerating a land's local name redoes only the local name and does not change the reputation text (only for a land whose deeds increased after the previous compilation, the reputation text is also remade)

Fame and notoriety are recounted the moment it opens, so the numbers shown are the values at that time.
When a compilation finishes while it is open, the screen also reopens and shows the new reputation.

#### Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Affect conversations | ON | In the five conversation functions, adds the reputation to the profile of the copy of the conversation partner |
| Affect narration | OFF | Adds the reputation to the player_profile passed to the narrator |
| Use epithets | ON | When OFF, no epithet is given. Compilation of epithets also stops |
| Fame + notoriety needed for an epithet | 500 | If the total of fame and notoriety is below this, no epithet is given |
| Lands needed for an epithet | 2 | If fewer lands have a reputation than this, none is given even if fame is sufficient |
| Use local names | ON | When OFF, no local name is given |
| Fame + notoriety in one land for a local name | 300 | A local name is given when the sum of that land's fame and notoriety is at least this |
| Epithet length cap (characters) | 8 | Also used for local names. A name that exceeds it is discarded, not truncated, and the previous name is kept |
| Randomize epithet length | ON | At each compilation, a target length drawn from 3 to the cap is put in the prompt |
| Deeds needed before a reputation forms | 2 | Nothing is injected in a land that falls short. A land where you are wanted counts regardless of the number |
| Length of the injection | Brief | Brief = 1 sentence, 120 characters / Detailed = 3 sentences, 300 characters. Only the text put into conversations is cut by character count; the Reputation screen shows the full text. The prompt carries the full text every time, so the shorter is safer |
| Log the shape of the material | ON | Once per launch, the shape of the material is output to `out\reputation.log` |

#### When the epithet is remade

The epithet is a rumor that has become attached to a person, so it would be a problem if it changed every time a deed was added.
After fame is reached, only these three qualitative changes cause a remake, and each is counted from material that already exists.

| Trigger | Meaning |
| --- | --- |
| Lands with a reputation increased or decreased | The range the rumor reaches changed. It also picks up lands dropped by clearing a bounty at the office |
| The wanted status flipped (`lawfulness` crosses 0) | A reversal between good and evil. The foremost thing that overturns the image of a person |
| The total of the deeds across all lands doubled from the last compilation | The time when "Novice so-and-so" gets stale. Since it doubles each time, it moves less the later in the game |

In addition, the prompt is given the current name and bound with "if you are not clearly overturning it, return the same name".
It is a two-step arrangement that limits the count by trigger and the result by instruction,
so even when a milestone comes, the name is kept if the image of the person has not changed.
The local name is requested together each time that land's reputation is remade, and the current name is passed likewise, with keeping it as the default.

#### Overlap between the material and the prompt

The game itself passes `area_achievements` (deeds done in that land) into conversations
(`GAME.md` §2.24). If the material were summarized again as is, the same facts would appear twice in different wording,
so the compilation prompt is bound with "do not rearrange the events", and the injection is limited to 1 sentence of 120 characters by default.
The prompt is sent in full every time (measured at 2,206 characters at the start of a conversation when `311_` is used together),
so the longer it is, the more it pushes out other content.

#### Shape of the saved file (shared with `121_`)

The compiled text goes into `state\reputation\<world name>x<protagonist name>.json` (version 4).
Both the reputation and the epithet are built from the protagonist's deeds, so if you recreate the protagonist in the same world, the new protagonist starts with no reputation.
They are not carried over even when you recreate one with the same name (the previous protagonist's data moves to `state\_retired\`).
A `<world name>.json` up to version 3 is moved as belonging to the protagonist who next plays that world.
If the world has also been played with a different protagonist, whose it is cannot be told, so it is not moved.
`121_ui_character_sheet`, which shows the epithet on the character sheet, reads this file
(MODs are not supposed to import each other, so only the file connects them. `TECH.md` §3.2.3).
The keys and order are an agreement across MODs, so they are fixed on the assumption that a reader exists.

```json
{"areas": {"7": {"area": "7", "name": "<area name>", "day": 120,
                 "updated": "<time written. YYYY-MM-DD HH:MM:SS>",
                 "reputation": "<compiled reputation text>",
                 "nickname": "<local name>",
                 "fingerprint": "<fingerprint of the material. 16 hex digits>"}},
 "epithet": {"epithet": "<epithet>",
             "description": "<the event the name came from>",
             "day": 120, "updated": "<time written>",
             "mark": {"qualifying": ["3", "7"], "wanted": [], "deeds": 6, "fame": 560}},
 "fame": {"total": 530, "notoriety": 30, "threshold": 500, "lands": 2, "min_lands": 2,
          "eligible": true, "land_threshold": 300,
          "areas": {"3": {"fame": 440, "notoriety": 30, "standing": true},
                    "7": {"fame": 90, "notoriety": 0, "standing": true}}},
 "notoriety": {"3": {"total": 30, "last": 10}}}
```

- `description` is the text of the event the epithet came from. It appears under the epithet on the Reputation screen.
  It is made together with the epithet, and the same text remains until the name changes or is regenerated
- `nickname` exists only for lands that crossed the local-name threshold. An empty string means "requested but no name was given"
- `fingerprint` / `mark` are values used to decide whether to compile again. If you delete them by hand, they are remade at the next check.
  `mark.fame` is fame + notoriety
- `fame` is a copy of the fame and notoriety recounted at each check (version 6). `areas` holds lands where fame or notoriety is not 0 and lands where a reputation forms (`standing`).
  The character sheet does not show the epithet while `eligible` is false.
  A file without `fame` (up to version 5) gets it added by the check right after it is read
- `notoriety` holds the accumulated notoriety (`total`) and the wanted weight seen at the previous check (`last`). A land where rumors of a crime have spread also has the count per deed (`rumors`).
  This field alone cannot be rebuilt from the game's records. If you delete it, notoriety is recounted from the current wanted weight
- The redraw button on the character sheet writes `<world name>x<protagonist name>.reroll.json`, and this MOD deletes it at the next check
  (it only looks at whether it exists and does not read the contents)
- If you turn this MOD OFF, the epithet on the character sheet also disappears (`121_` adds nothing if the file does not exist)

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| No reputation appears | `out\reputation.log`. If it says `素材が薄いので評判を立てない` (the material is thin, so no reputation is formed), the number of deeds is below the default (it forms if you just keep playing). If it says `評判はまだ無い` (no reputation yet), compilation has not run yet (compilation runs on load, move, and day advance) |
| No epithet or local name is given | First look at fame, notoriety, and the number of lands with a reputation on the Reputation screen. If the threshold has not been reached, this is by design (it is given if you just keep playing). If it has been reached, look at the `二つ名:` (epithet) and `呼び名:` (local name) lines in the same log. If `読めなかった` (could not read) continues, the LLM is not returning JSON. If the material is complete, it is redrawn at the next check |
| The epithet or local name does not change | By design (it is remade only on a qualitative change, and kept if there is no material to overturn it). To change it, use the regenerate button on the Reputation screen (for the epithet, the redraw button on the character sheet works too) |
| It becomes the same name even after redrawing | The same reputation tends to produce the same associations. Press again, or change the cap or "Randomize epithet length" and it will scatter |
| Conversations feel heavier | This MOD does not call the LLM during conversations. Compilation runs in a separate thread, and the prompt and response remain in `mod_reputation_compile` / `mod_reputation_epithet` under `output_data\` |

#### LLM usage

- With the MOD enabled: 1 request (roughly 700 tokens) per area with a reputation, each time your record there changes
- Setting "Affect conversations": about 250 more tokens sent for every reply in a conversation
- Setting "Affect narration": about 250 more tokens sent for every scene description
- Setting "Use epithets": 1 request (roughly 1,500 tokens) each time your reputation changes markedly
- Setting "Length of the injection": with "detailed", the reputation added each time grows from about 250 to about 400 tokens

### `318_area_difficulty_growth`: Set a quest difficulty range per town and raise it with each clear

| Feature | What changes |
| --- | --- |
| Town ranges | The difficulty of newly made quests is drawn from the range you set per town on the settings screen |
| The land grows | If you keep clearing quests in the same land, that land's quests slowly get tougher. The shops' lineups rise along with them |

Both move only one number, the quest difficulty.
Enemy strength, rewards, and shop lineups are decided by the game itself from that number, so they follow later (see "Why stock and crafting rise together" below).
The number drawn from the range becomes the original difficulty, and growth is stacked on top of it.

#### Town ranges

The game without this MOD draws the difficulty of a town's quests from a range fixed by the town's number.
Towns numbered 0 to 8 are fixed from the starting town onward as 1 to 5, 3 to 10, ..., 67 to 76, with no relation to how the world's roads connect.
Towns after the 9th (towns added by bulk world generation or the editor) have no range and are drawn from the whole range of 1 to 76.
So a level-70 quest can appear in a village next to the start, and a difficulty-3 quest in the farthest city.

When you choose a world in the `Town ranges` tab of the settings screen, that world's towns are listed.

| Column | Contents |
| --- | --- |
| Connected towns | Towns connected by road |
| Game range | The range the game without this MOD uses. After the 9th it is "1 to 76 (whole range)" |
| Current quests | The minimum to maximum difficulty and the count of the quests that exist now. For towns you have not visited, "None yet" |
| Min / Max | The range to set. Make it wide enough to include 3 or more numbers (if too narrow, it is widened and saved) |
| Pin | Towns not to be moved by the buttons below |
| Enemy Lv | The range plus 1 (enemy level is difficulty + 1) |

| Button | What it does |
| --- | --- |
| Smooth | Sets the starting town (number 0) to the range of "Starting town" (default 1 to 5) and the town reached through the most roads from the start to the range of "Farthest town" (default 67 to 76), and moves the other towns to a range of "Width" (default 9) around the average height of the towns they connect to by road. Pinned towns are not moved and are used as anchors. Towns that cannot be reached by road are not moved |
| Reset to game ranges | Returns unpinned towns to their original ranges |
| Fit current quests | Sets towns that have quests to the minimum to maximum of the quests that exist now |

Pressing a button alone does not save.
When you press "Save" below, it takes effect from the next quests made (it works even while the game is running).

The range applies to the 3 initial quests when you first visit a town, and to the 1 quest made when you press `Find quests` (`クエストを探す`) on the board.
Existing quests do not change.
Towns without a range stay as they were.
The upper limit of the range is "Difficulty ceiling" in the `Settings` tab.

The ranges you set go into `state\town_quest_difficulty\<world name>.json`.
They are per-world settings, so they also apply when you recreate a character in the same world.
If you delete it, that world returns to the original ranges.

#### The land grows

In the game without this MOD, a land's difficulty stays as decided when the world was made.
The quests of the first town stay at 3, 4, and 5 however many dozens of times you pass through,
and the goods on the shelves and what can be forged at the blacksmith stop there too.
If you want to get stronger, your only choice is to move to another land.

Each time you clear one quest, this MOD draws a random number from 3 to 10 and stacks it on that land's difficulty (up to the ceiling).

```text
First town (quests 3 / 4 / 5)
  Cleared once (+7)    -> 10 / 11 / 12
  Second time  (+4)    -> 14 / 15 / 16
  Third time   (+9)    -> 23 / 24 / 25
```

The size of the rise differs each time, so even with the same number of clears, how it grows varies by world.
The size can be changed in the settings, and setting the minimum and maximum to the same value makes it fixed.

#### Why stock and crafting rise together

A land's prices and lineup are decided from that land's quest difficulty.
Comparing 3 real saves of worlds and 23 shops,
the `value` of goods on shelves takes no number other than that land's quest difficulty
(completed quests are also in the population. `GAME.md` §2.13.1).

So this MOD touches neither stock nor crafting.
If you raise the quest difficulty, what the game itself decides from it follows.

| What follows | When it starts |
| --- | --- |
| Enemy strength (level is roughly difficulty + 1) | From the next quest you take |
| Rewards, talent, training, and day-labor earnings | From the next quest you take |
| Shop lineup | After the lineup is swapped (`312_shop_restock` swaps it. Without it, it stays as at the first time) |
| Crafted results | After the materials rise (the result's price = the total price of the materials x a multiplier) |

All four have been confirmed in the real game.
In a shop in land 0, weapons and armor with a value of 33, which the original data cannot produce, appeared.
A craft made from materials with value 2 + 8 turned into a dagger with value 27 and attack 116
(`GAME.md` §2.13.1.2 / §2.14.2).

#### Settings

Change them in the `Settings` tab of the settings screen.
The description and default of each item appear on the screen.
To stop the growth and use only the town ranges, set "Most a single land can grow" to 0.
To not use the ranges, turn off "Use the ranges set per town" (the ranges you set remain).

A clear is attached to the land the quest came from.
Even if you finish a quest taken on the road in another town, the land that grows is the one it came from.
Only regular quests are counted; story quests are not counted when cleared.

The counted clears and the original difficulties go into `state\area_difficulty\<world name>x<protagonist>.json`.
A playthrough where the protagonist died and was recreated in the same world grows from empty.
A `<world name>.json` up to version 3 is moved, the next time that world is loaded, to the protagonist currently playing (it is not moved if the same world has another protagonist's record).

```json
{"0": {"cleared": 7, "bonus": 43, "day": 4270,
       "base": {"1": 3, "2": 4, "3": 5, "27": 4}}}
```

`bonus` is the amount of rise stacked on that land.
Because it is random, it cannot be recomputed from the number of clears, so the value itself is kept.
`base` is the original difficulty (the value when this MOD first touched that quest).
New quests are born with the original difficulty, so it is fine to record the value from when it was first touched
(the game picks from the band at the time the world was made, without looking at the current difficulty).
So this MOD raises it again on the spot each time it has a quest made.
If it did not, only the one just made would be offered at its original difficulty.

#### It does not remain in the save (by design)

What it rewrites is only one place, the list of quests during play.
This does not remain in the save, so when you load, the difficulty returns to the original.
The part that returned is rewritten for the whole world right after the save is loaded,
so from the player's side it looks continuous.

When it is rewritten:

| When | Where |
| --- | --- |
| Right after loading a save | All lands in the world |
| When a quest is searched for and newly made | That quest (new quests are born with the original difficulty) |
| Right before taking a quest | That land |
| When the board is opened | That land |
| When a quest is cleared | That land |

The reason for fixing the whole world at load is the readers that do not pass through the board.
The shop lineup directly reads "that land's quest difficulty".
If only the town whose board you opened were fixed,
the shops of towns you have not been to yet would make goods at the original level.

Because it does not remain in the save, there are these advantages.

- If you remove the MOD, the save stays as it was. You need not do anything to remove it
  (`Put the difficulties back` (`上げた分を元に戻す`) is for when you want to restore the game that is running now)
- A miscalculation by the MOD cannot corrupt the save. If something goes wrong,
  delete `state\area_difficulty\<world name>x<protagonist>.json` and that playthrough returns to the original

In exchange, what holds the continuation is `state\` (the number of clears and the original difficulties).
If you delete it, that playthrough's growth returns to the original.

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| It does not rise | `out\area_difficulty.log`. A line in the form `clear: 土地 0 は 4 回目（3〜10 から +7 を引いて、いま +27）` (land 0, 4th time, drew +7 from 3 to 10, now +27) appears every time. If it does not appear, the clear is not being counted |
| Only a freshly made quest is low | The `search:` lines in the same log. If `プロンプトへ渡す難易度 3 -> 23` (difficulty passed to the prompt 3 -> 23) and `依頼 N 難易度 3 -> 23` (quest N difficulty 3 -> 23) appear as a pair, it is working (new quests are born with the original difficulty, so this MOD raises it again at each generation) |
| I cleared a quest but it was not counted | `終わった依頼の土地が読めなかった` (could not read the land of the finished quest) in the same log. This is the case where the quest has no `neighboring_settlement_id`, and that time is not counted |
| Only one land stopped rising | `上限に届いた` (reached the ceiling) in the same log, or `いま +60` (now +60) in the `clear:` lines not moving. It has reached "Most a single land can grow" or "Difficulty ceiling" |
| The shop lineup does not rise | The lineup stays as at the first time until it is swapped. Install `312_shop_restock` (if installed, wait for `restocked:` in `out\shop_restock.log`) |
| The difficulty rises but the challenge does not change | Enemies change from the next quest you take. A quest you have already taken stays as it was at the time of acceptance |
| It does not follow the town ranges | `out\town_quest_difficulty.log`. Lines in the form `初訪問: 土地 9 range(1, 77) -> 8〜12 を引いた [10, 8, 12]` (first visit: land 9, range(1, 77), drew from 8 to 12: [10, 8, 12]) or `探す: 土地 9 randint(1, 76) -> 8〜12 を引いた 11` (search: land 9, randint(1, 76), drew from 8 to 12: 11) appear every time. If `範囲を決めていない` (no range set) appears, that town's range in that world is not saved |
| No world appears on the settings screen | Worlds without `worlds\<world name>\world_data.json` do not appear |

### `319_battle_tactics`: Turn battle into a multi-turn contest

In the game without this MOD, the higher the level, the more battle becomes "whoever hits first ends it with one blow".
The reason is that damage is a subtraction, "attack - defense" (`GAME.md` §2.10.2).
If attack exceeds defense by a little, it overshoots HP in one blow, and if it falls short by a little, only 1 point gets through.

With this MOD installed, attack and defense stay the game's own values, but the way they take effect becomes a division.
If defense equals attack, half gets through; if attack is 3 times defense, one quarter gets through.
The all-or-nothing choice between ending in one blow and taking no damage disappears, and "stronger opponents hurt more, tougher opponents let less through" shows up naturally.
On top of that, enemy HP is extended so that ordinary enemies take around 3 hits, and bosses last as long as their HP suggests.

#### Damage calculation

Both attack (the raw score) and defense use the values the game calculated (`GAME.md` §2.10.4).

| Whose attack | Raw score |
| --- | --- |
| Protagonist | 2 x sqrt(attack power x weapon attack power) x judgment coefficient |
| Enemy / party member | 2 x attack power x judgment coefficient |

Attack power is strength (intelligence for magic) x a level coefficient, so an enemy with high strength hits harder.
Defense is, for an enemy, the average of the six ability scores x a level coefficient, and for the protagonist, the defense of the armor.

The damage of one hit is as follows:

    raw score x raw score / (raw score + defense) x referee modifier

The game without this MOD does not include the referee's modifier (such as "the situation is favorable, x1.5") in the numbers.
In this MOD, the modifier also affects damage.

#### The weight of a blow is judged by the AI referee

In this game's battles, an AI referee watches every attack and
judges "how heavy this blow is" in five levels.
The judgment affects the raw score through the game's own coefficient:

| Referee's judgment | Raw score coefficient | Effective value with defense factored in (weak = 1) |
| --- | --- | --- |
| weak | 1.0 | 1 |
| normal | 1.2 | 1.3 |
| strong | 1.5 | 1.7 |
| very strong | about 1.95 | 2.3 to 2.5 |
| extreme | about 2.45 | 2.9 to 3.4 |

With divisive defense, a heavier blow pierces defense more, so the effective difference is wider than the coefficient.
The description of how you fight (hitting a weak point, following up after breaking their stance) moves the referee's judgment, and the judgment moves the damage.
The game's raw score has a fluctuation of about 5%, so the number differs slightly each time.

#### Enemy HP, equipment, and training

Enemy HP becomes 2.5 times at the start of a battle (the "Enemy health" setting).
An enemy's blow is held down to 12% (the "Enemy blow strength" setting).
Extending HP also increases the number of times enemies act, so each blow is made smaller by that amount to match the wear and tear of one quest.

A guideline for a protagonist who fights with normal attacks, with ability scores built by putting just a few talent points at creation (strength 16, endurance 15) (the estimate in VERIFICATION.md §3.77):

| Level | Protagonist's blow / ordinary enemy's HP | Ordinary enemy's blow / protagonist's HP | Solo (level-appropriate gear) | Solo (gear one step stronger) | With 1 party member |
| --- | --- | --- | --- | --- | --- |
| 5 | 69 / 215 | 3 / 120 | falls | 4/10 of HP | 3/10 |
| 20 | 191 / 567 | 8 / 300 | falls | 7/10 | 3/10 |
| 45 | 404 / 1227 | 16 / 600 | falls | 9/10 | 3/10 |
| 65 | 552 / 1822 | 25 / 840 | falls | falls | 3/10 |

(One quest is 5 battles. The share of HP lost when not using healing or the guarding stance)

- Solo, you lose the war of attrition with level-appropriate gear. With gear one step stronger (+10 in quest difficulty), you get through
- The strength of gear plateaus around difficulty 76 (`GAME.md` §2.13.2). Beyond that, solo is carried by training.
  With +5 on all ability scores, you get through at any level with level-appropriate gear
- With one party member along, you lose about 3/10 of your HP in one quest at any level

The feel varies greatly with the ability scores assigned at character creation (HP is proportional to endurance).
With 1 party member and level-appropriate gear, the HP lost in one quest is a bit over 4/10 for the default build with no talent points assigned (11 across the board), a bit over 3/10 for the build in the table above,
just under 2/10 for a build with many points stacked (around 22), and a bit over 1/10 for a build that concentrates endurance and strength up to 30.
The more talent points you stack, the easier fighting becomes.

If it feels too easy, raise "Enemy blow strength". If you want longer battles, raise "Enemy health".

#### Level difference is a "difference in class"

An opponent of higher level is tough just from the game's own numbers (attack, defense, HP) growing with level.
However, that gap is larger early on and smaller late (1.7 times between levels 10 and 20, 1.15 times between 60 and 70).
To keep a higher-class opponent a higher-class opponent in the late game too, when the levels are far apart, a multiplier is applied to the damage dealt by the upper side:

| Level difference | Treatment | Effect (default) |
| --- | --- | --- |
| Up to 10 | Fair | No multiplier |
| 15 | Fearsome foe | Damage dealt by the upper side x1.5 |
| 20 or more | A different class | Upper side x2 |

In between, it takes effect gradually (it does not change suddenly with a 1-level difference). The damage of the lower side is not reduced.
With 1 party member and level-appropriate gear, from Lv45 onward you lose more than 9/10 of your HP against someone 15 levels above, and fall against someone 20 above.
Up to Lv30, you already fall at 15 above (because the gap in the game's numbers is large).
Both the thresholds and the multipliers can be changed in the settings.

#### Dodging attacks (evasion and reading)

In the game without this MOD, attacks always hit, and the protagonist's agility and judgment (wisdom) do not affect the battle numbers.
In this MOD, when taking an enemy's attack:

- **Evasion**: the higher your agility is than the attacking enemy's, the more likely you dodge the attack (0 damage)
- **Reading**: the higher your judgment, the more you avoid the vital spot and take half the wound

| What decides it | Effect (default) |
| --- | --- |
| The difference in agility (judgment for reading) | 2.5% per point. This part caps at 50% |
| Level difference | An attack from a lower-level enemy is 3% easier to avoid per level, and an attack from a higher-level one is harder by the same amount |
| Total | Up to 90% (however large the difference, 1 in 10 still hits) |

Enemies' agility and judgment are around 11 to 14, so with agility 30 you dodge a bit over 4/10 of the attacks of an ordinary enemy of the same level.
Against attacks from an ordinary enemy 10 levels below, you dodge 1 in 3 even if you have not invested in agility.
A build with agility and judgment at 30 is about as easy to fight with as a build with endurance at 30 (take it with HP, or dodge it).

Whether you dodge is decided before the AI referee writes the description, and the referee is told "this person dodges".
The description and the numbers do not disagree. When you dodge, "(<name> dodged the attack)" appears after the narration.
When everyone on your side dodged on that action, the screen shake on being hit is also stopped (reading and getting hit do shake).

By default only your side dodges. If you turn the "Enemies dodge too" setting ON, enemies dodge by the same formula.

#### Party members you travel with become fighting strength

A party member's blow is also based on the game's own raw score (from their own attack power) and takes effect by the same formula as enemies.
The game without this MOD does not read party members' weapons (there is an official answer that NPCs do not refer to weapons).
If the equipment slots MOD (`333_equipment_slots`) is installed, party members' weapons and armor count too.
For weapons, half of the same way of combining as the protagonist (ability times weapon, square root) (the "Ally gear rate" setting, default 50%) is added to the raw score,
and for armor, half of the defense is added to their own defense. Both are additions, so weak equipment never makes them weaker.
You can check with `weapon=能力x武器` (ability x weapon) and `armor=` in the `hit:` lines.

#### Poison and ability drops take effect

The referee often narrates status ailments such as "your legs are caught in the mud and your strength drops",
but in the game without this MOD that is only text and the numbers do not move.
With this MOD installed:

- Damage over time such as poison eats away at HP every turn (but it alone does not kill.
  The finishing blow is delivered by someone's attack). If `308_battle_damage_display` is installed,
  "<name> gained <status ailment> (small damage every turn)" appears the moment it is applied,
  and every round "<name> took 29 damage from <status ailment>" appears, even showing what the damage was from.
  The referee's explanatory text ("mud creeps up from their feet") does not tell you the effect when read,
  so the status ailment's description is replaced with a short sentence such as "small damage every turn"
- Raising and lowering abilities affect damage dealt and damage taken (+-10 to 40%).
  If `308_battle_damage_display` is installed, the moment it is applied,
  "Goblin Scout gained Weakened Strength (reduces damage dealt)" appears
- Buff and debuff skills ("raise your own agility", "lower the enemy's wisdom", and so on) work the same way.
  The duration is the number of turns written on the skill. In the game without this MOD, this too was only text, and although 4/10 of the party's and enemies' actions are such skills, the numbers did not move.
  What stops stacking the same buff is `137_fix_npc_skill_uses`
  This applies to the protagonist's skills too (version 26)
- Poison and healing over time put on by a skill also move HP every turn (version 26).
  Enemies' poison skills do the same, so you lose more HP than in the previous version

If you remove the MOD, it returns to the original "text only". Nothing extra remains in the save.

#### You can "Guard"

- The battle skill button becomes `Skill / Guard` (`スキル・防御`), and `Guard` (`防御`)
  is listed in the list that opens (in the order of skill 1, (skill 2), Guard, Cancel).
  Pressing it uses one action to brace yourself, and until you next act, the damage you take
  is halved. Use it in a scene where a boss seems to be charging a big attack.
  The reason no button is added directly to the battle screen is that a fifth button would overflow to the right
  and overlap the display on the right side
- Even without using the button, typing a defensive sentence such as "raise my shield and take it" into free input
  gives the same stance. The referee picks up the description
- The Guard button's turn deals damage to no one.
  The referee may describe an enemy's attack and put its damage as the guarding side's action (hurting yourself, or cutting an enemy just by guarding), so damage on that action is not applied.
  An action typed into free input such as "cut at them while raising the shield" still deals damage as before
- Pressing the Guard button repeatedly ignores the second press (until the next skill list appears)

#### Attacks and skills do not cut down party members

The target of a normal attack or skill is chosen not by the player but by the AI referee.
The referee sometimes cuts an enemy in the narration but makes only the target a party member or yourself.
An area attack may hit party members, and a buff on yourself may be applied to an enemy.
In the game without this MOD, damage goes to party members.
For the protagonist's and party members' normal attacks and skills, this MOD redirects the target to the correct side for each effect:

- If an effect aimed at enemies is hitting allies, it is aimed at enemies. For a single target, the enemy whose name appears in the narration (the first enemy if there is none); for an area effect, all enemies
- If an effect aimed at yourself or allies (a buff or healing) is applied to an enemy, the enemy is removed. If no one remains, the user themself for a self-effect, or all allies for an area effect

Damage to allies that the referee narrates as a counterattack or weapon recoil is kept because it matches the description.
However, it is held down to the same rate as an enemy's blow (the setting "Enemy blow strength").
The part that comes back to the user stops at 1 HP, so no one falls to their own recoil.
Actions typed into free input are not redirected, since they may be written aimed at allies.
If you cut a party member down through free input, it lands at full strength.

#### Settings

| Item | Default | Meaning |
| --- | --- | --- |
| Enemy health | 250% | Multiplied onto enemies' max HP at the start of a battle. 100 is as in the game |
| Enemy blow strength | 12% | Multiplied onto enemies' blows, and onto the part of your side's blows that lands on your own side. The higher it is, the tougher it gets |
| Guarding reduces damage by | 50% | The amount subtracted from damage taken from after you "Guard" until you next act |
| Level gap counted as fair | 10 | No level-difference multiplier up to here |
| Level gap of a fearsome foe | 15 | At this difference the whole "fearsome foe multiplier" applies |
| Level gap of a different class | 20 | At or beyond this difference, a region where there is no contest |
| Fearsome-foe multiplier | 150% | Applied to the damage dealt by the higher-level side. The lower side is not reduced |
| Different-class multiplier | 200% | The multiplier at a "different class" difference |
| Ally gear rate | 50% | When the equipment slots MOD is installed, party members' weapons and armor are added to blow and defense at this rate. 0 is as in the game without this MOD |
| Make poisons and stat drops real | ON | When OFF, it returns to text only, as in the game without this MOD |
| Add Guard to the skill list | ON | The skill button becomes `Skill / Guard`. Even when OFF, defense by free input works |
| Keep basic attacks below skills | ON | Instructs the AI that judges the protagonist's normal attack to express a blow's weight by the modifier and not pile on additional big damage. When OFF, the prompt is as in the game without this MOD |
| Allies dodge attacks | ON | Evasion by agility, reading by judgment (half the wound) |
| Enemies dodge too | OFF | Enemies dodge by the same formula |
| Dodge chance per stat point (%) | 2.5% | The rate for each point that agility (judgment for reading) is higher than the attacking side's |
| Cap from stats (%) | 50% | The cap on the stat-difference part. The level-difference addition against lower-level enemies is added on top (the total is at most 90%) |
| Dodge chance per level (%) | 3% | The rate at which attacks from lower-level enemies become easier to avoid |
| Stronger foes are harder to dodge | ON | Against higher-level enemies, it becomes harder to avoid at the same rate |

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| Damage is as large as the original | `out\battle_tactics.log`. A `hit:` line (raw score, defense, level, final value) appears for each hit that took effect. If `unmatched` appears instead, this MOD cannot read the shape of that battle = report with the log attached |
| Enemy HP has not been extended | The `enemy hp:` lines in the same log. One line per enemy appears at each battle start. If it does not appear, that enemy's HP deviated from the game's formula (endurance x 4 x level coefficient) (another MOD changed it first, for example), so it was not touched |
| "Guard" does not appear in the skill list | The `guard into the skill list at N:` line in the same log. A list of the buttons that line up appears, so if the screen is not as expected, report with that line attached |
| Pressing Guard does not bring the enemy's turn | The `battle input spec:` line in the same log. If something other than `BattlePhaseManager` appears, that screen is not supported, and only the stance is applied and no action is consumed (`guard button (no turn)`) |
| Status ailments are still only text | If there is no `restored ...` in the same log, it was an occasion where the referee did not attach contents to that status ailment (nothing that does not exist is made). Also check that "Make poisons and stat drops real" is not OFF |
| Normal attacks are as big as skills every time | Often seen with local models. If `basic attack: asked the referee` appears in the same log, the prompt has arrived (piling on anyway is the model's habit). If it does not appear, check that "Keep basic attacks below skills" is not OFF |
| The description shows a dodge but I took damage (or the reverse) | In the same log, `evasion rolled for …` shows each person's rate for that action, `evasion: told the referee` shows what was told to the referee, and `EVADED` / `grazed` appears at the end of the `hit:` line. If it was told but the referee described a hit, that was a time the model did not follow the instruction |
| A party member was cut by an attack or skill | The `target fixed:` lines in the same log show the effects that were redirected. If it does not appear, that damage was not the main body of the attack but an additional effect the referee added (a counterattack, for example), or an action from free input |
| The screen shook even though I dodged | The `shake:` lines in the same log. If `passed (no recent ally hit)` or `passed (in the action, no ally hit yet)`, the timing at which the game shook was outside the range the identification covers (within one action, or 1.5 seconds after it closed) |
| I want to see the damage numbers on screen | If you install `308_battle_damage_display` together, the changes line up for each action |

### `320_guild_adventurer_recruit`: Replenish adventurers at the guild

The game without this MOD creates 3 adventurers for a town at the land's first generation and never replenishes them.
Once they dwindle through hiring or deaths, `Talk to adventurers` (`冒険者達と話す`) at that town's guild
stays deserted from then on.

This MOD adds a `Recruit adventurers` (`冒険者を募集する`) button when the number of adventurers you can talk to in the list is at or below the set number.
Pressing it has the LLM write one new adventurer (up to 3 by setting)
and puts them in that town's guild.
The name, background, personality, manner of speech, and appearance are written on the spot,
and the strength is matched to the land's level (the higher of the adventurers present and the quest difficulty).
If the land has grown through `318_`, the adventurers who come are stronger by that much too.

| Setting | Meaning |
| --- | --- |
| Offer recruiting at or below | Default 1. The button appears only when the number of adventurers you can talk to in the list is at or below this. With 0, it does not appear until no one is left |
| Adventurers per recruit | Default 1. It waits for one LLM generation per person, so the more there are, the longer recruiting takes |

Recruiting costs no money.
While generating, the button shows the "..." waiting display (about ten-odd seconds to a minute per person, depending on the LLM's speed).

You can talk to the adventurers who come, and hire them and take them along, just like the others.
When you part ways, they go back to the list at that town's guild.
HP, skills, and the portrait are made empty and filled in by the game itself the first time you talk or fight.

#### When you remove the MOD

Recruited adventurers are not written to the save or to the world's data. They are recorded in `state\modnpc\<world name>×<protagonist>.json`.
Remove the MOD and they are gone; put it back and they return.

- Those in your party are gone too, along with the items you gave them.
  Before removing the MOD, take the items back and part ways
- If you save in the middle of a conversation with one and remove the MOD, you continue from the screen before the conversation

They do not appear in tools that read the save (the save editor, or the carryover of `323_`).
Adventurers recruited up to version 9 remain in the save as the game's own people, and do not disappear even if you remove the MOD.

When the name the LLM answered overlapped an existing person and was renamed,
that name is recorded in `state\adventurer_recruit\<world name>x<protagonist>.json`,
and from the next recruitment it is listed in the prompt as an "unusable name".
Up to the 10 newest are recorded.

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| The button does not appear | Whether `out\adventurer_recruit.log` has an `offered` line. If not, the number in the list is above the setting, or the screen is not being recognized as the adventurer list |
| Nobody comes when I press it | The `mod_adventurer_recruit:` line in the same log. When the LLM's response could not be read, `募集をかけたが、応じる者は現れなかった。` (you put out a call, but no one answered) appears and nothing is made |
| After moving to another town, the shopkeeper has become a recruited adventurer (people recruited up to version 9) | `make_npc` before loader 1.9.0 did not advance the game's numbering registry `index['npc']`. The game assigns ids from there when generating a town, so they overlapped the recruited adventurer's id and replaced the shopkeeper's raw data (`GAME.md` §2.23). If a `make_npc: index['npc'] -> N` line appears in the same log, it is the fixed version |
| They come with a name different from the one the prompt answered | `120_` renames names that overlap an existing person before they are born. The `generate_character:` lines in `out\npc_name.log` show the names before and after and the person they overlapped. The pre-rename name is listed from then on under "unusable names" in the prompt (the `was renamed` lines in the same log) |
| It was made but does not appear in the list | The `modnpc: ... is in the world (hireable)` line in the same log. If there is none, the adventurer was not made. If there is `no adventurer roster in area`, they could not be put on the town's roster |
| A recruited adventurer is gone | Whether `out\modloader.log` shows that applying `320_guild_adventurer_recruit` failed. If you delete the record in `state\modnpc\`, they do not come back |
| I can recruit many times in the same town | By design. However, the button appears only when the list is at or below the set number, so it does not grow without limit |

#### LLM usage

- Setting "Adventurers per recruit": 1 request (roughly 1,500 tokens) per adventurer recruited

### `321_area_chronicle`: Update the area's situation (the guide text changes when a quest is cleared)

When you clear a quest, that land's guide text changes.
If you clear a quest that lifts the fog from a marsh, the description of the fog disappears from the guide text from then on,
and conversations and quest generation read the "actually changed land".

The game without this MOD also has a recording mechanism.
Each time a quest is cleared, a 1 to 2 sentence summary goes into `achievements` of `area_history`,
and even changes in the land's state are written at the granularity of "the marsh fog has cleared".
The full text is also included in the conversation prompt every time.
Even so, the number of times an NPC mentioned it on their own was 0/775 (`GAME.md` §2.24).
So this MOD rewrites the original text of the land's description (`Area.descriptions`)
that readers read every time.

```text
Quest cleared -> new deeds + current guide text -> the LLM rewrites it (separate thread)
              "Weave in the change. Do not change the land's identity. Keep the length"
           -> replace the running Area.descriptions
           -> state\area_chronicle\<world name x protagonist name>.json (reapplied at load)
```

There are two `descriptions`, and replacing them reaches all readers at once.

| What | Where it is rendered |
| --- | --- |
| `overview` (1 sentence) | Included character-for-character every time in the `【土地情報】` (land info) of conversations |
| `facilities` (several sentences) | Included in the four managers for quest generation and summarization |

#### The compilation input is "only new deeds"

Only the deeds that increased after the record (`done`) are passed.
Old deeds have already been woven into the text by earlier compilations,
so passing everything every time would apply the same change many times.
When many have increased at once, it is narrowed to the most recent count (a setting), and the narrowing is written to the log.

Even if you exit the game without compilation running, nothing rolls back.
`done` has not advanced, so it recovers at the next check on arrival, day passing, or clear.

There are conditions for accepting a rewrite. An empty field and a text longer than twice the original length
(with a minimum of 100 characters for the overview and 300 characters for the facilities as the lower bound) are discarded,
and the previous text is kept. The full guide text is included in the prompt every time,
so if the text grew at every compilation, the prompt would bloat.

#### Nothing is written to the save or to world_data.json

The game rewrites `world_data.json` at every save during play.
Guide text that gets into it carries over to the next protagonist started in the same world, so this MOD does not write to it.
The runtime dict may be shared with the side that is written out to `world_data.json`,
so rather than rewriting its contents, it makes a new dict and replaces the whole attribute.

The replacement does not remain in the save, so when you load, the guide text returns to the original.
The part that returned is reapplied from `state\` at load,
so from the player's side it looks continuous. The advantages are the same two as `318_`.

- If you remove the MOD, the world stays as it was. You need not do anything to remove it
- If something goes wrong, delete `state\area_chronicle\<world name x protagonist name>.json`, and
  that protagonist's guide text returns to the original (the record of deeds belongs to the game, so it is not deleted)

The record is kept per protagonist. If you recreate the protagonist in the same world, the guide text starts from the original text, and
only that protagonist's deeds are woven in.
A record made by an earlier version with only the world name (`<world name>.json`) is moved, when found, as belonging to the protagonist currently playing, and the original file is deleted.
If that world has a record of another protagonist's playthrough, it might have been that protagonist's record, so it is not moved (`TECH.md` §5.4).

#### Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Deeds handed to one compilation | 5 | The cap when many not-yet-woven deeds are found at once |
| Allow mentions in the opening line | OFF | A supporting measure that adds one line to the copy's profile only for the first line of a conversation. It is added only in lands that have a chronicle |
| The line added to the opening | The disclaimer text above | If emptied, nothing is added |
| Log the runtime shape | ON | Writes the keys and lengths of `Area.descriptions` to the log only once per launch |

The first-line addition is OFF by default so that the default is the behavior without this MOD, and
so as to first measure whether mentions increase with only the guide text replacement (the baseline before intervention is 0/775).

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| The guide text does not change | `out\area_chronicle.log`. After a clear, `編纂を予約:` (compilation reserved) and `編纂できた:` (compilation done) appear as a pair. If `新しい功績が現れなかった` (no new deed appeared), it was not in time for the game's summary wait (it recovers at the next arrival or day passing) |
| The changed text returned at load | `load: 周回 … を当て直した` (load: reapplied playthrough ...) in the same log. If it does not appear, there is no record in `state\area_chronicle\` |
| The rewrite is poor | The prompt and the response remain as they are in `output_data\<world>\<PC>\mod_area_chronicle\`. Look here to see whether it is just rearranging the events |
| The replacement itself has no effect | The `descriptions:` line in the log. If a non-dict form appears, the replacement is not possible in this version of the game |

#### LLM usage

- With the MOD enabled: 1 request (roughly 1,500 tokens) each time you finish a quest

### `322_battle_bgm`: Choose and play battle BGM from tracks you place

In the game without this MOD, the battle BGM is fixed to the single track `Assets\sounds\musics\battle\1. Echoes of Valhalla.mp3`.
To change it, you have no choice but to overwrite it with a file of the same name.

With this MOD installed, one track is chosen and played for each battle from the tracks in the following two places.

| Place | What to put there |
|---|---|
| `<game>\Assets\sounds\musics\battle\` | Where the game's original tracks are. You may add to it |
| `<loader>\state\musics\battle\` | Where you place tracks you want to add. You need not touch the game's folder |

`.mp3` / `.ogg` / `.wav` are supported. If the same name is in both, the `state\` one plays.

Merely placing a track does not make it play. Only tracks you put into "Use" on the settings screen become candidates,
and in a kind of battle where none are put in, the game's original track plays.

The tracks in use can differ per world.
Pick a world under "Editing" on the settings screen and put tracks into "Use", and that world chooses from those tracks.
This is decided per kind of battle: a kind of battle with no tracks in use on the world's side plays the "All worlds" tracks.

| The world's side | The all-worlds side | What plays |
|---|---|---|
| Has tracks in use | (not looked at) | The world's tracks |
| No tracks in use | Has tracks in use | The all-worlds tracks |
| No tracks in use | No tracks in use | The game's original track |

Worlds with the same name share the same settings.

#### The settings screen

In the loader's settings screen, select this MOD and press `Settings…` (or the "Settings" column of the list), and
this MOD's own screen opens in place of the usual settings dialog (`TECH.md` §3.12).
You may also open it directly with `python runtime\mods\322_battle_bgm\tool.py`.

- Under "Editing", choose "All worlds" or one of the worlds that have a save.
  Switching keeps what you are editing, and `Save` writes it all together
- There are three tabs (Normal battles / Boss battles / Arena battles). Every tab has two columns, left and right: the left is all the tracks placed, and the right is the tracks used in that kind of battle.
  Double-clicking on the left (or `Use >>`) moves it to the right, and double-clicking on the right (or `<< Drop`) removes it
- The weight of a track selected on the right is changed in the field below. The Chance column shows the share against the total weight on the spot
- A track selected in a list can be played with "▶ Preview" (Space in a list also plays and stops it). It stops with "■ Stop" or when the window is closed. Only one track plays at a time. The track that plays is the one last selected in a list of the open tab
- The field above a list can narrow down by column (the track name by partial match, the location by selection, the weight by lower bound). Narrowing changes only the display, and
  "Use all / Drop all" applies only to the tracks being displayed
- `Save` writes to `state\musics\battle\playlist.json`, `state\musics\battle\worlds\<world name>.json` of the worlds you changed, and `settings\mod_settings.json`.
  Even if you save while the game is running, it takes effect from the next battle
- The size and position of the window are remembered (`tool_window` in `settings\gui.json`)

| Kind | When |
|---|---|
| Normal battles | Encounters during quests, fights started in conversation, guards |
| Boss battles | The final boss battle of a quest |
| Arena battles | Arena matches |

| Setting | Meaning |
| --- | --- |
| Weight given when a track is put in use | Default 100. The initial value when a track is moved to the right (use) on the settings screen |
| Do not pick the same track twice in a row | Default on. Works only when there are two or more candidates |

#### The meaning of weights and `playlist.json`

Weights are ratios, and the share against the total of the same kind becomes the probability. If you make the total 100, the numbers you wrote are directly percentages.
`0` means it does not play in that kind.

You may also write `state\musics\battle\playlist.json` directly without using the screen.

```json
{
  "tracks": {
    "1. Echoes of Valhalla.mp3": {"normal": 70, "boss": 0,   "colosseum": 50},
    "Decisive Battle.mp3":        {"normal": 0,  "boss": 100, "colosseum": 0},
    "Applause.mp3":               {"normal": 30, "boss": 0,   "colosseum": 50}
  }
}
```

- A track that is found is added at the next battle (or the next injection) as a row with weight `0`. The numbers you wrote are not erased
- A row that is in the file but whose track is missing is not deleted (the numbers remain even if you take a track out temporarily)
- Per-world settings go in `state\musics\battle\worlds\<world name>.json` in the same form.
  There you only need the rows of the tracks in use, and found tracks are never added to it

#### Troubleshooting

The log is the `[BGMPICK]` lines in `out\battle_bgm.log`. One line per battle,
listing the chosen track, the kind, the deciding factor, and the flags at that time.
At the end of the line, `scope=` tells whether the track was chosen from the world's settings (`world`) or the all-worlds settings (`global`), and `world=` is the world name at that time.

| Symptom | What to do |
|---|---|
| The track does not change | Check whether `[BGMPICK]` lines appear. If they do not, check whether `322_battle_bgm` is in `applied` in `out\modloader.log` |
| `no candidate:` appears | There is no track put in "Use" for that kind, or a track name in `playlist.json` differs from the file name. `pool=0` is the sign |
| `FAILED` appears | The file exists but could not be played. The exception is in the ERROR just before in `out\modloader.log`. The format is not supported |
| `boss by flag in_boss_battle` in a normal battle | `in_boss_battle` has not been cleared. If `pending=` on the line is `None`, it is a flag that was left uncleared (VERIFICATION.md §3.42) |
| A track chosen for a world does not play | If `scope=` on the line is `global`, that kind of battle has no tracks in use on the world's side. Also check that `world=` is the name you picked under "Editing" |
| `playlist.json にある曲が見つからない` (a track in playlist.json cannot be found) | You deleted the track or renamed it. Delete the row or fix the name |
| I added a track but it does not appear in the list | The extension is not supported, or it is in a subfolder. Only directly under the folder is looked at. On the screen, use `Reload` (`読み直す`) |
| Pressing `Settings…` does not open the screen | Look not at `out\modloader.log` but at the status line below the settings screen. Either `tool.py` is missing, `tools\modtool.py` is missing (the loader is old), or Python does not have tkinter |

### `323_npc_carryover`: Bring NPCs from another world

NPCs from worlds you have finished playing are written out and made to appear in another world.
Their appearance, persona, and affinity are carried over so that you can talk to them as the same person when you meet again.
What `311_npc_profile_memory` and `403_npc_social_memory` remembered can be carried over too.

A carried-over NPC appears as a traveling adventurer at a guild or inn in some town
when that world is loaded.
When "<name> seems to have drifted into <place> in <land> at the end of a long journey." is shown, they have arrived.

The NPC in the original world does not disappear. It is a copy, so you can bring the same person any number of times.

#### The settings screen

In the loader's settings screen, select this MOD and press `Settings…`, and this MOD's own screen opens (`TECH.md` §3.12).
You may also open it directly with `python runtime\mods\323_npc_carryover\tool.py`.

##### Export

When you choose the source world, that world's NPCs are listed.
The columns are Name / Area / Facility / Job / Category / Level / Affinity,
and the face and persona of the person you select appear on the right.

One world has more than 100 NPCs, so each column has a filter
(the name by partial match, area, facility, job, category, and affinity by selection, level by lower bound).
Everyone whose checkbox at the start is checked can be exported at once.
The checkbox in the header toggles the check of everyone being displayed.

What is exported goes to `state\npc_carryover\<source world name>\<name>.zip`.
One NPC is 2 to 2.5 MB (it holds 6 to 7 portraits).
The format is the same as the save editor's NPC transplant, so a zip exported there can be read as well.

##### Import

The exported NPCs are listed. When you select one, its contents appear on the right, so choose the destination world and press `Reserve Import`.

- If a person with the same name exists at the destination, it cannot be reserved. You can tell on the spot before starting the game
- What is carried over (memory / affinity and relationship / life log) can be chosen per reservation
- A reservation is fulfilled only once, at load. Loading repeatedly does not add more
- A person who had died in the original world does not appear (they are seen off, and it is shown once in the game)
- A person who was a party member in the original world is placed with "traveling with you" removed from the relationship (because they are not a party member at the destination)
- In the list of reservations, rows not yet placed have `Cancel Reservation`, and rows already placed have `Delete Record`.
  The record of an NPC who is still in the world cannot be deleted until you remove them
- To remove just one imported NPC, select their row in the reservation list and press "Remove from This World".
  They are gone the next time that world is loaded, and the game says "<name> has left this world."
  Until you load it, "Keep in This World" cancels the request.
  They are not removed while they are in your party, or during a conversation or battle (the game says so once).
  Part ways, save, and load again to remove them.
  Their affinity, memories and belongings in this world are lost, but the zip stays, so you can bring them in again
- If you start a new protagonist in that world after placing them, the reservation becomes "ended" and is not placed again (the carried-over NPC belongs to the previous protagonist only, and is not in the new protagonist's world).
  A reservation not yet placed is placed in the new protagonist's world

| Setting | Meaning |
| --- | --- |
| Carry over what they remember | Default ON. Copies the persona and the record about you from `311_`, and the social relationships from `403_`, to the new world |
| Carry over affinity | Default ON. When OFF, they start from a first meeting |
| Carry over their life log | Default ON. When OFF, they come with an empty life log |
| Announce arrivals | Default ON. Shows, in in-game text, where they appeared and the reason when they were seen off |

All of these are defaults at reservation time and can be changed per reservation.

#### What is not carried over

- **Items and equipment**. Item ids are assigned per world, and
  prices are tied to that world's economy (`GAME.md` §2.13), so there is little point in moving them.
  The game without this MOD does not give NPCs equipment (all 369 NPCs in 5 real-data worlds were empty)
- **The id in the original world**. It is taken anew at the destination. The other parties in memories are also looked up again by name,
  so memories about someone who is not at the destination are removed

#### When you remove the MOD

You can talk to the NPCs you brought in, and hire them and take them along, just like the other adventurers.
They are not written to `savedata.json` or `world_data.json`. They are recorded in `state\modnpc\<world name>×<protagonist>.json`.
Remove the MOD and they are gone; put it back and they return.

- Those in your party are gone too, along with the items you gave them.
  Before removing the MOD, take the items back and part ways
- If you save in the middle of a conversation with one and remove the MOD, you continue from the screen before the conversation

They do not appear in the save editor, or in this MOD's export list.
To keep someone even after removing the MOD, bring the exported zip in with the save editor's NPC import.

NPCs brought in up to version 8 remain in `savedata.json` and `world_data.json` as the game's own people, and do not disappear even if you remove the MOD or start a new protagonist.
"Remove from This World" does not work on them either. To remove them, delete them in the save editor.

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| I reserved but they do not appear | `out\npc_carryover.log`. If `skipped`, a person with the same name exists, or they had died in the original world and were seen off (it is shown once in the game too). If there is no line, that world's name differs from the reservation's destination |
| I placed them but they were not there when I opened it next | Check that this MOD is on in the settings screen. If it is on, see `out\npc_carryover.log`. If you delete the record in `state\modnpc\`, they do not come back |
| The face or portrait does not appear | That NPC has not had images made yet (they are not generated until the first conversation). If the export screen shows `No face image`, it does not exist in the original world either |
| They appeared under a different name | `120_fix_npc_name_collision` renamed them. This happens when a similar name (a variant spelling or one with a modifier) exists at the destination. The counterpart appears in `out\npc_name.log` |
| The list of worlds is empty | The save location has not been found. The default is `%LOCALAPPDATA%\Darmabeko\Instantale\saves\`. If it is elsewhere, point to it with the environment variable `IML_INSTANTALE_DATA` |
| Memories are not carried over | Check whether "Carry over what they remember" was ON at reservation time. Even if ON, there is nothing to copy if the original world has no record (a world without `311_` / `403_` installed, for example) |

### `324_place_bgm`: Choose and play facility and land BGM from tracks you place

In the game without this MOD, BGM is saved one track per land (`areas[id]["bgm"]` in the save), and the same track continues in inns and guilds alike.
This MOD chooses and plays one track by weight from the tracks you placed: the track of that facility's type when you enter a facility, and the track of that land's type when you are on the streets.
It does not touch battle music (that is the job of `322_battle_bgm`).

| Place | What to put there |
|---|---|
| `<game>\Assets\sounds\musics\` | The original tracks (two levels deep, as in `town\calm\…`, including single tracks directly under it). `battle\` is battle music, so it is not looked at |
| `<loader>\state\musics\place\` | Tracks you want to add. You may create folders under it |

`.mp3` / `.ogg` / `.wav` are supported.
Tracks are told apart by the relative path from `musics\` (`town\calm\Track.mp3`), and if the same relative path is in both, the `state\` one plays.
Merely placing a track does not make it play; only tracks you put into "Use" on the settings screen are candidates.
In a type of facility where none are put in, the land's track continues, and in a type of land where none are put in, the original track plays.

#### Which track plays

Going upward through the levels from where you are now, the track is chosen by the weights of the first level that has even one candidate. Levels are not mixed.

| Level | What decides it | Where to write it |
|---|---|---|
| 1 | That facility (land id and facility id) | `facilities` in `state\musics\place\worlds\<world>.json` (`Per World` on the screen) |
| 2 | The facility type (inn, guild, general store ...) | `inn` / `guild` / `general_store` ... in `playlist.json` |
| 3 | That land (land id) | `areas` in the same `worlds\<world>.json` (same as above) |
| 4 | The land type (town, village, city, dungeon) | `area:town` / `area:village` / `area:city` / `area:dungeon` in `playlist.json` |
| 5 | Nowhere | The original track (the track saved in the land) |

The facility level always comes before the land level (even if you set a town's track individually, in that town's inn the inn's track plays).
Passages (entrance, exit, districts, dungeon places) have no facility level. A diagram is in `priority.html` in the MOD's folder.

The track changes only when the place changes, and it continues when you walk from street to street.
A land's track is remembered as first chosen and is the same next time, while a facility's is chosen again each time you enter (both can be changed in the settings).
A dungeon entered on a quest is a one-time land, so it is not remembered.

#### The settings screen

Press `Settings…` for this MOD in the loader's settings screen (`TECH.md` §3.12), or open it with `python runtime\mods\324_place_bgm\tool.py`.

- The left has two tabs. `All Worlds` is by kind of place (13 facility kinds, 4 land kinds), and `Per World` is a tree of save worlds -> lands -> facilities. When you select one, the right becomes that place's track selection, and the number of tracks appears in the `Tracks` column
- `Per World` is a specification looked at before All Worlds (only that town, only that inn). When you open a world, it reads the save (`savedata.json`) and lists lands and facilities (passages are not shown. The dungeons of quests are grouped under `Dungeons (N)`. Facilities of towns you have not visited do not exist. `GAME.md` §2.31).
  The track the game remembered for a land appears in the heading on the right, and you choose again with `Forget remembered track` (`覚えた曲を消す`). The save is only read, and what is written is `state\musics\place\worlds\<world>.json`
- The right has two columns. The left is all the tracks placed (track name, folder, location), and the right is the tracks used in that place (plus weight and chance). Put in and take out by double-clicking (or `Use >>` / `<< Drop`). The weight is changed in the field below
- A track selected in a list can be played with "▶ Preview" (Space in a list also plays and stops it). It stops with "■ Stop" or when the window is closed. Only one track plays at a time
- The field above a list can narrow down by column (the track name by partial match, folder and location by selection, weight by lower bound). "Use all / Drop all" applies only to the tracks being displayed ("use all of the town's calm tracks" is to narrow the folder to `town/calm` and then "Use all")
- `Save` writes to `state\musics\place\playlist.json`, `settings\mod_settings.json`, and the opened world's `worlds\<world>.json`. Even while the game is running, it takes effect from the next move. The world file is also written by the game (the remembered tracks), so just before saving it is reread and only the specified parts are replaced
- The save location is `%LOCALAPPDATA%\Darmabeko\Instantale\saves\`. If elsewhere, use the environment variable `IML_INSTANTALE_DATA` (the same as `323_`)
- The size and position of the window are remembered (`tool_window` in `settings\gui.json`)

| Kind | Key | When |
|---|---|---|
| Inn / Guild / General Store / Specialty Shop / Blacksmith / Clinic / Town Office / Underworld Office / Arena / Slave Market / Training Facility / Landmark / Freely generated facility | `facility_type` itself | While you are inside that facility |
| Town / Village / City / Dungeon | `area:town` / `area:village` / `area:city` / `area:dungeon` | When you are in a passage, or when the facility level has no candidate |

| Setting | Meaning |
| --- | --- |
| Weight given when a track is put in use | Default 100. The initial value when a track is moved to the right (use) on the settings screen |
| Do not pick the same track twice in a row | Default ON. Works only when there are two or more candidates in the same kind of place. It does not apply to remembered places |
| Remember the track chosen for each area | Default ON. When OFF, it is chosen again every time you enter a land |
| Remember the track chosen for each facility | Default OFF. When ON, the same track always plays in that inn or that shop |

#### The meaning of weights and `playlist.json`

Weights are ratios. The share against the total of the same kind is the probability, and if you make the total 100, the numbers are directly percentages. If `0` or absent, it does not play.
You may also write `state\musics\place\playlist.json` directly without using the screen.

```json
{
  "playlists": {
    "inn":       {"Inn.mp3": 100, "town/calm/Medieval Vol. 2 4 (Loop).mp3": 50},
    "guild":     {"guild/Tavern.ogg": 100},
    "area:town": {"town/calm/The Streets of Baerlon.mp3": 100, "town/lively/Thought and Memory_44.1kHz_16Bit_4-4_T92_Loop.wav": 100}
  }
}
```

- The key is the relative path from `musics\`, separated by slashes. For `state\musics\place\Inn.mp3` it is `Inn.mp3`, and for `state\musics\place\guild\Tavern.ogg` it is `guild/Tavern.ogg`
- A row whose track is missing is not deleted (the numbers remain even if you take it out temporarily)
- If the file does not exist at startup, it is created with all kinds empty

#### Remembered tracks and `worlds\<world>.json`

The track remembered per land goes into `state\musics\place\worlds\<world name>.json`.

```json
{
  "areas": {
    "7": {"name": "Sunlit Fort", "chosen": {"level": "area:town", "track": "town/calm/The Streets of Baerlon.mp3"}}
  },
  "facilities": {}
}
```

To choose again, use `Forget remembered track` on the screen (or delete that land's `chosen`). It also chooses again when you remove that track from `playlist.json`.
The `playlist` in the same file is the content of `Per World`. The facility key is `land id/facility id` (a facility id is unique only within a land. `GAME.md` §2.7). If you change the world name, this file is no longer read (the same constraint as `311_`).

#### Relationship with `104_balance_area_bgm`

`104_` rewrites the `bgm` of new lands in the save to correct the bias. This MOD chooses at the moment of playing and does not write to the save, so they do not conflict (the track that `104_` corrected the bias of plays as the "original track" in places with no specification).
To get the same "unbiased land tracks" with this MOD alone, on the settings screen in "Town", narrow the folder in turn to `town/calm` ... and "Use all" (the same for Village, City, and Dungeon), and leave "Remember the track chosen for each area" ON.
The remaining differences are that the tracks of already-known lands also change once, and that it is a weighted draw rather than least-played-first (the condition for ending `104_` in the future is in VERIFICATION.md §3.48).

#### Troubleshooting

The log is the `[PLACEBGM]` lines in `out\place_bgm.log`. One line each time a track is decided, listing the track played, the level, how it was decided (`picked` / `remembered` / `kept`), the land and facility, and the trigger (`by game` / `by move_phase` / `by poll`).

| Symptom | What to do |
|---|---|
| The track does not change | Check whether `[PLACEBGM]` lines appear. If not, check whether this MOD is in `applied` in `out\modloader.log` |
| `no candidate` appears | There is no track put in "Use" at that place's level. Compare the `area`/`fac` kind on the line with the kind you put it in on the screen |
| `FAILED` appears | The file exists but could not be played. The exception is in the ERROR just before in `out\modloader.log`. The format is not supported |
| The track does not change when I enter a facility | Check whether the line appears with `by move_phase`. If it does and shows `fac ?`, the facility could not be looked up at runtime. If there is no line, `move_phase` could not be hooked |
| The track restarts from the beginning each time I walk the streets | The level and place on the line change every time. If `area ?`, the land id could not be looked up at runtime |
| A different track plays each time I enter a land | "Remember the track chosen for each area" is OFF, or it could not write to `worlds\<world>.json` (`控えを書けなかった` (could not write the saved copy) in `modloader.log`) |
| `playlist.json の … にある曲が見つからない` (a track in ... of playlist.json cannot be found) | You deleted the track or renamed it. Delete the row or fix the name |
| I added a track but it does not appear in the list | The extension is not supported, or it is placed under `battle\`. On the screen, use `Reload` |
| No worlds are listed under Per World | The save location has not been found. The line at the bottom of the screen shows where it looked. If elsewhere, point to it with the environment variable `IML_INSTANTALE_DATA` |
| I set it in Per World but it has no effect | Check whether the level on the line is `world:facility:…` / `world:area:…`. If not, the world name differs (compare the file name in `worlds\` with the world name in the log), or that place's specification has no candidates |
| Pressing `Settings…` does not open the screen | The status line below the settings screen. Either `tool.py` is missing, `tools\modtool.py` is missing (the loader is old), or Python does not have tkinter |

### `325_road_opening`: Open new roads connecting towns

One entry, `Find a new road` (`新たな道を探す`), is added to the `Travel Elsewhere` (`他の土地へ行く`) list, and pressing it lists the towns not yet connected, with the price and road difficulty.

```text
Sunlit Fort (Enemy Lv 21-30)
Windsong Village (Enemy Lv 4-6)
Find a new road              <- added
Cancel
    ↓
Fog Fortress City (4,000G / Difficulty 14)
Golden Desert (6,000G / Difficulty 22)
Cancel
    ↓
Pay to commission it (4,000G / 14 days)  Pay to commission opening it. The road opens after 14 days (you do not travel)
Open it yourself (Difficulty 14)         Take the quest on the road. Clearing it opens the road and you arrive at that town
Cancel
```

An opened road connects both directions, and from then on it is listed in the game's original `Travel Elsewhere`. You can go on foot or by carriage (the days and fares are as before. The settings of `314_` apply). There is no way to close one (blockade or collapse).
The towns of a world without this MOD form a tree with three straight roads extending from the starting point, and this MOD adds branches of your own choosing to that tree. The LLM never opens roads on its own.

#### Price and difficulty are decided by distance

It follows the shortest route over the current connections and adds by the number of towns in between (opened roads are counted too).

| | Formula (default) |
| --- | --- |
| Price | 2,000G + 1,000G x number of towns in between |
| Difficulty | base + 2 x number of towns in between |

The next-but-one town (1 town in between) is 3,000G, and the tip of a branch on the opposite side of the tree (5 towns in between) is 7,000G.
The base is chosen the same way as `307_`: drawn from between the current location's and the target's appropriate levels (default), match the target, or the higher. The appropriate level is the average of that town's quest difficulties (the same as the band of `133_`), and for a town you have not visited there are no quests, so it is decided by the current location alone.
A town cut off from the travel network (a town just added in the editor) has no route, so its "number of towns in between" is the fixed value in the settings (default 5). For that town, `Find a new road` is the only regular entrance.

#### Commissioning takes days

You pay on the spot, and "You paid 4,000G to commission a road to Golden Desert. It opens in 14 days." is shown.
The number of days is a setting (default 14. With 0, it opens on the spot after payment). The due date is counted in in-game date, and when days advance through travel or lodging, it opens and the single line "A road connecting the starting town and Golden Desert has been opened." is shown.
Until the due date you cannot pay for the same town twice, nor open it yourself. It stays among the candidates, and choosing it shows "Commission already placed. N days until it opens" and returns you to the destination list.
Conversely, you cannot commission for a town where a quest for the road is posted by opening it yourself (whether before or after you take it) ("a quest is posted. Clearing it opens the road"). If you abandon that quest or take another quest, you can commission. If a commission and a completion overlapped on the same road, the remaining side would open it once more and the payment would be wasted.
The commission remains in `commissions` of `state\road_opening\<world name x protagonist name>.json` and continues even after you close the game.
The game's own save runs right after you pay. The commission and the road become a file immediately, but your money enters the save only at the next save, so if you finish without saving, only the road remains for free.

#### Opening it yourself works like `307_`

One quest on the road is made on the spot, and the usual quest-taking screen opens. After you complete it and press `Return` (`帰還する`), the road opens right after you receive the reward, and you move to that town (14 days).
If you abandon it, the road does not open and you stay at the starting point. If your stamina is below one third, it is refused (commissioning is not refused).
At the end of the quest description, "Note: Clearing this quest will open a road connecting "A" and "B" and move you to "B"." is added.
It works without `307_area_move_dungeon`, and installing both causes no interference.

#### Nothing is written to the save

An opened road is recorded in `state\road_opening\<world name x protagonist name>.json` and reapplied at every load. Nothing is written to `world_data.json` or the save, so removing the MOD returns the connections to the original, and deleting `state\` also deletes the opened roads.
Since the record is per protagonist, if you recreate the protagonist in the same world, the roads start from the original connections.
A record made by an earlier version with only the world name (`<world name>.json`) is moved, when found, as belonging to the protagonist currently playing, and the original file is deleted.
If that world has a record of another protagonist's playthrough, it might have been that protagonist's record, so it is not moved (`TECH.md` §5.4).
When a road is opened by commission, one entry, "A new road linking A and B was opened.", is added to that land's deeds. For a completion, the quest clear itself becomes the deed, so none is added.

| Setting | Meaning |
| --- | --- |
| Label of the added button | Default "Find a new road" |
| Base price of a road | Default 2000 (the price of commissioning) |
| Added per town in between | Default 1000 |
| How the base difficulty is picked | Default "drawn from between the current location and the target". "Match the target" and "The higher" can also be chosen |
| Difficulty added per town in between | Default 2 |
| Flat difficulty offset | Default 0 |
| Hops assumed for an isolated town | Default 5 |
| Label of the commission button | Default `Pay to commission it ({price}G / {days} days)` |
| Label of the dungeon button | Default `Open it yourself (Difficulty {difficulty})` |
| Days until a commissioned road opens | Default 14. 7 is one week, 30 is one month. With 0, it opens on the spot after payment |
| Line shown when commissioning | Default `You paid {price}G to commission a road to {target}. It opens in {days} days.`. If empty, nothing is shown |
| Days the arrival takes after clearing | Default 14 (the same as a carriage). With 0, it does not advance |
| Refuse the dungeon below this much stamina | Default 33. With 0, it is not checked |
| Line shown when a road opens | Default "A road now links {a} and {b}." If empty, nothing is shown |
| Achievement written when paying | Default "A new road linking {a} and {b} was opened." If empty, none is written |
| Hide the long-journey line | Default ON. Only during the arrival move after clearing |
| Area sizes treated as towns | Default `village,town,city`. Adventure areas (dungeon) do not appear as candidates. The kind is read from the save's dict (the runtime `Area` does not have it) |
| Label of each candidate | Default `{name} ({price}G / Difficulty {difficulty})`. `{hops}` can also be used |

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| `Find a new road` does not appear | The `list:` lines in `out\road_opening.log`. If `no unlinked town`, all the towns are connected, or the land type could not be read (`WARN size: cannot read the size` just before). If there is no line, the list hook is not working (`applied` in `out\modloader.log`) |
| The price or difficulty of a candidate is not what I expected | The `candidate:` lines in the same log show `hops=` (the number of towns in between) and the appropriate levels of both sides. `isolated` is a town with no route |
| I paid but it does not appear in the list | A commission does not open until the due date (`commissioned: ... due day N`. When you advance days, `days: commission due` -> `opened:`). If `opened:` is there, the connection has been written. The following `WARN list: the game did not list the opened road` shows that the game reads connections from elsewhere and this MOD is adding the button itself |
| The road disappeared after loading | The `load: applied N edge(s)` line. If it is not there, the world name or the protagonist's name has changed (compare with the file names in `state\road_opening\`) |
| I completed it but the road did not open / I did not arrive | Whether there is a `cleared:` line. If not, that quest was not recognized as the road's (also look at `armed:`). If `arrive: falling back to the confirmation screen`, the move could not be built, so choose on foot or carriage yourself |
| I paid twice for the same road | The second press of a rapid double-press is ignored with `ignored ...: the previous press is still running` or `already linked` / `already commissioned`. If it was charged anyway, those two lines should be absent, so please report it with the `pressed` lines |
| The move after clearing took 3 months | There is no `days:` line. If `WARN arrived: elapse_days was never seen` appears, that build's day advance does not pass through `elapse_days` |

#### LLM usage

- With the MOD enabled: 1 request (roughly 7,000 tokens) each time a road-opening dungeon quest is made

### `326_npc_travel`: NPCs travel between towns

NPCs in the game without this MOD never move a step from the facility where they were generated.
This MOD makes the adventurers of a town's guild (the people listed in `Talk to adventurers` (`冒険者達と話す`)) set out on journeys, appear at another town's guild or inn, and come back when the time is up.

#### Rules

- Adventurers with an affinity of 20 or more set out. The check is only at the moment of departure
- Each town always keeps 2 people. What is counted is the people shown in the list (alive, not in your party, not away on a journey)
- The monthly departure chance of 30% is split in two by the "share of trips inside the same town". A trip to another town is rolled in every town each time days advance (travel or lodging), and a move inside the same town is rolled in the town you arrive at (for the days since the previous roll, at most 30 days)
- Moves inside the same town happen only in the town where the player is (a 7-day move in another town ends before it arrives and is shorter than the 14 days between towns, so it would not be seen)
  - Another town: the guild or an inn of a town whose facilities have been generated (a town you have visited once). They stay 30 to 90 days. Someone who arrived at a guild is listed in that guild's `Talk to adventurers` and can be hired in that town
  - The same town: a facility other than the guild (an inn, shop, office, and so on). They stay 7 days. They do not go to passages or freely generated facilities (`free`. A scene has its own screen, so it is unclear whether you could meet them)
- Someone out in the same town can be talked to from the guild's `Talk to adventurers`, with their location added after the name ("<name> (<facility> in <land>)"). They are also listed in that facility's `Talk` (`会話する`)
- The level is added after the name in `Talk to adventurers` ("<name> Lv12". It can be turned OFF in the settings)
- Someone who went out to another town disappears from the original town's `Talk to adventurers`
- Someone who has come back does not set out on the next journey for 90 days. The same goes for someone who was hired at the destination and then disbanded
- Neither departure nor return happens while the player is in that facility (the same when the player is at the destination). It is carried out when you leave the facility
- If you hire them at the destination, the journey ends and they do not return. They enter the `Talk to adventurers` of the town where they were placed at disbandment (with the game without this MOD, the hiring place = the original town; with `348_party_departure`, the guild of the town you are in if you return from another land)
- Someone whom `348_` placed in another town's guild (the list stays as the original town's) does not set out. They count toward the number to keep
- If you talk to them at the destination, a single sentence goes into the conversation context: "<name> has traveled from <original town> and is now staying at <place>" (it is not shown on screen. It is not added in the original town)
- Up to 2 people can come to one facility on a journey
- The journey of someone removed from the world (with the save editor, for example) is forgotten at the moment it is noticed

#### Overlap with other MODs

| MOD | What happens |
| --- | --- |
| `348_party_departure` | Replaces the disbandment destination and the parting destination for someone hired at the destination. 326 puts them in the list of "the town where they were actually placed" after disbandment, so the list and the reality match whichever way it runs. Someone already placed in another town does not set out |
| `320_guild_adventurer_recruit` | The decrease from journeys is visible to 320's "recruit" count. With the defaults (keep 2, recruit at 1 or fewer) they do not overlap, but if you set "Adventurers kept in each town" to 1 or less, you can recruit during a journey and that town's adventurers increase |
| `323_npc_carryover` | Brought-in people are placed at a guild or inn, and if at a guild they are in the list, so they set out like ordinary adventurers |
| `300_event_facility_arrival` | People who have come on a journey are also chosen as speakers at that facility |
| `311_` / `403_` / `404_` | The insertion into the conversation context is, in every case, added to the copy's `profile`, so they work together. The order they line up is the order of application |

| Setting | Meaning |
| --- | --- |
| Departure chance per month (%) | Default 30. Per adventurer. With 0, no one goes out |
| Share of trips inside the same town (%) | Default 50. Splits the monthly chance in two by this share. The rest goes to another town |
| Adventurers kept in each town | Default 2 |
| Affinity needed to travel | Default 20 |
| Stay in another town (min / max days) | Default 30 to 90. Drawn in days |
| Stay inside the same town (days) | Default 7 |
| Travelers per facility | Default 2. With 0, there is no limit |
| Trips inside a town only where you are | Default ON. Rolled in the town you arrive at. When OFF, it happens in other towns too (and ends unseen) |
| Show levels in the guild list | Default ON. Adds `Lv12` after the name in `Talk to adventurers` |
| Place shown next to the name | Default `({where})`. If empty, only the name. `{name}` and `{where}` can be used |
| Days at home before the next trip | Default 90. With 0, no rest |
| Return everyone on load | Default OFF. Cleanup before removing the MOD (below) |
| Line added when met in another town / elsewhere in town | The sentence pattern that goes into the conversation context. If empty, nothing is added. `{name}` `{origin}` `{where}` `{days}` can be used |

#### Records

Who is where until which day is in `state\npc_travel\<world name x protagonist name>.json`. The location itself is written to the save (moved with the game's own `move_npc_to_facility`).
At load, the two are compared; if the save's date is earlier than the departure date (an old save), that journey is treated as never having happened, and if the person is not at the destination, they are placed again.
The record file changes only when the game next saves, so if you return to the original save without doing anything, the journeys are still there.
Since the record is per protagonist, if you recreate the protagonist in the same world, it starts with no one out on a journey.
A world where people travelled under an earlier version may still hold the previous protagonist's journeys. On load, only people with a remaining journey record are returned to their original town and its list. People without a record are not touched (so that anyone you placed with a save editor stays where they are).
A record made by an earlier version with only the world name (`<world name>.json`) is moved, when found, as belonging to the protagonist currently playing, and the original file is deleted.
If that world has a record of another protagonist's playthrough, it might have been that protagonist's record, so it is not moved (`TECH.md` §5.4).

#### When removing the MOD

People in the middle of a journey are at their destination in the save too, so load with "Return everyone on load" ON, save, and then remove the MOD. `state\npc_travel\` may be deleted.

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| No one moves even when I arrive in a town | The `roll[local]:` lines in the same log. If the number of days subject to the roll (`over N day(s)`) is 0, no days have passed in that town since the previous roll |
| Someone who went out in the same town does not appear in the guild list | The `list: added ...` lines in the same log. If there are none, the list is not being recognized as an adventurer list (made with the same flag as `320_`) |
| No one goes on a journey | Whether `out\npc_travel.log` has `roll:` lines. If not, the list has 2 people or fewer, or there is no one with affinity of 20 or more. If `depart: player is at`, it is waiting while you are in that facility |
| They are not at the destination | The destination on the `depart:` line in the same log. If `move: facility ... not found`, that town's facilities could not be read |
| They do not come back | The `return:` lines in the same log. If `player is at`, it is waiting until you leave the facility. The deadline does not come until days advance |
| They stay gone from the original town's list | Whether there is a `closed:` or `return:` in the same log. If not, they remain in the record (`state\npc_travel\`). "Return everyone on load" brings them back |
| I hired them at the destination and disbanded, but they appear in no town's list | `hired: ... left the party; enrolled in area N` in the same log. If it is not there, it could not be read which town the facility of disbandment belongs to (`stands nowhere known`) |
| Someone with high affinity never goes out | `skip: ... stands in area` in the same log. The town of the list and the town of the body disagree (someone `348_` placed). Someone who has just returned does not go out while they are in `rest` of the record |
| A name appears under "Talk to adventurers" in a town the person is not in, or is missing from the original town's list | This happened when you recreated the protagonist in a world where people had travelled under an earlier version. Loading fixes it, and the people fixed are on the `mend:` lines in the same log. Only people with a remaining journey record are fixed. Fix the others in the save editor |
| The journey disappeared after loading | `reconcile: ... forgotten` in the same log. You loaded a save older than the departure |
| After loading, someone who should have returned is out on a journey again | `reconcile: the return of ... did not reach the save` in the same log. After sending them back, the game crashed before the next save. If the deadline has passed, they are sent back again after loading |

### `327_inn_quality`: Room class and the effects of being an inn regular

In the game without this MOD, a 10G room and a 1000G room have the same effects, so there is no reason to choose an expensive room.
Both HP and party members' recovery are fully restored in any room.
This MOD adds three meanings to the class.

#### 1. A pricier room lets you do more in one stay

In the game without this MOD, one stay gives one activity (training, rest, labor, socializing, begging), and you cannot do the next activity unless you pay the room price and 3 months or more again.
With a pricier room, you can do multiple activities for the same room price and the same number of days.

| Room | Number of activities (default) |
| --- | --- |
| Doghouse | 1 |
| Simple Bed | 1 (as before) |
| Private Room | 2 |
| Luxury Room | 3 |

After you finish one activity, while some remain, the choice of activities lines up once more before `Stay longer` (`まだ宿泊する`) and the option to finish the stay.
Even if you quit the game in the middle of a stay, the rest continues the next time you play.
The wording and contents are the game's own activities, and all this MOD adds is the rearrangement.

#### 2. The innkeeper remembers regulars

With each stay, the innkeeper's affinity rises by the room's class (default Doghouse 0 / Simple Bed +1 / Private Room +2 / Luxury Room +4).
The part raised by stays stops at a cumulative +20 per innkeeper.
This covers from the first-meeting `Wary` (`警戒心がある`) to `Doesn't dislike` (`嫌いではない`), and beyond that is the range you build through conversation.
The part where affinity moves through conversation is not counted toward this cap.

When you talk to the innkeeper, one line of stay history is put into the text passed to the AI.

```text
[As an inn guest] The player has stayed at the inn 5 times so far (Private Room x2, Luxury Room x3). The last stay was 12 days ago.
```

The record goes into `state\inn_regular\<world name x protagonist name>.json`, per innkeeper.
Since the record is per protagonist, if you recreate the protagonist in the same world, both the number of stays and the cap start from 0.
A record made by an earlier version with only the world name (`<world name>.json`) is moved, when found, as belonging to the protagonist currently playing, and the original file is deleted.
If that world has a record of another protagonist's playthrough, it might have been that protagonist's record, so it is not moved (`TECH.md` §5.4).
It is written when the game saves, and if the game crashes before the save, the record returns to before the stay together with the affinity.
It neither reads nor writes the record of `311_npc_profile_memory`.
If the innkeeper turns this line into dialogue, 311 remembers it on its own from the next conversation.

#### 3. Choose the socializing partner from your party members

Socializing in the game without this MOD picks one facility in town and meets its owner (the innkeeper or the guild master).
Regardless of the room, this MOD decides the partner in the order party members -> a well-liked person in this area (floor 10) -> a random already-generated NPC of this area.

The meeting place is also matched to the partner.
For a party member it is the inn where you are staying, and for anyone else it is the shop or facility where that person is.
The game without this MOD picks the original partner's facility as the place.
Because of that, changing only the partner would have party members talking like customers in a shop or the guild, or the original owner cutting into the scene.

When the partner is a party member, two places in the text passed to the AI are changed.
The way of making choices is rephrased from "a concise reply of around 10 characters" to "a short line the protagonist replies with, in a tone that fits the protagonist's gender, personality, and manner of speaking so far", and one line is added saying this is a party member traveling together.
The description and the change in affinity are made by the game as before.

| Setting | Meaning |
| --- | --- |
| Activities per stay (x4) | Default 1 / 1 / 2 / 3. The game without this MOD gives 1 for every room |
| Innkeepers remember regulars | Default ON. When OFF, neither affinity nor the line in conversation moves |
| Affinity per stay (x4) | Default 0 / 1 / 2 / 4 |
| Cap on stay-derived affinity | Default 20. A cumulative amount per innkeeper |
| Line added when talking to the innkeeper | Variables you can use: `{name}` `{stays}` `{rooms}` `{ago}` |
| Socialize with companions first | Default ON. When OFF, the game chooses from the inn's roster |
| Affinity floor for a well-liked local | Default 10 |

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| The choices do not return after I finish an activity | `out\inn_quality.log`. If `stay: no elapse_days in the window`, the stay did not take place (not enough money for the room, for example). If there is no `menu:` line, the list of activities could not be copied |
| Affinity does not rise | The `regular:` lines in the same log. If `has no relationship['player']`, it is a first-meeting owner, and it rises if you stay after talking once. If `granted 20/20`, it is at the cap |
| I stayed but the record did not increase | If there is no `save: records of … written` after `regular:` in the same log, the game has not saved yet. `load: unsaved records … dropped` is when you reloaded before saving, and the affinity returned together with it |
| The history line does not appear in conversation | If there is no `prompt at` line, the conversation partner is an owner not in the record (another inn), or you have never stayed yet |
| The socializing partner does not change | The `social:` lines in `out\inn_quality.log`. `untouched (game default)` means the setting is OFF. `no candidate` means there are neither party members nor generated NPCs. `npc_list not replaced` or `argument not reached` means a game update changed the form passed to the LLM |
| The socializing place does not become the inn or the partner's facility | `social: -> 名前 (id) by 段 at 場所` (social: -> name (id) by level at place) in the same log. If `at None`, the place's name could not be looked up. When there is no `scene location 元 -> 先` (original -> destination) line, it was an occasion where the place was the same from the start |
| The socializing choices with a party member do not change | `social: scene prompt for the companion` in the same log. `WARN social: the options line of the scene prompt was not found` means a game update changed the instruction text for the choices |
| I want to redo the record | Delete `state\inn_regular\<world name x protagonist name>.json`. The affinity already raised remains in the save |

### `328_quest_from_world`: Generate quests from the world overview

Each time you press `Find quests` (`クエストを探す`) on the board, the game hands the overview, structure, and surroundings description of the town you are in to the LLM to make a quest.
As long as you are in the same town, it reads the same description every time, so in a marsh town similar quests continue, with fog and beasts, and in a desert town with sandstorms and heat haze.

With this MOD installed, in a set share of quest generations (default 30%), the town's three fields are not handed over,
and instead the single sentence "this town's description is withheld, so make it from the world overview alone" is handed over.
The world overview, the town's name, and the difficulty are unchanged.
The form of the quest (title, client, synopsis, enemies, boss) and the difficulty are as in the game; what changes is only the source of the subject matter.

| Setting | Meaning |
| --- | --- |
| Chance of a world-only quest (%) | Default 30. With 0, nothing is done; with 100, every time |
| Text handed in place of the settlement descriptions | This sentence goes into all three fields: overview, structure, and surroundings |

#### How it works

- Whether it hits is drawn once for each quest generation. When it hits, `world-only:` appears on one line in `out\quest_from_world.log`, and when it misses, `as-is:`
- It may also hit `Make a quest from this talk` (`この話から依頼を作る`) of `301_quest_from_conversation`, but the conversation transcript remains, so the origin does not disappear (the loader withholds the town's three fields and then adds the instruction, so the instruction remains at the end of the sentence after withholding)
- Even when it hits the quests made by `Take the dangerous road` (`危険な道を行く`) of `307_area_move_dungeon` and `Open it yourself` (`自ら切り拓く`) of `325_road_opening`, the instruction about the road remains (for the same reason as above)
- It does not touch the 3 initial quests when you first enter a town (`settlement_quest_generator`). Those are the introduction of the town itself, so the town's description is needed

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| The quests stay similar however many times I draw | Check whether `world-only:` appears in `out\quest_from_world.log`. If not, it is the chance setting. If it appears and the quests are still similar, the LLM is ignoring the instruction (change the model, or strengthen "Text handed in place of the settlement descriptions") |
| The quest's setting has too little to do with the town | Lower the chance, or remove "the setting may be another place outside the town" from "Text handed in place of the settlement descriptions" |

### `329_area_move_with_party`: Hired companions no longer refuse to travel between areas

Without MODs, if you take a hired NPC along and choose `Travel Elsewhere` (`他の土地へ行く`), the NPC refuses to go with you.
Only a one-line refusal (written by the AI) appears, and neither the travel, the days, nor the fare moves.
Only someone who became family through `Let's be family` (`家族になろう`) can travel with you.
With this MOD, you can travel with anyone in your party.
The refusal line does not appear.
It does not change how people become family or the hiring price.

There are no settings.
The game's branch looks only at the relationship array (`同行中` (traveling with you) or `家族` (family)).
So if you wanted to loosen the condition (for example, travel with anyone whose friendship is at or above some value), the MOD would have to keep its own condition.

#### Troubleshooting

| Symptom | What to do |
|---|---|
| Still refused | Look for a `WARN rejected:` line in `out\area_move_party.log`. If it appears, the game's branch is checking something in the array other than `家族` (VERIFICATION.md §3.56, #1). If it does not appear, the MOD is not taking effect (check `applied` in `out\modloader.log`) |
| The relationship changed after traveling | Look for a `WARN restore` line in the same log. It appears only when the game rewrote the relationship array during the travel |

### `330_real_estate`: Rent or buy a house

In the game without MODs, the only place you can settle down is an inn, and every stay costs you the inn fee and 3 months or more again.
There is also nowhere to leave your belongings, so once the 24 slots fill up you have to throw things away.

This MOD adds one entry to the town office choices for renting or buying a house.

```text
[Office]    Browse jobs / Issue citizenship / Rent or buy a house / Leave
                                ↓
        Rent (1,600G, 480 days) / Buy a house (30,000G) / Cancel
                                ↓
        One more building appears at the entrance of that town

[Entrance]  Central Residential District / Outer Slums / Rented House ← this one / Leave town
                                ↓
[House]     Stay / Open storage / Leave the house
```

The building connects to the entrance of that land.
The entrance is where you first stand when you arrive in a town, and the districts (`ward`) lie beyond it.
Your house is placed where you can enter it right after you arrive.

You get one property per land.
If you go to the office of another town, you can own one more there.

#### Each building gets one caretaker (landlord)

When you sign a contract, one person who holds the keys to the building is set up and becomes the owner of the building.
Their role depends on the type of contract.

| Contract | Role | Relationship |
| --- | --- | --- |
| Rent | Landlord | The one who lets the property. You are the tenant |
| Buy a house | Caretaker | The one hired to look after the place while you are away. You are the employer |

The name, speech style, and personality are generated just once, at the moment you sign, by the same generative AI the game uses
(wait a few seconds).
After that they stay in the contract record, so it is still the same person after you load a save.

You do not talk to this person.
If another person were standing in your own house, it would look as if they lived there.
They stand there only as the owner of the building and do not appear as someone you can talk to.
The `Talk` button (`会話する`) itself is not shown inside the house (the game shows it once an owner is placed, but since no one is standing there, it is hidden).
They are not kept in the save either (the loader removes them from the roster just before saving).

If you set the setting `KEEPER_SOURCE` to `table`, the caretaker is chosen from 12 prepared people (zero wait time).
The same 12 people are used when the generative AI returns no answer, so you never end up with a house that has no caretaker.

Contracts signed before this feature was added have no caretaker. One is decided the first time you stay at that house and written into the record, so you can keep going without renting again.

When a contract is ended, expires, or the building is torn down, this person is also removed from the record.
They never existed in the world to begin with, so the number of people does not grow even if you rent again in the same town.

#### What you can do inside the building

| | |
| --- | --- |
| `Stay` (`滞在する`) | The same route as an inn stay. Choose one of Rest, Training, Work, and Begging. No inn fee is charged. The calendar advances by the same amount as one inn stay. Rent is not deducted per stay (it is charged once per period; see "Rent and deadline" below) |
| `Open storage` (`保管庫をあける`) | Opens the same two-pane screen used when you hand items to a companion. You are on the left and this house's caretaker is on the right (the heading is the building's name; `Storage` when you keep one storage for the whole world). You can drag items in either direction, and they are saved the moment you move them |
| `Leave the house` (`家から出る`) | Returns to the entrance. The game does not create exits for facilities you add yourself, so this one choice is also provided by the MOD (VERIFICATION.md §3.62) |

Two of the inn activities are not offered in your own house (the inn side is unchanged).

| Activity not offered | Reason |
| --- | --- |
| Socialize | The game decides whom you meet, and that scene did not go through in your own house. The landlord is not listed among the conversation partners, so you will not meet them here either |
| Craft items | Not yet workable in your own house |

You can do one activity per stay (the same "one night = one activity" as a stay in the game without MODs).
When you finish one activity, the stay ends and you return to the building's choices.
Until it finishes, the choices show the waiting indicator (…).
If you want to spend time again, press `Stay` again (no inn fee is charged, and only the calendar advances).

> `327_inn_quality` increases the number of activities at an inn according to the room grade,
> but it does not increase them in your own house. Here the number is fixed at one regardless of grade.

The room grade for a stay is set in the settings (the default is Private Room).
It affects the description and the MODs that read the grade (other than the number of activities). The game generates the image inside the house by name (VERIFICATION.md §3.62).

#### Storage can be per building or one for the whole world

The default is per building.
Items you leave at a house can be taken out and put in only at that house.

If you turn on the setting "One storage room for the whole world", the same contents open from every property.
This saves you from carrying belongings from town to town, and you can take out right there an item you left at a house in a distant land.

When you switch, the contents move as follows.

| Switch | Items already stored |
| --- | --- |
| Per building → one for the world | The next time you open the storage, the contents of each building move to the shared side (only once; `moved N item(s)` appears in the log) |
| One for the world → per building | They stay on the shared side. They are not moved because there is no way to decide which building to return them to. If you switch the setting back, the same contents are visible again |

What happens when a contract ends is also slightly different.
With per-building storage, that house's storage becomes held at the office.
With one storage for the world, nothing is taken as long as other properties remain (because the same contents can be opened from another house).
Only when you lose the last one are they moved to the office, since there is no longer a way to open them.

#### Rent and deadline

One rental period is the number of days of four stays.
If one period were one stay, renting a house would be no different from staying at an inn again,
so the default is to rent four stays' worth at once.
During that time you can come back and spend time as many times as you like, and the rent is paid only once.

The length of one stay is the same as at the game's inns, and stays at your own house happen at that length.
In the game without MODs, it is a variable length that starts at 3 months and grows with age (+1 in the 30s, +2 in the 40s, +3 at 50 and over, up to 6 months).
If you have changed the stay length with `315_vacation_custom`, that takes effect.
This MOD does not decide it itself and obtains it from the loader's integration API.
If you change the setting, it takes effect immediately (you do not need to re-enter the inn).

```text
Age 31, plain game        Stay 4 months = 120 days → 1 period 480 days
Changed to 1 month by 315 Stay 30 days             → 1 period 120 days
```

The contract cycle is fixed at the length at the time you signed.
Even if you age and the stay becomes longer, the deadline of the contract you currently hold does not change.

Rent is charged when days advance (travel, stays, quests), and if several periods have passed at once, they are paid together.

When the deadline approaches, one line appears.

```text
The lease on your rented house runs out in 5 days.
```

When a day comes on which you do not have enough money, the contract ends.
The building disappears from the town, and the office holds the items that were in the storage.
You can get the held items back at any office by paying the reclaim fee (default 2,000G).

While you are in prison (serving a sentence under `336_crime_overhaul`, or in the middle of escaping from the execution ground), you cannot go to pay the rent, so the contract of the house you rent is terminated at that point.
The building and the storage are handled the same way as when the rent could not be paid.

A house bought outright (buy a house) has no rent and no deadline.

To give up a house yourself, use `End the contract` (`解約する`) inside `Rent or buy a house` (`家を借りる・買う`) at the office.
In this case too, the contents of the storage become held at the office, so it is cheaper to reclaim them first and then end the contract.

#### The houses and facilities list

Press the MOD button (the gear) at the lower left of the screen to open the list of MOD features, and choose "Houses and Facilities" (`家と施設`) to see all the houses you own at once.
If `331_facility_investment` is also installed, houses are shown on the left and the facilities you funded on the right.
When there are only houses, the window's width is used as two columns, filled in order from the left column. If they do not fit, the right column scrolls.

House cards are sorted by nearest deadline, and owned houses come last.

- The top row shows the building's name, the town, and the contract (rented is orange, owned is green)
- For a rental, a gauge of the share of the current period that has passed, and the days until the next payment (or until the lease ends, if automatic payment is off). The less time remains, the more the color goes light green → orange → red
- The rent and the number of days in one period, and the number of items in the storage (if you keep one storage for the whole world, one `Storage` card is shown instead of a count per house)
- From 7 days before the contract runs out (the setting "How many days before the deadline to notify"), a red warning line saying what happens to the building if you cannot pay the rent (or when the lease ends, if automatic payment is off)
- If the office is holding items, a `Held at the office` card (`役場の預かり`) with an orange frame

When the deadline notification ("The lease on your rented house runs out in 5 days.") appears, a red dot is attached to the upper right of the button and to the "Houses and Facilities" row (it disappears when you select the row).
This list is for viewing only. It does not pay rent or end contracts.

#### Buildings are not kept in the save

What this adds is only the town you are currently playing in. No facility is written into the world file or the save.
It rebuilds the buildings each time you load, and if you remove the MOD, the town returns to normal.
Neither the buildings nor the roads leading to them remain.

The records are split into four files.

| File | Contents |
| --- | --- |
| `state\real_estate\<世界名×主人公名>.json` | Contracts (until when, how much, caretaker), the storage contents, and what the office holds |
| `state\real_estate\<世界名×主人公名>.history.json` | The history of the record above, kept at every save (used when you go back to an earlier save) |
| `state\modfacility\<世界名×主人公名>.json` | The buildings themselves (name, description, and where on which land they stand) |
| `state\modnpc\<世界名×主人公名>.json` | The caretaker's actual data (conversation memory, position) |

The loader holds the buildings and the caretaker (they do not belong to this MOD alone).

The storage contents are in the same record as the contract.
The person standing on the right of the screen is the caretaker, but the stored items are not left in their hands
(when you close the screen, they are copied to the record and removed from the caretaker. If they remained in both, the items would multiply every time you opened it).
Stored items are removed from the player's belongings, so the game's own save runs at the moment you store them.
The same goes when money moves (a contract, rent, the reclaim fee): the save runs right after the record is written
(the record becomes a file immediately, but your money goes into the save only at the next save).
If the game ends before that save, the contract, the rent, or the items you moved are undone the next time you load.
If the payment could not be deducted, no contract is signed and the deadline is not extended.

When you go back to an earlier save, the contracts, the storage, and what the office holds all return to their contents at that save.
Items you moved within the same day are told apart as well.
You can also return to the later save after playing on from the earlier one.
Three cases cannot be told apart:

- A save whose contents you edited with an external tool before restoring it. It gets the contents closest to its modification time and day
- A run where you turned this MOD off, played on from an earlier save and saved, then turned it back on. Nothing was recorded while it was off, so the same item can end up both in the storage and in your inventory
- A save older than the history limit (200 entries). It gets the closest contents that remain

The history exists only from when you started playing with a version that has this feature.
If you go back to a save older than that, only the contracts and deadlines are adjusted to the day, and the storage contents are left as they are.

> If you remove the MOD, the records remain but the buildings are not built.
> Items left in the storage are in that record, so they come back if you reinstall the MOD.
> If you save inside a home and then remove the MOD, play resumes at the town entrance.

| Setting | Meaning |
| --- | --- |
| Rent | Default 1,600. One period's worth |
| Stays per rent period | Default 4. The length of one stay is the same as at the inn (without MODs it starts at 3 months and grows with age; if 315 is installed, that setting) |
| Purchase price | Default 30,000. Bought outright, with no rent or deadline afterward |
| Renew the lease automatically | Default ON. If OFF, the contract ends when the deadline comes |
| Warn this many days ahead | Default 7. 0 turns the notice off |
| Fee to reclaim seized goods | Default 2,000 |
| One storage room for the whole world | Default OFF = per building. If ON, the same contents open from every property |
| Who writes the keeper | Default `llm` = ask the generative AI just once when you sign. `table` chooses from 12 prepared people |
| Room quality of a stay | Default Private Room (`private_room`). Choose from the same grades as the game's inns (the length is the same as at the inn, so there is no setting for it) |
| Name of a rented property / Name of a purchased property | The name shown when it is listed in the town |

#### Separate for each world

The contracts, the storage, and what the office holds are all separate for each world.
One record file is created per world (`state\real_estate\<世界名×主人公名>.json`).

| Item | How it is separated |
| --- | --- |
| Contract (what you rented on which land) | Per world |
| Caretaker | Per contract. It disappears together with the contract |
| Storage contents | Per world. The "one for the world" setting is also one within that world |
| Items held at the office | Per world |
| Buildings | Built only while you play that world. They disappear when you load another world |

The way worlds are told apart is the world name in the save (`world_data.name`).
So if you rewrite the world name with an external tool, the records of that world can no longer be found
(the file remains, so they come back if you restore the name).
If you create two worlds with the same name, they share the same record.

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| `Rent or buy a house` is not shown at the office | It is not shown during a conversation, a battle, or shopping. If it is missing at other times, check whether `out\real_estate.log` has an `office` line |
| You rented a house but cannot find the building | The `modfacility: built` line in the same log. If it is missing, look for `WARN sign:` or `WARN modfacility:` (`no hub facility` means that land has neither an entrance nor a plaza) |
| The building is not listed in the town list | The game does not show this facility in the list, so the MOD adds the road (the function is the same). If there is no button either, the contract on that land has ended |
| No choices appear when you enter the building | The `modfacility: where:` line in the log. If it is `inside=-`, reading your location has failed (check whether `facility=` on that line is the house's id). A building whose contract has ended is waiting to be demolished, so only the exit is shown |
| The background is still the town scenery inside the house | The first time you enter, there is a wait for generation (the game generates it by name. The loader does not touch images). If it does not appear, please report it with the value of `location_image` |
| You cannot leave the house | Same as above. The exit only triggers the game's travel, so if it does not move, a `WARN modfacility: cannot reach` line should appear |
| The inn fee was deducted for a stay | The inn fee is prepaid (`stay: prepaid` in the log). If your money does not add up, the `WARN stay:` line shows the `corrected` amount. When more than the prepayment was deducted, it is not refunded and only a `leaving it alone` line is left (so that amounts deducted by other MODs during the stay are not swept in). Rent is not deducted during a stay; it is deducted once, in a `rent:` line, after the stay ends |
| It stops when you choose socializing | If the log has `WARN background: the game's own ... raised`, an exception caused by a bug in the game was caught and processing went on (the only effect is that the image does not change). If it stops without that line, the cause is different, so please report it with that day's section of `crash_log.txt` |
| After pressing stay it stays at "…" and does not return | The `WARN stay: the game's stay failed:` line in the log. It is a record that the game's stay crashed, and shows the type of exception and the state of the building at the time. Even in this case the prepayment is balanced and control should return (if it does not, please report with that line) |
| The house has no caretaker | The `keeper:` line in the log. `using the table` is a record that the generative AI did not answer so someone from the table was used (a caretaker is in place). `WARN keeper:` is a record that none could be set up, and in this case the stay borrows an office clerk as before (`WARN stay: ... has no keeper`) |
| The caretaker is not the owner of the building | The `modnpc:` line in the same log. If `is at <土地>/<建物> as the owner` appears, they are in place. If not, look for `WARN modnpc: facility ... not found` (a record of trying to place them before the building was built; they are placed again the next time the screen is built) |
| `Talk` appears in the house | It should not (you do not talk to the landlord). If it does, the log should have no `modfacility: ... hides` line, meaning the declaration to hide it is not working. `Talk` at inns and shops still appears as before |
| The storage does not open | The `WARN storage:` line. With `cannot build the holder`, the three ways that were tried and their failures are listed (a sign that a game update changed how the holder is built). `the holder has no inventory dict` is a sign that how belongings are held has changed |
| Items you stored disappeared the next time you played | Check whether `storage sync` and `save_game complete` appear side by side in the log. The record is `contracts[].storage` in `state\real_estate\<世界名×主人公名>.json` (the root `shared` if you use the one-for-the-world setting). If you went back to an earlier save, the `history:` line shows which day's contents were restored and how the number of items changed |
| Rent is not deducted | The `rent:` line in the same log. Rent is not deducted if no days have passed (no travel and no stay). During a stay at your own house it is postponed with `rent: postponed` and deducted all at once when the stay ends |
| "Houses and Facilities" does not appear in the list at the lower left | It appears only while you are playing a world. If it does not, check the `hud icons:` line in `out\modloader.log` (whether the MOD button itself appears) |
| The house column of "Houses and Facilities" says "Could not read the records." | The `WARN holdings:` line in this log, and the traceback that follows `holdings: the houses side could not be built` in `out\modloader.log` |
| You want to redo the contract | Delete `state\real_estate\<世界名×主人公名>.json`. The buildings disappear when you load again (the storage contents disappear with it, so take them out first) |

#### LLM usage

- Setting "Who writes the keeper": 1 request (roughly 2,500 tokens) each time you sign for a house, with "llm"

### `331_facility_investment`: Build a facility in town (you fund it)

In the game without MODs, a town is fixed at the moment it is generated, and the player has no way to add anything to it.
This MOD adds one investment menu to the town office (the office choices).

```text
[Office]    Browse jobs / Issue citizenship / Build a facility (invest) / Leave
                                ↓
        Build an inn / Build an arena / Your facilities / Cancel
                                ↓
        Basic (12,000G) / Fine (21,600G) / Finest (38,400G) / Cancel
                                ↓
        One more building appears in one of the wards under the entrance, and one keeper is set up

[Entrance]  Central Residential District / Outer Slums / Leave town
[Ward]      General Store / Blacksmith / Lantern Inn ← this one / Back to the entrance
                                ↓
[Inn]       Stay for free / Collect takings (1,800G) / Leave / Talk
[Arena]     Enter Match / Spectate / Collect takings (9,000G) / Leave / Talk
```

`Talk` (`会話する`) is shown by the game itself, and its list includes the keeper.
What this MOD adds are `Stay for free` (`無料で泊まる`), `Collect takings` (`売上を受け取る`), and `Leave` (`出る`).
The order is the same as for the game's facilities: actions → `Leave` → `Talk` (the loader's `modfacility` arranges it).
`Stay for free` lets you stay in the room set in the settings (default Private Room) without paying an inn fee.
The length is the same as at the game's inns (if `315_vacation_custom` is installed, that setting; it is obtained from the loader's integration API `durations.inn_stay`).

At your own inn, the game's `Stay overnight` (`宿泊する`) is not shown.
There is no reason to pay an inn fee to stay at an inn you built yourself, so it is hidden.
`Stay for free` appears where the hidden `Stay overnight` would have been, so the order does not move.
`Stay overnight` at other people's inns is unchanged.

The building connects to one of the wards (`ward`) under the entrance. Which ward is decided per building and does not change even if it is rebuilt.
The location is different from the houses of `330_real_estate`, which are placed at the entrance (if a shop were at the entrance, you would see it the moment you arrive in town, and you would not find it by going around the wards).

#### What can be built depends on the size of the town

A town has a size (village, town, or city. The game decides it when it creates the world and it does not change afterward).
The size decides the following two things.

**1. The total number of buildings that can be built in that town** (regardless of type).

| Village | Town | City |
| --- | --- | --- |
| 1 | 2 | 3 |

Only the ones built with this MOD are counted. Facilities the game placed from the start are not counted.

**2. The smallest size for each type**.

| Type | Size it can be built in | What you can do inside |
| --- | --- | --- |
| Inn | From village | `Stay for free` (the room set in the settings, no inn fee). The game's `Stay overnight` is not shown. You can talk to the keeper |
| General Store | From village | The game's trade |
| Blacksmith | From village | The game's trade |
| Specialty Shop | From village | The game's trade |
| Training Hall | From town | The game's training |
| Arena | From town | The game's matches |

Everything inside is the game's own.
The game itself produces the choices inside from the type of facility, so
all this MOD adds is `Collect takings` and the exit (VERIFICATION.md §3.63).
In a town where the slots are full, nothing is listed in the menu, but the conditions appear in the body of the menu.

```text
Nothing can be built in <town name> (village) right now.
Up to 1 buildings in this settlement (now 1; no room left)
Training Hall: town or larger only (not in a village)
Arena: town or larger only (not in a village)
```

When something can be built, only the total line appears (`Up to 3 buildings in this settlement (now 1)`).

The reason the Training Hall and the Arena are not built in villages was decided from how real saves count them (none in 19 of the villages among 56 towns. VERIFICATION.md §3.63).

#### Cost and takings

```text
Cost          = the type's base amount × grade × town size
Daily takings = the type's base takings × grade × town size
```

| | Basic | Fine | Finest |
| --- | --- | --- | --- |
| Cost multiplier | ×1.0 | ×1.8 | ×3.2 |
| Takings multiplier | ×1.0 | ×1.5 | ×2.2 |

| | Village | Town | City |
| --- | --- | --- | --- |
| Cost multiplier | ×0.6 | ×1.0 | ×1.8 |
| Takings multiplier | ×0.5 | ×1.0 | ×2.0 |

A city is expensive but profitable, and a village is cheap but earns less.
The higher the grade, the more the cost grows compared with the takings, so payback is slower.

```text
Inn, Basic, Town            Built for 20,000G, 60G a day      → pays back in about 330 days
General Store, Basic, Town  Built for 25,000G, 70G a day      → pays back in about 360 days
Training Hall, Fine, City   Built for 113,400G, 240G a day    → pays back in about 470 days
Arena, Finest, City         Built for 691,200G, 1,320G a day  → pays back in about 520 days
```

#### The keeper

When you build a building, one keeper is born together with it and becomes the master of that facility.
The building's name and description and the keeper are created by the same generative AI the game uses.
A request is made only once, when you build, and it returns the building's name and description, and the keeper's name, age and gender, speech style, personality, and background, fitted to that world and that town.
The answer is recorded in the ledger, so the same person comes back after a rebuild or a load (the request is not repeated).

When the generative AI does not answer, the answer cannot be read, or it is not available in that version, the keeper is chosen from 12 prepared people and a table of building names.
The description then becomes a sentence from a table decided by type and grade.
Either way, building names do not overlap within the same world.
If you set the setting `KEEPER_SOURCE` to `table`, the keeper is chosen from the 12 people from the start (zero wait time).
Either way, no keeper with the same name appears in the same world.

Because there is a keeper, the game's own stay works at the inn (a stay pulls the facility's master from the roster, and it crashes if there is no master).
The keeper is also listed in the `Talk` list.
The keeper knows that the player is the investor.
The investor's name goes into the background (`profile`), affinity starts at `Feels some affection` (`多少の好意がある`),
and each time you talk, a sentence is added to the prompt: "the person you are talking to now is the investor who built this facility, and counts as your employer" (the `notes` of `modnpc`).

#### The building's name and description

The description is also used to generate the background image, the current location shown in the narration, and the shop lineup.
The generative AI is made to write the building's appearance (indoors or outdoors, the look of the place, the main objects, the light) in the first sentence, followed by its distinguishing features.

You can change the name and description by rewriting `name` and `description` in the investment ledger (`state\facility_investment\<世界名×主人公名>.json`).
Rewrite them after closing the game.
If you rewrite them while the game is open, they may be overwritten by the ledger the game holds.
The next time you load that world, the building is built with the name and description in the ledger.
The copy in `state\modfacility` is rewritten with the building's current values at every save, so even if you rewrite that one, it reverts.

- If you make `description` empty, it becomes the sentence from the table decided by type and grade.
- For buildings built before version 49, the table sentence is written into `description` when loaded.
- The background image is placed in a folder named per name (`worlds\<世界名>\backgrounds\<施設名>`). If you change the name, the background is redrawn under the new name. To keep using the previous image, change the folder's name too.
- Changing only the description does not change a background that is already drawn. To redraw it, press the game's background regenerate button.
- The keeper's background (`profile`) holds the name from when it was built. If you change the name, rewrite the keeper's `profile` in `state\modnpc` to match.

#### Shops and the Training Hall

There are three kinds of shop (General Store, Blacksmith, Specialty Shop. The game's `general_store` / `blacksmith` / `specialty_shop`).
Inside, the game's trade opens, and the game creates the goods as the keeper's belongings.
The Training Hall runs the game's training (cost, and experience, ability scores, and skills over 3 years).

Both look up the original data by facility id, so a copy is placed only while you are standing inside (the same mechanism as VERIFICATION.md §3.63).
If you press a button before the copy is ready and an error occurs, it does not stop at "…" and returns to the choices.

#### Arena opponents

The opponents in matches are created by the game itself (`colosseum_enemy_generator`).
The game's prompt contains only the world setting, the area, the facility name and overview, and the strength rank, and it does not include opponents who appeared before, so
the same facility may converge on almost the same person every time (in the real game, all four matches had the same "<opponent's name>". VERIFICATION.md §3.63).
At your own arena, the names of the fighters who have already appeared are added to the end of the overview, with the instruction "make it a fighter other than these".
Arenas the game placed are not touched.

#### Takings are collected by visiting

They do not come in on their own even as days pass.
When you go to the building and press "Collect takings", you receive the number of days since you last collected × the daily takings.
The keeper can hold up to the number of days in the settings (default 360 days) of takings, and this is called the storage limit for takings. Once the storage limit is reached, no more can be held until you go and collect.

In the menu's "Your facilities" (`持っている施設`), you can see the takings of all buildings at once.

#### The houses and facilities list

Press the MOD button (the gear) at the lower left of the screen to open the list of MOD features, and choose "Houses and Facilities" (`家と施設`) to see the facilities you funded from anywhere at once.
If `330_real_estate` is also installed, houses are shown on the left and facilities on the right.
When there are only facilities, the window's width is used as two columns, filled in order from the left column. If they do not fit, the right column scrolls.

Facility cards are sorted by how close the takings are to the storage limit.

- The top row shows the building's name, the type and town, and the grade (Basic is gray, Fine is light green, Finest is green)
- The keeper's name, and the takings held (how many days' worth)
- A gauge of how far along you are between the day you last collected and the storage limit (default 360 days)
- The daily takings and the construction cost. In the parentheses after the construction cost, the amount collected so far ("Cost 20,000G (collected 21,600G)")
- When the storage limit is reached, a red gauge and a warning line ("Takings have reached the storage limit.")

The field at the top of the window also shows the total takings you can collect.
When the takings reach the storage limit, a red dot is attached to the upper right of the button and to the "Houses and Facilities" row (it disappears when you select the row).
The window is for viewing only, and you collect takings by visiting the building as before.

The collected amount has been counted since version 45.
For a building you have collected from even once before version 45, the earlier amount was not kept, so the parentheses show "no record of the amount collected".
The next time you collect, counting starts from that amount, and it appears like "collected 3,000G or more".
A building you have never collected from shows "nothing collected yet", and the amount is correct from the start.

#### Not kept in the save

Neither the buildings nor the keeper are written to the save.
The records are split into four.

| File | Contents |
| --- | --- |
| `state\facility_investment\<世界名×主人公名>.json` | The investment ledger (what was built on which land, and when you collected) |
| `state\facility_investment\<世界名×主人公名>.history.json` | The ledgers from before you went back to an earlier save (up to 8; not created if you never went back) |
| `state\modfacility\<世界名×主人公名>.json` | The buildings themselves (held by the loader) |
| `state\modnpc\<世界名×主人公名>.json` | The keeper (held by the loader) |

The ledger becomes a file immediately, but your money goes into the save only at the next save.
So when you build and when you collect takings, the game's own save runs right after the ledger is written
(if you finish without saving, you end up with a building you have not paid for, or takings that vanished while only the collection day advanced).
If the payment could not be deducted, nothing is built, and if the takings could not be handed over, the collection day does not advance.

When you go back to an earlier save, buildings built after that save's day disappear and the collection days move back too.
The ledger from before you went back is kept, so the buildings return when you go back to the later save.
Which ledger is used depends on the modification time of the save file.
A save copied in a way that changes its modification time cannot be told apart; the current ledger is used, with only what happened after the save's day removed.

If you remove the MOD, the town stays as it was. Neither the buildings, the keeper, nor the roads leading to them remain.
If you save inside a building and then remove the MOD, play resumes at the town entrance.

There is one record per world × protagonist. If the protagonist dies and you create a new protagonist in the same world,
the game resets the world and rebuilds it. The previous protagonist's buildings and keepers do not appear for the new protagonist.
They are not carried over even when you recreate one with the same name.
The previous protagonist's records are not deleted but moved to `state\_retired\`.
If you restore the previous protagonist's save from a backup, also move those records back to their original folders under `state\`, and the buildings and the keepers come back.

The settings are edited on the bundled screen (`tool.py`) opened from `Settings…` on the loader's settings screen.
It is a table with the types as rows and the construction cost, daily takings, and smallest size as columns, and the amounts for a City and Finest are shown next to it.
The five shared items are on the same screen. They apply in every world (there are no per-world settings yet).

| Setting | Meaning |
| --- | --- |
| Construction cost per type (6 items) | The default is the same as the table. The amount when building at Basic in a town, and the grade, the town size, and the multiplier below are applied on top |
| Daily takings per type (6 items) | The default is the same as the table. Likewise the amount for Basic in a town |
| Smallest size per type (6 items) | The default is the same as the table (village / town). If you lower it, an arena can be built in a village too |
| Construction cost (%) | Default 100. Multiplies the amounts above |
| Takings (%) | Default 100 |
| Days of takings the keeper holds | Default 360. Until you go and collect, no more than this can be held |
| Room for "Stay for free" | Default Private Room. Choose from the same room names as the game's inns |

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| `Build a facility (invest)` is not shown at the office | It is not shown during a conversation, a battle, or shopping. If it is missing at other times, check whether `out\facility_investment.log` has an `office:` line |
| Nothing is listed in the menu | If the body says "Nothing can be built in ... right now", it is the size or the limit on the number of buildings. If it says "No facilities can be built in ...", the size of that land could not be read (a dungeon is not a town) |
| You built it but cannot find the building | The `built:` and `modfacility: built` lines in the log. If they are missing, look for `WARN` |
| No choices appear when you enter the building | The `modfacility: where:` line in the log (read it the same way as for `330_real_estate`) |
| There is no keeper | The `modnpc:` line in the log. If `did not spawn` appears, it is a generation where the common hook of `modnpc` is not applied (`out\status.json`) |
| Takings do not increase | Days have not advanced (no travel and no stay), or the takings storage limit has been reached |
| The inn fee was deducted with `Stay for free` | The inn fee is added first and then made to be deducted. If there is no `stay: prepaid` in the log, it was not added. If `WARN stay: ... corrected` appears, the amount added and the amount the game deducted do not match (when the game did not deduct, the added amount is deducted back). When more than the prepayment was deducted, it is not refunded and only a `leaving it alone` line is left (so that amounts deducted by other MODs while the calendar advanced during the stay, like the rent of `330_`, are not swept in) |
| `Stay overnight` appears at your own inn | It should not. If it does, the log should have no `modfacility: ... hides` line, meaning the declaration to hide it is not working. `Stay overnight` at other people's inns still appears as before |
| "Houses and Facilities" does not appear in the list at the lower left | It appears only while you are playing a world. If it does not, check the `hud icons:` line in `out\modloader.log` (whether the MOD button itself appears) |
| The facility column of "Houses and Facilities" says "Could not read the records." | The `WARN holdings:` line in this log, and the traceback that follows `holdings: the facilities side could not be built` in `out\modloader.log` |
| The red dot did not appear even though the storage limit was reached | The `full:` line in the same log. The dot is checked when the choices are rebuilt (when the screen returns after travel or a stay) and when loading a save finishes |
| You want to redo the ledger | Delete `state\facility_investment\<世界名×主人公名>.json`. The buildings and keepers disappear when you load again (the loader's records do not go through `unregister`, so also delete the same-named files in `state\modfacility\` and `state\modnpc\`) |

#### LLM usage

- Setting "Who writes the keeper": 1 request (roughly 4,000 tokens) each time you build a facility, with "llm"

### `332_training_custom`: Change the training hall's fee, the amount of training, the length of one step, and whether you can retrain

At the training hall, the fee is fixed at 300G and one training session is 3 years.
When you choose one training option, the calendar advances by that many years at once (1 year = 365 days).
If you choose `Learn new skills (3 years)` (`新たな技を学ぶ(3年)`) it is 1095 days, and even `Train only (1 year)` (`ただ鍛える(1年)`) is 365 days.
The protagonist ages 3 years, and the world also advances 3 years.
This MOD lets you change those three things from the settings.

The default values are all the values of the game without MODs (300G, 3 years, and a base period of 1 year with multipliers 1/2/2/3),
so with the defaults this MOD does not change behavior.
Only the items whose settings you move away from the default take effect.

#### The length of one step is "base period × multiplier"

The base period is the calendar that advances with one session of the shortest training (`Train only`), and
you choose it from `1ヵ月 / 2ヵ月 / 3ヵ月 / 6ヵ月 / 1年` (1 month / 2 months / 3 months / 6 months / 1 year).
The other training options are decided by their multiplier, and the multiplier can be changed per training option.
The default multipliers (1/2/2/3) are the same as the number of years in the game without MODs, so
if the base period stays at "1 year", nothing shifts by even a day.

```text
[Plain game = base 1 year]   Train only (1 year)    Build fundamentals (2 years)   Hone techniques (2 years)   Learn new skills (3 years)
                             365 days               730 days                       730 days                    1095 days
[Base 1 month]               Train only (1 month)   Build fundamentals (2 months)  Hone techniques (2 months)  Learn new skills (3 months)
                             30 days                60 days                        60 days                     90 days
[Base 3 months]              3 months               6 months                       6 months                    9 months
[Base 1 month, Train only ×6] Train only (6 months)                                The others stay at 2/2/3 months
```

The buttons show the period that actually passes, so the display and the reality do not disagree
(the same promise as `314_area_move_custom`).
With the default settings, that string matches the game's display (`Train only (1 year)`), so nothing changes by even one character.

#### The number of actions you can take is counted separately from the calendar

The amount of action available in one training session is fixed (3 in the game without MODs),
each action's cost is subtracted from it, and you graduate at 0.
The costs are `Train only` 1, `Build fundamentals` 2, `Hone techniques` 2, and `Learn new skills` 3.
What is decided is the count, not the period.
So with 3, "`Learn new skills` once" and "`Train only` three times" end the same way.

The cost, and the check that lists only the actions you can pay for with what remains,
are inside the game and do not even appear in the arguments.
So this MOD does not touch them and changes only the calendar.

As a result, the number of actions you can take in one training session does not change even if you change the multipliers.
Even if you set `Learn new skills` to ×1, the game treats it as having used 3, so you graduate on the spot.

The game states this number in years (`Three years remain`).
The setting that rewrites the on-screen wording to the actual period is in the section below.

When you change the count, the game writes the original count only on the single line right after training starts.
From the second line on, the game also counts with the new count, so that part is correct.
This MOD knows the count it passed, so it rereads only that one line with the setting value
(both the screen and the "remaining training years" in the prompt sent to the AI).
When it rereads, `the start line still said N year(s)` is left in `out\training_custom.log`.

#### The wording "N years" also becomes the actual period

The game states both the remaining amount and the result of one step in years.
As it is, when you shorten the base period, the calendar shrinks while only the wording stays in years.

```text
[The game's phrasing]                   [With base 1 month]
Three years remain.                     Three months remain.
You trained relentlessly for a year.    You trained relentlessly for 1 month.
Two years remain.                       Two months remain.
```

Only the wording that appears during the training screens is fixed, and the wording of other scenes is not touched.
With the default settings, the result is the same string, so nothing changes by even one character.
If you do not want it fixed, turn OFF the setting "Also fix the wording 'N years' to the actual period"
(then only the calendar shrinks and the wording stays in the game's phrasing).

The 3 in `あと3年間` (three years remain) is the amount of training the game counts, so converting to the calendar can produce a range.
If you have changed the multipliers from the default ratio (1/2/2/3),
the length differs depending on whether the remaining 3 years are filled by "one 3-year session" or "three 1-year sessions",
so in that case the shortest and longest are shown, like `あと3ヵ月〜18ヵ月。どうする？` (Three to 18 months remain. What will you do?).
If the multipliers stay at the default ratio, it is a single length.

The text the AI wrote is not touched.
Sentences such as `これからの三年間、私が責任を持って…` (For the next three years, I will take responsibility...) also state years,
but those appear in kanji numerals in the middle of a sentence, and they refer to the whole training rather than one step,
so rewriting them by the step length would make the numbers disagree (confirmed with four measured sentences. VERIFICATION.md §3.64).
What is fixed is the prompt before it is passed to the AI (next section).

#### Allow training again where you graduated (default ON)

The game without MODs refuses a second session at a facility you have already graduated from
(`十分に学んだ。これ以上ここで得るものはないだろう。` (You have learned enough. There is nothing more to gain here.) Neither the fee nor the days move).
With this MOD installed, you can take it (unlike the other settings, only this one has a default that is not the value of the game without MODs).
If you want it to refuse as the game does, turn the setting OFF.

The cause of the refusal is the trained flag on the facility (`config["trained"]`).
In the record of the training hall you graduated from (`state\modfacility\<世界×主人公>.json`),
`snapshot.config.trained = True` is set (measured.
There is no item with the same name on the `savedata.json` side; the facility itself holds it).

While "Allow training again where you graduated" is ON, that flag is deleted together with its key.
Putting in `False` is not enough (it kept being refused in the real game).
In the config of a training hall you have never graduated from (`<別の道場名>` (another training hall's name) in the same world), the key itself does not exist,
so what the game looks at appears to be the presence of the key, not the value. The facility is put in the same state as an untrained one.

```text
[Plain game]  Take training (300G) → You have learned enough. There is nothing more to gain here.
[ON]          Take training (300G) → (since the flag is not set) training starts as usual
```

If the flag is not set, the game goes through the same processing as a facility you have not graduated from.
The fee, the preparation (the master's image and the background), the choices, and the wording are all the game's.
This MOD does just two things: deleting the flag at the moment you press the button, and
deleting the flag that is set again by graduating before the next session.
When the facility cannot be read, a WARN is left in `out\training_custom.log`.

#### The years in the prompt sent to the AI are also fixed

The game also writes the number of years into the prompt.
If the prompt is not fixed, even when the screen says `Three months remain`, only the master's lines keep saying "three years".
The following four places in the prompt are fixed (measured. `output_data\<世界>\<PC>\training_conversation_starter\N.json` and others).

```text
- Remaining training years: 3 years      →  - Remaining training period: 3 months
...in exchange for spending the cost and 3 years of time...  →  ...the cost and 3 months of time...
- If they ask to enroll: spend 3 years...  →  ...: spend 3 months...
Spent 3 years mastering a new skill...   →  Spent 3 months mastering a new skill...
```

The markers for replacement are phrases that appear only in the training prompt.
If `N年` (N years) alone were the marker, it would also rewrite what is in the same prompt:
`…は指導者<相手の名>のもとで3年間の過酷な基礎訓練を終え` (finished 3 years of harsh basic training under the instructor <name>) (the life log. It is written after the training and carried into every later prompt), and
`この土地に合計2年暮らしている` (has lived on this land for 2 years in total) (ties to the land).
Both are records of the past, so rewriting the period afterward would make them wrong.
It is left in `out\training_custom.log` as `prompt at <経路>`, and
when it is a training prompt but nothing matched, that passage appears in `kept as is`.

| Setting | Meaning |
| --- | --- |
| Training fee | Default 300G (the game's value; fixed regardless of facility). If it stays 300, nothing is touched. 0 is free. If you lack money, it refuses at the moment you press, with "(Not enough for the training fee ...)" |
| Actions in one training course | Default 3 (the game's value). Each action's cost (1/2/2/3) is subtracted from this, and you graduate at 0. What is decided is the count, not the period. The game states this number in years, so the screen shows "Three years remain" |
| Base period of one session | Default "1 year" (the game's value = 365 days). Choose from `1ヵ月 / 2ヵ月 / 3ヵ月 / 6ヵ月 / 1年` (1 month / 2 months / 3 months / 6 months / 1 year) |
| Multiplier per training option ×4 | Default 1 / 2 / 2 / 3 (the same as the game's years). How many times the base period |
| Training button label | Default `{name}({price}G)`. Redisplayed in this form only when you change the fee |
| Activity button label | Default `{name}({length})`. `{length}` is the period that actually passes (`3ヵ月` (3 months), `2年` (2 years)). `{days}`, `{factor}`, and `{base}` can also be used |
| Allow training again where you graduated | Default ON. It deletes the facility's trained flag (`config["trained"]`), so training starts the same as at a facility you have not graduated from. If you turn it OFF, it refuses as in the game without MODs ("You have learned enough. ..." and neither the fee nor the days move). A facility where you started training while ON has had the flag deleted, so it does not refuse even if you turn it back OFF |
| Match the wording to the real length | Default ON. Fixes `あと3年間` (Three years remain) and `一年間、ひたすら鍛錬した。` (You trained relentlessly for a year.) shown during training to the actual period. With the default settings, nothing changes by even one character |
| Match the AI's prompt to the real length | Default ON. Fixes things like `残り訓練年数: 3年` (Remaining training years: 3 years) in the prompt to the actual period. If OFF, only the master's lines keep speaking in years. The life log and ties to the land (records of the past) are not touched |
| Line shown when you cannot pay | Default `（訓練の代金{price}Gに足りない ― 手持ち{gold}G）` (Not enough for the {price}G training fee: you have {gold}G) |

There are two kinds of settings (the same form as `314_` / `130_`).
The settings in mod.json are the all-world settings,
and if you open "Per-world training hall settings" (`ワールド別の訓練所設定`) on the loader's settings screen, you can override them per world.
You can use it like this: make the training hall cheaper only in that world, or make training shorter only in that world.
The per-world settings go into `state\training_custom\<世界名>.json`,
containing only the items that differ from the all-world settings (if everything is the same, the file is deleted).

> The training options are told apart by the game's internal type names (`simple` / `fundamental` / `train_skill` /
> `learn_new_skill`. Values observed in the real game).
> In a build where a game update has changed those names,
> the number of years the game itself states (the `(N年)` on the button, and the days that came in `elapse_days` ÷ 365) is
> used in place of the multiplier, so the base period setting still takes effect.

#### Integration with other MODs

The training calendar is placed in the loader's integration API `durations` (TECH.md §3.3.2).
The integration API holds "days per step = years of the activity × days per year", so
the base period goes into `days_per_year` and the multipliers go into `activity_years` (the multiplication has the same form).
A MOD that wants to match the length of training obtains it from there.
This MOD does not know who obtains it. If you remove this MOD, the integration API's values also return to the formula of the game without MODs.

The side that changes the days also submits its wish to the loader's common hook (there is only one wrapper that hooks the day advance), so
even if another MOD is involved in the same day advance, the decision is made in one place in the loader.

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| The fee is not deducted as set | The `price:` line in `out\training_custom.log`. If "the game charged its own 300" appears, your build decides the fee somewhere other than the arguments (the difference is returned on the spot, so your money adds up). Install `231_probe_training` in debug mode, record, and please report with the log |
| The period does not change | The `phase:` and `days:` lines in the same log. If `WARN phase: no elapse_days call` appears, your build's training day advance does not go through `elapse_days`. Please record with `231_probe_training` and report |
| You lowered the multiplier but graduation did not come sooner | By design. What decides the number of steps is the number of years the game counts, and the multiplier changes only the length of the calendar (see the note above) |
| The button display does not change | If the fee is the default 300G, the base period is "1 year", and the multipliers are default, the display stays original (by design; in effect nothing changes) |
| Only the training option buttons' display does not change | The `no activity and no years in the phase label` line in the same log. In a build where neither the type nor the years can be read, nothing is touched |
| The wording stays in years | If "Also fix the wording 'N years' to the actual period" is OFF, that is by design. If it is ON but not fixed, look at the `text passing through` line in `out\training_custom.log`. If the game's phrasing has changed from the four measured sentences, that sentence appears there |
| The AI's description keeps saying "three years" | Check that "Match the AI's prompt to the real length" is not OFF. If it is ON but not fixed, look at the `prompt at ... kept as is:` line in `out\training_custom.log`. If the game's phrasing has changed from the four measured ones, that passage appears there. Note that life logs written in the past (`3年間の過酷な基礎訓練` (3 years of harsh basic training)) are carried as they are, so descriptions of earlier training stay in years (by design) |
| You cannot take training when you have little money | If it is less than the fee you set, that is by design. If you are refused with less than the original 300G, it is the game's own check |
| You cannot take it because of "You have learned enough" | If "Allow training again where you graduated" is OFF, that is by design (the same as the game without MODs). If it is ON but refused, check whether `retrain: dropped the 'trained' mark` appears in `out\training_custom.log`. If it does not, your build decides the refusal somewhere else (please record with `231_probe_training` and report) |
| You are told `<エリア>の風は今日はここまでのようだ。` (The wind of <area> seems to be done for today.) and it does not progress | The game is refusing that training. In the real game it appeared only with the construction of versions 5 to 7 (the runs that skipped the preparation processing), and has not appeared in version 9. If it appears, install `231_probe_training` (version 2), record, and report with where in the step it turned back |

### `333_equipment_slots`: Add equipment slots to the inventory

In the game without MODs, equipment is just one weapon and one piece of armor, and the inventory window has no equipment area.
Helmets, body armor, and shields compete for the single "armor" slot, and the only way to tell what you are wearing is the outline that marks equipped items.

With this MOD installed, when you open the inventory window, an equipment area appears on the left of the window.

```text
        [ Head ]
[L.Hand][ Body ][R.Hand]
[      ][      ][      ]
[ Arms ][ Legs ][ Acc. ]
[ Free ][ Free ][ Acc. ]
```

The slots are built on the same cells as the inventory. Head, Arms, Legs, Accessory, and Free are 2×2, and Left hand, Right hand, and Body are 2×4
(a weapon is at most 1×4). The grid is 6 columns × 10 rows, and cells outside the slots are not shown, so empty cells are not visible.
The whole thing is surrounded by the same white outer frame as the inventory window. A weapon 4 cells tall also fits at its original size.
If you place a 1×1 item in a 2×2 slot, it is enlarged to fill the slot (2×2) (the setting `SCALE_TO_FIT`; the default is ON).
The scale is an integer that keeps the aspect ratio (1×1 → 2×, and a 1×4 sword stays at 1×), and an enlarged item is moved to the upper left of the slot,
and returning it to the inventory restores its original size.

If `402_party_inventory_transfer` is installed, the same equipment area is also attached to the companions who travel with you (see "Companion equipment areas" below).

#### Slots and the items they accept

| Slot | Items accepted (`item_detail`) |
|---|---|
| Right hand, Left hand | Weapons (any type) and shields (`shield`) |
| Head | `headgear` |
| Body | `body_armor` / `clothing` |
| Arms | `gauntlets` |
| Legs | `legwear` / `leg_armor` |
| Accessory ×2 | `accessory` (armor of an unknown type also goes here) |
| Free ×2 | Any armor other than the items that go in the hands (weapons, shields). You can wear up to a second item of the same slot, such as trousers and shoes, or a helmet and a hood. They are not counted in the ability scores (see "How the numbers are handled" below) |

#### Equipping and unequipping

- **Drag**: Drop from the inventory onto a slot. You can drop it when "it fits in that slot and the type matches", and
  otherwise it returns to the inventory. Dropping onto another slot inside the equipment area follows the same rule (if it does not pass, it returns to the original slot).
  To unequip, drag it back to the inventory
- **Replace**: If you drop an item of the same type onto a slot that already holds an item, the item that was there goes to a free cell in the inventory, and the dropped item goes in.
  If the inventory has no free space, it does not replace, and the dropped item returns to the inventory
- **Right-click**: Pressing `Equip` (`装備`) on an item in the inventory puts it in a free slot (for hands and accessories, the right one, the first, comes first. If the dedicated slots are full, it goes to a Free slot).
  If they are full, it swaps with the item in the right hand (the first accessory), and the item that comes out goes to a free cell in the inventory.
  Pressing `Unequip` (`外す`) on an item in the equipment area returns it to a free cell in the inventory

Items in the equipment area do not appear in the inventory window (they are in a separate area). They also do not appear in the trade, crafting, and upgrade windows, so you never sell something while it is equipped.

#### How the numbers are handled (not combined by default)

The game reads two pieces of equipment, `weapon` and `wearable`, and damage, defense, and the
Atk/Def at the top of the screen look at these two (GAME.md §2.13.3 / §2.29).
The game is given one item of each, so from inside the equipment area this MOD passes

- the weapon with the highest attack among the weapons in the hands, as `weapon`
- the armor with the highest defense among the armor in all slots except the Free slots (shields included), as `wearable`

to the game. By default they are not combined.
Items in the Free slots are only worn; they are not among the items passed to the game and are not part of any combination.
If you wear a helmet 439 and an accessory 500, Def is +500, and the helmet's part does not add.
When you take it off, it falls back to the highest value among the rest (if you take off the right-hand sword 580, it becomes the left-hand sword 480).

##### Combining (`COMBINE_SLOTS`)

If you turn it ON in the settings, the highest item stays as it is, and the value obtained by compressing and adding the rest is used for combat and the Atk/Def at the top of the screen.

    Attack  = highest weapon + weapon in the other hand × attack rate (default 50%)
    Defense = highest armor + total of armor in the remaining slots × defense rate (default 10%)

- With one item, the value is the same as now. Whether combining is ON or OFF, the numbers of a protagonist with one item do not change
- An empty slot just adds 0 and is not a penalty. A protagonist who wears no helmet simply lacks the helmet's share
- Damage output goes inside a square root in the game's formula (2×√(ability × weapon)), so even with the same sword in both hands it is at most about 1.2 times.
  Defense goes into the division of `319_battle_tactics` (raw × raw ÷ (raw + defense)). If the defense equals the raw value, half gets through
- The save is not changed. The game's `equipments` still holds the single highest item, and the combination is made
  only for combat numbers and display. If you remove the MOD, it returns to the highest value only

The check against early, middle, and late game bands is in VERIFICATION.md §3.70.

#### Companion equipment areas

When you open the transfer window of `402_party_inventory_transfer`, that companion's equipment area appears to the right of the companion's grid
(the same 10 slots as the protagonist's). Put a handed-over item into a slot by dragging, or by `Equip` on right-click.
Items in the equipment area are not in the companion's inventory dictionary (treated the same as the protagonist. In the save they are merged into `npcs[<id>].inventory`).
The companion's `equipments` is decided again from the equipment area and written by id (the game's Manager is fixed to the protagonist, so it is not passed through).

- An item from before the handover (the protagonist's item) does not go into the companion's equipment area. If you drop it directly, it is not equipped but is handed to the companion's inventory.
  If you drop it again, it is equipped
- An item dragged directly from the equipment area to the protagonist's grid goes to the protagonist and does not return to the companion's inventory
- Only this MOD writes the companion's `equipments`. The `Equip` / `Unequip` of 402_ comes here through the loader's integration API (`equipment.toggle`).
  During a handover drag, 402_ asks the integration API (`equipment.equipped`) and steps aside.
  If this MOD is not installed, 402_ does not show `Equip` / `Unequip` (only the handover)
- The starting equipment of 407_ goes into the companion's equipment area without opening the window, through the integration API (`equipment.equip`).
  As when opening the window, it writes the position into the record, so it does not come off even after loading. An item with no free slot stays in the inventory
- It is not shown in the shop's trade window (a different scene)
- The record is per playthrough × person (`npc:<id>`). It is inside the same `state\equipment_slots\<世界>×<主人公>.json` as the protagonist's
- A record made by an earlier version, named only by the world name (`<世界名>.json`), is moved over after telling the protagonist's part apart by name.
  The companions' part is not moved when that record has another protagonist's part, or when
  that world has a record of another protagonist's playthrough, because the owning protagonist is unknown (TECH.md §5.4)

#### How it affects combat

Through the loader's integration APIs `combat` (numbers. TECH.md §3.3.5) and `equipment` (the equipment area. §3.3.6), it answers other MODs about equipment.

- **Combat numbers**: If `319_battle_tactics` is installed, the companions' weapons and armor also count in the numbers (the equipment value multiplied by a rate
  is added to the companion's strike and defense. The rate is 319_'s setting). For the protagonist, the route through which the game passes the equipment value stays as it is
- **Text for the referee**: If `401_battle_character_context` (version 8) is installed, the items that companions and the protagonist are wearing are shown to the combat referee
  slot by slot (`right_hand` / `head` / `accessory1`, and so on). What the game passes is only the protagonist's
  one weapon and one armor, and the remaining slots are invisible to the referee

The reason the official game does not let NPCs refer to weapons is "writing everyone's equipment into the referee's context breaks small models", and
it is not a reason on the numbers side. The text for the referee is kept down by 401_ with a character budget.

#### Settings

| Setting | Default | Meaning |
|---|---|---|
| `SCALE_TO_FIT` | On | Draw a small item enlarged to fill the slot. If OFF, it stays at its original size |
| `COMBINE_SLOTS` | Off | Combine the items in the equipment area and apply them to combat and the Atk/Def (see "Combining" above). If OFF, only the single highest item |
| `COMBINE_ATTACK_PERCENT` | 50 | The rate (%) multiplied by the attack of the weapon in the other hand |
| `COMBINE_DEFENSE_PERCENT` | 10 | The rate (%) multiplied by the defense of slots other than the highest |

#### How it works

- The equipment area is a second copy of the game's `InventoryGrid` (6 columns × 10 rows).
  The game's drag handover (`get_all_inventories` → `try_place_item` → `change_inventory`) works on it as is.
  The slots are rectangles on top of it, and `is_valid_placement` is hooked to decide whether an item can be dropped
- Items in the equipment area are removed from the inventory dictionary and held only in the equipment area's dictionary (placed in `sys`; it does not disappear even if you inject again).
  The game rearranges items from the inventory dictionary every time it opens a window, so by removing them, they do not appear in the inventory, nor in the trade,
  crafting, and upgrade windows. The widgets for the equipment area's items are created by the MOD 0.1 seconds after the window is built (`build_items`).
  For the save, just before writing, the items in the equipment area are added by `to_dict()` to the JSON (the `player_data.inventory` passed to `write_obfuscated_json_file`).
  The live inventory dictionary is not touched.
  Right after loading, the items are in the dictionary, so they are removed again before the window is built
- When you `Discard` (`捨てる`) an item in the equipment area by right-click, it is first returned to the inventory and then the game is made to discard it
  (the game removes it from the inventory dictionary, so it crashes without that). If there is no free space, it is not discarded
- Replacement is done inside the game's pre-check. Before a drop, the game checks with `is_valid_placement` whether the item can be placed, and
  if it does not pass, it returns the item without calling `try_place_item`. In that check, if "an item of the same type is in the slot",
  the item that was there is moved out to a free cell in the inventory and then the check is redone
- Which item is at which position is in the MOD's record (`state\equipment_slots\<世界>×<主人公>.json`.
  `{owner key: {item key: [x, y]}}`. The protagonist is by name and companions by `npc:<id>`. y is from the top).
  The record has the same lifetime as the save, so if you recreate the protagonist in the same world, the equipment area starts empty (TECH.md §5.4).
  Positions remaining in `<世界>.json` up to version 17 move to the protagonist who first opens the window in that world
- The dictionary that holds the actual items is one per process, so it is emptied at every load and new start (a hook on `World.__init__`).
  It is emptied even when loading the same world with the same protagonist. An item equipped after a save is not in the loaded save's inventory, and
  if it were kept, it would be picked up again from the record's position and the item would multiply
- Writes to the game are the direct write of `equipments` (the game's popup does the same), and, to update the HUD,
  `ItemEquipManager.equip_item` / `ItemUnequipManager.unequip_item`. When the game's Manager has run by a route other than the MOD
  (the game's unequip unconditionally removes the item type's slot), it is rebuilt from the equipment area on the next frame and at every move in combat
- Each time the inventory window is opened, the record is checked against the inventory.
  Items not in the inventory (sold, handed over, discarded), items whose slot and type do not match, and a second item in the same slot
  (an old record from after the slot arrangement was changed) are dropped, and
  items the game has equipped but are not in the record (a save from before the MOD was installed) are picked up into a free slot (hands start with the right hand)
- The equipment area is drawn below the game's window (inserted right after the window in the order of the `FloatLayout` children).
  The item widgets stay in the window's `FloatLayout`, so they are visible above the equipment area both while dragging and while equipped
- Cells are the same size as the inventory (the game places items in a fixed unit, so they cannot be shrunk). When it does not fit the screen height
  (such as 1920x1080), the margins are tightened and it is moved so as not to cross the top and right edges of the screen
- When the window is opened, the game's `equip_item` is passed through once even if the equipment has not changed, to update the Atk/Def display
  (the game updates only when equipment changes, so the previous value remains after trading, for example)
- Right-click `Equip` and `Unequip` hook the methods of `ItemPopupMenu`, and the MOD moves the item without going through the game's route

#### Capacity

The equipment area is separate from the inventory, so what you can carry is the inventory's 24 cells plus the equipment area.
Equipped items are not in the inventory dictionary, so the game counts only the 24 inventory cells, and even if the equipment area is full,
you can pick up items until the inventory is full. Unequipping, pushing out by replacement, and discarding need free space in the inventory, and do nothing if there is none.

In the save, all items of the inventory and the equipment area are written into `inventory`. Right after loading, all are in the dictionary, but
whenever the inventory, trade, crafting, or upgrade window is built, the items in the equipment area are removed before the game arranges them, so
they never overflow into the 24 cells.

#### Known quirks

- While the window is open, the choices on the right (such as `Talk` (`会話する`)) are hidden and cannot be pressed. They return when you close it
- Items in the equipment area do not appear in the upgrade (blacksmith) window. Unequip them once before upgrading
- Equipped items are not in the inventory dictionary, so they also do not appear in the belongings shown to the conversation GM
- When the inventory has no free space, an item from a refused drop cannot be returned on the spot. It is returned to the inventory the next time the window is opened

#### When removing

The game's save has the same form as without the MOD (items in the equipment area merge into the inventory only at the moment of saving).
However, the `grid_pos` of an item in the equipment area is written in equipment-area coordinates (6 columns × 10 rows), so if you remove the MOD and open the game,
it may be placed overlapping other items in the inventory. If you empty the equipment area and save before removing the MOD,
they are saved at inventory positions. If you delete `state\equipment_slots\`, no record remains.
Equipped items are not in the inventory dictionary.
Empty the equipment area before removing the MOD as well (`Remove MODs` (`MOD を外す`) in the GUI, or `--unload`).
If you remove it while equipped, the equipped items vanish from the inventory at the next save after removal.
If you inject again in the same process, the remaining items are picked up again when the window is opened.

#### Troubleshooting

| Symptom | Where to look |
|---|---|
| The equipment area does not appear | There is no `panel built` in `out\equipment_slots.log`. Either `WARN InventoryGrid class not found` or `panel failed` (an exception), or the inventory grid could not be found |
| The equipment area stays empty | N in `built N of M items` is smaller than M. At 0.1 seconds (`SETTLE_DELAY`) the game has not finished arranging |
| It returns to the inventory even when dropped | The `drop ... -> ` line shows the reason (`outside a region` / `wrong region` / `occupied` / `not equipment` / `not this owner's item`) |
| It does not drop into the equipment area at all (the frame does not react) | If there is neither a `drop` line nor a `try_place_item` line, the game is not treating the equipment area as a grid |
| Atk/Def did not change even though you equipped it | It is not the highest within the same slot (when combining is OFF). Items in the Free slots are not counted. The `weapon -> ` / `wearable -> ` lines are the selection at that moment |
| Nothing happens with right-click `Equip` | The `popup equip ...` line. If `ignored`, the item is not equipment or the window is closed |
| The companion's equipment area does not appear | The `npc:<id>: panel built` line. It appears only in the transfer window (402_). It is not shown in the shop window |
| Behavior is odd after reinstalling the MOD | Hooks of an old generation may remain (VERIFICATION.md §3.70). Empty the equipment area, then `python tools\injector.py --unload`, and inject again |

### `334_colosseum_custom`: Set the arena opponents' strength and the prize money

In the game without MODs, the arena's opponents grow stronger without limit the more you win.
The opponent's rank is decided by the difficulty of quests in that land. The first match is half the difficulty, and it grows by 2/9 for every match you win
(in a town of difficulty 60, 30 → 43 → 57 → 70 → 83 → 97 ... There is no cap. GAME.md §2.11).
Rank 70 corresponds to the "legendary hero or demon lord" in the game's own description, so by the sixth match you go beyond it.
If you lose, it is game over, and even if you win, the prize money grows more slowly the higher the rank
(173G at rank 30, 359G at rank 58, 454G at rank 97).

This MOD lets you decide that growth and the payout in the settings.
There is also a setting so that the protagonist and companions do not die and are not wanted when they lose, and a setting so that no one dies in the match descriptions.
The defaults for strength, prize money, losing, and descriptions are the values of the game without MODs, and nothing changes if you do not touch them.
Only two settings are ON by default: the one where the receptionist announces the opponent's rank, and the one that prevents the same fighter from appearing again.

| Setting | Default | What changes |
|---|---|---|
| First opponent's strength (x) | 1.0 | The rank of the first match. At 0.5 you start with an opponent at half |
| How fast opponents grow (x) | 1.0 | The growth when you win. 0.5 is slower, and 0 keeps the first match's rank |
| Cap on the opponent's rank | 0 (no cap) | Stops there. 70 is the game's "legendary hero or demon lord" |
| What the first opponent is based on | Difficulty of the land | If you choose "Player level", you start with an opponent that matches your own strength (without the MOD, even a level 1 character faces rank 30) |
| First-match rank when matching the level | 1.0 | Takes effect only when you changed the setting above. How many times the level to use as the rank |
| Prize multiplier | 1.0 | Multiplies the original amount |
| Bonus per character level (x) | 0.0 | Increases it according to your own level. At 0.02, about double at level 50 |
| Bonus per rank of the opponent (x) | 0.0 | Make stronger opponents worth the fight |
| Tell the opponent's class before signing | ON | The receptionist says something like "your next opponent is a battle-hardened veteran". If it is too heavy for your skill, a remark is added |
| Losing a match does not end the run (companions survive too) | OFF | Without the MOD, falling is game over, and a fallen companion disappears. If ON, you hold on at 1 HP, admit defeat, and the match is called off on the spot (the same ending the game goes through when you withdraw. `current_phase` does not advance and no prize money is paid). A companion who falls during a match is also brought back at 1 HP whether you win or lose. You are also not made wanted for losing (see "When you lose" below) |
| Fleeing the arena does not make you wanted | OFF | Without the MOD, if you flee on your own, the lawfulness of that land drops by 10, the same as when you fought the guards. If ON, it is restored to what it was before you signed up (see "When you lose" below) |
| Stop the same fighter from returning | ON | Adds the names of fighters who have already appeared to the prompt (the same method `331_facility_investment` uses at its own arena) |
| Nobody dies in the match narration | OFF | Without the MOD, descriptions are written with the same prompt wording as quest battles, so an opponent who runs out of HP may die or be brutally killed. If ON, a fallen person faints, surrenders, or otherwise withdraws (see "Match descriptions" below) |

If the opponent's name is the same as the protagonist's or a companion's, the protagonist's attack also hits themselves.
So regardless of the settings, one line of names is passed to the prompt that creates the opponent, and if they still overlap, the fighter is renamed to "a fighter using the name of (name)" (`〈名前〉の名を騙る闘士`).

#### How the opponent's rank is decided

The rank when announced is estimated with the original formula from the average difficulty of the quests in that land (rounded).
The opponent's rank is rebuilt from the original formula using the value the game decided, and passed on
(the land's difficulty is recovered from the difficulty and the match count that came in, and the settings are applied before returning it).
So if the settings stay at the defaults, it does not move even one rank.

The game uses the rank in three separate places (the prompt, the value written into the facility, and the enemy's numbers. GAME.md §2.11).
Changing only the prompt does not make the opponent weaker, so this MOD aligns all three places.
`get_enemy_exp_lvl` / `get_enemy_attributes_base_point`, which make the enemy's numbers, are shared functions that quest enemies also pass through, so
it touches them only while a match is being prepared (from `Sign up` (`申し込む`) until the battle starts).

#### Prize money

The prize money is applied by a multiplier to the amount the game produced.
For a match where the settings made the opponent stronger than without MODs, the amount is first brought up to what that rank is worth
(when matched to your level in a weak area, beating a rank 77 opponent paid only the amount for a rank 1 match).
The amount is not lowered for a match where the opponent was made weaker.
The on-screen sentence (`報酬として<額>Gを貰った。` (You received <amount>G as a reward.)) is rewritten to the same amount, and
the difference in money is added only when the sentence could be rewritten (so that the display and your money do not disagree).

Even if the cap lowers the opponent's rank, the original amount the game produces stays at the amount for the rank before lowering
(the game calculates the amount separately, not from the rank written into the facility. GAME.md §2.11).
The rank that `Addition per opponent rank` counts is the rank after lowering.

Withdrawing on your own is possible in the game without MODs too (even if you flee, `current_phase` does not advance, so
an opponent of the same rank is created again).
The next battle freezing after a withdrawal is a bug in the game itself, and `107_fix_battle_flag_stuck` fixes it.

#### When you lose

In the game without MODs, fleeing from the arena goes through the same ending as fighting the guards, and lowers the lawfulness of that land (in the real game, 5 escapes took it from 45 to −5, and falling below 0 made you wanted. GAME.md §2.20).
`Do not end in game over when you fall` calls off a loss as a flight, so left as it is, being wanted would get heavier with every loss.
It records the lawfulness of that land at the time you signed up, and if it dropped in a match that ended in flight, it restores it.
For a match called off by losing, only `Do not end in game over when you fall` applies, and for a match where you pressed `Escape` (`逃げる`) yourself, it is restored when `Fleeing the arena does not make you wanted` is ON.
It restores only the side that dropped, and watches for up to 10 signals that the screen has settled after the match ended (crimes committed after that are not restored).
In a match you won, the lawfulness is not touched (winning gives +5).

#### Match descriptions

The match text is written in two places, and both make a request to the LLM.
The description of each move is by the battle referee (GAME.md §2.10.1), and the wrap-up after winning is the match summary (GAME.md §2.11).
The referee's prompt does not state whether it is the arena, so without the MOD it is written in the same tone as quest battles.

When `Nobody dies in the match narration` is ON, one sentence is added to the end of the prompts in these two places:
"This is a match held in front of an audience, not a fight to the death. A person who falls faints, surrenders, or otherwise withdraws.
Do not depict death, slaughter, fatal wounds, or corpses".
To the referee, it also attaches "This is an instruction about wording only, and the damage judgment is as usual. The game decides the outcome by HP, so
do not defeat someone who still has HP or stop the match within the description".
Without this, the referee writes "the referee stopped the match" in the description and applies no damage,
and later moves carry over that sentence, so the match does not end with the enemy's HP still left.
Only the text changes, and the results, HP, and prize money are not touched.
It is not added to quest or guard battles (for the referee, only while `in_colosseum_battle` is set,
and for the summary, only while the arena summary is being requested).
Since it is a prompt to the LLM, there can be times it is not followed.

#### Troubleshooting

| Symptom | What to do |
|---|---|
| You lowered the cap but the opponent is still strong | Check whether both `prompt rank:` and `saved rank:` appear in `out\colosseum_custom.log`. If only one is there, the enemy is created after the match preparation period has ended |
| The prize money sentence and the increase in money do not match | Look at the `reward:` line in the same log. If a `WARN` appears, it was a time the sentence could not be rewritten, and in that case the money was not touched either |
| It ended in game over even though you fell | It takes effect only in arena matches (quest battles stay as they were). If `out\modloader.log` has `WARN defeat:`, the ending could not be triggered |
| The match does not end (whatever you do, the referee writes "it has already been decided") | The referee is carrying over the "stopped the match" sentence left in the battle log. The referee may not accept even a flight, so reload the save from before the match. If it happens in a version after that sentence was fixed, look at `out\colosseum_custom.log` and `referee_*` in `output_data` |
| You turned it ON but the opponent dies in the description | If `out\colosseum_custom.log` has a `nonlethal: referee_…` line, the sentence arrived and the LLM did not follow it. If there is no such line, the hook is not applied to the sending function (look at the `colosseum custom` monitoring line in the loader's log at startup) |

### `335_player_portrait_regenerate`: Redraw the protagonist's portrait from the character sheet

In the game without MODs, the only images you can redraw are those of conversation partners, backgrounds, and the first enemy, and the protagonist's portrait cannot be redrawn after it is made.
This MOD adds a redraw button (a picture of a person's bust and a redo arrow) to the upper left of the protagonist's portrait shown when you open the character sheet.
Pressing it redraws the protagonist's portrait.
If you press it while holding Shift, it also rebuilds the appearance tags before drawing.

This is based on a proposal by MoririnJP.
The idea of redrawing the protagonist from the character sheet and the skeleton of the processing come from the protagonist's regenerate button in `408_visual_changes_based_on_equipment`, which they provided.

#### Behavior

- The button follows the position and size of the portrait, and is visible and pressable only while the protagonist's portrait is shown.
  When the top edge of the portrait sticks out above the window, it is placed measuring from the top edge of the window
- The button is hidden while drawing, and returns when drawing finishes
- If another portrait (such as an NPC's when a conversation starts) is being drawn, it waits up to 30 seconds for that to finish before drawing. If it cannot wait that long, it cancels that attempt
- The AI's reply that turns the appearance into English is waited for to the end, however slow (a log line is written after 120 seconds)
- The button is added when the character sheet is opened and closed, so if you injected while the character sheet was open, it appears after you close it once

#### Choosing how to draw

If "Use img2img" or "Use txt2img→img2img" is ON in the "Advanced" settings (`高度設定`) of `343_stable_diffusion`, a list of drawing methods appears when you press the button.

| List | Method | Shown when |
| --- | --- | --- |
| txt2img | Redraw as before | Always |
| img2img | Redraw using the current portrait as the rough draft (clothing patterns and colors, pose, and held items tend to remain) | 343's "Use img2img" is ON |
| txt2img→img2img | Draw in sequence with two models | 343's "Use txt2img→img2img" is ON |

- The list appears to the right of the button. When you choose, it closes and drawing starts. Pressing the button again, or opening and closing the character sheet, closes it
- When the only choice is txt2img (343 is not installed, or both are OFF), it draws immediately without showing the list
- If you press the button or the list while holding Shift, it also rebuilds the appearance tags
- The preset and strength use the values in the portrait section of 343's "Advanced" settings

#### English appearance

The protagonist does not have an English appearance prompt in the save (it has only the Japanese `look_description`).
The Japanese is not passed straight to image generation (Stable Diffusion).
The Japanese appearance text is given to an LLM, which turns it into a short sequence of English tags.

- Everything visible is written as tags of 1 to 3 words (down to the color inside the hair, the eyes, expression, build, upper garment, armor, belt, lower garment, footwear, accessories, weapon). Up to 16
- It is limited to 16 so that, together with the prefix, it fits in the 75 tokens image generation can read at once
- Only elements of at most 4 words made of lowercase English letters, digits, spaces, hyphens, and apostrophes are used
- The elements it made are recorded per appearance text (up to 8). It does not request again as long as the appearance text does not change. If you rewrite the appearance text and then restore it, it returns to the earlier elements
- If you press the button while holding Shift, it requests again without using the record, and replaces the record with the new elements. If the request fails, it draws with the elements in the record
- When the tag request fails, it makes them with `create_look`, which the game uses when creating the protagonist (the gender comes from `gender`, or if absent, ♀ or ♂ from `category`)
- If no English element could be obtained either way, it does not redraw

The game's `create_look` requests "8 elements or fewer", so the LLM packs details into long phrases, and breastplates, trousers, boots, and so on that exceed 4 words are dropped here.
For that reason, from version 4 it uses its own prompt.
The contents of the request and the reply remain in `mod_335_player_look` in `output_data`.

The elements are passed as an array. The game joins the array with ", " and puts it between the prefix (`full-body, masterpiece, …` and `category`) and the suffix (`empty background, …`).

#### Combination with other MODs

| MOD | When combined |
|---|---|
| `138_fix_character_image_refresh` | The redrawn portrait and face appear on screen on the spot. Without it, the old image stays until you reload the game |
| `408_visual_changes_based_on_equipment` | The look of equipment is added to the drawing in short English words |
| `121_ui_character_sheet` | A MOD that widens the character sheet. The button appears without it |
| `343_stable_diffusion` | The list of drawing methods (img2img, txt2img→img2img) appears (see "Choosing how to draw" above). Which methods can be offered and the chosen method are exchanged through the loader's integration API |

MODs do not call each other. Both pass through the same image generation function, so each works there.

#### Records

One file per playthrough (world × protagonist) is placed in `state\player_portrait\`.
`looks` holds the elements per hash of the appearance text, and `look` is the last one used.

```json
{
  "looks": {
    "主人公の外見文のハッシュ": ["young woman", "messy dark hair", "short bob cut"]
  },
  "look": {
    "source": "主人公の外見文のハッシュ",
    "prompts": ["young woman", "messy dark hair", "short bob cut"]
  }
}
```

#### Troubleshooting

| Symptom | Where to look |
|---|---|
| The button does not appear | Close the character sheet once and open it again. `out\player_portrait.log` |
| Pressing it does not redraw | The one-line notice on the screen ("The portrait could not be redrawn: ...") gives the reason. For details, see the `skipped:` line in `out\player_portrait.log` (no appearance text, `create_look` unavailable, no English obtained, or another portrait was still being drawn) |
| It was redrawn but the image did not change | Whether `138_fix_character_image_refresh` is installed |
| Even after redrawing, the same element is missing or the same extra thing is added | Press it while holding Shift to rebuild the tags. `rebuilding look on request` appears in `out\player_portrait.log` |

#### Tests

`python tools\tests\test_player_portrait_regenerate.py`.

#### Not yet verified

- The game's background image generation does not pass through the person image function, so the waiting can overlap with it.

#### LLM usage

- With the MOD enabled: 1 request (roughly 1,000 tokens) when you redraw the portrait and the appearance text has changed

### `336_crime_overhaul`: Crime overhaul

In the game without MODs, the only reward for crime is the money and goods the LLM produces on the spot in a free action, and both the amount and whether it is given at all are left to the LLM.
This MOD increases the take from crime, makes the weight of a bounty affect daily life, and adds options before and after you are caught.
Each feature can be turned OFF individually in the settings.

| Feature | What happens |
|---|---|
| Theft earnings | Adjusts the amount from theft in a free action, using the reward of a quest in that land as a guide |
| Shops cower and lower prices | In shops in a land where you are wanted, buy prices go down and sell prices go up. Shopkeepers who are close to you do not cower |
| Statute of limitations | The lawfulness of lands you are away from returns to normal over time |
| Pay off your bounty at the office | At the office of a land where you are wanted, paying a fine clears the bounty in that land |
| Bounty hunters | While you are wanted, bounty hunters come after you across lands. Defeating them gets you an advance on the bounty. Guild adventurers and former companions may come too |
| No guards or hunters in the underworld office | Even while wanted, guards do not spot you when you enter an underworld office. Bounty hunters do not come inside either |
| Steal in shops | You can steal a shop's goods on the trade screen. Stolen goods cannot be sold at the shop you stole them from, and sell for half at other shops |
| Fence | At an underworld office, you can sell stolen goods for 70% of the regular price |
| Underworld jobs | Take underworld jobs paying 5 to 10 times as much from the `Underground Request Board` (`裏の依頼掲示板`) at an underworld office |
| Outlaws for hire | At an underworld office, hire runaways, syndicate members, and professionals. On the underworld jobs they specialize in, you are wanted less |
| Bribing guards | When a guard spots you, you can press money into their hand and get let go |
| Companion reactions | When you commit a crime, companions who were there tell you what they think later. If you cannot come to terms, they may leave. Can be turned off in the settings |
| When you are caught | Before the trial, you are separated from your companions, and the party disbands. Can be turned off in the settings |
| Trial overhaul | A plea message, a lawyer, a plea deal, a bribe, mitigating circumstances, and acquittal depending on your plea |
| Jailbreak | While serving a sentence, build up preparations and break out of the cell by fighting the guards |
| Cellmate | At the start of a sentence, a prisoner enters your cell. If you become close, they help in the jailbreak and can be hired after release |
| Escape from the execution ground | When sentenced to death, take on an escape dungeon with the help of someone close to you |

"The weight of a bounty" is how far below 0 the lawfulness is (a lawfulness of -20 is a weight of 20).
Many of the amounts are based on "the reward of one quest in that land" (4,234G in a land of difficulty 30).
All the numbers below are default values.

#### Theft earnings

```text
[Free action] Pry open a shop's safe and take the money inside
... (the game's narration)
Your theft earnings came to 2,117 gold in total.
```

In the summary at the end of the action, the LLM judges the scale of the money stolen from 0 to 4 (the LLM is not called separately).

| Scale | Example | Guide (relative to the reward of one quest) |
|---|---|---|
| 0 | No money taken (assault, goods only, failure, proceeds from selling goods) | None |
| 1 Small change | Picked a purse | 5% |
| 2 A fair sum | A shop's register, one person's money on hand | 20% |
| 3 A large sum | A shop's safe, a wealthy mansion | 50% |
| 4 A fortune | A bank or a lord's treasury | 100% |

If the amount the LLM gave is under 50% of the guide, it is topped up to that (if it gave nothing at all, the guide as is), and if it exceeds 200%, it is cut down to that.
Thefts that went unnoticed are also counted. Theft of goods is not covered.
Proceeds from selling goods are not covered either, and the amount is not adjusted even if you sell stolen or looted goods.

#### Shops cower and lower prices

In shops in a land where you are wanted, buy prices go down and sell prices go up by the weight of the bounty × 0.5% (up to 30%).
One line appears when you enter a shop. The prices change only while you are in that land, and are not written to the save.

```text
The shopkeeper noticed the face on the wanted poster and, frightened, revised the prices. (Buy price -10%, sell price +10%)
```

If the shopkeeper's affinity is 20 (`Doesn't dislike` (`嫌いではない`)) or higher, they do not cower and the prices are as usual.

```text
〈店主の名前〉 noticed the face on the wanted poster but dealt at the usual prices.
```

If `341_shopkeeper_attitude` is installed, how the shopkeeper responds (cowering, unfazed, or taking advantage) is decided by that MOD from the shopkeeper's personality and their relationship with the protagonist.
The rate (weight of the bounty × 0.5%, up to 30%) is used as set in this MOD's settings.

#### Statute of limitations

While you are away from a land where you were wanted, the lawfulness of that land recovers by 10 every 3 months (up to the normal 10).
The days of area travel also count as days away, and a remainder under 3 months is carried over. New crimes are added to the value after recovery.

It stops during a nationwide bounty.
If the total of the bounty weights of all lands is at or above the "total bounty weight at which hunters come" (default 40) of "Bounty hunters", it stops at the point where the total reaches that value, and bounty hunters keep coming (beyond that, it is the fine at the office).
If you have shaken off the hunters or the setting makes hunters not come, it does not stop.

| Lawfulness | Over time |
|---|---|
| -30 in one land only | -20 → -10 → 0 → 10 |
| -170 in one land only | -160 → ... → stops at -40 |
| -30 where you are, -30 in a land you left | The land you left stops at -10 (total 40) |

#### Pay off your bounty at the office

If you are wanted in that land (the lawfulness is below 0), `Pay off your bounty by paying the fine` (`罰金を納めて手配を解く`) appears among the office's choices.
When you press it, it shows the amount and asks for confirmation, and if you pay, the lawfulness of that land returns to normal (10).

```text
[Office]  Browse jobs / Issue citizenship / Pay off your bounty (10,000G) / Leave / Talk
                                              ↓
                        Pay 10,000 gold / Never mind
                                              ↓
                        Money -10,000 / The bounty in this land has been cancelled
```

- Only the bounty of the land you are in is handled. The bounty of another land is paid at that land's office
- The fine is 1000 gold per point of lawfulness below 0 (3,000 gold at a lawfulness of -3)
- If you do not have enough money, nothing happens (money and lawfulness do not move)
- When you enter the office while wanted, one line about it appears
- If you quit before the game saves after paying, both the fine and the cancellation of the bounty are undone together

The record goes to `out\office_pardon.log`.

#### Bounty hunters

If you keep traveling while wanted, bounty hunters after the reward block your way.

```text
[You arrived at Sunlit Fort]
Hunters after the bounty on your head block your way.
                ↓
Battle (3 enemies. Strength is decided by the weight of the bounty)
                ↓  If you win
From the fallen hunters' purses, you took 2,700 gold, the advance on your bounty.
```

What appears is the battle with guards that the game itself sends against those who are wanted.
This feature decides only "when they come", "how strong they are", "what they are called", and the advance when you win, and
the battle, the loot, and the summary after the battle are as in the game.

There are two conditions for them to come, and they come if either is met.

| Condition | Default |
| --- | --- |
| Lawfulness of the land you are in | -20 or below |
| Total of the lawfulness values of all lands | -40 or below |

- Because of the total, they follow you even if you flee to a land where you are not wanted. A land where you are not wanted (normal 10) does not count toward the total
- At every scene where the condition is met (by default, when you arrive in a land and when days advance), a 30% draw is made, and once they come, they do not come again for 10 days in the game
- Strength is decided by the total weight of the bounty. While the bounty is light, it is the same as the game's own guards (level 21), and at a total of -55 it reaches the cap of level 76. The number of enemies is decided by the game (3)
- If you win, you get 30% of the reward of one quest at the hunters' difficulty as an advance. Times you fled or lost, and the game's own guards, are not covered
- Defeating hunters does not lower the lawfulness. In the game without MODs, fighting guards lowers the lawfulness of that land by 10, so the part for the land where the hunters appeared is restored. You can turn this off in the settings, but after a battle with one of the "Adventurers as bounty hunters" below it is always restored
- They do not interrupt during a battle, a conversation, or a scene made of several stages such as a stay or training, and come after the scene ends. If they cannot appear even after the screen changes 20 times, that attempt is given up
- They do not come while you are serving a sentence. After release, they come after a 10-day gap
- A time when the game's own guards appeared also counts as one encounter, so guards and hunters never come in a row

The days until the next hunters are counted by how much the calendar actually advanced.
The counted days remain in `state\bounty_hunter\<世界名>.json`.
If you start a new protagonist in the same world, the previous protagonist's part moves to `state\_retired\`.

| Symptom | Where to look |
| --- | --- |
| Hunters do not come | The record `out\bounty_hunter_send.log`. If the condition is met, one line remains for each time the draw missed and each time the gap was being kept. If there is not even one line, the condition is not met (the lawfulness can be seen per land in the character sheet of `121_ui_character_sheet`) |
| They come even after clearing the bounty | The bounty of another land remains in the total. Clear each land at its office, or raise the total's threshold |
| The bounty got heavier after defeating them | Check whether the record has `手配度を戻した` (lawfulness restored). If `書き戻せなかった` (could not write back) appears, your build holds the lawfulness differently |
| The name is still `衛兵` | `（N体を賞金稼ぎに改名）` (N renamed to bounty hunters) in the record. A guard that the game itself sent stays `衛兵` (Guard), which is correct |

##### Adventurers as bounty hunters

When bounty hunters come, there is a 50% chance that an adventurer living in the world comes alone in place of the usual hunters.

```text
〈Name〉, a former companion, steps into your path. They say they came for the bounty on your head.
                ↓ A conversation with 〈Name〉
Accept the challenge / Talk them out of it / Pay more than the bounty (9,436G)
```

- Those chosen are adventurers within 10 levels of the protagonist, and former companions (of any level).
  If no one fits, the usual hunters come. Companions with you now, your family, and outlaws are not chosen
- They appear with the same strength as the protagonist (or their own, if they were already stronger)
- `Talk them out of it` and `Pay more than the bounty` appear only for a former companion.
  The chance of talking them out of it depends on that person's affinity and how you parted (5 to 80%), and you can try it only once
- Someone who left with a grievance is not moved by money
- They do not die when you win. They are not seen for 90 days, and then return to their former life. You get the advance on the bounty as with the usual hunters
- If you lose, it is game over. However, each former companion leaves once without finishing you off
- Whether your companions fight beside you, leave, or take the other side follows "Companion reactions"

#### No guards or hunters in the underworld office

In the game without MODs, every time you enter a facility in a land where you are wanted, a guard may spot you, and the underworld office is no exception.
With this feature, you are not spotted by guards when entering an underworld office.

- Only during the movement into an underworld office, the lawfulness of that land is treated as normal. After entering, the lawfulness is as it was (the fine and the hunters' condition do not change)
- Even if the game saves midway through the movement, the original lawfulness is written to the save
- Hunters do not come inside an underworld office. Even if hunters are decided while you are inside, they come as you leave the office (if you do not leave before the screen changes 20 times, that attempt is given up)
- Beyond the office (the town streets and so on), you can still be spotted by guards and hunters as before

The record goes to `out\crime_overhaul.log` (the `sanctuary:` lines) and `out\bounty_hunter_send.log` (`出るまで待つ` (wait until you leave)).

#### Steal in shops

When you right-click a shop's item on the trade screen, `Buy` (`購入`) and `Steal` (`盗む`) appear (they do not appear for the goods of a shop built by a MOD).

```text
Steal → Steal (item)  Success 39%  Detection 48%  [Yes] [No]
          ↓
Dexterity check ── success → the item enters your inventory
    └ failure → Wisdom check ── success → you back off (nothing happens)
                      └ failure → "Thief!" the trade window closes and a battle with guards starts
```

- The chance of lifting it is 30% at Dex 15, plus 3% per point (up to 90%).
  It drops (10% each time) the more you continue at the same shop on the same day, and for items that are larger, more expensive, or of higher rarity (down to 5%). What you accumulated by continuing returns as the date advances
- The chance of being noticed is found by the same formula from Wisdom. The confirmation screen shows the chance of lifting it and the chance of being caught
- The guard battle is the game's own, and fighting it lowers the lawfulness of that land by 10 (the game's rule)
- Stolen equipment disappears from the shelf. Healing potions and tools are recreated by the game the next time you open the shop
- Stolen items cannot be sold at the shop you stole them from. When you press `Sell` (`売る`), the protagonist notices and calls it off, and the item stays in your inventory
  (the line shown is "...No, (item) is something I stole from this shop. If I sell it here, they'll know I stole it.").
  At other shops, the buying price for stolen goods is half the regular amount
- A stolen item put in storage or handed to a companion is still stolen when it comes back to you

#### Fence

`Sell stolen goods` (`盗品を売る`) appears at an underworld office (only when you have stolen goods).
When you press it, the trade screen opens (the heading on the left is `Fence` (`買取`)), and stolen goods are bought at 70% of the regular price. The way to sell is dragging, the same as at a shop.
As at a shop, you can haggle in the input box (you can sell at the amount the keeper agreed to).

- The regular amount is the amount when selling the item as a non-stolen item at a shop in that land
- With a syndicate member among your outlaws, the fence pays 85%
- Items that are not stolen are pushed back, and you cannot buy back what was bought
- It does not appear during the lockout caused by selling out an underworld office in a plea deal

#### Underworld jobs

When you press `Underground Request Board` at an underworld office, a list in the same form as the guild's board appears.
The quests are in the same dungeons as the game's normal quests, and the acceptance screen is as in the game.

```text
[Underground Request Board]  〈job title〉 ... / Look for a job / Cancel
                ↓  Accept a job and finish it
You received a 20,000 gold reward. (8 times the base reward of 2,500)
The authorities of 〈town〉 have begun hunting whoever did the robbery. (Lawfulness -20 → -40)
```

| Type | What you do | Unlocked after (jobs finished) | Reward | Lawfulness | Cover-up cost |
|---|---|---|---|---|---|
| Smuggling | Bring in contraband | From the start | 5x | -10 | 10% |
| Grave robbing | Plunder forbidden tombs and ruins | From the start | 5x | -10 | 10% |
| Sabotage | Burn or blow up warehouses, forts, and sluice gates | 2 | 7x | -20 | 20% |
| Jailbreak assistance | Take a prisoner out of a prison | 2 | 7x | -20 | 20% |
| Robbery | Break into mansions, caravans, and safes | 4 | 8x | -20 | 20% |
| Assassination | Eliminate a target | 6 | 10x | -30 | 30% |

- The type is chosen from among those you can take. The reward is the game's reward at the time of return multiplied by the multiplier, and finishing the job lowers the lawfulness of the quest's town
- Jobs finished in every town are counted together. When new types open, word comes from the office's keeper
- If you turn on `Cover up the evidence` before taking a job, part of the reward goes to it and finishing the job does not lower your lawfulness. It is paid when you finish, and a job you give up on costs nothing. The next job starts with your last choice
- Even with the cover-up, there is a 50% chance that rumors spread through the town (when either of the two MODs below is installed). If you finish the job with an outlaw in your party, the chance is halved to 25%. The screen before you accept shows the current chance. Unlike being wanted, a fine or the passing of time does not clear them
  - In a world where `339_town_factions` is enabled, how that town's faction regards you falls by half of the lawfulness you avoided losing (5 for smuggling and grave robbing, 10 for sabotage, jailbreak assistance, and robbery, 15 for assassination).
  - In `317_reputation`, you gain the same amount of notoriety, and the rumor becomes material for your reputation in that town
- You switch the cover-up by pressing `Cover-up: no` below the accept button
- With outlaws in your party, the lawfulness you lose and the reward change (see the next section). The acceptance screen shows the values with your current companions counted in
- `Look for a job` appears only when you have fewer than 2 unfinished underworld jobs (the same rule as the guild board)
- An underworld job is withdrawn and disappears from the list after the length of one stay at an inn plus a third of it (7 to 30 days): 120 days when a stay is 3 months, 14 days when it is 1 week. The number of days is set when you look for the job. If you are in the middle of taking it, it waits until you return, and if you come back without finishing it, it is withdrawn the next time days advance or you open the office list
- It does not appear on the guild board
- If `301_quest_from_conversation` is installed, an underworld job you finished reaches the conversation with the office's keeper. The townspeople do not learn who did it, and it reaches them as a rumor that something like that happened (the same for the escape from the execution ground, and the person who guided you knows)
- The `Underground Request Board` is a slot the official game has not implemented. If the official game implements it, this MOD does not touch the slot, and underworld jobs no longer appear

#### Outlaws for hire

From `Outlaws for hire` (`裏稼業の冒険者`) at an underworld office, you can hire adventurers who specialize in criminal work.
They are not registered at the guild, and they never turn a job down because it is a crime.

```text
[Outlaws for hire]  〈name〉 Lv24            〈name〉 Lv27            Ask for an introduction / Cancel
                    Specialty: Jailbreak    Specialty: Smuggling
        ↓ Press one and a conversation starts
Runaway (specialty: Jailbreak): On their specialty, half the lawfulness loss / Costs half the usual price to hire / ...
        ↓
Hire them by the same procedure as the guild's adventurers
```

There are three backgrounds, each with different effects.

| Background | Who they are | Benefit | Cost |
|---|---|---|---|
| Runaway | Someone on the run for what their own greed or anger made them do, who can no longer take honest work | Costs half the usual price to hire. Half the lawfulness loss on underworld jobs of their specialty | While they are with you, bounty hunters are 1.5 times as likely to come |
| Syndicate | One of an underworld organization that runs on turf and saving face | The fence pays 85% instead of 70%. Half the lawfulness loss on underworld jobs of their specialty | 10% of the reward of underworld jobs goes to the syndicate |
| Professional | Someone who chose crime as a trade and lives by skill alone | You are not wanted for underworld jobs of their specialty | Costs twice the usual price to hire |

- The specialty is one of the six types of underworld jobs
- The effects work only while they are with you. Having several people of the same background does not add up
- With an outlaw of any background in your party, a job with the evidence covered up is less likely to become a rumor (half the chance, whatever their specialty)
- Up to three people per office. While there is room, `Ask for an introduction` (`口利きを頼む`) brings in one more (a person created on the spot. The LLM writes the name, the background, and the personality). Most come from other towns and villages or are drifters with no fixed home, and at most one person per office is a local. Names follow those of the people living where they were born. The three people at an office never share a former trade, temperament, habit, code, or look. Those you have hired also count toward the three
- If you do not like someone, `Dismiss` (`帰ってもらう`) in the conversation frees the seat. You never meet them again, and anything you gave them is gone too
- Someone you part with after hiring is back among the people at their office the next time you visit it, and you can hire them again
- They do not appear during the lockout caused by selling out an underworld office in a plea deal

If you choose `Detailed window` for `How outlaws are shown` in the settings, a screen that lines up faces, manners, backgrounds, codes, estimated hire prices, and effects in three columns opens instead of the list of choices.
The people, the effects, and the way of hiring are the same either way.
Portraits of people you have not talked to yet are made one at a time while the screen is open.

Outlaws are not written to the save or to the world's data. They are recorded in `state\modnpc\<world name>×<protagonist>.json`.
Remove the MOD and they are gone, along with the items you gave them, even if they are in your party. Put it back and they return.

#### Bribing guards

When a guard spots you in a land where you are wanted, `Bribe them` (`金を握らせる`) appears below `Surrender quietly` (`大人しく捕まる`) and `Resist!` (`抵抗する！`).
In the game without MODs too, you can write a bribe in the input box, but the judgment is left to the LLM and the chance is not shown. This one is a Charm check, and the chance is shown on screen.

```text
Bribe them (24,216G, 28% chance)
  Accepted → "...I saw nothing today" → you return to where you were
  Pushed back → "Trying to buy an officer? You've got nerve. Come with me"
                   Surrender quietly → trial (because of the bribery, the sentence is 5 years longer. The bribe to the judge does not appear)
                   Resist!           → the game's own guard battle
```

- The amount is the reward of one quest, and you pay whether it is accepted or pushed back. If you cannot pay, it does not appear
- The chance of being let go is 50% at Charm 15, plus 3% per point, and down 0.5% for each weight of the bounty in that land (5 to 95%)
- Even if you are let go, the bounty remains
- Even if you reload after being pushed back, the bribe no longer appears

#### Crime record

All that the game without MODs keeps is the lawfulness of each land, and misdeeds that did not get you wanted are kept nowhere.
This MOD records each crime the protagonist commits.
The record itself is not shown on the screen.

- It records crimes committed in a free action, theft in shops, finished underworld jobs, jailbreaks, and escapes from the execution ground
- A crime has a grade (petty, theft, sabotage, robbery, killing) and a degree to which it is known

| How far it is known | When | Who knows |
|---|---|---|
| Found out | You became wanted, were seen, or were confronted | Anyone |
| Rumor | An underworld job that became a rumor despite the cover-up, a crime you are suspected of | Anyone |
| Secret | No one noticed, or an underworld job that did not become a rumor | Only the companions who were there |

- The person you talk to is told only of the crimes that person knows about
- When you pay a fine, serve your term, or are acquitted, the crimes known in that land count as atoned for. Those who remember an atoned crime still remember it
- When a companion who knows a secret leaves with a grievance, that crime becomes a rumor
- Of the crimes from before this feature was added, only those of the lands where you are wanted now and those behind the notoriety of `317_reputation` are carried over

The record stays in `state\crimes\<世界名>×<主人公>.json`.

#### Companion reactions

When you commit a crime, companions who were there tell you what they think later.

```text
[You arrived at a facility]
〈Companion〉: Could you spare me a moment? ...It's about the innkeeper, a month ago.
                ↓ When the conversation ends
〈Companion〉 seems to have accepted it. / 〈Companion〉 still doesn't seem to accept it.
```

- Once 30 days have passed since the crime, there is a 50% chance they speak to you as you enter or leave a facility. If the draw misses, it is drawn again 30 days later
- Each companion speaks once per grade of crime (theft, sabotage, robbery, killing). A companion who accepted a heavy crime does not bring up lighter ones. They do not speak to you about petty crimes
- Whether they accept it or still resent it is decided from what was said and the companion's personality
- For crimes heavier than theft, a companion may leave on their own if you talk it over and still cannot come to terms
- Outlaws only give their impressions of the job and hold no grievance
- A companion who belongs to a faction of `339_town_factions` confides that they are torn between the two when that faction is sending assassins after the protagonist

When a rival or a former companion blocks your way, each of the companions with you also decides where they stand.

| Companion | What they may do |
|---|---|
| Has accepted it, or has not talked about it yet | Fight beside you |
| Still resents it (theft, sabotage), or learned of the crime for the first time there | Fight beside you, leave |
| Still resents it (robbery, killing) | Fight beside you, leave, take the other side (one companion at most) |

Companions do not leave in battles with the usual bounty hunters or guards, or in quest battles.

You can hire someone who left with a grievance again.
However, that person decides whether to agree by their own personality and feelings.
After a refusal, the answer stays the same until something changes, such as atoning for the crime, a rise in affinity, or the passing of days.

"How companions react to your crimes" in the settings decides how far this goes.

| Setting | They speak to you | They leave | They side with whoever blocks your way |
|---|---|---|---|
| Off | No | No | No |
| May leave | Yes | Yes | No |
| May turn on you (default) | Yes | Yes | Yes |

#### When you are caught

When you are caught, you are separated from your companions before the trial, and the party disbands (in the game without MODs, companions follow you to the trial and to prison).

```text
You were separated from 〈companion's name〉, and the party disbanded.
```

- Companions return to the place where they were hired. They do not return even if you are acquitted or leave prison, so go and hire them again
- With "Part from your companions when arrested" OFF in the settings, the party does not disband
- Only your cellmate fights with you in the jailbreak, and only the person who guided you accompanies you in the escape from the execution ground
- While you are in prison, the contract of a rented house (`330_real_estate`) is terminated

#### Trial overhaul

On the screen after the prosecution's demand for a sentence, the words you write in the input box and send become your plea to the judge (this is how the game without MODs works, but it is not shown on screen).
When you enter the trial screen, this is shown in the story text panel.
The judge and the prosecution are also given the weight of the bounty, your activity in that land, and your life record (mitigating circumstances).

On the trial screen, three options are lined up. Pressing one does not advance to the verdict and returns to the same screen.

| Option | Cost | Effect |
|---|---|---|
| Hire a lawyer | The reward of one quest | No death sentence, and the sentence is at most 70% of the demand |
| Plea deal (sell out the underworld office) | None | No death sentence, and the sentence is at most half the demand. For 1 year after you leave prison (from that day if acquitted), no underworld office gives you work. It appears only when you have finished an underworld job |
| Slip the judge a bribe | Twice the reward of one quest | A Charm check. If accepted, no death sentence, and the sentence is at most 30% of the demand. If pushed back, the sentence is 5 years longer |

When they are stacked, they multiply (for a lawyer and a plea deal, 0.7 × 0.5 of the demand). If the demand is the death penalty, it is counted on a basis of 20 years, and if the judge's sentence is lighter than that, the judge's sentence stays.
When the sentence is revised, one line appears after the verdict.

If a plea you wrote in the input box overturns the crime itself (concrete proof of a false accusation, self-defense, or backing for unavoidable circumstances), and the judge is convinced, you are acquitted.
One `Acquitted` (`無罪放免`) appears on the verdict screen, and when you press it you are freed on the spot, and since the same crime is never questioned again, the lawfulness of that land returns to normal (10).

- The path to acquittal opens only when you wrote a plea of 10 or more characters in the input box. The buttons `It's a false accusation.` (`濡れ衣だ`) and `All right.` (`わかりました`) alone do not open it
- It is not an acquittal when the demand is the death penalty, or when the bribe was pushed back
- Remorse, sympathy, apologies, and denials without grounds do not lead to acquittal. A lawyer, a plea deal, and a bribe only lighten the sentence and do not help toward acquittal
- Even if you are acquitted after offering a plea deal, the fact that you sold out the office does not disappear. For 1 year from the day of release, you are shut out of underworld offices

```text
The verdict is not guilty. The defendant was released.
This crime in (land) will never be questioned again. (Lawfulness -30 → 10)
```

#### Jailbreak

During each year's screen while serving a sentence, `Attempt a jailbreak` (`脱獄を試みる`) appears.

```text
[Serving a sentence]  Serve sentence / Attempt a jailbreak (Prep 0/5)
              ↓
          Dig at the wall (Dex 95%, risk 10%) / Win over a guard (12,108G) / Scout a way out (Wis 41%, risk 10%)
          Break out (Prep 0/5) / Cancel
```

- Preparation costs that year of the sentence (one year passes, and the term is also reduced by one year). You can build up to 5
- Digging at the wall and scouting a way out are Dexterity and Wisdom checks. If you are exposed, the preparation is ruined and the term is extended by 2 years (exposure is 10% plus 5% per preparation)
- Winning over a guard is a preparation bought with half the reward of one quest, and it always bears fruit and never gets exposed
- When you carry it out, you fight the guards (the game's own guards). The opponents are 15% weaker for each preparation.
  If you win or get away, you get out of the prison, and the lawfulness of that land drops by 20. If you fall, it is game over
- In the breakout battle, you fight with a makeshift weapon (a sharpened piece of iron) and armor (prison clothes) in place of your confiscated equipment.
  Their strength is 30% of your current equipment. Types that are bare-handed or armorless are not given.
  When the battle ends, you return to your original equipment (the makeshift items do not enter your inventory)
- When you have served your term, or when you receive a new sentence, preparations are not carried over

#### Cellmate

When a sentence begins, there is a 50% chance a new prisoner enters the same cell (a person created on the spot. The LLM writes the name, the crime, and the personality).
There are 16 ways they treat a cellmate: some share what they have, some are indifferent, some are show-offs, some are suspicious, and so on.
Names follow those of the people already in that land.
`Talk to 〈name〉` appears on each year's screen, and you can talk through the game's conversation (the year does not advance).

- Each year spent in the same cell raises affinity by 10
- At affinity 40 or higher, they join you in the breakout and fight together, and remain a companion after leaving prison. If they fall in battle, they leave as a companion's death
- When the protagonist leaves prison, the prisoner also leaves prison and joins the adventurers at that town's guild (you can hire them by the game's procedure)
- Even after hiring, they remember and talk about having been in the same cell. If affinity reaches 60, they can also be the guide for the escape from the execution ground
- One at a time. They do not appear when you are caught in a town with no guild

The cellmate is not written to the save or to the world's data. They are recorded in `state\modnpc\<world name>×<protagonist>.json`.
Remove the MOD and they are gone, along with the items you gave them, even if they are in your party. Put it back and they return.
If you save in the middle of a conversation with them and remove the MOD, you continue from the screen before the conversation.
Cellmates you met up to version 9 remain in the save as the game's own people, and do not disappear even if you remove the MOD.

#### Escape from the execution ground

When sentenced to death, if there is a person with affinity 60 or higher (a companion or an acquaintance), `Gamble on 〈name〉's help` appears below `No way!` (`嫌だ！`).
When you press it, an escape dungeon set in that town's prison and execution ground starts without going through the acceptance screen.

- Only the person who guided you accompanies you (they join the party when you press it)
- The difficulty is "the higher of the land's difficulty and the average level of the protagonist and the guide, plus 10" (capped at 76). A strength that does not assume you will clear it
- If you clear it, you escape outside, and the lawfulness of the land where you were caught drops by 30 (there is no reward). If you withdraw, you are executed, and if the party is wiped out, it is game over
- It does not appear when the death sentence was reduced to a prison term by a trial option

#### Settings

The settings are changed on the bundled screen opened from `Settings…` on the loader's settings screen.
The 17 features above are listed on the left, and the items of the selected feature (ON/OFF, amounts, chances, and so on) appear on the right with their defaults and descriptions. They apply in every world.

Clearing a bounty at the office and the bounty hunters used to be separate MODs (`309_office_pardon` and `316_bounty_hunter`).
When you update to this version, the values chosen in those two are carried over to the same items of this MOD, and the one you had turned off also starts turned off in this MOD.
The "lawfulness counted as wanted" setting of `309_office_pardon` was removed. For the fine too, as for the hunters and the statute of limitations, a lawfulness below 0 counts as wanted (a value you had changed is not carried over).

The log from when this MOD runs goes to `out\crime_overhaul.log` (`out\` is created in the distribution folder when you start the game).

#### LLM usage

- Setting "Chance the hunter is an existing adventurer (%)": extra requests for the talk and your companions' reactions each time an adventurer comes for you (several thousand tokens in total)
- Setting "Outlaws for hire": about 3 requests (roughly 4,500 tokens in total) each time an outlaw is found
- Setting "How companions react to your crimes": unless "Off", one conversation (roughly 6,000 tokens) each time a companion comes to talk, and 1 request (roughly 2,500 tokens) each time a rival or the like blocks your way
- Setting "Cellmates": about 3 requests (roughly 4,000 tokens in total) each time a cellmate appears

### `337_conversation_affinity`: Affinity changes through conversation

In the game without MODs, an NPC's affinity only rises by +20 for a companion when you clear a quest, and it hardly moves through conversation.
With this MOD installed, each time you close a conversation, it judges how the other person's feelings moved, and affinity goes up or down.
The judgment is carried together in the game's own conversation summary, so the number of LLM calls does not increase.
Nothing appears on screen.
When the affinity tier changes, it shows up in the other person's attitude (the game's emotion text).

#### Rules

- The judgment is made once, when the conversation is closed. It is a tier from -3 to +3, and exchanges that are just about business or ordinary small talk are almost 0. Flattery or fawning alone does not raise it
- Just talking also gives +2. Small talk and shopping count the same, and any rise from the judgment is added on top
  - It reaches only up to affinity 20 (`Does not dislike you` (`嫌いではない`))
  - It is not given for a conversation that displeased the person, or while affinity is below 0
- When the judgment raises it, it is +2 per tier (up to +6), and when it falls, it is -4 per tier (up to -12)
- Conversation alone raises affinity only up to 60 (`Feels you are a companion` (`仲間だと感じている`)). Above that, you raise it by accompanying them on quests
- If another MOD has narrowed the upper limit for a given person, it stops there (the loader's integration API `talk_affinity`)
- From the same person, the rise for just talking and the rise from the judgment each happen at most once a day. Days advance only through stays and moving between towns, so you cannot farm it by talking in the same town
- The decrease takes effect every time you converse. If you repeat rude conversations, they will dislike you that much more
- A conversation that you opened and closed right away is not judged, and gives nothing for just talking either. If you said something, or took an action such as giving a gift or buying and selling, it is judged
- Only the one conversation partner is judged. Companions who sat in through `404_party_talk` are not judged
- MOD NPCs (the caretaker of `330_` and the keeper of `331_`) are not covered. People another MOD asks to include are treated like the game's own NPCs (the loader's integration API `talk_affinity`)
- The judgment's answer does not get mixed into the summary text, the conversation memory, or the save
- When a conversation was not closed through the regular route (such as returning to the title in the middle of a conversation), the judgment does not run either, as with the game's summary

| Setting | Default | Meaning |
| --- | --- | --- |
| Gain per step | 2 | Added for each tier of judgment +1 to +3 |
| Loss per step | 4 | Subtracted for each tier of judgment -1 to -3 |
| Just talking raises affinity | ON | +2 for conversations judged 0 or higher. When OFF, affinity rises only from conversations judged above 0 |
| Ceiling for talk | 60 | Conversation alone does not raise it above this |
| Gain once a day per person | ON | The decrease takes effect every time |

#### Overlap with other MODs

| MOD | What happens |
| --- | --- |
| `326_npc_travel` | The "affinity 20 or more" condition for going on a journey can now be reached through conversation too |
| `336_crime_overhaul` | The "affinity 20 or more" at which shopkeepers stop being cowed by your infamy can now be reached through conversation too |
| `125_balance_charisma_impression` | When affinity rises, the shortfall in "closeness" shrinks and the Charm tier goes up |

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| It does not move even when you talk | `zero` (judgment 0), `daily` (already rose today), or `ceiling` (upper limit) on the `judge:` line of `out\conversation_affinity.log` tells you the reason. When the rise for just talking was given, `[contact +2]` appears at the end of the line. For a person whose upper limit another MOD narrowed, `[ceiling 30 by <MOD>]` appears at the end of the line. If it is `skip:`, no judgment was made |
| It moves too much or too little | Change "Gain per step" and "Loss per step". One quest clear gives a companion +20 |
| It is slow from closing the conversation to the next screen | It is extended by the two extra items of the judgment in the summary's reply (measured, the whole closing of a conversation takes 1.8 seconds). If `talk summary: retry` appears, the summary failed in the form with the judgment added and was resent in the original form (the loader has just one wrapper that adds the judgment to the summary, so no matter how many MODs ride on the same summary, there is only one resend) |

### `338_town_incidents`: Troubles such as bandits and plagues, and good events such as festivals and bountiful harvests, occur in towns and change day by day

In the game without MODs, a town does not change at all unless the player does something.
With this MOD installed, incidents occur in towns around the world as days advance.
Troubles such as bandits, plagues, and monster attacks progress, if left alone, from Signs → Worsening → Severe, and finally settle on their own.
They can be resolved by a quest that appears on that town's guild board.
Good events such as festivals and bountiful harvests produce no quest, and settle after going through the stages of each incident, such as Signs → Thriving → Waning.
In a town where an incident is occurring, the situation shows up in prices, conversations, and scene descriptions.
You can add incidents with files, and rewrite or stop the bundled ones (see "Adding incidents").

```text
[Stay at an inn / move to another town]
[You arrive at Ash City]
People coughing are a common sight all over town.
If you go to the Ash City Adventurers' Guild, there may be a quest asking for help with this matter.
[You enter a shop]
With the disease going around, medicine is flying off the shelves and prices are up.
[You open the board at the guild]
A new quest about the outbreak of the infectious disease has been posted on the board.
                ↓ If left alone: Signs → Worsening → Severe → settles on its own
[You resolve the quest]
The outbreak of the infectious disease in Ash City will now subside.
```

The names and scene text are written just once by the LLM, in that world's own words, when the incident occurs (the example above is the text used when the LLM is not used).
In a Western world it is written as "a band of outlaws", and in a cyberpunk world as "a gang war", so the substance of the incident is written to fit the world.

#### Rules

- When days advance (stays, moving between towns, free actions. They do not advance during a quest), a single draw is made for the whole world every 15 to 45 days in total (the 30-day base shifted by up to 15 days either way; decided anew at each draw), and with a 25% chance an incident occurs
- Incidents occur only in towns you have visited that have a guild (village, town, or city). They can occur in the town you are in
- Only one incident occurs in a town. At most 3 at the same time in the whole world. A town where one has ended is not hit for 180 days
- No matter how many days advance at once, at most one occurs (3 do not occur during a 90-day trip on foot)
- If left alone, it moves to the next stage every 60 days, and settles on its own 90 days after reaching the last stage. A trouble has three stages, Signs → Worsening → Severe, and a good event has stages per incident
- At most one stage advances at a time. Even if many days pass at once, such as a trip on foot, it does not jump from Signs to Severe
- From occurrence to settling on its own, a trouble takes, by default, 3 stays at an inn (when one stay is 3 months), or 3 trips on foot
- The quest to resolve a trouble is created when you open the board at that town's guild, or when you accept a request from a townsperson (the incident's description is passed to the game's own quest generation). Difficulty and reward stay as the game decided
- On the board, `(town incident)` (`（街の出来事）`) is attached after the title of a quest that resolves an incident. Even if there are other quests with similar titles, resolving the one with this mark ends the incident. The quest's title also appears on the incident list card
- The incident continues even if you fail the quest or abandon it
- When it settles on its own, a quest left unresolved is cleared from the world (if you are in the middle of taking it, after you return)
- When it settles on its own, you are told by a sentence ending in "it seems". If you are in that town, on the spot; if you are in another town, once, the next time you arrive in that town
- A quest the player resolved remains like a normal quest and counts as an achievement for that town (picked up by the reputation of `317_reputation` and the guide text of `321_area_chronicle`)
- A good event creates no quest and adds no guidance to the guild. It is half as likely as a trouble

#### Requests from townspeople

When a trouble worsens, people in the town come to you for help.
As you enter a facility in that town, its owner speaks to you.

```text
[You enter the clinic in the Ashen Capital]
(The owner of the clinic speaks to you)
"Ah, you came at a good time. The sick keep coming and I am out of beds. Could you track down the source?"
  > Accept the request
  > Turn down the request
  > End conversation
[Accept the request]
You accepted (the clinic owner)'s request.
The terms of "The Bottom of the Black Well" are settled. You can take the quest from the board at the Ashen Capital guild.
```

| Stage | Who asks |
| --- | --- |
| Signs | Nobody |
| Worsening | The owner of a facility hit by the incident (the table below) |
| Severe | The owner of a facility hit by the incident, and also the owners of the inn, the guild, and the town office |

| Facility hit | Incident |
| --- | --- |
| General store (specialty shop if there is none) | Outlaws, shaken currency, hoarding, flood of black-market goods |
| General store | Unrest, supply cutoff |
| Clinic | Epidemic, disaster aftermath (blacksmith if there is none) |
| Blacksmith | Invading threat (town office if there is none), tightened crackdown (specialty shop, then general store, if there is none) |
| Inn | Inexplicable happenings, disappearances, influx of people |
| Town office | Power vacuum |

In a town with none of these facilities, the innkeeper asks.
For hoarding it is the blacksmith if there is no specialty shop either, and for an influx of people it is the clinic if there is no inn.
In a tightened crackdown, the town office does not ask even at the severe stage.

- Someone speaks to you only once per stage. If the conditions are met, it always happens
- You can type and ask about the situation before you answer. Ending the conversation without an answer is not a refusal, and the choices appear again when you talk to that person until the stage changes
- If you accept, a quest appears on the guild's board. If it is already there, you have accepted that quest (no new one is made)
- Take the quest from the guild's board. The person who asked only passes the matter on and does not become the client
- The quest's content is made from the incident and is not affected by what you said in the conversation
- After you accept and resolve it, the person who asked thanks you the next time you talk
- Other adventurers (the rivals of `354_rival_adventurer`) do not resolve a quest you accepted this way before you
- Turning a request down does not lower affinity. Nobody asks again at that stage, and at the severe stage another person asks once
- If you accept and leave it alone, the incident goes on, and the quest disappears if the incident settles on its own. The next time you talk to the person who asked, they know you were not in time. Affinity does not go down
- Nobody asks when the owner is absent, dead, resting, traveling, or in your party. In a town where you are wanted, the owner of the town office does not ask
- Nobody speaks to you during a battle, a conversation, or a quest, or in jail. If an assassin or a rival speaks to you at the same moment, the request waits until the next time you enter a facility

#### Incidents that can occur

Prices are raised or lowered per stage. The buy price is for the shop's goods, and the sell price is the amount for selling what you hold.

##### Troubles (Signs / Worsening / Severe)

| Incident | Examples per world | Effect on prices |
|---|---|---|
| Outlaws on the Prowl | A bandit gang / a band of outlaws / a gang / raiders | Buy price of all goods +10 / 20 / 35% |
| Epidemic | A plague / cholera / a bioengineered virus / a mutant sickness | Buy price of medicines +25 / 50 / 100%, foods +10 / 20 / 30% |
| Invading Threat | A horde of monsters / a pack of wolves or coyotes / rogue combat drones / a pack of mutant creatures | Buy and sell prices of weapons and armor +15 / 30 / 50% |
| Unrest | A peasant uprising / a miners' strike / a riot / a fight over rations | Sell price of all goods -10 / 20 / 35%, buy price +5 / 10 / 15% |
| Supply Cutoff | A crop failure / a drought / a factory shutdown or logistics breakdown / a polluted water source | Buy price of foods +20 / 40 / 80%, inn fee +20 / 40 / 80% |
| Disaster Aftermath | A great fire / a tornado / a large blackout or a collapse of equipment / a sandstorm or earthquake | Buy and sell prices of materials and tools +15 / 30 / 50% |
| Shaken Trust in Money | Counterfeit coins / counterfeit notes / tampered payments or forged credit / forged ration tokens | Sell price of all goods -10 / 20 / 35% |
| Hoarding | A merchants' collusion / a railway company's monopoly / a corporate monopoly / a faction that holds the water | Chooses one type of goods, and only its buy price +30 / 60 / 120% |
| Inexplicable Happenings | A strange phenomenon / a ghost story / a mysterious signal or a ghost in the net / a spreading anomalous zone | Buy price of tools +15 / 30 / 50%, inn fee +10 / 25 / 50% |
| Disappearances | Kidnappers / people hunters / organ hunters / slave hunters | Inn fee +20 / 40 / 80% |
| Flood of Black-Market Goods | Smuggled goods / bootleg liquor / illegal modified parts / looted goods being resold | Buy and sell prices of all goods -10 / 15 / 25% |
| Tightened Crackdown | Guard checkpoints / the sheriff's tightening / corporate security martial law / a warlord's control | Buy price of weapons and armor +20 / 40 / 60%, sell price of all goods -5 / 10 / 15% |
| Power Vacuum | A lord's sudden death / the sheriff's murder / the assassination of a corporate executive / the death of a boss | Buy price of all goods +5 / 10 / 20%, sell price -5 / 10 / 20% |
| Influx of People | Refugees / settlers / immigrants / evacuees | Buy price of foods +10 / 25 / 50%, inn fee +25 / 50 / 100% |

##### Good events (no quest)

| Incident | Stages | Examples per world | Effect on prices |
|---|---|---|---|
| Festival | Signs / Thriving / Waning | A harvest festival / a founding anniversary celebration / the celebration of a new railway opening / a corporate anniversary ceremony | Sell price of all goods +5 / 15 / 5%, buy price of foods +5 / 15 / 5%, inn fee +10 / 30 / 10% |
| Bountiful Harvest | Signs / Thriving / Waning | A bumper crop / a bumper catch / a banner year for the culture vats / a recovered polluted water source | Buy price of foods -10 / 25 / 10% |
| Trade Boom | Signs / Thriving / Waning | A caravan's visit / a busy port / the opening of a new sea route / the arrival of a supply ship | Buy price of all goods -5 / 12 / 5% |
| Sudden Boom | Omen / Heated / Collapse / Waning | A new vein / a gold rush / a craze for a technology / the discovery of relics | Buy price of all goods +5 / 15 / -10 / -5%, sell price +10 / 30 / -25 / -10% |

- A sudden boom bursts after overheating. You can earn by selling while it is heated, but at the collapse stage the sell price drops sharply
- Foods include the foods and drinks that the game classifies as healing items (preserved food, liquor, and so on). Medicines are the other healing items
- With an invading threat the sell price goes up, and with a flood of black-market goods the buy price goes down. You can also earn without resolving them
- The size of the town changes how likely incidents are. Villages are prone to invading threats, supply cutoffs, disappearances, and bountiful harvests. Towns are prone to outlaws, hoarding, influx of people, sudden booms, festivals, bountiful harvests, and trade. Cities are prone to epidemics, unrest, money, black-market goods, crackdowns, power vacuums, festivals, and trade. Disaster aftermath and inexplicable happenings are about equally likely anywhere
- An incident the LLM answers "does not suit this world" with is redrawn as a different type (up to 2 times). This is to avoid bloody incidents in a peaceful world setting. In most cases, though, the LLM rewrites it into a form that could exist in that world (on animal islands with neither conflict nor money, an invading threat became "a herd of unidentified beasts", and counterfeit money became "fake shell notes"). If you do not want a particular type to occur, turn it OFF in the setting "Incident types"
- Prices change only while you are in a town where an incident is occurring (they are removed when saving, so nothing remains in the save)

#### Viewing the situation in each land

One MOD button (a gear) is added to the right of the icons at the lower left of the screen (Inventory, Settings, Character info, Crafting).
The game's four shift slightly to the left. The features of other MODs also gather in this button, so the button stays one even as MODs increase.
When you press it, the list of MOD features opens, and when you choose `Town Incidents` (`各地の出来事`), a window opens.
When a new incident occurs and when a stage advances, a red dot is attached to the upper right of the button and to the `Town Incidents` row (it disappears when you select the row).

Below the window's heading, the town you are in and the incidents in progress in that town appear.
On the left are the cards of incidents in progress, with the more severe stages on top. On the right is "Ended in the past year". Both can be scrolled.

- The top row of a card shows the town's name, the incident's name, and the stage. For troubles, Signs, Worsening, and Severe are shown in yellow, orange, and red; for good events, Signs and Thriving are green and Waning is gray (the collapse of a sudden boom is red)
- A gauge with as many marks as there are stages (filled from the first to the current stage), and "75 days since it began. About 45 days until it worsens." (for a good event, per-incident phrasing such as "until it gets lively" or "until it bursts")
- A summary. It shows the current stage's situation in one sentence. When the incident occurs, the LLM writes, together with the name, a sentence per stage in that world's own words (the LLM writes up to the 4th stage. From the 5th stage on, the first stage's sentence is used). When the LLM could not be used, the description per incident type appears (such as "A disease is spreading in town, and people are collapsing")
- Effects ("Buy price of medicines +50%, buy price of foods +20%"). The numbers are green if they are favorable to the protagonist (the buy price drops, the sell price rises), red if unfavorable (the buy price rises, the sell price drops, the inn fee rises), and orange if buying and selling move in the same direction
- Quest (troubles only). "Posted on the board." or "Not posted yet (it appears when you open the board at (the town's guild name))." and, if another adventurer is aiming at that quest, "The adventurer (name) has started moving toward a resolution."
- For ended ones, the date, the town and name, and how it ended (resolved = green, resolved by the adventurer (name) = orange, settled on its own, calmed down, or waned = gray)

You can choose in the settings, for the date, "Days" ("75 days since it began. About 45 days until it worsens.") or "Vague" ("It has been going on for a long time. It may worsen before long."),
and for the effect on prices, "Numbers" ("Buy price of medicines +50%"), "Words" ("Medicines are getting more expensive"), or "Do not show".

The icon of the `Town Incidents` row in the list is a caution sign (an exclamation mark in a yellow triangle).

#### Adding incidents

The table of incidents is in the MOD folder's `incidents.default.json` (the 18 bundled kinds).
To add one, create a `kinds` folder in the MOD folder and write one incident in one `.json` file (the file name is free).
If you write it with the same `key` as a bundled incident, it replaces that incident, and if you write only `{"key": "…", "enabled": false}`, it stops that incident.
To rewrite the whole table, copy `incidents.default.json` under the name `incidents.json` and edit it (if it exists, that one is read. It is not overwritten by updates).
The text shown in English worlds is in `incidents.default.en.json`.
To edit it, copy it under the name `incidents.en.json` and edit it (if it exists, that one is read. It is not overwritten by updates).
The English text applies only to incidents of the bundled table (when there is no `incidents.json`).

It is reread when you restart the game.
A wrongly written incident is skipped, and the others occur as usual.
The reason for skipping is shown on the `WARN kinds:` line of `out\town_incidents.log` and under the "Incident types" tab of the settings screen.
While there are typos or unreadable files, an incident that is occurring now but cannot be looked up in the table is kept without being ended (if you fix it, it continues from where it was).
Do not delete the `key` of an incident that is occurring (the record looks up the table by `key`).

##### Incident fields

| Field | Required | Contents |
|---|---|---|
| `key` | Required | A name of letters, digits, and `_`. It is written in the record, so do not change it once you have played |
| `name` | Required | The name. Used when the LLM could not write one, and the default on the list |
| `what` | Required | A description of what is happening. It is passed to the LLM, and when the LLM could not write one, it becomes the list's summary |
| `examples` | Optional | Examples per world, separated by `／`. Passed to the LLM |
| `size` | Optional | The town sizes where it is likely to occur. A list of `village`, `town`, and `city`. If omitted, it is about equally likely anywhere (`"any"`) |
| `weight` | Optional | A multiplier for how likely it is. Default 1. Bundled good events are 0.5 |
| `quest` | Optional | The content of the quest to resolve it (the text used when the LLM could not write one). If omitted or `null`, it becomes a good event with no quest |
| `stages` | Required | The list of stages (the table below). Any number |
| `end` | Optional | The wording from the last stage until it settles (the "ends" in "about 90 days until it ends"). Default "settles" |
| `ended` | Optional | The wording in the ended column when it settled on its own. Default "Settled on its own" |
| `shop` | Optional | One line when you enter a shop (when the LLM could not write one) |
| `shop_turn` | Optional | For an incident whose price direction changes midway (such as prices rising and then collapsing), the shop line after the change. If omitted, `shop` |
| `settled` | Optional | The message when it settled on its own. `{town}` becomes the town's name |
| `rumor` | Optional | A rumor among residents of other towns. `{town}` becomes the town's name |
| `askers` | Optional | The facilities whose owner asks for help, in order. The owner of the first facility in the list that has one asks. `inn`, `guild`, `administrative_office` (town office), `medical_facility` (clinic), `general_store`, `specialty_shop`, `blacksmith`. In a town with none of them, or if omitted, the inn |
| `office_asks` | Optional | Whether the town office also asks at the last stage. Default `true`. Use `false` for an incident caused by the office's side |
| `enabled` | Optional | `false` stops it |

Townspeople ask from the 2nd stage on, at stages whose `tone` is `bad`. The inn, the guild, and the town office join at the last stage.
`{goods}` inside `shop`, `shop_turn`, `settled`, `rumor`, and a stage's `arrive` becomes the name of the type of goods chosen by `random`.
The shop line appears only when prices are moving at that stage (it does not appear when you set "Size of the effect on prices" to 0% either).

##### Stage fields

| Field | Required | Contents |
|---|---|---|
| `name` | Required | The stage's name. Shown on the list's gauge and heading |
| `tone` | Required | `bad` (the color for troubles), `good` (the color for good events), or `calm` (gray). If `bad` continues, yellow, orange, red; if just one, red |
| `into` | Required from the 2nd stage | The wording when moving into this stage (the "worsens" in "about 45 days until it worsens") |
| `arrive` | Required | One line when you arrive in the town (when the LLM could not write one. The LLM writes up to the 4th stage) |
| `prices` | Optional | A list of effects on prices. `goods` is `"all"` (all goods), `"random"` (one type chosen when it occurs), or a list of goods types, and `buy` and `sell` are in % |
| `inn` | Optional | The inn fee in % |

The goods types are `weapon` (weapons), `wearable` (armor), `medicine` (medicines), `food` (foods), `utility` (tools), and `material` (materials).

##### Examples

Stop the bundled outlaws (`kinds\no_outlaws.json`).
You can also stop it with the check in the settings screen. If you stop it with a file, it stays stopped even if you delete the setting.
Whichever way you stop it, it only no longer occurs anew, and the ones occurring now go on to the end.
If you delete the file of an incident you added, the incident's contents disappear, so the ones occurring now end at the next day advance as if settled on their own (the board's quests are also cleared).

```json
{"key": "outlaws", "enabled": false}
```

Replace the bundled bountiful harvest with a 2-stage one with a larger price drop (`kinds\harvest.json`).

```json
{
  "key": "harvest",
  "name": "Bountiful Harvest",
  "what": "crops and game are plentiful, and the town is overflowing with food",
  "size": ["village"],
  "weight": 0.5,
  "end": "ends",
  "ended": "settled down",
  "stages": [
    {"name": "Signs", "tone": "good",
     "prices": [{"goods": ["food"], "buy": -20}],
     "arrive": "Everywhere you hear talk that the fields and nets are doing well."},
    {"name": "Thriving", "tone": "good", "into": "gets lively",
     "prices": [{"goods": ["food"], "buy": -40}],
     "arrive": "Food is piled high at the street stalls and sold cheap."}
  ]
}
```

Add a new trouble (`kinds\water_feud.json`).
Because `quest` is written, a quest to resolve it appears on the board.

```json
{
  "key": "water_feud",
  "name": "Water Feud",
  "what": "residents are fighting over how the water is divided",
  "examples": "a fight over a well / a dammed irrigation channel / an occupied water tower / a conflict over a water source",
  "size": ["village", "town"],
  "quest": "a quest to mediate between residents fighting over water and end the dispute",
  "askers": ["inn", "general_store"],
  "stages": [
    {"name": "Signs", "tone": "bad", "inn": 10,
     "arrive": "Arguing voices can be heard in the line to draw water."},
    {"name": "Worsening", "tone": "bad", "into": "worsens", "inn": 20,
     "prices": [{"goods": ["food"], "buy": 20}],
     "arrive": "Guards stand at the water point, glaring at outsiders."},
    {"name": "Severe", "tone": "bad", "into": "worsens", "inn": 40,
     "prices": [{"goods": ["food"], "buy": 40}, {"goods": "all", "sell": -10}],
     "arrive": "The whole town is on edge, with word that people were hurt in the fight over water."}
  ],
  "shop": "Water is hard to get, and food prices are up.",
  "settled": "It seems the water feud in {town} has somehow calmed down.",
  "rumor": "They say there is a dispute over water in {town}."
}
```

#### Overlap with other MODs

| MOD | What happens |
| --- | --- |
| `300_event_facility_arrival` | If both would speak to you as you enter a facility, the request comes first |
| `301_quest_from_conversation` | "Make a quest from this talk" does not appear in a conversation with a person who is asking you, or whose request you accepted (so that two quests about the same matter are not made) |
| `315_vacation_custom` | The raising and lowering of the inn fee is applied on top of the inn fee decided by 315 |
| `405_regional_economy` / `336_crime_overhaul` | The raising and lowering of prices overlap by multiplication |
| `317_reputation` / `321_area_chronicle` | A quest for an incident that the player resolved is written by the game as an achievement, so it is picked up by reputation and the guide text. This MOD does not rewrite the guide text |
| `318_area_difficulty_growth` | A quest for an incident is also a normal quest, so resolving it grows the land. This MOD does not touch the difficulty |
| `328_quest_from_world` | Even when 328 did not pass the town's description, the incident's description remains in the quest |
| `339_town_factions` | When the protagonist resolves an incident, how factions see them rises or falls depending on what the quest did. When deciding the trends among factions, it uses the incidents of each land, good events included, as material. This MOD does not know about factions, so it works on its own too |

#### Settings

The settings are changed on the bundled screen opened from `Settings…` on the loader's settings screen.
There are seven tabs: six are settings (Occurrence, Progress, Prices and text, Requests, List, and Incident types), and the Log tab is where you read the incident records.
Each item appears with its default and a description.
In the Requests tab you choose whether the owners of affected facilities ask for help, and whether the inn, the guild, and the town office ask too once it is severe (both are ON by default).
The List tab shows a sample of the list drawn in the chosen style.
The Incident types tab lists the incidents read from the table by name, English name, and the sequence of stages (for a good event, "no quest"), and an incident whose check you remove no longer occurs.
The Log tab lets you choose a record (one per world and protagonist pair), lines up the same rows as the list by days and numbers, and also shows towns resting until the next one occurs.
Use `Delete Record` (`記録を消す`) after closing the game (if you delete while it is running, it is written back at the next save).

A setting that was OFF per incident in version 1 appears with the check removed in the version 2 "Incident types" tab (it moves to the new setting when you save).

The record is `state\town_incidents\<世界×主人公>.json`, and it is not carried over when you recreate a protagonist in the same world.
If you replace the save file with an earlier one and load it, incidents and requests later than the date of that save are treated as never having happened.
The record file changes only when the game next saves, so if you return to the original save without doing anything, the records are still there.
If you have acted even once on the earlier save, restore the `state\` folder from your own copy together with the original save.

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| No incident occurs | The `roll:` line in `out\town_incidents.log`. If there is no line, the draw day has not been reached, or it was a miss. It does not occur if there is no candidate town (a town you have visited that has a guild) |
| It occurred but nothing changed | The `start:` line in the same log. If there is only `roll:` and no `start:`, it is waiting for the LLM's answer (the `mod_town_incidents_text` line). If no answer returns, it starts with the table's text |
| No quest appears on the board | The `quest:` line in the same log. If it is `no quest was generated`, the game's quest generation failed (it is made again the next time you open the board). No quest appears for a good event |
| Nobody comes to ask | The `plea:` lines in the same log. If there is no line, the stage is still Signs, the facility is not one that asks, someone has already spoken to you at this stage, or you have already accepted. `but …` is the reason it was blocked, and the person speaks to you the next time you enter |
| An incident you added does not occur | The `WARN kinds:` line in the same log, and under the "Incident types" tab of the settings screen. Incidents with a stated reason are skipped |
| The MOD button at the lower left does not appear | The `hud icons:` line in `out\modloader.log`. If it is `icon row was not found`, the game's icon row could not be found |

#### LLM usage

- Setting "Let the LLM write the texts": 1 request (roughly 2,000 tokens) per incident
- Setting "Check the incident fits the world": 1 more request (roughly 2,000 tokens, twice at most) each time an incident does not fit the world

### `339_town_factions`: How the protagonist is regarded changes per faction, and shows in that faction's NPCs' attitudes

For each faction written in the world setting (a nation, a cult, an organization, and so on), it keeps how the protagonist is regarded.
NPCs in a town of that faction treat you with an attitude that matches how you are regarded.
Even the same protagonist may be welcomed in the towns of one faction and treated warily in the towns of another.

#### Rules

- It is enabled per world (the "Per World" tab of the settings). In a world where it is not enabled, it does nothing
- If you leave "Give new worlds organizations" ON, 2 to 4 organizations that fit the world setting are created when the world is created, and written into the geography description and the town guide text. In that world, factions are enabled from the start. If you want to decide the organizations yourself, write them in the overview when creating the world (if `145_fix_world_overview` is installed, it stays as you wrote it)
- When a world with it enabled is loaded, factions are read from the world setting and the town guide text. Only the first time it takes a little while (two requests are made to the LLM in the background)
- In a world where the setting does not describe two or more factions (a world ruled by a single nation, or a world with no talk of factions), no factions are created
- Factions and relations that are not written in the setting are not created
- People who correspond to adventurers (whatever the setting calls them), names of occupations or social statuses, and a single person or a post are not made into factions
- Going along with someone in conversation with words alone does not raise how you are regarded
- How you are regarded is -100 to 100 per faction, and the tiers are Hostile (-61 or below), Tense (-21 or below), Neutral, Friendly (20 or above), and Ally (60 or above). They use the same words as the relations between factions, except that the top one is "Ally" rather than "Allied"
- The initial regard is decided just once after reading. For a newly started protagonist, it is decided only from their origin (background).
  For a protagonist partway through play, a base is decided from the number of achievements in that faction's towns, the days stayed, and the bounty, and it moves up or down by up to one tier depending on the content of the achievements and the background.
  For a faction that has you wanted, even with achievements it does not go above Tense, and at a lawfulness of -40 or below it is Hostile
- If you turn ON "Give this world organizations" in the per-world settings, organizations are also created in a world where the setting does not describe factions (they do not appear in the town guide text, and appear in quests only through the commissions described below).
  Even if you turn it ON after enabling factions, they are created the next time the world is loaded. If the LLM did not answer, it tries again the next time it is loaded
- NPCs in a faction's towns talk with an attitude according to their relationship with that faction (their stance) and the tier of how you are regarded. The stance is decided by the LLM in the background, once per town, from the person's profile (as many as the residents that have increased)
  - A member of the faction: treats you with an attitude according to the tier. If Neutral, nothing changes. Depending on the tier, they also know what you are called among that faction's people
  - A resident who is not a member but follows it: knows how the faction regards the protagonist, and cares about the faction's eyes
  - A resident who outwardly follows but inwardly resents: does not use the faction's glare as a reason to dislike the protagonist. Does not show their true feelings where others can see
  - A resident with no interest in the faction: nothing is added (they talk in their own personality)
  - A resident who openly lives in the town as a member of another faction (such as someone placed there by another faction): treats you as a member of that faction, by how that faction regards you
  - A resident who is secretly in touch with another faction: treats you by how that faction regards you, but does not show it
- Residents whose stance has not been decided yet, and people whose residence is unknown, are treated as "residents who follow"
- NPCs who are your companions know the protagonist as an individual, so their attitude does not change
- Each time you close a conversation, it judges how the protagonist's words and actions in that conversation looked to the other person's faction, and how you are regarded moves. Only conversations with a member of a faction are judged (for a resident on another faction's side, that faction). It rises at most once a day from the same faction, and the decrease takes effect every time
- If a faction likes you, factions opposed to it dislike you a little
- When the protagonist resolves a town incident of `338_town_incidents`, the LLM judges once in the background, from what the quest did, whether each faction's regard rises or falls. It rises with a faction whose trouble was solved, and falls with the faction behind the incident or one whose people you defeated, even if that faction rules the town. Only the town's faction and factions named in the incident or the quest are moved. This judgment alone never takes it to -81 or below. If the LLM does not answer, nothing moves and it is judged again the next time days pass
- An ordinary quest, from the board or elsewhere, is judged the same way when you complete it, if a faction's name appears in its title, content, client, or enemies. The regard rises if you helped that faction's people, and falls if you defeated its people or ruined its schemes. It does not move merely because you took the quest in that faction's town, or because the name appears as a place or a rumor. For a quest that names no faction, the LLM is not asked. Story quests, the underworld jobs of `336_crime_overhaul`, and commissions from factions (the section below) are not covered
- If you finish an underworld job of `336_crime_overhaul` with the evidence covered up, you are not wanted, but rumors may spread, and if they do, how that town's faction regards you falls. It falls by half of the lawfulness you avoided losing, 5 to 15 depending on the job. Rumors alone never take it to -81 or below
- While you are wanted in that faction's towns, how you are regarded does not rise above Tense through conversations, incidents, or quests. At a lawfulness of -40 or below, it does not rise above Hostile
- A faction whose regard of you once fell to -81 or below stays Hostile no matter how much it rises through conversations, incidents, or quests.
  However, if in a conversation with one of that faction's people you give a reason enough to change their hostility (solid proof, atonement, a well-reasoned persuasion, and so on) and convince them, this restriction is lifted. An apology or words alone do not lift it
- As days advance through stays and travel, the relations between factions also move from time to time. What happened is known to NPCs as rumors
- Relations between factions that were originally written in the world setting do not move easily
- In a peaceful world setting, relations between factions never worsen as far as Hostile

#### Commissions from factions

A faction that regards you as Friendly or better posts a quest on the guild board that asks for the protagonist by name.

```text
A quest from 〈faction〉 asking for 〈protagonist〉 by name has been posted on the board.
```

- It is posted in the towns under that faction's influence and in towns no faction governs. A faction that governs no town also posts in the towns of factions it is not at odds with
- Only one commission is posted in a town at a time. While another faction's is posted there, the next one waits until it is settled
- When you arrive in the town (or when days pass, if the next one comes while you are there), you are told once that they have something to ask. When you open the board at that town's guild, the quest is posted after a waiting indicator
- If another faction is Tense or Hostile with that faction, the quest targets that rival 70% of the time (you can change it in the settings)

  | Quest against a rival | What it is |
  |---|---|
  | Raid on a stronghold | Only when Hostile. Attack a stronghold and strike down whoever is in charge |
  | Hunt for the enemy | Track a band that killed people of the faction, and strike down its leader |
  | Sabotage | Sneak into a place with vital equipment or stores and leave it unusable |
  | Seizing cargo | Ambush cargo in transit and seize it |
  | Foiling a plot | Crush a plot against the faction before it is carried out |
  | Freeing a captive | Bring back someone who was captured |

- Otherwise, and when there is no such rival, it is trouble within or around the faction itself (hunting a traitor, clearing out a gang that raids its territory, recovering stolen goods, escorting an envoy, a quiet cleanup, removing a menace)
- The same faction never asks for the same type twice in a row
- When you complete it, how the faction that asked regards you rises (default 10), and how the target regards you falls by the same amount (never to -81 or below). Other factions at odds with it also think a little less of you, as usual. If you keep going, the target becomes Hostile and sends assassins after you in its towns
- Completing a quest against another faction can also be a trigger the next time the affairs between factions move
- It is withdrawn after the length of one stay at an inn plus a third of it (7 to 30 days; 120 days when a stay is 3 months, 14 days when it is 1 week), when that faction's regard of you drops below Friendly, or when you become wanted in that faction's towns. It is not withdrawn while you are on it. How you are regarded does not fall if you ignore it or if it is withdrawn
- The next one comes 30 days after the previous one was settled (you can change it in the settings; 0 turns commissions off). The first comes right away
- None come while you are wanted in that faction's towns
- The difficulty and reward follow the same rules as the game's ordinary quests
- The rival of `354_rival_adventurer` does not finish it before you

The quest is created as the game's own quest, so if you remove the MOD, a posted quest remains as an ordinary quest.

#### Faction assassins

If you walk through a town governed by a faction that is Hostile toward you, that faction's assassin blocks your way and challenges you.

- They appear when you move within that faction's town (arriving in town, entering a facility, leaving a facility). The probability is decided in the settings (default 10%). With a setting, they can also appear in a town of a Tense faction
- The assassin is newly created as a person with a post that suits the faction's kind and description (an inquisitor for a cult, for example). A waiting indicator is shown while it is created
- The assassin's strength is your level plus 1 for every 10 the lawfulness of that town drops (at a lawfulness of -40, the protagonist +4). It is never weaker than the strength decided by the land, and never exceeds the protagonist's level + 15. The part beyond the game's level cap (100) is made up for by raising ability scores, HP, and attack to the same strength
- If you have companions, the assassin's HP increases only during that battle (75% per companion. 2.5 times with 2). The weight of a single blow does not change
- If `319_battle_tactics` is installed, the assassin uses HP 125% and blow 20% in place of 319's "enemy HP" (default 250%) and "enemy blow strength" (default 12%) (they can be changed in the settings). 319's defaults are values matched to consecutive fights within a quest, and are too long and too light for a one-off duel. After the battle, the extended HP returns to normal
- The conversation's only choice becomes `Accept the challenge` (`受けて立つ`). You can talk, but the only way to end the conversation is to fight
- If you win, the assassin dies and is gone from the world. How that faction regards you drops (default 10), and the lawfulness in that town also drops (default 10. What the game lowered is not stacked on top)
- If you flee, the assassin survives. After that, like a new assassin, they appear with a probability after some days have passed. At that time no new one is created, and the same assassin who got away comes again. Fleeing does not change how you are regarded or the lawfulness
- If you lose, it is game over (as in the game)
- From when an assassin appears until the next one can appear, there is by default a gap of 60 to 120 days (the 90-day base shifted by up to 30 days either way, with a gap of at least 60 days). The days are decided anew each time an assassin appears
- They do not appear when a guard spots you at your destination, or during another conversation. Days that did not produce an appearance are not counted, and it is checked again at the next movement

Assassins are not written into the save or the world data. They are recorded in `state\modnpc\<world name>×<protagonist>.json`.
If you remove the MOD, an assassin you fled from is gone too, and comes back when you put the MOD back.
If you save in the middle of a conversation with an assassin and remove the MOD, you continue from the screen before the conversation.
Assassins who appeared up to version 11 remain in the save as the game's own people, and do not disappear even if you remove the MOD.

##### Adventurers as assassins

When an assassin appears, there is a 50% chance that an adventurer living in the world is sent instead of a newly created person (you can change it in the settings).

```text
〈Name〉, a former companion, steps into your path. They say 〈faction〉 hired them.
                ↓ A conversation with 〈Name〉
Accept the challenge / Talk them out of it / Pay more than their fee (9,436G)
```

- Those chosen are adventurers within 10 levels of the protagonist, and former companions (of any level). Besides members of that faction, adventurers who merely obey it or do not care about it also come as hired hands. If no one fits, a new assassin is created as usual
- Adventurers who secretly resent that faction, members of other factions, companions with you now, your family, and the rival of `354_rival_adventurer` do not come
- They appear with the same strength as the protagonist (or their own, if they were already stronger). HP and blow follow the same settings as the usual assassins
- `Talk them out of it` and `Pay more than their fee` appear only for a former companion. The chance of talking them out of it depends on that person's affinity and how you parted (5 to 80%), and you can try it only once
- Someone who left with a grievance under `336_crime_overhaul` is not moved by money
- They do not die when you win. They are not seen for 90 days, and then return to their former life. How that faction regards you drops by the same amount as when you defeat the usual assassin. The lawfulness does not change
- If you lose, it is game over. However, each former companion leaves once without finishing you off

With `336_crime_overhaul` installed, a companion who belongs to a Hostile faction confides that they are torn between the two.
If they still resent it after you talk it over, they may leave or take the assassin's side when that faction's assassin comes.

#### Viewing factions and affairs

When you press the MOD button (a gear) to the right of the icons at the lower left of the screen (Inventory, Settings, Character info, Crafting), the list of MOD features opens.
In a world with factions enabled, a `Factions & Affairs` (`勢力と情勢`) row appears, and when you choose it, a window opens.
The stance of each resident is not shown (you infer it from their attitude in conversation).

- On the left are cards per faction. They show the attitude toward the protagonist (Hostile, Tense, Neutral, Friendly, Ally) with a color and a five-step gauge, and also the name used within the faction, the description, the towns under its influence, and its relations with other factions
- When the attitude cannot rise because of a bounty, or because it once fell to -81 or below, the card says so
- The card of a faction with something to ask of you says in which towns' guild boards you can take it (for a faction that governs no town, towns no faction governs). Once the quest is posted, it shows the title, the town, and the days until it is withdrawn
- The upper right is recent rumors (the past year). Below each rumor, how the relations between factions changed because of it is attached
- The lower right is the history of the attitude toward the protagonist (the past year). It lists the times the attitude moved because of a conversation, a town incident, a quest, rumors of a crime, or the effect on a rival faction. For a time when the tier changed, the tiers before and after appear, like "Tense to Hostile", and for a time when it did not change, the current tier appears. For conversations, town incidents, and quests, the reason also appears
- The card area, the rumors, and the history can each be scrolled

When a new rumor appears and when the tier of an attitude changes, a red dot is attached to the upper right of the button and to the `Factions & Affairs` row (it disappears when you select the row).

#### Overlap with other MODs

| MOD | What happens |
|---|---|
| `338_town_incidents` | When the protagonist resolves a town incident, how factions regard you rises or falls depending on what the quest did. An incident can also be a trigger for the situation between factions. 338 does not know about factions, so 338 works on its own too |
| `336_crime_overhaul` | If an underworld job finished with the evidence covered up becomes a rumor, how that town's faction regards you falls. If you are wanted instead, it does not fall, and only the cap on how far it can rise applies. A companion who belongs to a Hostile faction confides that they are torn between the two |
| `337_conversation_affinity` | The two judgments are carried together in the same conversation summary. The number of LLM calls does not increase |
| `321_area_chronicle` | Factions are read from the original guide text in the save, not from the guide text 321 rewrote |
| `145_fix_world_overview` | If installed, factions can be read from the world overview exactly as you entered it. If not installed, they are read from the overview the game rewrote (factions written in detail may be missing) |

#### Settings

The settings are changed on the bundled screen opened from `Settings…` on the loader's settings screen.
There are tabs for settings common to all worlds and for per-world settings, and each item appears with its default and a description.

- "Use factions" and "Give this world organizations" are turned ON in the per-world tab (default OFF)
- "Give new worlds organizations" is a setting common to all worlds and has no effect in the per-world tab (default OFF)
- You can change the amount gained and lost through conversation, the amount moved when you resolve a town incident, the amount moved when you complete a quest, the interval between commissions, the share of them aimed at a rival, and the amount moved when you complete one, the share lost to rumors of a crime, the interval at which affairs move and its spread, and the number of days rumors can be heard
- You can change the probability that an assassin appears (Hostile and Tense), the share of assassins chosen from adventurers living in the world, the days until the next assassin (base, spread, and the days that must be left open), the assassin's strength (the level difference from the protagonist, the part from the lawfulness, the level cap, the HP added by the number of companions, and HP and blow when 319 is installed), and the regard and lawfulness that drop when you defeat an assassin
- The interval at which affairs move is the set number of days (default 30) randomly shifted by up to the spread in days (default 15) either way (15 to 45 days by default). The shift is decided anew each time affairs move

#### When you go back to an earlier save

If you replace the save file with an earlier one and load it, changes in regard, relations, and rumors later than the date of that save are treated as never having happened.
The record file changes only when the game next saves, so if you return to the original save without doing anything, the records are still there.
If you have acted even once on the earlier save, restore the `state\` folder from your own copy together with the original save.
If you load a save from before the faction records were made, the factions are read again.

#### Editing factions by hand

In a world where factions could not be read well from the setting, you can edit the faction record file by hand to add or replace factions.
The record file is `state\town_factions_ledger\<世界×主人公>.json` (UTF-8 JSON).
Edit it after closing the game (if you edit it while the game is running, the game overwrites it).

- Write the factions in `factions` (`id`, `name`, `kind`, `note`), the owners of towns in `towns` (`"town id": {"faction": "faction id"}`), the relations between factions in `relations` (`"f1|f2": {"stage": -2 to 2}`), and how the protagonist is regarded in `standing` (`{"score": -100 to 100}`)
- If you add a faction or change a town's owner, set `people` to `{}`. At the next load, the residents' stances are decided again
- Relations between factions and regard that you left unwritten are added as neutral when loading. Towns, relations, and residents' stances that point to an unknown faction are removed. What was fixed appears on the `repair:` line of the log
- A town's id is listed in the prompt at `output_data\<世界>\<主人公>\mod_town_factions_extract\` in the form `town_id 3: 街の名前`

#### Troubleshooting

| Symptom | Where to look |
|---|---|
| The attitude does not change | `out\town_factions.log`. The `build: … ready:` line shows the factions, towns, and regard that were read. If it is `no factions`, two or more factions could not be read from that world's setting |
| The reading of factions is odd | The prompt and the reply remain as they are in `output_data\<世界>\<主人公>\mod_town_factions_extract\`. Items whose source text could not be found in the setting appear on the `build: dropped` line |
| How the regard moved | The `judge:` (conversation), `incident:` (town incident), `quest:` (quest), `commission:` (commission), `rumor:` (rumors of a crime), and `trend:` (affairs) lines in the same log |
| You resolved a town incident but the regard did not move | The `incident:` lines in the same log. `no move` means no faction was judged to be involved. `no readable answer` means the LLM did not answer, and it is judged again the next time days pass. If an answer comes but cannot be read three times in a row, `given up` appears and the regard does not move. The prompt and the reply stay in `output_data\<世界>\<主人公>\mod_town_factions_incident\` |
| You completed a quest but the regard did not move | The `quest:` lines in the same log. `names no faction` means no faction's name appears in the quest. `no move` means no faction was judged to be involved. `no readable answer` is the same as for town incidents. The prompt and the reply stay in `output_data\<世界>\<主人公>\mod_town_factions_quest\` |
| No commission comes, or its content does not fit the type | The `commission:` lines in the same log. The `asks for` line shows the faction, the type, and the target. `made` appears when the quest was created and recorded, and `withdrawn` when it was withdrawn. The records are `commissions` in the same record file. The generation prompt and the reply stay in `output_data\unknown\unknown\random_quest_generator\` |
| A resident's attitude does not match their stance | The `people:` line in the same log shows the number of stances per town, and the `stance:` line shows the start of the sentence added in conversation and the stance. The stance and reason that were decided are in `people` in `state\town_factions_ledger\<世界×主人公>.json` |
| The assassin does not appear, or appeared but did not stop you | The `hunter:` line in the same log. It shows the draw result (`roll`), the assassin that was created, and the reason it did not stop you (`not launched (…)`). The assassin's record is `hunters` in the same record file |
| You want to redo it | If you delete `state\town_factions_ledger\<世界×主人公>.json`, it is rebuilt the next time you load |

#### LLM usage

- Setting "Use factions": 2 requests the first time in a world (roughly 9,000 tokens in total), 1 per town (roughly 6,000), and 1 each time the factions' relations move (roughly 4,500)
- Setting "Give new worlds organizations": factions are turned on in the generated world, so it adds as much as "Use factions"
- Setting "Give this world organizations": 1 request (roughly 15,000 tokens) when the organizations are designed
- Setting "Change from solving an incident": 1 request (roughly 3,000 tokens) each time you solve an incident, up to 3 if the answer cannot be read
- Setting "Change from completing a quest": 1 request (roughly 2,000 tokens) each time you complete a quest that mentions a faction, up to 3 if the answer cannot be read
- Setting "Days between commissions": The game generates 1 quest when you open the board and a commission is posted
- Setting "Days between shifts in relations": the shorter the interval, the more requests (roughly 4,500 tokens each)
- Setting "Chance of a hunter in a hostile faction's town (%)": several requests (roughly 8,000 tokens in total) each time a hunter appears

### `340_shop_lineup`: Trade at inns and blacksmiths, and give each shop type its own lineup

In the game without MODs, inns and blacksmiths have no `Trade` (`売買する`).
At an inn you can only stay or talk, and at a blacksmith you can only upgrade equipment.
Also, the game always puts one weapon and one armor into every shop's lineup, so swords and armor are lined up even at a clinic or a perfume shop.

This MOD adds the same `Trade` as a shop to inns and blacksmiths, and gives each shop type its own tendency in the goods lined up.

```text
Inn         Trade / Stay overnight (3 months) / Leave / Talk
Blacksmith  Trade / Equipment Upgrade / Leave / Talk
```

The order at the inn is as shown when `135_fix_inn_button_order` is installed. If it is not installed, it is `Trade / Leave / Stay overnight / Talk`.

As with a shop's keeper, `Trade` comes first even while you are talking to the keeper of an inn or a blacksmith.
They talk knowing that they also buy and sell (the inn sells food, drinks, liquor, and a few healing potions, and the blacksmith sells weapons and armor, and both also buy the customer's goods).

After you press it, you get the same trade screen as the game's shops.
The lineup is made by the game, and prices, the confirmation screen, and haggling work as in the game.
The first time you open it, as at a shop, you wait a little for the lineup to be generated.

#### Goods lined up

When making the lineup, the instruction "always one weapon and one armor" is replaced with a tendency for each shop type.

| Shop | Goods mainly lined up |
| --- | --- |
| General store / item shop | A wide range of healing items, tools, weapons, armor, and materials |
| Blacksmith | Weapons and armor |
| Inn | Food, drinks, and liquor. A few healing potions too |
| Clinic / apothecary | Healing potions, potions, medicines, and herbs |
| Specialty shop (jeweler, perfume shop, and so on) | Goods that suit the shop's name and description. Weapons and armor only when they suit the sign |

The tendency only requests "mainly", and does not stop other goods from mixing in (healing potions may be lined up at a blacksmith).
Weapons and armor take up many cells on the shelf, so a blacksmith opened for the first time freely adds only one or two more of them.
If it bothers you that one weapon and one armor slip into an inn or a clinic, turn OFF the setting "Let off-type weapons and armor mix in".
When it is OFF, weapons and armor are not made at inns and clinics, and are not put on the shelf even if they come back.
When weapons and armor are removed at a shop opened for the first time, 2 to 6 goods of that shop's tendency are added so the shelf does not look bare (the number added varies each time. It waits for the LLM once).
Some specialty shops have weapons or armor as their sign, so this setting does not stop them.
The specialty product of `405_regional_economy` is lined up at every shop. The item is the land's specialty as it is, and is not necessarily the shop's tendency.

The tendency is applied only when the lineup is made.
A shop that already has a lineup continues to sell from its current shelf.
If `312_shop_restock` is installed, at restocking the shelf is replaced with one that follows the tendency.

#### Settings

| Setting | Meaning |
| --- | --- |
| Let off-type weapons and armor mix in | Default ON. If OFF, weapons and armor are not made at inns and clinics (the same for the restocking of `312_shop_restock`). When removed at a shop opened for the first time, 2 to 6 goods of the tendency are added. Goods already on the shelf stay as they are until the next restock |

#### Selling

The selling side is the same as the game's shops, and you can sell anything to the keeper of an inn or a blacksmith too.

#### When used with other MODs

| MOD | When used with this MOD |
| --- | --- |
| `312_shop_restock` | The lineups of inns and blacksmiths are also replaced as days pass. The replacement is also made with the tendency of each shop type |
| `336_crime_overhaul` | You can steal from the shelves of inns and blacksmiths too. Stolen goods cannot be sold at that shop |
| The shopkeeper's cowering of `338_town_incidents` / `336_crime_overhaul` | Applies to the prices at inns and blacksmiths, as at shops |
| `331_facility_investment` | It does not add to your own facilities and does not give them a tendency (331 opens your own facilities) |

#### When removed

`Trade` at inns and blacksmiths disappears the next time you enter again.
The goods the keeper holds, and the lineup template the game wrote into the facility, remain in the save.
Both have the same form as the game's shops, so removing them does not affect play.
From the next time a lineup is made, it returns to the game's instruction (one weapon and one armor).

#### Troubleshooting

| Symptom | Where to look |
| --- | --- |
| `Trade` does not appear at an inn or a blacksmith | The `entry: copied` and `sweep:` lines in `out\shop_lineup.log`. If there is no `entry:`, there is not yet a single shop in that world (it copies from a shop, so it appears once you load a town that has a shop). Right after loading, it appears when you choose anything once |
| `Trade` does not appear at only a certain inn or blacksmith | The `withheld at` line in the same log. A facility added with the save editor is not in `world_data.json` and the game's trade cannot open it, so it is not shown (pressing it would cause an error). If you turned ON the setting of `146_fix_save_only_entities` (default OFF), that MOD makes it openable, so it appears. It also appears if you copy the facility and keeper into `world_data.json` with the editor |
| Only goods different from the shop's tendency are lined up | The `done at` line in the same log (counts per type are listed). If `rewrites=0`, the game's instruction text has changed and the replacement is not applied. `dropped=` is the number of weapons and armor not put on the shelf because of the setting. A shop that has had a lineup before keeps its original shelf until it is remade |
| The keeper of an inn or a blacksmith answers "this is not a shop" | The `talk: added selling_response` line in the same log. If it is missing, the person you are talking to is not that facility's keeper, or the facility is not showing `Trade` |
| The trade screen does not open | The exception in `out\modloader.log`. If the keeper cannot be obtained, the game cannot start trading |

#### LLM usage

- With the MOD enabled: 1 request (roughly 5,000 tokens) per inn or smithy, the first time you trade there
- Setting "Let off-type weapons and armor mix in": 1 request (roughly 3,000 tokens) per inn or clinic opened for the first time, when this is off

### `341_shopkeeper_attitude`: Shopkeepers price by personality and how they feel about you

In the game without MODs, a shop buys and sells at the same prices no matter who comes in.
With this MOD installed, the LLM decides how the shopkeeper responds from the shopkeeper's personality, their relationship with the protagonist, and the record so far, and prices move.

```text
<shopkeeper's name> rewrote the numbers in the ledger, saying "You've been good to us." (Buy price -10%, sell price +10%)
```

#### Rules

| Situation | Response | Prices |
| --- | --- | --- |
| Normal times | Gives a discount | The buy price drops and the sell price rises |
| Normal times | As usual | As usual (nothing appears) |
| Normal times | Overcharges | The buy price rises and the sell price drops |
| While wanted | Cowers | The buy price drops and the sell price rises |
| While wanted | Unfazed | As usual |
| While wanted | Takes advantage | The buy price rises and the sell price drops |

- The material for the judgment is the shopkeeper's personality, profile, speech style, their relationship and emotion toward the protagonist, affinity, the number of conversations, and the life log. While wanted, the lawfulness too
- If there is no basis in personality or relationship, it is "as usual" in normal times and "cowers" while wanted
- The while-wanted situation applies only when `336_crime_overhaul` is installed. The rate follows 336's "Shops cut prices for wanted players" setting (weight of the bounty × 0.5%, up to 30%), and 336 itself no longer moves prices
- The judgment is requested in the background when you arrive at a shop. If it is not finished when you press `Trade` (`売買する`), it waits with the waiting indicator showing
- The same shopkeeper's response does not change for 30 days. If the affinity tier (where the emotion text changes) or the lawfulness changes, it is decided again
- When it is decided for the first time, one sentence of the shopkeeper's reaction appears. From the second time on, the decided sentence and the movement of prices appear
- When the LLM did not answer, it is "as usual" in normal times, and while wanted it is "unfazed" at affinity 20 or higher and "cowers" below that
- Facilities whose owner is a MOD's person (the caretaker of `330_` and the keeper of `331_`) are not judged, and respond in a fixed way
- Prices move only on the spot and are not written to the save

| Setting | Default | Meaning |
| --- | --- | --- |
| Prices move outside wanted areas too | ON | If OFF, it works only in lands where you are wanted |
| Discount / overcharge rate (%) | 10 | The rate while wanted is 336's setting |
| Move sell prices too | ON | If OFF, only the buy price |
| Announce at the trade | ON | "As usual" in normal times is not shown |
| Days before the reaction is judged again | 30 | If the affinity tier or the lawfulness changes, it is decided again even before the days are up |
| Affinity that stays unmoved when not judged | 20 | 20 is `Doesn't dislike` (`嫌いではない`) (the same as the affinity at which they do not cower in `336_crime_overhaul`) |

#### Overlap with other MODs

| MOD | What happens |
| --- | --- |
| `336_crime_overhaul` | The prices at a shop while you are wanted are moved by this MOD according to the shopkeeper's response (336's cowering line and price drop no longer appear) |
| `337_conversation_affinity` | When the affinity tier changes through conversation, the response is decided again the next time you enter the shop |
| `340_shop_lineup` | Works the same way for `Trade` at inns and blacksmiths |
| `405_regional_economy` | The raising and lowering of prices overlap by multiplication |

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| Prices do not move | `shop [usual] … usual` or `fallback` in `out\shopkeeper_attitude.log`. Either the judgment is "as usual", or the LLM did not answer |
| You are made to wait when you press Trade | You pressed it right after arriving at the shop. The `[waited]` line. It is waiting for the background judgment to finish |
| No judgment appears | The `no usable answer` line. The LLM's answer could not be read |

#### LLM usage

- With the MOD enabled: 1 request (roughly 1,500 tokens) per shopkeeper, about once every 30 days, when you enter the shop
- Setting "Prices move outside wanted areas too": 1 request (roughly 1,500 tokens) per shopkeeper, about once every 30 days, also where you are not wanted

### `342_attack_animations`: Attack animations match the weapon and element

In the game without MODs, the battle referee LLM chooses the attack animation from 8 kinds (slash, fire, ice, lightning, earth, and the area versions of fire, ice, and lightning).
Whether you shoot a gun, fire a bow, or punch with a fist, almost every attack shows the same slash image.
With this MOD installed, the animations the referee can choose from increase, and an image and sound effect that suit the weapon or technique appear.

| Added animation | Attacks it suits | Image |
|---|---|---|
| Heavy blow, cross slash, thrust | Greatswords and axes, dual wielding and combos, spears and rapiers | Newly added |
| Blade of light | Beam sabers, magic swords | Newly added |
| Whip | Whips, chains, tentacles | Newly added |
| Strike | Fists, kicks, clubs, hammers | Built into the game |
| Claw, bite | Beast attacks | Newly added |
| Arrow, throw | Bows and crossbows, throwing knives, shuriken, stones | Newly added |
| Gunshot, rapid fire, scatter shot, sniping | Pistols and rifles, machine guns, shotguns, sniper rifles | Newly added |
| Beam | Lasers, beam guns, railguns | Newly added |
| Shockwave | Shockwaves, roars, sound waves, qigong | Newly added |
| Poison (single and all) | Poison, acid, poison mist | Newly added |
| Explosion | Bombs, grenades, rockets | Built into the game |
| Water | Water magic (single) | Built into the game |
| Wind, light, dark, mana | Each kind of magic (single and all) | Built into the game |
| Water and earth (all) | Water and earth magic that engulfs everyone | Built into the game |

- Which animation is shown is still chosen by the referee. It is chosen from the descriptions of the weapon you have equipped and the technique, so even the same weapon may give a different animation depending on the technique
- "Built into the game" means images that were in the game but were not used
- For the newly added ones, you can choose in the settings between "Subdued" (default; a size and brightness close to the game's slash) and "Bright" (a size larger and a stronger glow)
- The GUI's `Settings…` screen shows a sample with the 17 newly added kinds lined up in Subdued and Bright. They repeat at the same speed as in battle, and you can choose the background from black, dark gray, and light gray
- Sound effects change as follows: guns, beams, and mana use the lightning sound, explosions use the big fire sound, poison uses the sound of flames flying, and heavy blows, bites, shockwaves, and earth use the strike sound
- Animations appear, as before, only when the protagonist and companions attack an enemy

#### Troubleshooting

| Symptom | What to do |
|---|---|
| The new animations never appear | Check whether `out\attack_animations.log` has a `widened vfx for` line. If not, the choices are not reaching the referee |
| It is chosen but the slash or fire image still appears | Check whether the line for that animation in the same log shows `no art` or `NOTE … no … effect call` |

### `343_stable_diffusion`: Override Stable Diffusion resolution, sampler, model and prompts

The game draws a portrait as a rough draft at 256x512 and then redraws it at 512x1024, draws backgrounds at 1024x512,
and draws enemies and monsters at 512x512 (enemies only in one stage).
The sampler is also fixed per stage, and neither can be changed from the settings screen.

This MOD rewrites those values at a single exit that every backend passes through.
The aspect ratio is kept, so images are not distorted.

You specify them separately by kind and by stage.

| How it is divided | What you can specify | Where it is known |
|---|---|---|
| Portrait / enemy and monster / background | The resolution for each | The entry function (enemies go through `generate_enemy_image`) |
| First stage / second stage / LCM stage | The sampler for each stage | The function in the layer above (first stage for `generate_image_anime`, LCM stage for `generate_image_real_lcm`) |

Portraits and enemies go through the same generation function, so a stage's sampler setting applies to both.
Only the resolution is known at the entry, so it can be specified separately.

| Setting | Default (as in the game) | Meaning |
|---|---|---|
| Portrait short-side target / long-side limit | 512 / 1024 | Enlarges while keeping the aspect ratio. If it hits the long-side limit before the short-side target, it stops there |
| Enemy and monster short-side target / long-side limit | 512 / 512 | Enemies are drawn as a square 512x512 in one stage (separate from portraits). Can be specified separately from portraits |
| Background short-side target / long-side limit | 512 / 1024 | The game draws backgrounds at 1024x512 |
| First stage method / steps / cfg / scheduler | euler_a / 20 / 8.0 / default | Portraits and enemies (the finishing pass at the `highres` quality, the rough draft at `highres_upscale`) |
| Second stage method / steps / cfg / scheduler | dpmpp2m / 15 / 7.0 / karras | The redraw of portraits and enemies. Only this stage has the karras scheduler |
| LCM stage method / steps / cfg / scheduler | lcm / 5 / 1.0 / default | The stage that backgrounds and enemies/monsters go through. The settings favor speed, so if you change the method, raise steps and cfg too |
| Folders for checkpoint / TAESD / VAE / LoRA | Empty (as in the game) | Point to them when moving to an SDXL model. Keep the families matched |
| Strip LoRA tags from the prompt | Off | Removes only the tags the game inserted. Tags swapped in by rules, or tags you added, remain. Turn ON when moving to SDXL |
| Build the pipeline without the VAE | Off | A workaround for when the colors do not match after replacing TAESD |
| Fit the settings to the model family | `auto` | Tells SD1.5 / SDXL apart from the contents of the checkpoint, and fixes only combinations that would break (VERIFICATION.md §3.65) |
| Resize on the diffusers family too | Off | The way of converted models such as `diffusers_openvino`. If ON, rebuilding the model may use up RAM. If you use it, limit sizes to one (do not specify different sizes per kind) |
| Build the pipeline without TAESD | Off | Decodes with the VAE. Slower, but the image comes out |

All defaults are measured game values, and items left at their defaults write nothing to the game.
This is so that, when the game changes a value in an update, it is not overwritten with this MOD's old default.

Even if you raise the short-side target, if it hits the long-side limit first, it stops there.
For example, even if you set the portrait's short side to 832, nothing changes if the long-side limit stays at 1024.
To actually enlarge, raise the limit proportionally too (832 / 1664).
Sizes are rounded to multiples of 64 and stop at 2048 per side.

Only images made from now on are affected, and existing images can be remade by regenerating.
The rewritten values are written one per line to `out\stable_diffusion.log`.

Sizes, samplers, the safety valve, and rules are reread at every generation, so if you save on the tool screen, they apply from the next image.
You do not need to inject again (the same as the original MOD's hot reload).
Only the model folders take effect when you inject after restarting the game.
They can be written only at the moment the pipeline is built, and the game builds it only once per process.
Even if you return to the title and choose a world again, it is not rebuilt
(measured: when `txt2img_pipe` already exists on entering `set_ai_models`, `load_sd_pipeline` is not called. All 7 times).
When the override has not arrived, a warning is written to the log just once.

```text
sdcpp_cuda.stable_diffusion:StableDiffusion.generate_image [portrait/stage1] width: 256->448 height: 512->832
```

#### Next images (the band at the top of the tool screen)

Above the tabs of the tool screen, "Next images" is shown per kind.
Whichever tab you change a value on, this band changes before you save.

| Field | Contents |
| --- | --- |
| txt2img | The model drawn in normal generation and in `Regenerate Image (txt2img)` (`画像の再生成(txt2img)`), and where it was decided (game default, override, preset) |
| Size | The size passed to the exit with txt2img. For a quality where portraits are drawn in two stages, the second stage's size |
| Sampler | The sampler of the stage txt2img goes through. When drawing SDXL on the LCM stage as in the game, the value fixed by the safety valve |
| img2img | The model drawn with `Regenerate Image (img2img)`. If the setting it uses is OFF, "Off" |
| txt2img→img2img | The first and second models. If the setting it uses is OFF, "Off". Kinds where "Use for normal generation too" is ON get "(normal generation too)" added |

"Game default" is the model chosen in the game.
Its name is shown only once, below the table.
On the diffusers family, img2img and txt2img→img2img show "Unavailable".

Below the table, the following are also shown.
- The last images drawn (log): the last one per kind remaining in `out\stable_diffusion.log` (time, method, preset, size)
- Settings that are not in effect now, and the reason
Examples of settings not in effect:

- The values on the Resolution and Sampler tabs when every kind is drawn with a preset
- The sampler of a stage that the game's quality does not pass through (the first and second stages when portraits are also drawn on the LCM stage at that quality)
- Assignments left over while "Presets per image kind" is OFF
- Advanced settings, sizes, and sampler methods on the diffusers family
- Model overrides, which do not take effect until you restart the game

Which stage is passed through is decided by the method and quality in the game's `config.json`.
The qualities that have been measured are `highres_upscale` (portraits in two stages), `highres_faster` (the LCM stage once), and `highres` (portraits and enemies in the first stage once), and for other qualities the stage from the last run remaining in the log is used to fill in.
If there is no last run either, "Stage unknown" is shown.

#### Why the MOD holds the model specification

The game also has a model selection, but you can choose only from inside the game folder.
What goes into `config.json` is a name like `model_name: "sotemix_v30"`, and
what is passed to the pipeline is `runtime/models/sd15/checkpoints/<名前>.safetensors` (measured).

| What you want to do | Is the in-game selection enough? |
| --- | --- |
| Switch between the bundled SD1.5 models | Enough |
| Use an SDXL model placed outside (several GB) | Not enough. A copy into the game folder is needed |
| Use TAESDXL | Not enough. The only way is to overwrite the bundled TAESD |
| Put LoRAs for SDXL in a separate folder | Not enough |

Not touching the game's files is the purpose of this MOD, so
specifying the folders for the checkpoint, TAESD, VAE, and LoRA is the central feature of this MOD.
The default is empty (as in the game), and it takes effect only when you point to something.

Whether the in-game selection reaches the pipeline has not been measured
(even in a case where it was said to be chosen, `config.json` stayed at the original name, and what was built was the original model).
Even if it does reach it, the three in the table above do not change.

#### Model folders (`state\stable_diffusion\models\`)

To avoid touching the game's folder, the location for models placed outside is fixed.

```text
state\stable_diffusion\models\sd15\checkpoints\  taesd\  vae\  lora\
state\stable_diffusion\models\sdxl\checkpoints\  taesd\  vae\  lora\
```

The folders are divided by family first.
The breakage (the whole process crashes) happens from a mismatch of families, so
the contents of one folder are made to always be a matching set.
The names inside are the same as the game's `runtime\models\sd15\...`, to reduce what needs explaining.
They are gathered under the same `state\stable_diffusion\` as the lists of presets, rules, and tags.
They are not divided by the MOD's folder name (because they could no longer be found if the number changes when the MOD is promoted to official).

Up to v1.18.0 they were placed in `state\models\`.
When you open the game or the tool screen, they are moved to the new folder, and settings and presets that still point to the old folder are also read as the new folder.
A file whose same-named file already exists in the new folder is left without being moved.

If the checkpoint folder contains a file that cannot be read as that family (such as Stable Cascade), it is shown in the folder field of the tool screen.
The SDXL preset does not choose it.

From `Models` (`状態 / モデル`) on the tool screen, you can open the folder, count the contents, and
download the TAESD decoder.
The download sources are `madebyollin/taesdxl` on HuggingFace (for SDXL) and `madebyollin/taesd` (for SD1.5.
The same as the one bundled with the game), both MIT and about 9.8MB.
In environments where it cannot be fetched, the URL, folder, and name are shown on screen (you can put it in by hand).
A file being written is written to `.part` and then swapped in, so even if it fails, the folder is not left dirty.
The download runs on a separate thread, and the screen stays responsive meanwhile (only the download button cannot be pressed).

#### Moving to an SDXL model

A combination that worked in the real game (2026-09-18). The top four are required (the size is up to you).

| Setting | Value | Why it is needed |
| --- | --- | --- |
| Checkpoint override | An SDXL `.safetensors` | You can also choose it in the in-game model selection, but pointing to it here is more reliable |
| TAESD decoder override | A TAESDXL `.safetensors` | Cannot be decoded if the family differs. An absolute path outside the game folder is fine |
| Strip LoRA tags from the prompt | On | If the SD1.5 LCM LoRA that the game inserts is applied, the whole process crashes |
| LCM stage method / steps / cfg | `euler_a` / 24 / 5.0 | With the game's `lcm` / 5 / 1.0 as they are, the image collapses into magenta |
| Portrait short side / long side | 1024 / 2048 (as you like) | SDXL was trained at around 1 megapixel, so larger suits it. Not required (it comes out correctly even at 0.52 megapixels) |

The VAE can stay SD1.5 (decoding goes through TAESD).
None of the game's bundled files are rewritten.

> Applying an SDXL LoRA to an SD1.5 model also crashes the whole game. Keep the families matched.

#### Custom presets

On `Models` of the tool screen there is `Custom presets` (`カスタムプリセット`).
You can save the current settings as a preset with a name, and load it later.
Use it to switch a set of checkpoint, TAESD, resolution, and sampler together, such as SD1.5 and SDXL.

| Operation | What it does |
| --- | --- |
| Save as preset | Saves the current settings under the "Preset name". If the preset name is empty, it overwrites the selected preset (it asks for confirmation before overwriting) |
| Load | Loads the selected preset's values into the fields. Just loading does not apply them. Check the contents and press "Save" |
| Delete | Deletes the selected preset (it asks for confirmation) |

What is saved is only the settings (the folders for checkpoint, TAESD, VAE, and LoRA, the resolution, the sampler, removal of LoRA tags, the safety valve, and so on).
Prompt rules are not included. Rules switch per model in the "Per model" rows.
If you load a preset whose files such as the checkpoint cannot be found, a message about that appears.
A change to the folders for checkpoint, TAESD, VAE, and LoRA takes effect when you restart the game after saving (the same as "Model folders" above).
The save location is `state\stable_diffusion\presets.json`.

##### Presets per image kind (for advanced users)

Portraits, enemies, and backgrounds can each be drawn with a different custom preset.
Use it to draw them separately, such as an SDXL model for people and SD1.5 models for backgrounds and enemies.
Open "Presets per image kind (advanced)" in `Models`, turn ON "Use presets per image kind", and then choose a preset for each kind.
A kind set to "(No preset)" is drawn without a preset (the model override and the values on the other tabs).

A kind that has been assigned is drawn with that preset's checkpoint, TAESD, resolution, sampler, and removal of LoRA tags.
The "Per model" rules are also selected by the model that draws that kind.

It loads one more model besides the game's model. That uses more VRAM.
If VRAM is insufficient, image generation becomes very slow or the game crashes. Take particular care when a local LLM is running on the same GPU.
The assignment takes effect from the next image after you save (no game restart needed). The first image of each kind is a few seconds slower because the model is loaded.
A model that is no longer assigned is unloaded the next time another model is loaded.
If the assigned preset cannot be found, it draws without a preset.
If you turn "Use" OFF, every kind is drawn without a preset while the assignments are kept.

#### Fixing prompts to suit the model

The game's image prompts are written for SD1.5 anime models.
SDXL models differ in which words work, depending on how the descriptions they were trained on are written.
Even among SDXL, Illustrious and NoobAI are trained on Danbooru tags, Pony on tags such as `score_9`, and plain SDXL on ordinary English sentences.

On the "Per model" tab of the tool screen, you can keep rules tied to a model.
If you write `sdxl` / `sd15` in the "Model" field, it is a family, and other words select by part of the checkpoint's file name (such as `novaAnimeXL`).
`/` means any one of them, and `!` excludes (`sdxl/!pony`).
Illustrious and Pony are both `sdxl`, so if you want to separate them, write by file name.
Rows on other tabs apply to every model.

The template buttons above the tab insert a bundle of rows with the current checkpoint's file name as the "Model".
Inserting the same template again replaces the previous rows.

| Template | Portrait | Background | Enemy |
| --- | --- | --- | --- |
| Illustrious / NoobAI family | Changes the quality tags to the Illustrious form, adds `1boy` / `1girl` and `simple background`, and removes `wallpaper` and `empty background`. The negative gets words for breakdown and `monochrome, greyscale` | Puts `no humans, scenery` at the head. `indoor` becomes `indoors` | Changes the quality tags and removes `creature`. Removes `anime` from the negative |
| Animagine XL 4.0 | Puts the quality tags `masterpiece, high score, great score, absurdres` at the end and `1boy` / `1girl` at the head. The negative gets `low score, bad score, average score`. Otherwise the same as above | Quality tags at the end | Quality tags at the end. Adds `simple background`, and removes `detailed background` from the negative for large enemies (leaving it makes the image break down) |
| Pony family | The quality tags are `score_9, score_8_up, score_7_up, source_anime`, and the negative gets `score_6, score_5, score_4`. Makes the game's negative `(nsfw, worst quality, low quality:1.4)` unweighted (the image breaks down on some models). Otherwise the same as above | The same | The same |
| Plain SDXL | Removes `wallpaper` and `empty background` and adds `plain black background` | As is | As is |

##### Word replacement and matching against Danbooru tags

The elements of the game's images are written in English by the LLM, so many phrasings are not Danbooru tags.
A phrase in which a tag's word is mixed in is drawn with the tag's meaning (`battle-worn plate mail` drew a plate at the feet).
This is handled with the two tables below the "Per model" tab. Both apply only to the game's own text and do not look at words that the rules add (such as quality tags).

| Table | What it does |
| --- | --- |
| Word replacement | Replaces a phrase inside an element (`plate mail` → `plate armor`). If the replacement is empty, the phrase is removed |
| Matching against Danbooru tags | `alias` corrects a tag's alias to the proper tag (`outdoor` → `outdoors`, `watercolor` → `watercolor (medium)`). Elements that are not tags are not touched |

A feature to remove phrasings that are not tags will not be made.
Nearly 90% of the game's elements are phrasings that are not tags, and those also affect the image. When a removing type was tried, both people and places turned into something else, and a bandit enemy became an adults-only image (VERIFICATION.md §3.65).
What gets fixed is only the phrasings that are being misread (word replacement).

Matching and the messages below need the Danbooru tag list. Use "Get the Danbooru tag list" on the tab to put it in `state\stable_diffusion\danbooru.csv` (a1111-sd-webui-tagcomplete, MIT, 3.4MB).
Only general and meta tags are counted, not artist and character names.

What the Illustrious / Pony templates insert is only word replacement (`plate mail` → `plate armor`, `chain mail` → `chainmail`).
Matching (`alias`) is not put into the templates, because no difference in image quality was seen in the range tried (if you use it, add a row to the table).
When there is a row of word replacement or matching, if a tag's word is mixed into a phrasing that is not a tag, `danbooru: タグに無い言い方 '…'（中のタグの語: …）` (danbooru: a phrasing not in the tags '…' (tag words inside: …)) is written to `out\stable_diffusion.log` once each.
Use it as a clue when adding replacements.

If you write a rule that adds a LoRA for SD1.5, set that row's "Model" to `sd15`.
If a LoRA of a different family is applied, the whole game crashes (the safety valve removes only the tags the game inserted).

The prompts before and after the rewrite are written in full to `out\stable_diffusion.log`, only the first one per kind and stage (the `前:` (before) / `後:` (after) lines).
If you save the rules again, it appears once more.

#### Suppressing decorations on portraits

The model for background cutout was moved to the settings of `131_sharp_portrait`. The isnet-anime you had set is taken over by `131_`.
Instead of not cutting into the person, isnet-anime leaves the decorations attached to the person (halos, swirls, crystals, and so on) as part of the person.
If you do not want the decorations, suppress them at the drawing stage.

An example of rules that suppress decorations on SD1.5 (SoteMix and others) portraits (in all of them the "Model" is `sd15` and the kind is portrait):

| Field | Contents |
|---|---|
| Remove | `wallpaper`, `empty background` |
| Add (prompt) | `(simple background:1.2)` |
| Add (negative) | `halo, wings, aura, magic, light rays, particles, sparkles, picture frame, ornate background, scenery` |

The background becomes a plain black to gray, and halos, wings, picture frames, and so on become less likely to be drawn.
For a person whose appearance includes crystals or magic flames, those remain as part of the person.

#### Advanced settings (redraw from the current image, draw in sequence with two models, redraw only the face, expression variants)

On the "Advanced" tab of the tool screen, you can change the way of drawing itself.
All default to OFF (as in the game). Only expression variants have no ON / OFF, and are drawn when there is a MOD that shows expressions.
The models used are chosen from the custom presets saved on the "Models" tab.
They work only when the image generation method is the sdcpp family (cuda / vulkan / cpu), and on the diffusers family drawing is as usual.
The settings are reread at every drawing, so they apply from the next image after you save.

##### The shape of the tab

The tab has three frames, "Use img2img", "Use txt2img→img2img", and "Redraw only the face of portraits", and a frame for "Portrait expression variants".
For the three frames, the check on the heading decides whether to use that way of drawing.
While OFF, the inside of the frame is collapsed and drawing is as in the game.
When you turn it ON, fields per kind (portrait, enemy, monster, background) appear.

"(Game default model)" in the preset field draws with the model chosen in the game.
Even when you use a model override or presets per image kind, it uses the model chosen in the game. Sizes and samplers are the values on the other tabs.
When you are using a model override, one more model, the one chosen in the game, is loaded, so that much VRAM is used.
If you choose a saved custom preset, it draws with that preset's checkpoint, size, and sampler.
If the chosen preset has been deleted, it draws with the game default model and shows a message below the tab.

##### `Regenerate Image` on the game's settings screen

On the game's settings screen (the gear), `Regenerate Image` (`画像の再生成`) is split into buttons per drawing method.
Which image gets redrawn (the conversation partner, the background, the enemy in battle) is decided by the game.

| Button | Method | Shown when |
| --- | --- | --- |
| Regenerate Image (txt2img) | Redraw as in the game | Always |
| Regenerate Image (img2img) | Redraw using the current image as the rough draft | "Use img2img" is ON |
| Regenerate Image (txt2img→img2img) | Draw in sequence with two models | "Use txt2img→img2img" is ON |

When both are OFF, and when the image generation method is the diffusers family, the buttons are not split and stay as in the game.

The same list of methods also appears on the protagonist portrait redraw (the button of `335_player_portrait_regenerate`) (it uses the preset and strength in the portrait field).

##### Redraw from the current image (img2img)

With "Regenerate Image (img2img)", it redraws using the current image as the rough draft.
Only the regenerate button uses it, and normal generation that draws new NPCs, places, and enemies does not use it (because there is no current image).
Clothing patterns and colors, pose, and held items tend to remain, and even with a different model it looks like the same person.
When there is no current image, it draws as usual.

| Field | Meaning |
| --- | --- |
| Preset | The model and settings used for the redraw |
| Strength | How far the rough draft is redrawn (0.05 to 1.0). The smaller, the more of the current image remains, and the larger, the more the model's own style shows. The default is 0.5 |

At strength 0.5, the layout and color scheme of a portrait remain almost as they are.
For a background, the shape of buildings may change even at 0.5. If you want to keep it, lower the strength.
What is used as the rough draft is the image with the background removed, so decorations that remained in the original image (such as a picture frame) may remain drawn as something else.

##### Draw in sequence with two models (txt2img→img2img, for advanced users)

The image drawn with the first preset is used as the rough draft and redrawn with the second preset.
Use it when one model decides the composition and color scheme and the other finishes it.
When you turn it ON, a confirmation about VRAM and time appears.

| Field | Meaning |
| --- | --- |
| First (txt2img) | The model and settings that draw first |
| Second (img2img) | The model and settings that redraw |
| Strength | How far the second one redraws. The default is 0.6 |
| Use for normal generation too | Images drawn without going through the regenerate button (such as when a new NPC, place, or enemy appears) are also drawn in sequence with two models |

When redrawing with the regenerate button, it draws in the way of the button you pressed (it does not look at "Use for normal generation too").
The time per image roughly doubles.
If the second one could not draw, the first image is used as it is.

##### Draw human enemies (arena opponents and so on) the portrait way

If you turn ON "Draw human enemies (arena opponents and so on) the portrait way" on the same tab, only enemies whose race is human are drawn with the portrait's row.
The default is OFF (as in the game).
What is used is the preset assigned to portraits, img2img, and txt2img→img2img ("Use for normal generation too" also looks at the portrait field).
It is drawn not as a square but as a tall image of the same height (the width is 2/3 of the height), and the left and right are filled with the color of the image's edge to return it to a square.
The filled part is removed by background removal, so it is not visible on the battle screen.
The rules and size targets stay those of enemies, and non-human enemies are drawn in the enemy row as before.

If you draw enemies with a model meant for monsters, even human opponents get skull or mask faces, and heads and feet are cut off by the square frame.
Use it when you want to avoid that.
While ON, "Human enemies use the portrait row's model" is added to the "Game default" row in the band above.

Regardless of the settings, for enemies whose race is human, `human` / `people` (and `girl` / `women` for a woman) that the game puts in the negative are removed when drawing.
This is because the text specifies a human while the negative avoids humans.

##### Redraw only the face of portraits

If you turn ON "Redraw only the face of portraits" on the same tab, only the face of a finished portrait is redrawn.
The default is OFF (as in the game).
In the whole portrait the face is small, and the colors and shapes of the left and right eyes may be drawn off.
It crops around the face, redraws it larger, blurs the edge, and pastes it back onto the original image, so nothing outside the face changes.
It works for normal generation that draws a new NPC and also for the regenerate button.
When drawing with txt2img→img2img, it redraws the face of the image after the second one has finished.
The background-removed image and the in-conversation image that the game makes are made from the redrawn image.

| Field | Meaning |
| --- | --- |
| Preset | The model and settings that redraw the face. For "(Same preset as portraits)", it draws with the same model that drew that portrait |
| Strength | How far the face is redrawn (0.05 to 1.0). The smaller, the more of the original face remains. The default is 0.4 |
| Also apply to existing portraits | At the end of a bulk generation, also redraws the faces of already existing portraits. The default is OFF |

At strength 0.4, the eye distortion was fixed, and the expression and features stayed as they were.
At 0.5, expressions and eye shapes began to change.
Per image, the time grows by one pass of drawing around the face (about 7 seconds with SDXL).
If drawing with the same model as the portrait, VRAM does not increase.
An image where no face is found (facing away, a helmet covering the face, and so on) is used as the original image.
It does not apply to enemies, monsters, or backgrounds.

If you turn ON "Also apply to existing portraits" and run a bulk generation, after the game's work is finished, it redraws the faces of the portraits of NPCs whose faces have not been redrawn yet.
It is not applied to the protagonist's portrait.
It rewrites the portrait, the background-removed image, the in-conversation image, and the face icon, and nothing outside the face changes.
It uses the current image's background-removed shape, and dotting and color reduction go through the game's processing.
People who have been redrawn are remembered and excluded from the next bulk generation (people whose faces were not found are also excluded).
If that person's portrait is redrawn by the regenerate button or the like, they become a target again.
A portrait newly drawn while "Redraw only the face of portraits" is ON is remembered when drawn, so it does not become a target.
Because the original image changes, expression variants (below) are redrawn afterwards from the new face.
Per person, the time of one pass of drawing around the face is needed (about 7 seconds with SDXL. If variants are also redrawn, that is added).

##### Portrait expression variants

Portrait expression variants are drawn only when a MOD that shows conversation expressions (such as `347_conversation_expressions`) is installed.
The expressions are the four basic ones, smile, angry, sad, and surprised, and extra expressions that you add yourself.
As a sample, a shy face (`shy`) is in the extra expressions from the start.
Around the face of a finished portrait, it adds the expression's tag, redraws at a weak strength, and places it through the same process as the portrait (reduction and color reduction. If `131_` is ON, it stays high quality).
They are placed in `expressions\` in the same folder as the portrait.
There is no ON / OFF here. If you remove the MOD that shows expressions, they are not drawn.
An expression for which you put your own picture in the same place is not drawn, and the picture is not deleted (see the description of `347_conversation_expressions` for how to place one).

- In a bulk generation, they are drawn right after the portrait
- In a bulk generation, after the game's work is finished, only variants are drawn for people who already have a portrait but no variants (the portrait is not redrawn). After the game's `一括生成が完了しました。` (Bulk generation complete.), the first time after startup, preparing image generation (loading the model) takes tens of seconds, during which `NPCの画像: 画像生成を用意しています（表情差分）` (NPC images: preparing image generation (expression variants)) is shown. Then `NPCの画像: 名前（表情差分）` (NPC images: name (expression variants)) and the count appear, and when drawing is finished it returns to the game's bulk generation end display. It stops with `中断する` (Abort) (the screen shows the abort display), and the next bulk generation draws from the remainder. The number of people drawn appears in `out\stable_diffusion.log`. Per person it takes one pass around the face for each expression (about 4.5 seconds per expression with SD1.5, about 7 seconds with SDXL. For the 5 expressions included from the start, about 32 seconds with SDXL)
- When you add an expression or change a tag, on people whose expressions are all drawn, the next bulk generation draws only the added expression and the expression whose tag was changed. Until redrawn, the picture from the previous tag keeps appearing
- Otherwise (in conversation, with the regenerate button, and so on), the portrait is shown first and then drawn in the background. When the game draws its next image, the game is made to draw first
- It is not drawn for the protagonist's portrait (because it does not appear for conversation partners)
- If the portrait is redrawn partway through drawing, it stops. The previous portrait's variants are not used for the redrawn portrait

The model that draws the face is decided by the first one that applies, from the top (for a portrait drawn in normal generation).
The expression variants frame of the "Advanced" tab shows, for each field, the current model, the row that applies now, and its strength.

1. If "Redraw only the face of portraits" is ON and a preset is chosen, that preset
2. If it is a portrait for which txt2img→img2img is used in normal generation too, its second one
3. The portrait of the presets per image kind
4. The game default model

A portrait drawn with img2img or txt2img→img2img of the regenerate button is drawn with the model of that button's method unless 1 applies.
A field whose preset cannot be found draws with the game default model.

| Field | Meaning |
| --- | --- |
| Redraw strength: SD1.5 models | How far the original face is redrawn when the model that draws the face is SD1.5 (0.05 to 1.0). The smaller, the more of the original face remains, and the larger, the clearer the expression, but the features and eye color also move away from the original portrait. The default is 0.5 |
| Redraw strength: SDXL and other models | The redraw strength when the model that draws the face is not SD1.5 (SDXL, or a model whose family cannot be read). The default is 0.35 |
| Redraw strength: per model | Write this when you want to change the redraw strength per model even within the same family. List `チェックポイントのファイル名の一部=強さ` (part of the checkpoint file name = strength) separated by `;` (for example `anime=0.3; real=0.45`), and the first row that matches from the front is used. If one applies, it takes priority over the two above. The way of writing is the same as the per-model rules: `/` means any one, and `!` excludes. Writing `sd15` / `sdxl` points to the family. The default is empty |
| Tags for the basic expressions (smile / angry / sad / surprised) | The English image-generation tags added for each expression. An expression you leave empty is not drawn and is not offered in conversation either. The names and meanings cannot be changed |
| Extra expressions | A table of expressions you add yourself. Add a row with "Add expression" and delete it with ×. At first one row of the sample `shy` (shy, embarrassed / `blush, embarrassed`) is in it |

The fields of an extra expression are the following three.

| Field | Meaning |
| --- | --- |
| Name | Lowercase letters, digits, and `_` starting with a lowercase letter (up to 32 characters). It becomes the value the conversation AI returns and the file name of the expression image. The basic expressions (`neutral` / `smile` / `angry` / `sad` / `surprised`) and the names of other rows cannot be used |
| Meaning | The description given to the conversation AI of when the expression is used (for example, shy, embarrassed). Required for rows that have a tag |
| Tags | The English image-generation tags added to the expression. A row left empty is not drawn and is not offered in conversation either |

Extra expressions are saved in `state\stable_diffusion\expressions.json`.
While this file does not exist, it draws as if the one row of the sample `shy` were there.
If you do not need the sample, delete the row and save (an empty list is saved and the sample does not come back).
When you save, without restarting the game, they enter the expression candidates from the next conversation, and are drawn from the next portrait drawn.

| What you changed | Expression pictures of people who have portraits |
| --- | --- |
| Added an expression | At the next bulk generation, only the added expression is drawn |
| Tags (for both basic and extra expressions) | At the next bulk generation, only that expression is redrawn. Until redrawn, the picture from the previous tag appears |
| The name of an extra expression | Not redrawn. At the next bulk generation only the file name changes (until then that expression does not appear) |
| The meaning of an extra expression | Nothing (it does not affect the picture) |
| Deleted an extra expression | At the next bulk generation, that expression's picture is deleted |
| Strength | Not redrawn (it applies from the expressions drawn next) |

Per expression, the time of one pass of drawing around the face is needed (about 4 seconds with SD1.5, about 7 seconds with SDXL).
Below the table, the current number of expressions and a guide to the time per new portrait are shown.
For the variants drawn, the `表情差分 [名前]` (expression variant [name]) line in `out\stable_diffusion.log` shows the seconds per expression, the strength used, and which field decided it.

##### VRAM

If you choose a preset different from the game's model, one more model is loaded besides the game's model.
That uses more VRAM.
If VRAM is insufficient, image generation becomes very slow or the game crashes.
Take particular care when a local LLM is running on the same GPU.
The first image is a few seconds slower because the model is loaded.

Whether it was redrawn or drawn in sequence appears in the lines of `out\stable_diffusion.log` as `描き直し` (redraw) / `続けて描く 1/2` (draw in sequence 1/2) and `2/2`.
For an image whose face was redrawn, the `顔の描き直し` (face redraw) line shows the position of the face found and the seconds it took.

#### Troubleshooting

| Symptom | What to do |
|---|---|
| The image does not change | Check whether a `wrapped` line appears in `out\stable_diffusion.log`. If you raise only the short-side target and the long-side limit stays as in the game, nothing changes by calculation |
| The image breaks down or crashes | Return the targets to the defaults. SD1.5 breaks down the further it moves from the sizes it was trained at, and applying a LoRA of a different family crashes the whole game |
| Parts of the body of a portrait or enemy vanish in the cutout | Use "Background removal model" and "Combine two models for enemy background removal" of `131_sharp_portrait` |
| The face does not appear (the reduced whole body becomes the face) | A time when the game could not find the face. It happens regardless of size (turning ON "Retry face detection" of `131_sharp_portrait` raises the rate at which it is caught) |
| Generation became slow | Raising size and steps also raises time (measured in VERIFICATION.md §3.65). If it became slower by an order of magnitude, VRAM is overflowing. It happens easily when you enlarge while the LLM is loaded. Lower the size, enable VAE tiling in the game's detailed settings, or unload the LLM |
| An arena opponent gets a skull or mask face, or the head or feet are cut off | Turn ON "Draw human enemies (arena opponents and so on) the portrait way" in the "Advanced" settings |
| With SDXL, a small creature appears next to a human enemy, a portrait becomes black and white, or a person appears in the background | Insert the template that suits the model from the "Per model" tab (§1) |
| You cannot tell whether a rule is applying in the intended form | The `前:` / `後:` lines in `out\stable_diffusion.log` show the full text before and after the rewrite |
| Some methods do not apply the method and scheduler | `diffusers_openvino` does not have the same API. A warning is written to the log just once |
| The redraw does not take effect | Press "Regenerate Image (img2img)" on the settings screen. It works only when there is a current image, and does not work on the diffusers family |
| The redraw turns the person into someone else | Lower the strength in the "Advanced" settings (default 0.5) |
| The left and right eye colors of a portrait differ, or the eyes or face break down | Turn ON "Redraw only the face of portraits" in the "Advanced" settings. For existing portraits, also turn ON "Also apply to existing portraits" and run a bulk generation to redraw only the face |
| Expression variants are not drawn | The WARN `表情差分を描かない` (not drawing expression variants) in `out\modloader.log`. They are not drawn when no MOD that shows expressions is installed, when the method is not the sdcpp family, or when no face was found (`表情差分 [名前]: 顔が見つからない` (expression variant [name]: no face found)). For a portrait whose face was not found, they are not drawn until the portrait is redrawn |
| In a bulk generation, only the variants are not drawn for a person who has a portrait | The reason appears in the WARN `表情差分だけ描けなかった` (could not draw only the variants) in `out\modloader.log`. Even without the record of how the portrait was called when drawn (`state\stable_diffusion\expression_template.json`), it is built from the game's quality setting and drawn. If `画質の設定（…）からも組めない` (cannot be built from the quality setting either) appears, draw one portrait somewhere (with the regenerate button, for example) and a record is made, and it is drawn from the next bulk generation |
| In a bulk generation, the drawing feel of the face drawn only as a variant differs from the portrait | Variants are drawn with the model of the current settings (in the order of the face-only redraw preset, the second of the sequence, and the presets per image kind). If the portrait was previously drawn with a different model, only around the face has the current model's drawing feel |
| The expression of an expression variant is too weak or too strong | In the expression variants frame of the "Advanced" settings, change the redraw strength of the field shown on the row that applies now (SD1.5 models / SDXL and other models). If you want to change only some models within the same family, add a row to "Per model". Unreadable separators are skipped and appear in `out\stable_diffusion.log` |
| An added expression, or an expression whose tag was changed, does not appear on people who existed before | Run a world bulk generation. The expressions drawn appear in the `表情差分 [名前]` lines of `out\stable_diffusion.log`. Rows whose name cannot be used or overlaps are skipped, and appear in the `追加の表情で名前が使えない・重なる行を飛ばした` (skipped rows of extra expressions whose names cannot be used or overlap) line |
| The face redraw changes the expression or features | Lower the strength of "Redraw only the face of portraits" (default 0.4) |
| The face redraw does not take effect | An image for which `顔が見つからないので描き直さない` (no face found, so not redrawing) appears in `out\stable_diffusion.log` is one where the face could not be found. It does not work on the diffusers family |
| Sizes do not change on the diffusers family | It is set that way by default (VERIFICATION.md §3.65). If ON, it may use up RAM |
| On the diffusers family, RAM increases and does not go back | The model is rebuilt for each size and stays resident until the game is closed (measured). Limit sizes to one. If you use two or more, a warning appears in `out\stable_diffusion.log` |

### `344_quest_return_days`: Days pass when you return from a quest

In the unmodded game, the date does not advance during a quest, so a conversation from before you left still counts as the same day, and an NPC may say "about that earlier matter" when you come back.

With this MOD installed and its setting turned on, the date advances when you return from a quest that you cleared or abandoned.
A conversation from before you left becomes an event of the previous day.

It is OFF by default. It works only when you turn on the setting "Advance the calendar after a quest" (`依頼から帰還すると日付を進める`).

- The calendar advances by the number of days of one inn stay, stopping at the limit. The default limit is 30 days
- A stay at an inn in the unmodded game is 3 months or more, so unless you shortened the stay length with `315_vacation_custom`, it advances 30 days every time
- After the return text, `帰還までに30日経過した。` (30 days passed before you returned.) appears
- Merely fleeing from a quest battle does not advance the calendar, because the quest is still going on
- Clearing a quest that is in progress on a road from `307_area_move_dungeon` or `325_road_opening` adds nothing, because the days until arrival advance separately. Abandoning it does advance the calendar

Because the date advances, everything that runs on days also runs at every quest.

- Rent, facility sales, town incidents, bounty hunters, NPC travel and so on progress faster than before
- Your companions' HP is fully restored (the game's own behavior when days pass)
- The protagonist's HP does not recover. You still need to rest at an inn as before

| Setting | Meaning |
| --- | --- |
| Advance the calendar after a quest (`依頼から帰還すると日付を進める`) | OFF by default. When ON, the behavior above applies. When OFF, nothing happens |
| Most days to advance (`進める日数の上限`) | Default 30 (1 to 30). When the number of days of an inn stay is longer than this, the calendar stops at this number of days |

#### Troubleshooting

| Symptom | Where to look |
|---|---|
| The date does not advance | Is the setting ON? If `out\modloader.log` shows `quest return days: off`, it is OFF. If it is ON, look at the `cleared` / `abandoned` lines in `out\quest_return_days.log` |
| The number of days advanced is not what you expected | Lines of the form `day 12 -> 42 (30 day(s), the limit is 30)` in `out\quest_return_days.log`. Check the inn stay length setting and the limit |

### `345_date_display`: Show the date under your location

Under `Location` in the panel at the lower left of the screen, this MOD shows the date, for example `Date:1年7月17日`.
The unmodded game counts the days but does not show them on the screen.

- When the days advance through an inn stay or travel between towns, it is rewritten immediately
- It only displays the date and does not change how days advance. NPCs do not know the date, and ages do not move with this calendar either
- If `Location` is long and wraps, the date still appears below it. When it does not fit in the panel, the line spacing is tightened, and if it still does not fit, the text is made smaller
- With `415_party_status_outfits`, the dates in a companion's past are also shown in this calendar. They use the display format without a heading such as `Date:`

#### Settings

You decide them on the "Settings…" screen.
"All Worlds" (`一括設定`) applies to every world, and "Per World" (`ワールド個別設定`) applies only to that world.

| Setting | Meaning |
| --- | --- |
| Starting year (`ゲーム開始の年`) | Default 1. Day 0 is the first day of the first month of this year |
| Days per year (`1年の日数`) | Default 365. Changing it spreads the days evenly across the months again |
| Months (`月数`) | Default 12. Changing it spreads the days evenly across the months again. The days per year do not change |
| Month names (`月の名前`) | Default is empty. When empty, months show by number, as in `3月` (Month 3). `,` and `:` cannot be used |
| Days in each month (`月の日数`) | Default is 31,28,31,30,31,30,31,31,30,31,30,31. Editing it makes the days per year the total of these |
| Display format (`表示の形`) | Default `Date:{year}年{month}{day}日`. The names you can use are in the table below. Leave it empty to show no date |

| Name | Content |
| --- | --- |
| `{year}` | The year |
| `{month}` | The month name. If there is none, `3月` (Month 3) |
| `{month_number}` | The month number |
| `{day}` | The day |
| `{day_of_year}` | Which day of the year it is |
| `{elapsed}` | Days since the start |

"All Worlds" takes effect from the next injection, and "Per World" takes effect the next time you open that world.

#### Troubleshooting

| Symptom | Where to look |
|---|---|
| The date does not appear | The `WARN no Location line` line in `out\date_display.log`. If it is there, the shape of the panel changed in a game update. It also does not appear when the display format is empty |
| The month settings have no effect | The `WARN the months` line in the same log. A calendar that cannot be read is replaced with the default calendar |
| The text in the panel became small | The `fit:` lines in the same log. This is the behavior for a long Location, and it returns when you move to a place with a shorter name |

### `346_player_trait_effects`: Make the player's traits work on ability scores, battle and shop prices

This MOD makes the protagonist's traits affect ability score bonuses, battle effects and shop prices.

In the unmodded game, a trait consists only of a name, a description text and a strength number (severity).
Severity is used to count talent points when you create a character, and is not used anywhere after that.
The description text is passed to the AI for conversations, battles and quests, but the AI rarely acts on it, and it has no effect on any numbers.

This MOD sends one request to the AI per trait and replaces the text with the fixed effects below.
The replaced effects act on the game's numbers.

#### Kinds of effects

| Effect | Content | How the character sheet writes it |
| --- | --- | --- |
| Ability score bonus | -3 to +3 to one of the 6 ability scores. Some always apply, and some apply only under the conditions below | `WIS+2` (`判断+2`), `On quests: STR+2` (`依頼中筋力+2`) |
| Battle effect | Advantages such as critical, damage reduction, endure and resistance, and drawbacks such as fragility and openings (see "Battle effects" below). They apply only during battle | `Critical 10%` (`会心 10%`), `Fragile 受けるダメージ +10%` (damage taken +10%) |
| Shop price | -20 to +20% on the price you pay a shop or the price a shop pays you | `Buy-5%` (`買値-5%`), `Sell+5%` (`売値+5%`) |

The conditions under which an ability score bonus applies:

| Condition | Applies when |
| --- | --- |
| Always | At all times |
| On quests | During a quest (on the road, in a dungeon, in battle, in an incident). Dungeons exist only inside quests, so being in a dungeon counts as this |
| In battle | During a battle |
| In boss fights | During a battle against a boss |
| Below half HP | When HP is at or below half of the maximum |

An ability score bonus acts where the game reads the ability scores.
It does not rewrite the ability scores themselves, so the numbers do not drift even if you disable the MOD.

| Situation | Ability scores it affects |
| --- | --- |
| Attack power | STR (physical), INT (magic) |
| Damage taken | All 6 (the game's defense comes from the average of the 6 ability scores) |
| Turn order in battle | DEX |
| Quest incidents (traps, exploration, negotiation and so on) | All 6 |
| Impression after a conversation or a quest | CHA |
| The `313_event_ability_check` rolls | All 6 (when 313 is installed) |

- On the status screen, after the ability score, it appears together with the bonuses from equipment and so on in the form `WIS: 14(+2)` (`判断: 14(+2)`). A conditional bonus counts toward the number only while its condition holds
- It does not affect max HP
- It affects only the protagonist. It does not affect companions' traits

#### Battle effects

These are effects that act on each blow in battle.
They work through the same mechanism as the weapon and armor effects of `411_equipment_bonuses` (the loader's battle effects integration API), so they work even if you have not installed 411.
Effects of the same kind as 411's item effects add together.

| Effect | Content | Range |
| --- | --- | --- |
| Critical (`会心`) | Chance that your attack lands one tier stronger | 1 to 15% |
| Lifesteal (`吸収`) | Share of the damage dealt that returns to your HP | 1 to 10% |
| Pierce (`貫通`) | Share of the enemy's defense that is ignored | 1 to 35% |
| Slayer (`特効`) | Extra damage against any of: a boss, a stronger enemy, a wounded enemy (at or below half HP) or an unhurt enemy | 1 to 30% |
| Venom (`毒`) | Chance to poison the enemy on a hit (3 turns, 4% of max HP each turn) | 1 to 30% |
| Daunt (`怯み`) | Chance to daunt the enemy on a hit (2 turns, the enemy's blows weaken by 30%) | 1 to 30% |
| Endure (`不屈`) | Chance to survive a fatal blow with 1 HP (once per battle) | 1 to 75% |
| Thorns (`棘`) | Share of the damage taken that is returned to the attacker | 1 to 30% |
| Regen (`再生`) | Share of max HP restored every turn | 1 to 3% |
| Guardian (`守護`) | Chance to take a blow aimed at a companion in their place | 1 to 25% |
| Resist (`耐性`) | Chance to block a status ailment that an enemy inflicts in battle | 1 to 50% |
| Nimble (`軽業`) | Chance to dodge an enemy's blow | 1 to 15% |
| Last Stand (`火事場`) | Share by which damage taken is reduced while HP is at or below 30% | 1 to 30% |
| Ward (`軽減`) | Share by which damage taken is reduced | 1 to 15% |
| Quick Mend (`回復促進`) | Share by which healing received in battle (healing spells, lifesteal, regen) is increased | 1 to 30% |

Drawback effects (traits only):

| Effect | Content | Range |
| --- | --- | --- |
| Fragile (`脆さ`) | Share by which damage taken increases. Added after reductions such as Ward are applied | 1 to 15% |
| Falter (`隙`) | Chance that your attack misses on your own turn. On a turn that misses, every blow of that turn against the enemy becomes 0 | 1 to 15% |
| Slow Mend (`回復阻害`) | Share by which healing received in battle (healing spells, lifesteal, regen) is reduced | 1 to 45% |
| Backlash (`反動`) | Share of max HP lost when the battle ends (it stops at 1 HP; it is also paid when you flee) | 1 to 15% |

- The upper limit of the range is the strength of the effect of a legendary item in 411 for advantages, and a weight of -3 (the same as the -3 of ability score bonuses) for drawbacks
- A drawback is added only when the description names battle situations that put the character at a disadvantage
- Resistance to environments outside battle (miasma, cold, poison swamps and so on) is not made Resist, but something like CON on quests
- Quick Mend and Slow Mend affect only healing within a battle. They do not affect resting at an inn or healing items used outside battle
- On the character sheet, effects outside battle are shown in gray (a Slayer effect against bosses is gray outside boss fights)
- When an effect triggers, a line such as `({name} endures the blow)` (`（…は不屈で踏みとどまった）`), `(…'s attack missed)` (`（…の攻撃は空を切った）`), `(healing on … was hindered and reduced by 20)` (`（…への回復が阻害され、20 減った）`) or `({name} loses 30 HP to backlash)` (`（…は反動で体力を 30 失った）`) appears in the story text panel

#### Qualities that do not become numbers

Qualities in the text that cannot become effects (such as "church people are wary of you" or "weak to heat") are recorded as one short sentence.
This sentence and the list of effects are attached after the trait's text each time the protagonist's traits are passed to the AI (the setting "Tell the LLM the effects").
This makes it harder for the referee and conversation AIs to write descriptions that contradict the numbers, and easier for them to factor the qualities of the text into their judgments.

#### Character creation screen

The character creation screen also replaces traits, so you can see the effects before starting the story.
If you do not like them, you can remake the whole trait with "Generate" (`生成`) in the trait window, or request only the effects again with "Regenerate" (`効果を再生成`).

| Place | What appears |
| --- | --- |
| Under the trait box | The effects on one line (`On quests: CON+2, Resist 状態異常を防ぐ 20%` (blocks status ailments 20%)). While waiting for the reply, "Checking the effects…" (`効果を確かめています…`) |
| The trait window (opens when you press the box) | The effects, one per line, in the lower part of the description field. "Regenerate" in the row of buttons |

- Every time a trait is made (random creation, "Generate" in the window, loading a preset), one request is sent to the AI
- "Regenerate" sends a request with the previous effects attached, asking for a different replacement. When the width of the trait text is narrow, only the amounts may change
- If the reply could not be read, "Could not read the effects" (`効果を確かめられなかった`) appears. You can request again with "Regenerate"
- When you start the story, the effects decided on the creation screen are carried over (they are not requested again)
- There is only one trait on the creation screen (a limit of the game)
- If you turn the setting "Show effects on character creation" OFF, no request is sent on the creation screen. The request is sent at the load after the story starts

#### When it replaces

After a world is loaded and after the character sheet is opened or closed, if there is a trait that has not been replaced yet, a request is sent to the AI.
Traits replaced on the character creation screen are carried over.
You can keep playing while waiting for the reply (a few seconds to a few dozen seconds).
Until it is replaced, there is no effect.

Replacement happens only once per trait.
If any of a trait's name, description or severity changes (for example, edited in the save editor), it is requested again at the next load.
When the MOD's version goes up and the way amounts are decided changes, it is also requested again at the next load (until then the previous effects keep working).
The record of a trait that has disappeared from the protagonist's traits is deleted at that point.

When the AI's reply could not be read, nothing is recorded, and it is requested again at the next load.

#### Character sheet

If you have `121_ui_character_sheet` installed, the effects of each trait are listed in the text that appears when you hover over the "Traits:" box (`特性:`) on the character sheet.

    Miner's Instinct
    - WIS+2
    - On quests: WIS+1
    Can sense the signs of traps and cave-ins underground.

A conditional effect is shown in gray if its condition does not hold right now (for example, `On quests: WIS+1` (`依頼中判断+1`) while you are in town).
The effects shown in color are the ones acting on the numbers right now.
A trait with no effects (one with only qualities that do not become numbers) shows only its name and description.

#### How severity is handled

Severity is the number for a trait's strength: positive is the weight of an advantage (it costs talent points when you create), and negative is the weight of a drawback (talent points are returned).
The weight is counted per effect, and the target for the total weight is half of severity.
The amounts are matched to the ability score bonuses of equipment (per item: epic +1 to 2, legendary +2 to 3, mythic +3 to 4),
so severity 3 is roughly +1 to 2 always, and severity 6 is +3.

| Effect | Weight |
| --- | --- |
| Ability score bonus that always applies | The amount (2 for +2, -2 for -2) |
| Conditional bonus | The amount times 0.8 for on quests and in battle, 0.6 for below half HP, 0.4 for boss fights |
| Battle effect | The percentage divided by the number below. Critical, Nimble and Ward 5; Lifesteal 3; Pierce, Slayer, Venom, Daunt, Thorns, Guardian, Last Stand and Quick Mend 10; Resist 15; Endure 25; Regen 1. Slayer is further multiplied by 0.4 for boss fights and 0.6 for other opponents |
| Battle drawback | The percentage divided by the number below, counted as negative. Fragile, Falter and Backlash 5; Slow Mend 15 |
| Shop price | The percentage in the direction that benefits you divided by 5 (1 for Buy -5%) |

On quests and in battle are not discounted much, because nearly all the situations where ability scores act (battles and quest incidents) are inside quests and battles.

| Setting | Meaning |
| --- | --- |
| Pass as a guide (`目安として渡す`) (default) | Passes severity and how weight is counted to the AI, and requests that the total weight come close to half of severity. The effects that come back are used unchanged |
| Pass and fit the effects to it (`渡して、効果の重さを寄せる`) | In addition to the above, if the weight is far from the target, shrinks or stretches the amounts by the same ratio. It does not fit them when the direction is opposite (for example, a negative severity on a text with only advantages) |
| Do not pass (text only) (`渡さない（文だけで決める）`) | Does not pass severity. Decides the effects from the description text alone |

In every mode, the severity and weight of each trait appear in `out\trait_effects.log`.
Changing the setting does not change traits that are already replaced (to request again, see "To replace again" below).

#### Settings

| Setting | Meaning |
| --- | --- |
| Apply ability bonuses (`能力値の補正を効かせる`) | Default ON. Even when OFF, it still replaces traits and keeps showing them on the character sheet |
| Apply battle effects (`戦闘の効果を効かせる`) | Default ON. Even when OFF, it keeps showing them on the character sheet |
| Change shop prices (`店の値段を変える`) | Default ON |
| Tell the LLM the effects (`LLM に効果の一覧を添える`) | Default ON |
| Show effects on character creation (`キャラ作成画面に効果を出す`) | Default ON. Calls the AI once every time a trait is made |
| How severity is used (`severity の扱い`) | The table above. Default is "Pass as a guide" |
| Bonus cap per ability (`能力値ごとの補正の上限`) | Default 10. The cap after the traits' bonuses are added (counted separately from equipment and other bonuses). 0 means no cap |
| Price change cap (%) (`値段の割合の上限（％）`) | Default 30. 0 means no cap |

#### Where records are kept

The replaced effects are recorded in `state\trait_effects\<世界>×<主人公>.json` (`<world>×<protagonist>`).
Nothing is written to the save.
Changes to shop prices are not written to the save either (they are removed just before saving).

To replace again, stop the game and delete this file.
At the next load, all the traits are requested again.

#### When you remove it

When you remove the MOD, ability score bonuses, battle effects and shop price changes stop working on the spot.
The effects also stop appearing in the character sheet text.
`state\trait_effects\` remains (if you put the MOD back, the effects work again).

#### Troubleshooting

| Symptom | What to do |
|---|---|
| No effects appear in the character sheet text | Check whether `out\trait_effects.log` has a `変換:` (conversion) line. If there is only `変換を予約:` (conversion reserved) and no `変換:`, it is waiting for the AI's reply, or the reply could not be read (the `読めなかったので控えない` (not recorded because it could not be read) line) |
| The effects do not match the text | Request again with "To replace again" above. The requests to the AI and the replies remain in `output_data\<世界>\<主人公>\mod_trait_effects\` (`<world>\<protagonist>`) |
| A conditional bonus is not working | The `能力値: 条件` (ability scores: condition) line in the same log shows the conditions that were in effect at that time |
| A battle effect is not working | Check whether `out\trait_effects.log` has a `戦闘の効果:` (battle effects) line. When one triggers, lines such as `cut:`, `endure:`, `critical:`, `falter:`, `heal:` and `backlash:` appear in `out\battle_effects.log` |
| No effects appear on the character creation screen | Check whether `out\trait_effects.log` has a `作成画面: … を頼んだ` (creation screen: requested ...) line. If not, check whether the setting "Show effects on character creation" is ON and whether the trait box is not empty |
| Shop prices do not change | Check whether `Buy` and `Sell` effects appear in the character sheet text (`買値`, `売値`). They are rebuilt when you re-enter the shop |
| Nothing appears in the log | Check whether `out\modloader.log` has a `trait effects: installed` line |

#### LLM usage

- With the MOD enabled: 1 request (roughly 5,000 tokens) each time the player gains a trait
- Setting "Tell the LLM the effects": about 150 to 450 more tokens for every request that carries the traits
- Setting "Show effects on character creation": 1 request (roughly 5,000 tokens) each time a trait is made on the creation screen

### `347_conversation_expressions`: The conversation partner's expression changes with what they say

Every time a reply appears in a conversation, the expression on the partner's portrait changes to match what they say.
There are 5 expressions: neutral, smiling, angry, sad and surprised, plus any expressions you add on the settings screen of 343.
After the AI writes the reply, the MOD chooses the expression that fits that line.

- The first line of a conversation always shows the neutral face
- The expression portraits are drawn by `343_stable_diffusion`. 343 draws them only when this MOD is installed
- For characters who already exist, running the world's bulk generation draws only the expressions, leaving the portrait as it is. Redrawing with "Regenerate Image" (`画像の再生成`) on the settings screen also draws the expressions
- In bulk generation, the expressions are drawn right after the portrait. When a portrait is drawn during a conversation or the like, the portrait is shown first and the expressions are drawn in the background. Until they finish drawing, the game's own portrait stays
- For each character, as many expressions are drawn as there are expressions other than the neutral face (4 if there are only the basic expressions). Each one takes the time to draw the area around the face once (about 7 seconds with SDXL)
- Even when the expression changes, the eye color may shift slightly
- Even on a reply that is handled as a free action and has no line, the face changes to the expression the AI chose
- In the party talk of `404_party_talk` as well, the expression changes for each companion who speaks
- The strength of the expressions and the tags added for each expression can be changed under "Advanced settings" (`高度設定`) on the settings screen of 343
- You can add expressions under "Extra expressions" (`追加の表情`) in "Advanced settings" on the settings screen of 343 (name, meaning and tags). An embarrassed face (`shy`) is included from the start as an example, and you can delete it too. The meaning becomes the explanation passed to the AI. Once you save, it is chosen from the next conversation without restarting the game
- An expression whose tags are left empty is neither drawn nor chosen
- For characters who already exist, expressions you added and expressions whose tags you changed are drawn at the next bulk generation

The expression portraits are placed in the same folder as the game's portraits (`worlds\<世界>\characters\<名前>\expressions\`, that is, `worlds\<world>\characters\<name>\expressions\`).
When you redraw a portrait, the previous expressions are no longer used.

#### Using pictures you prepared yourself

The expression portraits can also be pictures you prepared with an outside image generator or drew by hand.
Put a png named after the expression in the same folder.

```text
worlds\<世界>\characters\<名前>\expressions\
  smile.png  angry.png  sad.png  surprised.png
```

- A picture you placed is shown as it is when that expression is chosen.
  Match its size to the game's portrait (`reduced_color_image.png`)
- 343 does not draw an expression that has a placed picture, and does not delete the picture.
  It draws only the expressions you did not place
- They are shown even without 343.
  What can be chosen is the four basic expressions without 343, and with 343 the expressions that have tags in its settings
- After you redraw the portrait, the pictures you placed are still shown.
  Replace them yourself when they no longer match
- To have 343 draw an expression again, delete the picture you placed
- If you overwrote an expression 343 drew earlier with your own picture, that picture may also be deleted when the portrait is redrawn, when that expression's tags are changed, or when that expression is taken off the list.
  If you place it again after the redraw, it stays

#### Troubleshooting

| Symptom | What to do |
|---|---|
| The expression does not change | Look at the `表情差分 [名前]` (expression variants [name]) lines in `out\stable_diffusion.log`. If there are none, that character's expressions have not been drawn yet (for a character who already exists, run the world's bulk generation or redraw with "Regenerate Image"). They are not drawn unless the image generation is the sdcpp type |
| The expressions were drawn but the face does not change | The `widened` lines in `out\conversation_expressions.log` and the `smile (id): …` line for each reply. If there is a `WARN` line, the shape of the reply changed in a game update |
| The expression is too strong or too weak | "Redraw strength" (`描き直しの強さ`) under the expression variants in "Advanced settings" on the settings screen of 343. The larger it is, the clearer the expression, but the further it moves from the original face (the default is 0.35 for SDXL and other models, and 0.5 for SD1.5 models) |

#### LLM usage

- With the MOD enabled: about 500 more tokens sent for every reply in a conversation

### `349_labor_overhaul`: Jobs, incidents and tenure for labor

This MOD adds job types, incidents between shifts and per-employer tenure to the labor at the Town Office and the illegal labor at the underworld office.

In the unmodded game, labor offers just two choices at the Town Office, a short contract and a long contract, and a single condition at the underworld office. Pressing "Work" a fixed number of times pays a fixed amount.
Ability scores, the state of the town and where you worked do not matter.
As quest difficulty rises, wages fall further behind quest rewards, and late in the game even a long contract does not reach 20% of one quest.

With this MOD installed, what follows "Browse jobs" (`労働の募集をみる`) and "View Illegal Jobs" (`闇労働の募集をみる`) changes as described below.

#### Labor at the Town Office

When you press "Browse jobs", a window shows the list of jobs in that town.
Each job is a card, and on it are lined up the employer's face and name, the pay for one term, affinity, the ability scores involved and the pay multiplier, the tenure rank and the days until promotion, and the contract buttons.
The header shows your labor record in this town, the days until the listings refresh, and the length of one term.

| Job | Content |
| --- | --- |
| `<Facility name>`'s `<role>` (`〈施設名〉の〈役名〉`) | A job at a facility with an owner in that town. Three are listed, and the lineup rotates every month. Pay changes with ability scores and tenure |
| Last job (`前回の仕事`) | The facility job you last finished in that town is also listed in months when it was not among the 3 chosen. It is not listed after you quit partway or after a job that was not at a facility |
| Day laborer (`日雇いの人足`) | Always listed. Pay stays at the base (it does not change with ability scores or tenure), and no incidents happen |
| Emergency work (`臨時の募集・〈出来事の名前〉の対応`) | Appears only while the town is in trouble (see the "Town incidents" section) |

Within the same month, the lineup does not change even if you reopen the list.

For each kind of facility, two ability scores that affect pay are fixed.

| Facility | Ability scores involved |
| --- | --- |
| Blacksmith | STR, CON |
| Inn | CHA, CON |
| General store | CHA, WIS |
| Specialty shop | INT, DEX |
| Medical facility | WIS, DEX |
| Guild | INT, CHA |
| Town Office | INT, WIS |
| Training hall | STR, DEX |
| Colosseum | CON, STR |

The role is one of two that are decided by your tenure rank with that employer (see the "Tenure" section), and it rotates every month.
When your tenure goes up, roles of the higher rank start to appear.
Even if your rank goes up in the middle of a contract, that contract's role name does not change.

| Facility | Apprentice | Journeyman | Veteran | Master |
| --- | --- | --- | --- | --- |
| Blacksmith | Errand hand, Fire tender | Striker, Finisher | Order clerk, Head artisan | Manager, Heir candidate |
| Inn | Kitchen hand, Room attendant | Server, Front desk clerk | Head of rooms, Cook | Deputy manager, Regulars' attendant |
| General store | Stocker, Delivery hand | Shopkeeper, Storekeeper | Buyer, Bookkeeper | Manager, Trade agent |
| Specialty shop | Caretaker, Unpacker | Salesclerk, Repairer | Appraisal assistant, Key accounts clerk | Connoisseur, Agent |
| Medical facility | Handyman, Receptionist | Nurse, House call attendant | Compounding assistant, Treatment hand | Stand-in healer, Head assistant |
| Guild | Board keeper, Runner | Receptionist, Record keeper | Assessor, Mediator | Head receptionist, Agent |
| Town Office | Messenger, Scribe | Counter clerk, Registry clerk | Surveyor, Examiner | Aide, Counter supervisor |
| Training hall | Equipment keeper, Groundskeeper | Sparring partner, Newcomer mentor | Instructor, Bout referee | Assistant master, Head student |
| Colosseum | Arena groundskeeper, Setup crew | Watchman, Waiting room attendant | Match coordinator, Head of security | Event planner, Agent |

When the setting "Seniority with each employer" (`雇い主ごとの勤続`) is turned off, one of the 8 roles appears.

Pressing a contract button on the card (short contract or long contract; the amount is the total up to completion, including the completion bonus) starts the contract, and each time you press "Work", the calendar advances and pay comes in.
In the unmodded game, the choice shows the amount including the bonus, but what you actually receive is the amount without the bonus.
With this MOD, if you serve to the end, a bonus is added (short contract 12.5%, long contract 25%) and the employer's affinity goes up (short contract +3, long contract +6).
If you choose "Quit early" (`途中でやめる`), no bonus is added, your tenure with that employer decreases by 240 days, and you cannot take that employer's work for 180 days.
During that time, that employer appears at the end of the list as a gray card, showing the days until they will hire you again.
You cannot hold a Town Office contract and an underworld office contract in the same town at the same time.
While one contract remains, you cannot take on work of the other kind.

#### Pay

The pay for one term is the base pay multiplied by the following three.

| Multiplier | Rate |
| --- | --- |
| Ability scores | 1x when the average of the two that apply is 11, 2x at 30 (a straight line in between). Below 11 it drops, with a floor of 0.8x |
| Tenure | The table in the "Tenure" section |
| Town incidents | The "Town incidents" section |

With ability scores of 11, no tenure and no incidents in town, you get the base amount.
If you change the length of one term in the settings, pay is proportional to the length (30 days is one third of 90 days).

The base pay (for one 90-day term) is the higher of the unmodded game's pay and 20% of the reward of one quest of the same difficulty.
The unmodded game's pay does not grow with difficulty as much as quest rewards, so from difficulty 13 and above, 20% of the quest reward is the base.

| Difficulty | Unmodded pay | Reward of one quest | Base pay |
| --- | --- | --- | --- |
| 10 | 100 | 326 | 100 |
| 30 | 178 | 4,234 | 847 |
| 50 | 320 | 10,639 | 2,128 |
| 76 | 449 | 24,216 | 4,843 |

A long contract (8 terms, 25% bonus) with ability scores of 11 and no tenure comes to about 2 quests of the same difficulty.
The percentage can be changed in the settings, and at 0 it stays at the unmodded pay.

#### Record in each town

As in the unmodded game, the base pay is decided by the highest difficulty of the quests the protagonist has cleared.
A protagonist who does no quests stays at difficulty 0, and one term of work brings it only to 6.

With this MOD, each time you finish a contract, your labor record in that town builds up and is added to the difficulty used for the base pay.

| Contract finished | Record gained |
| --- | --- |
| Short contract or emergency work | +2 |
| Long contract | +5 |

The record in one town rises up to +60.
You do not need to work consecutively, and even if you travel in between or work for a different employer, it is decided by the number of times you finished in that town.
Contracts you quit partway and illegal labor are not counted (the town record does apply to illegal labor pay).
Facility jobs, day laborer work and emergency work all decide their pay from the base difficulty, so all three go up.

| Record in that town | Protagonist who does no quests (difficulty 0) | Protagonist at difficulty 30 |
| --- | --- | --- |
| 0 | 6 | 847 |
| +10 | 100 | 1,447 |
| +30 | 847 | 2,963 |
| +60 | 2,963 | 4,843 (capped at difficulty 76) |

This is the pay for one term with ability scores of 11 and no tenure.
When you open the list, it shows "Your work record in this town is +30 (6 contracts completed)" (`この街での労働の実績は +30（務め終えた契約 6 回）`).

Tenure with each employer is a separate number, and it multiplies on top of the pay raised by the town record.

#### Age

As in the unmodded game, one term gets longer as you get older, and when you are old you can no longer work.

| Age | Length of one term | Town Office | Underworld office |
| --- | --- | --- | --- |
| Up to 29 | The length in the settings (default 3 months) | Can work | Can work |
| 30 to 34 | 4/3x | Can work | Can work |
| 35 to 49 | Increases by 1/3 every 5 years | Can work | Can work |
| 50 to 54 | 8/3x | Can work | Turned away |
| From 55 | | Turned away | Turned away |

The pay for one term does not change with age, so the older you are, the longer it takes to earn the same pay.
At an age where you are turned away, the MOD's list does not appear, and as in the unmodded game, "You don't think you could work in your current condition..." appears and you can go on to "Beg on the street".
Even if you reach an age where you are turned away while working, you can work that contract to the end.

#### Incidents between shifts

When you press "Work", an incident sometimes happens (by default 30% per term, regardless of the length of one term).
They include urgent errands, quarrels with someone at the same post, money that does not add up, talks about pay, and invitations to skim off goods you were entrusted with. There are 12 that can happen in any job, and 4 for each kind of facility.
They do not happen to day laborers.

An incident presents two or three choices.
A choice decided by an ability score shows the ability score used and the chance of success (for example, "Accept (CON 60%)" (`引き受ける(耐久 60%)`)).
The chance rises 3% for each point that ability score is above 11 (5% to 95%).

What moves with the result is these three: that term's pay, the days of tenure, and the employer's affinity.
If you accept an invitation to skim and fail, you are dismissed on the spot and your lawfulness in that land drops by 3.

One of the 4 incidents for each kind of facility is an incident where, if it goes well, you receive an item from the employer (for a blacksmith, checking the condition of a finished piece; for an inn, judging the stock purchase; and so on).
A new item is made and handed over (the items on the shop's shelves do not decrease).

| Facility | How it is made |
| --- | --- |
| Facilities with a lineup (general store, specialty shop, medical facility, blacksmith that has a lineup) | One item is chosen and made from that shop's lineup, with a shop buy price up to 2 times the pay for one term (the cheapest item if there is none). The AI is not used |
| Facilities without a lineup (inn, guild, Town Office, training hall, colosseum and so on) | The AI thinks of one item related to the facility and the employer's occupation, and it is made (the LLM is called once). The item's value is the difficulty of the quests in that land, the same yardstick as the shop's items |

The item's image and effects are attached by the same mechanism as the game's items.
When the item could not be made (for example, there was no reply from the AI), you receive instead a token of thanks worth 20% of the pay for one term.

#### Tenure

Days worked build up for each employer.

| Rank | Days worked | Pay | That shop's buy price |
| --- | --- | --- | --- |
| Apprentice | 0 | 1x | Unchanged |
| Journeyman | 480 | 1.25x | 5% off |
| Veteran | 1,440 | 1.5x | 10% off |
| Master | 2,880 | 2x | 15% off |

When the employer at a facility is replaced by a different person, tenure at that facility returns to 0.
Day laborer work and emergency work have no tenure.

#### Town incidents

If you have the town incidents MOD (`338_town_incidents`) installed, that town's incidents affect labor.

| State of the town | Effect on labor |
| --- | --- |
| A good incident (festival, bumper harvest and so on) | Pay goes up as the stage advances (1.1x, 1.2x, 1.3x). A stage where the economy has collapsed is 0.7x |
| A trouble | "Emergency work (`<incident name>`)" appears in the Town Office list |

Emergency work pays 1.5x, and the ability scores involved are CON and WIS.
If the setting for the length of one term is 30 days or less, that length is used, and if it is longer than 30 days, the contract is 30 days x 3 terms.
If you serve to the end, that incident moves one stage toward settling.
If you finish at the first stage, that incident settles.

#### Illegal labor at the underworld office

When you press "View Illegal Jobs", a window shows the list of underground jobs.
On the left of each card is a picture showing the job, and at its lower right is the chance of a danger for each term at your current ability scores (danger level 2 is orange, 3 is red).
There are 4 pictures for each kind of job, and one is chosen each time you open the list.
The picture of the job you took is shown in the header of the strip throughout the contract.
The header shows the name and tenure of the employer at the office and the length of one term.
The card shows the pay for one term and the total for all the terms (no bonus is added).

| Job | Danger level | Pay | Danger likely to happen | Ability scores that reduce the danger |
| --- | --- | --- | --- | --- |
| Courier (`荷運び`) | 1 | 2x | Crackdown | DEX, CON |
| Lookout (`見張り`) | 1 | 2x | Retaliation | WIS, CON |
| Debt collection (`取り立て`) | 2 | 3x | Retaliation | STR, CHA |
| Inside informant (`内通`) | 2 | 3x | Betrayal | INT, CHA |
| Break-in guide (`侵入の手引き`) | 3 | 4x | Crackdown | DEX, WIS |

Pay is a multiple of the Town Office pay for the same term length.
Pay does not change with ability scores.
As in the unmodded game, once you take a job you cannot quit partway.

On each term, a danger may occur.
The chance, per 90-day term, is 10% at danger level 1, 18% at 2 and 28% at 3 (when the ability score is 11).
The higher the average of that job's two ability scores, the lower it gets, and at 30 it is 40% of that.
Below 11 it goes up (up to 1.3x).
The list shows the chance at your current ability scores.

When a danger occurs, choices to avoid it appear.
The base chance of success of the roll, with an ability score of 11, is 60% at danger level 1, 50% at 2 and 40% at 3, and it rises 3% for each ability score point.

| Danger | Choice | When it goes well |
| --- | --- | --- |
| Crackdown | Escape out the back (DEX) | You get the pay and tenure rises a little |
| | Blend into the crowd (WIS; base +10%) | Pay is halved |
| | Bribe them (pay one term's pay from your money, rolled with CHA; appears only when you can pay) | You get the pay. Even if they do not let you off, the amount you paid is not returned |
| Retaliation | Fight them off (STR) | You get the pay and tenure rises a little |
| | Settle with this term's earnings (no roll) | You do not get that term's pay, but nothing more is taken |
| | Go into hiding (DEX; base +5%) | You get the pay |
| Betrayal | Get ahead of them (WIS) | You are not sold out, and tenure rises |
| | Confront them (CHA; base -5%) | You are not sold out, and tenure rises |
| | Get out now (no roll) | You keep your earnings so far, and your lawfulness does not drop, but the job ends there |

If you could not avoid it, you take the following loss.

| Danger | What happens |
| --- | --- |
| Crackdown | You do not get that term's pay. Your lawfulness in that land drops by 2 for each danger level |
| Retaliation | You do not get that term's pay. In addition, 2 terms' worth of pay is taken from you |
| Betrayal | You lose what you earned so far in this contract, your lawfulness in that land drops by 1, and the job is cut off |

On a term where no danger occurred, an illegal labor incident happens with the same chance as at the Town Office (30% per term).
There are 8: an invitation to skim from what you were entrusted with, an urgent extra job, cleaning up after a partner's blunder, hush money, a stranger's request, a threat from another source, someone selling information on the officials' movements, and the employer's offer of a bonus. The results affect pay, tenure, the employer's affinity and lawfulness.

Each office also has its own tenure.
With each rank up, the chance of danger falls by 10% each (0.7x at Master), and Break-in guide appears in the list from "Journeyman" (`一人前`).

While the town is in trouble, pay for underground jobs is 1.3x.
If you serve an underground job to the end during that time, that trouble moves one stage toward getting worse.

#### The contract strip

During a contract, a strip appears over the background.
The strip fits between the rows of choice buttons on the left and right, and does not overlap the buttons.

```text
[Face] Delivery hand at Silver Gray Tools  Long contract 6 terms, 40 days each                       Earned 1,029G
     Employer: Shopkeeper Mira  Tenure: Apprentice (350 days to promotion)   3 left  2,572G at full term (incl. bonus)
┌Term 1 343G┐┌Term 2 343G┐┌Term 3 343G┐┌Term 4 343G┐┌Term 5 343G┐┌Term 6 343G┐
│           ││ Incident  ││           ││ Next term ││           ││ Full +514G│
└───────────┘└───────────┘└───────────┘└───────────┘└───────────┘└───────────┘
```

- A finished term shows the amount received on that term and a mark for the result (the amount increased or decreased by an incident, "Got an item" (`品をもらった`), and for illegal labor "Safe" (`無事`), "Crackdown avoided", "Retaliation settled" (`仕返し 収めた`), "Withdrew" (`手を引いた`), "Crackdown", "Retaliation" and "Betrayal")
- The next term has a green frame, and a red frame for illegal labor, and shows that term's chance of danger and the danger likely to happen
- For a Town Office contract, the last term shows the amount of the completion bonus
- For a contract with so many terms that they do not fit in the strip, the terms become thin cells with the term number overlaid above the amount, and if they still do not fit, only the terms before and after the current one and the last term are shown (how many appear depends on the window width and the number of digits in the amounts)

#### When you finish

When you serve a contract to the end, the employer's portrait appears in the same form as in a conversation and says a word to you.
The AI writes that word from the employer's personality and what happened while you worked (the LLM is called once).
For a contract in which your tenure rank went up, the strip shows "Tenure up" (`勤続が上がった`) with the pay multiplier and discount of the new rank.
When you press "You did it!" (`やった`), the portrait steps back and you return to the choices at the Town Office (or underworld office).

- Day laborer work and emergency work have no employer, so this scene is not shown
- For an employer whose portrait has not been drawn yet (for example, someone you have never talked to), only the word is shown

#### Settings

You change the settings on the "Numbers and estimates" screen (`数の設定と試算`).
On the left, you enter the numbers as tables (short and long contracts, the 4 tenure ranks, danger levels 1 to 3).
On the right, estimates for those settings appear.
When you move the sliders for the highest quest difficulty, the record in this town, the average ability score and tenure, the pay for one term at the Town Office and its breakdown, the earnings of a contract, the comparison between unmodded labor and one quest, and the pay and chance of danger for each danger level of illegal labor change.
When you change a number on the left, the estimates on the right change on the spot, even before you save.
When you click into a field, the explanation and default of that item appear below.
With the "Period templates" (`期間のひな形`) buttons, you can fill in either the same terms as the unmodded game (3 months x 4 terms / 8 terms), or 1-month steps (1 month x 3 terms / 6 terms).
The amounts in the estimates are guides taken from a table in which the game's pay and rewards were measured at difficulties 0 to 76.

The main settings are as follows.

| Setting | Default | Meaning |
| --- | --- | --- |
| Days per work term at the office (`役場の「働く」1回の長さ（日）`) | 90 | The length up to age 29. The unmodded game is 90 (3 months). Pay is proportional to the length |
| Terms in the short contract / Terms in the long contract (`短い契約の回数 / 長い契約の回数`) | 4 / 8 | The unmodded game is 12 months and 24 months up to age 29 |
| Days per term of illegal labor / Terms of illegal labor (`闇労働の1回の長さ（日） / 回数`) | 90 / 3 | The unmodded game is 3 months x 3 terms |
| Pay as a share of a quest reward (%) (`依頼の報酬に対する賃金の割合（%）`) | 20 | Makes the base pay for 90 days this share of the reward of one quest of the same difficulty. It does not fall below the unmodded pay. At 0 it stays at the unmodded pay |
| Incident chance (%) (`出来事が起きる確率（%）`) | 30 | Per term. It does not depend on the length of one term. For illegal labor, only on terms where no danger occurred. At 0 none happen |
| Top pay rate from ability scores (%) (`能力値による賃金の上限（%）`) | 200 | The pay when the average of the ability scores that apply is 30. At 100, ability scores have no effect |
| Age rule (`年齢の決まり`) | ON | From age 30, a term gets longer every 5 years, and you are turned away from age 55 at the Town Office and 50 at the underworld office. The ages at the boundaries can also be changed |
| Labour record in each town (`街ごとの労働の実績`) | ON | Each time you finish a contract, the base pay in that town goes up. The amounts of increase (short contract 2, long contract 5) and the cap (60) can also be changed |
| Seniority with each employer (`雇い主ごとの勤続`) | ON | When OFF, tenure is not counted, and neither pay nor danger changes with tenure |
| Discount at the shop you worked for (`働いた店での値引き`) | ON | A discount on the buy price according to the tenure rank |
| Link with town events (`街の出来事との連動`) | ON | Works only when the town incidents MOD is installed |
| Illegal labor pay at danger 1 / danger 3 (%) (`闇労働の賃金・危険度1 / 危険度3（%）`) | 200 / 400 | Danger level 2 is in between |
| How often illegal labour goes wrong (%) (`闇労働の危険の起きやすさ（%）`) | 100 | Multiplies the chance of a danger. At 0 none happen |
| Base chance to avoid a risk (%) (`危険を避ける判定の基準（%）`) | 60 / 50 / 40 | Danger level 1 / 2 / 3, with an ability score of 11 |
| Show the job list in a window (`募集をウィンドウで出す`) | ON | When OFF, you choose the job and the contract length with choice buttons |
| Show contract progress as a strip (`契約の進みを帯で出す`) | ON | The strip during a contract |
| The employer appears when you finish (`務め終えたとき雇い主が出てくる`) | ON | The scene with the portrait and a word |
| The AI writes the employer's word (`雇い主の一言を AI が書く`) | ON | When OFF, it is a fixed word and the LLM is not called |

If you want to play with 1 term as 1 month, set the length to 30 and the number of terms to 3 and 6, and the contracts become 3 months and 6 months.

Every period and number that appears in this document can be changed in the settings.

| Group | Numbers you can change (default) |
| --- | --- |
| List | Number of facility jobs listed (3), interval at which the lineup rotates (30 days) |
| Completion | Bonus (short contract 12.5%, long contract 25%), affinity gained (3, 6) |
| Quit early | Tenure lost (240 days), days it stays off the list (180 days) |
| Tenure | Days to reach each rank (480, 1,440, 2,880), pay (125%, 150%, 200%), discount (5%, 10%, 15%) |
| Ability scores and rolls | Floor of pay when ability scores are low (80%), success chance gained per ability score point in a roll (3%) |
| Good incidents | Pay gained per stage (10%), cap (130%), pay at a collapsed stage (70%) |
| Emergency work | Pay (150%), length of one term (30 days), number of terms (3), number of stages moved toward settling when you finish (1) |
| Illegal labor | Chance for each danger level (10%, 18%, 28%), pay while the town is in trouble (130%), number of stages moved toward getting worse when you finish (1) |
| Results of danger | Lawfulness lost in a crackdown (2 per danger level), lawfulness lost in a betrayal (1) and tenure lost (90 days), amount taken in retaliation (2 terms' pay) |
| Items and money | Cap on the buy price of an item made from the lineup (2 times one term's pay), token of thanks instead of an item (20%), amount slipped to the guard (100% of one term's pay) |

#### What remains in the game

- A contract in progress and tenure with each employer are recorded in `state\labor_overhaul\`, for each pair of world and protagonist
- Each time a contract ends, one line "Labor record" (`労働の記録`) is added to the protagonist's life record (the same form as unmodded labor)
- The record of a contract in progress also keeps the amount and result of each term (used for the strip and the employer's word; it is erased when the contract ends)
- If you remove the MOD, "Browse jobs" and "View Illegal Jobs" go back to the unmodded labor. The money you earned, the lawfulness that dropped and the affinity that rose remain
- If you remove the MOD in the middle of a contract, that contract is treated as if it never existed (the pay up to that point has been paid)

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| No facility jobs appear in the list and only day laborer work appears | There is no facility with an owner in that town, or only employers you quit on remain (they return after 180 days) |
| Pressing "Browse jobs" shows the unmodded screen | See whether lines are increasing in `out\labor_overhaul.log`. If they are not, the MOD is not loaded |
| The work screen closed and you returned to the Town Office choices | Press "Back to work" (`仕事に戻る`) in the Town Office (underworld office) choices to continue working from where you were |
| Emergency work does not appear | It appears only while the town incidents MOD is installed and a trouble is happening in that town. It does not appear for good incidents |
| The face field on a card says "Not met" (`未対面`) | That employer's portrait has not been drawn yet. It is drawn once you talk to them |
| The employer's word is always the same | There was no reply from the AI, or the setting "The AI writes the employer's word" is OFF. The reply remains in the `mod_labor_finish_line` line of `out\labor_overhaul.log` |

#### LLM usage

- With the MOD enabled: 1 request (roughly 2,000 tokens) each time you receive a thank-you gift at a facility that sells nothing
- Setting "The AI writes the employer's word": 1 request (roughly 600 tokens) each time you finish a contract

### `350_body_augmentation`: Body augmentation: build materials into your body

At a medical facility, you build items from your inventory that are suited to the body into your body.
The augmentations you build in affect your ability scores and battle, and you can check them at any time from the MOD button at the lower left of the screen.
Only the protagonist is a target.

#### Flow

1. Collect materials and parts usable on the body from shops, loot and crafting
2. When you press "Body Augmentation" (`人体改造`) at a medical facility, the screen opens and the doctor appraises your inventory (one LLM request per 10 items. There is no fee)
3. Only the items that suit the body are lined up under "Candidates" (`持ち物の候補`) in the lower row (items you are wearing are not listed)
4. When you choose an item, it shows the part it goes into, the name of the augmentation, the ability scores that rise, the costs, the fee, the days in hospital and the chance of failure
5. When you press "Undergo procedure" (`施術を受ける`), you pay the fee, the calendar advances by the days in hospital, and the item goes into your body

What suits the body is items that can be used as a part of the body, such as parts of living creatures, materials that become tissue, stones and crystals that can be implanted, and liquids that go into the body, along with parts made to be attached to the body.
Items finished for another use, such as accessories, tools, weapons, books and food, do not suit it.
For the materials of such items, make them into parts such as prosthetic arms by crafting, and then bring them in.
Below the candidates field, the number of items being appraised and the number that are unsuitable are shown.

An item with the same name and description gets the same result from then on, without appraisal.
When you open the screen only to look, no appraisal is requested.

#### Parts and slots

The parts are the same 6 as for injuries (head, arms, legs, mind, body, organs), and each part holds one.
To put something in a part that is full, remove what is there first.

#### Amount of effects

The ability scores that rise are two, a main and a sub, and the amounts are decided by the item's rarity and the method of the procedure (main / sub).

| Procedure | common | rare | magical | epic | legendary | mythic |
|---|---|---|---|---|---|---|
| Legal | +1 / none | +1 / +1 | +2 / +1 | +2 / +2 | +3 / +2 | +3 / +3 |
| Overlimit (`限界施術`) | +2 / +1 | +2 / +2 | +3 / +2 | +3 / +3 | +4 / +3 | +4 / +4 |
| Restricted item (`禁制のアイテム`) | +2 / +2 | +3 / +2 | +3 / +3 | +4 / +3 | +4 / +4 | +4 / +4 |

- The doctor chooses the ability scores that rise from among the 6 ability scores, based on how the item is made. Even for the same part, the ability scores that rise differ by item
- A material that has not been worked on (Raw) has its amount lowered by one tier in a legal procedure, and it fails more easily

#### Costs

There are two kinds of costs.
A legal augmentation carries one or the other, and an illegal augmentation (overlimit or restricted item) carries both.
Which one a legal augmentation carries is decided by the appraisal, and it is shown on the screen before the procedure.

The ability score cost lowers one ability score.
The doctor chooses the ability score that is lowered, based on how the item is made, and it is never the same as the one that rises.
The amount is decided randomly at the procedure, and the appraisal shows it as a range.

| Procedure | common to magical | epic and above |
|---|---|---|
| Legal | 0 to −1 | −1 to −2 |
| Illegal | −1 to −3 | −2 to −4 |

For the battle cost, the doctor chooses the one of the following 4 that suits the item.

| Cost | Content | Legal | Illegal, common to magical | Illegal, epic and above |
|---|---|---|---|---|
| Fragile (`脆さ`) | Damage taken increases | 5% | 10% | 15% |
| Falter (`隙`) | Your attack may miss | 2% | 3% | 5% |
| Slow Mend (`回復阻害`) | Healing received decreases | 15% | 30% | 45% |
| Backlash (`反動`) | You lose a share of max HP after battle | 5% | 10% | 15% |

The costs of multiple augmentations add together (Falter stops at 20%, Backlash at 50% and Fragile at 100%).
With Falter, when the hand misses, that hand's whole attack whiffs.

A special effect that opposes the cost is not attached to the same augmentation.
Fragile opposes Ward, Last Stand and Sync, and Slow Mend opposes Regen and Lifesteal, and when it would be such a pair, the cost is changed to Backlash.
Ward and Fragile that come from different parts cancel each other out, and only the difference remains on the larger side.

#### Special effects

An item of epic or above carries one special effect (the rarity that carries one can be changed in the settings).
The doctor chooses from the candidates for each part the one that suits the item.

| Part | Candidates |
|---|---|
| Head | Critical, Resist, Painblock, Sync |
| Arms | Pierce, Lifesteal, Venom, Sync |
| Legs | Nimble, Last Stand, Sync |
| Body | Ward, Thorns, Self-repair, Sync |
| Organs | Regen, Endure, Self-repair, Sync |
| Mind | Resist, Painblock, Sync |

- Critical (`会心`): a hit may land one tier stronger
- Lifesteal (`吸収`): heals a share of the damage dealt
- Pierce (`貫通`): reduces the enemy's defense
- Venom (`毒`): may poison the enemy you hit (cuts 4% of max HP each turn)
- Nimble (`軽業`): may dodge an enemy's blow
- Resist (`耐性`): may block status ailments
- Ward (`軽減`): damage taken is reduced
- Last Stand (`火事場`): while HP is at or below 30%, damage taken is reduced
- Thorns (`棘`): returns a share of the damage taken to the attacker
- Regen (`再生`): heals a share of max HP every turn
- Endure (`不屈`): may survive a fatal blow with 1 HP (once per battle)
- Painblock (`痛覚遮断`): restores 50 to 100% of the ability scores lowered by injuries (the injuries themselves remain).
  Because you do not feel pain, for each cycle the injury of a part that is Injured (injury 10 or more) increases by 1 (Wounds reopen)
- Sync (`同調`): for each part that has an augmentation, damage taken is reduced by 1 to 3%. When all 6 parts are filled, all ability scores get +1
- Self-repair (`自己修復`): for each cycle, the injuries of all parts recover by 1 to 2 (it does not work on injuries that treatment cannot heal)

#### Cycles

Erosion, Wounds reopen and Self-repair move injuries in cycles of 10 days.
The cycle is counted for each augmentation, from the day it was built in.
When you finish a quest, 5 cycles advance on the spot, whether you succeeded or failed (because the date does not advance during a quest).
Per quest, Erosion is +5 to +10, Wounds reopen is +5, and Self-repair is −5 to −10.
A quest whose end moves you to another land advances by the days of the travel, so the 5 cycles are not added.
Within the same cycle, they act in the order Erosion, Wounds reopen, Self-repair.

#### A lost part

A part with injury of 100 or more cannot be healed by treatment.
When a procedure at a medical facility is applied to that part, the injury returns to 0.
Even if you remove the augmentation later, the part stays healed.

#### Fee, hospital stay and failure

- The fee is 200 x the rarity multiplier (1, 2, 3, 5, 8, 12) + the item's value x 20
- The hospital stay is 7 days for common up to 45 days for mythic
- The chance of failure is 3% for a surgical part, 8% for a processed item and 15% for a raw item, plus 0 to 6% by rarity.
  It falls 0.5% for each point the average of CON and WIS is above 11, and rises if it is lower (it does not fall below 1%)
- On failure, that part takes injury +30, and you lose the item.
  Ability scores drop according to the injured part (arms: STR and DEX, legs: CON and DEX, body: STR and CON, head: INT and CHA, organs: CON, mind: INT and WIS).
  The injury can be healed at a medical facility, but once the total reaches 100 or more it cannot be healed by treatment

#### Removal

On the screen at a medical facility or the underworld office, choose the augmentation on a part's card and press "Remove" (`取り外す`).
The fee and days are half of the procedure.
The removed item returns to your inventory (you can also set it not to return in the settings).
When returning the item, you cannot remove it if there is no room in your inventory.

#### Illegal augmentations

Whether something is illegal is decided by the item and the method of the procedure.
It is not decided by the place.

- Restricted item: an item that is dangerous in itself, such as military weapons and combat parts, products of forbidden arts, curses, parasites and strong poisons.
  Whether it is restricted is decided by the appraisal, and the candidate's card shows "Restricted" (`禁制`). It cannot be handled at a medical facility
- Overlimit procedure: builds in a regular item with the safety limit removed

You can undergo them on the same screen from "Illegal Augmentation" (`違法の改造`) at the underworld office.
At the underworld office, when you choose a regular item, two buttons, "Standard" (`通常施術`) and "Overlimit" (`限界施術`), are lined up, and you undergo whichever you press.
A standard procedure is a legal augmentation even when undergone at the underworld office, and the amounts, fee, days and chance of failure are the same as at a medical facility.
A restricted item does not let you choose the method.

An illegal augmentation brings the following.

- The amounts are higher (the table above). They do not go down even for a raw item
- One special effect is attached, regardless of rarity
- Arms and legs get "Rampage" (`暴走`). It gives Critical 25 to 50%, and every time you defeat an enemy, that part's injury increases by 1
- Other parts get "Erosion" (`侵食`). The ability score that rises increases by a further 1 to 2, and for each cycle that part's injury increases by 1 to 2
- The injury that increases through Rampage, Erosion and Wounds reopen stops at 99 (it can be healed by treatment). Even if you remove it, the accumulated injury remains
- Both the ability score cost and the battle cost are attached, and they are heavier than legal ones (the table above)
- The hospital stay is 2 to 6 days, and the fee is 1.5 times the legal one
- The chance of failure is 30% (it falls with CON and WIS, but not below 10%). On failure that part takes injury +60, and you lose the item
- You can stack a second one on a part that already has an augmentation. The chance of failure goes up by 15%, and on failure the earlier augmentation also breaks

If you receive treatment, a procedure or a removal at a medical facility while you have an illegal augmentation, the doctor notices and reports it.
It is the same when you remove a legal augmentation while another part has an illegal one.
Each time, your lawfulness in that land drops by 15 (it is 10 normally, and below 0 you are wanted).
If you remove it at the underworld office, it is not discovered.
It is also not discovered when you were refused treatment because you lacked the money.

#### Screen

Open it from "Body Augmentation" in the list of MOD buttons at the lower left of the screen.
Outside a facility it is view only, and you can install and remove only at a medical facility and the underworld office.

- The figure in the center distinguishes by color the parts with an augmentation, the parts with an illegal augmentation and the parts with an injury. When you choose a candidate, the part it goes into is outlined in white
- The item images (candidates, built-in augmentations and the details field) are outlined in the rarity color, the same as in the game's inventory. A restricted item has a red frame over that (the chosen candidate has a light blue frame)
- The name of an installed illegal augmentation (overlimit or restricted) is shown in red
- Inside the procedure button are the success rate, the fee and days in hospital, and the injury on failure (the Remove button shows the fee and days). Money and location are shown next to the screen's title
- The cards on the left and right are the augmentations for each part. When you choose one, details appear below. A card's effects are limited to two lines, and the rest becomes "…". In a narrow window such as 4:3, a card shows only the name. When you hover over it, the explanation of the augmentation, all the effects and costs, and the name and description of the original item appear in a window
- Next to a part name on a card is shown when the injury moves and by how much (for Erosion, Wounds reopen and Self-repair, the days until the next cycle and the amount for one quest; for Rampage, per enemy defeated). A part with an injury shows Injured on the right
- When you hover over a candidate, the name, description, effects and costs of the augmentation, and the name and description of the original item, appear in a window, in the same order as the details field below
- The lower right is the total effects of all the augmentations (Rampage, Erosion and Wounds reopen are shown on the cards, so they do not appear here)

#### Look

There are 3 looks: mechanical, magical and neutral.
When you first open the screen in that world, the LLM chooses from the world's overview, and also decides the screen's title and the word for illegal (once per world).
The chosen look and words can be decided again with "Look" (`見た目の種類`), the screen's title and the word for illegal in the settings, and can be changed for each world with the bundled "Per World" settings.

#### The medical facility's shelves

If a shop lineup MOD (`340_shop_lineup` or `312_shop_restock`) is installed, when the medical facility's lineup is made, a request is made to also put out a few materials and parts for building into the body.
If neither is installed, the shelves do not change.
The request is not made for shelves made by the world's bulk generation (because the look of that world has not been decided yet).

#### Conversation with a facility owner

The owners of the medical facility and the underworld office know that they take on procedures and removals at their own facility.
The owner of the medical facility does not handle illegal augmentations and thinks they would report them if they found one (they do not report when the drop in lawfulness is set to 0).
The owner of the underworld office takes on illegal augmentations too, and thinks they would not report to the officials.
If you ask for a procedure, they do not perform it in the conversation, and instead direct you to apply from the buttons at the owner's facility.
You are recognized as the owner only at that owner's facility in the land where you currently are.

#### Settings

You can change the fee, days, chance of failure, drop in lawfulness, whether removed items are returned, and whether to have the medical facility's shelves stocked.
The per-world settings are in `state\body_augmentation\<世界>.json` (`<world>`) (only the items that differ from the all-worlds settings).

#### Saved data

- Installed augmentations: `state\body_augmentation_play\<世界>×<主人公>.json` (`<world>×<protagonist>`)
- Appraisals and the world setting judgment: `state\body_augmentation_world\<世界>.json` (`<world>`)

The augmentations themselves are not written to the save.
Each time of a procedure, failure or removal, one line `〈施術の記録〉` (a procedure record) is left in the life record.
To erase all the augmentations, delete that playthrough's file.

#### LLM usage

- With the MOD enabled: 1 request (roughly 5,500 tokens) for every 10 items appraised
- Setting "Look": 1 request (roughly 2,000 tokens) once per world, with Automatic

### `351_blacksmith_overhaul`: Blacksmith overhaul

"Upgrade Gear" (`装備の強化を`) in a conversation with the blacksmith's owner opens the "Forge" (`鍛冶場`) screen instead of the unmodded upgrade screen.
The same screen opens when you ask for an upgrade in the conversation and the owner agrees.

| Panel | Content |
| --- | --- |
| Left | A grid of your inventory. When you press an item, its name, count and description appear below. An item with a "Material" tag at its upper left is a material. Items that can be placed neither on the anvil nor in the material tray are shown dark |
| Center | The anvil on which you place the item, the material tray on its left, and the upgrade level on its right. Below, the 3 ways to forge and the range of the result |
| Right | The blacksmith owner (skill, specialty, the highest level they can forge, next discount), the expected result, and the items forged at this shop |

When you carry a weapon or armor from your inventory to the anvil, it is placed there (the item on the anvil has a gold frame).
When you carry a material to the tray, it goes in (a material that has been put in has a light blue frame, both on the inventory side and in the tray).
When you carry an item on the anvil or in the tray out of it, it comes off.
While you are carrying something, the frames of the places where it can be placed glow.

The expected result shows the numbers of the way to forge that the mouse is over (when none is hovered, Normal is shown).
Numbers that go up are green, and numbers that go down are red.

When you press "Upgrade" (`強化する`), the strike strip appears.
The mark on the strip moves, so press anywhere on the screen (the "Strike" (`打つ`) button on the left also works) to stop it 3 times.
At the position where you stop it, the mark pauses for a moment, then starts moving again.
The closer to the center you stop it, the nearer to the top of the range the result lands.
If you choose "Let the smith strike" (`お任せで打つ`), the rest fall in the middle of the range.
When you press "Let the smith strike" at the right of the strip of ways to forge, Normal is finished by the smith, without showing the strip.
As long as you have not struck even once, you can go back to the forge with "Choose again" (`鍛え方を選び直す`) (the price is paid when you finish striking).
When you finish striking, the result and the smith's word appear.
With "Take it" (`受け取る`), you return to the conversation.

#### Ways to forge

| Way | Price | Range |
| --- | --- | --- |
| Careful (`丁寧に打つ`) | 1.5 times the base price | Only the top half of the range. Never weaker |
| Normal (`ふつうに打つ`) | The base price | The whole range. Never weaker |
| Bold (`攻めて打つ`) | The base price | Widens the range both up and down. It may end up lower than now (it does not go below 0) |

For an item whose present value is at the top of the range and would not rise even with Bold, Bold does not lower it either.
In this case "No room to grow" (`伸びしろが無い`) appears, and only Normal can be pressed (the number does not change, and only the level and the value rise).
For an item whose range with Careful comes out the same as Normal, Careful also cannot be pressed.

The base price uses the same formula as the unmodded upgrade (decided from the item's value).
The range of the result uses the same formula as the unmodded upgrade, and rises 4% for each upgrade level.

#### The smith

- Skill (★1 to 5) is decided by the smith's Lv. Up to ★3 can forge up to level 5, ★4 up to level 6, and ★5 up to level 7
- There is one kind of item the smith specializes in, and for items of that kind the top of the range goes up 5%. The specialty is decided the first time you meet
- At affinity 30, 60 and 100, the price drops 5%, 10% and 15%. Each time you forge, affinity rises by 2 (up to 100)

#### Materials

When you put a material in the tray, the bottom of the result range moves up (at most 30% of the range. The closer the material's value is to the item's value, the more it moves).
A material is used up when you forge.
From level 6, a material is required.

#### Settings

| Item | Default |
| --- | --- |
| Show the strikes (stop the moving mark) (`打ち込み（動く印を止める）を出す`) | On |
| Bonus per forged level (%) (`強化段階ごとの割増（%）`) | 4 |
| Top of the range for the smith's speciality (%) (`主の得意な品の、幅の上端の割増（%）`) | 5 |
| Price of careful forging (% of the normal price) (`丁寧に打つ値段（素の値段に対する %）`) | 150 |
| How far bold forging widens the range (%) (`攻めて打つときに幅を上下へ広げる割合（%）`) | 25 |
| Most the material lifts the bottom (% of the range) (`素材で下限を押し上げる割合の上限（幅に対する %）`) | 30 |
| Level from which a material is required (`素材が要る段`) | 6 |
| Affinity gained with the smith per forging (`鍛えるたびに上がる主の好感度`) | 2 |
| Let the LLM choose the smith's speciality (`主の得意を LLM に選ばせる`) | On |
| Let the LLM write the smith's line (`仕上がりの主の一言を LLM に書かせる`) | On |

#### Known quirks

- The +n mark on an item's picture appears only inside the Forge screen. It does not appear on the game's own screens such as the inventory screen
- An item put in the equipment slots (`333_equipment_slots`) does not appear in the inventory grid, so take it off when you want to forge it
- When the window is wider than 16:9 and the screen does not fit, scroll the middle panel and the description on the left with the mouse wheel or the scroll bar. Dragging the contents does not scroll them (it moves items on the bench or the material tray)

#### LLM usage

- Setting "Let the LLM choose the smith's speciality": 1 request (roughly 500 tokens) per smith
- Setting "Let the LLM write the smith's line": 1 request (roughly 500 tokens) each time you finish forging an item

### `352_craft_overhaul`: Craft overhaul

The crafting icon opens the "Workbench" (`作業台`) screen instead of the game's crafting screen.

| Panel | Content |
| --- | --- |
| Left | A grid of your inventory, the details of the item you pressed, and the material level |
| Center | The placement areas (base, materials, tool), what you want to make, and the expected result |
| Right | The rows of ideas and the details of the chosen idea. After crafting, the crafted item and skill |

At the right of the heading are shown the protagonist's DEX, INT and the ★ of skill.
The arrows between the columns turn gold when you can move on to the next column.

#### How to place items

You drag an item from your inventory to a placement area and drop it.
While you drag, a gold frame appears on the areas where that item can be placed.
When you drag a placed item out of the area, it goes back.
An item you are wearing cannot be placed.

| Area | What goes in | When you craft |
| --- | --- | --- |
| Base | One item of any kind | It is used up. The idea inherits its name and type |
| Materials | Items of any kind, up to 4. As long as they fit in the area (4x4 cells) | They are used up |
| Tool | One tool | It is not used up. It raises the lower end of the expected result |

An item has the same size as in the inventory, and is placed on the cells where you release it.
You can drag a placed item to change its position within the same area.
In the materials area, you cannot place an item where it overlaps one already there.
If you place another item where the base already has one, they swap, and the earlier item returns to your inventory.

You can also combine materials with each other without placing a base.
If the placed items are only materials, the Steady idea becomes a new material.

#### Item details and the material level

When you hover over an item, the same details box as on the game's inventory screen appears to the right of the item.
When you press an item, its name, type, value and description remain in "Item details" (`品の詳細`) at the lower left.

The "Material level" (`素材のレベル`) is a number derived from the values of the placed base and materials, and it is the starting point for the item that will be made.
The item with the highest value counts as it is, and the other items add only 5% of their value.
For each item, the dark bar is the item's value and the green bar is the part that counts.
When you press an item that is not placed yet, the amount it would add when placed is shown in a gold row.

#### Ideas

When you press "Get ideas" (`案を出す`), ideas come out of the placed items and what you want to make (one LLM request).
If the average of DEX and INT is 12 or more, there are 3, and if it is lower, 2.

| Direction of the idea | Item | Rarity | Strength |
| --- | --- | --- | --- |
| Steady (`堅実`) | The same type as the base | Same as the base | A narrow range. It does not go below the material level |
| Standard (`標準`) | The same type as the base | The highest of the placed items | A range wider than Steady. It does not go below the material level |
| Bold (`大胆`) | The type may change | One above the highest of the placed items | Wide both up and down. It may go below the material level |

An idea's row shows the direction, the affinity mark, the type, the square in the rarity color, the name and the expected strength.
For an idea whose type differs from the placed items, the type is shown in gold.
When you press a row, below it appear the picture of the item, the bar of expected value, how it is made, what remains, and the description.
For weapons and armor, the expected attack and defense are also shown below the bar.
With "Craft this" (`これを作る`), the chosen idea is crafted.
The picture is the same as the one attached to the item that is made.

When you press "Get ideas" again with the same items and the same text, the same ideas as before come out.

#### How strength is decided

The value of the crafted item grows from the material level toward the "Ceiling" (`到達点`).
In the bar of expected value, the white line is the material level and the gold line is the ceiling.
The part of the bar below the material level turns red.

- The ceiling is decided by the protagonist's skill. It is higher the higher the average of DEX and INT, the higher the level, and the more ★ of skill. The upper limit is 76
- How far it grows is decided by the affinity between the idea and the materials. The affinity is attached to each placed item per idea as ◎, ○ or △
  - ◎ is the item whose character is brought out best by that idea. △ is the item whose character is brought out least
  - An idea in which ◎ is attached to the item with the highest value grows well
  - The affinity of the chosen idea is also shown at the upper right of the items in the areas
  - The affinity is decided by the combination of placed items. It does not change even if you change the text of what you want to make and get ideas again
- If only one item is placed, the affinity is ○
- Before ideas come out, the bar of expected value is the range from the worst affinity to the best
- If the material level is at or above the ceiling, it does not grow (only Bold swings by 2 up and down)
- What other items add to the material level stops at the ceiling. Even if you add an item to one whose value is higher than the ceiling, the value does not rise

The more a tool's value suits the material level, the more it raises the lower end of the range (the upper limit is 30% of the range).

#### Skill

The more you craft, the further your skill progresses and ★ increases (up to 5).
One ★ raises the ceiling by the same amount as the average of DEX and INT being 2 higher.
Even a protagonist with low DEX or INT can raise the ceiling by continuing to craft.

| ★ | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- |
| Counted times | 3 | 8 | 15 | 25 | 40 |

A time when an item of higher value than the material level was made counts as 1 time.
Other times count as 1 time per 3 times.
After crafting, the right panel shows the bar of progress toward the next ★, and the ★ of skill and the number of times remaining.
On a time when ★ went up, the bar fills in gold, and the numbers of the ceiling before and after are shown.

After crafting, the center panel keeps the bar of the chosen idea's expected result, and a white line, a triangle and a number are overlaid for the value that came out.
When you place the next item, it is replaced by the bar of expected result.

#### Settings

| Item | Default | Content |
| --- | --- | --- |
| Open the workbench from the crafting icon (`クラフトのアイコンで作業台を開く`) | On | When turned off, the game's crafting screen opens |
| Most a tool lifts the bottom of the range (% of the range) (`道具が見込みの下限を押し上げる割合の上限（幅に対する %）`) | 30 | % of the range |
| Rarity steps a bold idea gains (`大胆の案で上がるレア度の段`) | 1 | Counted from the highest rarity of the placed items |
| Average of dexterity and intelligence below which only two ideas come (`案が2つになる器用と知力の平均`) | 12 | When the average is lower than this number, no Bold idea comes out |

#### Known quirks

- While the game's crafting screen is open, or while another screen is open, the icon works as the game's own
- The crafted item is made at the game's generation entry point, so with a MOD that attaches skills to weapons, the chance used is that of other acquisition, not the crafting chance
- Skill is remembered for each pair of world and protagonist
- In a window that is narrow horizontally, the cells of the placement areas become smaller than the cells of the inventory

#### LLM usage

- Setting "Open the workbench from the crafting icon": 1 request (roughly 4,500 tokens; the game's own crafting takes about 2,000) each time you ask for ideas

### `353_unarmed_combat`: Unarmed combat expansion

In the unmodded game, when the protagonist attacks without a weapon, almost no damage comes out regardless of attack power.
With this MOD installed, a bare-handed attack becomes as strong as the attack power suggests, and grows with unarmed mastery, which rises the more you punch, and with the gauntlets you wear.
Attacks while holding a weapon do not change.

#### Bare-handed strength

A bare-handed attack uses the attack power plus the following two in place of the weapon's attack power.

| What is added | Amount |
| --- | --- |
| Unarmed mastery | 2 STR for each ★ |
| Gauntlets | 50% of the defense of the gauntlets you wear (can be changed in the settings) |

Bare-handed with neither mastery nor gauntlets, for a protagonist with STR around 16, is about 90% as strong as an ordinary weapon of the same difficulty.
The more you have trained STR, the stronger the fists, and if STR is far above the rest, they are stronger than an ordinary weapon.
The gauntlets' defense counts as it is for defense when you fight bare-handed too.

For magic used without a weapon, strength is decided by magic power.
Mastery and gauntlets are not added to magic.

#### Unarmed mastery

It counts once for each hand that attacks bare-handed, and ★ rises with the count.
After the hand on which ★ went up, "Your unarmed mastery rose to ★2." (`格闘の熟練が★2になった。`) appears.

| ★ | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- |
| Bare-handed attacks | 20 | 60 | 120 | 200 | 300 |

Mastery is recorded for each pair of world and protagonist.
If you remake the protagonist in the same world, mastery is counted again from 0.

#### Screen

When bare-handed, the part in the parentheses of `Atk:420(+0)` in the ability panel becomes the bare-handed value (with Lv 70, ★2 and no gauntlets, `Atk:420(+480)`).
When you hold a weapon, the part in the parentheses returns to the weapon's attack power.

When bare-handed, a line `Unarmed ★1(21/60)` (`格闘 ★1(21/60)`) appears in the skill box of the character sheet (the current ★, the number of bare-handed attacks, and the number needed for the next ★).
When you hover over the box, the amounts that mastery and gauntlets add to the bare-handed attack and the number of attacks to the next ★ appear.
It does not appear while you hold a weapon.
The line on the character sheet appears when you have `121_ui_character_sheet` installed.

The referee is told that the protagonist is fighting bare-handed and the ★ of mastery, and attacks struck with a weapon are described as punches and kicks. Other actions such as magic are described as entered.

#### Settings

| Setting | Meaning |
| --- | --- |
| Share of the gauntlets' defense added to bare-handed attacks (`籠手の防御力を素手の攻撃に足す割合`) | Default 50%. At 0, gauntlets do not affect the attack |
| Tell the referee you fight bare-handed (`審判に素手で戦っていることを伝える`) | Default on. When turned off, the extra line to the referee is not added |

#### Troubleshooting

| Symptom | What to do |
|---|---|
| The damage of a bare-handed attack does not change | See whether a `bare hand:` line appears in `out\unarmed_combat.log`. If it does not, a weapon remains among the items you are wearing |
| Mastery does not go up | See the count in the `blow:` lines of `out\unarmed_combat.log`. If there is a `the world is unknown` line, the world name could not be read and counting is not done |

### `354_rival_adventurer`: Rival adventurer

In the game without MODs, guild adventurers do nothing until you hire them.
With this MOD, once you have cleared a few quests, one adventurer appears as your rival and tries to clear quests on the board before you do.
At first the rival looks down on you, but their attitude softens as you beat them to quests or grow closer.
From time to time they propose a contest with a stake: "the first to clear 3 quests wins".
You can also choose rivals yourself, up to three. If you do nothing, there is only one.
When your crimes become known and pile up, the rival comes to stop you of their own will.

```text
[Clear a quest]
In a corner of the guild, the adventurer <name> is sizing up <you>. ... (arrival narration)
[Open the board]
The adventurer <name> seems to have set eyes on "<quest>" on the board.
  <quest> (<name> is after it, 25 days left)
                ↓ days pass (staying at an inn, traveling between towns)
[Open the board]
The notice for "<quest>" has been taken off the board. It seems <name> took care of it.
```

#### Rules

- Only one rival appears automatically per world and protagonist.
  The one closest to your Lv is chosen from the guild adventurers.
  If the town you are in has adventurers within 10 Lv of you, the choice is made from that town
- A rival appears when you clear a quest.
  Once you have cleared 2 quests (completed board quests), every further clear makes a draw at 50%.
  If it misses, the next clear draws again.
  If your rivals die or vanish from the world and none is left, the same draw picks someone else from the next clear on.
  Wins and losses, attitude, the record of the race and topics are emptied then, but quests the rival cleared do not return to the board (in the world they are already done).
  Rumors about those quests also stay, under the name of the one who cleared them
- An arrival narration is shown once when the rival appears.
  The LLM writes it only once (in the background, so the end of the quest does not wait), and it is shown when it is written and the screen is free.
  During a battle, a conversation or a quest, it is shown the next time you open the board.
  If the LLM is unavailable, does not answer, or runs away into an extremely long answer, a template narration is used
- The narration is based on the rival's background, personality, way of speaking and Lv, the world overview, and your reputation.
  For your reputation it uses the epithet from `317_reputation` if there is one, otherwise the achievements recorded in each place
- Along with the narration the LLM writes one sentence with the reason for the rivalry, which is given to the rival in conversations (so the rival knows of you even at the first meeting)
- The rival goes after one quest at a time (the same however many rivals you have; a rival in that town goes first).
  It is chosen from the quests of the town when you open the board and when days pass (if there is nothing to go after in that town when days pass, from the town where the rival is registered)
- The rival only goes after quests with a difficulty up to the rival's Lv + 10 (setting).
  Story quests, finished quests, the quest you are on, and quests `301_quest_from_conversation` made from a conversation are never taken (a quest you asked someone for is not snatched away).
  Road quests that move you when cleared (`307_area_move_dungeon`, `325_road_opening`) are not taken either
- Among the quests within reach, those with a difficulty close to your Lv are chosen first (within 5 of the closest one, so that you compete over quests you want)
- A quest the rival is after shows the name and the days left on the board
- If an urgent quest (one that gets worse when left alone, such as the trouble quests of `338_town_incidents`) is on a board, the rival goes for it first, wherever it is (only within reach; can be turned OFF in the settings).
  The list of incidents then says that the adventurer has started to deal with it, and that the adventurer resolved it
- If you clear the quest before the deadline (20 to 40 days later), you win
- When the deadline comes, the rival attempts it.
  The success rate depends on the gap between Lv and difficulty (60% when equal, 3% per Lv, kept within 10 to 95%)
  - Success: the quest disappears from the board and the rival gains 1 Lv
  - Failure: the quest stays and the rival rests for 30 days (going after nothing). If you turn this OFF in the settings, the rival always succeeds.
    If the rival goes after the same quest again after resting and clears it, the record of the failure is erased (the board does not report the failure, and the chance to clean up after them is gone)
- After a result, the rival goes after nothing for 10 days
- Days only pass by staying at an inn, traveling between towns and free actions.
  They do not pass during a quest, so nothing is taken while you are clearing the quest at hand.
  What matters is whether you clear it before you stay at an inn, or before you leave town
- While the rival is in your party, you do not compete with that person (the quest they were after is dropped)
- People you talk to in that town gossip for 90 days about a quest the rival cleared (added to the conversation context; not shown on screen)

#### Choosing a rival

On the "Choose a rival" screen you pick guild adventurers to add as rivals, or drop them.
There are two ways to open it.

- When you have no rival: "Rival Adventurers" in the list at the bottom left of the screen
- When you have a rival: open "Rival Adventurers" in the list at the bottom left, then "Choose a rival" at the bottom right

```text
[Choose a rival]
Closest level / By town / This town only
<faces, names, Lv and towns of adventurers> ...      <portrait, personality, way of speaking and chance to clear a quest of the chosen one>
                                    → Add as a rival / Add one for me
```

- Up to three.
  "Add one for me" uses the same criteria as the automatic arrival (closeness in Lv and the town you are in)
- To replace a rival, add the new one and drop the old one
- When you add someone, a scene where the named person accepts is shown in the story text.
  When you meet them at a guild afterwards, they speak to you about it
- Dropping someone keeps their attitude, record, reason for the rivalry and number of showdowns.
  Adding them again continues from there.
  Dropped people are not chosen by "Add one for me" or by the draw
- If you drop everyone, someone else may appear by the draw from the next quest you clear
- You cannot choose companions, the dead, or people away on a journey or resting
- When you cannot drop a rival:
  - The opponent of a contest cannot be dropped until the contest ends (others can still be added and dropped)
  - While your crimes are heavy enough for the rival to come and stop you, during that showdown, and while you have promised to atone, no one can be dropped

With two or more rivals, things work as follows.

| Situation | What happens |
|---|---|
| Screen | Everyone's face is lined up at the top left of the contest screen; press one to switch to that person |
| Attitude, record, number of showdowns | Separate for each person |
| Going after a quest with a deadline | One quest in total. A rival in that town goes first; if there is none, someone else does |
| Contest | One at a time in total. For 30 days (setting) after a result or after you decline, no one proposes another |
| The rival who comes to stop you | One at a time. Someone who already had a showdown with you comes first |

#### Contest with the Rival

```text
[Enter the guild]
<name> speaks to you → "Talk about the contest"
[Contest screen]
Stakes: if you win, <name>'s "<item>" / if you lose, <amount>   → Accept the contest
                ↓ clear quests, let days pass
You moved ahead in the contest with <name> (1 to 0).
<name> cleared "<quest>" (1 to 1).
                ↓
You won the contest with <name> (3 to 1). As promised, <name> handed you "<item>".
```

- The first to clear 3 quests (setting) wins.
  Any board quest counts as one, whatever the town and however easy.
  Story quests, and quests that never appear on the board (such as the back-room jobs of `336_crime_overhaul`), do not count
- The rival proposes it when you enter the guild of the town the rival is in.
  "Talk about the contest" appears in the conversation, and pressing it opens the contest screen.
  The screen also opens from "Rival Adventurers" in the list at the bottom left
- With the setting 'Show "Challenge a rival" at the guild' ON, it also opens from the guild choices (OFF by default).
  Pressing it lists the rivals' names, and the screen of the one you choose opens.
  The list has the rivals in that town and the opponent of a contest in progress
- You accept or decline on the screen.
  Declining costs nothing
- The rival makes one attempt each time you clear a quest and each time you stay at an inn.
  Days that pass in other ways, such as traveling between towns, give one attempt per 7 days.
  The days taken to return from a quest (`344_quest_return_days`) do not count, whether you finished it or gave it up
- The quest is chosen from the boards of the town you are in and the town where the contest was proposed.
  If nothing is left there, the rival takes work that is not on the board (escorts, watches and so on).
  The quest being attempted shows "<name> is on it" on the board
- The chance to clear is worked out with the same formula as the success rate at the deadline and kept within 40 to 75% (setting).
  It is shown on the screen
- If you clear the quest the rival is on first, that attempt of the rival is wasted
- If you keep clearing quests without letting days pass, you always get there first
- If you win, you receive the belonging the rival staked, and their attitude softens by one step
- If you lose, you pay the stake, and people in that town gossip for 90 days that you lost.
  The amount is 50% (setting) of the reward for a quest with a difficulty equal to your Lv.
  If you do not have enough, you pay what you have
- Dropping out partway is the same as losing
- The LLM writes the staked item and the challenge to fit the rival's background.
  If it is unavailable, the same amount of gold is staked instead of an item.
  If you received an item in an earlier contest, a different kind of item is chosen
- After a result or after you decline, no new contest is proposed for 30 days (setting)
- During a contest, the rival does not go after quests with a deadline.
  Outside contests they do so as usual
- If you make the rival a companion during a contest, the contest is called off (no win or loss)
- You cannot start a contest with a rival who is resting (after failing a quest or losing a showdown).
  A contest already proposed is withdrawn too, and proposed again after the rest

#### The rival's attitude

There are four stages, starting from "Scornful". It only goes up, never down.

| Stage | Text given to the rival in conversations (default) |
|---|---|
| 0 Scornful | Looks down on you as beneath them, and every other word is sarcasm or provocation |
| 1 Wary | Still competes in words, but has begun to acknowledge your skill, and the sarcasm has lost some of its sting |
| 2 Respectful | Regards you as an equal rival and competes with respect |
| 3 Admiring | Is thoroughly impressed by your ability, wants your approval more than to compete, and praises you at every turn |

There are four ways to move up.

- Getting there first: when you clear a quest the rival was after.
  One stage per win (setting).
  A line such as "the attitude has lost a little of its edge" is shown on the spot
- Contest: one stage when you win a contest with the rival
- Cleaning up: when you clear a quest the rival failed.
  Once per failure, one stage (can be turned OFF in the settings).
  A line saying that you cleared the quest in the rival's place and the line for the stage are shown on the spot
- Affinity: when the rival's affinity (the game's own value) rises.
  One stage per 30 (setting; 30 is the game's "interested" level and 60 its "feels like a companion" level).
  It is checked when you talk to the rival; it affects the conversation right away, and the line telling you is shown the next time you open the board

In the game, affinity hardly rises through conversation; it mainly rises when you clear quests together.
If you clear quests with the rival in your party, their attitude softens along with the affinity.

#### The rival speaks to you at the guild

When you enter the guild of the town where the rival is registered (or, if they are traveling with `326_npc_travel`, the place they are visiting), the rival speaks to you first if there is a topic.
It is the game's own conversation (started the same way as `300_event_facility_arrival`), and only the prompt for the opening line is changed to say that the rival spoke first and why.

| Topic | When it is added | Reason for speaking (default) |
|---|---|---|
| First meeting | The rival appeared | Appears as a competitor for the first time and comes to introduce themselves |
| Named by you | You added them for the first time with "Choose a rival" | Heard that you named them as a rival and comes to say they accept |
| Beat you to it | The rival cleared a quest | Comes to show off having cleared <quest> first |
| Beaten to it | You cleared the quest the rival was after | Was beaten to <quest> and speaks to you about it |
| Cleaned up after | You cleared a quest the rival failed | Had <quest>, which they failed, cleared by you and speaks to you about it |
| Proposing a contest | Enough days have passed since the last contest | Comes to propose a contest: the first to clear <number> quests wins |
| Lost or won a contest | A contest ended (gone when the next contest starts) | Speaks to you about the result |

- Each topic is used only once.
  First meeting and named by you come before the others, and the rest go from the newest.
  Apart from those two, up to 3 are kept per person (only the newer one of the same kind)
- When there is a topic, the chance that the rival speaks is 30% (can be changed in the settings; at 0 the rival never speaks first).
  A topic that was not used stays, and is rolled again the next time you enter the guild
- The rival does not speak until the arrival narration is written (otherwise the narration would come after the conversation, in the wrong order; the template is used if the LLM does not answer, so this never waits forever).
  If it is written but not yet shown, it is shown before the rival speaks
- A topic is used up once the conversation has started.
  If it could not start, it is used on the next arrival
- The tone of the conversation follows the text given to the rival (stage of attitude, reason for the rivalry, recent race for quests)
- The rival does not speak while they are in your party, during a battle, a conversation or a quest, or when you are not on the first screen of the facility (for example when a guard spotted you on arrival)
- If `300_event_facility_arrival` also tries to start a conversation on the same arrival, 300 gives way.
  Only one conversation starts

#### The rival who comes to stop you

When your crimes become known and pile up, the rival blocks your way as you arrive at a facility (when `336_crime_overhaul` is installed).

```text
<name>, having heard of your bad name, steps into your path.
                ↓ conversation with <name>
Accept the challenge / Promise to atone for your crimes / Give yourself up
```

- Crimes count if they are known (discovered or rumored) and not yet atoned for.
  The weights are petty 1, theft 3, sabotage 5, robbery 8 and killing 12, and the rival comes when the total reaches 15 (setting).
  Crimes nobody knows of never bring the rival.
  After a visit, only crimes committed later are counted.
  Even if the rival dies or is dropped and someone else takes over, crimes already dealt with are not counted
- Being hostile to a faction does not bring the rival
- The rival does not come during a contest, while in your party, or while resting
- The choices lead to the following

| Choice | What happens |
|---|---|
| Accept the challenge | A battle. If you win, the rival is not seen for 30 days (setting) (in the second showdown the rival dies) |
| Promise to atone for your crimes | The rival withdraws. If you commit no new crime for 30 days and clear your wanted status, your known crimes count as atoned for. If you break the promise, next time you can only fight |
| Give yourself up | You are handed over to the guards and put on trial |

- If you lose the first showdown, you are handed over to the guards and put on trial
- The second showdown is to the death however the first one went, and the only choice is "Accept the challenge (lose and you die)".
  If you lose, the rival finishes you off and the game is over.
  If you win, the rival dies.
  After that, the draw when you clear quests makes another adventurer your next rival
- Attacking the rival by free text during the conversation leads to the same showdown as choosing "Accept the challenge"
- Only showdowns with a result are counted; the ones you fled are not.
  They are counted for each rival separately, and the count continues if you drop someone and add them again
- Whether your companions fight with you, leave, or side with the rival follows "companion reactions" of `336_crime_overhaul`

The rival grows stronger as days pass.

- Their level and ability scores close in on yours, and the gap is gone in 120 days.
  Strengths and weaknesses stay the same.
  A rival stronger than you does not change
- When they grow, "Adventurers are saying that <name> has grown stronger. (Lv27 -> Lv33)" is shown (at most once in 30 days)
- In a showdown the remaining gap is closed too, and the rival comes with the same strength as you
- This stops while the rival is in your party

#### What the rival knows

When you talk to the rival, the following is added to the conversation context (not shown on screen).

- The reason for the rivalry (written on arrival)
- The text for the current stage of attitude
- Wins and losses (who cleared a quest first how many times)
- The last 3 results of the race (you finished the quest first, the protagonist beat you to it, you failed at it, or the protagonist finished it after you failed)
- The quest they are after and the days left.
  While resting after a failure, that instead
- The rules of the contest, both counts, the stakes, the quest being attempted, and the number of contests won and lost so far

Nothing is added in other situations (conversation summaries, judging actions during a conversation, hiring negotiations, battles).
The rivalry can still end up in a conversation summary as something the rival said (the added text itself does not).

#### What stays in the game

- The rival's Lv and ability scores stay in the save (both the character in play and the source data are raised).
  They do not go down when you remove the MOD
- Items you received and gold you paid in contests stay as they are
- Nothing is written to quests.
  Quests the rival cleared are only hidden by the records in `state\rival_adventurer\`, so they return to the board when you remove the MOD
- If you load a save older than the records (when you replaced the save file with an earlier one, or when the game crashed after the records were written and before the next save), the cleared quests, the quest the rival is after, failures, the record of the race and topics later than the date of the save are forgotten, along with the "next day to go after a quest" they decided.
  The number of wins and losses and the stage of attitude are not reverted.
  The record file changes only when the game next saves, so if you return to the original save without doing anything, the records are still there
- If you save with the board open, the text added to a quest name stays as the text of the buttons on that screen.
  It disappears when you open the board again, because the game rebuilds it

#### Overlap with other MODs

| MOD | What happens |
| --- | --- |
| `317_reputation` | Quests the rival cleared are not marked as completed, so they do not count toward your reputation. If you have an epithet, it is used in the arrival narration |
| `318_area_difficulty_growth` | The land does not grow when the rival clears a quest (only when you do) |
| `301_quest_from_conversation` | Quests made from a conversation are not taken |
| `336_crime_overhaul` | Writes the record of crimes. Without it, the rival never comes to stop you. Underworld jobs and the quest to escape from the execution ground are not taken |
| `338_town_incidents` | Trouble quests are taken first as urgent ones (see the rules above). When the rival clears one, that incident ends there |
| `326_npc_travel` | The rivalry goes on while the rival is traveling. The raised Lv shows in its list |
| `311_npc_profile_memory` / `317_reputation` / `321_area_chronicle` / `403_npc_social_memory` | They all add text to the conversation context, and work together |
| `337_conversation_affinity` | Affinity moves in conversations, so the "affinity" way to soften the attitude also works by talking. Talking to the rival only raises it up to the "Affinity ceiling from talk" (default 30, one stage of attitude). Talking alone gets you as far as "Wary" |

#### Settings

Change them on the MOD's own screen, opened with "Settings..." in the GUI.
There are eight tabs: Arrival, Rivalry, Contest, Showdown, Attitude, Approach and Texts hold the settings, and Status shows the record of the rival.
Texts have multi-line fields, with the variables you can use and a sample filled in with made-up names.
On the Status tab you choose a record (one per world and protagonist) and see the rival, attitude, reason for the rivalry, arrival narration, wins and losses, the quest they are after, rest, the recent race, and hidden quests.
"Delete Records" starts over from the draw (use it after closing the game; if you delete them while it is running, what the MOD remembers is written back at the next save).
"Pick another rival" is for when you do not like the current rival (also after closing the game).
It drops the current rival, puts them among the people the draw never chooses again, and the next time you load that world another adventurer is chosen right away without a draw (the arrival narration is written again).
Wins and losses, attitude and the record of the race go back to the start, and quests the rival cleared stay cleared.
It cannot be used with two or more rivals (add or drop them in the game under "Choose a rival").

| Setting | Default | Meaning |
| --- | --- | --- |
| Quests before a rival can appear | 2 | The draw starts once you have cleared this many quests |
| Chance a rival appears (%) | 50 | Drawn each time you clear a quest |
| Let the LLM write the entrance | ON | If OFF, the template narration and reason are used |
| The rival can fail | ON | If OFF, the rival always clears the quest at the deadline |
| Base success chance (%) | 60 | Success rate when Lv and difficulty are equal |
| Success chance per level (%) | 3 | |
| Days until the rival tries (min / max) | 20, 40 | |
| Days before the next mark | 10 | |
| Days the rival rests after failing | 30 | |
| How far above its level the rival aims | 10 | Up to a difficulty of the rival's Lv plus this |
| Go for urgent quests first | ON | If a quest that gets worse when left alone, such as a town incident, is posted, the rival goes for it first wherever it is. If OFF, only quests in the town you are in and the rival's home town are chosen from |
| Levels gained per cleared quest / Rival level cap | 1 / 99 | At 0 the level does not rise |
| The rival proposes contests | ON | If OFF, there are no contests (a contest already running goes on to the end) |
| Show "Challenge a rival" at the guild | OFF | Even if OFF, the contest screen opens from "Rival Adventurers" in the list at the bottom left |
| Quests needed to win a contest | 3 | 2 to 5. Applies from the next contest proposed |
| Days until the next contest | 30 | Days left between contests after a result or after you decline |
| Lowest / highest success rate during a contest (%) | 40, 75 | |
| Gold at stake (%) | 50 | Share of the reward for a quest with a difficulty equal to your Lv. At 0 you pay nothing when you lose |
| Let the LLM write the stake and the remarks | ON | If OFF, no item is staked and both sides stake gold. The remarks come from templates |
| The rival comes to stop your crimes | ON | If OFF, the rival never comes to stop you |
| Weight of crimes that brings the rival | 15 | Total of known crimes not yet atoned for (petty 1, theft 3, sabotage 5, robbery 8, killing 12) |
| Days a beaten rival is away | 30 | When you win the first showdown. During this time the rival is not seen and goes after no quests |
| The rival keeps up with you | ON | Even if OFF, the rival matches your strength in a showdown |
| Rival HP / Rival damage / Extra rival HP per companion in a showdown (%) | 125, 20, 75 | The damage is only used when `319_battle_tactics` is installed, in place of the value of 319 |
| Wins per softer stance | 1 | One stage per this many quests you clear first. At 0, wins do not move it |
| Cleaning up softens the rival | ON | One stage when you clear a quest the rival failed (once per failure) |
| Affinity per softer stance | 30 | One stage each time affinity passes this step. At 0, affinity is ignored |
| Affinity ceiling from talk | 30 | With a MOD that moves affinity in conversations, talking to the rival alone does not raise it above this. It does not affect decreases |
| Days the locals gossip | 90 | At 0 there is no gossip |
| Chance the rival speaks first at the guild (%) | 30 | When there is a topic. At 0 the rival never speaks first |
| Topics (first meeting, named by you, the rival took a quest, you beat the rival, you cleaned up after the rival) | | Goes into the prompt for the opening line. `{player}` and `{title}` are filled in |
| Templates (narration, reason, suffix, announcements, attitude texts, texts added to conversations) | | `{name}` `{player}` `{title}` `{days}` `{known}` and others are filled in |

#### Troubleshooting

| Symptom | What to do |
| --- | --- |
| No rival appears | The `draw:` lines in `out\rival_adventurer.log`. `waiting for` means you have not cleared enough quests, `missed` means the draw missed (it draws again at the next clear), and `no adventurer` means the list of adventurers is empty |
| The arrival narration does not show | The `intro:` and `mod_rival_adventurer_intro` lines in the same log. If the narration is written, it shows the next time you open the board |
| The rival goes after nothing | The `aim` lines in the same log. Either no quest is within reach (all are harder than Lv plus the range), or the rival is resting or waiting |
| The board has neither quests nor the button to search for quests | Check whether a `board: active quests` line is there. If it is not, this is a bug; please report it with the log |
| No contest is proposed | "The rival's next move" on the contest screen shows the town where the rival waits, or how many days are left. If they do not speak to you at that town's guild, see the `contest:` lines in the same log (if `ready` is there, the contest is prepared) |
| The staked item does not suit the rival, or you received gold instead of an item | The `mod_rival_adventurer_contest` line in the same log. If the answer cannot be read as an item, gold is staked |
| You want a taken quest back | Disable the MOD. Deleting the records (`state\rival_adventurer\`) starts everything over, including wins and losses |
| You do not like the rival | Add someone else under "Choose a rival" and drop the previous one |
| You cannot drop a rival | The opponent of a contest cannot be dropped until it ends. While your crimes bring the rival to stop you, no one can be dropped (you can after you atone or finish the showdown) |
| An adventurer who should be in the list does not show under "Choose a rival" | Companions, the dead, and people away on a journey or resting are not shown |
| No one appears after picking another rival | If all adventurers have been dropped, the log says `no adventurer is left to choose` and you stay without a rival. Name one under "Choose a rival" to bring them back |

#### LLM usage

- Setting "Let the LLM write the entrance": 1 request (roughly 1,500 tokens) per rival
- Setting "Let the LLM write the stake and the remarks": 1 request (roughly 2,000 tokens) per contest, and 1 (roughly 800) each time it moves
- Setting "Chance the rival speaks first at the guild (%)": one conversation (roughly 6,000 tokens) each time the rival speaks to you
- Setting "The rival comes to stop your crimes": extra requests for the talk and your companions' reactions per showdown (several thousand tokens in total)

### `355_trade_overhaul`: Trade overhaul

Pressing "Trade" in a shop opens the "Trade desk" screen instead of the game's trade screen.

| Panel | Content |
| --- | --- |
| Left | A grid of the shop's goods. Below it, the details of the item you selected. With nothing selected, the goods the shopkeeper wants and your regular-customer ★ |
| Center | The shopkeeper, the Buy tray, the Sell tray and the balance |
| Right | A grid of your belongings and the details of the item you selected |

#### Trading

Drag the shop's goods onto the "Buy" tray and your belongings onto the "Sell" tray.
Pressing an item twice in a row also puts it on the tray.
Drag an item off the tray, or press it twice in a row, to take it back.

"Balance" is the total of what you buy minus the total of what you sell.
If you pay, the amount is shown in red under "Pay"; if you receive, in green under "Receive".
Press the "Buy" button if you pay, or the "Sell" button if you receive, and everything on the trays changes hands at once.
Money from what you sell can pay for what you buy in the same trade.

You cannot sell items you are wearing or items you stole from this shop.
If you do not have enough money, or the items do not fit in your belongings or on the shop's shelf, the reason is shown in red and you cannot trade.
When the game puts out more goods than the shelf has cells, the ones that do not fit are shown in an extra column to the right of the grid.

#### Item details and how the price was made up

Press an item to see how its price was made up, below the description.
It shows by how many percent the local market, the shopkeeper's attitude, town incidents, traits and so on change the base price.
Changes in your favor are green, changes against you are red.
Press the same item again to clear the selection.

Hover over an item to see the same details box as on the game's inventory screen.

If `336_crime_overhaul` is installed, a "Steal" button also appears in the details of the shop's goods.

#### Haggling

Press "Haggle" and the area under the trays becomes the haggling panel.
The further right you move the slider, the better the amount is for you.
For each amount it shows the chance that the shopkeeper agrees, and what that chance is made of.
The color of the slider's track is also the chance: the greener, the more likely; the redder, the less likely.

| Factor | Effect |
| --- | --- |
| Charisma | The higher, the better |
| Affinity | High raises the chance, low lowers it |
| Shopkeeper's attitude | A friendly shopkeeper raises it, one who overcharges lowers it (`341_shopkeeper_attitude`) |
| Regular customer | 4% for each ★ |
| Refused | Lowers it by the number of refusals that day |
| Last words | Raised if your last words went down well, lowered if they gave offense. Lasts until you next say something |

If you write something to go with your offer, the LLM decides how well it goes down with this shopkeeper, given their personality and your relationship, and the chance moves by up to 15%.
You can also just name an amount without writing anything.

The shopkeeper answers in one of three ways.

- Agrees: your offer becomes the current amount. You can go on to make another offer
- Counters: your offer is turned down, but the amount comes down to somewhere in between. Counts as a refusal
- Refuses: the amount does not change. Counts as a refusal

Refusals are counted per shop and go back to 0 the next day.
After three refusals in a day, you cannot haggle there any more that day.
How many refusals you have left is shown at the top right of the haggling panel.
Even after being refused, you can always trade at the current amount.
If you change what is on the trays, the agreed amount goes back to the original.

#### Wanted goods

A shopkeeper looks for two kinds of goods that are not on the shop's shelf.
The LLM decides the kinds and the reasons from the shopkeeper and the circumstances of the place.
They change every 12 to 24 days.

The shop buys those kinds at the multiplier shown to the right.
If you have any, the frame in the left panel turns gold, and the items in your belongings also get a gold frame.
There is a limit to how many the shop takes; beyond that, the price is the usual one.

#### Specials

One of the shop's goods has a "Special" tag and is sold at a discount.
It changes every 10 days.
When the shop's goods are all replaced, a new one is chosen from the new goods.

#### Regular customers

You get 1 point for each day you trade, and 1 more for handing over wanted goods, and your ★ go up.

| ★ | Points | Added benefit |
| --- | --- | --- |
| 1 | 3 | Haggling works more often |
| 2 | 8 | Two specials |
| 3 | 16 | The multiplier for wanted goods goes up by 0.2 |

#### Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Open the trade desk from "Trade" | ON | OFF opens the game's trade screen. Wanted goods and specials stop too |
| Most a haggle can move the price | 25 | % of the total of the goods on the trays. 0 turns haggling off |
| Shopkeepers pay more for goods they want | ON | |
| Discount on the special | 30 | 0 turns specials off |

#### Known quirks

- Selling stolen goods, passing items to companions, the storage at home and your own shop keep the game's screen
- At the trade desk you cannot haggle through the game's text input
- In a shop you visit for the first time, the wanted goods are decided after the shelf is filled, so they appear a little late the first time you open it
- Points and wanted goods are kept for each pair of world and protagonist

#### LLM usage

- Setting "Most a haggle can move the price (%)": unless 0, 1 request (roughly 2,000 tokens) each time you haggle
- Setting "Shopkeepers pay more for goods they want": 1 request (roughly 1,500 tokens) per shop, each time its wanted goods are decided

### `356_quest_board`: Quest board overhaul

Opening the quest list at the guild shows the "Quest Board" screen instead of a list of choices.

| Panel | Content |
| --- | --- |
| Left | The posted quests: a picture of the destination, the title, the destination, the difficulty and the reward. Scrolls when there are more than four |
| Right | The details of the quest you selected, and "Take it" |

If `336_crime_overhaul` is installed, the board of underworld jobs at the underworld office uses the same screen.

#### Posted quests

Press a posted quest to show it in the right panel.

Quests with something special about them have a tag.

| Tag | Meaning |
| --- | --- |
| Main Story | A story quest of the world |
| Side Story | A chapter of the side story you are following (`359_side_stories`) |
| Town incident | Completing it settles an incident that is happening in the town (`338_town_incidents`) |
| (name) is after this | A quest another adventurer is about to do |
| Commission: (kind) | A quest a faction asked you for by name (`339_town_factions`) |
| Smuggling and so on | The kind of underworld job |
| (n) days left | Days until an underworld job or a commission is withdrawn |

Press the dotted frame with "+" to look for a new quest, as in the game.
The frame appears only when the game's choices include looking for a quest.

The board stays open while the game looks for one, and the frame changes to "Generating quest...".
When the new quest is ready, it takes the frame's place and its details appear in the right panel.
You can read the other quests in the meantime, but you cannot press "Take it".
Pressing × or outside the screen closes only the screen, and it opens again when the quest is ready.

#### Pictures of destinations

The posted quests and the right panel show a picture of the entrance of the destination.
Entrances without a picture yet are drawn one at a time while the board is open, starting with the quest you selected.
Until it is drawn, "Generating image..." is shown.
The picture is also used when you arrive at that place.

Each picture takes one request to the generative AI and one image generation.
When you leave the board or take a quest, the rest are not drawn.
While the game looks for a new quest, the next picture is not started.

"No image" means the picture could not be drawn, or that drawing is turned off in the settings.
If it could not be drawn, leaving the board and opening it again makes another attempt.

#### The selected quest

| Item | Content |
| --- | --- |
| Destination | The place you head for |
| Town incident | The name and stage of the incident, and what happens if it is left alone |
| Request | An outline of the quest |
| Client | Who is asking, followed by their words in quotation marks |
| Difficulty | The difficulty, how tough it is, and the difference from your level |
| Reward | The amount you receive on completion. For underworld jobs, after the multiplier |
| Stamina | How much it goes down on completion. With `142_balance_quest_stamina`, wounds from battle add to it |
| Lawfulness | How much it goes down when you complete an underworld job |
| Client / Opponent | The faction that made the request, and the faction it is aimed at |
| A faction's view of you | How much it drops if word gets out even though you had the evidence covered up (`339_town_factions`). The chance of a rumor is 50% by default, or 25% with an underworld adventurer in your party. For a commission, how much it moves on completion |
| Cover up the evidence | For underworld jobs, press to turn it on or off. When on, it is paid out of the reward and your lawfulness does not go down (`336_crime_overhaul`) |

How tough a quest is comes from its difficulty minus your level, and is only a guide.

| Toughness | Difference |
| --- | --- |
| Easy | Below -10 |
| Even | -10 to +10 |
| Tough | +11 to +20 |
| Deadly | +21 or above |

Press "Take it" and you set out on the quest right away.
When your stamina is at half or below, the game's own rule keeps the guild's board closed.

Press × or outside the screen to leave the board.

#### Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Open the quest list as a board | ON | OFF keeps the game's list of choices |
| Draw destination pictures on the board | ON | OFF shows pictures only for destinations whose entrance already has one |

#### LLM usage

- Setting "Draw destination pictures on the board": 1 request (roughly 1,000 tokens) per destination

### `357_world_map`: World map

Open the map with "World Map" in the mod list at the bottom left of the screen.
The map is made automatically, once per world.
You can also replace it with a picture of your own.

#### How to use

- The first time you open it, "Making the map…" is shown. You can close it while you wait. When the map is ready, it appears on the open screen
- Press a town to see its description, its recommended Lv, the route from where you are and the neighboring towns in the right panel. The route is also shown in gold on the map
- While you are at a quest's destination, your location is marked at the town that posted the quest
- Press "Remake" to choose how to remake the map in the right panel
  - Keep the towns in place: town pictures and positions stay the same, and the land and roads around them are drawn anew. The AI is not called. If the number of towns has changed, they are laid out anew
  - Remake everything: the AI chooses the town pictures again and a different map is drawn. The towns are also laid out anew
- A road opened later appears when you open the map again. It is drawn around the pictures of other towns. To fit the forests and houses to the road as well, redraw with "Keep the towns in place"
- Press "Style" to choose how the map is drawn in the right panel. The towns stay where they are and the AI is not called. The style is remembered for each world
- Press "World Map" again, or ×, to close it

When the AI cannot answer, the pictures are chosen from the words in the descriptions of the world and the towns.

#### Styles

| Name | Look |
|---|---|
| Illustrated | A map of pictures: towns, mountains, woods and rows of houses. This is the one shown first |
| Simple | A map without pictures of buildings. Colors and contour lines show the height of the land, small symbols show mountains and trees, and circles show towns |
| Hologram | A map seen from straight above, drawn in blue light on a grid of hexagons. Towns are block plans, laid out differently for castles, skyscrapers, harbors, ruins and so on |
| Engraving | The same pictures as Illustrated, as line art printed in one ink on old paper |
| Star chart | A map like the constellations of the night sky. Towns are stars and roads are golden lines |

A style takes a few seconds to draw the first time you choose it.
Styles you have drawn once are switched to right away.
"Remake" draws in the style you have chosen.

#### Using your own picture

1. Press "Open picture folder" on the map screen (the folder is `state\world_map\<world name>\`)
2. Put your picture in that folder under the name `map.png` (`map.jpg`, `map.jpeg` and `map.webp` also work)
3. Open the map again

As long as the picture is there, it is the one shown.
The AI is not called and no map is drawn. "Style" and "Remake" do not appear either.
If the towns are in the wrong places, press "Move towns" and drag them to match the picture. It is saved each time you let go.
Delete `map.png` or give it another name to go back to the map made automatically.

The game draws the town names, the roads and your location on top, so prepare a picture without writing or roads.
Any size and proportions will do (a picture whose longer side is over 4096 is shown scaled down).

##### Using the automatic map as a draft

Choose "Illustrated" under "Style", then give `made.png` in the same folder to an image generation AI and have it redrawn. You get a better picture with the towns still in the right places.

    Redraw the attached map as a single hand-drawn world map, keeping the same composition.
    Do not change the position or size of the towns, mountains, woods and water.
    Do not draw any writing, roads, markers, frames or legends.
    Output it at 1536 wide by 1024 high.

##### `map.json`

The file written by "Move towns". You can also edit it by hand.
Positions are fractions, with the top left of the picture as 0, 0 and the bottom right as 1, 1.

| Item | Content |
|---|---|
| `towns` | For each area id: the center `x`, `y` of the town's picture, its size `w`, `h`, and the name of its faction `group` |
| `groups` | The `name` and `color` of each faction. They are listed at the top of the screen, and the left edge of each town's name tag takes the color. If written, they take priority over the factions of `339_town_factions` |
| `roads` | Points a road passes through. The key is `smaller id-larger id`, and the points run from the town with the smaller id. Roads not listed are drawn straight, or bent around the picture of another town in their way |
| `dark` | Set to `true` to draw the roads in a light color that suits a dark picture |

#### LLM usage

- With the MOD enabled: 1 request (roughly 10,000 tokens) per world the first time you open the map, and each time you choose "Remake everything". None if you use your own picture

### `358_personal_requests`: People you know ask you for personal help

Someone you have talked with several times, or a companion, tells you about a problem of their own and asks for your help.
Accept, and it becomes a quest with that person as the client.

#### How to play

- When you enter a facility or a district of a town, someone there or a companion traveling with you may come to you with a request
- The people who ask are those you have talked with three times or more and whose affinity is not negative: shopkeepers, adventurers, companions and so on
- "Accept the request" and "Turn down the request" appear in the conversation. If you end the talk without answering, you can still choose by talking to them, until the next request comes
- If you leave it unanswered until it is time for the next request, the earlier one disappears.
  The same person may be the one to ask next
- When you accept, a quest is created and the screen to take it or leave it opens. If you leave it, the quest remains, and you can open it again by talking to that person in the same town and choosing "Take the quest you were asked to do"
- This quest does not appear on the guild's board. It has no time limit
- If the person who asked has died, or is not in town because they are away, resting, traveling or have moved, it appears on the board of that town's guild.
  Once you can meet them again, you take it from them again
- Meet them after completing it, and they thank you and tell you how things turned out
- If you turn it down, the request is gone. Affinity does not go down
- The AI makes up the request from the person's profile and personality

When it coincides with a request from the people of the town in `338_town_incidents`, that one comes to you first.

#### Settings

| Setting | Default | Choices |
| --- | --- | --- |
| Time between requests | 30 days | 10 days, 30 days, 90 days, Never |

Even with "Never", you can carry on with quests you have accepted.

#### LLM usage

- With the MOD enabled: 1 request per favor asked. Accepting adds the requests that create the quest

### `359_side_stories`: Play side stories told over five chapters

Apart from the main story, you can create a story in five chapters whenever you like and play it.
The main story and the stories you have finished can be read again on the same screen.

#### How to play

Open "Side Story" from the MOD button at the bottom left of the screen.

##### Creating a story

- Choose your own story or a story of the world under "+ New Story".
  Your own story begins with your past or your wishes; a story of the world begins with a great event, such as a revolution or a mystery of the world
- You can write what kind of story you want. Leave it blank and the theme is decided at random
- When it is ready, the cover opens and shows the title, the opening and the first town. If you do not like it, press "Create Another"
- "Begin This Story" starts it. Only one story can be in progress at a time
- You can create one only while you are in a town, not during a quest

##### Following a story

- A story has five chapters. It starts in the town you are in and goes around connected towns in order
- Open the board at the adventurers' guild in the chapter's town, and the quest for that chapter is posted.
  Quests of the main story are marked "Main Story" and those of a chapter "Side Story", so you can tell them from other quests
- If the chapter's town has no guild, it is posted on the guild boards of other towns
- The difficulty is close to your Lv and goes up little by little with each chapter
- Completing it tells you what you learned and the next town
- There is no time limit. You can do other quests along the way
- To quit, press "Quit This Story" in the "Opening" scene. There is no penalty, but you cannot pick it up again.
  A chapter's quest that is already posted disappears the next time you open the board

##### When it ends

- You can read the ending
- As a keepsake of the journey, you can choose one of three legendary items. There is one weapon, one piece of armor and one accessory, and the weapon is of the same type as the one you have equipped
- You do not have to choose right away. If there is no room in your inventory, make room first and then take it

##### Reading again

- Switch between the main story and the side stories with the tabs at the top. Press a picture in the row below to open that chapter
- For chapters you have completed, you can see the quest, the ending, what you learned and who you defeated. What is in later chapters is not shown
- For the main story, you can also read chapters you completed before installing this MOD

#### LLM usage

- With the MOD enabled: 1 request per story created and 1 when it ends. Each chapter adds the requests that create its quest

---

## Contributed (4xx)

MODs received from outside MOD authors and taken in.
The `4xx` number shows where a MOD came from; what kind of MOD it is,
as in the other bands, is given by `"kind"` in `mod.json` (a contributed probe goes into 2xx; `223_` is one).
Each was adjusted to fit this environment when it was taken in; the details are in each MOD's description.

In this section, `401_battle_character_context`, `402_party_inventory_transfer`, `403_npc_social_memory`, `404_party_talk`, `405_regional_economy`, `406_user_role_fix`, `407_npc_starting_equipment`, `408_visual_changes_based_on_equipment` were contributed by MoririnJP. Of these, `404_party_talk`, `405_regional_economy`, `406_user_role_fix` were finished jointly with us. In this section, `409_fix_crafted_item_type`, `410_weapon_skill_chance`, `411_equipment_bonuses` were contributed by わさの (finished jointly with us). In this section, `412_miniboss_before_boss`, `413_quest_outfit_portraits`, `414_quest_dungeon_route` were contributed by ANDO SUMMER (finished jointly with us). In this section, `415_party_status_outfits` was contributed by サ行 (finished jointly with us).

### `401_battle_character_context`: Show the battle referee your companions' characters and equipment

In this game's battles, an AI referee looks at every attack and returns a description and a ruling
(`GAME.md` §2.10). What that referee knows is mostly about the player and the enemies,
and it knows almost nothing about who the party members fighting alongside you are.
So companions get drawn as supporting characters with only a name, their way of speaking slips back to plain,
and they fight in ways unrelated to the weapon you handed them.

This MOD adds one introduction of your companions to the end of the text sent to the referee. The form is this (values are examples):

```text
【Party Member Combat Information】
For party members, refer first to the following character and equipment information.
- party_member: Glenn the Iron Fist
  HP: 576/576
  weapon: Iron Tower Shield (countless nicks remain on the warped rim)
  profile: Once a renowned knight, now a man who holds his shield in the mud.
  speech_style: Taciturn and blunt
```

If a companion switches weapons, the description changes, and if their way of speaking is set, they speak that way during battle too.
It does not add the player's own information (the game already passes it).
However, when the equipment slots MOD is installed, it adds only the protagonist's equipment (see the next section).

#### When the equipment slots MOD is installed

If the equipment slots MOD (`333_equipment_slots`) is installed, equipment is written not as the 2 lines `weapon` / `wearable`
but as one line per part (version 8). The part names are those of the equipment slots MOD (`right_hand`, `left_hand`, `head`, `body`, `arms`, `legs`,
`accessory1`, `accessory2`), and attributes are separated onto the line right after the text, as in `right_hand_attributes`.
The items being worn are asked from the loader's integration API `equipment.gear` (`TECH.md` §3.3.6).

```text
【Party Member Combat Information】
player is the protagonist. The items worn in the equipment slots are listed per part (the game's weapon / wearable are a part of this).
- player: <player name>
  head: Leather Helm (well worn)
  right_hand: Steel Sword (heavy)
For party members, refer first to the following character and equipment information.
- party_member: Glenn the Iron Fist
  HP: 803/992
  right_hand: Iron Tower Shield (countless nicks remain on the warped rim)
  accessory1: Silver Ring (dull)
  profile: …
```

- The protagonist's entry (`- player:`) has only the equipment lines, and carries no HP or character (the game passes them).
  The game passes only one weapon and one armor piece, and the other parts are invisible to the referee
- The protagonist's entry also counts toward the number of people in the budget (6,000 characters are divided between the companions and the protagonist). The N in `appended N character(s)` in the log is the number of companions
- A character who does not use the equipment slots (the integration API has no answer) is written with `weapon` / `wearable` as before
- Items in the equipment slots are not in the inventory dictionary, so they cannot be looked up from the ids in `equipments`

#### A companion's turn is the companion's action

On a companion's turn, a description sometimes came out as if the protagonist had attacked (it was more likely the more conspicuous the protagonist's equipment was).
Only on a companion's turn, a rule, "only this companion acts this time", is added to the end of the introduction.
It is not added on the protagonist's or an enemy's turn.

```text
【This turn's actor】
Only 'Glenn the Iron Fist' acts this time. The narration describes the actions of 'Glenn the Iron Fist' as the subject. Do not describe attacks or actions of the player (<player name>) or other members (keep them to being present on the field).
```

#### How it works

- It adds only to the battle referee (the 9 kinds of `referee_*`). It does not touch other LLM processing such as conversation or generation
- Whether you are in battle is decided by `in_battle`, as normalized by 107_fix_battle_flag_stuck.
  Boss battles and the colosseum are both caught by this flag
- For character, speech style and equipment, the current values (runtime) take priority, and only the missing items are filled in
  from the saved dictionary that the game itself read at load. This cache is discarded when you return to the title
  (so that character information is not carried over to another save)
- Equipment is written as `weapon: name(description)` to match the game's notation, and attributes such as attack power are
  separated onto another line

#### There is a size limit

The referee is called for every move, so this introduction is sent every turn.
Without a limit, up to 20,000 characters per person would be included on every move, so limits are placed on both each item and the whole.

| Item | Limit (characters) |
| --- | --- |
| profile | 800 |
| personality | 500 |
| speech_style / tactics | 400 |
| traits / status | 300 |
| job | 200 |
| Equipment name / description / attributes | 120 / 400 / 300 |

6,000 characters in total for everyone is the guide. It is divided by the number of people, and overflow is cut from the items at the end
(at least 900 characters per person are kept, so it never ends up as only the name and HP).
The order is the priority as it stands, and what remains is name and HP, then equipment, then character and speech style.

#### It does not touch the numbers

It does not add attack power or defense directly to damage. Equipment matters only as material
for the referee to decide the description and the ruling. If `319_battle_tactics` is installed,
the referee's ruling becomes the share of damage as it is, so a description of good equipment pushes up the ruling,
and reaches the numbers indirectly.

#### Troubleshooting

| Symptom | What to look at |
| --- | --- |
| You want to check that the supplement is included | `out\battle_character_context.log`. Each time it is added, `appended N character(s), M chars` appears. The actual text is at the end of the user message in the newest JSON in `output_data\<世界>\<PC>\referee_*\` (`<world>\<PC>`) (if the world name cannot be resolved, it goes into `unknown\unknown\`) |
| `appended 0 character(s), 29 chars` appears | The normal record for a battle with no companions. It only says "no party members" (if the equipment slots MOD is installed, the character count rises by the protagonist's equipment entry) |
| A companion's equipment shows only `item_id=…` | The equipment slots MOD is installed and this MOD is version 7 or earlier. Version 8 writes per part |
| `WARN cannot resolve party member` appears | The roster has the id but the entity cannot be looked up. The location of the roster also appears on the same line, so report with that line attached |

#### LLM usage

- With the MOD enabled: about 1,300 to 7,000 more tokens sent for every turn in battle (more with a larger party)

### `402_party_inventory_transfer`: Transfer items with your companions

The unmodded game has no way to hand items to the companions traveling with you.
Weapons and potions you pick up stay with the player, and the only way to hand them over is free input.
An item handed over through free input is not guaranteed to come back.

With this MOD installed, only in a conversation with a current party member
a `<Transfer Items>` (`＜アイテムの受け渡し＞`) choice is added (right before "Finish Conversation" (`会話を終了する`)).
When you press it, a two-pane screen like the shop's trade screen opens. The left is you and the right is that companion,
and if you drag an item it moves in either direction, and is saved.

If `415_party_status_outfits` and `333_equipment_slots` are installed, "Inventory" on the companion status screen opens the same screen without starting a conversation.

If `333_equipment_slots` is installed, you can right-click a weapon or armor piece on the right (the companion's side)
and put it into that companion's equipment slots (next section).
If it is not installed, it is only a transfer, and no equip button appears.

#### The "Equip" button appears only when the equipment slots MOD is present

If `333_equipment_slots` is installed, when you right-click a weapon or armor piece on the companion's side of the transfer screen, one "Equip" (`装備`)
(or "Unequip" (`外す`) if it is equipped) appears at the position you pressed. It looks the same as the game's popup buttons (75×37, white text on a 70% black ground,
with bright edges at the top and right). If you touch outside, it disappears.
When you press it, the item is moved into that companion's equipment slots through the loader's integration API (`equipment.toggle`) (for "Unequip", it goes back to the inventory).
The contents of the equipment slots are carried in the saved data of `333_equipment_slots` and persist across loads,
and are read by `401_battle_character_context` (which passes the battle referee a text saying "what this companion has equipped")
and, when `319_battle_tactics` is installed, by the battle numbers (added on top of the companion's blow and defense. `TECH.md` §3.3.5).

If `333_equipment_slots` is not installed, this button does not appear.
In the unmodded game, equipping NPCs does not exist (there is an official answer that NPCs do not refer to weapons.
See the DOC of `319_battle_tactics`), and the game does not save a companion's `equipments`.
Even if `equipments` of a companion were written where the equipment slots MOD is absent, it would vanish at the next load, so it is a transfer only.

A companion's `equipments` is written by the equipment slots MOD.
Even when dragging in a transfer, for items of an owner that the integration API (`equipment.equipped`) returns, it neither releases the game's equip state nor deletes the reference
(one `left to the equipment slots` line remains in the log).
When the equipment slots MOD cannot answer on the spot (the integration API returns None), it writes nothing and leaves one `npc equipment not changed` line in the log.

The game does not show a popup for items on the companion's side
(it only creates an `ItemPopupMenu` and does not put it on the screen. The same handling as shop items),
so the MOD shows one button of its own at the position you right-clicked.
When it does not appear, one `npc equipment button skipped` line remains in `out\party_inventory_transfer.log`
(`no equipment slots mod declares equipment.toggle` when the equipment slots MOD is absent).

#### How it works

- The choice in a conversation appears only when the conversation partner is a current party member.
  It does not appear for other people, or former companions after parting ways
- The transfer screen borrows the game's own trade UI under the scene name `party_transfer`.
  The heading "Inventory" (`所持品`) on the right side is redrawn with the companion's name
- When you move things by dragging, the item entities, item ids and the owner's record are synchronized,
  and after a short wait, they are saved with the game's own `save_game`. When you move things in succession,
  only the last one runs a save
- If you hand over an item that is equipped, the equipment is taken off automatically.
  The way of taking it off calls the game's own unequip processing (`Item.unequip`),
  so the display of the equipment slots is cleaned up together (if only the equipment record were fixed,
  the "Equipped" display would remain, and trying to take it off from there would crash the whole game)
- As a safeguard, an "Unequip" operation that disagrees with the equipment record is not passed to the game,
  and is logged in one line and ignored. The game always crashes in that situation
- "Equip / Unequip" appears only when the equipment slots MOD is installed, and moves the item into that companion's equipment slots (previous section)
- Even if you return to the title and load again, the choice is restored if you are in a conversation
- When you close the screen, you return to the choices from before it was opened (the conversation choices if you opened it from a conversation).
  When the game closes the trade screen, it restores the choices that were set aside before the trade started,
  so right before opening the screen, the current conversation's choices are put into that set-aside.
  If they were not, the choices of a shop you opened earlier (such as "Upgrade Gear" at the blacksmith) would come back,
  and only the in-conversation flag would remain. If you then leave the facility with "Leave" (`出る`), the flag does not go down until you next finish a conversation,
  and MODs that look at the flag (such as the Town Office's "Build a facility (invest)" (`施設の建設（出資）`) of `331_facility_investment`) stop working

#### When you remove it

Even if you remove the MOD, the items already transferred stay in the other party's inventory (this is the proper form of the save, so it is harmless).
The handling of items put into the equipment slots follows "When you remove it" in the DOC of `333_equipment_slots`.

#### Troubleshooting

| Symptom | What to look at |
| --- | --- |
| The choice does not appear | Check that the conversation partner is a current party member. If it does not appear even for a companion, check whether `out\party_inventory_transfer.log` has an `offering` line |
| After closing the screen, you returned to a screen that is not a conversation | The `closed the window:` line in `out\party_inventory_transfer.log` keeps the choices after closing. If there is no `ConversationEndManager`, the return failed. Do not leave it as it is; talk to someone and end with "Finish Conversation", and the in-conversation flag goes down |
| You feel you moved something but it was not saved | If `transfer synced` and `save_game complete` appear side by side in `out\party_inventory_transfer.log`, the save is running. `WARN save skipped` means the moved item was lost track of |
| You handed it over while it was equipped and the equipment remained | In v18 it comes off together with the game's unequip processing. If it did not come off, report with `out\party_inventory_transfer.log` attached |
| `stale unequip ignored` appeared | A record that an unequip operation sent from an old "Equipped" display was ignored. Passing it through would crash the game. If it is frequent, it is material for a report |
| The "Equip" button is not visible | It does not appear unless `333_equipment_slots` is installed. If it is installed and you still do not see it, it remains unconfirmed whether, when you right-click at the upper right or the top edge of the screen, it can come out outside the frame of the game's popup. If it appears when you change the position, that report is material |
| You want to record how equipment actually behaves | In debug mode, enable `223_probe_party_equipment`, and the popup and the contents of the equipment slots are recorded in `out\party_equipment_probe.log` |

### `403_npc_social_memory`: NPCs recognize each other and remember their relationships

When `311_npc_profile_memory` is installed, NPCs come to remember conversations with the player.
But NPCs remain unaware of each other, and even if you bring a companion and talk to someone,
the conversation partner behaves as if that companion were not in sight.
Even if you enter the same shop with a companion who quarreled with the player yesterday, the shopkeeper remembers nothing.

This MOD creates that "another NPC as seen from an NPC".

#### 1. Put the companions in the scene of the conversation

When you talk to an NPC with companions, the following passage is added to the conversation partner's prompt:

```text
[People currently accompanying you here]
The following people are currently traveling with the player and are present in this conversation. You play
only yourself, the conversation partner, and you must not speak the lines of the companions.
However, you may recognize their presence, their statements and their known relationships.
- Player (id=80)
  Basic information from the game: profile: The inn's daughter. ...
  311's character portrait: ...
  The protagonist as seen by the player: ...
  Relationship recorded by 403: Does not trust them. Holds a grudge about the haggling.
```

The conversation partner speaks with the companions' presence and relationships in mind, but does not play the companions' lines.
For someone whose relationship has no record yet, it states explicitly "do not fabricate whether you first met or already know each other".

#### 2. Update the relationships as the conversation advances

Each time the conversation advances one turn, the most recent exchanges (default 10 round trips) and
the information of all participants are passed to the extraction LLM,
and "who re-recognized whom, and how" is updated in the background. Records are directional,
and player to companion and companion to player are kept separately. No record about the player is made
(that is 311's job).

- The record has two parts for each direction: a short summary of the current recognition (default target 600 characters),
  and a record of confirmed facts (default maximum 10)
- Extraction is processed one at a time by a background worker. The conversation does not stop meanwhile
- The character portraits and views of the player that 311 already holds are read as material for the extraction.
  Reactions such as jealousy or rivalry are recorded only when they can be derived naturally from that character setting
- The participants are the conversation partner plus the companions, up to 6 by default. In a one-on-one without companions, nothing happens

#### Saving the records

- Records are in `state\npc_social_memory\<世界名>.json` (`<world name>`). They are separate for each world,
  and only this MOD writes them. If you delete the file, only the memory of relationships is erased, and the game itself is not affected
- When you start a new protagonist in the same world, the previous protagonist's part moves to `state\_retired\`, and the new protagonist starts from empty.
- 311's records are only read, never rewritten
- Even if you remove the MOD, nothing remains in the save or on 311's side

#### Settings

| Item | Default | Meaning |
| --- | --- | --- |
| Recent exchanges for social extraction | 10 | Raising it reduces what is missed, but increases the input to extraction |
| Target relationship length | 600 | A guide for each direction's summary. It is not cut mechanically when saving or injecting |
| Social facts kept per directed pair | 10 | An appended record per direction. It returns recognition dropped from the summary to the next extraction. 0 keeps none |
| Show party-member identity context | ON | When OFF, only names and relationships |
| Maximum NPC participants | 6 | Prevents the prompt from bloating with many people |

#### Troubleshooting

| Symptom | What to look at |
| --- | --- |
| You feel relationships are not growing | `out\npc_social_memory.log`. Each turn `extract queued` appears, and when updated, `updated <who>→<whom>` |
| `extract skipped: fewer than two NPC participants` | A one-on-one conversation with no companions. There is no pair of NPCs to record, so nothing is done. Normal behavior |
| The reflection is one step behind | By design. Extraction runs in the background, so a change in the current conversation shows up from the next turn on |
| `structured route unusable` appeared | An LLM configuration that cannot build or call a structured response. From then on it is fixed to the route that asks again in plain JSON. A normal switch for local LLMs |
| `structured request failed; no change this time` appeared | The structured query did not return because of a timeout or communication error. That time is skipped, and the next time asks with structured output again |
| `structured route gave nothing usable` appeared | The structured response could not be read (also when the API does not exist yet right after startup). Only that time asks again in plain JSON, and the next time asks with structured output again |
| You want to reset a misremembering | Delete `state\npc_social_memory\<世界名>.json`. Only the NPC-to-NPC memory of that world is initialized |

#### LLM usage

- With the MOD enabled: 1 request (roughly 6,000 tokens) each time you speak in a conversation with companions present
- Setting "Recent exchanges for social extraction": the higher the number, the longer each extraction request
- Setting "Target relationship length": the higher the number, the more is sent for every reply
- Setting "Show party-member identity context": up to about 1,000 more tokens per companion for every reply when companions are present

### `404_party_talk`: Talk with the whole party

In the unmodded game, conversation is always one-on-one, and even if you have companions, you can talk to only one at a time.
If you install `403_`, the conversation partner comes to recognize the companions,
but the companions just stand silently and never cut in on what you say.

This MOD adds one "Talk with the party" (`パーティーメンバーと話す`) to the list of partners that appears after you press "Talk" (`会話する`) (before "Cancel" (`やめる`)).
When no NPC is present and "Talk" itself does not exist, it adds its own "Talk" here,
and pressing it opens a list with only "Talk with the party" and "Cancel".
When you press it, one of your companions is chosen (at random), and you enter an ordinary conversation with that person.
The difference is only during that conversation: each time you say something, all the companions react from their own standpoints.

```text
"Right? I think your shooting is amazing too, you know, but me, I..."
Alice Smith: Oh, how nice of you to say. (smiles happily and leans her shoulder in closer)
Hana Miyabi: ...An inefficient exchange of praise. There is no correlation between shooting accuracy and physical destructive power.
```

- The choice appears only when there are 2 or more companions. With 1, it is no different from an ordinary conversation, so it is not shown
- One of your statements is one round, and in one round each companion reacts at most once.
  Some companions may not react, and instead of a line they may give only an action description such as (polishing a gun)
- The first one chosen (the anchor) is the game's own conversation partner, so they react first in every round.
  The other companions are displayed after them in order
- The portraits of all participants line up side by side at equal intervals (by default within 0.32 to 0.68 of the screen width. With 2 people, 0.32 and 0.68; with 3 people, 0.32, 0.5 and 0.68. In roster order).
  The two ends can be moved in the settings. The defaults are values that do not overlap the column of choices on the left (up to 0.2) or the companion panel on the right (from 0.78)
  The game's own partner frame stays as the anchor and only its position is shifted, and frames of the same shape are added for the other companions.
  When the conversation ends, the frames disappear and the partner frame's position returns.
  If you turn the setting "Show every member's portrait side by side" OFF, the portrait switches to the person who spoke, and returns to the anchor afterward
- If `347_conversation_expressions` is installed, the expressions on the companions' portraits also change to match their lines.
  A companion who spoke gets the expression of that line, and a companion who did not speak in that round returns to the neutral face.
  A companion with no expression portraits stays on the game's own portrait
- For a companion's character, it uses the game's own settings and their feelings toward the protagonist (affinity), plus only reads the records of `311_` (the person's current portrait, view of the player) and
  `403_` (relationships among companions), and puts them in. It writes to neither
- The conversation is the game's own, so it ends the same way as the game's. "Finish Conversation" (`会話を終了する`)
  is displayed as "Finish Party Talk" (`話し合いを終了する`) only while this MOD is active
- During this conversation, the choices of other MODs, such as "Part ways here" (`ここで別れる`) (`348_`) and `<Transfer Items>` (`＜アイテムの受け渡し＞`) (`402_`), do not appear.
  Both are choices for a conversation with one partner, and in a scene where you are talking with everyone, the partner is not fixed
- In this conversation, whatever you ask for in free text, the game's state does not change
  (no travel, trade, battle or item operations happen. The companions only respond with attitude)

The LLM call that has all the companions react replaces the conversation's LLM call,
and the game's one-on-one call does not run (one LLM call per statement).
The record is `out\party_talk.log`. In `output_data\` it remains under the name `mod_party_talk`.

| Setting | Meaning |
|---|---|
| Start label (`会話開始の選択肢`) | Default "Talk with the party" |
| End label (`会話終了の選択肢`) | Default "Finish Party Talk" |
| Max participants (`参加NPC上限`) | Default 6. Counted from the top of the roster |
| History turns (`LLMへ渡す直近の会話数`) | Default 12 rounds (counted by the number of your statements. It does not shrink however many lines the companions have) |
| Show every member's portrait side by side (`仲間の立ち絵を並べる`) | Default ON. When OFF, the method of switching to the person who spoke |
| Left end / right end position of the portraits (`立ち絵の左端の位置 / 右端の位置`) | Default 0.32 / 0.68 (a ratio to the screen width. The centers of the companions at the two ends). If the people overlap the UI, move inward; if the spacing becomes too tight, move outward |

#### Limitations

- The companions' lines are not included in the game's conversation summary. The companions' lines are not piled into the game's history, and are recorded on this MOD's side.
  If they were piled in, the extraction of `311_` would read them as statements by the conversation partner (the anchor)
  (the game's `conversation_history_to_text` draws assistant under the partner's name).
  Therefore what remains in the summary and life log when the conversation ends, and in the memory of `311_`, is only the anchor's lines.
  The relationship updates of `403_` read the same history, so exchanges among the companions are not reflected in relationships
- What `317_reputation` and the like insert into the conversation's LLM is not included in this conversation
  (the replaced call does not pass through them). If you want it included, add it to this MOD's prompt
- The choice appears only in the list of partners after you press "Talk". It does not appear in the root menu, the inn's room selection, during a stay,
  during battle or in the quest list. The guild's "Talk to adventurers" (`冒険者達と話す`) list has the same shape but is not shown (the same way of telling as the recruit button of `320_`)
- On a root menu with no NPC (a screen that has an exit but no "Talk"), its own "Talk" is added at the end.
  It is not added on a screen where the game's own "Talk" exists. It is also not added during a conversation, during battle or while a popup is open
  (it does not look at `in_shopping`, which remains even after leaving a shop)
- Even when the game's "Talk" list has no partners (only "Cancel". The guild and so on), "Talk with the party" appears
- Names the LLM returns are checked against the participants' names, and people who do not exist and second reactions are removed (they remain in the log as `dropped=`)
- Companions with no portrait are not lined up (this does not happen in the unmodded game. It is a case of a save broken by hand, and this MOD does not take care of it)
- If you open the character sheet while they are lined up, the player's own portrait on the right overlaps the companions' frame (the sheet's window sits on top, so the real harm is slight)

#### Troubleshooting

| Symptom | What to do |
|---|---|
| The choice does not appear | There are fewer than 2 companions, or you have not opened the "Talk" partner list. If `out\party_talk.log` has no `added ... to the talk list`, it was not regarded as the list (it did not pass through `DisplayTalkChoice.execute`, or the spec of another screen is mixed in) |
| "Talk" does not appear though no NPC is present | `party_talk.log` has no `added own '会話する'` (added its own "Talk"). If `own '会話する' withheld: ...` appears, that flag (battle, conversation, popup) is set. If there is nothing, it is a screen with no exit (`MovePhaseManager`) |
| Pressing it does not start a conversation | Look at what follows `pressed` in `party_talk.log`. If it is `ERROR ConversationStartManager not found`, the injection was before `__main__` |
| No companion reacts | Look at `round N anchor=... extras=[] dropped=[...]`. If `nonparty:` entries line up, the LLM is returning other names |
| A companion's portrait is black | The portrait switch is done via Clock. If it appears, check whether `modloader.log` has a `party talk:` line |
| The portraits do not line up | `party_talk.log` has no `portrait added`. If it is `WARN character_image not found`, the HUD's partner frame could not be looked up |
| The companions' frames remain after the conversation ends | `portraits removed` did not appear. Look at `party talk: cannot remove` in `modloader.log`. They disappear if you return to the title |
| "Part ways here" or `<Transfer Items>` appears during a party talk | In version 11, the party-talk screen was changed to have only this MOD's choices (the `claim` of the loader's `choices` integration API). If it appears, look at the `choices:` lines in `modloader.log` |
| `structured -> None; fallback no-structure` | A model that cannot use structured output. If it can be read with `no-structure`, it works. If not, `WARN fallback unreadable` |

#### Origin

A prototype by MoririnJP (`404_party_talk` v6) was provided,
and after fixing the portrait switching and the handling of conversation history, the method of lining up portraits and the way of showing the choices were added.
The record of confirmation in the real game is in VERIFICATION_LOG.md §2.78, and the remaining items to confirm are in VERIFICATION.md §3.41.

#### LLM usage

- With the MOD enabled: 1 request (roughly 7,500 tokens) each time you speak in a party talk

### `405_regional_economy`: Supply and demand, markers and specialties for each town

For each town (village, town, city), it makes a regional economy profile just once, and uses its summary for shop prices and lineups.
Dungeons do not get a summary of their own.

This version is built on the version fixed by R01.
It does not directly change the game itself, the save format, ModLoader, 312 or 129.

#### Regional economy profile

When you arrive at a top-level area, it asks the LLM once for the following, and saves it per world in
`state\regional_economy\<世界名>.json` (`<world name>`).

- `regional_economy_summary`
- `major_industries`
- `major_products`
- `surplus_goods`
- `shortage_goods`

A completed profile for the same world and the same area is not made again.
Even for an existing world, the saved information can be read from the current location's world name and area ID.

Whether something is a town is decided by `areas[*]["size"]` in the raw data. `village`/`town`/`city` are towns,
`dungeon` is treated as a child, and no profile is generated or saved for it.
`Area.size` at runtime cannot be read, so it is taken from `save_data_dict` / `world_data.json`.

The world structure (`World.structure`) is not used. The structure exists only in the `World` at world generation, and
is not among the 5 items of the saved `world_data` (`name` / `overview` / `structure_description` /
`story` / `days_elapsed`), so it cannot be read in a loaded world.
If the structure were made a condition, not a single profile would be made in a loaded world.

To identify the world, it uses the loader's shared module `world_key_of_dict`.
In the normal case where the world names of `world_dict` and the current `save_data_dict` match, the world file is used
as the source for the regional economy's overview and structure. If the two temporarily disagree, the world name and data on the side of the
save currently being played are adopted. This is to avoid mistakenly reading the profile of another world that has the same area ID,
and 405 rewrites neither game data.

For `major_products`, `surplus_goods` and `shortage_goods`, it requires only concrete names in Japanese.
Decorative words such as "high-grade" or "fine-quality" are prohibited, and words that put the origin in front, such as "monster's", "dragon's" or "derived from X", are also prohibited in principle.
Only when it is unavoidable for the world setting, the same connecting word is allowed up to once.

#### It is not passed to the generation of town facilities and NPCs

The town's facilities and NPCs are made when the game first travels to that town
(`scripts.llm.llm_manager_world_generate:create_settlement_detail`).
The town's overview and the world's overview are already included in its material, and the profile's material is the same two,
so adding it would only add a paraphrase. Facilities unique to each town are made by the game as free facilities following the overview.

The economic summary of the "parent area" is not added either.
The world structure the game passes cannot look up the parent by its description string, and at the time of facility generation that town's profile does not exist yet.

#### Batch inspection of goods

At the moment a shop scene starts (`ShoppingStartManagerRemake.execute`),
all the goods on the shop's side and the player's side are gathered into one LLM call.

It is done before calling the game's own processing.
The trade screen is pushed onto Clock inside the original processing,
and the main thread may run it before `execute` returns, so if it were placed after,
the LLM would run with the trade screen already open.
It does not output a separate JSON per item, and leaves it in the shared LLM module's audit record as one JSON that has an `items` array.
It puts the greatest weight on the name and description, and uses `item_type`, `item_detail`, rarity and the internal ID as supporting material.
Goods with the same name but different content are told apart by a content fingerprint, and it returns every item once, keeping the input order.

Only the fixed instruction is placed in the system role, and everything that changes goes in the user role.
Even when the town or shelf changes, the system stays the same
string, so the first half can be reused. Each item gets a sequential number in input order, and the internal key is not passed
(the key is 35 characters per item, and if it were passed the LLM would have to copy it and return it).
For 12 items, 4319 → 3480 characters.

The returned `matched_goods` is also used in the judgment. A classification whose matching target is empty is not adopted, and if the direction the matching target indicates
disagrees with the classification, it becomes unclassified.

Only items not yet inspected are sent to the LLM.

The cache is looked up by content.
The key is a fingerprint of name, description, type, subtype and rarity,
and it does not include the internal ID. When you buy something, the game remakes an item of the same content on the shelf, so
if the internal ID were the key, it would be sent again at every visit.

The cache is kept in `state`.
It is written into each area of the world file as `classifications`.
If it were not kept, each shop would be sent again every time the game restarts.
The regional profile is fixed for each town, so the answer for an item of the same content does not change.

Inference runs on the same worker thread on which the game itself waits for the LLM, and during that time the shared module's waiting display is shown.
The trade screen is not put on hold.
The game builds the screen after the inspection finishes,
so cleaning up the waiting display is left to the game's own rebuild.

It is not built so as to hold the trade screen and open it later. The waiting display overwrites the choices of the screen beneath,
so if the trade screen is opened with them overwritten, when you close it and return the choices remain as the waiting display.
Redrawing does not fix it, and neither does delaying the opening by one frame.

For a shop opened for the first time and for a 312 restock, there are no items yet at this point. In that case,
the remainder is inspected right after the game finishes laying out the items (while the game's own waiting display is still showing).
After that is done, the game restores the choices and opens the trade screen, so, as in the unmodded game, the screen appears after the waiting display
(generation → regional price → display passes in one go. The price is settled at the time it opens, and is not swapped afterward).
If any items still remain, they are inspected before the trade screen is drawn, and the screen is opened once that is done.

The waiting is on another thread.
If it waited on the main thread, Clock would stop and the screen would freeze together with the waiting display's
animation. The processing that opens the trade screen returns once, and is called again on the frame
after the inspection finishes. During that time the waiting display keeps moving.

Redrawing happens on the next frame, so the screen is opened on the frame after the one in which the waiting display is cleared.
If it were opened on the same frame, the redraw would be done on top of the trade screen,
and the screen beneath would remain as the waiting display.

It redraws also when you return from the trade screen.
The waiting display overwrites the choices' text with
`・・・` and draws it to the screen, so if the trade screen covers it right after it is cleared,
what remains on the screen when you come back is the `・・・`.
The closing path does not pass through `toggle_twin_inventory_window`, so it is hooked separately.

Before closing, right after, and 0.5 seconds later, `buttons` and
`to_display_buttons` all keep the correct text, and only the screen is stale, so
a redraw is enough.

If all the items are already inspected, the cache works and it opens immediately. It waits only
when an item never seen in that town appears.

On failure, timeout or an invalid response, it opens the normal screen with no price adjustment, and the classification result is not saved to state.

The returned classification is one of `surplus_good`, `shortage_good`, `major_product` or `unclassified`.
The score is 1 to 5: 1 and 2 are oversupply, 3 is at par, and 4 and 5 are shortage or excess demand.
`major_product` is only a related marker and does not move the price, and `unclassified` is treated as 3.

#### Price

The product classification's score is checked against the regional profile.

| Score | State in the region | Multiplier |
| --- | --- | --- |
| 1 | Strong oversupply | 1 / Strong fluctuation |
| 2 | Weak oversupply | 1 / Weak fluctuation |
| 3 | Normal | 1.0 |
| 4 | Weak excess demand | Weak fluctuation |
| 5 | Strong excess demand | Strong fluctuation |

Items not yet inspected are not moved.
If a multiplier were applied first from a guess based on name and genre,
it would be rebuilt into a different multiplier when the inspection finishes, and the price would differ between right after the trade screen opens and a few seconds later.
The guess is used only for the mark in the description field, and not for the price.

Unclassified is 3, and does not change the price. `major_products` has no direction of demand or supply, so
only the fact that it is a specialty is shown separately, and the price is not moved.

405 does not write prices. It only places one layer on the loader's shared price hook (`instantale_modloader.prices`)
that answers "how much to multiply this item by", and what writes is the shared hook.
This layer sits on top of the formula that 129 places. It does not refer to the code, state or settings of 129 or 312.

The layer is placed as `temporary`. Just before saving, the shared hook writes the amount with this layer removed, and puts it back after saving,
so the regional multiplier is not written into the save. When you move to another area, the shared hook is made to rebuild,
so it does not carry the previous town's multiplier around. The final amount can always be rebuilt from the formula, so
405 does not record "the amount I wrote last time".

#### Supply and demand marks on the inventory

The marks appear only for items already inspected.
This is the same as the condition for moving the price.
If they were shown from a guess based on name and genre, a fluctuation would be displayed while the price has not moved.

When you put the cursor on an item on the shop's side or the player's side of the trade screen, and on the player's own ordinary inventory,
it overlays at the end of the item name in the description field how many % it has moved from the original price.

You can choose the form between percentage (default) and arrows.

| Score | Percentage (with the default multipliers) | Arrows |
| --- | --- | --- |
| 5 (excess demand) | `(Price +50%)` (`（価格+50%）`) | `↑↑` |
| 4 | `(Price +20%)` (`（価格+20%）`) | `↑` |
| 3 | (shows nothing) | (shows nothing) |
| 2 | `(Price -17%)` (`（価格-17%）`) | `↓` |
| 1 (oversupply) | `(Price -33%)` (`（価格-33%）`) | `↓↓` |

The arrows also follow the direction of the price. Whether it is a gain or a loss is expressed only by color, as with the percentage,
so changing the form does not change how to read it. If the direction and the color said different things, it could be read in two ways.

The display itself says what the % is of.
If only `+20%` appeared next to an item name, it could not be told whether it is about the price or
about an ability score. The description field has no label for the price alone
(there are 3, `name_label`, `attributes_label` and `desc_label`, and the price is mixed into the `attributes` text),
so it cannot be placed next to the number.

The number is not flipped between left and right.
It is always "the direction of the price in this town", and `(Price +50%)` (`（価格+50%）`)
means a price rise on either side. If you change the multiplier setting, the display follows.
Nothing is shown for an item whose price does not move.
It is easier to read when only the items that moved catch the eye.
When the switch is turned ON, `-` is attached, and you can tell "no fluctuation" from "not yet inspected".

The arrows were dropped because up and down could be read as either "the direction of the price" or "gain or loss",
and because they were flipped on the shopkeeper's side, so the meaning differed between left and right.

Gain or loss is expressed only by color.
Green is a gain and red is a loss.
What a price rise means is opposite on the left and right: for your own item you can sell it higher, a gain, and for the shop's item
you pay more, a loss. So the color is decided by which side the item is on.
If you turn the flip switch OFF, the color expresses only the direction of the price (the same on both sides).
No color is applied to `-` (when the switch is ON) and to the specialty marker. The color can be turned OFF with a switch.

The color is produced with the markup of the game's name label. It escapes `[` in an item name so that it is not
interpreted as a tag, and when removing it, it returns to the original characters before stripping the markup
(if the order were reversed, `[color=...]` would show on the screen as it is until the game repaints).

For items derived from `major_products`, a specialty marker is added after the supply and demand display.
The specialty marker can be chosen from `（特産品）` (Specialty), `※`, `★` and `なし` (None).
It does not put a separate widget next to the item field, and temporarily concatenates it to the display text of the game's `name_label`.
So the position, font, font size and wrapping are the same as the item name. It does not change the item's own
`name` or the save data.

It is not shown on screens that are neither the player's own ordinary inventory nor a trade, such as the transfer screen of 402.
It does not change the item's own `name` and uses only a display widget, so the marks do not remain in the save.

#### Specialties added to shops

When the game generates the first lineup, or when 312 empties the stock and triggers the game's own restock,
`ShoppingStartManagerRemake.generate_item_in_shopping` makes the ordinary goods.
405 hooks that same single lineup generation and, only the first time in that sequence, adds one item chosen from `major_products`.

- The number added is one per generation
- The item name is the chosen `major_products` name itself, with no decorative words added
- The item's tier (value) is the value the game passed to the same lineup
- ID, ability scores, price, image and placement in stock are not implemented separately, and are left to the game's own single-item generation path
- When the generation LLM failed or returned an invalid response, the ordinary goods are protected, and to prevent duplicates it does not retry within the same lineup

Since it does not call 312 by name, it works only "when the game actually generated items", regardless of whether 312 is present.
It does not add on an ordinary re-entry where stock already exists and the game did not generate items.

#### Settings

| Item | Default | Meaning |
| --- | --- | --- |
| Area industry and economy summary characters (`エリアの産業や経済の要約文字数`) | 200 | A guide for the regional economy summary. The summary is passed to the LLM together with the area information. If you raise the character count too much, the prompt bloats |
| Area industry item count (`エリア産業の項目数`) | 2 | The count of each of main industries, specialties, surplus goods and shortage goods |
| Processing stages until an unknown output becomes a product (`未知の産出物が製品になる段階数`) | 2 | The stages of gathering and processing a fictional substance |
| Strong fluctuation (`強い変動`) | 1.5 | The multiplier for scores 1 and 5 |
| Weak fluctuation (`弱い変動`) | 1.2 | The multiplier for scores 2 and 4 |
| Show market fluctuation (`市場変動の表示`) | ON | A master switch for showing the fluctuation at the end of item names |
| Market fluctuation style (`市場変動の形`) | `割合（価格+20%）` (Percentage (price +20%)) | Choose `割合（価格+20%）` or `矢印（↑↑ ↓↓）` (Arrows). The spelling of the choice is the display example |
| Invert the color for the shop's goods (`店の品は色を逆にする`) | ON | Color expresses "gain or loss for you". When OFF, it expresses only the direction of the price |
| Show '-' when the price does not move (`変動なしに「-」を付ける`) | OFF | When ON, `-` is shown on items at their original price. It tells no fluctuation from not yet inspected |
| Color the market fluctuation markers (`市場変動マークに色を付ける`) | ON | Shows a gain in green and a loss in red |
| Local specialty marker (`特産品の表示`) | `（特産品）` (Specialty) | Attached after the score display. Choose from `（特産品）`, `※`, `★` and `なし` (None) |

The number of derived inference passes for item matching is not made a setting, and is fixed at 1 as an internal specification.

#### About `herb`

`herb` exists as a product category in the game, but it was removed from 405's `sub_type` for specialty generation.
On the other hand, it has been confirmed that the game has no image prepared exclusively for `herb`.
The investigation record of this existence and the image is kept as reference material, and 405 does not specify or replace images on its own.

#### Items to confirm in the real game

1. Do the score and specialty displays appear only on the left and right of the trade screen and on the ordinary inventory?
2. Does nothing appear on items whose price does not move? Does `-` appear when the switch is turned ON?
   If you change the form to arrows, does it become arrows? Is the specialty marker toggle reflected?
2b. Does the same item appear with the same number and the opposite color on the left and right? When the color is turned OFF, does only the number remain?
   Does the name stay intact even for items whose name contains `[` or `]`?
3. Does exactly one specialty get added at the first generation and at a 312 restock, and not at an ordinary re-entry?
4. Do the specialty's image, ability scores, price and placement hold through the same path as ordinary goods?
5. Is `herb` excluded from 405's specialty generation candidates?
6. After saving and after moving between areas, is the regional price not left in the save?
6b. When you arrive in a town, do `summary queued` → `summary saved` appear?
   In a dungeon, does `child area (dungeon)` appear and nothing get generated?
7. Does `+405_regional_economy` get attached to the pricing lines of `out\item_price.log`
   (it is attached only to lines where the layer took effect. Only the shared hook writes the price,
   so this one line tells).
8. Does `prices: the item ledger holds items by weak reference` appear in the same log?
   In a version where `WARN prices: Item cannot be held weakly` appears, the registry keeps holding the real object for the items
   the formula could not build a price for (the `skip` lines).

When the shop's owner could not be looked up, it outputs `WARN classification: cannot resolve the shop owner`.
That time only the items in hand can be inspected, and nothing is put on the shop's goods.

For logs, see `out\regional_economy.log` and `out\item_price.log`.
Inspection goes `classification queued` → `classification batch`.
`at the shop start` is at the moment you enter the shop, and `the trade window waits` is before opening the screen.
The latter appears only on a time when a lineup was made.
`trade window opened; choices are [...]` is the choices at the time it opened,
and `shop closed: to_display_buttons ...` is the redraw on return.
These two lines tell whether the cleanup of the waiting display is working.
`summary saved`, `regional overlay` and `specialty generated` are the main places to confirm.

#### LLM usage

- With the MOD enabled: 1 request (roughly 3,000 tokens) when you first reach an area, and when you open a trade with items not yet judged
- Setting "Area industry and economy summary characters": the higher the number, the more is sent when trade items are judged

### `406_user_role_fix`: Prevent requests with no user role from going unanswered or being refused with Gemini and Claude on cloud APIs

> Disabled because `136_cloud_model_override` has merged it.
> It is loaded only in debug mode (see "Debug mode" in `README.md`).
> 136 adds the same user role to the same 4 requests (see the DOC.md of 136).

The unmodded game has 4 requests that are built and sent with only a system role.
When you use Gemini on a cloud API, these 4 get no reply and fail in the background.
When you use Claude, the API moves the system role to a separate field, so the conversation (messages) that is sent becomes empty, and it is rejected with `400 messages: at least one message is required`.
In a shop, the lineup is not made and the trade screen stays closed and stalls.
This MOD adds a minimal single user role to those 4.
It does not touch the text of the system role.
GPT models can respond with only a system role, so nothing is added, and nothing is added for local (llama.cpp) either.
You may remove it once it is fixed officially.

| Request (manager) | Text of the user role added |
| --- | --- |
| `shop_item_generator_ordinary` | `＜売買する＞` (Trade) |
| `epilogue_pre_evaluator` | `＜エピローグを評価する＞` (Evaluate the epilogue) |
| `epilogue_generator` | `＜エピローグを生成する＞` (Generate the epilogue) |
| `free_facility_summary` | `＜行動記録を要約する＞` (Summarize the action record) |

#### How it works

- With the loader's shared module `llm.watch_aliases`, it watches and hooks `llm_manager:send_request`, which is created later
- It works only when the Gemini or Claude sending module is loaded. It does nothing otherwise, and does nothing for local execution
- Only when the target request has no user role at all, it adds one right after the first system role. If there is already a user role, it does not touch it
- When it adds one, `406_user_role_fix: inserted user role for <manager>` remains in `out\modloader.log`

#### Troubleshooting

| Symptom | What to do |
|---|---|
| With Gemini or Claude, the shop lineup, epilogue and free facility summary do not come back | Check whether `inserted user role` appears in `out\modloader.log`. If it does not, the sending module's name contains neither `gemini` nor `claude` |
| A request other than the 4 above does not come back with Gemini or Claude | It is a request that is not in the target table. In the game's `output_data` records, only these 4 lacked a user role (85 kinds were checked) |
| You reinstalled over a previous version | In version 3 the folder was renamed. When the GUI is opened (also when it is reopened after an update) and when the watcher starts, the old folder `406_gemini_user_role_fix` is deleted, and if it was disabled under the old name, the new name is disabled too. If you extracted the zip by hand and injected without going through the GUI, delete the old folder if it remains. Even if it remains, it does not add to a request that already has a user role, so it does not add twice |

### `407_npc_starting_equipment`: Give an NPC who joins the party starting equipment, just once

NPCs in the unmodded game have no equipment (all `equipments` of NPCs in a generated world are empty. `GAME.md` §2.31).
When an NPC joins the party, this MOD makes one weapon and one piece of armor that suit the person and gives them to them.
The items go into the NPC's belongings (`inventory`), and if `333_equipment_slots` is installed, into its equipment slots.

##### Equipping

Equipping is the job of the equipment slots MOD (`333_`), and this MOD only calls the loader's integration API `equipment.equip` (`TECH.md` §3.3.6).
333 writes the position into the record by the same processing as when the equipment slots screen is opened, so the equipment does not come off even after loading.
If 333 is not installed, the items are only handed to the belongings and are not equipped.

This MOD does not write `equipments` itself because the game does not save a companion's `equipments` (`GAME.md` §2.13.3).
Even if it wrote them, they would work only for that session and come off on loading.
The unmodded game does not read NPC equipment.
The equipment handed out affects the battle numbers and the text to the referee only when there is a MOD that reads companions' equipment (`333_` and `319_` / `401_`).

#### Flow

1. `InstantaleApp.add_party_member` is passed straight to the game. Only NPCs that were able to join are targeted
2. The person's 6 items (name, race, occupation, profile, personality, appearance) are copied, and a request is made to the LLM on a background worker
3. When the reply comes, on the main thread, items are passed one at a time to the game's own `generate_item_from_item_data` and made
4. The items that were made are handed to the integration API `equipment.equip` (333 puts them into the equipment slots), and the game's `save_game` is called
5. After `save_game` has gone through, a record of "which kinds were given to this NPC" is written to `state\`

While waiting for the LLM, the game is not stopped. No waiting display is shown either.

##### Items already in the belongings

If the NPC already has an item of a kind not yet given (weapon, armor) in their belongings, it is equipped without making one, and counts as given.
To the LLM, only the kinds they do not have are requested.
For each kind, the first item in the belongings is used.

The game keeps the data of people in a town generated during play as the same object in the data written out to `world_data.json` and in the save. The belongings of a companion hired in the session in which you arrived at that town go into `world_data.json` too (`GAME.md` §2.32; they do not with `152_fix_small_bugs`).
If you remake the protagonist in the same world, the items given in the previous playthrough remain unequipped in that NPC's belongings.
If new ones were made, both old and new items would remain, so the items they have are used.

##### Joining is not stopped

The game's caller proceeds, right after `add_party_member` returns, on the assumption that the party has changed, and saves as it is.
If joining were delayed until the equipment is finished, a save in the meantime would not include the new companion.
A state where only the hiring fee is paid and there is no companion would remain if the game crashed before saving.
So joining is passed through as the game does it, and the equipment is given afterward.

##### The record is finalized after the save goes through

The record is written inside the wrapper of `save_game`, after the game's save goes through.
If the save fails, it is not written, and is written together at the next save.
On a load and on starting anew (`World.__init__`), records that were not saved and jobs waiting on the LLM are discarded.
This is so as not to create a state where the item is not in the save but only the record remains, and from then on that NPC is never given equipment.

#### What is requested from the LLM

| Element | How it is used |
| --- | --- |
| `item_type` | `weapon` / `wearable`. Only the requested kind is accepted |
| `item_name` | The item name in Japanese |
| `description` | The description in Japanese. It appears as it is in the game's description field |
| `item_sub_type` | The subtype. The prompt shows a list to choose from |
| `rarity` | `common` to `mythic`. If out of range, `common` |
| `item_appearance` | One short sentence in English. A clue the game uses to choose the image |

The subtype values are the same set as the game's own lineup generation schema (the same as `312_`).

- Weapon: `small` / `medium` / `long` / `large` / `throwable`
- Armor: `headgear` / `body_armor` / `legwear` / `gauntlets` / `shield` / `accessory` / `clothing`

For weapons, the game adds `_weapon` to the subtype to make the item's kind (`item_detail`).
If you pass `medium_weapon`, it becomes `medium_weapon_weapon`, the image embedding is not found, and generation crashes (`VERIFICATION.md` §3.76).
Even if the LLM returns the spelling `medium_weapon`, it is accepted with `_weapon` removed.
For a subtype not in the list, a weapon becomes `medium` and armor becomes `body_armor`.
When generation crashes with the chosen subtype, it is made again just once with the same default subtype.

The value tier (`value`) is not left to the LLM.
From the NPC's `difficulty_level` and `experience_level`, `max(difficulty, level - 5)` is used, clamped to 1 to 70.
A weapon's attack power is decided from this tier (`GAME.md` §2.13.2).

#### Conditions for regarding it as done

- When both a weapon and armor have been given, it counts as done. From then on, even if they leave and rejoin, or have let go of the items given, none are made
- An item that the equipment slots refused (no free part) also counts as given, because it was handed to the belongings
- If only one could be made, only the missing kind is requested again from the LLM, up to 2 times
- If it is still missing, only the kinds that were given are left in the record. When they rejoin, only the missing kind is made
- A kind they already wear at the time of joining is not made. If the equipment slots MOD answers, that is used; if it is absent, `equipments` is looked at
- It is not given to an NPC who left while waiting for the LLM

#### Situations that are not targeted

- Joining while the game rebuilds the roster during a save load. Existing companions are not treated as having joined again
- A situation where the world cannot be read yet (in the middle of generating a new world)
- A path that writes directly to the party roster and does not go through `add_party_member`

#### state

The folder is `state\npc_starting_equipment\`. There is one file per playthrough (world x protagonist), and its content is only this record.
When you start a new protagonist in the same world, the previous protagonist's record moves to `state\_retired\`.
Even if you remake with the same name, an NPC who became a companion is given starting equipment again (if items from the previous playthrough remain in the belongings, they are equipped. See "Items already in the belongings" above).
`given` is the kinds given, and `generated` is whether both were given.

```json
{
 "npcs": {
  "<npc_id>": {"generated": true, "given": ["weapon", "wearable"]}
 }
}
```

`{"generated": true}` with no `given` is a record from an earlier version, and is read as both having been given.

#### Log

In `out\npc_starting_equipment.log`, it leaves one entry each for requested, given, and wrote the record after the save.
`-> equipped` on a given line means it went into the equipment slots, `-> inventory` means the equipment slots MOD is absent, and anything else is the reason the equipment slots refused.
A generation failure appears in `out\modloader.log` as `generate_item_from_item_data failed (<種類> / <細分>)` (`<kind> / <subtype>`).

#### Tests

`python tools\tests\test_npc_starting_equipment.py`.
With a fake app, LLM and equipment slots, it runs through joining, saving and finalizing the record, and the scenes of loading, leaving, shortage and already wearing.
The answer of `equip` on the 333 side is in step 5 of `tools\tests\test_equipment_slots.py`.
In the real game, it was checked up to joining, the LLM's reply, the item images, saving of belongings and equipping to the equipment slots (it goes in without opening the equipment slots screen, and remains after a restart).

#### LLM usage

- With the MOD enabled: 1 to 3 requests (roughly 2,500 tokens each) each time a companion joins

### `408_visual_changes_based_on_equipment`: Redrawing a portrait adds the look of the equipment

A MOD that, when a portrait is regenerated, turns the look of the equipped weapon and armor into short English words and adds them to the image prompt of that time.

#### Behavior

- The targets are the regeneration of NPC images and the drawing of the protagonist's portrait (the redraw by `335_player_portrait_regenerate`, and protagonist creation). It does not intervene in an NPC's first portrait generation (such as when a conversation begins).
- Nothing is added for a person with no equipment (the protagonist usually has no equipment at creation).
- The LLM is asked only when the equipment's name, description or kind, or the number of elements in the settings, changed compared with last time. If nothing changed, the saved words are added.
- Changes in enhancement value, price, rarity, attack power, defense, internal attributes and internal ID are not compared.
- What is added is only the argument passed to the image generation function for that one time. The game's character information, the original image prompt and the save data are not changed.

For getting equipment it uses the shared module `equipment.gear()`. Only when 333 is absent does it fall back to `weapon` and `wearable` in the game's `equipments`. 333's part information is used only for getting, and is not sent to the LLM.

The game passes `prompt` as an array, joins it with ", ", and places it between a prefix (`full-body, masterpiece, …` and `category`) and a suffix (`empty background, …`).
The equipment words are added after that array, so they go right after the appearance words and before the suffix.

#### What is passed to SD1.5

What is passed to image generation (Stable Diffusion 1.5) is limited to elements of 4 words or fewer, made only of lowercase English letters, digits, spaces, hyphens and apostrophes.
Non-ASCII such as Japanese, phrases that are too long, and parentheses that would become SD's emphasis syntax are removed from both the LLM's reply and the saved words.
Even just before the image generation function, if non-ASCII is mixed in the part to add, it is not added and the original prompt is used to generate.

The added part is joined with ", " and is up to 60 characters.
The original portrait prompt (after the game adds its prefix) is already 161 to 303 characters, and uses most of the 75 tokens that SD1.5's text encoder reads at one time.
The part beyond that has a weaker effect, or, depending on the method, is cut off.
If the original prompt has the same element, it is not added.

The LLM is requested with structured output (a string array `prompts`). In an environment that cannot build structured output, it is picked from a free-text reply.

#### Settings

`EQUIPMENT_PROMPT_COUNT` decides the maximum number of elements made when the equipment has changed.
The default is 1, the upper limit is 3, and at 0 nothing is added.
The upper limit is 3 to fit within the room in the character count above.

#### Combination with other MODs

| MOD | When combined |
|---|---|
| `335_player_portrait_regenerate` | You can redraw the protagonist's portrait with the button on the character sheet. The equipment words are added then too |
| `138_fix_character_image_refresh` | The redrawn portrait and face appear on the screen on the spot. This MOD does not reload the screen |
| `333_equipment_slots` | The equipment slots MOD. If installed, equipment is read from there |

MODs do not call each other. All of them pass through the same image generation function, so each works there.

#### Saved file

One file per playthrough (world x protagonist) is placed in `state/equipment_visuals/`. The form is as follows.

```json
{
  "characters": {
    "(character name)": {
      "fingerprint": "a hash made from the equipment's look and the number of elements",
      "prompts": ["black leather armor"]
    }
  }
}
```

Because `fingerprint` is saved, even after you quit the game, if the equipment has not changed, the LLM is not asked again.
The entry of a person who took off their equipment is deleted the next time that person is regenerated.
The protagonist's appearance (`player_look`) that an earlier version placed in the same file is deleted the next time it writes (335 keeps it in its own saved file).

#### Dependencies

There is no direct import between MODs.
333 uses the `equipment` integration API, the LLM uses `ask` and `create_structure` of `instantale_modloader.llm`, the settings use the manifest, and saving uses `state.WorldStore`.
The equipment array sent to the LLM does not include `slot`.

For the image generation function, it hooks the one of the method chosen in the game's `config.json` (`sdcpp_cuda` / `sdcpp_vulkan` / `sdcpp_cpu` / `diffusers_openvino`).
If it cannot be read, it hooks all four (the methods that are not installed are not hooked and only wait).

#### Tests

`python tools\tests\test_visual_changes_based_on_equipment.py`.
With a fake app, LLM and image generation function, it runs through the narrowing of words passed to SD1.5, how they are added, saving, the NPC regeneration path and the protagonist image path.

#### LLM usage

- Setting "Number of equipment prompt items": 1 request (roughly 1,500 tokens) each time you redraw a portrait after changing equipment, unless 0

### `409_fix_crafted_item_type`: Make food, drink and medicine that lack "Consume" on right-click usable

In the unmodded game, if you right-click food, drink, medicine or a potion, "Consume" (`消費`) may not appear, and you may be unable to use it.
This is because the generation AI for crafting and shop lineups sometimes gives food, drink and medicine the type "Consumable" (`消耗品`) (`consumable`), and "Consume" appears only for items of "healing item" (`回復アイテム`) (`healing_item`).
Most items of the same kind are healing items, and those can be used.

This MOD turns items whose type is consumable and whose subtype is food, drink, medicine, potion, herb or mushroom into healing items.
A scroll is not a healing item, so it stays a consumable.

- Items made from now on are fixed at the time they are made
- Items remaining in a save are fixed at the time they appear on the inventory screen or in the description field. Once an item is fixed, it stays a healing item from the next save on

A consumable has neither a heal amount (`回復`, Heal) nor a stamina cost (`疲労負荷`, Fatigue) written, so for an item that has neither, the same values as other healing items are attached through the game's calculation.
Because it is decided only by the subtype, items unrelated to healing, such as a smoke bomb or face powder, may also become healing items.
If `134_balance_item_effects` is also installed, it remakes the effects (food and drink restore stamina, medicine heals by a share of max HP, and so on).

| Setting | Meaning |
| --- | --- |
| Fix items already in the save when shown (`古いセーブの品も開いたときに直す`) | Default ON. When OFF, only items made from now on are fixed |

#### Troubleshooting

- Whether it was fixed: a `consumable -> healing_item` line appears in `out\crafted_item_type.log`
- "Consume" still does not appear on a crafted item: reopen the inventory screen (it is fixed when it appears on screen).
  An item that still does not get it has a subtype other than the 6 above (there should be no line in the log)
- It does not work when you use it: this MOD only makes "Consume" appear. For the effect, see `out\item_effects.log` of `134_balance_item_effects` (`consumed` / `refused`)

### `410_weapon_skill_chance`: Weapons sometimes carry a skill

In the unmodded game, weapons with a skill appear only in shop lineups, about 1 in 8.
They are not attached to weapons made by crafting, weapons requested by text, or weapons obtained through events and quests.

With this MOD installed, a draw is made when a weapon is made or obtained, and a skill is attached to a weapon that wins.
The contents of the skill (attribute, effect, strength, number of uses) are made to suit the item by the skill generation that the game itself uses for shop items.
Strength is decided by the item's value and rarity, so a better weapon tends to get a stronger skill.
The chance of winning rises the higher the protagonist's INT and DEX are (the maker's skill).
INT and DEX are taken as the values with bonuses from equipment and so on added (19 if the status screen shows `INT: 16(+3)` (`知力: 16(+3)`)).

- When a weapon with a skill is equipped, you can use that skill in battle. If you have a companion equip it, the companion uses it too (see "Skills of companions' weapons" below)
- In the description field, the effect and the number of uses appear under the skill name. They also appear for skills the game attached from the start
- One LLM call is used to make the skill, so only when it wins, it takes a few seconds longer for the item to appear
- An item that missed is not redrawn. It is not attached to weapons you already had

| Setting | Meaning |
| --- | --- |
| Crafted weapons (`クラフトで作った武器`) | Default 20%. At 0 it is as in the game (not attached) |
| Weapons from free text and events (`テキスト・イベントで手に入る武器`) | Default 5%. Weapons made by asking in text, and weapons obtained through events and quests. At 0 it is as in the game (not attached) |
| Shop weapons (extra) (`店の武器（上乗せ）`) | Default 0%. A draw is made just one more time for shop weapons to which the game did not attach a skill. Weapons made by a shop owner or companion, such as weapons laid out by a MOD that swaps shop lineups (`312_shop_restock` and so on) and companions' starting equipment (`407_npc_starting_equipment`), are also drawn at this chance. Weapons that enemies appear carrying in battle are drawn at the free text and events chance |
| Use INT and DEX (`INT・DEX で確率を変える`) | Default ON. Multiplies the chance above by a rate based on the protagonist's INT and DEX (the table below). When OFF, the chance above is used as it is |
| Weapons it applies to (`倍率を掛ける武器`) | Default "Crafted and other weapons". If "Crafted only", the chance for free text and event weapons stays as above. It is not applied to shop weapons |
| Certain at or above / Zero at or below / Second tier when both reach / Third tier when the sum reaches / Second-tier rate and third-tier rate (`100% になる値・0% になる値・2段目になる値・3段目になる合計・各段の倍率`) | The numbers in the table below. Default 60 / 10 / 25 / 61 / 2x / 3x. A value of 0 for "certain at" means it is not used |
| Show the skill's effect in the item details (`説明欄にスキルの効果を出す`) | Default ON. Display only, and not left in the save |
| Companions use their weapon's skill (`仲間も武器のスキルを使う`) | Default ON. When OFF, it is as in the unmodded game (companions do not use their weapon's skill) |

The rate by INT and DEX (checked from the top, the first one that applies. It caps at 100%):

| Protagonist's INT and DEX | Chance | With the defaults, crafting 20% / free text and events 5% |
| --- | --- | --- |
| Either is 60 or more | Always attached | 100% / 100% |
| Either is 10 or less | 0 (not attached) | 0% / 0% |
| Sum is 61 or more | 3x | 60% / 15% |
| Both are 25 or more | 2x | 40% / 10% |
| Otherwise | As is | 20% / 5% |

If you change the settings, they take effect after you restart the game.

#### Skills of companions' weapons

In the unmodded game, even if a companion has a weapon with a skill, they do not use that skill.
A companion's techniques are chosen from their own skill list, and the weapon's skill does not enter it.

Only during battle, this MOD adds the skills of the items a companion wears to the companion's techniques.
On the companion's turn, the AI referee chooses it the same way as other techniques.

- The number of uses stays on the weapon. A companion's remaining uses return to the maximum when they rest at an inn
- When the battle ends, it is removed from the technique list. It does not enter the companion's techniques in the save either
- If a companion already has a technique of the same name, their own technique is kept
- In the unmodded game you cannot have a companion equip anything. Put it into the companion's equipment slots in the transfer window of `402_party_inventory_transfer`
- It is `137_fix_npc_skill_uses` that stops used-up skills from being chosen. Without it, they keep being chosen even when the uses run out

#### Things to know

- Among a skill's effects, those that raise or lower ability scores (buffs and debuffs) do not affect the numbers in the unmodded game's battle.
  If `319_battle_tactics` is installed, they work as status ailments
- Even for a "single enemy" skill, the battle's judgment may hit multiple enemies.
  This is a quirk of the game's own judgment, and happens not only with this MOD's skills
- If `129_balance_item_price` is installed, the price of a weapon with a skill goes up

#### Troubleshooting

| Symptom | What to do |
|---|---|
| A skill is never attached | Look at `out\weapon_skill_chance.log`. If it is `INT=… DEX=… -> low`, the ability scores are low and the chance is 0%. If it is only `missed the`, the draw was lost |
| `skill generation failed` appears | The LLM's response could not be received. The item stays without a skill. If it continues, report it with that line |
| The effect does not appear in the description field | Is the setting "Show the skill's effect in the item details" ON? It does not appear for items with no skill |
| A companion does not use the weapon's skill | Check whether a `battle: <仲間> can use '<スキル>'` (`battle: <companion> can use '<skill>'`) line appears at the start of the battle. If not, the companion has not put that weapon in their equipment slots. If it does, the referee is just choosing other techniques |
| Nothing appears in the log | Check whether `out\modloader.log` has a `weapon skill chance: installed` line, that is, whether the MOD is loaded |

### `411_equipment_bonuses`: High-quality gear grants ability bonuses and weapon and armor effects

When an epic, legendary or mythic weapon or armor is made,
an ability score bonus such as "STR +3" (`筋力 +3`) is attached at random.
Weapons and armor may also get an effect such as "Critical: 15%" (`会心: 15%`).
It is attached to items from shop lineups, crafting, and events and quests alike.
The bonuses and effects appear in the item's description field, and also remain in the save.

- It is not attached to common, rare or magical items
- It is not attached to items you already had before installing this MOD. Each item is drawn only once
- The ability scores are the 6: STR, DEX, CON, INT, WIS and CHA. The same ability score does not overlap on one item
- For effects, there are the 10 kinds below each for weapons and armor. The same kind does not overlap on one item

Default amounts:

| Rarity | Number of ability bonuses | Per bonus | Number of weapon or armor effects |
| --- | --- | --- | --- |
| epic | 1 | +1 to 2 | 0 to 1 |
| legendary | 1 to 2 | +2 to 3 | 1 |
| mythic | 2 to 3 | +3 to 4 | 1 to 2 |

#### Where ability bonuses apply

The bonuses of the items worn by the protagonist and companions act where the game reads ability scores.
They do not rewrite the ability scores themselves, so the numbers do not drift even if you disable the MOD or load an old save.

| Situation | Bonus that applies |
| --- | --- |
| Attack damage | STR (physical), INT (magic). As the game computes attack power, bonus x level factor is added to attack power |
| Defense | All 6 (the game's defense comes from the average of the 6 ability scores) |
| Turn order in battle | DEX |
| Quest incidents | All 6 |
| Impression after a conversation or a quest | CHA (protagonist only) |
| The `313_event_ability_check` rolls | All 6 (when 313 is installed) |

- After the ability score on the status screen, the bonus appears in the form `STR: 30(+4)` (`筋力: 30(+4)`)
- It does not affect max HP (a CON bonus affects defense and quest incidents)
- It does not affect enemies
- Companions' equipment is read from the equipment slots of `333_equipment_slots`. The unmodded game takes off companions' equipment at load, so use it together with 333

#### Weapon effects

The effects of the weapon being worn act on the blows that wearer lands on enemies.
Not only the protagonist but also the effects of weapons worn by companions act in that companion's hand (the setting "Applies to: Companions").
They do not act on enemies' weapons.

| Effect | Description field | Content | Strength (epic / legendary / mythic) |
| --- | --- | --- | --- |
| Slayer (`特効`) | `Slayer: boss fights +30%` (`特効: ボス戦 +30%`) | Damage against a specific opponent goes up. The opponent is one of: a boss fight, a stronger foe (one with a higher level than you), a wounded foe (HP at or below half) or an unhurt foe (full HP) | +20% / +30% / +40% |
| Critical (`会心`) | `Critical: 15%` (`会心: 15%`) | With this chance, the weight of a blow the AI referee judged goes up one tier (Normal → Strong and so on. A finishing-level blow does not go higher) | 10% / 15% / 20% |
| Lifesteal (`吸収`) | `Lifesteal: 10%` (`吸収: 10%`) | Your HP returns by this share of the damage dealt to the enemy in that hand. The part exceeding the enemy's remaining HP is not counted | 6% / 10% / 15% |
| Pierce (`貫通`) | `Pierce: 35%` (`貫通: 35%`) | Ignores this share of the enemy's defense | 20% / 35% / 50% |
| Venom (`毒`) | `Venom: 30% on hit` (`毒: 命中時 30%`) | A struck enemy is afflicted with `毒刃` (venom blade) with this chance, and loses 4% of max HP each turn for 3 turns. It does not kill (it stops at 1 HP) | 20% / 30% / 40% |
| Daunt (`怯み`) | `Daunt: 30% on hit` (`怯み: 命中時 30%`) | A struck enemy is daunted with this chance, and for 2 turns that enemy's blows weaken by 30% | 20% / 30% / 40% |
| Cursed (`呪い`) | `Cursed: +50%, lose 3% HP on hit` (`呪い: +50%・当てると体力 -3%`) | Damage dealt goes up. In exchange, the hand that hits an enemy loses 3% of max HP. The curse does not kill (it stops at 1 HP) | +30% / +40% / +50% |
| Growth (`成長`) | `Growth: +4% / 10 kills (34 defeated)` (`成長: +4% / 10体（討伐 34）`) | The number of enemies defeated is kept in the description field, and damage dealt goes up for every 10 kills (up to +100%). At milestones, a line `(Iron Sword grows stronger: 10 kills)` (`（鉄の剣が手に馴染んできた: 討伐 10）`) appears | +3% / +4% / +5% per 10 kills |
| Execute (`処刑`) | `Execute: at 15% HP or less` (`処刑: 残り体力 15% 以下`) | If the enemy's HP after the hit is at or below this share, it is defeated on the spot | 10% / 15% / 20% |
| Teamwork (`連携`) | `Teamwork: after an ally +30%` (`連携: 味方の後 +30%`) | Damage goes up against an enemy that another ally just hit. It does not go up on a continuation of your own hand | +20% / +30% / +40% |

- When Critical, Slayer, Teamwork or Execute happens, after that hand a line such as `(The protagonist lands a critical hit)` (`（主人公の会心の一撃）`) or `(Slayer: unhurt foes)` (`（特効: 無傷）`) appears. The Critical line appears only when the opponent's HP went down on that hand (it does not appear on a hand that did no damage, such as fleeing)
- The increases of Slayer, Cursed, Growth and Teamwork are added together and then multiplied once
- If `308_battle_damage_display` is installed, the healing of Lifesteal and the HP cost of Cursed appear in the battle text in the form `The protagonist healed 34 with Lifesteal` (`主人公 は 吸収 で 34 回復した`). If it is not installed, no line appears, and only the HP number changes
- Venom blade and Daunt go into the same list as the game's status ailments. If 308 is installed, being afflicted and wearing off also appear in the battle text
- In the unmodded game, the enemy's defense is only about a tenth of the raw score, so Pierce is not very noticeable. It starts to matter with the divisional defense of `319_battle_tactics` or against hard enemies
- Battles in the unmodded game tend to end in one blow, so Lifesteal, Venom, Daunt and Execute work better together with `319_battle_tactics`, which makes battles longer
- In the unmodded game, a weapon's attack power is not included in a companion's damage (an official specification). Even so, a weapon's effects act in a companion's hand

#### Armor effects

The effects of the armor being worn act on the blows that wearer takes from enemies.
Not only the protagonist but also the effects of armor worn by companions act (the setting "Applies to: Companions").

| Effect | Description field | Content | Strength (epic / legendary / mythic) |
| --- | --- | --- | --- |
| Endure (`不屈`) | `Endure: 75% once per battle` (`不屈: 75% 戦闘に1回`) | When you take a fatal blow, with this chance you survive with 1 HP. It can save you once per battle | 50% / 75% / 100% |
| Thorns (`棘`) | `Thorns: 30% of damage taken` (`棘: 受けたダメージの 30%`) | Returns this share of the damage taken to that enemy. Thorns do not defeat the enemy (it stops at 1 HP) | 20% / 30% / 40% |
| Regen (`再生`) | `Regen: 3% of max HP per turn` (`再生: 毎ターン 最大体力の 3%`) | Each turn, this share of max HP is restored. Someone who has fallen does not recover | 2% / 3% / 4% |
| Heavy (`重装`) | `Heavy: damage taken -25%, DEX -4` (`重装: 受けるダメージ -25%・器用 -4`) | Damage taken goes down. In exchange, DEX goes down by 4 and turns become slower (it also affects defense and quest incidents) | -20% / -25% / -30% |
| Guardian (`守護`) | `Guardian: shields allies 25%` (`守護: 仲間をかばう 25%`) | With this chance, takes in place of another ally a blow aimed at them. If taking it would defeat you, you do not take it. The Heavy and Thorns of the one who shielded apply | 15% / 25% / 35% |
| Resist (`耐性`) | `Resist: blocks status ailments 50%` (`耐性: 状態異常を防ぐ 50%`) | Blocks a status ailment inflicted by an enemy (ability drops included) with this chance. It does not block allies' support | 30% / 50% / 70% |
| Nimble (`軽業`) | `Nimble: dodges a blow 15%` (`軽業: 一撃をかわす 15%`) | Negates an enemy's blow with this chance | 10% / 15% / 20% |
| Last Stand (`火事場`) | `Last Stand: damage taken -30% (HP 30% or less)` (`火事場: 受けるダメージ -30%（体力 30% 以下）`) | While HP is at or below 30% of max, damage taken goes down | -20% / -30% / -40% |
| Binding (`呪縛`) | `Binding: damage taken -40%, damage dealt -20%` (`呪縛: 受けるダメージ -40%・与えるダメージ -20%`) | Damage taken goes down greatly. In exchange, damage dealt goes down by 20% | -30% / -40% / -50% |
| Presence (`威光`) | `Presence: shop buy price -7%` (`威光: 店の買値 -7%`) | Only while the protagonist wears it, the shop's buy price goes down. The sell price does not change | -5% / -7% / -10% |

- When Endure, Guardian, Resist or Nimble happens, after that hand a line such as `(The protagonist endures the blow)` (`（主人公は不屈で踏みとどまった）`) or `(A companion shielded the protagonist)` (`（仲間が主人公をかばった）`) appears
- If 308 is installed, the HP from Thorns, Regen and Guardian appears in the battle text in the form `6 damage to the enemy from Thorns` (`敵 に 棘 で 6 のダメージ`)
- Heavy, Last Stand and Binding are applied in order without adding. With -30% and -50%, it is -65%
- The referee's text does not know the effects, so even when you took no wound because of Nimble or Guardian, the text may say you were hit

#### Multiple pieces of equipment

When you have equipment in multiple parts with `333_equipment_slots`, how bonuses and effects are combined is decided by this MOD's settings.
It is unrelated to 333's setting "Add up the items in the equipment slots".
Only armor effects do not depend on this setting; even if you wear the same kind on multiple parts, they do not stack. Only the largest one acts.

| Setting | Meaning |
| --- | --- |
| How bonuses stack (`補正のまとめ方`) | Default is "Add up all slots". With "Best item per ability or effect", even if you wear items with STR +2 and +4, it is +4, and even if you hold weapons with Critical 10% and 15%, it is 15% |
| Cap per ability (`能力値ごとの上限`) | Default 15. The ability bonus after combining does not exceed this. 0 means no cap. The chance and share of weapon effects stop at 100% |
| Count the free slots (`自由枠の品も数える`) | Default OFF. Whether to count items put in 333's two free slots |

When 333 is not installed, it combines the bonuses and effects of the game's one weapon and one armor.

#### Other settings

| Setting | Meaning |
| --- | --- |
| Ability bonuses for epic / legendary / mythic | The minimum and maximum of the number of bonuses, and the minimum and maximum of the amount per bonus |
| Number of weapon effects and armor effects | The minimum and maximum number of effects for each rarity. At 0 none are attached |
| Weapon effects to attach, armor effects to attach | An ON/OFF per kind. An effect turned OFF is not attached to items made from now on |
| Applies to: Companions | Default ON. When OFF, it acts only on the protagonist |

Even if you change the settings, bonuses and effects already attached do not change. Only items made from now on change.
Even if you turn "Weapon effects to attach" and "Armor effects to attach" OFF, effects that are already attached keep working.

#### When you remove it

Even if you remove the MOD, lines such as "STR +3" and "Critical: 15%" in an item's description field remain. They become mere display and affect nothing.

#### Troubleshooting

| Symptom | What to do |
|---|---|
| No bonuses or effects are attached | Check whether `out\equipment_bonuses.log` has a line starting with `generated:`, `craft:` or `text:`. Check whether the item's rarity is epic or above. An epic item may also get no effect (default 0 to 1) |
| (+n) does not appear on the status screen | Are you wearing an item with a bonus? Did you put it in a free slot of 333? |
| A worn item's bonus is not counted | Did you put it in a free slot of 333? To count it, turn "Count the free slots" ON |
| A weapon's effect does not appear | Do the `hit:` lines in `out\battle_effects.log` show that person's name and the enemy's name? If not, you are not wearing a weapon (333's free slots are not counted either), or the blow did not hit an enemy |
| An armor's effect does not appear | Are you wearing armor (333's free slots are not counted)? Do lines `endure:`, `thorns:`, `regen:`, `cut:`, `guardian:`, `resist:` and `evade:` appear in `out\battle_effects.log`? It does not act on a blow that was evaded (`319_`) |
| Nothing appears in the log | Check whether `out\modloader.log` has an `equipment bonuses: installed` line. If not, the MOD is not loaded |

### `412_miniboss_before_boss`: Remaining minibosses are fought before the quest's final boss

In the unmodified game, a quest that has a miniboss can reach the final boss and end without the miniboss ever being fought.
The AI decides what happens next on every turn of a quest. The game tells it to "bring out remaining minibosses before the final boss", but nothing enforces that.
It tends to happen when you write an action that heads straight for the depths.

This MOD takes a turn where the AI heads for the final boss while a miniboss remains, and makes it a battle with one miniboss instead.

- On a turn that was changed, the text becomes the single line "Before you can go any further, another figure blocks the way!", and no party member speaks.
  The text and lines the AI wrote describe the final boss appearing, which would not match the enemy that shows up
- After you beat the miniboss, the final boss appears the next time the AI heads for it
- If several minibosses remain, they come out one per turn
- The game itself keeps track of which minibosses remain.
  If you close the game in the middle of a quest, the MOD works the same way when you continue
- Remaining battles with ordinary enemies and remaining field events are not added.
  Only minibosses are brought out
- After you flee from a miniboss, the same miniboss is not brought out a second time

There are no settings.

#### Troubleshooting

- Whether it worked: `out\miniboss_before_boss.log` gets a line `encounter_final_boss -> battle with '<miniboss name>'`
- The final boss appeared without the miniboss being fought: a `passed:` line in the same log gives the reason.
  `no miniboss remains` means no miniboss was left, `already brought out once` means a miniboss that was already brought out still remains; anything else means the AI's answer could not be rewritten
- No line in the log: there has been no turn yet where the AI headed for the final boss

### `413_quest_outfit_portraits`: Characters wear the battle outfit pictures you prepared during quests and battles

Only while you are out on a quest or in a battle, a character's pictures are replaced with the battle outfit pictures you prepared.
Back in town the usual pictures return.
You prepare the pictures.
This mod draws nothing.

#### Where to put the pictures

Make a `battlecostume` folder under the character's folder (`worlds\<world>\characters\<name>\`) and put the pictures there.

```text
worlds\<world>\characters\<name>\
  battlecostume\
    reduced_color_image.png     portrait
    face_image.png              face
    expressions\
      smile.png                 expressions
      angry.png
      sad.png
      surprised.png
```

| File | Where it shows | When it is missing |
| --- | --- | --- |
| `reduced_color_image.png` | The portrait in a conversation with a party member, and on the character sheet | Portrait and expressions stay the usual pictures |
| `face_image.png` | The face in the party list at the bottom right | The face stays the usual picture |
| `expressions\<expression>.png` | Expressions during a conversation (with `347_conversation_expressions` or `404_party_talk`) | The battle outfit portrait is shown for that expression |

- Only characters with pictures are changed.
  A character without a `battlecostume` folder keeps the usual pictures
- Match the size of the file with the same name the game made (directly under the character's folder)
- Name expression files after the expression names of `347_conversation_expressions` (lower case).
  If you added expressions in `343_stable_diffusion`, those names work too.
  You can also move expression pictures drawn by `343_` here
- When the battle outfit has no picture for an expression, the usual clothes' expression is not mixed in
- `343_stable_diffusion` does not draw battle outfit pictures.
  Redrawing the usual portrait does not change the pictures in `battlecostume`
- Deleting the character's images from the game's settings screen deletes the `battlecostume` folder too.
  Keep the original files somewhere else

#### When the pictures change

- From setting out on a quest until the quest ends or is abandoned
- Outside quests too, from the start of a battle until it ends
- Right after you put or replace a picture, it takes effect the next time that picture is shown again (starting a conversation, opening the character sheet, or a quest or battle starting)

There are no settings.

#### Troubleshooting

- Nothing changes: check that the folder is named `battlecostume` and the files are named as in the table above.
  If `out\quest_outfit_portraits.log` has a line `<name>: outfit battlecostume`, that character's pictures are being replaced
- Expressions do not change: check that `347_conversation_expressions` is enabled and that `battlecostume\expressions\` has a png with the same name
- Still in the battle outfit in town: look for a line `<name>: usual clothes` in the same log.
  If there is none, start the conversation again or reopen the character sheet
- An expression you put does not show: if `quest_costume_portraits`, the mod this one grew out of, is installed alongside, expressions are picked by its rules again.
  The same log has a `WARN` line. Remove the `quest_costume_portraits` folder

### `414_quest_dungeon_route`: Quest locations are visited in order and the final boss waits at the last one

A quest area has several locations lined up in order beyond its entrance.
In the unmodified game the AI decides on every turn where the party moves next, and nothing tells it to follow that order.
So a quest can skip locations, go back to an earlier one, stay put when you write an action that moves on, or bring out the final boss and end before the last location is reached.

In a quest with two or more locations besides the entrance, this MOD works as follows until the last location is reached.

- While a next location remains, the choices get one more entry at the top, the go-on choice.
  The AI words it to fit the scene, such as "Go deeper into the hole".
  When the AI did not write one, and right after loading a save, it reads "Go on to the next location".
  On a turn where you choose it, the party always moves to the next location, whatever the AI answers.
  A battle or an event at the new location happens as in the game
- On a turn where the AI moves the party on its own, the destination becomes the next location in order.
  No location is skipped and the party never goes back
- Actions that do not move, such as "look around" or "loot", keep the party where it is.
  You can act at one location for as many turns as you like
- A turn where the AI tries to bring out the final boss before the last location becomes a turn where nothing happens.
  The text becomes the single line "Staying alert, you look to the way ahead.", and no party member speaks.
  The same goes for a turn where you only picked a choice and the AI tries to return while the final boss remains
- A final boss that appears on the turn the party moves to the last location goes through.
  You meet it right as you arrive
- Once the party is at the last location, what the AI decides is left alone.
  The final boss appears here.
  However, while the final boss remains, a turn where the AI tries to take the party back to an earlier location keeps it where it is
- Once the final boss is the only battle left, the AI is told that the final boss is at the last location, on the turn the party moves there and on the turns after it arrives.
  Even if the quest's description puts the final boss somewhere else, you can meet it at the last location.
  The AI is not told this while other battles remain
- While a next location remains, the AI is told that, apart from the text of the go-on choice, it must write only actions on the spot as choices, and not moving or going on.
  The only choice that moves on is the go-on choice, and the others are actions on the spot such as "Look around".
  The AI is also told the order of the locations and which one is next
- If the AI ignores this and writes a choice that only says to move on, such as "Go on" or "Press onward", or a choice with the same text as the go-on choice, it is merged into the go-on choice.
  A turn where you type "Go on" in the input box is treated the same as choosing the go-on choice
- If the AI writes, besides the go-on choice, a choice that says how or where to go, such as "Advance carefully" or "Go deeper into the tower", it stays as it is.
  When you choose one, the AI decides what happens, and if the party moves, the destination is the next location in order
- Choices in the middle of an event (such as "Avoid the trap and go on") are left as in the game
- If the AI offers a choice that is just a location's name, that choice is removed
- If several copies of the same final boss appear in the final boss battle at the last location, they become one, placed in the centre

It does nothing in a quest with only the entrance and one location.
If you write a free action to go back to an earlier location, the party still moves to the next location in order.
To give up the quest (retreat), write so in the input box.
While the final boss remains, a turn where you only picked a choice and the AI answers with a retreat or a return becomes a turn where nothing happens (at the last location too).
A retreat on a turn you typed yourself goes through as in the game.
If the AI answers with a return instead, it goes through as a retreat.

#### Settings

- Show the destination on the go-on choice (`SHOW_PLACE`): off by default.
  When on, "(name)" is added after the text of the go-on choice

It can be used together with `412_` (remaining minibosses are fought before the quest's final boss).
Before the last location this MOD holds the final boss back first; once the party is at the last location, `412_` brings out the miniboss first.

#### Troubleshooting

- Whether it worked: `out\quest_dungeon_route.log` gets lines such as `move_to '<original destination>' -> '<next location>'` or `encounter_final_boss held`
- The go-on choice does not show: you are at the last location, the quest has only one location, or a battle or event is in progress
- You reached the last location but the final boss does not appear: while other battles remain, those tend to come first.
  Even when only the final boss is left, the AI is the one that brings it out, so it can take a few turns.
  Choose an action that heads further in, or write a free action that says you look for the final boss
- Choosing it does not move the party: a `passed:` line in the same log gives the reason.
  `is not a destination this turn` means the game did not accept the next location as a destination on that turn
- The final boss appeared before the last location: a `passed:` line in the same log gives the reason
- You cannot retreat: retreats from a choice are stopped. Write in the input box that you retreat
- Other choices that move on show beside the go-on choice: the AI ignored the instruction on that turn.
  On a turn where the instruction was replaced, the same log gets a `choices instruction replaced` line

### `415_party_status_outfits`: Adds a companion status screen, lets you watch companions unnoticed and change your party's outfits

Clicking a companion's card at the bottom right opens a small menu instead of starting a conversation at once.
The menu shows the companion's portrait, HP, level, current status effects, relationship and affinity.

| Button | What it does |
|---|---|
| Talk | Starts a conversation as before |
| Watch | Lets you see what the companion is doing without being noticed |
| View status | Opens the screen with that companion's status |

Press the × at the top right or anywhere outside the menu to close it without doing anything.
It also works during a quest.
During a battle, in the middle of a conversation, while another window is open, and while text or a reply is on its way, the menu does not open and the game behaves as it did before.

#### The status screen

Read a companion's status on one screen, without starting a conversation.
The only thing you can change here is the [outfit](#outfits), and nothing is written to the save.

Besides the menu on the card, you can open it from "Companion Status" in the list of the mod button at the bottom left.
Choose a companion in the list on the left, and the portrait in the center and the details on the right change to that companion.

| Item | What it shows |
|---|---|
| HP, Status | Current HP, injuries, and status effects |
| Level, Exp | Exp is shown as "current/needed for the next level", like your own Exp at the bottom left. Both come from the game's own calculation, and the level goes up a little before the bar is full. A companion who has just joined may not yet have the experience that matches their level, so the value can start below zero |
| Job | Adventurer, Innkeeper and so on. A job given by a mod or another tool is shown as it is |
| Age | Shown only once it has been decided. The game makes every generated character 20, so nothing is shown for a character who is still 20 |
| Relationship, Feelings | Their relationship with you, affinity, how many times you have talked, and how they feel about you |
| Abilities | The scores with bonuses added. If there is a bonus, it is shown in parentheses |
| Skills | Uses left, element, and description. "Normal Attack" (`通常攻撃`) and "Escape" (`逃げる`) are not listed |
| Equipment | Weapons, armor and accessories they are wearing |
| About, Personality | The texts that introduce the character and describe their personality |
| Attack, Magic, Defense | Shown below the abilities, only when "Show hidden information" is on. These are the values used in battle calculations. They come from ability scores and level, and do not include equipment. Point at one to see its formula |
| Appearance, Way of speaking | Shown only when "Show hidden information" is on |
| Past | What has happened to them so far, newest first. For a long entry only the beginning is shown, and clicking it opens that entry |

It does not open when you have no companions or during a battle.

#### Outfits

You can dress your own character and your companions in portraits you prepare yourself.
For a companion who has outfits, an "Outfit" row appears below the portrait on the status screen.
For your own character, the row appears at the foot of the portrait on the character sheet.
Choose one with the arrows and they change on the spot. You can also go back to "Usual clothes".
Point at the name of the outfit to see its [description](#where-to-put-the-images).

After changing, the portrait in conversation, the face in the companion panel and the expressions all use the images of that outfit.
In conversation, a companion knows what they are wearing.
The people you talk to are not told what your own character is wearing.
The chosen outfit is remembered for each world and player character, separately from the save.

##### Where to put the images

This mod does not draw images.
Make an `outfits` folder in the character's folder (`worlds\<world>\characters\<name>\`) and put portraits in it.
Each image is one outfit.

```text
worlds\<world>\characters\<name>\
  outfits\
    Dark green cloak.png        The portrait. The file name becomes the name of the outfit
    Dark green cloak.txt        A description of the outfit (optional)
    Dark green cloak\           A folder with the same name as the portrait (optional)
      face_image.png            The face in the companion panel. Without it, the usual face stays
      expressions\
        smile.png               An expression. Without it, the portrait of the outfit stays
```

- Portraits can be png, jpg, jpeg or webp.
  Match the size and proportions to `reduced_color_image.png` in the character's folder.
  A png with a transparent background looks the same as the game's own portraits
- Write a description in a `.txt` with the same name as the portrait.
  It can be any length. It is only shown on screen and is not used in conversation
- The name of a companion's outfit is told to the companion as it is.
  A name that describes the look, such as "Dark green cloak with a silver wolf clasp", comes up in conversation more readily than "Outfit 1"
- Faces and expressions are png.
  Name expression files after the expressions of `347_conversation_expressions`
- After adding images, open the status screen or the character sheet again and you can choose them
- If you delete that character's images in the game's settings, the `outfits` folder is deleted too.
  Keep the original files somewhere else

#### Watching

- The companion does not speak to you. Two or three sentences describe their actions, gestures and expression, to suit the place, what has just happened, their personality and their condition
- When you choose "Talk" or speak to them from the text box, they notice you for the first time and it becomes a normal conversation. What you saw while watching is part of the conversation
- If you choose "Finish" without saying anything, it is not kept in their memory or in the number of times you have talked
- If you load a save made while you were watching, you carry on from there

#### Together with other mods

| Mod | What it adds |
|---|---|
| Both `333_equipment_slots` and `402_party_inventory_transfer` | "Inventory" appears to the right of the Equipment heading. Press it to transfer items with that companion, and to change what they have equipped |
| `413_quest_outfit_portraits` | A companion with a battle outfit wears it during quests and battles, then goes back to the outfit you chose. You cannot choose an outfit while the battle outfit is worn |
| `335_player_portrait_regenerate` | While your own character wears an outfit, the button to redraw the portrait is not shown. It returns with "Usual clothes" |
| `347_conversation_expressions`, `404_party_talk` | The expression images of the outfit are used in conversation |
| `132_npc_variety` | Characters are given an age that suits them, and it appears in the Age row |
| `345_date_display` | Dates in the Past section become calendar dates. Without it, they are the number of days since the game began, such as `Days 414–472` |

#### Settings

| Setting | Meaning |
| --- | --- |
| Open a menu when a companion's card is clicked | Off: a conversation starts at once, as in the original game, and "Watch" is not available. The status screen still opens from the button at the bottom left |
| Show the portrait in the menu | Off: a smaller menu without the portrait |
| Describe what they are doing | Off: only a line saying they have not noticed you appears, with no wait for the AI to write. "Keep watching" does not appear |
| Show the other buttons while watching | Normally only "Talk" and "Finish" appear. On: the buttons of a normal conversation, such as transferring items, and "Keep watching" appear too. "Keep watching" describes them again a little later, and you can choose it as many times as you like |
| Show personality and past | Off: the Personality and Past sections are hidden, if you would rather learn about them by talking |
| Show hidden information | Off by default. On: shows appearance, way of speaking, attack, magic and defense, which the game itself never displays |

#### Troubleshooting

| Symptom | What to do |
|---|---|
| You chose to watch, but the companion spoke to you | The model did not follow the instruction. Choose "Finish" and start again from the card |
| The "Outfit" row does not appear | Check that the folder is named `outfits` and that the portrait is directly inside it |
| "You lost sight of them for a moment" appears | No reply came from the model. Choose "Keep watching" again |

#### LLM usage

- With the MOD enabled: 1 request each time you keep watching. The first look uses the request for the opening line
