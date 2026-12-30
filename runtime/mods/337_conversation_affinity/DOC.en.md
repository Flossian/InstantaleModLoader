# `337_conversation_affinity`: Affinity changes through conversation

In the game without MODs, an NPC's affinity only rises by +20 for a companion when you clear a quest, and it hardly moves through conversation.
With this MOD installed, each time you close a conversation, it judges how the other person's feelings moved, and affinity goes up or down.
The judgment is carried together in the game's own conversation summary, so the number of LLM calls does not increase.
Nothing appears on screen.
When the affinity tier changes, it shows up in the other person's attitude (the game's emotion text).

## Rules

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

## Overlap with other MODs

| MOD | What happens |
| --- | --- |
| `326_npc_travel` | The "affinity 20 or more" condition for going on a journey can now be reached through conversation too |
| `336_crime_overhaul` | The "affinity 20 or more" at which shopkeepers stop being cowed by your infamy can now be reached through conversation too |
| `125_balance_charisma_impression` | When affinity rises, the shortfall in "closeness" shrinks and the Charm tier goes up |

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| It does not move even when you talk | `zero` (judgment 0), `daily` (already rose today), or `ceiling` (upper limit) on the `judge:` line of `out\conversation_affinity.log` tells you the reason. When the rise for just talking was given, `[contact +2]` appears at the end of the line. For a person whose upper limit another MOD narrowed, `[ceiling 30 by <MOD>]` appears at the end of the line. If it is `skip:`, no judgment was made |
| It moves too much or too little | Change "Gain per step" and "Loss per step". One quest clear gives a companion +20 |
| It is slow from closing the conversation to the next screen | It is extended by the two extra items of the judgment in the summary's reply (measured, the whole closing of a conversation takes 1.8 seconds). If `talk summary: retry` appears, the summary failed in the form with the judgment added and was resent in the original form (the loader has just one wrapper that adds the judgment to the summary, so no matter how many MODs ride on the same summary, there is only one resend) |

<!-- ja-source: 0=da39a3ee5e 1=6a0d1b64b8 2=8964f7ac13 3=55c3bb237a 4=69c1782010 -->
