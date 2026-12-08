# `301_quest_from_conversation`: Take quests from a conversation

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

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| `Take a quest` does not appear in a conversation | That person has no quest on this town's board. `out\quest_offer.log` shows `has no quest on the board here` after `no offer:`. You can make a quest with `Make a quest from this talk` in the conversation. To always show it, turn "List only this NPC's quests" OFF |
| `Find quests` does not appear in the list opened from a conversation | By design. It is a screen for taking quests from a conversation, so it is narrowed to the quests and `Cancel`. It appears if you open the guild's board |
| I saved during a conversation with a party member, and after loading, `Take a quest` and `Make a quest from this talk` appear for the party member | Fixed in versions 3 and 6. While loading, the characters and the roster are not complete yet, so the person cannot be recognized as a party member. From version 6, neither is shown until they are complete (`the characters are not loaded yet`), and once they are complete and the choices are rebuilt, they are shown only if the person is not a party member |
| After loading a save made during a conversation, `Make a quest from this talk` shows the name of another person I talked to before | Fixed in version 5. A conversation resumed by loading does not go through the start processing, so the partner was looked up from the record of the previous conversation. Now it is looked up from the conversation partner on screen, and during a conversation it does not fall back to the previous one |
| The client's persona does not seem to be reflected | The `inject:` line in `out\quest_offer.log` shows `persona=N chars`. If it is `0`, there is no record yet, or `311_` is not installed |
| I cleared the quest but was told "you haven't set out yet?" | Look at the `starter:` / `facilitator:` lines in `out\quest_offer.log` (whether it was the first line or a later input). If it says `no completed quest for`, that quest is not in `state\quest_clients.json`, or the quest status has not become completed yet. For a quest whose client name is not a real person, it is told to the townsfolk as a rumor, not to a client. If `+N chars into profile` appears, it was passed on, so the model is going with the older memory |
| A quest given by someone else is treated as finished too | The client's name is the same as that NPC's. This can happen because the client names of the game's built-in quests are not tied to real NPCs. Turning "Tell the client their quest is done" OFF stops it |

<!-- ja-source: 0=da39a3ee5e 1=d47b2914ec 2=d9b4902ca3 -->
