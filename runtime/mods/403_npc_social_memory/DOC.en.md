# `403_npc_social_memory`: NPCs recognize each other and remember their relationships

When `311_npc_profile_memory` is installed, NPCs come to remember conversations with the player.
But NPCs remain unaware of each other, and even if you bring a companion and talk to someone,
the conversation partner behaves as if that companion were not in sight.
Even if you enter the same shop with a companion who quarreled with the player yesterday, the shopkeeper remembers nothing.

This MOD creates that "another NPC as seen from an NPC".

## 1. Put the companions in the scene of the conversation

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

## 2. Update the relationships as the conversation advances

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

## Saving the records

- Records are in `state\npc_social_memory\<世界名>.json` (`<world name>`). They are separate for each world,
  and only this MOD writes them. If you delete the file, only the memory of relationships is erased, and the game itself is not affected
- When you start a new protagonist in the same world, the previous protagonist's part moves to `state\_retired\`, and the new protagonist starts from empty.
- 311's records are only read, never rewritten
- Even if you remove the MOD, nothing remains in the save or on 311's side

## Settings

| Item | Default | Meaning |
| --- | --- | --- |
| Number of recent exchanges included in relationship extraction | 10 | Raising it reduces what is missed, but increases the input to extraction |
| Target length of NPC-to-NPC relationship records | 600 | A guide for each direction's summary. It is not cut mechanically when saving or injecting |
| Number of facts found between NPCs to keep | 10 | An appended record per direction. It returns recognition dropped from the summary to the next extraction. 0 keeps none |
| Also show the companion NPCs' character information to the conversation partner | ON | When OFF, only names and relationships |
| Maximum number of NPCs handled in one relationship extraction | 6 | Prevents the prompt from bloating with many people |

## Troubleshooting

| Symptom | What to look at |
| --- | --- |
| You feel relationships are not growing | `out\npc_social_memory.log`. Each turn `extract queued` appears, and when updated, `updated <who>→<whom>` |
| `extract skipped: fewer than two NPC participants` | A one-on-one conversation with no companions. There is no pair of NPCs to record, so nothing is done. Normal behavior |
| The reflection is one step behind | By design. Extraction runs in the background, so a change in the current conversation shows up from the next turn on |
| `structured route unusable` appeared | An LLM configuration that cannot build or call a structured response. From then on it is fixed to the route that asks again in plain JSON. A normal switch for local LLMs |
| `structured request failed; no change this time` appeared | The structured query did not return because of a timeout or communication error. That time is skipped, and the next time asks with structured output again |
| `structured route gave nothing usable` appeared | The structured response could not be read (also when the API does not exist yet right after startup). Only that time asks again in plain JSON, and the next time asks with structured output again |
| You want to reset a misremembering | Delete `state\npc_social_memory\<世界名>.json`. Only the NPC-to-NPC memory of that world is initialized |

<!-- ja-source: 0=da39a3ee5e 1=18e1fd4056 2:1=691480462a 3:2=56d3cf755c 4=65ccc11571 5=67d1df78c2 6=e12f9c8ec3 -->
