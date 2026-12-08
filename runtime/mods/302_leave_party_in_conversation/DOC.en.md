# `302_leave_party_in_conversation`: Part ways with party members in conversation

> Disabled because `348_party_departure` merged it.
> It is loaded only in debug mode (README, "Debug mode").
> The "Part ways in conversation" function of 348 shows the same choice (the DOC.md of 348). The value of "Send the ex-member back to where they were hired" is carried over to 348's "Leave departed companions where you can visit them".

A party member who would normally leave only through death or quest disbandment can be removed from a conversation with `Part ways here` (`ここで別れる`).
The person who left stays at the place where they were hired (the current town's guild if you crossed lands).

| Setting | Meaning |
| --- | --- |
| Send the ex-member back to where they were hired | Default ON. When OFF, it is left to the game |

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| The button to part ways does not appear | It does not appear when you have no party members. Hire an NPC first |
| Choosing `Part ways here` does not part ways | Return to a place with people (such as a town). You cannot part ways in a dungeon |
| I saved during a conversation with a party member, and after loading, `Part ways here` is missing and a quest choice appears | Fixed in version 2. At the time the game builds the choices during loading, the roster is only `['player']`, so the person is not recognized as a party member. The choices are rebuilt after the roster is restored (the loader's integration API `choices`; `TECH.md` §3.3.14). `choices: after load: refreshed` appears in `out\modloader.log`. The text of the on-screen button is updated together (`via hud.update_button_texts`) |

<!-- ja-source: 0=da39a3ee5e 1=7633e10155 2=8879709860 -->
