# `153_fix_prompt_errors`: Fix the game's prompt errors and make new towns always get the required facilities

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

## What changes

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

## Town generation

A town is made when the world is created, when you first enter it, and in the world's bulk generation.
This MOD rewrites, in the town prompt, the rules for the kinds of places and for the required facilities so that they match the schema, and sends it.
If the town that came back lacks any of the five required facilities, or has fewer than two adventurers, it requests only the missing part once more.
An added facility is placed in the ward the LLM chose.
If the name of a place inside a ward was written instead of a ward, it is placed in the ward that holds that place.
If neither matches, it is placed where you can go directly from the town entrance.
Residents are not counted (the game does not keep the residents written at town generation in the world).

## Log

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

## When something goes wrong

| Symptom | What to do |
|---|---|
| A newly entered town has no inn or guild | Look at the lines of `out\prompt_errors.log` at the time the town was made. A line that starts with `repair`, `nothing added`, or `still missing` means the repair request did not fill the gap. `WARN the structure block was not found` or `WARN no facility type` means a game update changed the shape of the prompt or the schema and this MOD cannot act |
| Added facilities line up at the town entrance | If the LLM miswrites the ward name in the repair request, the facility is placed where you can go directly from the entrance. The log shows `top (no ward …)` |
| After a game update, `fixed` lines no longer appear | The game changed the wording of its prompts. Check in the new records of `output_data` whether the error was fixed or the wording changed so that it no longer matches |

<!-- ja-source: 0=da39a3ee5e 1=d81c0b35ad 2=c41e7e4ead 3=d0ca301d74 4=6198b23dc0 5=917fa331a8 -->
