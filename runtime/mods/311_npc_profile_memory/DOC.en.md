# `311_npc_profile_memory`: NPCs remember the content of conversations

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

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| It never remembers anything | `out\npc_profile.log`. If it says `send_request_with_no_structure unavailable`, you have not had a conversation yet, so the inference component is not loaded (check after one conversation) |
| What it remembers is off the mark | The `updated:` line in the same log shows how many characters it went from and to. If `extract: nothing to change` continues, the extraction LLM is answering "no new information" |
| A persona from another world appears | Worlds are told apart by name. If you change a world name with a data editing tool, it is treated as a different world. The log shows `no profiles for world ...` followed by the list of world names in `state\npc_profiles\` |
| It remembers something I have no recollection of | That person's `facts` keep when it was supposedly learned. If you delete that person's entry from `state\npc_profiles\<world name>.json`, they forget it |
| The game crashed while writing | The memory is not lost. The output is made alongside and then swapped in, so if it crashed, the content up to the previous time remains. If a file ending in `.writing` is left over, you can delete it |

<!-- ja-source: 0=da39a3ee5e 1=b4232b9d7b 2=0cc068b299 -->
