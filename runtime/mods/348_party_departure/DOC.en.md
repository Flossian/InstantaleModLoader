# `348_party_departure`: Party stays after quests; part ways in conversation

In the unmodded game, a companion disbands every time you clear a quest and goes back to where you hired them, and otherwise leaves the party only by dying.
This MOD changes three things about how companions leave.

| Feature | What changes |
| --- | --- |
| Do not disband when a quest ends | Even when you clear a quest, the companions keep traveling with you. A note that they stayed appears in place of the leaving text |
| Part ways with a companion in conversation | "Part ways here" (`ここで別れる`) appears in a conversation with a companion. After a confirmation, the conversation closes and then you part ways |
| Leave former companions where you can meet them | If you part ways in the land where you hired them, they stay at the place where you hired them. If you part ways in another land, they stay at the guild of the current town |

You no longer need to hire them again, so the game balance that assumed disbanding changes.
To remove just one companion, use "Part ways here" in conversation.

These used to be separate MODs (`302_leave_party_in_conversation`, `303_quest_end_party_to_guild` and `304_quest_end_keep_party`).
Their setting values and on/off states carry over to this MOD.

## Settings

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

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| "Part ways here" does not appear | It appears only in a conversation with a companion. It does not appear during battle or in the middle of a quest |
| Choosing "Part ways here" does not part you | Go back to a place with people (such as a town) first. You cannot part ways in a land with no facility to leave them at, such as a dungeon |
| A companion does not leave even when you clear a quest | That is the effect of "Keep the party after a quest". To let them go, turn it OFF in the settings or part ways in conversation |
| You do not know where a companion who left is | If you parted ways in another land, they are at "Talk to adventurers" (`冒険者達と話す`) in that town's guild. The record is in `out\party_leave.log` |

<!-- ja-source: 0=da39a3ee5e 1=43d5754f9c 2=0ca6dfa726 3=1c2224b869 -->
