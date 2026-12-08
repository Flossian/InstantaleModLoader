# `150_fix_companion_relationship`: A party member with affinity 50 or more becomes a companion when you socialize at an inn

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
- Socializing in the game without MODs means meeting the owner of a facility in town, so to socialize with a party member, you need the `Socialize with companions first` setting (`社交の相手を同行者から選ぶ`) of `327_inn_quality` (default ON). If there are several party members, one per socializing
- There are no settings

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| They do not become a companion even after socializing | The line for that socializing in `out\companion_relationship.log`. If it says `同行者ではない` (not a party member) or `未満` (below), the conditions are not met |
| A `WARN` line appears | The form of the socializing closing step has changed with a game update |

<!-- ja-source: 0=da39a3ee5e 1=aff45d37cb 2=0fa8e667f1 -->
