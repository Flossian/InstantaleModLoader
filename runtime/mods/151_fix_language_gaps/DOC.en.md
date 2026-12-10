# `151_fix_language_gaps`: In English, the colosseum no longer stops, and text the game left untranslated is shown in English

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

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| Matches at the colosseum still do not start in English | The `created scripts.llm.english.llm_manager:colosseum_enemy_generator` line in `out\modloader.log`. If it is missing, the MOD did not apply |
| The match summary is shown in Japanese | Whether `out\language_gaps.log` has a `colosseum_battle_summarizer ran through the Japanese prompt` line for that match |

<!-- ja-source: 0=da39a3ee5e 1=3b4d9bfbc6 2=35eaf16026 -->
