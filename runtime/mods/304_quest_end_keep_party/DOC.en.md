# `304_quest_end_keep_party`: Do not disband the party when a quest is cleared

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

<!-- ja-source: 0=da39a3ee5e 1=ed41c2d26c -->
